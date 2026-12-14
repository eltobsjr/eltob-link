"""O serviço de verdade contra o KDE Connect falso, num barramento privado."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from gi.repository import Gio, GLib

ROOT = Path(__file__).resolve().parents[1]
LINK = ('io.github.eltobsjr.Link', '/io/github/eltobsjr/Link')
PHONE = {'name': 'Galaxy A55', 'isReachable': True, 'isPaired': True, 'charge': 78, 'isCharging': False,
         'cellularNetworkType': '5G', 'cellularNetworkStrength': 4}


def adb_env(tmp):
    """adb e scrcpy falsos e dados numa pasta temporária: nenhum teste fala com o adb real."""
    return {'LINKADB_HOME': f'{tmp}/data', 'LINKADB_STATE': f'{tmp}/adbstate', 'XDG_RUNTIME_DIR': f'{tmp}/run',
            'LINKADB_ADB': str(ROOT / 'tests/fakes/adb'), 'LINKADB_SCRCPY': str(ROOT / 'tests/fakes/scrcpy'),
            'FAKE_ADB_DIR': f'{tmp}/adb'}


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.dbus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
        self.dbus.up()
        self.addCleanup(self.dbus.down)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.adbdir = Path(self.tmp.name) / 'adb'
        self.adbdir.mkdir()
        self.env = dict(os.environ, ELTOB_LINK_TEST='1', XDG_STATE_HOME=self.tmp.name, **adb_env(self.tmp.name),
                        DBUS_SESSION_BUS_ADDRESS=self.dbus.get_bus_address(), GSETTINGS_BACKEND='memory',
                        XDG_DATA_HOME=f'{self.tmp.name}/share', XDG_CONFIG_HOME=f'{self.tmp.name}/config',
                        XDG_CACHE_HOME=f'{self.tmp.name}/cache', FAKE_SFTP=f'{self.tmp.name}/sftp')
        self.bus = Gio.DBusConnection.new_for_address_sync(
            self.dbus.get_bus_address(),
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
            None, None)
        self.addCleanup(lambda: self.bus.close_sync(None))

    def start(self, *cmd):
        proc = subprocess.Popen([sys.executable, *cmd], env=self.env, stdout=subprocess.PIPE, text=True)

        def stop():
            proc.kill()
            proc.wait()
            proc.stdout.close()
        self.addCleanup(stop)
        return proc

    def fake(self, **over):
        proc = self.start(str(ROOT / 'tests/fake_kdeconnectd.py'), json.dumps({'abc': dict(PHONE, **over)}))
        self.assertEqual(proc.stdout.readline().strip(), 'ready')
        return proc

    def call(self, name, path, iface, method, args=None):
        out = self.bus.call_sync(name, path, iface, method, args, None, Gio.DBusCallFlags.NONE, 3000, None)
        return out.unpack()

    def service(self):
        self.start(str(ROOT / 'service/eltob-linkd'))
        self.wait(lambda: self.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                                    'NameHasOwner', GLib.Variant('(s)', (LINK[0],)))[0])

    def state(self):
        return json.loads(self.call(*LINK, 'org.freedesktop.DBus.Properties', 'Get',
                                    GLib.Variant('(ss)', (LINK[0], 'State')))[0])

    def wait(self, check, seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if check():
                return
            time.sleep(0.05)
        self.fail('tempo esgotado')

    def fake_set(self, key, kind, value):
        self.call('org.kde.kdeconnect', '/modules/kdeconnect', 'org.kde.kdeconnect.Fake', 'Set',
                  GLib.Variant('(ssv)', ('abc', key, GLib.Variant(kind, value))))

    def test_publishes_the_fake_phone(self):
        self.fake()
        self.service()
        s = self.state()
        self.assertEqual(s['status'], 'connected')
        self.assertEqual((s['device']['name'], s['device']['battery'], s['device']['signal']), ('Galaxy A55', 78, 4))

    def test_signal_updates_state_and_keeps_last_seen(self):
        self.fake()
        self.service()
        self.fake_set('isReachable', 'b', False)
        self.wait(lambda: self.state()['status'] == 'offline')
        self.assertEqual(self.state()['last_seen']['battery'], 78)

    def test_daemon_absent_then_appears(self):
        self.service()
        self.assertEqual(self.state()['status'], 'no_daemon')
        self.fake()
        self.wait(lambda: self.state()['status'] == 'connected')

    def test_ring(self):
        self.fake()
        self.service()
        self.call(*LINK, LINK[0], 'Ring')
        rings = self.call('org.kde.kdeconnect', '/modules/kdeconnect', 'org.kde.kdeconnect.Fake', 'Rings')[0]
        self.assertEqual(rings, 1)

    def post(self, nid, title):
        self.call('org.kde.kdeconnect', '/modules/kdeconnect', 'org.kde.kdeconnect.Fake', 'Post',
                  GLib.Variant('(sssss)', ('abc', nid, 'WhatsApp', title, 'oi')))

    def test_new_notifications_come_first_with_time(self):
        self.fake()
        self.post('1', 'antiga')
        self.service()
        self.assertIsNone(self.state()['notifications'][0]['at'])
        for n in range(2, 6):
            self.post(str(n), f'nova {n}')
        self.wait(lambda: self.state()['notification_count'] == 5)
        recent = self.state()['notifications']
        self.assertEqual(len(recent), 3)
        self.assertEqual(recent[0]['title'], 'nova 5')
        self.assertIsNotNone(recent[0]['at'])

    def test_send_text_and_files(self):
        self.fake()
        self.service()
        path = Path(self.tmp.name) / 'nota com espaço.txt'
        path.write_text('x')
        self.call(*LINK, LINK[0], 'SendText', GLib.Variant('(s)', ('https://exemplo.com',)))
        self.call(*LINK, LINK[0], 'SendFiles', GLib.Variant('(as)', ([str(path), '/nao/existe'],)))
        shared = self.call('org.kde.kdeconnect', '/modules/kdeconnect', 'org.kde.kdeconnect.Fake', 'Shared')[0]
        self.assertEqual(shared, ['https://exemplo.com', path.as_uri()])
        with self.assertRaisesRegex(GLib.Error, 'vazia'):
            self.call(*LINK, LINK[0], 'SendText', GLib.Variant('(s)', ('  ',)))

    def test_refresh(self):
        self.fake()
        self.service()
        self.call(*LINK, LINK[0], 'Refresh')
        self.assertEqual(self.state()['status'], 'connected')

    def prop(self, name):
        return json.loads(self.call(*LINK, 'org.freedesktop.DBus.Properties', 'Get',
                                    GLib.Variant('(ss)', (LINK[0], name)))[0])

    def adb_fake(self, key, out):
        (self.adbdir / key).write_text(out)

    def test_kde_pairing_request_and_accept(self):
        self.fake(isPaired=False, verificationKey='4F2A91C0')
        self.service()
        self.assertEqual(self.state()['status'], 'no_device')
        self.assertEqual(self.state()['nearby'][0]['key'], '4F2A91C0')
        dev = GLib.Variant('(s)', ('abc',))
        self.call(*LINK, LINK[0], 'RequestPair', dev)
        self.wait(lambda: self.state()['nearby'][0]['requested'])
        self.call(*LINK, LINK[0], 'AcceptPair', dev)
        self.wait(lambda: self.state()['status'] == 'connected')
        self.call(*LINK, LINK[0], 'Unpair', dev)
        self.wait(lambda: self.state()['status'] == 'no_device')

    def test_adb_never_paired(self):
        self.fake()
        self.service()
        self.assertEqual(self.state()['adb'], 'never')
        self.assertFalse(self.prop('Pairing')['running'])

    def test_adb_pair_by_code_reports_the_outcome(self):
        self.adb_fake('devices', 'List of devices attached\n')
        self.adb_fake('pair', 'Failed: Wrong password or connection was dropped.\n')
        self.fake()
        self.service()
        self.call(*LINK, LINK[0], 'PairAdb', GLib.Variant('(ss)', ('111111', '10.0.0.9:4444')))
        self.wait(lambda: self.prop('Pairing')['state'] == 'error' and not self.prop('Pairing')['running'], 30)
        self.assertTrue(self.prop('Pairing')['text'])
        self.call(*LINK, LINK[0], 'CancelAdb')
        self.assertEqual(self.prop('Pairing')['state'], '')

    def test_diagnose(self):
        self.adb_fake('devices', 'List of devices attached\n')
        self.fake()
        self.service()
        self.call(*LINK, LINK[0], 'Diagnose')
        self.wait(lambda: not self.prop('Diagnosis')['running'] and self.prop('Diagnosis')['text'], 30)
        self.assertTrue(self.prop('Diagnosis')['items'])

    def link(self, method, signature=None, *args):
        return self.call(*LINK, LINK[0], method, GLib.Variant(signature, args) if signature else None)

    def fake_log(self):
        return self.call('org.kde.kdeconnect', '/modules/kdeconnect', 'org.kde.kdeconnect.Fake', 'Log')[0]

    def test_reply_and_dismiss_notification(self):
        self.fake()
        self.post('1', 'Ana')
        self.service()
        note = self.prop('Notifications')[0]
        self.assertTrue(note['reply'] and note['dismissable'])
        self.link('Reply', '(ss)', '1', 'já vou')
        self.assertIn('reply 1 já vou', self.fake_log())
        self.link('Dismiss', '(s)', '1')
        self.wait(lambda: self.prop('Notifications') == [])

    def test_conversations_with_contact_names(self):
        folder = Path(self.tmp.name) / 'share/kpeoplevcard/kdeconnect-abc'
        folder.mkdir(parents=True)
        photo = 'aGVsbG8='
        (folder / '1.vcf').write_text('BEGIN:VCARD\nFN:Ana Souza\nTEL;CELL:(11) 98888-7777\n'
                                      f'PHOTO;ENCODING=BASE64;JPEG:{photo[:4]}\n {photo[4:]}\nEND:VCARD\n')
        self.fake()
        self.service()
        self.assertEqual(self.prop('Contacts')[0]['name'], 'Ana Souza')
        self.link('LoadConversations')
        self.wait(lambda: len(self.prop('Conversations')) == 2)
        first = self.prop('Conversations')[0]
        self.assertEqual((first['name'], first['unread']), ('Ana Souza', True))
        self.assertEqual(Path(first['photo']).read_bytes(), b'hello')
        self.link('OpenConversation', '(s)', '7')
        self.wait(lambda: len(self.prop('Messages')['items']) == 3)
        self.assertEqual([m['out'] for m in self.prop('Messages')['items']], [False, True, False])
        self.link('SendMessage', '(ssas)', '7', 'vejo sim', [])
        self.link('NewMessage', '(ss)', '11977776666', 'olá')
        self.assertEqual(self.fake_log(), ['sms 7 vejo sim 0', 'novo 11977776666 olá'])

    def test_received_files_photos_and_media(self):
        camera = Path(self.tmp.name) / 'sftp/storage/emulated/0/DCIM/Camera'
        camera.mkdir(parents=True)
        for n, name in enumerate(('velha.jpg', 'nova.jpg', '.oculta.jpg', 'nota.txt')):
            (camera / name).write_bytes(b'x')
            os.utime(camera / name, (1000 + n, 1000 + n))
        self.fake()
        self.service()
        self.call('org.kde.kdeconnect', '/modules/kdeconnect', 'org.kde.kdeconnect.Fake', 'Receive',
                  GLib.Variant('(s)', ('file:///tmp/doc.pdf',)))
        self.wait(lambda: self.prop('Files')['received'])
        self.link('LoadPhotos')
        self.wait(lambda: self.prop('Files')['photos']['items'])
        self.assertEqual([Path(p['path']).name for p in self.prop('Files')['photos']['items']], ['nova.jpg', 'velha.jpg'])
        self.wait(lambda: self.prop('Media').get('title') == 'Construção')
        self.link('MediaAction', '(s)', 'PlayPause')
        self.wait(lambda: 'media PlayPause' in self.fake_log())

    def test_settings_persist_and_reject_unknown(self):
        self.fake()
        self.service()
        self.link('SetSetting', '(ss)', 'max_size', '1920')
        self.assertEqual(self.prop('Settings')['max_size'], 1920)
        saved = json.loads((Path(self.tmp.name) / 'config/eltob-link/settings.json').read_text())
        self.assertEqual(saved['max_size'], 1920)
        for key, value in (('nao_existe', '1'), ('max_size', '"grande"')):
            with self.assertRaisesRegex(GLib.Error, 'inválido'):
                self.link('SetSetting', '(ss)', key, value)
        with self.assertRaisesRegex(GLib.Error, 'desconhecida'):
            self.link('Action', '(sas)', 'forget', [])

    def test_mirror_and_call_log_through_adb(self):
        self.adb_fake('devices', 'List of devices attached\n192.168.1.42:37123 device model:X\n')
        self.adb_fake('mdns_services', 'List of discovered mdns services\n')
        self.fake()
        self.service()
        self.link('Action', '(sas)', 'calllog', [])
        self.wait(lambda: not self.prop('Desk')['busy'], 30)
        self.link('Mirror', '(ss)', '', '')
        self.wait(lambda: self.prop('Mirror'), 10)
        self.link('StopMirror', '(s)', '')
        self.wait(lambda: self.prop('Mirror') == [])
        # «aqui» e «em janela» são a mesma tela: um troca o outro
        self.link('Mirror', '(ss)', '', '')
        self.wait(lambda: self.prop('Mirror'), 10)
        self.link('Mirror', '(ss)', '@here', 'Ao lado da barra')
        self.wait(lambda: [m['app'] for m in self.prop('Mirror')] == ['@here'], 10)
        self.link('StopMirror', '(s)', '@here')
        self.wait(lambda: self.prop('Mirror') == [])

    def test_ring_refused_when_away(self):
        self.fake(isReachable=False)
        self.service()
        with self.assertRaisesRegex(GLib.Error, 'alcance'):
            self.call(*LINK, LINK[0], 'Ring')


class InstallTest(unittest.TestCase):
    def test_install_then_dbus_activation(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, XDG_DATA_HOME=f'{d}/data', ELTOB_LINK_NO_VENV='1', ELTOB_LINK_NO_APK='1')
            subprocess.run([str(ROOT / 'install.sh')], env=env, check=True, capture_output=True, timeout=60)
            saved = dict(os.environ)          # o serviço ativado herda este ambiente
            os.environ.update(adb_env(d), XDG_STATE_HOME=d)
            dbus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
            dbus.add_service_dir(f'{d}/data/dbus-1/services')
            dbus.up()
            try:
                bus = Gio.DBusConnection.new_for_address_sync(
                    dbus.get_bus_address(),
                    Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
                    None, None)
                out = bus.call_sync(*LINK, 'org.freedesktop.DBus.Properties', 'Get',
                                    GLib.Variant('(ss)', (LINK[0], 'State')), None,
                                    Gio.DBusCallFlags.NONE, 10000, None).unpack()[0]
                self.assertEqual(json.loads(out)['status'], 'no_daemon')
                bus.close_sync(None)
            finally:
                dbus.down()
                os.environ.clear()
                os.environ.update(saved)


if __name__ == '__main__':
    unittest.main()
