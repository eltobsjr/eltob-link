// «Espelhar aqui»: a janela sem borda do scrcpy, encaixada onde o popup abre, com nome e botões em volta.
// O popup do Shell fica acima de qualquer janela, então não dá para pôr a janela dentro dele: ela fica
// por cima das outras e o painel é desenhado ao redor, sem cobrir a imagem (toque e teclado vão direto).
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {button, hbox, label, row} from './widgets.js';

export const DOCK_APP = '@here';
const TITLE = 'Eltob Link aqui';        // o mesmo de adb/link-adb
const GAP = 8;
const MAX_HEIGHT = 760;

export class Dock {
    // actions: {name(), stop(), key(nome)}
    constructor(anchor, actions) {
        this._anchor = anchor;
        this._actions = actions;
        this._window = null;
        this._head = this._foot = null;
        global.display.connectObject('window-created', (_d, window) => this._watch(window), this);
        Main.overview.connectObject('showing', () => this._show(false), 'hidden', () => this._show(true), this);
        // a extensão é desligada no bloqueio de tela: ao voltar, a janela já pode existir
        for (const actor of global.get_window_actors())
            this._watch(actor.meta_window);
    }

    _watch(window) {
        if (window.get_title() === TITLE)
            this._adopt(window);
        else
            window.connectObject('notify::title', () => window.get_title() === TITLE && this._adopt(window), this);
    }

    _adopt(window) {
        if (this._window === window)
            return;
        this._release();
        this._window = window;
        this._build();
        window.connectObject(
            'position-changed', () => this._follow(),
            'size-changed', () => this._follow(),
            'notify::minimized', () => this._show(!window.minimized),
            'unmanaged', () => this._release(), this);
        const actor = window.get_compositor_private();
        if (actor && !window.get_frame_rect().width)
            actor.connectObject('first-frame', () => this._place(), this);
        else
            this._place();
    }

    _build() {
        this._head = hbox('em-de-link link-doca link-doca-topo');
        const name = label(this._actions.name(), 'em-titulo');
        name.x_expand = true;
        this._head.add_child(name);
        this._head.add_child(button('', 'fecha', () => this._actions.stop(), 'danger', 'Encerrar'));
        this._foot = new St.BoxLayout({style_class: 'em-de-link link-doca link-doca-pe'});
        const keys = row(...[['Voltar', 'back'], ['Início', 'home'], ['Recentes', 'recents']]
            .map(([text, key]) => button(text, '', () => this._actions.key(key))));
        keys.x_expand = true;
        this._foot.add_child(keys);
        for (const actor of [this._head, this._foot])
            Main.layoutManager.addChrome(actor, {trackFullscreen: true});
    }

    _height(actor) {
        return actor.get_preferred_height(-1)[1];
    }

    // ao lado do ícone, dentro da área livre do monitor dele
    _place() {
        const window = this._window;
        const monitor = Main.layoutManager.findIndexForActor(this._anchor);
        const area = Main.layoutManager.getWorkAreaForMonitor(monitor);
        const frame = window.get_frame_rect();
        const aspect = frame.width && frame.height ? frame.width / frame.height : 9 / 19.5;
        const head = this._height(this._head);
        const foot = this._height(this._foot);
        let height = Math.min(area.height - head - foot - 2 * GAP, MAX_HEIGHT);
        let width = Math.round(height * aspect);
        const widest = Math.min(area.width - 2 * GAP, 900);
        if (width > widest) {          // celular deitado
            width = widest;
            height = Math.round(width / aspect);
        }
        const [ax, ay] = this._anchor.get_transformed_position();
        const clamp = (value, low, high) => Math.round(Math.max(low, Math.min(value, high)));
        const x = clamp(ax, area.x + GAP, area.x + area.width - width - GAP);
        const total = head + height + foot;
        const y = clamp(ay + this._anchor.height / 2 - total / 2, area.y + GAP, area.y + area.height - total - GAP);
        window.make_above();
        window.move_resize_frame(false, x, y + head, width, height);
        window.activate(global.get_current_time());
        this._follow();
    }

    _follow() {
        if (!this._window || !this._head)
            return;
        const frame = this._window.get_frame_rect();
        for (const actor of [this._head, this._foot])
            actor.width = frame.width;
        this._head.set_position(frame.x, frame.y - this._height(this._head));
        this._foot.set_position(frame.x, frame.y + frame.height);
    }

    _show(visible) {
        for (const actor of [this._head, this._foot]) {
            if (actor)
                actor.visible = visible && !this._window?.minimized;
        }
    }

    _release() {
        this._window?.get_compositor_private()?.disconnectObject(this);
        this._window?.disconnectObject(this);
        this._window = null;
        this._head?.destroy();
        this._foot?.destroy();
        this._head = this._foot = null;
    }

    destroy() {
        this._release();
        global.display.disconnectObject(this);
        Main.overview.disconnectObject(this);
        for (const actor of global.get_window_actors())
            actor.meta_window.disconnectObject(this);
    }
}
