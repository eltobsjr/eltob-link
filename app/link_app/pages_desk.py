"""Apps e Tela: o que depende da Depuração por Wi-Fi."""
from gi.repository import Gtk

from . import model
from .pages import Page, columns
from .pages_phone import entry
from .widgets import avatar, box, button, buttons, card, clear, clickable, grow, label, row, tile, two_lines

KEYS = (('Voltar', 'back', 'go-previous-symbolic'), ('Início', 'home', 'go-home-symbolic'),
        ('Recentes', 'recents', 'view-grid-symbolic'), ('Tela', 'power', 'system-shutdown-symbolic'),
        ('Volume −', 'volume-down', 'audio-volume-low-symbolic'), ('Volume +', 'volume-up', 'audio-volume-high-symbolic'))

EXTRAS = (('Captura', 'screenshot', 'camera-photo-symbolic'), ('Última foto', 'pull-photo', 'image-x-generic-symbolic'),
          ('Câmera', 'camera', 'camera-web-symbolic'), ('Ponto de acesso', 'hotspot', 'network-wireless-hotspot-symbolic'))


def action(app, name):
    return lambda: app.client.call('Action', '(sas)', name, [])


class Apps(Page):
    keys = ('State', 'Desk', 'Mirror')

    def __init__(self, app):
        super().__init__(app)
        self.search = entry('Procurar app')
        self.search.connect('changed', lambda *_: self.fill())
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8, row_spacing=8,
                                max_children_per_line=6, min_children_per_line=4, homogeneous=True,
                                valign=Gtk.Align.START)
        self.note = label('', 'link-meta', hexpand=True)
        self.content = box(row(self.search, button('Atualizar', action(app, 'apps'), icon='view-refresh-symbolic')),
                           self.note, self.grid)

    def heading(self):
        return 'Apps', 'Cada app numa janela do PC', model.BADGES.get(model.status(self.app.state))

    def opened(self):
        if model.adb_ready(self.app.state) and not (self.app.client.get('Desk') or {}).get('apps'):
            self.app.client.call('Action', '(sas)', 'apps', [])

    def update(self):
        if model.adb_ready(self.app.state):
            self.keep(self.content)
            with self.keep_scroll():
                self.fill()
        else:
            clear(self.body)
            self.need_adb()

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


class Screen(Page):
    keys = ('State', 'Desk', 'Mirror')

    def heading(self):
        return 'Tela do celular', 'Espelhamento e controles', model.BADGES.get(model.status(self.app.state))

    def build(self):
        if not self.need_adb():
            return
        client = self.app.client
        desk = client.get('Desk') or {}
        mirrors = client.get('Mirror') or []
        rows = [two_lines(m['label'] or 'Tela inteira', ' · '.join(filter(None, [m['text'], m['hint']])),
                          button('Encerrar', lambda app=m['app']: client.call('StopMirror', '(s)', app), 'danger'))
                for m in mirrors]
        if not any(m['app'] == '' for m in mirrors):
            rows.append(button('Espelhar a tela', lambda: self.app.mirror(), 'primary', icon='phone-symbolic'))
        screen = card('Espelhamento', *rows)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True, row_homogeneous=True, vexpand=True)
        for i, (text, name, icon) in enumerate(KEYS):
            grid.attach(tile(text, action(self.app, name), icon), i % 2, i // 2, 1, 1)
        controls = card('Controles', grid)
        extra = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True, row_homogeneous=True, vexpand=True)
        for i, (text, name, icon) in enumerate(EXTRAS):
            extra.attach(tile(text, action(self.app, name), icon), i % 2, i // 2, 1, 1)
        dnd = Gtk.Switch(active=bool(desk.get('dnd')), valign=Gtk.Align.CENTER)
        dnd.connect('notify::active', lambda w, _p: client.call('Action', '(sas)', 'dnd', ['on' if w.get_active() else 'off']))
        extras = card('No celular', extra, two_lines('Não perturbe', 'No celular', dnd))
        self.body.append(columns(box(screen, grow(extras)), grow(controls)))
