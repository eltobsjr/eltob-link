"""Apps e Tela: o que depende da Depuração por Wi-Fi."""
from gi.repository import Gtk

from . import model
from .pages import Page
from .pages_phone import clickable, entry
from .widgets import avatar, box, button, buttons, card, clear, label, row, two_lines

KEYS = (('Voltar', 'back', 'go-previous-symbolic'), ('Início', 'home', 'go-home-symbolic'),
        ('Recentes', 'recents', 'view-grid-symbolic'), ('Tela', 'power', 'system-shutdown-symbolic'),
        ('Volume −', 'volume-down', 'audio-volume-low-symbolic'), ('Volume +', 'volume-up', 'audio-volume-high-symbolic'))


def action(app, name):
    return lambda: app.client.call('Action', '(sas)', name, [])


class Apps(Page):
    keys = ('State', 'Desk', 'Mirror')

    def __init__(self, app):
        super().__init__(app)
        self.search = entry('Procurar app')
        self.search.connect('changed', lambda *_: self.fill())
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8, row_spacing=8,
                                max_children_per_line=3, min_children_per_line=2, homogeneous=True)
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
            child = two_lines(a['label'], 'Aberto' if a['pkg'] in running else '', None, avatar(a['label'][:1].upper()))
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
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        for i, (text, name, icon) in enumerate(KEYS):
            grid.attach(button(text, action(self.app, name), icon=icon), i % 2, i // 2, 1, 1)
        controls = card('Controles', grid)
        dnd = Gtk.Switch(active=bool(desk.get('dnd')), valign=Gtk.Align.CENTER)
        dnd.connect('notify::active', lambda w, _p: client.call('Action', '(sas)', 'dnd', ['on' if w.get_active() else 'off']))
        extras = card('No celular',
                      buttons(button('Captura', action(self.app, 'screenshot'), icon='camera-photo-symbolic'),
                              button('Última foto', action(self.app, 'pull-photo'), icon='image-x-generic-symbolic')),
                      buttons(button('Câmera', action(self.app, 'camera'), icon='camera-web-symbolic'),
                              button('Ponto de acesso', action(self.app, 'hotspot'), icon='network-wireless-hotspot-symbolic')),
                      two_lines('Não perturbe', 'No celular', dnd))
        self.body.append(row(box(screen, extras), box(controls), homogeneous=True))
