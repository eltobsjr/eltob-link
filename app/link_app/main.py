"""Janela do Eltob Link (1100×700): o celular sempre à vista na lateral e as páginas ao lado."""
from pathlib import Path

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import model, pages, pages_hub, pages_media, pages_phone  # noqa: E402
from .client import Client  # noqa: E402
from .widgets import badge, box, button, buttons, card, clear, label, row, two_lines  # noqa: E402

APP_ID = 'io.github.eltobsjr.Link.Window'
CSS = Path(__file__).resolve().parents[1] / 'style.css'


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Eltob Link', default_width=1100, default_height=700)
        self.add_css_class('link')
        self.state = None
        self.current = 'inicio'

        self.tabs, self.counts = {}, {}
        self.phone = box()
        self.phone_drawn = None
        nav = box(spacing=4)
        for name, text, icon in model.NAV:
            count = label('', 'link-count', valign=Gtk.Align.CENTER, visible=False)
            tab = Gtk.ToggleButton(child=row(Gtk.Image.new_from_icon_name(icon), label(text, hexpand=True), count))
            tab.connect('clicked', lambda _b, n=name: self.show_page(n))
            if name == 'ajustes':
                nav.append(box(vexpand=True))
            nav.append(tab)
            self.tabs[name], self.counts[name] = tab, count
        nav.set_vexpand(True)
        side = box(self.phone, nav, css='link-side', hexpand=False)     # sem isto ela estica conforme a página
        side.set_size_request(232, -1)

        self.title_label = label('', 'link-title')
        self.subtitle_label = label('', 'link-meta')
        self.badge_slot = row()
        self.tools_slot = row()
        header = Gtk.WindowHandle(child=row(
            box(self.title_label, self.subtitle_label, spacing=0, hexpand=True), self.tools_slot, self.badge_slot,
            Gtk.WindowControls(side=Gtk.PackType.END, valign=Gtk.Align.CENTER), spacing=12, css='link-head'))

        self.stack = Gtk.Stack(vexpand=True, hexpand=True, vhomogeneous=False, hhomogeneous=False)
        self.messages = pages_phone.Messages(self)
        self.calls = pages_phone.Calls(self)
        conversations = pages_hub.Group(self, 'Conversas', [
            ('tudo', 'Tudo', self.messages, 'Mensagens, avisos e ligações em um lugar'),
            ('sms', 'SMS', self.messages, 'SMS do celular'),
            ('avisos', 'Avisos', pages_phone.Notices(self), 'Notificações do celular'),
            ('ligacoes', 'Ligações', self.calls, 'Pela Depuração por Wi-Fi')],
            on_part=lambda part: setattr(self.messages, 'show_all', part == 'tudo'))
        files = pages_hub.Group(self, 'Arquivos e fotos', [
            ('arquivos', 'Arquivos', pages_media.Files(self), 'Entre o PC e o celular'),
            ('fotos', 'Fotos', pages_media.Photos(self), 'As mais recentes do celular')])
        self.pages = {'inicio': pages.Home(self), 'conversas': conversations, 'arquivos': files,
                      'celular': pages_hub.Phone(self), 'pc': pages_hub.ThisPc(self),
                      'ajustes': pages.Settings(self), 'pareamento': pages.Pairing(self)}
        conversations.name, files.name = 'conversas', 'arquivos'
        self.drawn = {}           # página -> dados com que foi desenhada
        self.asked = None         # página para a qual os dados já foram pedidos
        self.result_seq = None
        for name, page in self.pages.items():
            self.stack.add_named(page, name)

        main = box(header, self.stack, spacing=12, hexpand=True, css='link-body')
        self.toasts = Adw.ToastOverlay(child=row(side, main, spacing=0))
        self.set_content(self.toasts)
        self.client = Client(self.refresh, self.toast)
        self.show_page('inicio')

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def show_page(self, name, part=''):
        name, old = model.route(name)
        if name not in self.pages:
            return
        self.current = name
        if isinstance(self.pages[name], pages_hub.Group):
            self.pages[name].select(part or old or self.pages[name].current)
        marked = 'ajustes' if name == 'pareamento' else name
        for key, tab in self.tabs.items():
            tab.set_active(key == marked)
        self.stack.set_visible_child_name(name)
        self.asked = None
        self.refresh()

    def refresh(self):
        client = getattr(self, 'client', None)
        if client is None:
            return
        self.state = client.get('State')
        page = self.pages[self.current]
        signature = page.signature()
        if self.drawn.get(self.current) != signature:
            self.drawn[self.current] = signature
            page.update()
        if self.state and self.asked != self.current:
            self.asked = self.current
            page.opened()
        self.show_result()
        self.show_side()
        clear(self.tools_slot)
        if getattr(page, 'tools', None):
            self.tools_slot.append(page.tools)
        title, subtitle, tag = page.heading()
        self.title_label.set_label(title)
        self.subtitle_label.set_label(subtitle)
        clear(self.badge_slot)
        if tag:
            self.badge_slot.append(badge(*tag))

    def show_side(self):
        """O celular, sempre à vista, e os números do menu."""
        state = self.state
        client = self.client
        used = sum(bool((client.get(k) or {}).get('client')) for k in ('Remote', 'Terminal', 'Gamepad'))
        for name, value in (('conversas', (state or {}).get('notification_count', 0)), ('pc', used)):
            self.counts[name].set_label(str(value))
            self.counts[name].set_visible(bool(value))
        kind = model.status(state)
        dev = (state or {}).get('device') or {}
        signature = kind, dev.get('name'), dev.get('battery'), dev.get('signal'), dev.get('network_type'), model.subtitle(state)
        if signature == self.phone_drawn:
            return
        self.phone_drawn = signature
        clear(self.phone)
        online = kind in ('connected', 'no_adb')
        head = two_lines(model.device_name(state), model.subtitle(state),
                         lead=Gtk.Image(icon_name='phone-symbolic', pixel_size=22))
        parts = [head]
        if online:
            signal, extra = model.signal(state)
            battery = dev.get('battery')
            parts.append(row(badge('—' if battery is None else f'{battery}%', 'ok'),
                             badge(' · '.join(filter(None, [f'{signal} {extra}'.strip()])), ''), spacing=4))
            parts.append(buttons(button('Enviar', self.pick_files, icon='document-send-symbolic'),
                                 button('Tocar', lambda: client.call('Ring'), icon='preferences-system-notifications-symbolic')))
        elif kind == 'no_device':
            parts.append(button('Parear', lambda: self.show_page('pareamento'), 'primary'))
        else:
            parts.append(button('Procurar', lambda: client.call('Refresh'), 'primary'))
        self.phone.append(card('', *parts))

    def open_thread(self, thread, name):
        self.show_page('conversas', 'sms')
        self.messages.open(thread, name)

    def dial(self, number):
        self.show_page('conversas', 'ligacoes')
        self.calls.number.set_text(number)

    def show_result(self):
        """Avisa o resultado de cada ação do adb, uma vez."""
        result = (self.client.get('Desk') or {}).get('result')
        seq = result['seq'] if result else 0
        if self.result_seq is not None and result and seq != self.result_seq and result['text']:
            self.toast(result['text'])
        if self.client.raw('Desk') is not None:
            self.result_seq = seq

    def mirror(self, app='', name=''):
        self.client.call('Mirror', '(ss)', app, name)
        self.show_page('celular')

    def send_files(self, paths):
        if paths:
            self.client.call('SendFiles', '(as)', paths, done=lambda: self.toast(f'{len(paths)} arquivo(s) enviado(s)'))

    def confirm(self, heading, body, action):
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response('cancel', 'Cancelar')
        dialog.add_response('ok', 'Confirmar')
        dialog.set_response_appearance('ok', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect('response', lambda _d, r: action() if r == 'ok' else None)
        dialog.present(self)

    def paste(self):
        clipboard = self.get_clipboard()

        def read(source, result):
            try:
                text = source.read_text_finish(result)
            except GLib.Error:
                text = None
            self.client.call('SendText', '(s)', text or '', done=lambda: self.toast('Texto enviado ao celular'))
        clipboard.read_text_async(None, read)

    def pick_files(self):
        def chosen(dialog, result):
            try:
                files = dialog.open_multiple_finish(result)
            except GLib.Error:
                return
            paths = [files.get_item(i).get_path() for i in range(files.get_n_items())]
            self.send_files([p for p in paths if p])
        dialog = Gtk.FileDialog(title='Enviar para o celular', initial_folder=Gio.File.new_for_path(GLib.get_home_dir()))
        dialog.open_multiple(self, None, chosen)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        if CSS.exists():
            provider = Gtk.CssProvider()
            provider.load_from_path(str(CSS))
            # acima do ~/.config/gtk-4.0/gtk.css: as classes link-* são só nossas
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        self.window = self.window or Window(self)
        if '--page' in args[:-1]:
            self.window.show_page(args[args.index('--page') + 1])
        self.window.present()
        return 0


def main(argv):
    return App().run(argv)
