"""Cliente D-Bus do kdeconnectd (nomes conferidos no código de network/kdeconnect-kde)."""
from gi.repository import Gio, GLib

NAME = 'org.kde.kdeconnect'
ROOT = '/modules/kdeconnect'
DAEMON_IFACE = 'org.kde.kdeconnect.daemon'
DEVICE_IFACE = 'org.kde.kdeconnect.device'
TIMEOUT_MS = 2000


class Unavailable(Exception):
    """O kdeconnectd não está no barramento nem pôde ser ativado."""


class KdeConnect:
    def __init__(self, bus):
        self.bus = bus

    def _call(self, path, iface, method, args=None, reply=None):
        out = self.bus.call_sync(NAME, path, iface, method, args, GLib.VariantType(reply) if reply else None,
                                 Gio.DBusCallFlags.NONE, TIMEOUT_MS, None)
        return out.unpack() if out is not None else None

    def _props(self, path, iface):
        """Propriedades de um objeto; {} se ele não existe (plugin desligado ou sem permissão)."""
        try:
            return self._call(path, 'org.freedesktop.DBus.Properties', 'GetAll',
                              GLib.Variant('(s)', (iface,)), '(a{sv})')[0]
        except GLib.Error:
            return {}

    def device_ids(self):
        try:
            return self._call(ROOT, DAEMON_IFACE, 'devices', GLib.Variant('(bb)', (False, False)), '(as)')[0]
        except GLib.Error as e:
            raise Unavailable(e.message) from e

    def devices(self):
        out = []
        for dev_id in self.device_ids():
            path = f'{ROOT}/devices/{dev_id}'
            base = self._props(path, DEVICE_IFACE)
            if not base:
                continue
            reachable = bool(base.get('isReachable'))
            battery = self._props(f'{path}/battery', f'{DEVICE_IFACE}.battery') if reachable else {}
            net = self._props(f'{path}/connectivity_report', f'{DEVICE_IFACE}.connectivity_report') if reachable else {}
            charge = battery.get('charge', -1)
            signal = net.get('cellularNetworkStrength', -1)
            out.append({
                'id': dev_id,
                'name': base.get('name', ''),
                'paired': bool(base.get('isPaired')),
                'requested': bool(base.get('isPairRequested')),
                'requested_by_peer': bool(base.get('isPairRequestedByPeer')),
                'key': base.get('verificationKey', ''),
                'reachable': reachable,
                'battery': charge if charge >= 0 else None,
                'charging': bool(battery.get('isCharging')),
                'network_type': net.get('cellularNetworkType', ''),
                'signal': signal if signal >= 0 else None,
                'notifications': self.notifications(path) if reachable and base.get('isPaired') else [],
            })
        return out

    def notifications(self, path):
        base = f'{path}/notifications'
        try:
            ids = self._call(base, f'{DEVICE_IFACE}.notifications', 'activeNotifications', reply='(as)')[0]
        except GLib.Error:
            return []
        out = []
        for nid in ids:
            p = self._props(f'{base}/{nid}', f'{DEVICE_IFACE}.notifications.notification')
            if p:
                out.append({'id': nid, 'app': p.get('appName', ''), 'title': p.get('title', ''),
                            'text': p.get('text', '') or p.get('ticker', ''), 'reply': bool(p.get('replyId')),
                            'dismissable': bool(p.get('dismissable')), 'icon': p.get('iconPath', '')})
        return out

    def notification(self, dev_id, nid, method, args=None):
        self._call(f'{ROOT}/devices/{dev_id}/notifications/{nid}',
                   f'{DEVICE_IFACE}.notifications.notification', method, args)

    def rediscover(self):
        """Pede ao daemon que anuncie de novo na rede."""
        self._call(ROOT, DAEMON_IFACE, 'forceOnNetworkChange')

    def share_text(self, dev_id, text):
        self._call(f'{ROOT}/devices/{dev_id}/share', f'{DEVICE_IFACE}.share', 'shareText', GLib.Variant('(s)', (text,)))

    def share_urls(self, dev_id, urls):
        self._call(f'{ROOT}/devices/{dev_id}/share', f'{DEVICE_IFACE}.share', 'shareUrls', GLib.Variant('(as)', (urls,)))

    def pairing(self, dev_id, method):
        """requestPairing, acceptPairing, cancelPairing ou unpair."""
        self._call(f'{ROOT}/devices/{dev_id}', DEVICE_IFACE, method)

    def ring(self, dev_id):
        self._call(f'{ROOT}/devices/{dev_id}/findmyphone', f'{DEVICE_IFACE}.findmyphone', 'ring')

    def watch(self, on_change):
        """Chama on_change() a cada sinal do daemon e quando ele entra ou sai do barramento."""
        sub = self.bus.signal_subscribe(NAME, None, None, None, None, Gio.DBusSignalFlags.NONE,
                                        lambda *_: on_change())
        owner = Gio.bus_watch_name_on_connection(self.bus, NAME, Gio.BusNameWatcherFlags.NONE,
                                                 lambda *_: on_change(), lambda *_: on_change())

        def stop():
            self.bus.signal_unsubscribe(sub)
            Gio.bus_unwatch_name(owner)
        return stop
