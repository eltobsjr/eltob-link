"""Caixa de som: o que não depende de rede nem do PipeWire (protocolo, fila, Opus, senha do Bluetooth)."""
import ctypes
import hashlib
import hmac
import json
import os
import secrets
import tempfile
from pathlib import Path

PORT = 1761                     # ao lado do Controle de jogo (1762), na faixa que o firewall já libera
UUID = '6f1c0b52-6a0f-4f0e-9a57-5d1e6c2b1761'     # o serviço no Bluetooth; o app usa o mesmo
CHANNEL = 22                    # canal RFCOMM
RATE, FRAME = 48000, 4          # 48 kHz estéreo de 16 bits: 4 bytes por quadro
HELLO, PING, STATS, BYE = b'H', b'P', b'S', b'B'             # celular → PC
CONFIG, PCM, OPUS, ERROR = b'C', b'A', b'O', b'E'            # PC → celular (o PING volta igual)
BLOCK = 240 * FRAME             # 5 ms: o menor pedaço que vale uma mensagem
OPUS_FRAMES = 480               # 10 ms
LINKS = {'usb': 'USB', 'wifi': 'Wi-Fi', 'bluetooth': 'Bluetooth'}


class Backlog:
    """O som que espera a rede. Passou do limite, o mais velho cai: atraso não se acumula."""

    def __init__(self, limit_ms):
        self.limit = RATE * FRAME * limit_ms // 1000
        self.buffer, self.dropped = bytearray(), 0

    def put(self, data):
        self.buffer += data
        extra = len(self.buffer) - self.limit
        if extra > 0:
            extra += -extra % FRAME          # quadros inteiros: senão os canais trocam de lado
            del self.buffer[:extra]
            self.dropped += extra // FRAME

    def take(self, size=None):
        """Tudo o que houver em quadros inteiros, ou exatamente `size` bytes; b'' se não der."""
        ready = len(self.buffer) // FRAME * FRAME
        count = size or ready
        if ready < max(count, BLOCK if size is None else 0):
            return b''
        out = bytes(self.buffer[:count])
        del self.buffer[:count]
        return out


class Opus:
    """O codificador da libopus, direto: no Bluetooth o PCM não cabe. Modo de baixo atraso."""
    LOW_DELAY, SET_BITRATE = 2051, 4002

    def __init__(self, bitrate=160_000):
        self.lib = ctypes.CDLL('libopus.so.0')
        self.lib.opus_encoder_create.restype = ctypes.c_void_p
        self.lib.opus_encoder_create.argtypes = [ctypes.c_int32, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        self.lib.opus_encode.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_int32]
        self.lib.opus_encode.restype = ctypes.c_int32
        self.lib.opus_encoder_destroy.argtypes = [ctypes.c_void_p]
        # variádica: só os dois primeiros têm tipo fixo
        self.lib.opus_encoder_ctl.argtypes = [ctypes.c_void_p, ctypes.c_int]
        error = ctypes.c_int()
        self.state = self.lib.opus_encoder_create(RATE, 2, self.LOW_DELAY, ctypes.byref(error))
        if error.value or not self.state:
            raise OSError('a libopus não iniciou')
        self.lib.opus_encoder_ctl(self.state, self.SET_BITRATE, ctypes.c_int32(bitrate))
        self.out = ctypes.create_string_buffer(1500)

    def encode(self, pcm):
        size = self.lib.opus_encode(self.state, pcm, OPUS_FRAMES, self.out, len(self.out))
        if size < 0:
            raise OSError(f'opus: erro {size}')
        return self.out.raw[:size]

    def close(self):
        if self.state:
            self.lib.opus_encoder_destroy(self.state)
            self.state = None


class Tokens:
    """A senha que cada celular pareado recebe pela conexão TLS e mostra ao chegar por Bluetooth.

    Fica presa ao certificado: desparear no KDE Connect fecha também esta porta.
    """

    def __init__(self, path=None):
        base = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
        self.path = Path(path or base / 'eltob-link' / 'speaker.json')

    def _load(self):
        try:
            data = json.loads(self.path.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def give(self, der):
        key, data = hashlib.sha256(der).hexdigest(), self._load()
        if key not in data:
            data[key] = secrets.token_hex(32)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent)      # nasce 0600
            with os.fdopen(fd, 'w') as f:
                json.dump(data, f)
            os.replace(tmp, self.path)
        return data[key]

    def owner(self, token, devices):
        """O nome do celular dono da senha, se ele ainda está pareado; senão None."""
        if not isinstance(token, str) or not token:
            return None
        data, found = self._load(), None
        for der, name in devices.items():
            mine = data.get(hashlib.sha256(der).hexdigest())
            if isinstance(mine, str) and hmac.compare_digest(mine.encode(), token.encode()):
                found = name
        return found


def hello(payload):
    """O pedido do celular: {'want': 'play' | 'cast' | 'uncast', 'link', 'token'}."""
    data = json.loads(payload)
    if not isinstance(data, dict) or data.get('want') not in ('play', 'cast', 'uncast'):
        raise ValueError('pedido inválido')
    return {'want': data['want'], 'link': data.get('link') if data.get('link') in LINKS else 'wifi',
            'token': data.get('token')}


def delay(payload):
    """O atraso que o celular mediu, em ms, ou None."""
    data = json.loads(payload)
    value = data.get('ms') if isinstance(data, dict) else None
    return value if type(value) is int and 0 <= value <= 5000 else None

