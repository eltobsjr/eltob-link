// Peças dos painéis Eltob: tudo o que aparece num painel é montado com elas, em qualquer extensão, com ou sem a Barra lateral.
// O estilo delas está em ui/pecas.tpl.css. Cada extensão leva a sua cópia, pintada com as cores do tema dela.
// Arquivo compartilhado: a origem é ~/dev/linux/eltob-ui/ui (copiado por `eltob sincroniza`).
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import PangoCairo from 'gi://PangoCairo';
import St from 'gi://St';
import {Slider} from 'resource:///org/gnome/shell/ui/slider.js';
import {TRACOS} from './icones.js';

// nome da peça → [cor no tema, cor da Moldura de fábrica]
const DE = {
    fundo: ['mantle', '#1e2030'], noite: ['crust', '#181a28'], texto: ['text', '#dfe5fa'], nevoa: ['subtext0', '#aeb7d6'],
    folha: ['green', '#a6da95'], ocre: ['accent', '#eeb572'], tinta: ['accent_ink', '#1d1406'], ceu: ['sky', '#a9b8ef'],
    ouro: ['yellow', '#eed49f'], brasa: ['red', '#ed8796'], apagado: ['apagado', '#6e7699'], pessego: ['peach', '#f5a97f'],
    malva: ['mauve', '#c6a0f6'], agua: ['teal', '#8bd5ca'], rosa: ['pink', '#f5bde6'], borda: ['surface2', '#4a5173'], veu: ['veu',
        '#cad3f5'],
};
export const COR = {};
/** Troca as cores das peças pelas do tema. Chamar antes de montar qualquer uma. */
export function pinta(cores = {}) {
    for (const [nome, [token, fabrica]] of Object.entries(DE))
        COR[nome] = cores[token] ?? fabrica;
    cache.clear();
}
const cache = new Map();
pinta();
const V = Clutter.Orientation.VERTICAL;
const CENTRO = Clutter.ActorAlign.CENTER;

export function rgb(hex) {
    return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255);
}

export function gicone(nome, cor = 'texto') {
    const chave = `${nome}/${cor}`;
    if (!cache.has(chave)) {
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><path d="${TRACOS[nome]}" ` +
            `fill="none" stroke="${COR[cor] ?? cor}" stroke-width="${nome === 'more' || nome === 'grid' ? 3.4 : 1.9}" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
        cache.set(chave, Gio.BytesIcon.new(new GLib.Bytes(new TextEncoder().encode(svg))));
    }
    return cache.get(chave);
}

/** `nome` é um traço do desenho ou um GIcon pronto (ícone de aplicativo, símbolo do GNOME). */
export function icone(nome, tam = 22, cor = 'texto') {
    const i = new St.Icon({icon_size: tam, y_align: CENTRO, x_align: CENTRO, style_class: 'em-icone'});
    i.pinta = (n, c) => {
        i.gicon = typeof n === 'string' ? gicone(n, c) : n;
        if (typeof n !== 'string')
            i.style = `color: ${COR[c] ?? c};`;
    };
    i.pinta(nome, cor);
    return i;
}

export function texto(t, cls = '', props = {}) {
    const l = new St.Label({text: String(t ?? ''), style_class: cls, y_align: CENTRO, ...props});
    l.clutter_text.ellipsize = Pango.EllipsizeMode.END;
    return l;
}

export function paragrafo(t, cls = 'em-nota') {
    const l = texto(t, cls, {x_expand: true});
    l.clutter_text.set({ellipsize: Pango.EllipsizeMode.NONE, line_wrap: true, line_wrap_mode: Pango.WrapMode.WORD_CHAR});
    return l;
}

const por = (caixa, filhos) => {
    for (const f of filhos.flat())
        f && caixa.add_child(f);
    return caixa;
};
export const coluna = (cls, ...filhos) => por(new St.BoxLayout({orientation: V, style_class: cls, x_expand: true}), filhos);
export const linha = (cls, ...filhos) => por(new St.BoxLayout({style_class: cls, x_expand: true}), filhos);
export const fio = () => new St.Widget({style_class: 'em-fio', x_align: CENTRO});
export const subtitulo = t => texto(t, 'em-subtitulo');

/** Colunas de mesma largura. */
export function grade(colunas, atores, vao = 10, vaoColuna = vao) {
    const g = new Clutter.GridLayout({column_homogeneous: true, row_spacing: vao, column_spacing: vaoColuna});
    const w = new St.Widget({layout_manager: g, x_expand: true});
    atores.forEach((a, i) => {
        a.x_expand = true;
        g.attach(a, i % colunas, Math.floor(i / colunas), 1, 1);
    });
    return w;
}

function botao(cls, filho, aoClicar, props = {}) {
    const b = new St.Button({style_class: cls, can_focus: true, track_hover: true, x_expand: true, child: filho, ...props});
    if (aoClicar)
        b.connect('clicked', () => aoClicar(b));
    return b;
}

/** Botão quadrado só com ícone, de 36 px. */
export const botaoIcone = (ic, nome, aoClicar, cor = 'texto') => botao('em-deslize-botao', icone(ic, 18, cor), aoClicar,
    {x_expand: false, y_align: CENTRO, accessible_name: nome});

/**
 * Cabeçalho de um painel. `volta`: a seta de uma página de dentro; `montar`: o lápis do laboratório; `troca`: [texto, ação] do
 * botão "Tudo" ou "Menos". Devolve [ator, o botão que recebe o teclado].
 */
export function cabecalho(nome, {dica = '', volta = null, montar = null, troca = null} = {}) {
    const topo = linha('em-topo'), titulo = texto(nome, 'em-titulo', {x_expand: true});
    if (volta) {
        const b = botaoIcone('esquerda', 'Voltar', volta);
        por(topo, [b, titulo]);
        return [topo, b];
    }
    let b = null;
    if (troca)
        b = new St.Button({style_class: 'em-tudo', can_focus: true, track_hover: true, label: troca[0], y_align: CENTRO});
    b?.connect('clicked', troca[1]);
    por(topo, [titulo, dica ? texto(dica, 'em-dica') : null, montar ? botaoIcone('pen', 'Montar este painel', montar, 'nevoa') : null, b]);
    return [topo, b];
}

/** O primeiro bloco depois do cabeçalho ou de um subtítulo não repete o espaço de cima. */
export function encosta(caixa, topo = false) {
    let antes = null;
    for (const a of caixa.get_children()) {
        const junto = antes ? /em-(topo|subtitulo)/.test(antes.style_class ?? '') : topo;
        if (junto && /em-(seg|subtitulo|avisos|deslize|nota)\b(?!-)/.test(a.style_class ?? ''))
            a.add_style_class_name('em-sem-margem');
        if (a instanceof St.BoxLayout)
            encosta(a, caixa.style_class === 'em-duas' || (topo && !antes));
        if (a.visible)
            antes = a;
    }
}

/** Botão dentro de uma ilha: o clique nele faz `acao(painel, ilha)` em vez de abrir o menu da ilha. */
export function zona(ic, nome, cls, acao, cor = 'texto') {
    const z = new St.Bin({style_class: `em-zona ${cls}`, reactive: true, track_hover: true, x_align: CENTRO,
        accessible_name: nome, child: icone(ic, 18, cor)});
    z.eltobAcao = acao;
    return z;
}

/** Medida: nome, valor em destaque e, se houver fração, a barrinha. */
export function medida(nome, valor = '—', frac = null, cls = '') {
    const v = texto(valor, `em-medida-valor ${cls}`);
    const caixa = coluna('em-medida', texto(nome, 'em-medida-nome'), v);
    let cheio = null;
    if (frac !== null) {
        const trilho = new St.Widget({style_class: 'em-trilho', x_expand: true, clip_to_allocation: true});
        cheio = new St.Widget({style_class: 'em-cheio'});
        trilho.add_child(cheio);
        trilho.connect('notify::width', () => acerta());
        caixa.add_child(trilho);
        trilho._cheio = cheio;
    }
    let f = frac ?? 0, agendado = 0;
    const acerta = () => {
        if (agendado || !cheio)
            return;
        agendado = GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            agendado = 0;
            cheio.set_size(Math.round(cheio.get_parent().width * Math.max(0, Math.min(1, f))), 5);
            return GLib.SOURCE_REMOVE;
        });
    };
    caixa.connect('destroy', () => agendado && GLib.source_remove(agendado));
    caixa.poe = (val, fr = null, estado = '') => {
        v.text = String(val);
        if (cheio && fr !== null) {
            f = fr;
            cheio.style_class = `em-cheio${estado ? ` em-${estado}` : ''}`;
            acerta();
        }
    };
    acerta();
    return caixa;
}

/** Fileira de escolhas; `atual` fica ocre. Sem `atual`, são botões comuns. */
export function seletor(opcoes, atual, aoEscolher) {
    const l = linha('em-seg');
    // com muitas escolhas, a de nome comprido fica com mais espaço em vez de ser cortada
    l.layout_manager.homogeneous = opcoes.length < 4;
    const bs = new Map();
    for (const o of opcoes) {
        const {id, nome} = typeof o === 'string' ? {id: o, nome: o} : o;
        const b = botao('em-seg-botao', texto(nome, '', {x_align: CENTRO}), () => aoEscolher(id));
        b.accessible_name = nome;
        bs.set(id, b);
        l.add_child(b);
    }
    l.marca = id => bs.forEach((b, k) => (b.checked = k === id));
    l.botao = id => bs.get(id);
    l.marca(atual);
    return l;
}

/** Botão inteiro para uma ação. `tipo`: '' comum, 'principal' ou 'perigo'. */
export function acaoUnica(nome, aoClicar, tipo = '') {
    const b = botao(`em-solo em-seg-botao${tipo ? ` em-${tipo}` : ''}`, texto(nome, '', {x_align: CENTRO}), aoClicar);
    b.accessible_name = nome;
    return b;
}

/** Alternador: ícone, nome e estado. `menu` acrescenta a setinha que abre as opções. */
export function alternador({icone: ic, nome, sub = '', ligado = false, aoClicar, menu = null}) {
    const i = icone(ic, 22, ligado ? 'tinta' : 'texto');
    const s = texto(sub, 'em-alt-sub', {x_align: Clutter.ActorAlign.START});
    const corpo = linha('em-alt-corpo', i, coluna('', texto(nome, 'em-alt-nome'), s));
    const b = botao('em-alt', corpo, aoClicar);
    b.accessible_name = nome;
    let nomeIcone = ic, seta = null;
    if (menu) {
        seta = botao('em-alt-seta', icone('seta', 16, ligado ? 'tinta' : 'nevoa'), menu, {x_expand: false, y_align: CENTRO,
            accessible_name: `Opções de ${nome}`});
        corpo.add_child(seta);
    }
    b.poe = ({sub: t, ligado: on, icone: novo}) => {
        if (novo)
            nomeIcone = novo;
        if (t !== undefined && s.text !== t)
            s.text = t ?? '';
        s.visible = s.text !== '';
        if (on !== undefined)
            b.checked = on;
        i.pinta(nomeIcone, b.checked ? 'tinta' : 'texto');
        seta?.child.pinta('seta', b.checked ? 'tinta' : 'nevoa');
    };
    b.poe({sub, ligado});
    return b;
}

/** Linha com bolinha: verde quando ligada. */
export function escolha(nome, sub, ligado, aoClicar) {
    const bola = new St.Widget({style_class: 'em-bola', y_align: CENTRO});
    const s = texto(sub, 'em-alt-sub');
    const b = botao('em-escolha', linha('em-escolha-corpo', bola, coluna('', texto(nome, 'em-escolha-nome'), s)), aoClicar);
    b.accessible_name = nome;
    b.poe = (on, t) => {
        b.checked = on;
        bola.style_class = on ? 'em-bola em-bola-on' : 'em-bola';
        if (t !== undefined)
            s.text = t;
    };
    b.poe(ligado);
    return b;
}

/** Linha de lista clicável. `ic`: ícone ou ator à esquerda; `sub`: segunda linha; `canto`: texto ou botões à direita; `fixo`: realçada. */
export function item(nome, aoClicar, {ic = null, sub = '', canto = [], fixo = false} = {}) {
    const nomes = coluna('', texto(nome, 'em-item-nome'), sub ? texto(sub, 'em-alt-sub') : null);
    nomes.y_align = CENTRO;
    const fim = [canto].flat().map(c => typeof c === 'string' ? texto(c, 'em-lista-canto') : c);
    const b = botao(`em-item${fixo ? ' em-item-fixo' : ''}`, linha('em-item-corpo', ic instanceof Clutter.Actor || !ic ? ic : icone(ic,
        20), nomes, fim), aoClicar);
    b.accessible_name = nome;
    return b;
}

/** Botões grandes com ícone em cima e nome embaixo: [[ícone, nome, ação], …] */
export function acoes(itens) {
    const l = linha('em-acoes');
    l.layout_manager.homogeneous = true;
    for (const [ic, nome, fn] of itens) {
        l.add_child(botao('em-acao', new St.BoxLayout({orientation: V, style_class: 'em-acao-corpo', x_align: CENTRO}), fn,
            {accessible_name: nome}));
        por(l.get_last_child().child, [icone(ic, 20), texto(nome, '', {x_align: CENTRO})]);
    }
    return l;
}

/**
 * Régua com ícone. Com `extra`, o ícone e a setinha ganham lugar fixo nas pontas, para várias réguas ficarem alinhadas:
 * `aoIcone` faz do ícone um botão, `menu` acrescenta a setinha das opções, `maximo` deixa passar de 100%.
 */
export function deslizante(ic, valor, aoMudar, nome = '', extra = null) {
    const s = new Slider(0);
    s.maximum_value = extra?.maximo ?? 1;
    s.value = valor;
    s.set({x_expand: true, y_align: CENTRO, accessible_name: nome});
    const i = icone(ic, 20);
    const l = linha('em-deslize', extra ? null : i, s);
    if (extra) {
        const lugar = (filho, fn, dito) => fn ? botao('em-deslize-botao', filho, fn, {x_expand: false, y_align: CENTRO,
            accessible_name: dito})
            : new St.Bin({style_class: 'em-deslize-botao', child: filho, y_align: CENTRO});
        l.add_style_class_name('em-deslize-larga');
        l.insert_child_at_index(lugar(i, extra.aoIcone, extra.nomeIcone ?? nome), 0);
        l.add_child(lugar(extra.menu ? icone('seta', 16, 'nevoa') : null, extra.menu, `Opções de ${nome}`));
    }
    let nosso = false;
    s.connect('notify::value', () => !nosso && aoMudar(s.value));
    l.poe = (v, novo) => {
        if (!s._dragging && Math.abs(s.value - v) > .004) {
            nosso = true;
            s.value = v;
            nosso = false;
        }
        if (novo)
            i.pinta(novo, 'texto');
    };
    return l;
}

/** Lista de avisos com bolinha colorida: [[cor, texto], …] */
export function avisos(itens) {
    return coluna('em-avisos', itens.map(([cor, t]) => linha('em-aviso',
        new St.Widget({style_class: 'em-ponto', style: `background-color: ${COR[cor] ?? cor};`, y_align: CENTRO}), texto(t))));
}

/** Linhas de lista: [[negrito, texto, canto], …] */
export function lista(itens) {
    return coluna('em-lista', itens.map(([a, b, c]) => linha('em-lista-linha',
        texto(a, 'em-forte'), texto(b, 'em-lista-meio', {x_expand: true}), c ? texto(c, 'em-lista-canto') : null)));
}

/** Gráfico de linhas. `series()` devolve [{cor, pontos: [número|null, …]}], com os pontos entre 0 e 1. */
export function grafico(series, altura = 64) {
    const a = new St.DrawingArea({x_expand: true, height: altura, style_class: 'em-grafico'});
    a.connect('repaint', () => {
        const cr = a.get_context(), [w, h] = a.get_surface_size();
        cr.setLineWidth(2.5);
        cr.setLineJoin(1);
        cr.setLineCap(1);
        for (const {cor, pontos} of series()) {
            cr.setSourceRGBA(...rgb(COR[cor] ?? cor), 1);
            let traco = false;
            pontos.forEach((v, i) => {
                if (v === null || v === undefined) {
                    traco = false;
                    return;
                }
                const x = 2 + i / Math.max(1, pontos.length - 1) * (w - 4), y = h - 3 - Math.max(0, Math.min(1, v)) * (h - 6);
                traco ? cr.lineTo(x, y) : cr.moveTo(x, y);
                traco = true;
            });
            cr.stroke();
        }
        cr.$dispose();
    });
    return a;
}

/** Anel com o número no meio, como na barra. */
export function anel(tam = 46) {
    const a = new St.DrawingArea({width: tam, height: tam, x_align: CENTRO});
    let v = null, cor = 'folha';
    a.poe = (valor, c = 'folha') => {
        if (valor === v && c === cor)
            return;
        [v, cor] = [valor, c];
        a.queue_repaint();
    };
    a.connect('repaint', () => {
        const cr = a.get_context(), [w, h] = a.get_surface_size(), z = w / 48;
        cr.setLineWidth(5 * z);
        cr.setSourceRGBA(...rgb(COR.veu), .17);
        cr.arc(w / 2, h / 2, 19 * z, 0, 2 * Math.PI);
        cr.stroke();
        if (v !== null) {
            cr.setSourceRGBA(...rgb(COR[cor]), 1);
            cr.arc(w / 2, h / 2, 19 * z, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * Math.max(0, Math.min(100, v)) / 100);
            cr.stroke();
        }
        const l = PangoCairo.create_layout(cr);
        const f = Pango.FontDescription.from_string('JetBrains Mono Bold');
        f.set_absolute_size(15 * z * Pango.SCALE);
        l.set_font_description(f);
        l.set_text(v === null ? '—' : String(v), -1);
        const [lw, lh] = l.get_pixel_size();
        cr.setSourceRGBA(...rgb(COR.texto), 1);
        cr.moveTo((w - lw) / 2, (h - lh) / 2);
        PangoCairo.show_layout(cr, l);
        cr.$dispose();
    });
    return a;
}

/** Campo de texto. `ic`: o ícone, ou null para nenhum. */
export function campo(dica, aoMudar, aoConfirmar, ic = 'search') {
    const e = new St.Entry({hint_text: dica, can_focus: true, style_class: 'em-campo', x_expand: true});
    if (ic)
        e.set_primary_icon(icone(ic, 18, 'nevoa'));
    if (aoMudar)
        e.clutter_text.connect('text-changed', () => aoMudar(e.get_text()));
    if (aoConfirmar)
        e.clutter_text.connect('activate', () => aoConfirmar(e.get_text()));
    return e;
}

/** Põe os blocos no lugar que grade.js calcula; a altura de cada um é a natural. O nome é único por cópia do arquivo. */
const Mosaico = GObject.registerClass({GTypeName: `EltobMosaico_${import.meta.url.replace(/\W+/g, '_')}`},
class Mosaico extends Clutter.LayoutManager {
    _init(G, itens, vao) {
        super._init();
        Object.assign(this, {_G: G, _itens: itens, _vao: vao});
    }

    _mede(caixa, largura) {
        const por_ = new Map(caixa.get_children().map(a => [a._bloco, a]));
        return [por_, this._G.mede(this._itens, largura, this._vao, (i, w) => {
            const a = por_.get(i.id);
            return a?.visible ? a.get_preferred_height(w)[1] : 0;
        })];
    }

    vfunc_get_preferred_width() {
        return [0, 0];
    }

    vfunc_get_preferred_height(caixa, largura) {
        const h = largura > 0 ? this._mede(caixa, largura)[1].altura : 0;
        return [h, h];
    }

    vfunc_allocate(caixa, onde) {
        const [por_, {caixas}] = this._mede(caixa, onde.get_width());
        for (const c of caixas) {
            const b = new Clutter.ActorBox();
            b.set_origin(onde.x1 + Math.round(c.x), onde.y1 + Math.round(c.y));
            b.set_size(Math.round(c.w), c.h);
            por_.get(c.id)?.allocate(b);
        }
    }
});

/**
 * Painel montado no laboratório: `itens` é a lista de grade.js e `monta(id, colunas)` devolve [ator, atualiza] ou null.
 * Bloco cujo ator fica invisível some sem deixar buraco. Devolve [ator, atualiza].
 */
export function mosaico(G, itens, vao, monta) {
    const w = new St.Widget({x_expand: true, layout_manager: new Mosaico(G, itens, vao)}), fs = [];
    for (const {id, w: colunas} of itens) {
        let x = null;
        try {
            x = monta(id, colunas);
        } catch (e) {
            logError(e, `Painel: bloco ${id}`);        // um bloco com erro não derruba os outros
        }
        if (!x)
            continue;
        const [ator, f] = Array.isArray(x) ? x : [x], b = coluna('em-bloco', ator);
        b._bloco = id;
        w.add_child(b);
        fs.push(() => {
            f?.();
            b.visible = ator.visible;
        });
    }
    return [w, () => fs.forEach(f => f())];
}

/** Tira o ator de onde está e devolve uma função que o põe de volta no mesmo lugar. */
export function empresta(ator) {
    const pai = ator.get_parent(), depois = ator.get_next_sibling();
    pai?.remove_child(ator);
    return () => {
        ator.get_parent()?.remove_child(ator);
        if (!pai)
            return;
        if (depois && depois.get_parent() === pai)
            pai.insert_child_below(ator, depois);
        else
            pai.add_child(ator);
    };
}
