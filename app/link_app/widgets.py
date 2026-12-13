"""Peças do Padrão Eltob em GTK4."""
from gi.repository import Gtk, Pango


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


def steps(*texts):
    out = box(spacing=4)
    for number, text in enumerate(texts, 1):
        out.append(row(label(str(number), 'link-step', valign=Gtk.Align.START), label(text, wrap=True, hexpand=True)))
    return out


def clear(container):
    while child := container.get_first_child():
        container.remove(child)
