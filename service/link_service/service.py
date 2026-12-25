"""Publica o estado em io.github.eltobsjr.Link e atualiza por sinal, sem polling."""
import json
import os
import re
import sys
import time
from pathlib import Path

from gi.repository import Gio, GLib

from . import BUS_NAME, INTERFACE, OBJECT_PATH, state
from .adb import AdbChannel
from .desk import SOUND, Desk
from .kde import KdeConnect, Unavailable
from .phone import Phone
from .remote import GAMEPAD, SPEAKER, TERMINAL, Remote

PAIRING_METHODS = {'RequestPair': 'requestPairing', 'AcceptPair': 'acceptPairing',
                   'CancelPair': 'cancelPairing', 'Unpair': 'unpair'}
# propriedades em JSON e o valor de cada uma antes de haver dado
PROPERTIES = {'State': None, 'Pairing': None, 'Diagnosis': None, 'Notifications': [], 'Conversations': [],
              'Messages': {'thread': '', 'items': []}, 'Contacts': [], 'Media': {}, 'Mirror': [],
              'Files': {'received': [], 'photos': {'loading': False, 'items': [], 'error': ''}},
              'Desk': {}, 'Settings': {}, 'Remote': {'on': False, 'client': '', 'error': ''},
              'Terminal': {'on': False, 'client': '', 'error': ''},
              'Gamepad': {'on': False, 'client': '', 'error': ''}, 'GamepadState': {},
              'Speaker': {'on': False, 'client': '', 'error': ''}, 'SpeakerState': {}}
# métodos novos: nome -> assinatura dos argumentos
METHODS = {'Dismiss': 's', 'Reply': 'ss', 'LoadConversations': '', 'OpenConversation': 's',
           'SendMessage': 'ssas', 'NewMessage': 'ss', 'OpenAttachment': 'ss', 'LoadContacts': '',
           'Browse': '', 'LoadPhotos': '', 'MediaAction': 's', 'Mirror': 'ss', 'StopMirror': 's',
           'Action': 'sas', 'SetSetting': 'ss'}


def signature(args):
    return ''.join(f'<arg type="{t}" direction="in"/>' for t in re.findall('as|.', args))


XML = f'''<node><interface name="{INTERFACE}">
  {''.join(f'<property name="{n}" type="s" access="read"/>' for n in PROPERTIES)}
  {''.join(f'<method name="{n}">{signature(a)}</method>' for n, a in METHODS.items())}
  <method name="Refresh"/>
  <method name="Ring"/>
  <method name="SendText"><arg type="s" direction="in"/></method>
  <method name="SendFiles"><arg type="as" direction="in"/></method>
  <method name="RequestPair"><arg type="s" direction="in"/></method>
  <method name="AcceptPair"><arg type="s" direction="in"/></method>
  <method name="CancelPair"><arg type="s" direction="in"/></method>
  <method name="Unpair"><arg type="s" direction="in"/></method>
  <method name="PairAdb"><arg type="s" direction="in"/><arg type="s" direction="in"/></method>
  <method name="CancelAdb"/>
  <method name="Diagnose"/>
  <method name="ForgetAdb"/>
</interface></node>'''
DEBOUNCE_MS = 100


class Service:
    def __init__(self, bus, last_path=None):
        self.bus = bus
        self.kde = KdeConnect(bus)
        self.last_path = last_path or state.state_file()
        self.adb = AdbChannel(self.adb_changed)
        self.published = {}
        self.reachable = False
        self.net_source = 0
        self.json = json.dumps(state.build(None, last=state.load_last(self.last_path)))
        self.pending = 0
        self.seen = {}          # id da notificação -> (ordem, quando chegou)
        self.primed = set()     # celulares cujas notificações antigas já foram lidas
        self.order = 0
        self.phone = Phone(bus, self.publish, Path(self.last_path).parent)
        self.desk = Desk(self.publish)
        self.desk.start()
        self.remote = Remote(self.publish)
        self.remote.enable(self.desk.settings['remote_access'])
        self.terminal = Remote(self.publish, 'Terminal', TERMINAL, 'LINK_TERMINAL', 'O terminal pelo celular parou sozinho')
        self.terminal.enable(self.desk.settings['terminal_access'])
        self.gamepad = Remote(self.publish, 'Gamepad', GAMEPAD, 'LINK_GAMEPAD', 'O controle de jogo parou sozinho')
        self.gamepad.enable(self.desk.settings['gamepad_access'])
        self.speaker = Remote(self.publish, 'Speaker', SPEAKER, 'LINK_SPEAKER', 'A caixa de som parou sozinha', self._speaker)
        self.speaker.enable(self.desk.settings['speaker_access'])
        register = getattr(bus, 'register_object_with_closures2', bus.register_object)
        self.reg = register(OBJECT_PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0],
                                       self._method, self._get, None)
        self.unwatch = self.kde.watch(self.schedule)
        self.network = Gio.NetworkMonitor.get_default()
        self.net_handler = self.network.connect('network-changed', self._network_changed)

    def _speaker(self, event, _message):
        """Um sentido por vez: com os dois ligados, o som daria voltas."""
        if event in ('client', 'uncast'):
            self.desk.stop_mirror(SOUND)
        elif event == 'cast':
            self._mirror(SOUND, '')

    def _mirror(self, app, label):
        if app == SOUND:
            self.speaker.tell('stop')
        self.desk.mirror(app, label)

    def _network_changed(self, _monitor, available):
        """O PC trocou de rede: espera assentar e procura o celular de novo."""
        if self.net_source:
            GLib.source_remove(self.net_source)
            self.net_source = 0
        if available:
            self.net_source = GLib.timeout_add_seconds(3, self._reconnect)

    def _reconnect(self):
        self.net_source = 0
        try:
            self.kde.rediscover()
        except GLib.Error:
            pass
        self.adb.reconnect()
        return GLib.SOURCE_REMOVE

    def schedule(self):
        """Junta rajadas de sinais numa atualização só."""
        if not self.pending:
            self.pending = GLib.timeout_add(DEBOUNCE_MS, self._refresh_once)

    def _refresh_once(self):
        self.pending = 0
        self.refresh()
        return GLib.SOURCE_REMOVE

    def refresh(self):
        last = state.load_last(self.last_path)
        try:
            devices = self.kde.devices()
        except Unavailable:
            devices = None
        for d in devices or []:
            self._stamp(d)
        new = state.build(devices, adb=self.adb.link, last=last)
        new['adb_detail'] = self.adb.detail
        dev = new['device']
        shown = next((d for d in devices or [] if dev and d['id'] == dev['id']), None)
        if dev and dev['reachable']:
            self.phone.set_device(dev['id'])
            self.phone.media()
        self.publish('Notifications', shown['notifications'] if shown else [])
        # o celular voltou pela rede: vale conferir o canal adb também
        back = bool(dev and dev['reachable'])
        if back and not self.reachable:
            self.adb.reconnect()
        self.reachable = back
        if dev and dev['reachable']:
            state.save_last(self.last_path, {'id': dev['id'], 'name': dev['name'],
                                             'battery': dev['battery'], 'at': int(time.time())})
        text = json.dumps(new)
        self.json = text
        self.publish('State', new)

    def publish(self, name, value):
        text = json.dumps(value)
        if self.published.get(name) == text:
            return
        self.published[name] = text
        self.bus.emit_signal(None, OBJECT_PATH, 'org.freedesktop.DBus.Properties', 'PropertiesChanged',
                             GLib.Variant('(sa{sv}as)', (INTERFACE, {name: GLib.Variant('s', text)}, [])))

    def adb_changed(self):
        self.publish('Pairing', self.adb.pairing)
        self.publish('Diagnosis', self.adb.diagnosis)
        self.schedule()

    def _stamp(self, device):
        """O KDE Connect não informa a hora: guarda a de chegada e põe as novas primeiro."""
        if not device['reachable']:
            return
        fresh = device['id'] in self.primed
        for n in device['notifications']:
            key = (device['id'], n['id'])
            if key not in self.seen:
                self.order += 1
                self.seen[key] = (self.order, int(time.time()) if fresh else None)
            n['at'] = self.seen[key][1]
        device['notifications'].sort(key=lambda n: -self.seen[(device['id'], n['id'])][0])
        live = {(device['id'], n['id']) for n in device['notifications']}
        self.seen = {k: v for k, v in self.seen.items() if k[0] != device['id'] or k in live}
        self.primed.add(device['id'])

    def _reachable_id(self):
        dev = json.loads(self.json)['device']
        return dev['id'] if dev and dev['reachable'] else None

    def _get(self, _bus, _sender, _path, _iface, name):
        if name == 'State':
            text = self.json
        elif name in ('Pairing', 'Diagnosis'):
            text = json.dumps(self.adb.pairing if name == 'Pairing' else self.adb.diagnosis)
        elif name in PROPERTIES:
            text = self.published.get(name) or json.dumps(PROPERTIES[name])
        else:
            return None
        return GLib.Variant('s', text)

    def _method(self, _bus, _sender, _path, _iface, method, params, invocation):
        args = params.unpack()
        try:
            if method == 'Refresh':
                try:
                    self.kde.rediscover()
                except GLib.Error:
                    pass             # sem daemon: o estado abaixo já diz isso
                self.adb.presence()
                self.refresh()
            elif method in PAIRING_METHODS:
                self.kde.pairing(args[0], PAIRING_METHODS[method])
                self.schedule()
            elif method == 'PairAdb':
                self.adb.pair(args[0].strip(), args[1].strip())
            elif method == 'CancelAdb':
                self.adb.cancel_pairing()
            elif method == 'Diagnose':
                self.adb.diagnose()
            elif method == 'ForgetAdb':
                self.adb.forget()
            elif method == 'Mirror':
                self._mirror(args[0], args[1])
            elif method == 'StopMirror':
                self.desk.stop_mirror(args[0])
            elif method == 'Action':
                self.desk.action(args[0], args[1])
            elif method == 'SetSetting':
                self.desk.set(args[0], json.loads(args[1]))
                if args[0] == 'remote_access':
                    self.remote.enable(self.desk.settings['remote_access'])
                elif args[0] == 'terminal_access':
                    self.terminal.enable(self.desk.settings['terminal_access'])
                elif args[0] == 'gamepad_access':
                    self.gamepad.enable(self.desk.settings['gamepad_access'])
                elif args[0] == 'speaker_access':
                    self.speaker.enable(self.desk.settings['speaker_access'])
            elif method == 'LoadContacts' and self.phone.device:
                self.phone.load_contacts()
            else:
                dev_id = self._reachable_id()
                if not dev_id:
                    invocation.return_dbus_error(f'{INTERFACE}.Unreachable', 'O celular não está ao alcance')
                    return
                if method == 'Ring':
                    self.kde.ring(dev_id)
                elif method == 'SendText':
                    if not args[0].strip():
                        invocation.return_dbus_error(f'{INTERFACE}.Empty', 'A área de transferência está vazia')
                        return
                    self.kde.share_text(dev_id, args[0])
                elif method == 'SendFiles':
                    files = [Gio.File.new_for_path(f) for f in args[0] if os.path.isfile(f)]
                    if not files:
                        invocation.return_dbus_error(f'{INTERFACE}.Empty', 'Nenhum arquivo para enviar')
                        return
                    self.kde.share_urls(dev_id, [f.get_uri() for f in files])
                elif method == 'Dismiss':
                    self.kde.notification(dev_id, args[0], 'dismiss')
                elif method == 'Reply':
                    self.kde.notification(dev_id, args[0], 'sendReply', GLib.Variant('(s)', (args[1],)))
                elif method in ('SendMessage', 'NewMessage'):
                    def done(_value, error):
                        if error:
                            invocation.return_dbus_error(f'{INTERFACE}.Failed', error)
                        else:
                            invocation.return_value(None)
                    if method == 'SendMessage':
                        self.phone.reply_conversation(int(args[0]), args[1], args[2], done)
                    else:
                        self.phone.new_message(args[0].strip(), args[1], done)
                    return
                elif method == 'LoadConversations':
                    self.phone.load_conversations()
                elif method == 'OpenConversation':
                    self.phone.open_conversation(int(args[0]))
                elif method == 'OpenAttachment':
                    self.phone.open_attachment(int(args[0]), args[1])
                elif method == 'Browse':
                    self.phone.browse()
                elif method == 'LoadPhotos':
                    self.phone.load_photos()
                elif method == 'MediaAction':
                    self.phone.media_action(args[0])
            invocation.return_value(None)
        except ValueError as e:
            invocation.return_dbus_error(f'{INTERFACE}.Invalid', str(e))
        except GLib.Error as e:
            invocation.return_dbus_error(f'{INTERFACE}.Failed', e.message)

    def close(self):
        if self.pending:
            GLib.source_remove(self.pending)
        if self.net_source:
            GLib.source_remove(self.net_source)
        self.network.disconnect(self.net_handler)
        self.unwatch()
        self.adb.close()
        self.desk.close()
        self.remote.close()
        self.terminal.close()
        self.gamepad.close()
        self.speaker.close()
        self.phone.close()
        self.bus.unregister_object(self.reg)


def main():
    loop = GLib.MainLoop()
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    bus.set_exit_on_close(True)
    service = Service(bus)

    def lost(*_):
        if not bus.is_closed():   # barramento fechando (logout) não é erro
            print('eltob-link: não consegui o nome no barramento (já há outro rodando?)', file=sys.stderr)
        loop.quit()

    # primeiro o objeto, depois o nome: quem ativar o serviço já encontra o estado
    service.refresh()
    owner = Gio.bus_own_name_on_connection(bus, BUS_NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, lost)
    try:
        loop.run()
    finally:
        Gio.bus_unown_name(owner)
        service.close()
