// Só no shell isolado: muda o KDE Connect falso e captura a barra e o popup em cada estado.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

Gio._promisify(Shell.Screenshot.prototype, 'screenshot', 'screenshot_finish');
const L = (...a) => console.log('RIG', ...a);
const wait = ms => new Promise(r => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => { r(); return GLib.SOURCE_REMOVE; }));

async function snap(path) {
    const stream = Gio.File.new_for_path(path).replace(null, false, Gio.FileCreateFlags.NONE, null);
    await new Shell.Screenshot().screenshot(false, stream);
    stream.close(null);
}

function fake(method, args) {
    return Gio.DBus.session.call_sync('org.kde.kdeconnect', '/modules/kdeconnect', 'org.kde.kdeconnect.Fake',
        method, args, null, Gio.DBusCallFlags.NONE, 3000, null);
}
const set = (key, type, value) => fake('Set', new GLib.Variant('(ssv)', ['abc', key, new GLib.Variant(type, value)]));
const post = (...a) => fake('Post', new GLib.Variant('(sssss)', ['abc', ...a]));

// tudo o que dá para clicar ou digitar: a lista tem de ser a mesma em todos os temas
const controles = a => [...a.can_focus || a.reactive && a.accessible_name ? [`${a.constructor.name}:${a.accessible_name || a.hint_text || ''}`] : [],
    ...a.get_children().flatMap(controles)];

export default class Harness extends Extension {
    enable() {
        this._run().catch(e => L('ERRO', e, e.stack));
    }

    disable() {}

    // cada aba do popup, uma conversa e a digitação (que precisa sobreviver ao redesenho)
    async _popup(link, dir) {
        const look = async name => {
            await wait(1800);
            await snap(`${dir}/popup-${name}.png`);
            L('ok', `popup-${name}`, link.menu.box.width, link.menu.box.height);
            L('controles', name, controles(link.menu.box).join(' | '));
        };
        link.menu.open(false);
        for (const id of ['avisos', 'mensagens', 'ligar', 'fotos', 'arquivos', 'apps', 'tela', 'ajustes']) {
            link.showTab(id);
            await look(id);
        }
        link.showTab('mensagens');
        link.openChat({thread: '7', number: null, name: 'Ana Souza'});
        await look('conversa');
        link.showTab('mensagens');
        await wait(800);
        const keyboard = Clutter.get_default_backend().get_default_seat()
            .create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        link._fields.get('search').grab_key_focus();
        for (const char of 'ana') {
            for (const state of [Clutter.KeyState.PRESSED, Clutter.KeyState.RELEASED]) {
                keyboard.notify_keyval(GLib.get_monotonic_time(), Clutter.unicode_to_keysym(char.codePointAt(0)), state);
                await wait(60);
            }
        }
        await wait(500);
        link.rebuild(true);
        await wait(500);
        const entry = link._fields.get('search');
        L('digitado', JSON.stringify(entry.text), 'foco', global.stage.key_focus === entry.clutter_text,
            'cursor', entry.clutter_text.cursor_position, 'aberto', link.menu.isOpen);
        await look('digitando');
        link.showTab('inicio');
        link.menu.close(false);
        await wait(400);
    }

    async _run() {
        const dir = GLib.getenv('RIG_DIR');
        await wait(7000);
        const link = Main.panel.statusArea['link@eltobsjr.github.io'];
        if (!link)
            return L('ERRO sem o indicador', Object.keys(Main.panel.statusArea).join(','));
        post('1', 'Gmail', 'Reunião remarcada', 'Para quinta, às 10h');
        post('2', 'Nubank', 'Compra aprovada', 'No débito');
        post('3', 'WhatsApp', 'Ana Souza', 'Consegue ver o arquivo hoje?');
        await wait(1500);
        await snap(`${dir}/barra.png`);
        const shot = async name => {
            link.menu.open(false);
            await wait(1500);
            await snap(`${dir}/${name}.png`);
            L('ok', name, link.menu.box.width, link.menu.box.height);
            link.menu.close(false);
            await wait(400);
        };
        await shot('conectado');
        await this._popup(link, dir);
        set('charge', 'i', 12);
        await wait(800);
        await shot('bateria-baixa');
        set('isReachable', 'b', false);
        await wait(800);
        await shot('offline');
        set('isPaired', 'b', false);
        await wait(800);
        await shot('sem-celular');
        // a janela, no display do shell isolado
        const app = GLib.build_filenamev([GLib.get_user_data_dir(), 'eltob-link', 'app', 'eltob-link']);
        const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.NONE});
        launcher.setenv('WAYLAND_DISPLAY', GLib.getenv('RIG_TELA'), true);
        const open = page => launcher.spawnv(['/usr/bin/python3', app, '--page', page]);
        const window = async (page, name) => {
            open(page);
            await wait(name === 'janela-inicio' ? 5000 : 2000);
            await snap(`${dir}/${name}.png`);
            L('ok', name);
        };
        set('isPaired', 'b', true);
        set('isReachable', 'b', true);
        set('charge', 'i', 78);
        // «Espelhar aqui»: uma janela de mentira com o título do scrcpy encaixado
        launcher.spawnv(['/usr/bin/python3', '-c', [
            'import gi; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk, GLib',
            'w = Gtk.Window(title="Eltob Link aqui", decorated=False, default_width=360, default_height=780)',
            'w.set_child(Gtk.Label(label="tela do celular")); w.present()',
            'GLib.timeout_add_seconds(4, lambda: exit())', 'GLib.MainLoop().run()'].join('\n')]);
        await wait(2500);
        await snap(`${dir}/espelhar-aqui.png`);
        const docked = global.get_window_actors().map(a => a.meta_window).find(w => w.get_title() === 'Eltob Link aqui');
        const rect = docked?.get_frame_rect();
        L('encaixada', rect ? `${rect.x},${rect.y} ${rect.width}x${rect.height} acima ${docked.is_above()}` : 'não abriu');
        await wait(3000);
        L('painel sumiu', link._dock._window === null && link._dock._head === null);
        await window('inicio', 'janela-inicio');
        await window('ajustes', 'janela-ajustes');
        set('isPaired', 'b', false);
        await window('pareamento', 'janela-pareamento');
        const svc = (method, params = null) => Gio.DBus.session.call('io.github.eltobsjr.Link',
            '/io/github/eltobsjr/Link', 'io.github.eltobsjr.Link', method, params, null,
            Gio.DBusCallFlags.NONE, -1, null, null);
        svc('PairAdb', new GLib.Variant('(ss)', ['', '']));
        await window('pareamento', 'janela-qr');
        svc('CancelAdb');
        set('isPaired', 'b', true);
        svc('Diagnose');
        await wait(8000);
        await window('ajustes', 'janela-diagnostico');
        svc('CancelPair', new GLib.Variant('(s)', ['abc']));
        set('isPaired', 'b', true);
        for (const page of ['inicio', 'mensagens', 'avisos', 'chamadas', 'fotos', 'arquivos', 'apps', 'tela', 'controles', 'segunda', 'jogo', 'terminal', 'som', 'ajustes']) {
            if (page === 'mensagens') {
                // a janela fechada e reaberta volta à conversa aberta no serviço
                svc('LoadConversations');
                await wait(800);
                svc('OpenConversation', new GLib.Variant('(s)', ['7']));
                await wait(800);
                global.get_window_actors().map(a => a.meta_window).find(w => w.get_title() === 'Eltob Link')
                    ?.delete(global.get_current_time());
                await wait(1500);
                open(page);
                await wait(3000);
            }
            await window(page, `pagina-${page}`);
        }
        const pid = global.get_window_actors().map(a => a.meta_window).find(w => w.get_title() === 'Eltob Link');
        L('janela', pid ? `${pid.get_frame_rect().width}x${pid.get_frame_rect().height}` : 'não abriu');
        pid?.delete(global.get_current_time());
        L('DONE');
    }
}
