"""Canal adb: roda o backend (adb/link-adb) como subprocesso e traduz as linhas JSON dele."""
import json
import os
import signal
from pathlib import Path

from gi.repository import Gio, GLib

BACKEND = Path(__file__).resolve().parents[2] / 'adb' / 'link-adb'
IDLE_PAIRING = {'running': False, 'mode': '', 'state': '', 'text': '', 'hint': '', 'qr': '', 'steps': {}}
IDLE_DIAGNOSIS = {'running': False, 'items': [], 'text': '', 'hint': ''}


def data_dir():
    return Path(os.environ.get('LINKADB_HOME') or
                Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share') / 'eltob-link')


def python():
    """O venv instalado tem o segno (QR); sem ele, o Python do sistema."""
    venv = data_dir() / 'venv/bin/python'
    return str(venv) if venv.exists() else '/usr/bin/python3'


def paired_device():
    try:
        data = json.loads((data_dir() / 'last-device.json').read_text())
        return data if isinstance(data, dict) and data.get('serial') else None
    except (OSError, ValueError):
        return None


class Run:
    """Um subprocesso do backend; on_line(dict) por linha, on_end() uma vez no fim."""

    def __init__(self, args, on_line, on_end, prefix=()):
        self.on_line, self.on_end, self.cancelled = on_line, on_end, False
        self.proc = Gio.Subprocess.new([*prefix, python(), str(BACKEND), *args], Gio.SubprocessFlags.STDOUT_PIPE)
        self.stream = Gio.DataInputStream.new(self.proc.get_stdout_pipe())
        self._read()

    def _read(self):
        self.stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._line)

    def _line(self, stream, result):
        try:
            line, _length = stream.read_line_finish_utf8(result)
        except GLib.Error:
            line = None
        if line is None:
            if not self.cancelled:
                self.on_end()
            return
        try:
            message = json.loads(line)
        except ValueError:
            message = None
        if isinstance(message, dict) and not self.cancelled:
            self.on_line(message)
        self._read()

    def cancel(self):
        self.cancelled = True
        self.proc.send_signal(signal.SIGTERM)     # o backend apaga o QR ao sair


# depois de uma troca de rede o celular demora a religar a depuração
RETRY_SECONDS = (5, 20)


class AdbChannel:
    def __init__(self, on_change):
        self.on_change = on_change
        self.retries = []
        self.link = 'unknown' if paired_device() else 'never'
        self.detail = {'code': '', 'text': '', 'hint': ''}
        self.pairing = dict(IDLE_PAIRING)
        self.diagnosis = dict(IDLE_DIAGNOSIS)
        self.runs = {}

    def _start(self, key, args, on_line, on_end):
        def end():
            self.runs.pop(key, None)
            on_end()
        self.runs[key] = Run(args, on_line, end)

    def _stop(self, key):
        run = self.runs.pop(key, None)
        if run:
            run.cancel()

    # ---- presença: o celular pareado responde ao adb?

    def reconnect(self):
        """Uma sonda agora e mais duas se ela falhar; sem polling."""
        self._drop_retries()
        self.retries = list(RETRY_SECONDS)
        self._source = None
        self.presence()

    def _retry(self):
        self._source = None
        self.presence()
        return GLib.SOURCE_REMOVE

    def _drop_retries(self):
        if getattr(self, '_source', None):
            GLib.source_remove(self._source)
            self._source = None
        self.retries = []

    def presence(self):
        if 'presence' in self.runs or 'pairing' in self.runs:
            return
        if not paired_device():
            self.link, self.detail = 'never', {'code': '', 'text': '', 'hint': ''}
            return

        def line(m):
            if m.get('event') != 'presence':
                return
            self.link = 'online' if m.get('online') else 'offline'
            self.detail = {'code': m.get('code') or '', 'text': '', 'hint': ''}
            if self.link == 'online':
                self._drop_retries()
            elif self.retries and not getattr(self, '_source', None):
                self._source = GLib.timeout_add_seconds(self.retries.pop(0), self._retry)
            self.on_change()
        self._start('presence', ['presence'], line, lambda: None)

    # ---- pareamento

    def pair(self, code='', addr=''):
        self._stop('pairing')
        self._stop('presence')
        args = ['pair']
        if code:
            args += ['--pair-code', code] + (['--pair-addr', addr] if addr else [])
        self.pairing = dict(IDLE_PAIRING, running=True, mode='code' if code else 'qr', state='searching', steps={})

        def line(m):
            if m.get('event') == 'step':
                self.pairing['steps'][str(m['step'])] = {'status': m['status'], 'text': m['text']}
            elif 'state' in m:
                self.pairing.update(state=m['state'], text=m.get('text', ''), hint=m.get('hint', ''),
                                    qr=m.get('qr', ''))
                if m['state'] == 'paired':
                    self.link, self.detail = 'online', {'code': '', 'text': '', 'hint': ''}
            else:
                return
            self.on_change()

        def end():
            self.pairing['running'] = False
            if self.pairing['state'] not in ('paired', 'error'):
                self.pairing.update(state='error', text='O pareamento parou antes de terminar', qr='')
            self.on_change()
        self._start('pairing', args, line, end)
        self.on_change()

    def cancel_pairing(self):
        self._stop('pairing')
        self.pairing = dict(IDLE_PAIRING)
        self.on_change()

    # ---- diagnóstico e esquecer

    def diagnose(self):
        if 'diagnosis' in self.runs:
            return
        self.diagnosis = dict(IDLE_DIAGNOSIS, running=True, items=[])

        def line(m):
            if m.get('event') == 'check':
                self.diagnosis['items'].append({'level': m['level'], 'text': m['text']})
            elif m.get('event') == 'diagnosis':
                self.diagnosis.update(text=m.get('text', ''), hint=m.get('hint', ''))
            else:
                return
            self.on_change()

        def end():
            self.diagnosis['running'] = False
            self.on_change()
        self._start('diagnosis', ['diagnose'], line, end)
        self.on_change()

    def forget(self):
        self._stop('presence')
        self.cancel_pairing()

        def end():
            self.link, self.detail = 'never', {'code': '', 'text': '', 'hint': ''}
            self.on_change()
        self._start('forget', ['action', 'forget'], lambda _m: None, end)

    def close(self):
        self._drop_retries()
        for key in list(self.runs):
            self._stop(key)
