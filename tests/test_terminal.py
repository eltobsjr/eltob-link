import json
import os
import pty
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'remote'))
sys.path.insert(0, str(ROOT / 'tests'))
import remote_lib as lib  # noqa: E402
import terminal_lib as term  # noqa: E402
from test_remote import make_cert  # noqa: E402


class ParseTest(unittest.TestCase):
    def test_sessions(self):
        text = 'build:make:100:0:/home/x/dev/a:b\nweb:zsh:160:1:/home/x\nlixo\n'
        build, web = term.parse_sessions(text, 160, '/home/x')
        self.assertEqual((build['name'], build['path'], build['running'], build['idle']), ('build', '~/dev/a:b', True, 60))
        self.assertEqual((web['path'], web['running'], web['attached']), ('~', False, True))

    def test_bad_requests_are_refused(self):
        for payload in (b'[]', b'{"t": "exec"}', b'{"t": "kill", "name": 3}', b'x'):
            with self.assertRaises(ValueError, msg=payload):
                term.request(payload)
        with self.assertRaises(ValueError):
            term.size({'cols': '80'})
        self.assertEqual(term.size({'cols': 1, 'rows': 9999}), (2, 500))


class HookTest(unittest.TestCase):
    def test_adds_at_the_top_once_and_removes_cleanly(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {'HOME': home}):
            real, link = Path(home, 'dotfiles'), Path(home, '.zshrc')
            real.write_text('neofetch\n')
            real.chmod(0o600)
            link.symlink_to(real)
            self.assertFalse(term.hooked())
            term.hook(True)
            term.hook(True)
            text = real.read_text()
            self.assertTrue(text.startswith(term.BEGIN) and text.endswith('neofetch\n') and term.hooked())
            self.assertEqual((text.count(term.BEGIN), real.stat().st_mode & 0o777, link.is_symlink()), (1, 0o600, True))
            for shell in filter(shutil.which, ('bash', 'zsh')):
                subprocess.run([shell, '-n', str(real)], check=True)
            term.hook(False)
            self.assertEqual(real.read_text(), 'neofetch\n')
            self.assertFalse(Path(home, '.bashrc').exists())


@unittest.skipUnless(shutil.which('tmux'), 'sem tmux')
class ShellTest(unittest.TestCase):
    def test_the_terminal_opens_inside_tmux_and_ends_with_the_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            socket_path = str(folder / 'tmux')
            env = {'LINK_TMUX_SOCKET': socket_path, 'HOME': str(folder), 'SHELL': '/bin/sh',
                   'TERM': 'xterm-256color', 'PATH': os.environ['PATH'], 'LANG': 'C.UTF-8'}
            master, slave = pty.openpty()
            client = subprocess.Popen(['setsid', '-c', sys.executable, str(ROOT / 'remote' / 'link-shell')],
                                      stdin=slave, stdout=slave, stderr=slave, env=env, cwd=folder)
            os.close(slave)

            def drain():
                try:
                    while os.read(master, 4096):
                        pass
                except OSError:
                    pass
            threading.Thread(target=drain, daemon=True).start()
            tmux = ['tmux', '-S', socket_path]
            try:
                def ask(*args):
                    return subprocess.run([*tmux, *args], capture_output=True, text=True).stdout.strip()
                limit = time.monotonic() + 15
                while ask('show-options', '-v', '-t', '=pc-1:', 'destroy-unattached') != 'on':
                    self.assertLess(time.monotonic(), limit)
                    time.sleep(0.1)
                self.assertEqual(ask('display-message', '-p', '-t', '=pc-1:', '#{pane_current_path}'), str(folder))
                self.assertEqual(ask('show-options', '-v', '-t', '=pc-1:', 'status'), 'off')
                os.write(master, b'exit\r')
                self.assertEqual(client.wait(10), 0)
                self.assertEqual(ask('list-sessions'), '')
            finally:
                subprocess.run([*tmux, 'kill-server'], capture_output=True)
                client.kill()
                client.wait()
                os.close(master)


@unittest.skipUnless(all(map(shutil.which, ('tmux', 'openssl', 'setsid'))), 'sem tmux, openssl ou setsid')
class ServerTest(unittest.TestCase):
    """O servidor de verdade, com um tmux isolado e um celular simulado."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        config = folder / 'config' / 'kdeconnect'
        config.mkdir(parents=True)
        cert, key = make_cert(config, 'certificate')
        key.rename(config / 'privateKey.pem')
        self.server_cert = config / 'certificate.pem'
        self.phone, self.other = make_cert(folder, 'phone'), make_cert(folder, 'other')
        pem = self.phone[0].read_text().replace('\n', '\\n')
        (config / 'trusted_devices').write_text(f'[abc]\ncertificate="{pem}"\nname=Galaxy\n')
        env = {**os.environ, 'XDG_CONFIG_HOME': str(folder / 'config'), 'HOME': str(folder), 'SHELL': '/bin/sh',
               'LINK_TMUX_SOCKET': str(folder / 'tmux'), 'LINK_TERMINAL_PORT': '0'}
        env.pop('TMUX', None)
        self.server = subprocess.Popen([sys.executable, str(ROOT / 'remote' / 'link-terminal')], env=env,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(subprocess.run, ['tmux', '-S', str(folder / 'tmux'), 'kill-server'], capture_output=True)
        self.addCleanup(self.stop)
        self.port = json.loads(self.server.stdout.readline())['port']

    def stop(self):
        self.server.stdin.close()
        self.server.wait(10)
        self.server.stdout.close()

    def connect(self, identity=None):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.load_verify_locations(self.server_cert)
        context.load_cert_chain(*(identity or self.phone))
        sock = context.wrap_socket(socket.create_connection(('127.0.0.1', self.port), timeout=10))
        self.addCleanup(sock.close)
        return sock

    def ask(self, **request):
        sock = self.connect()
        sock.sendall(lib.pack(term.REQUEST, json.dumps(request).encode()))
        kind, payload = next(self.messages(sock))
        return kind, json.loads(payload)

    def messages(self, sock):
        reader = lib.Reader(1 << 20)
        while True:
            data = sock.recv(16384)
            if not data:
                return
            yield from reader.feed(data)

    def read_until(self, stream, text):
        seen, limit = b'', time.monotonic() + 15
        for kind, payload in stream:
            if kind == term.DATA:
                seen += payload
            if text in seen:
                return
            self.assertLess(time.monotonic(), limit, seen)
        self.fail(seen)

    def test_create_type_leave_and_come_back(self):
        self.assertEqual(self.ask(t='list')[1], {'sessions': []})
        self.assertEqual(self.ask(t='new')[1], {'created': 'celular-1'})
        self.assertEqual(self.ask(t='new', name='build')[1], {'created': 'build'})
        self.assertEqual(self.ask(t='new', name='build')[0], term.ERROR)
        self.assertEqual(self.ask(t='new', name='a b;c')[0], term.ERROR)

        sock = self.connect()
        stream = self.messages(sock)
        sock.sendall(lib.pack(term.REQUEST, b'{"t": "attach", "name": "build", "cols": 60, "rows": 20}'))
        sock.sendall(lib.pack(term.DATA, b'echo ola-$((40+2))\r'))
        self.read_until(stream, b'ola-42')
        self.assertEqual(json.loads(self.server.stdout.readline()), {'event': 'client', 'name': 'Galaxy'})
        sock.sendall(lib.pack(term.REQUEST, b'{"t": "resize", "cols": 50, "rows": 18}'))
        time.sleep(0.3)
        sock.sendall(lib.pack(term.DATA, b'stty size\r'))
        self.read_until(stream, b'17 50')           # uma linha é a barra do tmux
        sock.close()
        self.assertEqual(json.loads(self.server.stdout.readline()), {'event': 'gone'})

        # a sessão continua depois que o celular sai
        names = [s['name'] for s in self.ask(t='list')[1]['sessions']]
        self.assertEqual(names, ['build', 'celular-1'])
        self.assertEqual([s['name'] for s in self.ask(t='kill', name='build')[1]['sessions']], ['celular-1'])
        self.assertEqual(self.ask(t='attach', name='build')[0], term.ERROR)

    def test_only_the_paired_phone_gets_in(self):
        with self.assertRaises(OSError):
            sock = self.connect(self.other)
            sock.sendall(lib.pack(term.REQUEST, b'{"t": "list"}'))
            if not sock.recv(1):
                raise ConnectionError


if __name__ == '__main__':
    unittest.main()
