"""Celular como controle de jogo: o estado que ele manda vira eventos de um controle de Xbox 360."""
import json
import math

PORT = 1762                     # ao lado do Terminal (1763) e da Tela do PC (1764)
STATE, HELLO, ERROR = b'I', b'C', b'E'
# a ordem dos bits no campo «b»; o app usa a mesma (GamepadActivity.kt)
BUTTONS = ('a', 'b', 'x', 'y', 'lb', 'rb', 'back', 'start', 'guide', 'l3', 'r3', 'up', 'down', 'left', 'right')
# códigos evdev, como o driver xpad os publica
KEYS = {'a': 0x130, 'b': 0x131, 'x': 0x133, 'y': 0x134, 'lb': 0x136, 'rb': 0x137,
        'back': 0x13a, 'start': 0x13b, 'guide': 0x13c, 'l3': 0x13d, 'r3': 0x13e}
EV_KEY, EV_ABS = 1, 3
ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_RY, ABS_RZ, ABS_HAT0X, ABS_HAT0Y = 0, 1, 2, 3, 4, 5, 16, 17
STICKS = {'lx': ABS_X, 'ly': ABS_Y, 'rx': ABS_RX, 'ry': ABS_RY}
TRIGGERS = {'lt': ABS_Z, 'rt': ABS_RZ}
# (mínimo, máximo, folga, zona morta) de cada eixo
AXES = {**{code: (-32768, 32767, 16, 128) for code in STICKS.values()},
        **{code: (0, 255, 0, 0) for code in TRIGGERS.values()},
        ABS_HAT0X: (-1, 1, 0, 0), ABS_HAT0Y: (-1, 1, 0, 0)}
DEVICE = {'name': 'Eltob Link Controle', 'vendor': 0x045e, 'product': 0x028e, 'version': 0x0110, 'bustype': 0x03}


def neutral():
    """{(tipo, código): valor} com tudo solto."""
    return {**{(EV_KEY, code): 0 for code in KEYS.values()}, **{(EV_ABS, code): 0 for code in AXES}}


def _axis(data, key, low):
    value = data.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'valor inválido: {key}')
    return max(low, min(1.0, float(value)))


def state(payload):
    """O estado inteiro do controle que o celular mandou, já conferido."""
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError('estado inválido')
    mask = data.get('b', 0)
    if isinstance(mask, bool) or not isinstance(mask, int):
        raise ValueError('botões inválidos')
    down = {name for bit, name in enumerate(BUTTONS) if mask >> bit & 1}
    out = {(EV_KEY, code): int(name in down) for name, code in KEYS.items()}
    for key, code in STICKS.items():
        out[EV_ABS, code] = round(_axis(data, key, -1.0) * 32767)
    for key, code in TRIGGERS.items():
        out[EV_ABS, code] = round(_axis(data, key, 0.0) * 255)
    out[EV_ABS, ABS_HAT0X] = ('right' in down) - ('left' in down)
    out[EV_ABS, ABS_HAT0Y] = ('down' in down) - ('up' in down)      # para baixo é positivo
    return out


def summary(state):
    """O que a janela mostra no teste dos botões: nomes apertados e o analógico esquerdo."""
    down = [name for name, code in KEYS.items() if state[EV_KEY, code]]
    down += [name for name, code in TRIGGERS.items() if state[EV_ABS, {'lt': ABS_Z, 'rt': ABS_RZ}[name]] > 0]
    return {'down': sorted(down), 'x': round(state[EV_ABS, ABS_X] / 32767, 2), 'y': round(state[EV_ABS, ABS_Y] / 32767, 2)}


def changes(before, after):
    """[(tipo, código, valor)] do que mudou de um estado para o outro."""
    return [(*key, value) for key, value in after.items() if before[key] != value]
