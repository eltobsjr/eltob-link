#!/usr/bin/env python3
"""Laboratório do atraso da Caixa de som: o servidor de verdade numa rede ruim de mentira.

  tests/lab/som.py PASTA [segundos] [semente]

Cada cenário roda ao mesmo tempo, num espaço de rede só dele (`unshare`, sem sudo e sem tocar na rede do PC),
com perda, variação e paradas do `tc netem`. No lugar do pw-record, uma fonte numera cada quadro; quem recebe
anota quando ele chegou. Sai um arquivo por cenário em PASTA, que o DriftLab.kt toca na fila do app:

  cd android && ELTOB_LAB=PASTA ./gradlew testDebugUnitTest --tests '*DriftLab*' -i

Não mede o ar (Wi-Fi de verdade), a saída do Android nem o ouvido.
"""
import json
import os
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'remote'), str(ROOT / 'tests')]
import remote_lib as lib  # noqa: E402
import speaker_lib as sound  # noqa: E402

BASE = 'delay 2ms 1ms distribution normal'
# nome: (netem, segundos em que a rede falha, duração da falha em ms); «apagoes» perde tudo, os outros só atrasam
SCENES = {
    'calma': (BASE, [], 0),
    'pico-raro': (BASE, [10], 60),
    'picos-espacados': (BASE, range(5, 600, 12), 60),
    'picos-seguidos': (BASE, range(5, 600, 2), 40),
    'perda-1': (f'{BASE} loss 1%', [], 0),
    'perda-3': (f'{BASE} loss 3%', [], 0),
    'apagoes': (BASE, range(5, 600, 5), 30),
}
SOURCE = '''
import os, struct, sys, time
start = time.monotonic()
open(os.environ['LAB_START'], 'w').write(repr(start))
frame = 0
while True:
    frame += 128
    time.sleep(max(0, start + frame / 48000 - time.monotonic()))
    os.write(1, struct.pack('<128I', *range(frame - 128, frame)))
'''


def tc(action, netem):
    # com `rate`, o netem não troca a ordem dos pacotes: o Wi-Fi também entrega em ordem
    subprocess.run(['tc', 'qdisc', action, 'dev', 'lo', 'root', 'netem', 'limit', '10000', *netem.split(),
                    'rate', '100mbit', 'seed', os.environ.get('LAB_SEED', '7')], check=True)


def certificate(folder, name):
    cert, key = folder / f'{name}.pem', folder / f'{name}.key'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', cert,
                    '-days', '2', '-subj', f'/CN={name}'], check=True, capture_output=True)
    return cert, key


def stalls(name, start):
    netem, moments, length = SCENES[name]
    for moment in moments:
        time.sleep(max(0, start + moment - time.monotonic()))
        tc('change', f'{BASE} loss 100%' if name == 'apagoes' else f'delay {length}ms')
        time.sleep(length / 1000 if name == 'apagoes' else 0.01)
        tc('change', netem)


def scene(name, folder, seconds):
    """Dentro do espaço de rede: sobe o servidor, conecta como o app e anota as chegadas."""
    netem = SCENES[name][0]
    subprocess.run(['ip', 'link', 'set', 'lo', 'mtu', '1500', 'up'], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        config = tmp / 'kdeconnect'
        config.mkdir()
        server_cert, key = certificate(config, 'certificate')
        key.rename(config / 'privateKey.pem')
        phone = certificate(tmp, 'phone')
        pem = phone[0].read_text().replace('\n', '\\n')
        (config / 'trusted_devices').write_text(f'[abc]\ncertificate="{pem}"\nname=Laboratorio\n')
        (tmp / 'fonte.py').write_text(SOURCE)
        env = {**os.environ, 'XDG_CONFIG_HOME': str(tmp), 'LINK_SPEAKER_PORT': '0', 'LAB_START': str(tmp / 'start'),
               'LINK_SPEAKER_SOURCE': f'exec {sys.executable} {tmp}/fonte.py'}
        server = subprocess.Popen([sys.executable, str(ROOT / 'remote/link-speaker')], env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            port = json.loads(server.stdout.readline())['port']
            tc('add', netem)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.load_verify_locations(server_cert)
            context.load_cert_chain(*phone)
            plain = socket.create_connection(('127.0.0.1', port), timeout=10)
            plain.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with context.wrap_socket(plain) as sock:
                sock.sendall(lib.pack(sound.HELLO, b'{"want":"play","link":"wifi"}'))
                threading.Thread(target=stalls, args=(name, time.monotonic()), daemon=True).start()
                record(sock, folder / f'{name}.txt', seconds, tmp / 'start')
        finally:
            server.stdin.close()
            server.wait(10)


def record(sock, path, seconds, start):
    """Cada linha: chegada, quadro inicial e número de quadros, tudo em quadros de 48 kHz desde o começo da fonte."""
    reader, rows, end, ping = lib.Reader(1 << 20), [], time.monotonic() + seconds, 0
    while (now := time.monotonic()) < end:
        if now - ping > 1:
            sock.sendall(lib.pack(sound.PING, b'12345678'))
            ping = now
        for kind, payload in reader.feed(sock.recv(65536)):
            if kind == sound.PCM:
                rows.append((time.monotonic(), struct.unpack_from('<I', payload)[0], len(payload) // sound.FRAME))
    zero = float(start.read_text())
    path.write_text(''.join(f'{round((at - zero) * sound.RATE)} {first} {count}\n' for at, first, count in rows))


def summary(path):
    rows = [tuple(map(int, line.split())) for line in path.read_text().splitlines()]
    late = sorted((at - first - count) / 48 for at, first, count in rows)
    lost = sum(max(0, b[1] - a[1] - a[2]) for a, b in zip(rows, rows[1:]))
    return (f'{path.stem:16} chegada: mediana {late[len(late) // 2]:5.1f}  p99 {late[len(late) * 99 // 100]:5.1f}  '
            f'pior {late[-1]:6.1f} ms   descartado no PC {lost / 48:5.0f} ms')


def main():
    if sys.argv[1] == '--cena':
        return scene(sys.argv[2], Path(sys.argv[3]), float(sys.argv[4]))
    folder, seconds = Path(sys.argv[1]).resolve(), sys.argv[2] if len(sys.argv) > 2 else '60'
    folder.mkdir(parents=True, exist_ok=True)
    os.environ['LAB_SEED'] = sys.argv[3] if len(sys.argv) > 3 else '7'
    running = [subprocess.Popen(['unshare', '-Urn', sys.executable, __file__, '--cena', name, str(folder), seconds])
               for name in SCENES]
    failed = [p.args[-3] for p in running if p.wait()]
    for name in SCENES:
        if name not in failed:
            print(summary(folder / f'{name}.txt'))
    return f'falhou: {failed}' if failed else 0


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    sys.exit(main())
