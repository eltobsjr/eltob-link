"""O que depende do adb: espelhamento, apps, chamadas e controles, mais os ajustes."""
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from gi.repository import Gio

from .adb import Run, data_dir

DEFAULTS = {'audio': False, 'turn_screen_off': False, 'stay_awake': True, 'free_resize': True,
            'fullscreen': False, 'always_on_top': False, 'max_size': 1280, 'max_fps': 60, 'bit_rate': 8,
            'render_driver': 'opengl', 'gpu_safe': True, 'resource_limits': True, 'memory_limit': 1024,
            'sync_dnd': False, 'auto_clipboard': False, 'capture_dir': '',
            'remote_access': False, 'terminal_access': False,
            'gamepad_access': False, 'speaker_access': False, 'sound_link': 'auto'}
ACTIONS = {'back', 'home', 'recents', 'power', 'wakeup', 'volume-up', 'volume-down', 'mute', 'play-pause',
           'next', 'previous', 'answer', 'hangup', 'camera', 'screenshot', 'pull-photo', 'apps', 'call',
           'calllog', 'dnd', 'hotspot', 'helper'}
HELPER = Path(__file__).resolve().parents[2] / 'helper.apk'
HERE = '@here'                  # «Espelhar aqui»: a tela inteira encaixada na barra
SOUND = '@sound'                # não é uma tela: o som do celular neste PC
CHOICES = {'sound_link': ('auto', 'usb', 'wifi', 'bluetooth')}
FLAGS = ('audio', 'turn_screen_off', 'free_resize', 'fullscreen', 'always_on_top', 'stay_awake', 'gpu_safe')


def settings_file():
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'eltob-link' / 'settings.json'


def mirror_args(settings, app='', label=''):
    limits = (['--memory-limit', str(settings['memory_limit'])] if settings['resource_limits']
              else ['--memory-limit', '0', '--cpu-limit', '0'])
    if app == SOUND:
        return ['sound', '--link', settings['sound_link'], *(['--gpu-safe'] if settings['gpu_safe'] else []), *limits]
    args = ['mirror', '--no-auto-pair']
    flags = [f for f in FLAGS if settings[f]]
    if app == HERE:             # a extensão posiciona a janela: nada que mude o tamanho dela
        args += ['--docked']
        flags = [f for f in flags if f not in ('fullscreen', 'free_resize', 'always_on_top')]
    elif app:
        args += ['--app', app, '--app-label', label or app]
    args += ['--' + f.replace('_', '-') for f in flags]
    args += ['--max-size', str(settings['max_size']), '--max-fps', str(settings['max_fps']),
             '--bit-rate', str(settings['bit_rate']), '--render-driver', settings['render_driver']]
    return args + limits


def scope_prefix(settings):
    """Teto duro do sistema para o espelhamento (memória, CPU, processos), sem usar swap.

    O watchdog do backend age antes, com mensagem; isto é a rede de segurança.
    """
    if not settings['resource_limits'] or not shutil.which('systemd-run'):
        return []
    return ['systemd-run', '--user', '--scope', '--quiet', '--collect', f'--unit=eltob-link-mirror-{uuid4().hex[:8]}',
            '-p', f"MemoryMax={settings['memory_limit'] + 256}M", '-p', 'MemorySwapMax=0',
            '-p', 'CPUQuota=300%', '-p', 'TasksMax=256', '--', 'nice', '-n', '5']


class Desk:
    def __init__(self, publish):
        self.publish = publish
        self.settings = dict(DEFAULTS)
        try:
            saved = json.loads(settings_file().read_text())
            self.settings.update({k: v for k, v in saved.items() if type(v) is type(DEFAULTS.get(k))})
        except (OSError, ValueError, AttributeError):
            pass
        self.mirrors, self.actions = {}, {}
        self.scope_broken = False
        self.seq = 0
        self.data = {'apps': [], 'calls': [], 'result': None, 'busy': [], 'dnd': None}
        try:
            self.data['apps'] = json.loads((data_dir() / 'apps-cache.json').read_text())['apps']
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.gnome = None
        source = Gio.SettingsSchemaSource.get_default()
        if source and source.lookup('org.gnome.desktop.notifications', True):
            self.gnome = Gio.Settings.new('org.gnome.desktop.notifications')
            self.gnome.connect('changed::show-banners', lambda *_: self.sync_dnd())
            self.gnome.get_boolean('show-banners')       # o GSettings só avisa depois da primeira leitura

    def start(self):
        self.publish('Settings', self.settings)
        self.publish_adb()
        self.publish_mirror()

    def set(self, key, value):
        if (key not in DEFAULTS or type(value) is not type(DEFAULTS[key])
                or value not in CHOICES.get(key, (value,))):
            raise ValueError(f'ajuste inválido: {key}')
        self.settings[key] = value
        path = settings_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent)
        with os.fdopen(fd, 'w') as f:
            json.dump(self.settings, f, indent=1)
        os.replace(tmp, path)
        self.publish('Settings', self.settings)
        if key == 'sync_dnd' and value:
            self.sync_dnd()

    def sync_dnd(self):
        if self.gnome and self.settings['sync_dnd']:
            self.action('dnd', ['off' if self.gnome.get_boolean('show-banners') else 'on'])

    # ---- espelhamento: um por app (e um para a tela inteira)

    def mirror(self, app='', label=''):
        if app in self.mirrors:
            return
        if app in ('', HERE):          # a tela do celular só se espelha uma vez: troca de lugar
            self.stop_mirror(HERE if app == '' else '')
        label = 'Som do celular' if app == SOUND else label
        info = {'app': app, 'label': label, 'state': 'searching', 'text': 'Procurando o celular…', 'hint': ''}
        self._spawn_mirror(info, [] if self.scope_broken else scope_prefix(self.settings))

    def _spawn_mirror(self, info, prefix):
        app, heard = info['app'], []

        def line(m):
            heard.append(True)
            if 'state' in m:
                info.update(state=m['state'], text=m.get('text', ''), hint=m.get('hint', ''))
            elif m.get('event') == 'warning':
                info.update(hint=m.get('hint', ''))
            else:
                return
            self.publish_mirror()

        def end():
            self.mirrors.pop(app, None)
            if prefix and not heard:          # o systemd recusou o escopo: segue só com o watchdog
                self.scope_broken = True
                self._spawn_mirror(info, [])
                return
            if info['state'] == 'error':
                self._report('mirror', False, info['text'], info['hint'])
            self.publish_mirror()
        args = mirror_args(self.settings, app, info['label'])
        self.mirrors[app] = (info, Run(args, line, end, prefix))
        self.publish_mirror()

    def stop_mirror(self, app=''):
        entry = self.mirrors.pop(app, None)
        if entry:
            entry[1].cancel()
            self.publish_mirror()

    def publish_mirror(self):
        self.publish('Mirror', [info for info, _run in self.mirrors.values()])

    # ---- ações curtas

    def _report(self, action, ok, text, hint='', path=''):
        self.seq += 1
        self.data['result'] = {'action': action, 'ok': ok, 'text': text, 'hint': hint, 'path': path,
                               'seq': self.seq, 'at': int(time.time())}
        self.publish_adb()

    def action(self, name, args=()):
        if name not in ACTIONS:
            raise ValueError(f'ação desconhecida: {name}')
        if name in self.actions:
            return
        cmd = ['action', name]
        if name in ('screenshot', 'pull-photo') and self.settings['capture_dir']:
            cmd += ['--dest', self.settings['capture_dir']]
        if name == 'helper':
            args = [str(HELPER)]           # o caminho nunca vem de quem chamou

        def line(m):
            event = m.get('event')
            if event == 'apps':
                self.data['apps'] = m['items']
            elif event == 'calls':
                self.data['calls'] = m['items']
            elif event == 'result':
                if 'dnd' in m:
                    self.data['dnd'] = m['dnd']
                quiet = name in ('apps', 'calllog') and m.get('ok')
                if not quiet:
                    self._report(name, bool(m.get('ok')), m.get('text', ''), m.get('hint', ''), m.get('path', ''))
                    return
            else:
                return
            self.publish_adb()

        def end():
            self.actions.pop(name, None)
            self.publish_adb()
        self.actions[name] = Run(cmd + ['--', *args], line, end)
        self.publish_adb()

    def publish_adb(self):
        self.data['busy'] = sorted(self.actions)
        self.publish('Desk', self.data)

    def close(self):
        for _info, run in self.mirrors.values():
            run.cancel()
        for run in self.actions.values():
            run.cancel()
        self.mirrors, self.actions = {}, {}
