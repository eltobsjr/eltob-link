"""Acesso pelo celular: liga e desliga a Tela do PC, o terminal, o controle e a caixa de som (remote/link-*)."""
import json
import os
from pathlib import Path

from gi.repository import Gio, GLib

PROGRAM = Path(__file__).resolve().parents[2] / 'remote' / 'link-remote'
TERMINAL = PROGRAM.with_name('link-terminal')
GAMEPAD = PROGRAM.with_name('link-gamepad')
SPEAKER = PROGRAM.with_name('link-speaker')


class Remote:
    def __init__(self, publish, name='Remote', program=PROGRAM, variable='LINK_REMOTE',
                 stopped='O acesso pelo celular parou sozinho', on_event=None):
        self.publish, self.name, self.program = publish, name, program
        self.variable, self.stopped = variable, stopped
        self.on_event = on_event            # quem mais quer saber do que o programa conta
        self.proc = None
        self.data = {'on': False, 'client': '', 'error': ''}

    def enable(self, on):
        if on == (self.proc is not None):
            return
        if on:
            self._start()
        else:
            proc, self.proc = self.proc, None
            proc.get_stdin_pipe().close(None)      # o processo sai quando a entrada fecha
            self._set(on=False, client='', error='')

    def _start(self):
        program = os.environ.get(self.variable) or str(self.program)
        try:
            # o Python do sistema: é nele que estão o GStreamer e o gi
            proc = Gio.Subprocess.new(['/usr/bin/python3', program],
                                      Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE)
        except GLib.Error as error:
            self._set(on=False, error=error.message)
            return
        self.proc = proc
        self._set(on=True, client='', error='')
        self._read(Gio.DataInputStream.new(proc.get_stdout_pipe()), proc)

    def _read(self, stream, proc):
        def done(source, result):
            try:
                line, _length = source.read_line_finish_utf8(result)
            except GLib.Error:
                line = None
            if proc is not self.proc:              # desligado: o que sobrou não vale
                return
            if line is None:
                self.proc = None
                self._set(on=False, client='', error=self.data['error'] or self.stopped)
                return
            try:
                message = json.loads(line)
                event = message['event']
            except (ValueError, KeyError, TypeError):
                message, event = {}, ''
            if event == 'client':
                self._set(client=str(message.get('name', '')))
            elif event == 'gone':
                self._set(client='')
                if self.name in ('Gamepad', 'Speaker'):
                    self.publish(self.name + 'State', {})
            elif event == 'pad':
                # à parte de «Gamepad»: muda várias vezes por segundo e só a janela olha
                self.publish(self.name + 'State', {k: message.get(k) for k in ('down', 'x', 'y')})
            elif event == 'delay':
                self.publish(self.name + 'State', {k: message.get(k) for k in ('ms', 'link')})
            elif event == 'error':
                self._set(error=str(message.get('text', '')))
            if event and self.on_event:
                self.on_event(event, message)
            self._read(source, proc)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, done)

    def tell(self, text):
        """Uma linha para o programa, se ele estiver rodando."""
        if self.proc:
            try:
                self.proc.get_stdin_pipe().write_all(f'{text}\n'.encode(), None)
            except GLib.Error:
                pass                        # saiu agora: a leitura já vai avisar

    def _set(self, **values):
        self.data.update(values)
        self.publish(self.name, self.data)

    def close(self):
        self.enable(False)
