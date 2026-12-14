import assert from 'node:assert/strict';
import test from 'node:test';
import {view, batteryState, mayShare, when, matches, callText, TABS} from '../extension/model.js';

const device = {id: 'a', name: 'Galaxy', battery: 78, charging: false, signal: 4, network_type: '5G'};
const state = (status, over = {}) => ({status, device, notifications: [], notification_count: 0, last_seen: null, ...over});

test('cor só quando a bateria pede atenção', () => {
    assert.equal(batteryState(78, false), '');
    assert.equal(batteryState(30, false), 'warn');
    assert.equal(batteryState(15, false), 'crit');
    assert.equal(batteryState(5, true), '');
});

test('conectado mostra bateria na barra', () => {
    const v = view(state('connected'));
    assert.deepEqual(v.bar, {text: '78%', state: '', off: false});
    assert.equal(v.signal, '4');
    assert.equal(v.signalExtra, 'de 4 · 5G');
});

test('offline esconde os números antigos', () => {
    const v = view(state('offline', {last_seen: {at: 1}}));
    assert.equal(v.bar.text, '');
    assert.equal(v.bar.off, true);
    assert.match(v.subtitle, /^Visto por último às \d\d:\d\d$/);
});

test('sem serviço e sem celular não quebram', () => {
    assert.equal(view(null).status, 'unknown');
    assert.equal(view(state('no_device', {device: null})).name, 'Celular');
    assert.equal(view(state('no_daemon', {device: null})).subtitle, 'KDE Connect parado');
});

test('notificação sem título usa o nome do app', () => {
    const n = view(state('connected', {notifications: [{app: 'Nubank', title: '', text: 'Compra', at: null}], notification_count: 1})).notifications[0];
    assert.deepEqual(n, {name: 'Nubank', detail: 'Compra', letter: 'N', time: ''});
});

test('senha, vazio e repetido não vão para o celular', () => {
    assert.equal(mayShare('oi', ['text/plain'], null), true);
    assert.equal(mayShare('s3nha', ['text/plain', 'x-kde-passwordManagerHint'], null), false);
    assert.equal(mayShare('  ', [], null), false);
    assert.equal(mayShare('oi', [], 'oi'), false);
});

test('Tela só com a Depuração por Wi-Fi pareada', () => {
    assert.equal(view(state('connected', {adb: 'never'})).screen, false);
    assert.equal(view(state('connected', {adb: 'online'})).screen, true);
    assert.equal(view(state('offline', {adb: 'online'})).screen, false);
});

test('nove abas, na ordem da janela', () => {
    assert.deepEqual(TABS.map(t => t[0]), ['inicio', 'avisos', 'mensagens', 'ligar', 'fotos', 'arquivos', 'apps', 'tela', 'ajustes']);
});

test('hora de hoje, data do resto, busca e ligação', () => {
    const noon = new Date(2026, 11, 13, 12, 0).getTime() / 1000;
    assert.equal(when(noon, noon), '12:00');
    assert.equal(when(noon - 86400, noon), '12/12');
    assert.equal(when(0), '');
    assert.equal(matches('ana', 'Ana Souza', null), true);
    assert.equal(matches('zzz', 'Ana'), false);
    assert.equal(callText({kind: 'recebida', duration: 245}), 'Recebida · 4:05');
    assert.equal(callText({kind: 'perdida', duration: 0}), 'Perdida');
});
