"""Fotos e Arquivos."""
import time
from pathlib import Path

from gi.repository import Gdk, Gio, GLib, Gtk

from . import model
from .pages import Page, columns
from .widgets import box, button, buttons, card, clear, fixed, grow, label, load_thumbnails, row, scrolled, thumbnail, two_lines

THUMB = 132


class Photos(Page):
    """A grade à esquerda e, à direita, a foto escolhida com o que fazer com ela."""
    keys = ('State', 'Files')

    def __init__(self, app):
        super().__init__(app)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.cache = {}          # caminho -> textura (None se não deu)
        self.picked, self.tiles = '', {}
        self.tools = button('Atualizar', lambda: app.client.call('LoadPhotos'), icon='view-refresh-symbolic',
                            valign=Gtk.Align.CENTER)
        self.note = label('', 'link-meta')
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=4, row_spacing=4,
                                max_children_per_line=5, min_children_per_line=3, homogeneous=True,
                                valign=Gtk.Align.START)
        self.side = box()
        left = card('', self.note, scrolled(self.grid))
        left.set_hexpand(True)
        self.content = row(left, fixed(self.side, 240), vexpand=True)
        self.body.set_vexpand(True)

    def heading(self):
        return 'Fotos', 'As mais recentes do celular', model.BADGES.get(model.status(self.app.state))

    def opened(self):
        self.app.client.call('LoadPhotos')

    def update(self):
        if model.status(self.app.state) not in ('connected', 'no_adb'):
            clear(self.body)
            self.need_phone()
            return
        self.keep(self.content)
        photos = (self.app.client.get('Files') or {}).get('photos') or {}
        items = photos.get('items', [])
        self.note.set_label(photos.get('error') or ('Lendo o celular…' if photos.get('loading') else f'{len(items)} fotos'))
        if self.picked not in [i['path'] for i in items]:
            self.picked = items[0]['path'] if items else ''
        clear(self.grid)
        self.tiles, missing = {}, []
        for item in items:
            picture = thumbnail(self.cache, item['path'], missing, THUMB)
            tile = Gtk.Button(child=picture, tooltip_text=Path(item['path']).name)
            tile.connect('clicked', lambda _b, p=item['path']: self.pick(p))
            self.tiles[item['path']] = tile
            self.grid.append(tile)
        load_thumbnails(self.cache, missing)
        self.pick(self.picked)

    def pick(self, path):
        self.picked = path
        for each, tile in self.tiles.items():
            tile.set_css_classes(['link-item', 'on'] if each == path else ['link-item'])
        clear(self.side)
        if not path:
            return
        preview = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, height_request=200, can_shrink=True)
        preview.add_css_class('link-thumb')
        preview.set_filename(path)
        try:
            info = Path(path).stat()
            detail = f'{model.when(info.st_mtime)} · {info.st_size / 1e6:.1f} MB'
        except OSError:
            detail = ''
        self.side.append(grow(card('Foto escolhida', preview, two_lines(Path(path).name, detail),
                                   button('Abrir', lambda: self.open(path), 'primary'),
                                   button('Salvar no PC', lambda: self.keep_copy(path)),
                                   button('Copiar', lambda: self.copy(path)))))

    def open(self, path):
        Gtk.FileLauncher(file=Gio.File.new_for_path(path)).launch(self.app, None, None)

    def keep_copy(self, path):
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or str(Path.home())
        folder = Path(pictures) / 'Eltob Link'
        target = folder / Path(path).name
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if target.exists():          # não passa por cima de uma foto que já está lá
                target = folder / f'{target.stem}-{int(time.time())}{target.suffix}'
        except OSError as error:
            self.app.toast(f'Não consegui salvar: {error.strerror}')
            return

        def done(source, result):
            try:
                source.copy_finish(result)
            except GLib.Error as error:
                self.app.toast(f'Não consegui salvar: {error.message}')
                return
            self.app.toast(f'Salva em {folder}')
        Gio.File.new_for_path(path).copy_async(Gio.File.new_for_path(str(target)), Gio.FileCopyFlags.NONE,
                                               GLib.PRIORITY_DEFAULT, None, None, None, done)

    def copy(self, path):
        try:
            texture = Gdk.Texture.new_from_filename(path)
        except GLib.Error as error:
            self.app.toast(f'Não consegui copiar: {error.message}')
            return
        self.app.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(texture))
        self.app.toast('Foto copiada')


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
                   label('Arraste arquivos aqui', 'link-meta', halign=Gtk.Align.CENTER),
                   css='link-drop', valign=Gtk.Align.FILL)
        zone.get_first_child().set_vexpand(True)
        zone.get_first_child().set_valign(Gtk.Align.END)
        zone.get_last_child().set_vexpand(True)
        zone.get_last_child().set_valign(Gtk.Align.START)
        send = card('Enviar para o celular', grow(zone),
                    buttons(button('Escolher arquivos', self.app.pick_files, 'primary', icon='document-send-symbolic'),
                            button('Enviar link copiado', self.app.paste)))
        phone = card('Arquivos do celular',
                     two_lines('Armazenamento interno', 'Abre no gerenciador de arquivos',
                               button('Abrir', lambda: self.app.client.call('Browse'), valign=Gtk.Align.CENTER)))
        items = (self.app.client.get('Files') or {}).get('received', [])
        rows = [two_lines(model.file_name(item['url']), model.when(item['at']),
                          button('Abrir', lambda u=item['url']: Gtk.UriLauncher(uri=u).launch(self.app, None, None),
                                 valign=Gtk.Align.CENTER)) for item in items]
        listed = box(*(rows or [label('No celular, use Compartilhar → Eltob Link. O arquivo vai para Downloads.',
                                      'link-meta', wrap=True)]), spacing=4)
        count = '1 item' if len(items) == 1 else f'{len(items)} itens' if items else ''
        received = card('Recebidos do celular', scrolled(listed), meta=count)
        self.body.set_vexpand(True)
        self.body.append(columns(box(grow(send), phone), box(grow(received))))
