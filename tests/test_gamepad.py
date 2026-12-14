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
sys.path.insert(0, str(ROOT / 'remote'))
sys.path.insert(0, str(ROOT / 'tests'))
import gamepad_lib as pad  # noqa: E402
import remote_lib as lib  # noqa: E402
from test_remote import make_cert  # noqa: E402


class StateTest(unittest.TestCase):
    def test_buttons_sticks_and_dpad(self):
        bits = sum(1 << pad.BUTTONS.index(n) for n in ('a', 'up', 'left'))
        new = pad.state(json.dumps({'b': bits, 'lx': 2, 'ly': -0.5, 'rt': -1, 'lt': 1}))
        self.assertEqual(sorted(pad.changes(pad.neutral(), new)), sorted([
            (pad.EV_KEY, pad.KEYS['a'], 1), (pad.EV_ABS, pad.ABS_HAT0X, -1), (pad.EV_ABS, pad.ABS_HAT0Y, -1),
            (pad.EV_ABS, pad.ABS_X, 32767), (pad.EV_ABS, pad.ABS_Y, -16384), (pad.EV_ABS, pad.ABS_Z, 255)]))

    def test_nonsense_is_refused(self):
        for payload in ('[]', '{"b": "a"}', '{"b": true}', '{"lx": "1"}', '{"lx": NaN}', 'x'):
            with self.assertRaises(ValueError, msg=payload):
                pad.state(payload)


class SummaryTest(unittest.TestCase):
    def test_what_the_window_lights_up(self):
        payload = json.dumps({'b': 1 << pad.BUTTONS.index('a') | 1 << pad.BUTTONS.index('lb'), 'rt': 0.5, 'lx': -1})
        self.assertEqual(pad.summary(pad.state(payload)), {'down': ['a', 'lb', 'rt'], 'x': -1.0, 'y': 0.0})
        self.assertEqual(pad.summary(pad.neutral()), {'down': [], 'x': 0.0, 'y': 0.0})


@unittest.skipUnless(__import__('shutil').which('openssl'), 'sem openssl')
class ServerTest(unittest.TestCase):
    """O servidor de verdade, com o controle trocado por um arquivo de eventos."""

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
        self.log = folder / 'events'
        env = {**os.environ, 'XDG_CONFIG_HOME': str(folder / 'config'), 'LINK_GAMEPAD_PORT': '0',
               'LINK_GAMEPAD_LOG': str(self.log)}
        self.server = subprocess.Popen([sys.executable, str(ROOT / 'remote' / 'link-gamepad')], env=env,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop)
        self.port = json.loads(self.server.stdout.readline())['port']

    def stop(self):
        self.server.stdin.close()
        self.server.wait(10)
        self.server.stdout.close()

    def test_press_and_release_on_disconnect(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.load_verify_locations(self.server_cert)
        context.load_cert_chain(*self.phone)
        with context.wrap_socket(socket.create_connection(('127.0.0.1', self.port), timeout=10)) as sock:
            self.assertEqual(sock.recv(64)[:1], pad.HELLO)
            self.assertEqual(json.loads(self.server.stdout.readline()), {'event': 'client', 'name': 'Galaxy'})
            sock.sendall(lib.pack(pad.STATE, b'{"b": 1}'))
            limit = time.monotonic() + 10
            while not (self.log.exists() and self.log.read_text()):
                self.assertLess(time.monotonic(), limit)
                time.sleep(0.05)
        self.assertEqual(json.loads(self.server.stdout.readline()), {'event': 'pad', 'down': ['a'], 'x': 0.0, 'y': 0.0})
        self.assertEqual(json.loads(self.server.stdout.readline()), {'event': 'gone'})
        a = [pad.EV_KEY, pad.KEYS['a']]
        self.assertEqual([json.loads(line) for line in self.log.read_text().splitlines()], [[a + [1]], [a + [0]], 'fim'])


if __name__ == '__main__':
    unittest.main()
