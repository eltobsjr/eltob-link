"""As seções que juntam várias páginas (Conversas, Arquivos e fotos), o Celular e o Este PC."""
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from gi.repository import Gio, GLib, Gtk

from . import model, terminal
from .pages import Page, columns
from .pages_desk import action
from .pages_phone import entry
from .widgets import avatar, box, button, buttons, card, clear, clickable, grow, label, row, two_lines

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'remote'))
import terminal_lib as term  # noqa: E402


class Group(Gtk.Box):
    """Uma seção com partes: um seletor no cabeçalho troca a página mostrada."""

    def __init__(self, app, title, parts, on_part=None):
        """`parts`: [(nome, rótulo, página, subtítulo)]."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, hexpand=True, vexpand=True)
        self.app, self.title, self.on_part = app, title, on_part
        self.parts = {name: (page, subtitle) for name, _text, page, subtitle in parts}
        self.current = parts[0][0]
        self.stack = Gtk.Stack(vexpand=True, hexpand=True, vhomogeneous=False, hhomogeneous=False)
        for page in {id(p): p for p, _s in self.parts.values()}.values():
            self.stack.add_child(page)
        self.append(self.stack)
        self.tools = row(spacing=4, css='link-seg', valign=Gtk.Align.CENTER)
        self.tabs = {}
        first = None
        for name, text, _page, _subtitle in parts:
            tab = Gtk.ToggleButton(label=text, group=first)
            first = first or tab
            tab.connect('clicked', lambda _b, n=name: self.app.show_page(self.name, n))
            self.tools.append(tab)
            self.tabs[name] = tab
        self.name = ''
        self.select(self.current)

    @property
    def page(self):
        return self.parts[self.current][0]

    def select(self, part):
        if part in self.parts:
            self.current = part
        if self.on_part:
            self.on_part(self.current)
        self.tabs[self.current].set_active(True)
        self.stack.set_visible_child(self.page)

    def heading(self):
        return self.title, self.parts[self.current][1], model.BADGES.get(model.status(self.app.state))

    def signature(self):
        return self.current, self.page.signature()

    def update(self):
        self.page.update()

    def opened(self):
        self.page.opened()


class Phone(Page):
    """O celular: espelhar e comandar à esquerda, apps à direita. O campo de busca fica no lugar."""

    keys = ('State', 'Desk', 'Mirror')

    def __init__(self, app):
        super().__init__(app)

        def act(text, name, css=''):
            return button(text, action(app, name), css)

        self.status = label('', 'link-meta', wrap=True, halign=Gtk.Align.CENTER)
        screen_face = box(Gtk.Image(icon_name='phone-symbolic', pixel_size=32), self.status, css='link-screen',
                          valign=Gtk.Align.FILL)
        for child in (screen_face.get_first_child(), screen_face.get_last_child()):
            child.set_vexpand(True)
        screen_face.get_first_child().set_valign(Gtk.Align.END)
        screen_face.get_last_child().set_valign(Gtk.Align.START)
        self.mirrors = box(spacing=4)
        screen = card('Tela', grow(screen_face), self.mirrors,
                      buttons(act('Voltar', 'back'), act('Início', 'home'), act('Recentes', 'recents')),
                      buttons(act('Volume −', 'volume-down'), act('Volume +', 'volume-up'), act('Ligar/desligar', 'power')),
                      buttons(act('Captura', 'screenshot'), act('Câmera', 'camera'), act('Última foto', 'pull-photo')))
        screen.set_size_request(320, -1)

        self.search = entry('Procurar app')
        self.search.connect('changed', lambda *_: self.fill_apps())
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8, row_spacing=8,
                                max_children_per_line=5, min_children_per_line=3, homogeneous=True,
                                valign=Gtk.Align.START)
        self.note = label('', 'link-meta')
        scroll = Gtk.ScrolledWindow(child=self.grid, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        apps = card('Apps', row(self.search, button('', action(app, 'apps'), icon='view-refresh-symbolic')),
                    self.note, scroll)
        self.dnd = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.dnd_handler = self.dnd.connect('notify::active', lambda w, _p: app.client.call(
            'Action', '(sas)', 'dnd', ['on' if w.get_active() else 'off']))
        extra = card('No celular',
                     two_lines('Ponto de acesso', 'Usar a internet dele', act('Abrir', 'hotspot')),
                     two_lines('Não perturbe', 'No celular', self.dnd))
        right = box(grow(apps), extra, hexpand=True)
        self.content = row(screen, right, vexpand=True)
        self.body.set_vexpand(True)

    def heading(self):
        return 'Celular', 'Espelhar a tela e abrir apps em janelas', model.BADGES.get(model.status(self.app.state))

    def opened(self):
        if model.adb_ready(self.app.state) and not (self.app.client.get('Desk') or {}).get('apps'):
            self.app.client.call('Action', '(sas)', 'apps', [])

    def update(self):
        if not model.adb_ready(self.app.state):
            clear(self.body)
            self.need_adb()
            return
        self.keep(self.content)
        desk = self.app.client.get('Desk') or {}
        mirrors = self.app.client.get('Mirror') or []
        clear(self.mirrors)
        for m in mirrors:
            self.mirrors.append(two_lines(m['label'] or 'Tela inteira', ' · '.join(filter(None, [m['text'], m['hint']])),
                                          button('Encerrar', lambda a=m['app']: self.app.client.call('StopMirror', '(s)', a),
                                                 'danger', valign=Gtk.Align.CENTER)))
        full = any(m['app'] in ('', '@here') for m in mirrors)
        if not full:
            self.mirrors.append(button('Espelhar a tela', lambda: self.app.mirror(), 'primary', icon='phone-symbolic'))
        self.status.set_label('Espelhando numa janela' if mirrors else 'Parada')
        with self.dnd.handler_block(self.dnd_handler):
            self.dnd.set_active(bool(desk.get('dnd')))
        self.fill_apps()

    def fill_apps(self):
        clear(self.grid)
        desk = self.app.client.get('Desk') or {}
        running = {m['app'] for m in self.app.client.get('Mirror') or []}
        apps = [a for a in desk.get('apps', []) if model.matches(self.search.get_text(), a['label'], a['pkg'])]
        apps.sort(key=lambda a: (a.get('system', False), a['label'].casefold()))
        self.note.set_label('Lendo os apps do celular (até 15 s)…' if 'apps' in desk.get('busy', [])
                            else f'{len(apps)} apps')
        for a in apps[:90]:
            mark = avatar(a['label'][:1].upper())
            mark.set_halign(Gtk.Align.CENTER)
            child = box(mark, label(a['label'], 'link-name', halign=Gtk.Align.CENTER),
                        label('Aberto' if a['pkg'] in running else ' ', 'link-meta', halign=Gtk.Align.CENTER),
                        spacing=4, css='link-app')
            self.grid.append(clickable(child, lambda a=a: self.app.mirror(a['pkg'], a['label']), 'link-tile'))


def background(work, done):
    """Roda fora do laço da janela (tmux e tailscale são processos) e entrega o resultado nele."""
    def run():
        try:
            result = work(), None
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            result = None, str(error)
        GLib.idle_add(lambda: done(*result) and False)
    threading.Thread(target=run, daemon=True).start()


def tailscale_address():
    if not shutil.which('tailscale'):
        return ''
    out = subprocess.run(['tailscale', 'ip', '-4'], capture_output=True, text=True, timeout=5)
    return out.stdout.split()[0] if out.returncode == 0 and out.stdout.split() else ''


class ThisPc(Page):
    """O que o celular pode fazer neste PC, e as sessões de terminal dos dois lados."""

    keys = ('State', 'Remote', 'Terminal', 'Gamepad')

    def __init__(self, app):
        super().__init__(app)
        self.sessions, self.address, self.failed = [], '', ''
        self.viewing, self.pane = '', None          # sessão aberta dentro da janela

    def heading(self):
        subtitle = f'Terminal «{self.viewing}»' if self.viewing else 'O que o celular pode fazer aqui'
        return 'Este PC', subtitle, model.BADGES.get(model.status(self.app.state))

    def opened(self):
        self.load()
        background(tailscale_address, self.got_address)

    def got_address(self, address, _error):
        if address != self.address:
            self.address = address or ''
            self.update()

    def load(self):
        background(term.sessions, self.got_sessions)

    def got_sessions(self, sessions, error):
        self.sessions, self.failed = sessions or [], error or ''
        self.update()

    def toggle(self, key, on, title):
        out = Gtk.Switch(active=on, valign=Gtk.Align.CENTER, tooltip_text=title)
        out.connect('notify::active', lambda w, _p: self.app.client.call(
            'SetSetting', '(ss)', key, json.dumps(w.get_active())))
        return out

    def update(self):
        if not self.viewing:
            super().update()
        elif self.pane.get_parent() is not self.body:       # redesenhar tiraria o foco do terminal
            clear(self.body)
            name = self.viewing
            self.body.set_vexpand(True)
            self.body.append(row(button('Voltar', self.leave, icon='go-previous-symbolic'), box(hexpand=True),
                                 button('Abrir separado', lambda: self.open_outside(name),
                                        icon='window-new-symbolic')))
            self.body.append(self.pane)

    def view(self, name):
        self.viewing = name
        self.pane = terminal.Terminal(term.tmux('attach-session', '-t', f'={name}'), self.leave)
        self.update()
        self.app.refresh()

    def open_outside(self, name):
        if self.viewing:
            self.leave()
        self.open(name)

    def leave(self):
        self.pane.close()
        self.viewing, self.pane = '', None
        self.update()
        self.load()
        self.app.refresh()

    def switch_all(self, widget, _param):
        try:
            term.hook(widget.get_active())
        except OSError as error:
            self.app.toast(f'Não consegui mudar o arquivo do shell: {error.strerror}')
            return
        self.app.toast('Vale para os terminais abertos a partir de agora' if widget.get_active() else
                       'Os próximos terminais abrem sem o tmux')

    def build(self):
        remote = self.app.client.get('Remote') or {}
        access = self.app.client.get('Terminal') or {}
        seen = remote.get('error') or (f"{remote['client']} está vendo a tela agora" if remote.get('client') else
                                       'Ninguém vendo agora. O GNOME avisa enquanto ele vê.')
        screen = card('Tela do PC no celular',
                      two_lines('Acesso pelo celular', 'Ver, controlar e usar de 2ª tela',
                                self.toggle('remote_access', bool(remote.get('on')), 'Acesso pelo celular')),
                      label(seen, 'link-meta', wrap=True))
        used = access.get('error') or (f"{access['client']} está com um terminal aberto" if access.get('client') else
                                       'Só o celular pareado entra, mesmo com o PC bloqueado.')
        every = Gtk.Switch(active=term.hooked(), valign=Gtk.Align.CENTER, tooltip_text='Todos os terminais')
        every.connect('notify::active', self.switch_all)
        shell = card('Terminal no celular',
                     two_lines('Terminal pelo celular', 'Comandos neste PC',
                               self.toggle('terminal_access', bool(access.get('on')), 'Terminal pelo celular')),
                     label(used, 'link-meta', wrap=True),
                     two_lines('Todos os terminais', 'Os novos já abrem no tmux', every))
        gamepad = self.app.client.get('Gamepad') or {}
        playing = gamepad.get('error') or (f"{gamepad['client']} é o controle agora" if gamepad.get('client') else
                                           'No app: «Controle de jogo». Aparece como um controle de Xbox.')
        controller = card('Celular como controle',
                          two_lines('Controle de jogo', 'Jogar neste PC',
                                    self.toggle('gamepad_access', bool(gamepad.get('on')), 'Controle de jogo')),
                          label(playing, 'link-meta', wrap=True))
        away = card('Fora de casa', two_lines('Tailscale', self.address,
                                              button('Copiar', self.copy_address, valign=Gtk.Align.CENTER)),
                    label('No app do celular, adicione este endereço em «Adicionar pelo IP».', 'link-meta', wrap=True)
                    ) if self.address else None
        rows = []
        for s in self.sessions:
            detail = f"{s['command']} · {s['path']}" + (' · rodando' if s['running'] else '')
            rows.append(two_lines(s['name'], detail, row(
                button('Ver aqui', lambda n=s['name']: self.view(n), valign=Gtk.Align.CENTER) if terminal.Vte else None,
                button('', lambda n=s['name']: self.open(n), icon='window-new-symbolic', valign=Gtk.Align.CENTER,
                       tooltip_text='Abrir em terminal separado'),
                button('', lambda n=s['name']: self.kill(n), 'danger', icon='window-close-symbolic',
                       valign=Gtk.Align.CENTER, tooltip_text='Encerrar'), spacing=4)))
        empty = self.failed or 'Nenhuma sessão do tmux aberta.'
        listed = box(*(rows or [label(empty, 'link-meta', wrap=True)]), spacing=4)
        sessions = card('Sessões de terminal',
                        grow(Gtk.ScrolledWindow(child=listed, hscrollbar_policy=Gtk.PolicyType.NEVER)),
                        buttons(button('Nova sessão', self.new, 'primary', icon='utilities-terminal-symbolic'),
                                button('Atualizar', self.load, icon='view-refresh-symbolic')),
                        meta=f'{len(self.sessions)} abertas' if len(self.sessions) != 1 else '1 aberta')
        self.body.set_vexpand(True)
        self.body.append(columns(box(screen, controller, shell, away), box(grow(sessions))))

    def copy_address(self):
        self.app.get_clipboard().set(self.address)
        self.app.toast('Endereço copiado')

    def open(self, name):
        command = model.terminal_command(term.tmux('attach-session', '-t', f'={name}'), shutil.which)
        if not command:
            self.app.toast(f'Não achei um terminal. Rode: tmux attach -t {name}')
            return
        try:
            Gio.Subprocess.new(command, Gio.SubprocessFlags.NONE)
        except GLib.Error as error:
            self.app.toast(error.message)

    def new(self):
        def done(name, error):
            if error:
                self.app.toast(error)
            else:
                (self.view if terminal.Vte else self.open)(name)
                self.load()
        background(term.create, done)

    def kill(self, name):
        def done(_result, error):
            if error:
                self.app.toast(error)
            self.load()
        self.app.confirm(f'Encerrar «{name}»?', 'O que estiver rodando nela é interrompido.',
                         lambda: background(lambda: term.kill(name), done))
