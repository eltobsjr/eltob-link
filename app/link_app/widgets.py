"""Peças do Padrão Eltob em GTK4."""
import threading

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango


def label(text, css='', wrap=False, **props):
    out = Gtk.Label(label=text, xalign=0, **props)
    if css:
        out.set_css_classes(css.split())
    if wrap:
        out.set_wrap(True)
        out.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        out.set_max_width_chars(20)
    else:
        out.set_ellipsize(Pango.EllipsizeMode.END)
    return out


def box(*children, vertical=True, spacing=8, css='', **props):
    out = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                  spacing=spacing, **props)
    if css:
        out.set_css_classes(css.split())
    for child in children:
        if child is not None:
            out.append(child)
    return out


def row(*children, **props):
    return box(*children, vertical=False, **props)


def card(title, *children, meta='', css=''):
    head = None
    if title:
        head = row(label(title.upper(), 'link-section', hexpand=True), label(meta, 'link-meta') if meta else None)
    return box(head, *children, css=f'link-card {css}')


def button(text, on_click=None, css='', icon=None, **props):
    out = Gtk.Button(**props)
    inner = row(Gtk.Image.new_from_icon_name(icon) if icon else None, label(text) if text else None,
                halign=Gtk.Align.CENTER)
    out.set_child(inner)
    out.set_css_classes(f'link-btn {css}'.split())
    if on_click:
        out.connect('clicked', lambda *_: on_click())
    else:
        out.set_sensitive(False)
    return out


def buttons(*children):
    return row(*children, homogeneous=True)


def grow(widget):
    """Ocupa a altura que sobrar: a página não fica com metade vazia."""
    widget.set_vexpand(True)
    return widget


def tile(text, on_click, icon=None, css=''):
    """Botão grande, ícone em cima do texto."""
    out = Gtk.Button(hexpand=True, vexpand=True)
    out.set_child(box(Gtk.Image(icon_name=icon, pixel_size=22) if icon else None,
                      label(text, halign=Gtk.Align.CENTER), spacing=4,
                      halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER))
    out.set_css_classes(f'link-btn {css}'.split())
    out.connect('clicked', lambda *_: on_click())
    return out


def badge(text, kind=''):
    out = label(text.upper(), f'link-badge {kind}', valign=Gtk.Align.CENTER)
    out.set_ellipsize(Pango.EllipsizeMode.NONE)          # selo nunca corta
    return out


def two_lines(name, detail, end=None, lead=None):
    texts = box(label(name, 'link-name'), label(detail, 'link-meta') if detail else None, spacing=0,
                hexpand=True, valign=Gtk.Align.CENTER)
    return row(lead, texts, end, css='link-row')


def avatar(letter):
    out = Gtk.Label(label=letter, valign=Gtk.Align.CENTER)
    out.set_css_classes(['link-avatar'])
    return out


def face(name, photo):
    if photo:
        image = Gtk.Image.new_from_file(photo)
        image.set_pixel_size(34)
        image.set_overflow(Gtk.Overflow.HIDDEN)
        image.set_css_classes(['link-photo'])
        return image
    return avatar((name or '?')[:1].upper())


def clickable(child, action, css='link-item'):
    out = Gtk.Button(child=child)
    out.set_css_classes([css])
    out.connect('clicked', lambda *_: action())
    return out


def thumbnail(cache, path, missing, size):
    """Quadro de uma foto: usa a textura do cache ou anota em `missing` para carregar."""
    picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, hexpand=True, vexpand=True)
    picture.set_size_request(size, size)
    picture.set_overflow(Gtk.Overflow.HIDDEN)
    picture.set_css_classes(['link-thumb'])
    if cache.get(path):
        picture.set_paintable(cache[path])
    elif path not in cache:
        missing.append((path, picture))
    return picture


def load_thumbnails(cache, missing):
    """As fotos vêm do celular pela rede: decodifica fora do laço da janela."""
    def load():
        for path, picture in missing:
            try:
                pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 264, 264, True)
                texture = Gdk.Texture.new_for_pixbuf(pix.apply_embedded_orientation())
            except GLib.Error:
                texture = None

            def show(path=path, picture=picture, texture=texture):
                cache[path] = texture
                if texture:
                    picture.set_paintable(texture)
                return False
            GLib.idle_add(show)
    if missing:
        threading.Thread(target=load, daemon=True).start()


def steps(*texts):
    out = box(spacing=4)
    for number, text in enumerate(texts, 1):
        out.append(row(label(str(number), 'link-step', valign=Gtk.Align.START), label(text, wrap=True, hexpand=True)))
    return out


def switch(active, title, on_change):
    out = Gtk.Switch(active=bool(active), valign=Gtk.Align.CENTER, tooltip_text=title)
    out.connect('notify::active', lambda w, _p: on_change(w.get_active()))
    return out


def scrolled(child, **props):
    return Gtk.ScrolledWindow(child=child, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER, **props)


def fixed(widget, width):
    """Coluna de largura fixa (não estica com o conteúdo)."""
    widget.set_size_request(width, -1)
    widget.set_hexpand(False)
    return widget


def clear(container):
    while child := container.get_first_child():
        container.remove(child)
