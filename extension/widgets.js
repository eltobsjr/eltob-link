// Peças do painel do celular, montadas com as peças comuns do Eltob (pecas.js). As abas usam só estas.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import St from 'gi://St';
import * as p from './pecas.js';

const MIDDLE = Clutter.ActorAlign.CENTER;

export const icon = (name, size = 18) => p.icone(name, size);
export const vbox = (style, props = {}) => Object.assign(p.coluna(style), props);
export const hbox = (style, props = {}) => Object.assign(p.linha(style), props);
export const label = (text, style = '', props = {}) => p.texto(text, style, props);
export const paragraph = (text, style = 'em-dica') => p.paragrafo(text, style);

// sem ação o botão fica apagado; com texto ele divide a linha, só com ícone fica quadrado
export function button(text, iconName, action, kind = '', name = '') {
    const color = !action ? 'apagado' : kind === 'primary' ? 'tinta' : 'texto';
    const inner = new St.BoxLayout({style_class: 'link-botao-corpo', x_align: MIDDLE});
    if (iconName)
        inner.add_child(p.icone(iconName, 18, color));
    if (text)
        inner.add_child(p.texto(text));
    const classes = ['em-seg-botao', {primary: 'em-principal', danger: 'em-perigo', key: 'link-comum link-tecla'}[kind] ?? 'link-comum', 'link-botao'];
    const b = new St.Button({style_class: classes.filter(Boolean).join(' '), child: inner, x_expand: text !== '', y_align: MIDDLE,
        reactive: !!action, can_focus: !!action, track_hover: true, accessible_name: name || text || iconName});
    if (action)
        b.connect('clicked', () => action());
    else
        b.add_style_pseudo_class('insensitive');
    return b;
}

/** Fila de peças. Só com botões de texto, todos ficam da mesma largura. */
export function row(...children) {
    const line = p.linha('link-fila', children), all = line.get_children();
    line.layout_manager.homogeneous = all.length > 1 && all.every(c => c instanceof St.Button && c.x_expand);
    return line;
}

export function card(title, children, meta = '', kind = '') {
    const top = title ? p.linha('link-fila', p.texto(title, 'em-dica', {x_expand: true}), meta ? p.texto(meta, 'em-dica') : null) : null;
    return p.coluna(`em-bloco link-cartao ${kind}`, top, children);
}

// foto pequena (contato, ícone do app) ou a inicial
export function avatar(name, photo = '') {
    if (photo) {
        const uri = Gio.File.new_for_path(photo).get_uri();
        return new St.Bin({style_class: 'link-foto', style: `background-image: url("${uri}"); background-size: cover;`, y_align: MIDDLE});
    }
    return new St.Bin({style_class: 'link-foto', y_align: MIDDLE,
        child: p.texto((name || '?').trim().charAt(0).toUpperCase(), 'em-forte', {x_align: MIDDLE})});
}

// título em cima, detalhe embaixo; com ação a linha inteira vira botão
export function item({title, detail, lead = null, end = null, action = null}) {
    const sub = (detail ?? '').replace(/\s+/g, ' ');
    if (action)
        return p.item(title, action, {ic: lead, sub, canto: end ? [end] : []});
    const names = p.coluna('', p.texto(title, 'em-item-nome'), sub ? p.texto(sub, 'em-alt-sub') : null);
    names.y_align = MIDDLE;
    return p.linha('em-item-corpo link-linha', lead, names, typeof end === 'string' ? p.texto(end, 'em-lista-canto') : end);
}

export function toggle(on, action, name) {
    const knob = new St.Widget({style_class: 'link-bola', x_expand: true, y_align: MIDDLE,
        x_align: on ? Clutter.ActorAlign.END : Clutter.ActorAlign.START});
    const b = new St.Button({style_class: 'link-chave', checked: on, child: new St.Bin({child: knob, x_expand: true}),
        can_focus: true, accessible_name: name, y_align: MIDDLE});
    b.connect('clicked', () => action(!on));
    return b;
}
