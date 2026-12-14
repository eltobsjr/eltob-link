// Peças do popup: só montam atores St com as classes do padrão da barra.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import Pango from 'gi://Pango';
import St from 'gi://St';

const ICONS = Gio.File.new_for_uri(import.meta.url).get_parent().resolve_relative_path('icons/glass');

export const icon = (name, size = 16) => new St.Icon({
    gicon: new Gio.FileIcon({file: ICONS.get_child(`${name}-symbolic.svg`)}), icon_size: size,
});
export const vbox = (style, props = {}) => new St.BoxLayout({style_class: style, orientation: Clutter.Orientation.VERTICAL, x_expand: true, ...props});
export const hbox = (style, props = {}) => new St.BoxLayout({style_class: style, x_expand: true, ...props});

export function label(text, style, props = {}) {
    const l = new St.Label({text, style_class: style, y_align: Clutter.ActorAlign.CENTER, ...props});
    l.clutter_text.ellipsize = Pango.EllipsizeMode.END;
    return l;
}

export function paragraph(text, style = 'link-meta') {
    const l = label(text, style, {x_expand: true});
    l.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
    l.clutter_text.line_wrap = true;
    l.clutter_text.line_wrap_mode = Pango.WrapMode.WORD_CHAR;
    return l;
}

// sem ação o botão fica apagado; com texto ele divide a linha, só com ícone fica quadrado
export function button(text, iconName, action, kind = '', name = '') {
    const inner = new St.BoxLayout({style_class: 'link-btn-box', x_align: Clutter.ActorAlign.CENTER});
    if (iconName)
        inner.add_child(icon(iconName));
    if (text)
        inner.add_child(label(text, ''));
    const b = new St.Button({
        style_class: `link-btn ${text ? '' : 'icon'} ${kind}`, child: inner, x_expand: text !== '',
        reactive: !!action, can_focus: !!action, accessible_name: name || text || iconName,
    });
    if (action)
        b.connect('clicked', () => action());
    else
        b.add_style_pseudo_class('insensitive');
    return b;
}

export function row(...children) {
    const box = hbox('link-btns');
    for (const child of children)
        box.add_child(child);
    return box;
}

export function card(title, children, meta = '', kind = '') {
    const box = vbox(`link-card ${kind}`);
    if (title) {
        const top = hbox('');
        top.add_child(label(title.toLocaleUpperCase(), 'link-section', {x_expand: true}));
        if (meta)
            top.add_child(label(meta, 'link-meta'));
        box.add_child(top);
    }
    for (const child of children.filter(Boolean))
        box.add_child(child);
    return box;
}

// foto pequena (contato, ícone do app) ou a inicial
export function avatar(name, photo = '') {
    if (photo) {
        const uri = Gio.File.new_for_path(photo).get_uri();
        return new St.Bin({style_class: 'link-avatar', style: `background-image: url("${uri}"); background-size: cover;`,
            y_align: Clutter.ActorAlign.CENTER});
    }
    return new St.Bin({style_class: 'link-avatar', child: new St.Label({text: (name || '?').trim().charAt(0).toUpperCase()}),
        y_align: Clutter.ActorAlign.CENTER});
}

// título em cima, detalhe embaixo; com ação a linha inteira vira botão
export function item({title, detail, lead = null, end = null, action = null}) {
    const box = hbox('link-row');
    if (lead)
        box.add_child(lead);
    const texts = vbox('', {y_align: Clutter.ActorAlign.CENTER});
    texts.add_child(label(title, 'link-name'));
    if (detail)
        texts.add_child(label(detail.replace(/\s+/g, ' '), 'link-meta'));
    box.add_child(texts);
    if (typeof end === 'string')
        box.add_child(label(end, 'link-meta'));
    else if (end)
        box.add_child(end);
    if (!action)
        return box;
    const b = new St.Button({style_class: 'link-item', child: box, x_expand: true, can_focus: true, accessible_name: title});
    b.connect('clicked', () => action());
    return b;
}

export function toggle(on, action, name) {
    const knob = new St.Widget({style_class: 'link-knob', x_expand: true, y_align: Clutter.ActorAlign.CENTER,
        x_align: on ? Clutter.ActorAlign.END : Clutter.ActorAlign.START});
    const b = new St.Button({style_class: `link-switch ${on ? 'on' : ''}`, child: new St.Bin({child: knob, x_expand: true}),
        can_focus: true, accessible_name: name, y_align: Clutter.ActorAlign.CENTER});
    b.connect('clicked', () => action(!on));
    return b;
}
