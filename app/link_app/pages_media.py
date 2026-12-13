"""Fotos e Arquivos."""
import threading
from pathlib import Path

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from . import model
from .pages import Page
from .widgets import box, button, buttons, card, clear, label, row, two_lines

THUMB = 132


class Photos(Page):
    keys = ('State', 'Files')

    def __init__(self, app):
        super().__init__(app)
        self.cache = {}          # caminho -> textura (None se não deu)

    def heading(self):
        return 'Fotos', 'As mais recentes do celular', model.BADGES.get(model.status(self.app.state))

    def opened(self):
        self.app.client.call('LoadPhotos')

    def build(self):
        if not self.need_phone():
            return
        photos = (self.app.client.get('Files') or {}).get('photos') or {}
        items = photos.get('items', [])
        note = photos.get('error') or ('Lendo o celular…' if photos.get('loading') else f'{len(items)} fotos')
        self.body.append(row(label(note, 'link-meta', hexpand=True),
                             button('Atualizar', lambda: self.app.client.call('LoadPhotos'), icon='view-refresh-symbolic')))
        grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=4, row_spacing=4,
                           max_children_per_line=6, min_children_per_line=3, homogeneous=True)
        missing = []
        for item in items:
            picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER)
            picture.set_size_request(THUMB, THUMB)
            picture.set_overflow(Gtk.Overflow.HIDDEN)
            picture.set_css_classes(['link-thumb'])
            if self.cache.get(item['path']):
                picture.set_paintable(self.cache[item['path']])
            elif item['path'] not in self.cache:
                missing.append((item['path'], picture))
            tile = Gtk.Button(child=picture, tooltip_text=Path(item['path']).name)
            tile.set_css_classes(['link-item'])
            tile.connect('clicked', lambda _b, p=item['path']: self.open(p))
            grid.append(tile)
        self.body.append(grid)
        if missing:
            threading.Thread(target=self.load, args=(missing,), daemon=True).start()

    def load(self, missing):
        for path, picture in missing:
            try:
                pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, THUMB * 2, THUMB * 2, True)
                texture = Gdk.Texture.new_for_pixbuf(pix.apply_embedded_orientation())
            except GLib.Error:
                texture = None

            def show(path=path, picture=picture, texture=texture):
                self.cache[path] = texture
                if texture:
                    picture.set_paintable(texture)
                return False
            GLib.idle_add(show)

    def open(self, path):
        Gtk.FileLauncher(file=Gio.File.new_for_path(path)).launch(self.app, None, None)


class Files(Page):
    keys = ('State', 'Files')

    def __init__(self, app):
        super().__init__(app)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect('drop', self.dropped)
        self.add_controller(drop)

    def heading(self):
        return 'Arquivos', 'Entre o PC e o celular', model.BADGES.get(model.status(self.app.state))

    def dropped(self, _target, value, _x, _y):
        paths = [f.get_path() for f in value.get_files() if f.get_path()]
        self.app.send_files(paths)
        return True

    def build(self):
        if not self.need_phone():
            return
        zone = box(Gtk.Image(icon_name='document-send-symbolic', pixel_size=32),
                   label('Arraste arquivos até aqui', 'link-name', halign=Gtk.Align.CENTER),
                   buttons(button('Escolher arquivos', self.app.pick_files, 'primary')),
                   css='link-drop', halign=Gtk.Align.FILL)
        send = card('Enviar', zone,
                    button('Abrir os arquivos do celular', lambda: self.app.client.call('Browse'), icon='folder-symbolic'))
        rows = []
        for item in (self.app.client.get('Files') or {}).get('received', []):
            name = GLib.uri_unescape_string(item['url'].rstrip('/').rsplit('/', 1)[-1], None) or item['url']
            rows.append(two_lines(name, model.when(item['at']),
                                  button('Abrir', lambda u=item['url']: Gtk.UriLauncher(uri=u).launch(self.app, None, None))))
        received = card('Recebidos do celular',
                        *(rows or [label('No celular, use Compartilhar → KDE Connect. O arquivo vai para Downloads.',
                                         'link-meta', wrap=True)]))
        self.body.append(row(send, received, homogeneous=True))
