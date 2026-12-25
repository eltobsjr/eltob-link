"""Textos da janela a partir do estado do serviço. Sem GTK: testável."""
import time
from urllib.parse import unquote

# o menu: (grupo, [(página, rótulo, ícone)])
NAV = [
    ('Celular no PC', [('inicio', 'Início', 'go-home-symbolic'), ('mensagens', 'Mensagens', 'mail-unread-symbolic'),
                       ('avisos', 'Notificações', 'preferences-system-notifications-symbolic'),
                       ('chamadas', 'Chamadas', 'call-start-symbolic'), ('fotos', 'Fotos', 'image-x-generic-symbolic'),
                       ('arquivos', 'Arquivos', 'folder-symbolic'), ('apps', 'Apps', 'view-app-grid-symbolic'),
                       ('tela', 'Tela do celular', 'phone-symbolic'), ('controles', 'Controles', 'multimedia-equalizer-symbolic')]),
    ('PC no celular', [('segunda', 'Tela e 2ª tela', 'video-display-symbolic'),
                       ('jogo', 'Controle de jogo', 'input-gaming-symbolic'),
                       ('terminal', 'Terminal', 'utilities-terminal-symbolic'),
                       ('som', 'Caixa de som', 'audio-speakers-symbolic')]),
]
# os nomes das abas do pop-up e os antigos continuam valendo: (página, parte dela)
ALIASES = {'ligar': ('chamadas', ''), 'sms': ('mensagens', ''), 'conversas': ('mensagens', ''),
           'celular': ('tela', ''), 'pc': ('segunda', '')}
# terminal do sistema -> como pedir que ele rode um comando
TERMINALS = (('ptyxis', ['--new-window', '--']), ('gnome-terminal', ['--']), ('kgx', ['--']), ('konsole', ['-e']),
             ('xterm', ['-e']))


def route(name):
    """(seção, parte) para um nome de página, novo ou antigo."""
    return ALIASES.get(name, (name, ''))


def terminal_command(command, which):
    """O comando que abre `command` numa janela de terminal; None se não houver terminal conhecido."""
    for program, flags in TERMINALS:
        if which(program):
            return [program, *flags, *command]
    return None


def greeting(hour):
    return 'Bom dia' if 5 <= hour < 12 else 'Boa tarde' if 12 <= hour < 18 else 'Boa noite'


HELP_ADB = 'Precisa da Depuração por Wi-Fi: faça o pareamento do canal «Tela e chamadas».'
BADGES = {'connected': ('Conectado', 'ok'), 'no_adb': ('Sem adb', 'warn'), 'offline': ('Offline', 'crit'),
          'no_daemon': ('Erro', 'crit'), 'unknown': ('Erro', 'crit')}


LINKS = {'usb': 'USB', 'wifi': 'Wi-Fi', 'bluetooth': 'Bluetooth'}


def sound_detail(data):
    """«Wi-Fi · atraso de 38 ms», com o que o celular já mediu."""
    ms = (data or {}).get('ms')
    return ' · '.join(filter(None, [LINKS.get((data or {}).get('link')), f'atraso de {ms} ms' if ms is not None else '']))


def status(state):
    return (state or {}).get('status', 'unknown')


def device_name(state):
    return ((state or {}).get('device') or {}).get('name') or 'Celular'


def subtitle(state):
    kind = status(state)
    if kind in ('connected', 'no_adb'):
        return 'Carregando' if state['device'].get('charging') else 'Na mesma rede'
    if kind == 'offline':
        seen = (state.get('last_seen') or {}).get('at')
        return f'Visto por último às {time.strftime("%H:%M", time.localtime(seen))}' if seen else 'Fora de alcance'
    return {'no_device': 'Nenhum celular pareado', 'no_daemon': 'Eltob Link parado'}.get(kind, 'Serviço parado')


def adb_status(state):
    """(texto, classe) do canal opcional, para o cartão «Este celular»."""
    return {'online': ('Conectada', 'ok'), 'offline': ('Fora de alcance', 'warn'), 'never': ('Não pareada', ''),
            'unknown': ('Pareada', '')}.get((state or {}).get('adb'), ('Sem resposta', 'warn'))


def signal(state):
    dev = (state or {}).get('device') or {}
    if dev.get('signal') is None:
        return '—', ''
    return str(dev['signal']), ' · '.join(filter(None, ['de 4', dev.get('network_type')]))


def file_name(url):
    """O nome de um arquivo recebido, a partir do endereço file://."""
    return unquote(url.rstrip('/').rsplit('/', 1)[-1]) or url


def pin(key):
    """A chave de verificação em grupos de quatro, como o celular mostra."""
    return ' '.join(key[i:i + 4] for i in range(0, len(key), 4))


def when(at, now=None):
    """Hora para hoje, dia/mês para o resto; vazio sem data."""
    if not at:
        return ''
    stamp, today = time.localtime(at), time.localtime(now)
    same = (stamp.tm_year, stamp.tm_yday) == (today.tm_year, today.tm_yday)
    return time.strftime('%H:%M' if same else '%d/%m', stamp)


def matches(query, *fields):
    query = query.strip().casefold()
    return not query or any(query in (f or '').casefold() for f in fields)


def call_text(call):
    seconds = call.get('duration') or 0
    length = f'{seconds // 60}:{seconds % 60:02d}' if seconds else ''
    return ' · '.join(filter(None, [(call.get('kind') or '').capitalize(), length]))


def adb_ready(state):
    return (state or {}).get('adb') not in (None, 'never')
