// Ícone e popup do Eltob Link. Só desenha o estado do serviço e pede ações: sem polling.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {DOCK_APP, Dock} from './dock.js';
import {TABS, mayShare, view} from './model.js';
import {PANES} from './tabs.js';
import {Tema} from './tema.js';
import {button, card, hbox, icon, label, paragraph, row, vbox} from './widgets.js';

const BUS = 'io.github.eltobsjr.Link';
const PATH = '/io/github/eltobsjr/Link';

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
        this._tab = 'inicio';
        this._drafts = new Map();
        this._fields = new Map();
        this._thumbs = new Map();
        this._pending = new Set();      // ações pedidas daqui, para avisar o resultado
        this._signature = '';
        this._later = 0;
        this.chat = null;               // conversa aberta: {thread, number, name}
        this.files = [];                // anexos da mensagem
        this._dock = new Dock(this, {
            name: () => this.view?.name || 'Celular',
            stop: () => this._call('StopMirror', new GLib.Variant('(s)', [DOCK_APP])),
            key: name => this._call('Action', new GLib.Variant('(sas)', [name, []])),
        });

        const bar = new St.BoxLayout({style_class: 'panel-status-menu-box'});
        this._barIcon = icon('phone', 18);
        this._barIcon.add_style_class_name('link-bar-icon');
        this._barValue = new St.Label({style_class: 'link-bar-value', y_align: Clutter.ActorAlign.CENTER, visible: false});
        bar.add_child(this._barIcon);
        bar.add_child(this._barValue);
        this.add_child(bar);

        this.menu.box.add_style_class_name('link-pop');
        this._head = vbox('link-pop-body');
        this._tabs = hbox('link-tabs');
        this._tabName = label('', 'link-section');
        this._body = vbox('link-pop-body');
        this._scroll = new St.ScrollView({style_class: 'link-scroll', hscrollbar_policy: St.PolicyType.NEVER,
            overlay_scrollbars: true, child: this._body});
        this._foot = vbox('link-pop-body');
        const root = vbox('link-pop-body');
        for (const part of [this._head, this._tabs, this._tabName, this._scroll, this._foot])
            root.add_child(part);
        this.menu.box.add_child(root);
        this._tabButtons = new Map(TABS.map(([id, name, glyph]) => {
            const b = new St.Button({style_class: 'link-tab', child: icon(glyph, 16), can_focus: true,
                x_expand: true, x_align: Clutter.ActorAlign.CENTER, accessible_name: name});
            b.connect('clicked', () => this.showTab(id));
            this._tabs.add_child(b);
            return [id, b];
        }));
        this.menu.connect('open-state-changed', (_m, open) => {
            if (!open)
                return;
            // o serviço caiu? abrir o menu o traz de volta
            if (this._proxy && !this._proxy.g_name_owner)
                this._call('Refresh', null, true);
            const monitor = Main.layoutManager.findMonitorForActor(this) ?? Main.layoutManager.primaryMonitor;
            const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor;
            this._scroll.style = `height: ${Math.max(240, Math.min(500, Math.floor(monitor.height / scale) - 260))}px;`;
            if (this.view.near)
                PANES[this._tab].open?.(this);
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
        if (names.every(n => n === 'GamepadState' || n === 'SpeakerState'))
            return;                 // o teste dos botões e o atraso do som são só da janela; não redesenham o pop-up
        if (names.includes('State'))
            this._state = this._property('State');
        if (names.includes('Settings'))
            this._watchClipboard(this._property('Settings')?.auto_clipboard === true);
        if (names.includes('Desk'))
            this._tellResult(this._property('Desk')?.result);
        this._render();
    }

    // o que foi pedido pelo popup não pode falhar calado
    _tellResult(result) {
        const seq = result?.seq ?? 0;
        if (this._resultSeq !== null && seq !== this._resultSeq && result &&
            (this._pending.delete(result.action) || result.action === 'mirror') &&
            (!result.ok || ['screenshot', 'pull-photo'].includes(result.action)))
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
        this._proxy?.call(method, args, Gio.DBusCallFlags.NONE, 15000, this._cancel, (proxy, res) => {
            try {
                proxy.call_finish(res);
                if (typeof done === 'function')
                    done();
                else if (done)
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
        this.view = v;
        this.state = this._state;
        this._barValue.text = v.bar.text;
        this._barValue.visible = v.bar.text !== '';
        this._barValue.style_class = `link-bar-value ${v.bar.state}`;
        if (v.bar.off)
            this._barIcon.add_style_class_name('off');
        else
            this._barIcon.remove_style_class_name('off');
        this.accessible_name = `Celular: ${v.subtitle}`;

        this._head.destroy_all_children();
        this._head.add_child(this._header(v));
        this._tabs.visible = this._tabName.visible = v.near;
        this.rebuild();
    }

    // redesenha o corpo só quando muda algo que a aba mostra (ou com `force`)
    rebuild(force = false) {
        const v = this.view;
        const pane = PANES[this._tab];
        const signature = v.near
            ? JSON.stringify([this._tab, this.chat, this.files.length, ...pane.keys.map(k => this._raw(k))])
            : JSON.stringify([v.status]);
        if (!force && signature === this._signature)
            return;
        const same = this._signature.startsWith(signature.slice(0, signature.indexOf(',') + 1));
        this._signature = signature;

        // o que a pessoa está digitando sobrevive ao redesenho
        const focus = global.stage.key_focus;
        let typing = null;
        let cursor = -1;
        for (const [key, entry] of this._fields) {
            if (focus === entry.clutter_text) {
                typing = key;
                cursor = entry.clutter_text.cursor_position;
            }
        }
        if (focus && this._scroll.contains(focus))
            this.menu.actor.grab_key_focus();
        const position = this._scroll.vadjustment.value;
        this._fields.clear();
        this._detachThumbs();
        this._body.destroy_all_children();
        this._foot.destroy_all_children();

        for (const [id, b] of this._tabButtons)
            b.style_class = `link-tab ${id === this._tab ? 'on' : ''}`;
        this._tabName.text = TABS.find(t => t[0] === this._tab)[1].toLocaleUpperCase();
        if (v.near) {
            for (const actor of pane.build(this))
                this._body.add_child(actor);
            this._foot.add_child(row(button('Abrir janela', '', () => this.openWindow(this._tab), 'primary')));
        } else {
            this._buildAway(v);
        }

        const entry = typing && this._fields.get(typing);
        if (entry) {
            entry.grab_key_focus();
            entry.clutter_text.set_cursor_position(cursor);
            entry.clutter_text.set_selection_bound(cursor);
        }
        // conversa começa no fim; o resto fica onde a pessoa estava
        const target = this._tab === 'mensagens' && this.chat ? Infinity : same ? position : 0;
        if (!this._later) {
            this._later = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
                this._later = 0;
                const a = this._scroll.vadjustment;
                a.value = Math.min(this._target, a.upper - a.page_size);
                return GLib.SOURCE_REMOVE;
            });
        }
        this._target = target;
    }

    _buildAway(v) {
        if (v.status === 'no_device') {
            this._body.add_child(card('Como começar', [
                paragraph('1. Instale o Eltob Link no celular.'),
                paragraph('2. Conecte os dois na mesma rede.'),
                paragraph('3. Confira o código nos dois e aceite.'),
            ]));
            this._foot.add_child(row(button('Parear celular', '', () => this.openWindow('pareamento'), 'primary')));
        } else {
            this._body.add_child(card('Não encontrado', [paragraph(v.status === 'offline'
                ? 'Confira se o celular está na mesma rede e com o Eltob Link aberto.'
                : 'Não consegui falar com o serviço de conexão neste PC.')]));
            this._foot.add_child(row(button('Procurar de novo', 'refresh', () => this._call('Refresh', null), 'primary')));
        }
    }

    _header(v) {
        const head = hbox('link-head');
        head.add_child(new St.Bin({style_class: 'link-tile', child: icon('phone', 18), y_align: Clutter.ActorAlign.CENTER}));
        const titles = vbox('');
        titles.add_child(label(v.name, 'link-title'));
        titles.add_child(label(v.subtitle, 'link-meta'));
        head.add_child(titles);
        if (v.badge)
            head.add_child(label(v.badge[0].toLocaleUpperCase(), `link-badge ${v.badge[1]}`, {y_expand: false}));
        return head;
    }

    // ---- o que as abas usam

    showTab(id) {
        this._tab = id;
        this.chat = null;
        this.files = [];
        this.rebuild(true);
        PANES[id].open?.(this);
    }

    openChat(chat) {
        this.chat = chat;
        this.files = [];
        if (chat?.thread)
            this._call('OpenConversation', new GLib.Variant('(s)', [chat.thread]));
        this.rebuild(true);
    }

    _raw(name) {
        return this._proxy?.g_name_owner ? this._proxy.get_cached_property(name)?.unpack() ?? '' : '';
    }

    data(name) {
        return this._proxy ? this._property(name) : null;
    }

    // ui.call('Metodo', '(ss)', a, b, depois)
    call(method, signature = null, ...args) {
        const done = typeof args.at(-1) === 'function' ? args.pop() : null;
        this._call(method, signature ? new GLib.Variant(signature, args) : null, false, done);
    }

    act(name, args) {
        this._pending.add(name);
        this.call('Action', '(sas)', name, args);
    }

    setting(key, value) {
        this.call('SetSetting', '(ss)', key, JSON.stringify(value));
    }

    draft(key) {
        return this._drafts.get(key) ?? '';
    }

    clearDraft(key) {
        this._drafts.delete(key);
        const entry = this._fields.get(key);
        if (entry)
            entry.text = '';
    }

    setDraft(entry, text) {
        entry.text = text;
    }

    // campo de texto com rascunho guardado por chave
    field(key, hint, onActivate = null, onChange = null) {
        const entry = new St.Entry({style_class: 'link-input', hint_text: hint, text: this.draft(key),
            can_focus: true, x_expand: true});
        entry.clutter_text.connect('text-changed', () => {
            this._drafts.set(key, entry.text);
            onChange?.();
        });
        if (onActivate)
            entry.clutter_text.connect('activate', () => onActivate());
        this._fields.set(key, entry);
        return entry;
    }

    // miniatura carregada fora do laço principal (as fotos vêm do celular pela rede)
    thumbnail(path) {
        let actor = this._thumbs.get(path);
        if (!actor) {
            const context = St.ThemeContext.get_for_stage(global.stage);
            actor = St.TextureCache.get_default().load_file_async(Gio.File.new_for_path(path), -1, 98,
                context.scale_factor, this.get_resource_scale());
            // só a altura: pedindo os dois lados, o cache estica a foto até o quadrado
            actor.set({x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER,
                content_gravity: Clutter.ContentGravity.RESIZE_ASPECT});
            this._thumbs.set(path, actor);
        }
        return actor;
    }

    // as miniaturas sobrevivem ao redesenho: saem do botão antes de ele ser destruído
    _detachThumbs() {
        for (const actor of this._thumbs.values())
            actor.get_parent()?.set_child(null);
    }

    close() {
        this.menu.close();
    }

    launch(address) {
        this.menu.close();
        try {
            Gio.AppInfo.launch_default_for_uri(address, global.create_app_launch_context(0, -1));
        } catch (e) {
            Main.notify('Eltob Link', 'Não consegui abrir o arquivo');
        }
    }

    mirror(app, name) {
        this.menu.close();
        this._call('Mirror', new GLib.Variant('(ss)', [app, name]));
    }

    // «Espelhar aqui»: a tela encaixada no lugar do popup (dock.js)
    mirrorHere() {
        this.mirror(DOCK_APP, 'Ao lado da barra');
        Main.notify('Eltob Link', 'Abrindo a tela do celular…');
    }

    paste() {
        this._paste();
    }

    sendFiles() {
        this._pickFiles(files => this._call('SendFiles', new GLib.Variant('(as)', [files]), false,
            `${files.length} arquivo(s) enviado(s) ao celular`));
    }

    attach() {
        this._pickFiles(files => {
            this.files = files;
            this.rebuild(true);
            this.menu.open();
        });
    }

    openWindow(page) {
        this._open(page);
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

    _pickFiles(chosen) {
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
            this._picker = null;        // também quando falha: senão o seletor nunca mais abre
            try {
                const [, out] = proc.communicate_utf8_finish(res);
                files = (out ?? '').split('\n').filter(f => f.trim());
            } catch (e) {
                return;
            }
            if (files.length)
                chosen(files);
        });
    }

    destroy() {
        this._watchClipboard(false);
        this._cancel.cancel();
        this._dock.destroy();
        if (this._later)
            GLib.source_remove(this._later);
        this._later = 0;
        this._detachThumbs();
        for (const actor of this._thumbs.values())
            actor.destroy();
        this._thumbs.clear();
        this._picker?.force_exit();
        this._picker = null;
        this._proxy?.disconnectObject(this);
        this._proxy = null;
        super.destroy();
    }
});

export default class EltobLinkExtension extends Extension {
    enable() {
        this._tema = new Tema('link');
        this._indicator = new Indicator();
        Main.panel.addToStatusArea(this.uuid, this._indicator);
    }

    disable() {
        this._indicator?.destroy();
        this._indicator = null;
        this._tema?.destroy();
        this._tema = null;
    }
}
