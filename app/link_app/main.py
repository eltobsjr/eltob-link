"""Janela do Eltob Link (980×640): menu lateral, cabeçalho de status e páginas."""
from pathlib import Path

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import model, pages, pages_desk, pages_media, pages_phone  # noqa: E402
from .client import Client  # noqa: E402
from .widgets import badge, box, clear, label, row  # noqa: E402

APP_ID = 'io.github.eltobsjr.Link.Window'
CSS = Path(__file__).resolve().parents[1] / 'style.css'


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Eltob Link', default_width=980, default_height=640)
        self.add_css_class('link')
        self.state = None
        self.current = 'inicio'

        self.tabs = {}
        nav = box(spacing=4, css='link-nav')
        for name, text, icon in model.NAV:
            tab = Gtk.ToggleButton(child=box(Gtk.Image.new_from_icon_name(icon), Gtk.Label(label=text),
                                             spacing=4, halign=Gtk.Align.CENTER), halign=Gtk.Align.CENTER)
            tab.connect('clicked', lambda _b, n=name: self.show_page(n))
            if name == 'ajustes':
                nav.append(box(vexpand=True))
            nav.append(tab)
            self.tabs[name] = tab

        self.title_label = label('', 'link-title')
        self.subtitle_label = label('', 'link-meta')
        self.badge_slot = row()
        header = Gtk.WindowHandle(child=row(
            box(self.title_label, self.subtitle_label, spacing=0, hexpand=True), self.badge_slot,
            Gtk.WindowControls(side=Gtk.PackType.END, valign=Gtk.Align.CENTER), spacing=12, css='link-head'))

        self.stack = Gtk.Stack(vexpand=True, hexpand=True)
        self.pages = {'inicio': pages.Home(self), 'ajustes': pages.Settings(self), 'pareamento': pages.Pairing(self)}
        self.pages.update(avisos=pages_phone.Notices(self), mensagens=pages_phone.Messages(self),
                          ligar=pages_phone.Calls(self), fotos=pages_media.Photos(self),
                          arquivos=pages_media.Files(self), apps=pages_desk.Apps(self), tela=pages_desk.Screen(self))
        self.drawn = {}           # página -> dados com que foi desenhada
        self.asked = None         # página para a qual os dados já foram pedidos
        self.result_seq = None
        for name, page in self.pages.items():
            self.stack.add_named(page, name)

        self.toasts = Adw.ToastOverlay(child=row(nav, box(header, self.stack, spacing=12, hexpand=True),
                                                 spacing=12, css='link-body'))
        self.set_content(self.toasts)
        self.client = Client(self.refresh, self.toast)
        self.show_page('inicio')

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def show_page(self, name):
        if name not in self.pages:
            return
        self.current = name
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
        title, subtitle, tag = page.heading()
        self.title_label.set_label(title)
        self.subtitle_label.set_label(subtitle)
        clear(self.badge_slot)
        if tag:
            self.badge_slot.append(badge(*tag))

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
        self.show_page('tela')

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
