// Ícone e popup do Eltob Link. Só desenha o estado do serviço e pede ações: sem polling.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import Pango from 'gi://Pango';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {mayShare, view} from './model.js';

const BUS = 'io.github.eltobsjr.Link';
const PATH = '/io/github/eltobsjr/Link';
const ICONS = Gio.File.new_for_uri(import.meta.url).get_parent().resolve_relative_path('icons/glass');

const icon = (name, size) => new St.Icon({
    gicon: new Gio.FileIcon({file: ICONS.get_child(`${name}-symbolic.svg`)}), icon_size: size,
});
const vbox = (style, props = {}) => new St.BoxLayout({style_class: style, orientation: Clutter.Orientation.VERTICAL, x_expand: true, ...props});
const hbox = (style, props = {}) => new St.BoxLayout({style_class: style, x_expand: true, ...props});

function label(text, style, props = {}) {
    const l = new St.Label({text, style_class: style, y_align: Clutter.ActorAlign.CENTER, ...props});
    l.clutter_text.ellipsize = Pango.EllipsizeMode.END;
    return l;
}

function paragraph(text) {
    const l = label(text, 'link-meta', {x_expand: true});
    l.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
    l.clutter_text.line_wrap = true;
    return l;
}

const Indicator = GObject.registerClass(
class LinkIndicator extends PanelMenu.Button {
    _init() {
        super._init(0.5, 'Eltob Link');
        this._cancel = new Gio.Cancellable();
        this._state = null;
        this._proxy = null;
        this._picker = null;
        this._selectionId = 0;
        this._lastShared = null;
        this._resultSeq = null;

        const bar = new St.BoxLayout({style_class: 'panel-status-menu-box'});
        this._barIcon = icon('phone', 18);
        this._barIcon.add_style_class_name('link-bar-icon');
        this._barValue = new St.Label({style_class: 'link-bar-value', y_align: Clutter.ActorAlign.CENTER, visible: false});
        bar.add_child(this._barIcon);
        bar.add_child(this._barValue);
        this.add_child(bar);

        this.menu.box.add_style_class_name('link-pop');
        this._content = vbox('link-pop-body');
        this.menu.box.add_child(this._content);
        this.menu.connect('open-state-changed', (_m, open) => {
            // o serviço caiu? abrir o menu o traz de volta
            if (open && this._proxy && !this._proxy.g_name_owner)
                this._call('Refresh', null, true);
        });

        Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, null, BUS, PATH, BUS, this._cancel,
            (_src, res) => {
                try {
                    this._proxy = Gio.DBusProxy.new_for_bus_finish(res);
                } catch (e) {
                    if (!e.matches(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                        logError(e, 'eltob-link');
                    return;
                }
                this._proxy.connectObject(
                    'g-properties-changed', (_p, changed) => this._changed(Object.keys(changed.deepUnpack())),
                    'notify::g-name-owner', () => this._sync(), this);
                this._sync();
                this._changed(['Settings', 'Desk']);
            });
        this._render();
    }

    _property(name) {
        const value = this._proxy.g_name_owner ? this._proxy.get_cached_property(name) : null;
        try {
            return value ? JSON.parse(value.unpack()) : null;
        } catch (e) {
            logError(e, `eltob-link: ${name} inválido`);
            return null;
        }
    }

    _changed(names) {
        if (names.includes('State'))
            this._sync();
        if (names.includes('Settings'))
            this._watchClipboard(this._property('Settings')?.auto_clipboard === true);
        if (names.includes('Desk'))
            this._tellMirrorError(this._property('Desk')?.result);
    }

    // o espelhamento pedido pelo popup não pode falhar calado
    _tellMirrorError(result) {
        const seq = result?.seq ?? 0;
        if (this._resultSeq !== null && seq !== this._resultSeq && result?.action === 'mirror' && !result.ok)
            Main.notify('Eltob Link', [result.text, result.hint].filter(Boolean).join('. '));
        this._resultSeq = seq;
    }

    // só o Shell vê a área de transferência no Wayland
    _watchClipboard(on) {
        const selection = global.display.get_selection();
        if (on === !!this._selectionId)
            return;
        if (!on) {
            selection.disconnect(this._selectionId);
            this._selectionId = 0;
            return;
        }
        this._selectionId = selection.connect('owner-changed', (_s, type) => {
            if (type !== Meta.SelectionType.SELECTION_CLIPBOARD || !view(this._state).near)
                return;
            const types = selection.get_mimetypes(type);
            St.Clipboard.get_default().get_text(St.ClipboardType.CLIPBOARD, (_c, text) => {
                if (this._cancel.is_cancelled() || !mayShare(text, types, this._lastShared))
                    return;
                this._lastShared = text;
                this._call('SendText', new GLib.Variant('(s)', [text]), true);
            });
        });
    }

    _sync() {
        this._state = this._property('State');
        this._render();
    }

    _call(method, args, quiet = false, done = null) {
        this._proxy?.call(method, args, Gio.DBusCallFlags.NONE, 10000, this._cancel, (proxy, res) => {
            try {
                proxy.call_finish(res);
                if (done)
                    Main.notify('Eltob Link', done);
            } catch (e) {
                if (e.matches(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                    return;
                Gio.DBusError.strip_remote_error(e);
                if (!quiet)
                    Main.notify('Eltob Link', e.message);
            }
        });
    }

    _render() {
        const v = view(this._state);
        this._barValue.text = v.bar.text;
        this._barValue.visible = v.bar.text !== '';
        this._barValue.style_class = `link-bar-value ${v.bar.state}`;
        if (v.bar.off)
            this._barIcon.add_style_class_name('off');
        else
            this._barIcon.remove_style_class_name('off');
        this.accessible_name = `Celular: ${v.subtitle}`;

        this._content.destroy_all_children();
        this._content.add_child(this._head(v));
        if (v.near) {
            this._content.add_child(this._status(v));
            if (v.status === 'no_adb')
                this._content.add_child(this._card('Tela e chamadas paradas', [paragraph('Ligue a «Depuração por Wi-Fi» no celular. O resto continua funcionando.')], '', 'warn'));
            if (v.notifications.length)
                this._content.add_child(this._card('Notificações', v.notifications.map(n => this._notification(n)), `${v.count} no celular`));
            this._content.add_child(this._row(
                this._button('Tela', 'phone', v.screen ? () => {
                    this.menu.close();
                    this._call('Mirror', new GLib.Variant('(ss)', ['', '']));
                } : null),
                this._button('Enviar', 'send', () => this._pickFiles())));
            this._content.add_child(this._row(
                this._button('Colar no celular', 'clip', () => this._paste()),
                this._button('Tocar', 'bell', () => this._call('Ring', null))));
            this._content.add_child(this._footer());
        } else if (v.status === 'no_device') {
            this._content.add_child(this._card('Como começar', [
                paragraph('1. Instale o KDE Connect no celular.'),
                paragraph('2. Conecte os dois na mesma rede.'),
                paragraph('3. Confira o código nos dois e aceite.'),
            ]));
            this._content.add_child(this._row(this._button('Parear celular', null, () => this._open('pareamento'), 'primary')));
        } else {
            this._content.add_child(this._card('Não encontrado', [paragraph(v.status === 'offline'
                ? 'Confira se o celular está na mesma rede e com o KDE Connect aberto.'
                : 'Não consegui falar com o KDE Connect neste PC.')]));
            this._content.add_child(this._row(this._button('Procurar de novo', 'refresh', () => this._call('Refresh', null), 'primary')));
        }
    }

    _head(v) {
        const head = hbox('link-head');
        head.add_child(new St.Bin({style_class: 'link-tile', child: icon('phone', 18), y_align: Clutter.ActorAlign.CENTER}));
        const titles = vbox('');
        titles.add_child(label(v.name, 'link-title'));
        titles.add_child(label(v.subtitle, 'link-meta'));
        head.add_child(titles);
        if (v.badge)
            head.add_child(label(v.badge[0].toLocaleUpperCase(), `link-badge ${v.badge[1]}`));
        return head;
    }

    _card(title, children, meta = '', kind = '') {
        const card = vbox(`link-card ${kind}`);
        if (title) {
            const top = hbox('');
            top.add_child(label(title.toLocaleUpperCase(), 'link-section', {x_expand: true}));
            if (meta)
                top.add_child(label(meta, 'link-meta'));
            card.add_child(top);
        }
        for (const child of children)
            card.add_child(child);
        return card;
    }

    _status(v) {
        const grid = hbox('link-grid');
        grid.layout_manager.homogeneous = true;
        for (const [title, figure, extra] of [['Bateria', v.battery, ''], ['Sinal', v.signal, v.signalExtra]]) {
            const cell = vbox('');
            cell.add_child(label(title.toLocaleUpperCase(), 'link-section'));
            const line = hbox('link-figure-line');
            line.add_child(label(figure, 'link-figure'));
            if (extra)
                line.add_child(label(extra, 'link-meta', {y_align: Clutter.ActorAlign.END}));
            cell.add_child(line);
            grid.add_child(cell);
        }
        return this._card('', [grid]);
    }

    _notification(n) {
        const row = hbox('link-row');
        row.add_child(new St.Bin({style_class: 'link-avatar', child: new St.Label({text: n.letter}), y_align: Clutter.ActorAlign.CENTER}));
        const texts = vbox('', {y_align: Clutter.ActorAlign.CENTER});
        texts.add_child(label(n.name, 'link-name'));
        texts.add_child(label(n.detail.replace(/\s+/g, ' '), 'link-meta'));
        row.add_child(texts);
        if (n.time)
            row.add_child(label(n.time, 'link-meta'));
        return row;
    }

    _button(text, iconName, action, kind = '') {
        const inner = new St.BoxLayout({style_class: 'link-btn-box', x_align: Clutter.ActorAlign.CENTER});
        if (iconName)
            inner.add_child(icon(iconName, 16));
        if (text)
            inner.add_child(label(text, ''));
        const button = new St.Button({
            style_class: `link-btn ${kind}`, child: inner, x_expand: text !== '',
            reactive: !!action, can_focus: !!action, accessible_name: text || iconName,
        });
        if (action)
            button.connect('clicked', action);
        else
            button.add_style_pseudo_class('insensitive');
        return button;
    }

    _row(...children) {
        const row = hbox('link-btns');
        for (const child of children)
            row.add_child(child);
        return row;
    }

    _footer() {
        return this._row(this._button('Abrir janela', null, () => this._open(), 'primary'),
            this._button('', 'set', () => this._open('ajustes'), 'icon'));
    }

    _open(page = 'inicio') {
        this.menu.close();
        const app = GLib.build_filenamev([GLib.get_user_data_dir(), 'eltob-link', 'app', 'eltob-link']);
        try {
            Gio.Subprocess.new(['/usr/bin/python3', app, '--page', page], Gio.SubprocessFlags.NONE);
        } catch (e) {
            logError(e, 'eltob-link: não abri a janela');
            Main.notify('Eltob Link', 'Não consegui abrir a janela');
        }
    }

    _paste() {
        St.Clipboard.get_default().get_text(St.ClipboardType.CLIPBOARD, (_c, text) => {
            if (!this._cancel.is_cancelled())
                this._call('SendText', new GLib.Variant('(s)', [text ?? '']), false, 'Texto enviado ao celular');
        });
    }

    _pickFiles() {
        this.menu.close();
        if (this._picker)
            return;
        try {
            // --filename: o portal guarda a última pasta por app e mostra erro se ela sumiu
            this._picker = Gio.Subprocess.new(['zenity', '--file-selection', '--multiple', '--separator=\n',
                `--filename=${GLib.get_home_dir()}/`, '--title=Enviar para o celular'],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
        } catch (e) {
            Main.notify('Eltob Link', 'Instale o zenity para escolher arquivos');
            return;
        }
        this._picker.communicate_utf8_async(null, this._cancel, (proc, res) => {
            let files = [];
            try {
                const [, out] = proc.communicate_utf8_finish(res);
                files = (out ?? '').split('\n').filter(f => f.trim());
            } catch (e) {
                return;
            }
            this._picker = null;
            if (files.length)
                this._call('SendFiles', new GLib.Variant('(as)', [files]), false, `${files.length} arquivo(s) enviado(s) ao celular`);
        });
    }

    destroy() {
        this._watchClipboard(false);
        this._cancel.cancel();
        this._picker?.force_exit();
        this._picker = null;
        this._proxy?.disconnectObject(this);
        this._proxy = null;
        super.destroy();
    }
});

export default class EltobLinkExtension extends Extension {
    enable() {
        this._indicator = new Indicator();
        Main.panel.addToStatusArea(this.uuid, this._indicator);
    }

    disable() {
        this._indicator.destroy();
        this._indicator = null;
    }
}
