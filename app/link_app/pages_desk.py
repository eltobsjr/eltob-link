"""As páginas do celular que dependem da Depuração por Wi-Fi: Apps, Tela do celular e Controles."""
from gi.repository import Gtk

from . import model
from .pages import Page, columns, media_card
from .pages_phone import entry
from .widgets import avatar, box, button, buttons, card, clear, clickable, fixed, grow, label, row, scrolled, switch, two_lines


def action(app, name):
    return lambda: app.client.call('Action', '(sas)', name, [])


class Apps(Page):
    keys = ('State', 'Desk', 'Mirror')

    def __init__(self, app):
        super().__init__(app)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.search = entry('Procurar app')
        self.search.connect('changed', lambda *_: self.fill())
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8, row_spacing=8,
                                max_children_per_line=6, min_children_per_line=4, homogeneous=True,
                                valign=Gtk.Align.START)
        self.note = label('', 'link-meta')
        self.content = card('', row(self.search, button('Atualizar lista', action(app, 'apps'),
                                                        icon='view-refresh-symbolic')),
                            self.note, scrolled(self.grid))
        self.content.set_vexpand(True)
        self.body.set_vexpand(True)

    def heading(self):
        return 'Apps', 'Abrir um app do celular numa janela', model.BADGES.get(model.status(self.app.state))

    def opened(self):
        if model.adb_ready(self.app.state) and not (self.app.client.get('Desk') or {}).get('apps'):
            self.app.client.call('Action', '(sas)', 'apps', [])

    def update(self):
        if not model.adb_ready(self.app.state):
            clear(self.body)
            self.need_adb()
            return
        self.keep(self.content)
        self.fill()

    def fill(self):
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


class PhoneScreen(Page):
    """Espelhar a tela do celular no PC: a prévia do estado à esquerda, as opções à direita."""
    keys = ('State', 'Mirror', 'Settings')

    def heading(self):
        return 'Tela do celular', 'Espelhar no PC', model.BADGES.get(model.status(self.app.state))

    def build(self):
        if not self.need_adb():
            return
        app = self.app
        mirrors = [m for m in app.client.get('Mirror') or [] if m['app'] != '@sound']      # o som tem página própria
        state = label('Espelhando' if mirrors else 'Parada', 'link-meta', halign=Gtk.Align.CENTER)
        face = box(Gtk.Image(icon_name='phone-symbolic', pixel_size=32), state, css='link-screen')
        face.get_first_child().set_vexpand(True)
        face.get_first_child().set_valign(Gtk.Align.END)
        state.set_vexpand(True)
        state.set_valign(Gtk.Align.START)
        full = {m['app'] for m in mirrors}
        how = card('Como espelhar',
                   two_lines('Em janela', 'A tela numa janela própria', button(
                       'Espelhar', (lambda: app.mirror()) if '' not in full else None, 'primary',
                       icon='phone-symbolic', valign=Gtk.Align.CENTER)),
                   two_lines('Aqui na barra', 'Encaixada ao lado, sempre por cima', button(
                       'Espelhar aqui', (lambda: app.client.call('Mirror', '(ss)', '@here', ''))
                       if '@here' not in full else None, valign=Gtk.Align.CENTER)))
        open_rows = [two_lines(m['label'] or ('Aqui na barra' if m['app'] == '@here' else 'Tela inteira'),
                               ' · '.join(filter(None, [m['text'], m['hint']])),
                               button('Encerrar', lambda a=m['app']: app.client.call('StopMirror', '(s)', a), 'danger',
                                      valign=Gtk.Align.CENTER)) for m in mirrors]
        opened = card('Abertas agora', *(open_rows or [label('Nenhuma.', 'link-meta')]))
        settings = app.client.get('Settings') or {}
        size = settings.get('max_size') or 'Original'
        quality = card('Qualidade', two_lines(
            'Resolução e quadros', f"{size} · {settings.get('max_fps')} fps · {settings.get('bit_rate')} Mbps",
            button('Ajustar', lambda: app.show_page('ajustes', 'espelhamento'), valign=Gtk.Align.CENTER)))
        self.body.set_vexpand(True)
        self.body.append(row(fixed(card('Prévia', grow(face)), 320), box(how, opened, quality, hexpand=True),
                             vexpand=True))


class Controls(Page):
    keys = ('State', 'Media', 'Desk', 'Settings')

    def heading(self):
        return 'Controles', 'Comandos que vão para o celular', model.BADGES.get(model.status(self.app.state))

    def build(self):
        if not self.need_phone():
            return
        app = self.app
        adb = model.adb_ready(app.state)

        def keys(*entries):
            return buttons(*[tile(text, icon, action(app, name) if adb else None) for text, icon, name in entries])

        def tile(text, icon, on_click):
            out = button('', on_click)
            out.set_child(box(Gtk.Image.new_from_icon_name(icon), label(text, halign=Gtk.Align.CENTER), spacing=4,
                              halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER))
            out.set_size_request(-1, 60)
            return out
        left = box(
            card('Navegação', keys(('Voltar', 'go-previous-symbolic', 'back'), ('Início', 'go-home-symbolic', 'home'),
                                   ('Recentes', 'view-app-grid-symbolic', 'recents'))),
            card('Volume e energia',
                 keys(('Volume −', 'audio-volume-low-symbolic', 'volume-down'),
                      ('Volume +', 'audio-volume-high-symbolic', 'volume-up'),
                      ('Mudo', 'audio-volume-muted-symbolic', 'mute'), ('Ligar tela', 'system-shutdown-symbolic', 'power'))),
            card('Captura', keys(('Captura', 'camera-photo-symbolic', 'screenshot'),
                                 ('Câmera', 'camera-video-symbolic', 'camera'),
                                 ('Última foto', 'image-x-generic-symbolic', 'pull-photo'))),
            None if adb else label(model.HELP_ADB, 'link-meta', wrap=True))
        desk = app.client.get('Desk') or {}
        dnd = switch(desk.get('dnd'), 'Não perturbe', lambda on: app.client.call(
            'Action', '(sas)', 'dnd', ['on' if on else 'off']))
        dnd.set_sensitive(adb)
        phone = card('No celular',
                     two_lines('Não perturbe', 'Silencia o celular', dnd),
                     two_lines('Ponto de acesso', 'Usar a internet dele', button(
                         'Abrir', action(app, 'hotspot') if adb else None, valign=Gtk.Align.CENTER)),
                     two_lines('Tocar o celular', 'Para encontrá-lo', button(
                         'Tocar', lambda: app.client.call('Ring'), valign=Gtk.Align.CENTER)))
        settings = app.client.get('Settings') or {}
        clipboard = card('Área de transferência',
                         two_lines('Colar no celular', 'O que está copiado no PC',
                                   button('Colar', app.paste, valign=Gtk.Align.CENTER)),
                         two_lines('Enviar o que eu copiar', 'PC → celular, sozinho', switch(
                             settings.get('auto_clipboard'), 'Enviar o que eu copiar',
                             lambda on: app.client.call('SetSetting', '(ss)', 'auto_clipboard', 'true' if on else 'false'))))
        self.body.set_vexpand(True)
        self.body.append(columns(left, box(media_card(app), phone, grow(clipboard))))
