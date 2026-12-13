#!/usr/bin/env python3
"""KDE Connect falso: mesmos nomes, caminhos, interfaces e sinais do kdeconnectd.

Só roda num barramento privado de teste. A interface org.kde.kdeconnect.Fake muda o estado.
"""
import json
import os
import sys
import time

from gi.repository import Gio, GLib

ROOT = '/modules/kdeconnect'
XML = '''<node>
 <interface name="org.kde.kdeconnect.daemon">
  <method name="devices"><arg type="b" direction="in"/><arg type="b" direction="in"/><arg type="as" direction="out"/></method>
  <method name="forceOnNetworkChange"/>
  <signal name="deviceListChanged"/>
 </interface>
 <interface name="org.kde.kdeconnect.device">
  <property name="name" type="s" access="read"/>
  <property name="isReachable" type="b" access="read"/>
  <property name="isPaired" type="b" access="read"/>
  <property name="isPairRequested" type="b" access="read"/>
  <property name="isPairRequestedByPeer" type="b" access="read"/>
  <property name="verificationKey" type="s" access="read"/>
  <method name="requestPairing"/><method name="acceptPairing"/><method name="cancelPairing"/><method name="unpair"/>
  <signal name="reachableChanged"><arg type="b"/></signal>
 </interface>
 <interface name="org.kde.kdeconnect.device.battery">
  <property name="charge" type="i" access="read"/>
  <property name="isCharging" type="b" access="read"/>
  <signal name="refreshed"><arg type="b"/><arg type="i"/></signal>
 </interface>
 <interface name="org.kde.kdeconnect.device.connectivity_report">
  <property name="cellularNetworkType" type="s" access="read"/>
  <property name="cellularNetworkStrength" type="i" access="read"/>
 </interface>
 <interface name="org.kde.kdeconnect.device.findmyphone"><method name="ring"/></interface>
 <interface name="org.kde.kdeconnect.device.notifications">
  <method name="activeNotifications"><arg type="as" direction="out"/></method>
  <signal name="notificationPosted"><arg type="s"/></signal>
 </interface>
 <interface name="org.kde.kdeconnect.device.notifications.notification">
  <property name="appName" type="s" access="read"/>
  <property name="title" type="s" access="read"/>
  <property name="text" type="s" access="read"/>
  <property name="ticker" type="s" access="read"/>
  <property name="replyId" type="s" access="read"/>
  <property name="dismissable" type="b" access="read"/>
  <property name="iconPath" type="s" access="read"/>
  <method name="dismiss"/>
  <method name="sendReply"><arg type="s" direction="in"/></method>
 </interface>
 <interface name="org.kde.kdeconnect.device.conversations">
  <method name="activeConversations"><arg type="av" direction="out"/></method>
  <method name="requestAllConversationThreads"/>
  <method name="requestConversation"><arg type="x" direction="in"/><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="replyToConversation"><arg type="x" direction="in"/><arg type="s" direction="in"/><arg type="av" direction="in"/></method>
  <method name="sendWithoutConversation"><arg type="av" direction="in"/><arg type="s" direction="in"/><arg type="av" direction="in"/></method>
  <method name="requestAttachmentFile"><arg type="x" direction="in"/><arg type="s" direction="in"/></method>
  <signal name="conversationCreated"><arg type="v"/></signal>
  <signal name="conversationUpdated"><arg type="v"/></signal>
 </interface>
 <interface name="org.kde.kdeconnect.device.contacts"><method name="synchronizeRemoteWithLocal"/></interface>
 <interface name="org.kde.kdeconnect.device.sftp">
  <method name="mountAndWait"><arg type="b" direction="out"/></method>
  <method name="mountPoint"><arg type="s" direction="out"/></method>
 </interface>
 <interface name="org.kde.kdeconnect.device.mprisremote">
  <property name="player" type="s" access="read"/>
  <property name="title" type="s" access="read"/>
  <property name="artist" type="s" access="read"/>
  <property name="isPlaying" type="b" access="read"/>
  <method name="sendAction"><arg type="s" direction="in"/></method>
 </interface>
 <interface name="org.kde.kdeconnect.device.share">
  <method name="shareText"><arg type="s" direction="in"/></method>
  <method name="shareUrls"><arg type="as" direction="in"/></method>
 </interface>
 <interface name="org.kde.kdeconnect.Fake">
  <method name="Set"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/></method>
  <method name="Rings"><arg type="i" direction="out"/></method>
  <method name="Shared"><arg type="as" direction="out"/></method>
  <method name="Log"><arg type="as" direction="out"/></method>
  <method name="Receive"><arg type="s" direction="in"/></method>
  <method name="Post"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/></method>
 </interface>
</node>'''

TYPES = {'isPairRequested': 'b', 'isPairRequestedByPeer': 'b', 'verificationKey': 's', 'name': 's', 'isReachable': 'b', 'isPaired': 'b', 'charge': 'i', 'isCharging': 'b',
         'cellularNetworkType': 's', 'cellularNetworkStrength': 'i'}


CONTENT = {'player': 'Spotify', 'title': 'Construção', 'artist': 'Chico Buarque', 'isPlaying': True}


def message(thread, uid, body, number, at, kind=1, read=1):
    return GLib.Variant('(isa(s)xiixixa(xsss))', (1, body, [(number,)], at * 1000, kind, read, thread, uid, -1, []))


def history():
    now = int(time.time())
    return {7: [message(7, 1, 'Oi! Tudo bem?', '+55 11 98888-7777', now - 7200),
                message(7, 2, 'Tudo, e você?', '+55 11 98888-7777', now - 7100, kind=2),
                message(7, 3, 'Consegue ver o arquivo hoje?', '+55 11 98888-7777', now - 600, read=0)],
            9: [message(9, 4, 'Seu código é 123456', '29000', now - 90000)]}


class Fake:
    def __init__(self, bus, devices):
        self.bus, self.devices, self.rings, self.shared = bus, devices, 0, []
        self.notes = {}
        self.log, self.threads = [], history()
        ifaces = {i.name: i for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}

        def register(path, name):
            add = getattr(bus, 'register_object_with_closures2', bus.register_object)
            add(path, ifaces[name], self.method, self.get, None)

        register(ROOT, 'org.kde.kdeconnect.daemon')
        register(ROOT, 'org.kde.kdeconnect.Fake')
        for dev_id in devices:
            path = f'{ROOT}/devices/{dev_id}'
            register(path, 'org.kde.kdeconnect.device')
            register(f'{path}/battery', 'org.kde.kdeconnect.device.battery')
            register(f'{path}/connectivity_report', 'org.kde.kdeconnect.device.connectivity_report')
            register(f'{path}/findmyphone', 'org.kde.kdeconnect.device.findmyphone')
            register(f'{path}/notifications', 'org.kde.kdeconnect.device.notifications')
            register(f'{path}/share', 'org.kde.kdeconnect.device.share')
            register(path, 'org.kde.kdeconnect.device.conversations')
            for plugin in ('contacts', 'sftp', 'mprisremote'):
                register(f'{path}/{plugin}', f'org.kde.kdeconnect.device.{plugin}')
            self.notes[dev_id] = []
        self.register = register

    def get(self, _bus, _sender, path, _iface, name):
        parts = path[len(ROOT) + len('/devices/'):].split('/')
        dev_id = parts[0]
        if parts[1:2] == ['notifications'] and len(parts) == 3:
            note = next((n for n in self.notes[dev_id] if n['id'] == parts[2]), {})
            if name == 'dismissable':
                return GLib.Variant('b', True)
            return GLib.Variant('s', note.get(name, ''))
        if parts[1:2] == ['mprisremote']:
            return GLib.Variant('b' if name == 'isPlaying' else 's', CONTENT[name])
        default = {'b': False, 's': '', 'i': 0}[TYPES[name]]
        return GLib.Variant(TYPES[name], self.devices[dev_id].get(name, default))

    def emit_message(self, path, signal, item):
        self.bus.emit_signal(None, path, 'org.kde.kdeconnect.device.conversations', signal, GLib.Variant('(v)', (item,)))

    def method(self, _bus, _sender, path, _iface, method, params, invocation):
        args = params.unpack()
        out = None
        if method == 'devices':
            out = GLib.Variant('(as)', (list(self.devices),))
        elif method in ('requestPairing', 'acceptPairing', 'cancelPairing', 'unpair'):
            device = self.devices[path.split('/')[-1]]
            device['isPairRequested'] = method == 'requestPairing'
            device['isPairRequestedByPeer'] = False
            if method in ('acceptPairing', 'unpair'):
                device['isPaired'] = method == 'acceptPairing'
            self.bus.emit_signal(None, path, 'org.kde.kdeconnect.device', 'reachableChanged', GLib.Variant('(b)', (True,)))
        elif method == 'activeNotifications':
            out = GLib.Variant('(as)', ([n['id'] for n in self.notes[path.split('/')[-2]]],))
        elif method == 'forceOnNetworkChange':
            pass
        elif method == 'shareText':
            self.shared.append(args[0])
        elif method == 'shareUrls':
            self.shared.extend(args[0])
        elif method == 'Shared':
            out = GLib.Variant('(as)', (self.shared,))
        elif method == 'Post':
            dev_id, nid, app, title, text = args
            path = f'{ROOT}/devices/{dev_id}/notifications'
            self.notes[dev_id].append({'id': nid, 'appName': app, 'title': title, 'text': text,
                                       'replyId': 'r' + nid if app == 'WhatsApp' else ''})
            self.register(f'{path}/{nid}', 'org.kde.kdeconnect.device.notifications.notification')
            self.bus.emit_signal(None, path, 'org.kde.kdeconnect.device.notifications', 'notificationPosted',
                                 GLib.Variant('(s)', (nid,)))
        elif method == 'dismiss':
            dev_id, nid = path.split('/')[-3], path.split('/')[-1]
            self.notes[dev_id] = [n for n in self.notes[dev_id] if n['id'] != nid]
            self.bus.emit_signal(None, path.rsplit('/', 1)[0], 'org.kde.kdeconnect.device.notifications',
                                 'notificationPosted', GLib.Variant('(s)', (nid,)))
        elif method == 'sendReply':
            self.log.append(f'reply {path.split("/")[-1]} {args[0]}')
        elif method == 'activeConversations':
            out = GLib.Variant('(av)', ([],))
        elif method == 'requestAllConversationThreads':
            for messages in self.threads.values():
                self.emit_message(path, 'conversationCreated', messages[-1])
        elif method == 'requestConversation':
            for item in self.threads.get(args[0], []):
                self.emit_message(path, 'conversationUpdated', item)
        elif method == 'replyToConversation':
            self.log.append(f'sms {args[0]} {args[1]} {len(args[2])}')
        elif method == 'sendWithoutConversation':
            self.log.append(f'novo {args[0][0][0]} {args[1]}')
        elif method in ('requestAttachmentFile', 'synchronizeRemoteWithLocal'):
            pass
        elif method == 'mountAndWait':
            out = GLib.Variant('(b)', (bool(os.environ.get('FAKE_SFTP')),))
        elif method == 'mountPoint':
            out = GLib.Variant('(s)', (os.environ.get('FAKE_SFTP', ''),))
        elif method == 'sendAction':
            self.log.append(f'media {args[0]}')
        elif method == 'Log':
            out = GLib.Variant('(as)', (self.log,))
        elif method == 'Receive':
            dev_id = next(iter(self.devices))
            self.bus.emit_signal(None, f'{ROOT}/devices/{dev_id}/share', 'org.kde.kdeconnect.device.share',
                                 'shareReceived', GLib.Variant('(s)', (args[0],)))
        elif method == 'ring':
            self.rings += 1
        elif method == 'Rings':
            out = GLib.Variant('(i)', (self.rings,))
        elif method == 'Set':
            dev_id, key, value = args
            self.devices[dev_id][key] = value
            self.bus.emit_signal(None, f'{ROOT}/devices/{dev_id}', 'org.kde.kdeconnect.device',
                                 'reachableChanged', GLib.Variant('(b)', (self.devices[dev_id]['isReachable'],)))
        invocation.return_value(out)


def main():
    address = os.environ['DBUS_SESSION_BUS_ADDRESS']
    if os.environ.get('ELTOB_LINK_TEST') != '1':
        sys.exit('o KDE Connect falso só roda dentro dos testes')
    bus = Gio.DBusConnection.new_for_address_sync(
        address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
        None, None)
    Fake(bus, json.loads(sys.argv[1]))
    Gio.bus_own_name_on_connection(bus, 'org.kde.kdeconnect', Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
                                   lambda *_: print('ready', flush=True), lambda *_: sys.exit(1))
    GLib.MainLoop().run()


if __name__ == '__main__':
    main()
