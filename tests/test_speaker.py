import importlib.machinery
import importlib.util
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'remote'), str(ROOT / 'tests'), str(ROOT / 'adb'), str(ROOT / 'service'), str(ROOT / 'app')]
import remote_lib as lib  # noqa: E402
import speaker_lib as sound  # noqa: E402
from link_adb.sound import bluetooth_address, sound_cmd  # noqa: E402
from link_app.model import sound_detail  # noqa: E402
from link_service.desk import DEFAULTS, SOUND, mirror_args  # noqa: E402
from test_remote import make_cert  # noqa: E402

# 20 ms de som a cada 20 ms, sem parar: no lugar do pw-record. Anota cada vez que inicia
TONE = f"echo x >> \"$LINK_SPEAKER_STARTS\"; exec {sys.executable} -uc \"import sys,time\nwhile True: sys.stdout.buffer.write(bytes([1,2,3,4])*960); time.sleep(.02)\""


class BacklogTest(unittest.TestCase):
    def test_late_sound_is_dropped_in_whole_frames(self):
        backlog = sound.Backlog(10)                     # 480 quadros
        for n in range(500):
            backlog.put(bytes([n % 256, n // 256, 7, 9]))
        backlog.put(b'\1\2')                            # meio quadro
        self.assertGreaterEqual(backlog.dropped, 20)
        data = backlog.take()
        self.assertEqual(len(data) % sound.FRAME, 0)
        self.assertEqual(set(data[2::4]), {7})          # os canais não trocaram de lado
        self.assertEqual((data[-4], data[-3]), (499 % 256, 499 // 256))       # sobrou o mais novo

    def test_small_pieces_wait_for_a_block(self):
        backlog = sound.Backlog(100)
        backlog.put(bytes(sound.BLOCK - 4))
        self.assertEqual(backlog.take(), b'')
        backlog.put(bytes(4))
        self.assertEqual(len(backlog.take()), sound.BLOCK)
        backlog.put(bytes(1916))
        self.assertEqual(backlog.take(1920), b'')


class ProtocolTest(unittest.TestCase):
    def test_requests(self):
        self.assertEqual(sound.hello('{"want":"play","link":"usb"}'), {'want': 'play', 'link': 'usb', 'token': None})
        self.assertEqual(sound.hello('{"want":"cast","link":"x"}')['link'], 'wifi')
        for bad in ('[]', '{}', '{"want":"rm"}', 'x'):
            with self.assertRaises(ValueError, msg=bad):
                sound.hello(bad)
        self.assertEqual(sound.delay('{"ms":38}'), 38)
        for bad in ('{"ms":true}', '{"ms":-1}', '{"ms":"9"}', '[]'):
            self.assertIsNone(sound.delay(bad))

    def test_bluetooth_password_belongs_to_a_paired_phone(self):
        with tempfile.TemporaryDirectory() as folder:
            tokens = sound.Tokens(Path(folder) / 'speaker.json')
            token = tokens.give(b'cert')
            self.assertEqual(tokens.give(b'cert'), token)
            self.assertEqual(tokens.path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(tokens.owner(token, {b'cert': 'Galaxy'}), 'Galaxy')
            self.assertIsNone(tokens.owner(token, {}))                  # despareado
            self.assertIsNone(tokens.owner('outra', {b'cert': 'Galaxy'}))
            self.assertIsNone(tokens.owner(None, {b'novo': 'Outro'}))

    def test_opus_fits_bluetooth(self):
        try:
            encoder = sound.Opus()
        except OSError:
            self.skipTest('sem libopus')
        self.addCleanup(encoder.close)
        sizes = [len(encoder.encode(os.urandom(sound.OPUS_FRAMES * sound.FRAME))) for _ in range(50)]
        self.assertLess(sum(sizes) / 50 * 100 * 8, 260_000)            # bits por segundo


class HurryTest(unittest.TestCase):
    def test_an_ipv4_phone_gets_priority_and_a_quick_resend(self):
        loader = importlib.machinery.SourceFileLoader('link_speaker', str(ROOT / 'remote' / 'link-speaker'))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader('link_speaker', loader))
        loader.exec_module(module)
        with socket.create_server(('', 0), family=socket.AF_INET6, dualstack_ipv6=True) as listener, \
                socket.create_connection(('127.0.0.1', listener.getsockname()[1])):
            raw, _address = listener.accept()
            with raw:
                module.hurry(raw)
                self.assertEqual(raw.getsockopt(socket.IPPROTO_IP, socket.IP_TOS), 0xB8)
                try:
                    resend = raw.getsockopt(socket.IPPROTO_TCP, 45)
                except OSError:
                    return                      # kernel sem TCP_RTO_MIN_US: fica nos 200 ms
                self.assertEqual(resend, 40_000)
        with socket.socket(socket.AF_UNIX) as other:
            module.hurry(other)                 # sem suporte, segue sem erro


class PhoneSoundTest(unittest.TestCase):
    def test_arguments(self):
        args = mirror_args(dict(DEFAULTS, sound_link='usb'), SOUND)
        self.assertEqual(args[:3], ['sound', '--link', 'usb'])
        self.assertIn('--memory-limit', args)
        command = sound_cmd('X', 'usb')
        self.assertIn('--no-video', command)
        self.assertIn('--audio-codec=raw', command)

    def test_phone_in_the_bluetooth_list(self):
        text = 'Device 11:22:33:44:55:66 Fone\nDevice AA:BB:CC:DD:EE:FF Galaxy A55\n'
        self.assertEqual(bluetooth_address('galaxy a55', text), 'AA:BB:CC:DD:EE:FF')
        self.assertIsNone(bluetooth_address('Galaxy', text))
        self.assertIsNone(bluetooth_address(None, text))

    def test_window_text(self):
        self.assertEqual(sound_detail({'link': 'wifi', 'ms': 38}), 'Wi-Fi · atraso de 38 ms')
        self.assertEqual(sound_detail(None), '')


@unittest.skipUnless(__import__('shutil').which('openssl'), 'sem openssl')
class ServerTest(unittest.TestCase):
    """O servidor de verdade, com a saída de som trocada por um tom."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        config = folder / 'config' / 'kdeconnect'
        config.mkdir(parents=True)
        cert, key = make_cert(config, 'certificate')
        key.rename(config / 'privateKey.pem')
        self.server_cert, self.phone = config / 'certificate.pem', make_cert(folder, 'phone')
        pem = self.phone[0].read_text().replace('\n', '\\n')
        (config / 'trusted_devices').write_text(f'[abc]\ncertificate="{pem}"\nname=Galaxy\n')
        self.starts = folder / 'starts'
        env = {**os.environ, 'LINK_SPEAKER_STARTS': str(self.starts), 'XDG_CONFIG_HOME': str(folder / 'config'), 'LINK_SPEAKER_PORT': '0', 'LINK_SPEAKER_SOURCE': TONE}
        self.server = subprocess.Popen([sys.executable, str(ROOT / 'remote' / 'link-speaker')], env=env,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop)
        self.port = self.event()['port']

    def stop(self):
        self.server.stdin.close()
        self.server.wait(10)
        self.server.stdout.close()

    def event(self):
        return json.loads(self.server.stdout.readline())

    def connect(self, want='play'):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.load_verify_locations(self.server_cert)
        context.load_cert_chain(*self.phone)
        sock = context.wrap_socket(socket.create_connection(('127.0.0.1', self.port), timeout=10))
        self.addCleanup(sock.close)
        sock.sendall(lib.pack(sound.HELLO, json.dumps({'want': want, 'link': 'wifi'}).encode()))
        return sock, lib.Reader(1 << 20)

    def until(self, sock, reader, kind):
        """A primeira mensagem do tipo pedido e o som que veio antes."""
        pcm, limit = b'', time.monotonic() + 10
        while time.monotonic() < limit:
            for got, payload in reader.feed(sock.recv(65536)):
                if got == sound.PCM:
                    pcm += payload
                if got == kind:
                    return payload, pcm
        self.fail('não chegou')

    def test_plays_measures_and_leaves(self):
        sock, reader = self.connect()
        config = json.loads(self.until(sock, reader, sound.CONFIG)[0])
        self.assertEqual(len(config['token']), 64)
        self.assertEqual(self.event(), {'event': 'client', 'name': 'Galaxy', 'link': 'wifi'})
        self.assertEqual(self.until(sock, reader, sound.PCM)[0][:4], bytes([1, 2, 3, 4]))
        sock.sendall(lib.pack(sound.PING, b'12345678') + lib.pack(sound.STATS, b'{"ms":41}'))
        self.assertEqual(self.until(sock, reader, sound.PING)[0], b'12345678')
        self.assertEqual(self.event(), {'event': 'delay', 'ms': 41, 'link': 'wifi'})
        sock.sendall(lib.pack(sound.BYE, b''))
        self.assertEqual(self.event(), {'event': 'gone'})             # na hora, sem esperar reconexão

    def test_a_drop_keeps_the_output_for_the_reconnection(self):
        sock, reader = self.connect()
        self.until(sock, reader, sound.PCM)
        self.assertEqual(self.event()['event'], 'client')
        sock.close()
        time.sleep(0.5)                                               # a thread da conexão termina
        sock, reader = self.connect()
        self.until(sock, reader, sound.PCM)
        self.assertEqual(self.event()['event'], 'client')             # sem «gone» no meio
        self.assertEqual(self.starts.read_text(), 'x\n')               # e é a mesma saída, não uma nova
        self.server.stdin.write('stop\n')
        self.server.stdin.flush()
        self.assertIn('parou', json.loads(self.until(sock, reader, sound.ERROR)[0])['text'])
        self.assertEqual(self.event(), {'event': 'gone'})

    def test_phone_asks_the_pc_to_play_it(self):
        sock, reader = self.connect('cast')
        self.until(sock, reader, sound.CONFIG)
        self.assertEqual(self.event(), {'event': 'cast', 'link': 'wifi'})


if __name__ == '__main__':
    unittest.main()
