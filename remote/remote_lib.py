"""Tela do PC no celular: o que não depende de GNOME nem de GStreamer (protocolo, confiança, entrada)."""
import json
import math
import os
import re
import ssl
import struct
import unicodedata
from pathlib import Path

PORT = 1764                     # dentro da faixa do KDE Connect, já liberada no firewall dele
CONFIG, VIDEO, AUDIO, ERROR = b'C', b'V', b'A', b'E'
INPUT = b'I'
MAX_INPUT = 64 * 1024           # o celular só manda eventos curtos
BUTTONS = {'left': 0x110, 'right': 0x111, 'middle': 0x112}   # códigos evdev
SPECIAL_KEYS = {'enter': 0xff0d, 'backspace': 0xff08, 'tab': 0xff09, 'escape': 0xff1b, 'delete': 0xffff,
                'left': 0xff51, 'up': 0xff52, 'right': 0xff53, 'down': 0xff54, 'home': 0xff50, 'end': 0xff57,
                'super': 0xffeb, 'ctrl': 0xffe3, 'alt': 0xffe9, 'shift': 0xffe1}


def pack(kind, payload):
    return kind + struct.pack('>I', len(payload)) + payload


class Reader:
    """Junta os pedaços que chegam e devolve as mensagens inteiras."""

    def __init__(self, limit=MAX_INPUT):
        self.buffer, self.limit = bytearray(), limit

    def feed(self, data):
        self.buffer += data
        while len(self.buffer) >= 5:
            size = struct.unpack_from('>I', self.buffer, 1)[0]
            if size > self.limit:
                raise ValueError('mensagem grande demais')
            if len(self.buffer) < 5 + size:
                return
            kind, payload = bytes(self.buffer[:1]), bytes(self.buffer[5:5 + size])
            del self.buffer[:5 + size]
            yield kind, payload


class Bitrate:
    """Quanto do bitrate máximo usar, conforme o quanto os quadros esperam para sair.

    Fila crescendo é rede (ou celular) que não acompanha: desce depressa. Com folga, sobe devagar.
    """
    FLOOR, SLOW, QUICK, CALM = 0.15, 0.15, 0.05, 3

    def __init__(self):
        self.factor, self.worst, self.dropped, self.calm = 1.0, 0.0, False, 0

    def waited(self, seconds):
        self.worst = max(self.worst, seconds)

    def drop(self):
        self.dropped = True

    def update(self):
        """Chamado a cada segundo; devolve a fração nova, de FLOOR a 1."""
        if self.dropped or self.worst > self.SLOW:
            self.factor, self.calm = max(self.FLOOR, self.factor * 0.7), 0
        elif self.worst < self.QUICK:
            self.calm += 1
            if self.calm >= self.CALM:
                self.factor, self.calm = min(1.0, self.factor * 1.15), 0
        else:
            self.calm = 0
        self.worst, self.dropped = 0.0, False
        return self.factor


def config_dir():
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'kdeconnect'


def paired_devices(folder=None):
    """{certificado em DER: nome} dos celulares pareados no KDE Connect."""
    folder = Path(folder or config_dir())
    try:
        text = (folder / 'trusted_devices').read_text()
    except OSError:
        return {}
    devices = {}
    for block in re.split(r'(?m)^\[', text):
        cert = re.search(r'(?m)^certificate="?(.*?)"?$', block)
        if not cert:
            continue
        name = re.search(r'(?m)^name="?(.*?)"?$', block)
        try:
            der = ssl.PEM_cert_to_DER_cert(cert.group(1).replace('\\n', '\n').strip())
        except ValueError:
            continue
        devices[der] = name.group(1) if name else 'Celular'
    return devices


def tls_context(folder=None):
    """TLS com o mesmo certificado do KDE Connect; só entra quem já está pareado.

    Devolve (contexto, {DER: nome}). Lido a cada conexão: desparear vale na hora.
    """
    folder = Path(folder or config_dir())
    devices = paired_devices(folder)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(folder / 'certificate.pem', folder / 'privateKey.pem')
    context.verify_mode = ssl.CERT_REQUIRED
    for der in devices:
        context.load_verify_locations(cadata=der)
    return context, devices


def video_size(width, height, max_width):
    """Reduz para caber em max_width, mantendo a proporção; o codificador quer lados pares."""
    scale = min(1.0, max_width / width)
    return int(width * scale) // 2 * 2, int(height * scale) // 2 * 2


def virtual_size(width, height, max_side=1440):
    """O tamanho do monitor virtual, na proporção do celular. Lados pares, entre 480 e max_side."""
    for value in (width, height):
        if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= 10000:
            raise ValueError('tamanho de tela inválido')
    scale = min(1.0, max_side / max(width, height))
    return tuple(max(480, round(v * scale)) // 2 * 2 for v in (width, height))


def bounding_box(monitors):
    """O retângulo (x, y, largura, altura), em coordenadas do desktop, que cobre todas as telas."""
    left = min(m['x'] for m in monitors)
    top = min(m['y'] for m in monitors)
    return (left, top, max(m['x'] + m['w'] for m in monitors) - left,
            max(m['y'] + m['h'] for m in monitors) - top)


# o que sobra depois da marca em «LG Electronics 23"»
COMPANY = re.compile(r'\s+(Electronics|Electric|Technologies|Technology|Computer|Corporation|Corp\.?|Company|Co\.,?|Ltd\.?|Inc\.?)(?=\s|$)')


def labels(monitors):
    """Nomes curtos para o celular, a partir do que o GNOME informa: «Notebook», «LG 23"»."""
    out = []
    for m in monitors:
        if m.get('builtin'):
            out.append('Notebook')
        else:
            out.append(COMPANY.sub('', m.get('title') or '').strip() or m['name'])
    for text in {t for t in out if out.count(t) > 1}:        # iguais ganham número
        for number, index in enumerate((i for i, t in enumerate(out) if t == text), 1):
            out[index] = f'{text} {number}'
    return out


def keysym(char):
    if char in '\r\n':
        return SPECIAL_KEYS['enter']
    if char == '\t':
        return SPECIAL_KEYS['tab']
    code = ord(char)
    if 0x20 <= code <= 0x7e or 0xa0 <= code <= 0xff:
        return code
    return 0x01000000 + code if code >= 0x100 else None


# acento combinante -> tecla morta: o Mutter só digita o que existe no layout
DEAD_KEYS = {'\u0300': 0xfe50, '\u0301': 0xfe51, '\u0302': 0xfe52, '\u0303': 0xfe53, '\u0308': 0xfe57}


def keysyms(text):
    """Teclas para digitar o texto; «é» vira tecla morta + «e» (ABNT2 e internacional)."""
    for char in text:
        parts = unicodedata.normalize('NFD', char)
        if len(parts) == 2 and parts[1] in DEAD_KEYS:       # o cedilha tem tecla própria
            yield DEAD_KEYS[parts[1]]
            char = parts[0]
        sym = keysym(char)
        if sym is not None:
            yield sym


def _number(event, key, limit):
    value = event.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'valor inválido: {key}')
    return max(-limit, min(limit, float(value)))


def actions(payload, width, height):
    """Um evento do celular vira chamadas ao Mutter: [(método, assinatura, argumentos)].

    A assinatura com "{stream}" pede o caminho do fluxo como primeiro argumento.
    """
    event = json.loads(payload)
    if not isinstance(event, dict):
        raise ValueError('evento inválido')
    kind = event.get('t')
    if kind == 'move':
        x, y = (max(0.0, min(1.0, _number(event, k, 1))) for k in ('x', 'y'))
        return [('NotifyPointerMotionAbsolute', '({stream}dd)', (x * (width - 1), y * (height - 1)))]
    if kind == 'rel':
        return [('NotifyPointerMotionRelative', '(dd)', (_number(event, 'dx', 2000), _number(event, 'dy', 2000)))]
    if kind == 'button':
        button = BUTTONS.get(event.get('b'))
        if button is None:
            raise ValueError('botão desconhecido')
        return [('NotifyPointerButton', '(ib)', (button, bool(event.get('down'))))]
    if kind == 'scroll':
        dx, dy = _number(event, 'dx', 500), _number(event, 'dy', 500)
        return [('NotifyPointerAxis', '(ddu)', (dx, dy, 0))]
    if kind == 'key':
        name = event.get('k')
        if not isinstance(name, str):
            raise ValueError('tecla desconhecida')
        sym = SPECIAL_KEYS.get(name) or (keysym(name) if len(name) == 1 else None)
        if sym is None:
            raise ValueError('tecla desconhecida')
        down = event.get('down')
        states = (True, False) if down is None else (bool(down),)
        return [('NotifyKeyboardKeysym', '(ub)', (sym, state)) for state in states]
    if kind == 'text':
        text = event.get('s')
        if not isinstance(text, str) or len(text) > 2000:
            raise ValueError('texto inválido')
        return [('NotifyKeyboardKeysym', '(ub)', (s, state)) for s in keysyms(text) for state in (True, False)]
    raise ValueError('evento desconhecido')
