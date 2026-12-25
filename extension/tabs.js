// O conteúdo de cada aba do popup. Cada uma diz do que depende (sig), o que pedir ao abrir
// (open) e monta os atores (build). `ui` é o indicador: dados, chamadas e estado da tela.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import {callText, matches, when} from './model.js';
import {avatar, button, card, hbox, icon, item, label, paragraph, row, toggle, vbox} from './widgets.js';

const HELP_ADB = 'Precisa da Depuração por Wi-Fi: faça o pareamento do canal «Tela e chamadas».';
const KEYS = [['Voltar', 'back'], ['Início', 'home'], ['Recentes', 'recents'],
    ['Volume −', 'volume-down'], ['Tela', 'power'], ['Volume +', 'volume-up']];

const uri = path => Gio.File.new_for_path(path).get_uri();
const action = (ui, name, ...args) => ui.act(name, args);
const adbReady = ui => ![undefined, null, 'never'].includes(ui.state?.adb);
const needAdb = ui => card('Indisponível', [paragraph(HELP_ADB), row(button('Parear', '', () => ui.openWindow('pareamento'), 'primary'))]);

// lista que se refaz sozinha enquanto a pessoa digita, sem recriar o campo
function searchable(ui, key, hint, fill, onActivate = null) {
    const list = vbox('link-list');
    const refill = () => {
        list.destroy_all_children();
        fill(list, ui.draft(key));
    };
    const field = ui.field(key, hint, onActivate, refill);
    refill();
    return [field, list];
}

// ---- Início

function inicio(ui) {
    const v = ui.view;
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
    const out = [card('', [grid])];
    if (v.status === 'no_adb')
        out.push(card('Tela e chamadas paradas', [paragraph('Ligue a «Depuração por Wi-Fi» no celular. O resto continua funcionando.')], '', 'warn'));
    out.push(row(
        button('Tela', 'phone', v.screen ? () => ui.mirror('', '') : null),
        button('Enviar', 'send', () => ui.sendFiles())));
    out.push(row(
        button('Colar no celular', 'clip', () => ui.paste()),
        button('Tocar', 'bell', () => ui.call('Ring'))));

    const media = ui.data('Media') ?? {};
    if (media.title) {
        const act = name => () => ui.call('MediaAction', '(s)', name);
        out.push(card('Tocando no celular', [
            item({title: media.title, detail: [media.artist, media.player].filter(Boolean).join(' · ')}),
            row(button('', 'previous', act('Previous'), '', 'Anterior'),
                button('', media.playing ? 'pause' : 'play', act('PlayPause'), 'primary', 'Tocar ou pausar'),
                button('', 'next', act('Next'), '', 'Próxima'))]));
    }

    out.push(access(ui));

    const last = v.notifications[0];
    if (last) {
        out.push(card('Último aviso', [item({title: last.name, detail: last.detail, lead: avatar(last.letter), end: last.time,
            action: () => ui.showTab('avisos')})], `${v.count} no celular`));
    }
    return out;
}

// ---- Avisos

function avisos(ui) {
    const list = ui.data('Notifications') ?? [];
    if (!list.length)
        return [card('Tudo em dia', [paragraph('Nenhuma notificação no celular.')])];
    return list.slice(0, 30).map(n => {
        const key = `reply:${n.id}`;
        const send = () => {
            const text = ui.draft(key).trim();
            if (!text)
                return;
            ui.call('Reply', '(ss)', n.id, text);
            ui.clearDraft(key);
        };
        const dismiss = n.dismissable ? button('', 'close', () => ui.call('Dismiss', '(s)', n.id), '', 'Dispensar') : null;
        return card('', [
            item({title: n.title || n.app, detail: [n.app, when(n.at)].filter(Boolean).join(' · '),
                lead: avatar(n.app || n.title, n.icon), end: dismiss}),
            n.text ? paragraph(n.text, 'link-text') : null,
            n.reply ? row(ui.field(key, 'Responder…', send), button('', 'send', send, 'primary', 'Enviar resposta')) : null,
        ]);
    });
}

// ---- Mensagens

function conversation(ui) {
    const {thread, number, name} = ui.chat;
    const data = ui.data('Messages') ?? {};
    const head = row(button('', 'back', () => ui.openChat(null), '', 'Voltar'),
        label(name, 'link-name', {x_expand: true}));
    const bubbles = vbox('link-list');
    for (const m of thread !== null && data.thread === thread ? data.items : []) {
        const side = m.out ? Clutter.ActorAlign.END : Clutter.ActorAlign.START;
        for (const a of m.attachments) {
            const open = button(`Anexo (${a.mime.split('/')[0] === 'image' ? 'foto' : a.mime.split('/')[0]})`, 'attach',
                () => ui.call('OpenAttachment', '(ss)', String(a.part), a.id));
            open.x_expand = false;
            open.x_align = side;
            bubbles.add_child(open);
        }
        if (m.body) {
            const bubble = new St.Bin({style_class: `link-bubble ${m.out ? 'out' : ''}`, x_align: side,
                child: paragraph(m.body, '')});
            bubbles.add_child(bubble);
        }
        bubbles.add_child(label(when(m.at), 'link-meta', {x_align: side, x_expand: true}));
    }
    const key = `sms:${thread ?? number}`;
    const send = () => {
        const text = ui.draft(key).trim();
        if (!text && !ui.files.length)
            return;
        const sent = () => {
            ui.clearDraft(key);
            ui.files = [];
            if (thread !== null)
                ui.call('OpenConversation', '(s)', thread);
            ui.rebuild(true);
        };
        if (thread !== null)
            ui.call('SendMessage', '(ssas)', thread, text, ui.files, sent);
        else
            ui.call('NewMessage', '(ss)', number, text, sent);
    };
    const composer = row(
        thread !== null ? button('', 'attach', () => ui.attach(), ui.files.length ? 'primary' : '', 'Anexar') : hbox('', {x_expand: false}),
        ui.field(key, ui.files.length ? `${ui.files.length} anexo(s)` : 'Escreva a mensagem', send),
        button('', 'send', send, 'primary', 'Enviar'));
    return [head, bubbles, composer];
}

function mensagens(ui) {
    if (ui.chat)
        return conversation(ui);
    const start = () => {
        const text = ui.draft('search').trim();
        if (text.replace(/\D/g, '').length >= 3)
            ui.openChat({thread: null, number: text, name: `Nova mensagem para ${text}`});
    };
    return searchable(ui, 'search', 'Procurar ou digitar um número', (list, query) => {
        const found = (ui.data('Conversations') ?? []).filter(c => matches(query, c.name, c.number, c.last));
        for (const c of found.slice(0, 30)) {
            list.add_child(item({title: (c.unread ? '• ' : '') + c.name, detail: c.last, end: when(c.at),
                lead: avatar(c.name, c.photo), action: () => ui.openChat({thread: c.thread, number: null, name: c.name})}));
        }
        if (query.trim() && !found.length) {
            for (const p of (ui.data('Contacts') ?? []).filter(p => p.numbers.length && matches(query, p.name, ...p.numbers)).slice(0, 8)) {
                list.add_child(item({title: p.name, detail: p.numbers[0], lead: avatar(p.name, p.photo),
                    action: () => ui.openChat({thread: null, number: p.numbers[0], name: p.name})}));
            }
        }
        if (!list.get_n_children()) {
            list.add_child(paragraph(query ? 'Aperte Enter para escrever a este número.'
                : 'Nenhuma conversa ainda. No app do celular, permita o acesso a SMS.'));
        }
    }, start);
}

// ---- Ligar

function ligar(ui) {
    if (!adbReady(ui))
        return [needAdb(ui)];
    const call = () => {
        const number = ui.draft('dial').trim();
        if (number.replace(/\D/g, '').length >= 3)
            action(ui, 'call', number);
    };
    let entry = null;
    const [field, list] = searchable(ui, 'dial', 'Número ou nome', (box, query) => {
        const people = query.trim()
            ? (ui.data('Contacts') ?? []).filter(p => p.numbers.length && matches(query, p.name, ...p.numbers)).slice(0, 6) : [];
        const desk = ui.data('Desk') ?? {};
        const rows = people.length
            ? people.map(p => item({title: p.name, detail: p.numbers[0], lead: avatar(p.name, p.photo),
                action: () => ui.setDraft(entry, p.numbers[0])}))
            : (desk.calls ?? []).slice(0, 15).map(c => item({title: c.name || c.number || 'Sem número', detail: callText(c),
                end: when(c.date), lead: avatar(c.name || '#'), action: () => ui.setDraft(entry, c.number)}));
        if (!rows.length)
            rows.push(paragraph((desk.busy ?? []).includes('calllog') ? 'Carregando…' : 'Sem ligações para mostrar.'));
        box.add_child(card(people.length ? 'Contatos' : 'Histórico', rows));
    }, call);
    entry = field;
    const pad = vbox('link-list');
    for (const line of ['123', '456', '789', '*0#'])
        pad.add_child(row(...[...line].map(k => button(k, '', () => ui.setDraft(entry, ui.draft('dial') + k), 'key'))));
    return [
        row(field, button('', 'erase', () => ui.setDraft(entry, ui.draft('dial').slice(0, -1)), '', 'Apagar')),
        pad,
        row(button('Ligar', 'call', call, 'primary'), button('Atender', 'call', () => action(ui, 'answer')),
            button('Desligar', 'close', () => action(ui, 'hangup'), 'danger')),
        list,
    ];
}

// ---- Fotos

function fotos(ui) {
    const photos = ui.data('Files')?.photos ?? {};
    const items = (photos.items ?? []).slice(0, 12);
    const note = photos.error || (photos.loading ? 'Lendo o celular…' : items.length ? `As ${items.length} mais recentes` : 'Nenhuma foto');
    const reload = button('Atualizar', 'refresh', () => ui.call('LoadPhotos'));
    reload.x_expand = false;
    const out = [row(label(note, 'link-meta', {x_expand: true}), reload)];
    const grid = vbox('link-thumbs');
    for (let i = 0; i < items.length; i += 3) {
        const line = hbox('link-thumbs');
        for (const {path} of items.slice(i, i + 3)) {
            const tile = new St.Button({style_class: 'link-thumb', child: ui.thumbnail(path), can_focus: true,
                accessible_name: GLib.path_get_basename(path)});
            tile.connect('clicked', () => ui.launch(uri(path)));
            line.add_child(tile);
        }
        grid.add_child(line);
    }
    out.push(grid);
    return out;
}

// ---- Arquivos

function arquivos(ui) {
    const received = (ui.data('Files')?.received ?? []).slice(0, 10).map(r => {
        const name = GLib.uri_unescape_string(r.url.replace(/\/+$/, '').split('/').pop(), null) || r.url;
        return item({title: name, detail: when(r.at), lead: icon('folder', 18), action: () => ui.launch(r.url)});
    });
    return [
        card('Enviar ao celular', [row(button('Escolher arquivos', 'send', () => ui.sendFiles(), 'primary')),
            row(button('Abrir os arquivos do celular', 'folder', () => {
                ui.close();
                ui.call('Browse');
            }))]),
        card('Recebidos do celular', received.length ? received
            : [paragraph('No celular, use Compartilhar → Eltob Link. O arquivo vai para Downloads.')]),
    ];
}

// ---- Apps

function apps(ui) {
    if (!adbReady(ui))
        return [needAdb(ui)];
    const [field, list] = searchable(ui, 'apps', 'Procurar app', (box, query) => {
        const desk = ui.data('Desk') ?? {};
        const running = new Set((ui.data('Mirror') ?? []).map(m => m.app));
        const found = (desk.apps ?? []).filter(a => matches(query, a.label, a.pkg))
            .sort((a, b) => (a.system ?? false) - (b.system ?? false) || a.label.localeCompare(b.label));
        if ((desk.busy ?? []).includes('apps'))
            box.add_child(paragraph('Lendo os apps do celular (até 15 s)…'));
        for (let i = 0; i < Math.min(found.length, 60); i += 2) {
            const line = hbox('link-btns');
            line.layout_manager.homogeneous = true;
            for (const a of found.slice(i, i + 2)) {
                const content = hbox('link-btns');
                content.add_child(avatar(a.label));
                content.add_child(label(a.label, running.has(a.pkg) ? 'link-name link-open' : 'link-name'));
                const tile = new St.Button({style_class: 'link-tile-app', child: content, x_expand: true, can_focus: true,
                    accessible_name: a.label});
                tile.connect('clicked', () => ui.mirror(a.pkg, a.label));
                line.add_child(tile);
            }
            if (line.get_n_children() === 1)
                line.add_child(hbox(''));
            box.add_child(line);
        }
    });
    return [row(field, button('', 'refresh', () => action(ui, 'apps'), '', 'Atualizar')), list,
        paragraph('Cada app abre numa janela do PC.')];
}

// ---- Tela

function tela(ui) {
    if (!adbReady(ui))
        return [needAdb(ui)];
    const mirrors = (ui.data('Mirror') ?? []).filter(m => m.app !== '@sound');
    const rows = mirrors.map(m => item({title: m.label || 'Tela inteira', detail: [m.text, m.hint].filter(Boolean).join(' · '),
        end: button('', 'close', () => ui.call('StopMirror', '(s)', m.app), 'danger', 'Encerrar')}));
    if (!mirrors.some(m => m.app === '' || m.app === '@here')) {
        rows.push(row(button('Espelhar aqui', 'phone', () => ui.mirrorHere(), 'primary'),
            button('Em janela', '', () => ui.mirror('', ''))));
    }
    const keys = vbox('link-list');
    for (const line of [KEYS.slice(0, 3), KEYS.slice(3)])
        keys.add_child(row(...line.map(([text, name]) => button(text, '', () => action(ui, name)))));
    const dnd = !!ui.data('Desk')?.dnd;
    return [
        card('Espelhamento', rows),
        card('Controles', [keys]),
        card('No celular', [
            row(button('Captura', '', () => action(ui, 'screenshot')), button('Última foto', '', () => action(ui, 'pull-photo'))),
            row(button('Câmera', '', () => action(ui, 'camera')), button('Ponto de acesso', '', () => action(ui, 'hotspot'))),
            item({title: 'Não perturbe', detail: 'No celular',
                end: toggle(dnd, on => action(ui, 'dnd', on ? 'on' : 'off'), 'Não perturbe')}),
        ]),
    ];
}

// ---- Ajustes

// o que o celular pode fazer neste PC: o mesmo cartão no Início e nos Ajustes
function access(ui) {
    const rows = [
        ['Remote', 'remote_access', 'Tela e 2ª tela', 'Ver, controlar e estender', name => `${name} está vendo a tela`],
        ['Gamepad', 'gamepad_access', 'Controle de jogo', 'Jogar neste PC', name => `${name} é o controle agora`],
        ['Terminal', 'terminal_access', 'Terminal', 'Mesmo com o PC bloqueado', name => `${name} está num terminal`],
        ['Speaker', 'speaker_access', 'Caixa de som', 'O som do PC no celular', name => `${name} é a caixa de som`],
    ].map(([prop, key, title, idle, busy]) => {
        const data = ui.data(prop) ?? {};
        return item({title, detail: data.error || (data.client ? busy(data.client) : idle),
            end: toggle(!!data.on, on => ui.setting(key, on), title)});
    });
    const sound = (ui.data('Mirror') ?? []).find(m => m.app === '@sound');
    rows.push(item({title: 'Som do celular aqui', detail: sound ? [sound.text, sound.hint].filter(Boolean).join(' · ') : 'Tocar neste PC',
        end: toggle(!!sound, on => on ? ui.call('Mirror', '(ss)', '@sound', '') : ui.call('StopMirror', '(s)', '@sound'), 'Som do celular aqui')}));
    const used = ['Remote', 'Gamepad', 'Terminal', 'Speaker'].some(prop => ui.data(prop)?.client);
    return card('O celular neste PC', rows, '', used ? 'warn' : '');
}

function ajustes(ui) {
    const settings = ui.data('Settings') ?? {};
    const flag = (key, title, detail) => item({title, detail, end: toggle(!!settings[key], on => ui.setting(key, on), title)});
    const adb = {online: 'Conectada', offline: 'Fora de alcance', never: 'Não pareada', unknown: 'Pareada'}[ui.state?.adb] ?? 'Sem resposta';
    return [
        access(ui),
        card('Sincronização', [
            flag('auto_clipboard', 'Enviar o que eu copiar', 'PC → celular, sozinho'),
            flag('sync_dnd', 'Não perturbe junto com o PC', 'Usa a Depuração por Wi-Fi'),
        ]),
        card('Este celular', [
            item({title: 'Eltob Link', detail: ui.view.name, end: 'Pareado'}),
            item({title: 'Depuração por Wi-Fi', detail: 'Tela, apps e chamadas', end: adb}),
            row(button('Parear', '', () => ui.openWindow('pareamento')), button('Diagnosticar', '', () => ui.openWindow('ajustes'))),
        ]),
        paragraph('Resolução, qualidade e proteções continuam na janela.'),
    ];
}

// sig: o que, mudando, obriga a redesenhar. open: o que pedir quando a aba aparece.
export const PANES = {
    inicio: {build: inicio, keys: ['State', 'Media', 'Remote', 'Gamepad', 'Terminal', 'Speaker', 'Mirror']},
    avisos: {build: avisos, keys: ['Notifications']},
    mensagens: {build: mensagens, keys: ['Conversations', 'Messages', 'Contacts'], open: ui => ui.call('LoadConversations')},
    ligar: {build: ligar, keys: ['Desk', 'Contacts'], open: ui => adbReady(ui) && action(ui, 'calllog')},
    fotos: {build: fotos, keys: ['Files'], open: ui => ui.call('LoadPhotos')},
    arquivos: {build: arquivos, keys: ['Files']},
    apps: {build: apps, keys: ['Desk', 'Mirror'], open: ui => adbReady(ui) && !ui.data('Desk')?.apps?.length && action(ui, 'apps')},
    tela: {build: tela, keys: ['Desk', 'Mirror']},
    ajustes: {build: ajustes, keys: ['Settings', 'Remote', 'Terminal', 'Gamepad', 'Speaker', 'Mirror', 'State']},
};
