import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'remote'))
sys.path.insert(0, str(ROOT / 'service'))
import remote_lib as lib  # noqa: E402
from gi.repository import GLib  # noqa: E402
from link_service.remote import Remote  # noqa: E402


def make_cert(folder, name):
    key, cert = folder / f'{name}.key', folder / f'{name}.pem'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', f'/CN={name}',
                    '-addext', 'basicConstraints=critical,CA:FALSE', '-keyout', str(key), '-out', str(cert)],
                   check=True, capture_output=True)
    return cert, key


class VirtualScreenTest(unittest.TestCase):
    def test_size_follows_the_phone(self):
        self.assertEqual(lib.virtual_size(2340, 1080), (1440, 664))
        self.assertEqual(lib.virtual_size(1080, 2340), (664, 1440))
        self.assertEqual(lib.virtual_size(800, 100), (800, 480))
        for bad in ((0, 1), ('1', 2), (None, None), (1, 100000)):
            with self.assertRaises(ValueError):
                lib.virtual_size(*bad)


class InputTest(unittest.TestCase):
    def calls(self, **event):
        return lib.actions(json.dumps(event), 1920, 1080)

    def test_absolute_move_is_clamped_to_the_screen(self):
        self.assertEqual(self.calls(t='move', x=1, y=0.5),
                         [('NotifyPointerMotionAbsolute', '({stream}dd)', (1919.0, 539.5))])
        self.assertEqual(self.calls(t='move', x=9, y=-9)[0][2], (1919.0, 0.0))

    def test_buttons_keys_and_text(self):
        self.assertEqual(self.calls(t='button', b='right', down=True)[0][2], (0x111, True))
        self.assertEqual([c[2] for c in self.calls(t='key', k='enter')], [(0xff0d, True), (0xff0d, False)])
        self.assertEqual([c[2] for c in self.calls(t='key', k='ctrl', down=True)], [(0xffe3, True)])
        # «é» vira tecla morta + «e»; o cedilha é tecla própria
        self.assertEqual([c[2][0] for c in self.calls(t='text', s='éç')][::2], [0xfe51, ord('e'), ord('ç')])

    def test_bad_events_are_refused(self):
        for event in ({'t': 'move', 'x': 'a'}, {'t': 'rel', 'dx': float('nan')}, {'t': 'button', 'b': 'x'},
                      {'t': 'key', 'k': ['a']}, {'t': 'text', 's': 'a' * 3000}, {'t': 'exec'}):
            with self.assertRaises(ValueError, msg=event):
                lib.actions(json.dumps(event), 100, 100)

    def test_messages_arrive_in_pieces_and_have_a_limit(self):
        reader, data = lib.Reader(), lib.pack(lib.INPUT, b'abc') + lib.pack(lib.INPUT, b'de')
        out = [m for i in range(len(data)) for m in reader.feed(data[i:i + 1])]
        self.assertEqual(out, [(b'I', b'abc'), (b'I', b'de')])
        with self.assertRaises(ValueError):
            list(lib.Reader().feed(b'I\xff\xff\xff\xff'))

    def test_all_screens_and_their_names(self):
        # uma tela em pé à esquerda e duas empilhadas à direita
        screens = [{'name': 'DP-1', 'x': 0, 'y': 720, 'w': 900, 'h': 1440, 'title': 'LG Electronics 19"'},
                   {'name': 'HDMI-2', 'x': 900, 'y': 0, 'w': 1920, 'h': 1080, 'title': 'LG Electronics 23"'},
                   {'name': 'eDP-1', 'x': 900, 'y': 1080, 'w': 1920, 'h': 1080, 'builtin': True,
                    'title': 'Tela embutida'}]
        self.assertEqual(lib.bounding_box(screens), (0, 0, 2820, 2160))
        self.assertEqual(lib.labels(screens), ['LG 19"', 'LG 23"', 'Notebook'])
        self.assertEqual(lib.labels([screens[0], screens[0]]), ['LG 19" 1', 'LG 19" 2'])
        self.assertEqual(lib.labels([{'name': 'HDMI-1', 'title': ''}]), ['HDMI-1'])

    def test_video_size_keeps_ratio_and_even_sides(self):
        self.assertEqual(lib.video_size(1920, 1080, 1920), (1920, 1080))
        self.assertEqual(lib.video_size(2560, 1440, 1920), (1920, 1080))
        self.assertEqual(lib.video_size(1365, 767, 1920), (1364, 766))


class BitrateTest(unittest.TestCase):
    def test_drops_fast_and_recovers_slowly(self):
        rate = lib.Bitrate()
        rate.waited(0.4)
        self.assertAlmostEqual(rate.update(), 0.7)
        rate.waited(0.1)                                  # nem folga, nem aperto: fica
        self.assertAlmostEqual(rate.update(), 0.7)
        self.assertEqual([round(rate.update(), 3) for _ in range(3)], [0.7, 0.7, 0.805])
        for _ in range(20):
            rate.drop()
            rate.update()
        self.assertEqual(rate.factor, rate.FLOOR)
        for _ in range(100):
            rate.update()
        self.assertEqual(rate.factor, 1.0)


class SwitchTest(unittest.TestCase):
    """O serviço liga o processo, repete o que ele conta e o encerra ao desligar."""

    def test_on_client_and_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'fake'
            fake.write_text('import sys\nprint(\'{"event": "client", "name": "Galaxy"}\', flush=True)\n'
                            'sys.stdin.read()\n')
            os.environ['LINK_REMOTE'] = str(fake)
            self.addCleanup(os.environ.pop, 'LINK_REMOTE')
            published = []
            remote = Remote(lambda _name, value: published.append(dict(value)))
            remote.enable(True)
            proc, context = remote.proc, GLib.MainContext.default()
            for _ in range(500):
                if remote.data['client']:
                    break
                context.iteration(False)
                time.sleep(0.01)
            self.assertEqual(remote.data, {'on': True, 'client': 'Galaxy', 'error': ''})
            remote.enable(False)
            self.assertEqual(published[-1], {'on': False, 'client': '', 'error': ''})
            proc.wait(None)
            self.assertTrue(proc.get_successful())


class RenewTest(unittest.TestCase):
    """Sem celular, o programa recomeça no mesmo processo; com outro celular já conectado, não."""

    def server(self, client):
        loader = SourceFileLoader('link_remote', str(ROOT / 'remote' / 'link-remote'))
        remote = module_from_spec(spec_from_loader('link_remote', loader))
        try:
            loader.exec_module(remote)
        except (ImportError, ValueError):
            self.skipTest('sem GStreamer')
        server = remote.Server.__new__(remote.Server)
        server.client, server.capture = client, None
        return remote, server

    def test_restarts_only_when_nobody_is_connected(self):
        for client, times in ((None, 1), (object(), 0)):
            remote, server = self.server(client)
            with mock.patch.object(remote.os, 'execv') as execv:
                server._renew()
            self.assertEqual(execv.call_count, times)


class QueueTest(unittest.TestCase):
    """Celular lento: os quadros atrasados caem, a configuração e a despedida não."""

    def test_drops_video_only_and_keeps_the_farewell(self):
        loader = SourceFileLoader('link_remote', str(ROOT / 'remote' / 'link-remote'))
        remote = module_from_spec(spec_from_loader('link_remote', loader))
        try:
            loader.exec_module(remote)
        except (ImportError, ValueError):
            self.skipTest('sem GStreamer')
        client = remote.Client(type('S', (), {'keyframe': lambda self: False})(), None, 'x')
        self.addCleanup(os.close, client.wake_read)
        self.addCleanup(os.close, client.wake_write)
        client.send(lib.CONFIG, b'{}')
        for _ in range(remote.AUDIO_LIMIT + 5):
            client.sound(b'som')
        self.assertEqual(client._count(lib.AUDIO), remote.AUDIO_LIMIT)
        for _ in range(remote.QUEUE_LIMIT + 5):
            client.frame(b'quadro', False if client._count(lib.VIDEO) else True)
        self.assertEqual(client.queue[0][1][:1], lib.CONFIG)
        self.assertLessEqual(client._count(lib.VIDEO), remote.QUEUE_LIMIT + 1)
        self.assertEqual(client._count(lib.AUDIO), remote.AUDIO_LIMIT)
        self.assertLess(client.adapt(), 1)          # o descarte baixa o bitrate
        client.stop(lib.ERROR, b'fim')
        self.assertEqual([m for _, m in client.queue], [lib.pack(lib.ERROR, b'fim')])
        client.sound(b'atrasado')
        self.assertEqual(len(client.queue), 1)


@unittest.skipUnless(shutil.which('openssl'), 'sem openssl')
class TrustTest(unittest.TestCase):
    """Só o certificado de um aparelho pareado no KDE Connect passa do aperto de mão."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        cert, key = make_cert(self.folder, 'certificate')
        key.rename(self.folder / 'privateKey.pem')
        self.phone, self.other = make_cert(self.folder, 'phone'), make_cert(self.folder, 'other')
        pem = self.phone[0].read_text().replace('\n', '\\n')
        (self.folder / 'trusted_devices').write_text(f'[abc]\ncertificate="{pem}"\nname=Galaxy\n')

    def shake(self, identity):
        context, devices = lib.tls_context(self.folder)
        server, client = socket.socketpair()
        result = []

        def serve():
            try:
                with context.wrap_socket(server, server_side=True) as s:
                    result.append(devices[s.getpeercert(binary_form=True)])
            except (OSError, KeyError):
                result.append(None)
        thread = threading.Thread(target=serve)
        thread.start()
        mine = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        mine.check_hostname = False
        mine.load_verify_locations(self.folder / 'certificate.pem')
        if identity:
            mine.load_cert_chain(*identity)
        try:
            with mine.wrap_socket(client) as s:
                s.settimeout(5)
                s.recv(1)
        except OSError:
            pass
        thread.join(10)
        return result[0]

    def test_only_the_paired_phone_gets_in(self):
        self.assertEqual(self.shake(self.phone), 'Galaxy')
        self.assertIsNone(self.shake(self.other))
        self.assertIsNone(self.shake(None))

    def test_unpairing_closes_the_door(self):
        (self.folder / 'trusted_devices').write_text('')
        self.assertIsNone(self.shake(self.phone))


if __name__ == '__main__':
    unittest.main()
