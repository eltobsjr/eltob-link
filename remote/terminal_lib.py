"""Terminal no celular: as sessões do tmux e a validação dos pedidos (sem rede)."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

PORT = 1763                     # ao lado da Tela do PC, na faixa que o firewall já libera
DATA, REQUEST, REPLY, ERROR = b'D', b'I', b'C', b'E'
NAME = re.compile(r'[A-Za-z0-9_-]{1,32}')
SHELLS = {'bash', 'zsh', 'fish', 'sh', 'dash', 'ksh', 'tcsh'}
FIELDS = ('#{session_name}', '#{pane_current_command}', '#{session_activity}', '#{session_attached}',
          '#{pane_current_path}')   # nome não pode ter «:»; o caminho pode, por isso vai no fim
RC_FILES = ('.zshrc', '.bashrc')
BEGIN, END = '# >>> eltob-link: terminal no celular >>>', '# <<< eltob-link <<<'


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


def free_name(taken, prefix='celular'):
    number = 1
    while f'{prefix}-{number}' in taken:
        number += 1
    return f'{prefix}-{number}'


def create(name='', folder='', prefix='celular', options=(), program=''):
    """Abre uma sessão nova (na pasta pessoal, se não vier outra) e devolve o nome.

    `options` são comandos do tmux que precisam valer antes de a sessão nascer.
    """
    taken = {s['name'] for s in sessions()}
    name = name or free_name(taken, prefix)
    if not NAME.fullmatch(name):
        raise ValueError('Use só letras, números, hífen e sublinhado')
    if name in taken:
        raise ValueError('Já existe uma sessão com esse nome')
    command = tmux(*options, 'new-session', '-d', '-s', name, '-c', folder or os.path.expanduser('~'),
                   *((program, '-l') if program else ()))
    # o primeiro comando cria o servidor do tmux: em um escopo próprio, ele não morre junto com o serviço
    if not taken and not os.environ.get('LINK_TMUX_SOCKET') and shutil.which('systemd-run'):
        command = ['systemd-run', '--user', '--scope', '--quiet', '--collect', *command]
    out = subprocess.run(command, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    if out.returncode:
        raise ValueError(out.stderr.strip() or 'O tmux não abriu a sessão')
    # rolagem pelo toque e pela roda; só nas sessões criadas pelo Eltob Link
    run('set-option', '-t', f'={name}:', 'mouse', 'on')
    return name


def existing(name):
    if name not in {s['name'] for s in sessions()}:
        raise ValueError('Essa sessão não existe mais')
    return name


def kill(name):
    run('kill-session', '-t', f'={existing(name)}')


def rc_files():
    home = Path.home()
    found = [home / name for name in RC_FILES if (home / name).is_file()]
    return found or [home / ('.bashrc' if os.environ.get('SHELL', '').endswith('bash') else '.zshrc')]


def shell_block():
    """O trecho do .zshrc/.bashrc que faz o terminal abrir dentro do tmux.

    Só em shell interativo com terminal de verdade: scripts, SSH e o console ficam de fora. Se o
    `link-shell` falhar, o shell segue normal.
    """
    program = Path(__file__).resolve().with_name('link-shell')
    return (f'{BEGIN}\n'
            'if [[ $- == *i* ]] && [ -t 0 ] && [ -t 1 ] && [ -z "$TMUX$SSH_CONNECTION" ] \\\n'
            f'    && [ "$TERM" != linux ] && [ "$TERM" != dumb ] && [ -x "{program}" ]; then\n'
            f'  "{program}" && exit\n'
            'fi\n'
            f'{END}\n')


def hooked():
    """«Todos os terminais» está ligado."""
    return any(path.is_file() and BEGIN in path.read_text(errors='replace') for path in rc_files())


def hook(on):
    """Põe ou tira o trecho, no começo do arquivo: antes do que escreve na tela (neofetch, p10k)."""
    for path in rc_files():
        path = path.resolve()                     # ~/.zshrc pode ser um atalho para os dotfiles
        old = path.read_text(errors='surrogateescape') if path.is_file() else ''
        text = re.sub(f'{re.escape(BEGIN)}.*?{re.escape(END)}\n?', '', old, flags=re.S)
        if on:
            text = shell_block() + text
        if text == old:
            continue
        mode = path.stat().st_mode & 0o777 if path.is_file() else 0o644
        with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False, errors='surrogateescape') as new:
            new.write(text)
        os.chmod(new.name, mode)
        os.replace(new.name, path)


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
