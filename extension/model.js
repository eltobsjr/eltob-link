// Estado do serviço -> o que a barra e o popup mostram. Sem GNOME: testado com node.

const clock = at => {
    const d = new Date(at * 1000);
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

export function batteryState(battery, charging) {
    if (battery === null || battery === undefined || charging)
        return '';
    return battery <= 15 ? 'crit' : battery <= 30 ? 'warn' : '';
}

function subtitle(status, state) {
    const dev = state.device;
    switch (status) {
    case 'connected': return dev.charging ? 'Carregando' : 'Na mesma rede';
    case 'no_adb': return 'Sem Depuração por Wi-Fi';
    case 'offline': return state.last_seen?.at ? `Visto por último às ${clock(state.last_seen.at)}` : 'Fora de alcance';
    case 'no_device': return 'Nenhum pareado';
    case 'no_daemon': return 'KDE Connect parado';
    default: return 'Serviço parado';
    }
}

const BADGES = {
    connected: ['Conectado', 'ok'], no_adb: ['Sem adb', 'warn'], offline: ['Offline', 'crit'],
    no_daemon: ['Erro', 'crit'], unknown: ['Erro', 'crit'],
};

// gerenciadores de senha marcam o que copiam: isso nunca sai do PC
export function mayShare(text, mimetypes, last) {
    return !!text?.trim() && text.length <= 100000 && text !== last &&
        !mimetypes.includes('x-kde-passwordManagerHint');
}

// state = null enquanto o serviço não respondeu
export function view(state) {
    const status = state?.status ?? 'unknown';
    const dev = state?.device ?? null;
    const near = status === 'connected' || status === 'no_adb';
    const battery = near && dev.battery !== null ? `${dev.battery}%` : '';
    return {
        status,
        near,
        screen: near && ![undefined, 'never'].includes(state.adb),
        name: dev?.name || 'Celular',
        subtitle: subtitle(status, state ?? {}),
        badge: BADGES[status] ?? null,
        bar: {text: battery, state: near ? batteryState(dev.battery, dev.charging) : '', off: !near},
        battery: battery || '—',
        signal: near && dev.signal !== null ? `${dev.signal}` : '—',
        signalExtra: near && dev.signal !== null ? ['de 4', dev.network_type].filter(Boolean).join(' · ') : '',
        notifications: near ? state.notifications.map(n => ({
            name: n.title || n.app,
            detail: n.title ? `${n.app} · ${n.text}` : n.text,
            letter: (n.app || n.title || '?').trim().charAt(0).toUpperCase(),
            time: n.at ? clock(n.at) : '',
        })) : [],
        count: near ? state.notification_count : 0,
    };
}
