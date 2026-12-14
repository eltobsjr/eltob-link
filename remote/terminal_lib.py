"""Terminal no celular: as sessões do tmux e a validação dos pedidos (sem rede)."""
import json
import os
import re
import shutil
import subprocess
import time

PORT = 1763                     # ao lado da Tela do PC, na faixa que o firewall já libera
DATA, REQUEST, REPLY, ERROR = b'D', b'I', b'C', b'E'
NAME = re.compile(r'[A-Za-z0-9_-]{1,32}')
SHELLS = {'bash', 'zsh', 'fish', 'sh', 'dash', 'ksh', 'tcsh'}
FIELDS = ('#{session_name}', '#{pane_current_command}', '#{session_activity}', '#{session_attached}',
          '#{pane_current_path}')   # nome não pode ter «:»; o caminho pode, por isso vai no fim


def tmux(*args):
    """O comando do tmux; `LINK_TMUX_SOCKET` isola os testes das sessões de verdade."""
    socket = os.environ.get('LINK_TMUX_SOCKET')
    return ['tmux', '-u', *(('-S', socket, '-f', '/dev/null') if socket else ()), *args]


def run(*args):
    return subprocess.run(tmux(*args), capture_output=True, text=True, timeout=10,
                          stdin=subprocess.DEVNULL)


def parse_sessions(text, now, home):
    sessions = []
    for line in text.splitlines():
        parts = line.split(':', len(FIELDS) - 1)
        if len(parts) != len(FIELDS):
            continue
        name, command, activity, attached, path = parts
        if path == home or path.startswith(home + os.sep):
            path = '~' + path[len(home):]
        sessions.append({'name': name, 'command': command, 'path': path,
                         'running': command not in SHELLS,
                         'idle': max(0, int(now - int(activity or now))),
                         'attached': int(attached or 0) > 0})
    return sorted(sessions, key=lambda s: s['name'].lower())


def sessions():
    out = run('list-sessions', '-F', ':'.join(FIELDS))
    # sem servidor do tmux não há sessão: não é erro
    return parse_sessions(out.stdout, time.time(), os.path.expanduser('~')) if out.returncode == 0 else []


def free_name(taken):
    number = 1
    while f'celular-{number}' in taken:
        number += 1
    return f'celular-{number}'


def create(name=''):
    """Abre uma sessão nova na pasta pessoal e devolve o nome."""
    taken = {s['name'] for s in sessions()}
    name = name or free_name(taken)
    if not NAME.fullmatch(name):
        raise ValueError('Use só letras, números, hífen e sublinhado')
    if name in taken:
        raise ValueError('Já existe uma sessão com esse nome')
    command = tmux('new-session', '-d', '-s', name, '-c', os.path.expanduser('~'))
    # o primeiro comando cria o servidor do tmux: em um escopo próprio, ele não morre junto com o serviço
    if not taken and not os.environ.get('LINK_TMUX_SOCKET') and shutil.which('systemd-run'):
        command = ['systemd-run', '--user', '--scope', '--quiet', '--collect', *command]
    out = subprocess.run(command, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    if out.returncode:
        raise ValueError(out.stderr.strip() or 'O tmux não abriu a sessão')
    # rolagem pelo toque; só nas sessões criadas pelo celular, as do PC ficam como estão
    run('set-option', '-t', f'={name}:', 'mouse', 'on')
    return name


def existing(name):
    if name not in {s['name'] for s in sessions()}:
        raise ValueError('Essa sessão não existe mais')
    return name


def kill(name):
    run('kill-session', '-t', f'={existing(name)}')


def request(payload):
    """O JSON do celular, já conferido."""
    data = json.loads(payload)
    if not isinstance(data, dict) or data.get('t') not in ('list', 'new', 'kill', 'attach', 'resize'):
        raise ValueError('pedido desconhecido')
    if not isinstance(data.get('name', ''), str):
        raise ValueError('nome inválido')
    return data


def size(data):
    """(colunas, linhas) pedidas pelo celular, dentro do razoável."""
    out = []
    for key, default in (('cols', 80), ('rows', 24)):
        value = data.get(key, default)
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f'valor inválido: {key}')
        out.append(max(2, min(500, value)))
    return tuple(out)
