"""Os Ajustes em abas e as quatro páginas do PC no celular: 2ª tela, controle de jogo, terminal e caixa de som."""
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from gi.repository import Gio, GLib, Gtk

from . import model, terminal
from .pages import Page
from .widgets import badge, box, button, buttons, card, clear, clickable, fixed, grow, label, row, scrolled, switch, two_lines

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'remote'))
import terminal_lib as term  # noqa: E402


class Group(Gtk.Box):
    """Uma seção com partes: um seletor no cabeçalho troca a página mostrada."""

    def __init__(self, app, title, parts):
        """`parts`: [(nome, rótulo, página, subtítulo)]."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, hexpand=True, vexpand=True)
        self.app, self.title = app, title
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


class Access(Page):
    """Base das páginas do que o celular pode fazer neste PC: o interruptor e quem está usando."""
    service = setting = title = idle = busy = ''

    def toggle(self, key, on, title):
        return switch(on, title, lambda value: self.app.client.call('SetSetting', '(ss)', key, json.dumps(value)))

    def access(self, title, idle, busy):
        """Uma linha: o que faz, quem está usando ou o erro, e o interruptor."""
        data = self.app.client.get(self.service) or {}
        text = data.get('error') or (busy.format(data['client']) if data.get('client') else idle)
        line = two_lines(title, text, self.toggle(self.setting, bool(data.get('on')), title))
        line.set_tooltip_text(text)
        return line

    def on_badge(self):
        on = (self.app.client.get(self.service) or {}).get('on')
        return ('Ligado', 'ok') if on else ('Desligado', 'warn')


class SecondScreen(Access):
    keys = ('State', 'Remote')
    service, setting = 'Remote', 'remote_access'

    def __init__(self, app):
        super().__init__(app)
        self.address = ''

    def heading(self):
        return 'Tela e 2ª tela', 'O celular vê o PC, ou vira mais um monitor', self.on_badge()

    def opened(self):
        background(tailscale_address, self.got_address)

    def got_address(self, address, _error):
        if address != self.address:
            self.address = address or ''
            self.update()

    def choice(self, section, title, text, sign, where):
        picture = row(Gtk.Image(icon_name='video-display-symbolic', pixel_size=40), label(sign, 'link-figure'),
                      Gtk.Image(icon_name='phone-symbolic', pixel_size=40), spacing=16, halign=Gtk.Align.CENTER,
                      valign=Gtk.Align.CENTER)
        return card(section, label(title, 'link-title'), label(text, 'link-meta', wrap=True),
                    box(grow(picture), css='link-screen'), label(where, 'link-hint', wrap=True))

    def build(self):
        away = card('Fora de casa', two_lines(
            'Tailscale', f'{self.address} · adicione no app em «Adicionar pelo IP»',
            button('Copiar', self.copy_address, valign=Gtk.Align.CENTER))) if self.address else None
        how = card('Como funciona',
                   two_lines('Posição do monitor', 'Muda em Configurações → Telas',
                             button('Abrir', self.displays, valign=Gtk.Align.CENTER)),
                   two_lines('Bloqueio', 'Com o PC bloqueado, o GNOME encerra a transmissão'))
        self.body.set_vexpand(True)
        for child in (
                card('', self.access('Permitir tela e 2ª tela', 'Só o celular pareado. Ninguém conectado agora.',
                                     '{} está vendo a tela')),
                buttons(self.choice('Espelhar', 'Tela do PC', 'O celular mostra um monitor que você já tem, para ver e '
                                    'controlar.', '=', 'No app: Início → «Tela do PC»'),
                        self.choice('Estender', 'Segunda tela', 'O PC ganha um monitor novo, do formato do celular.',
                                    '+', 'No app: Início → «Segunda tela»')),
                away, grow(how)):
            if child:
                self.body.append(child)

    def displays(self):
        try:
            Gio.Subprocess.new(['gnome-control-center', 'display'], Gio.SubprocessFlags.NONE)
        except GLib.Error as error:
            self.app.toast(error.message)

    def copy_address(self):
        self.app.get_clipboard().set(self.address)
        self.app.toast('Endereço copiado')


class GamepadPage(Access):
    """À esquerda o acesso e o passo a passo; à direita os botões acendem conforme o celular aperta."""
    keys = ('State', 'Gamepad', 'GamepadState')
    service, setting = 'Gamepad', 'gamepad_access'

    def __init__(self, app):
        super().__init__(app)
        self.marks, self.drawn_left = {}, None
        self.left = box()

        def mark(name, text, css='link-pad'):
            out = Gtk.Label(label=text, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            out.set_css_classes(css.split())
            self.marks[name] = (out, css.split())
            return out
        shoulders = row(mark('lt', 'LT'), mark('lb', 'LB'), box(hexpand=True), mark('rb', 'RB'), mark('rt', 'RT'))
        self.stick = Gtk.Fixed(width_request=88, height_request=88, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.stick.add_css_class('link-stick')
        self.knob = box(css='link-knob')
        self.knob.set_size_request(40, 40)
        self.stick.put(self.knob, 24, 24)
        face_buttons = Gtk.Grid(row_spacing=4, column_spacing=4, valign=Gtk.Align.CENTER)
        for name, column, line in (('y', 1, 0), ('x', 0, 1), ('b', 2, 1), ('a', 1, 2)):
            face_buttons.attach(mark(name, name.upper(), 'link-pad round'), column, line, 1, 1)
        pad = row(self.stick, box(hexpand=True), face_buttons, css='link-padarea', valign=Gtk.Align.CENTER, vexpand=True)
        test = fixed(card('Teste dos botões', shoulders, pad,
                          label('Acende o que o celular apertar.', 'link-meta', wrap=True)), 340)
        self.left.set_hexpand(True)
        self.content = row(self.left, test, vexpand=True)
        self.body.set_vexpand(True)

    def heading(self):
        return 'Controle de jogo', 'O celular vale como um controle de Xbox', self.on_badge()

    def update(self):
        self.keep(self.content)
        self.light()
        client = self.app.client
        data = client.get('Gamepad') or {}
        signature = client.raw('Gamepad'), model.device_name(self.app.state)
        if signature == self.drawn_left:          # apertar um botão não redesenha o resto
            return
        self.drawn_left = signature
        clear(self.left)
        playing = data.get('client')
        now = two_lines(playing, 'Controle 1 · Eltob Link Controle', badge('Jogando', 'ok'),
                        Gtk.Image(icon_name='input-gaming-symbolic', pixel_size=22)) if playing else \
            label('Nenhum celular jogando agora.', 'link-meta')
        steps_card = card('No celular',
                          two_lines('1. Toque em «Controle de jogo»', 'No Início do app'),
                          two_lines('2. Deite o celular', 'Dois analógicos, direcional e botões'),
                          two_lines('3. L3 e R3', 'Dois toques num analógico'))
        for child in (card('', self.access('Permitir controle de jogo', 'Só o celular pareado.',
                                           '{} é o controle agora')), card('Agora', now), grow(steps_card)):
            self.left.append(child)

    def light(self):
        state = self.app.client.get('GamepadState') or {}
        down = set(state.get('down') or [])
        for name, (widget, css) in self.marks.items():
            widget.set_css_classes([*css, 'on'] if name in down else css)
        self.stick.move(self.knob, 24 + 24 * (state.get('x') or 0), 24 + 24 * (state.get('y') or 0))


class SpeakerPage(Access):
    """Os dois sentidos lado a lado; só um toca por vez."""
    keys = ('State', 'Speaker', 'SpeakerState', 'Mirror', 'Settings')
    service, setting = 'Speaker', 'speaker_access'
    ROUTES = (('auto', 'Automática'), ('usb', 'USB'), ('wifi', 'Wi-Fi'), ('bluetooth', 'Bluetooth'))

    def heading(self):
        return 'Caixa de som', 'O som do PC no celular, ou o do celular no PC', self.on_badge()

    def build(self):
        client = self.app.client
        data = client.get('Speaker') or {}
        playing = data.get('client')
        now = two_lines(playing, model.sound_detail(client.get('SpeakerState')) or 'Conectado', badge('Tocando', 'ok'),
                        Gtk.Image(icon_name='audio-speakers-symbolic', pixel_size=22)) if playing else \
            label('Nenhum celular tocando agora.', 'link-meta')
        there = card('Som do PC no celular', now,
                     two_lines('1. Toque em «Caixa de som»', 'No Início do app'),
                     two_lines('2. Toque em «Começar»', 'O PC para de tocar e o celular assume'),
                     two_lines('Volume e saída', 'O celular aparece nas saídas de som do GNOME',
                               button('Abrir', self.sound_settings, valign=Gtk.Align.CENTER)))
        here = next((m for m in client.get('Mirror') or [] if m['app'] == '@sound'), None)
        if here:
            action = button('Parar', lambda: client.call('StopMirror', '(s)', '@sound'), 'danger')
        else:
            action = button('Tocar aqui', lambda: client.call('Mirror', '(ss)', '@sound', ''), 'primary',
                            icon='audio-speakers-symbolic')
        text = ' · '.join(filter(None, [here['text'], here['hint']])) if here else 'O celular fica mudo e tudo o que tocar nele sai no PC.'
        route = (client.get('Settings') or {}).get('sound_link', 'auto')
        names = [name for _key, name in self.ROUTES]
        choose = Gtk.DropDown.new_from_strings(names)
        choose.set_valign(Gtk.Align.CENTER)
        choose.set_selected([key for key, _name in self.ROUTES].index(route))
        choose.connect('notify::selected', lambda w, _p: client.call(
            'SetSetting', '(ss)', 'sound_link', json.dumps(self.ROUTES[w.get_selected()][0])))
        back = card('Som do celular no PC', label(text, 'link-meta', wrap=True), action,
                    two_lines('Conexão', 'Vale na próxima vez', choose))
        routes = card('Qual conexão usar',
                      two_lines('USB', 'O menor atraso · pede a Depuração USB'),
                      two_lines('Wi-Fi', 'Atraso baixo · melhor em 5 GHz e perto do roteador'),
                      two_lines('Bluetooth', 'Atraso maior · bom para música, sem Wi-Fi'))
        self.body.set_vexpand(True)
        self.body.append(card('', self.access('Permitir caixa de som', 'Só o celular pareado.', '{} é a caixa de som agora')))
        self.body.append(buttons(there, back))
        self.body.append(grow(routes))

    def sound_settings(self):
        try:
            Gio.Subprocess.new(['gnome-control-center', 'sound'], Gio.SubprocessFlags.NONE)
        except GLib.Error as error:
            self.app.toast(error.message)


class TerminalPage(Access):
    """As sessões à esquerda; a escolhida, dentro da janela, à direita."""
    keys = ('State', 'Terminal')
    service, setting = 'Terminal', 'terminal_access'

    def __init__(self, app):
        super().__init__(app)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.sessions, self.failed = [], ''
        self.viewing, self.pane = '', None          # sessão aberta dentro da janela
        self.switches, self.list = box(spacing=4), box(spacing=4)
        self.count = label('', 'link-meta')
        sessions = card('', row(label('SESSÕES', 'link-section', hexpand=True), self.count),
                        scrolled(self.list),
                        buttons(button('Nova sessão', self.new, 'primary', icon='utilities-terminal-symbolic'),
                                button('', self.load, icon='view-refresh-symbolic', tooltip_text='Atualizar')))
        left = fixed(box(card('', self.switches), grow(sessions)), 280)
        self.view_box = box(hexpand=True)
        self.content = row(left, self.view_box, vexpand=True)
        self.body.set_vexpand(True)
        self.draw_view()

    def heading(self):
        return 'Terminal', 'Os terminais do PC, aqui e no celular', model.BADGES.get(model.status(self.app.state))

    def opened(self):
        self.load()

    def load(self):
        background(term.sessions, self.got_sessions)

    def got_sessions(self, sessions, error):
        self.sessions, self.failed = sessions or [], error or ''
        self.update()

    def update(self):
        self.keep(self.content)
        clear(self.switches)
        every = switch(term.hooked(), 'Todos os terminais', self.switch_all)
        self.switches.append(self.access('Permitir no celular', 'Mesmo com o PC bloqueado', '{} está num terminal'))
        self.switches.append(two_lines('Todos os terminais', 'Os novos já abrem no tmux', every))
        clear(self.list)
        for s in self.sessions:
            detail = f"{s['command']} · {s['path']}" + (' · rodando' if s['running'] else '')
            choose = clickable(two_lines(s['name'], detail), lambda n=s['name']: self.choose(n))
            choose.set_css_classes(['link-item', 'on'] if s['name'] == self.viewing else ['link-item'])
            choose.set_hexpand(True)
            choose.set_tooltip_text(detail)
            self.list.append(row(choose, button('', lambda n=s['name']: self.kill(n), 'danger',
                                                icon='window-close-symbolic', valign=Gtk.Align.CENTER,
                                                tooltip_text='Encerrar'), spacing=4))
        if not self.sessions:
            self.list.append(label(self.failed or 'Nenhuma sessão do tmux aberta.', 'link-meta', wrap=True))
        self.count.set_label(f'{len(self.sessions)} abertas' if len(self.sessions) != 1 else '1 aberta')

    def draw_view(self):
        clear(self.view_box)
        if not self.viewing:
            empty = label('Escolha uma sessão ao lado, ou abra uma nova.', 'link-meta', halign=Gtk.Align.CENTER,
                          valign=Gtk.Align.CENTER, vexpand=True)
            self.view_box.append(grow(card('Terminal', empty)))
            return
        name = self.viewing
        foot = row(label('Ctrl+Shift+C copia · Ctrl+Shift+V cola', 'link-meta', hexpand=True),
                   button('Abrir separado', lambda: self.open_outside(name), icon='window-new-symbolic'))
        self.view_box.append(grow(card(name, self.pane, foot)))

    def choose(self, name):
        if not terminal.Vte:                      # sem o VTE só dá para abrir fora
            self.open(name)
        elif name != self.viewing:
            self.view(name)

    def view(self, name):
        if self.pane:
            self.pane.close()
        self.viewing = name
        self.pane = terminal.Terminal(term.tmux('attach-session', '-t', f'={name}'), self.leave)
        self.draw_view()
        self.update()

    def open_outside(self, name):
        self.leave()
        self.open(name)

    def leave(self):
        if self.pane:
            self.pane.close()
        self.viewing, self.pane = '', None
        self.draw_view()
        self.load()

    def switch_all(self, on):
        try:
            term.hook(on)
        except OSError as error:
            self.app.toast(f'Não consegui mudar o arquivo do shell: {error.strerror}')
            return
        self.app.toast('Vale para os terminais abertos a partir de agora' if on else
                       'Os próximos terminais abrem sem o tmux')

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
