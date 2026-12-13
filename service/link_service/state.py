"""Estado publicado: função pura, mais o «visto por último» gravado em disco."""
import json
import os
import tempfile
from pathlib import Path


RECENT = 3


def state_file():
    base = os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state'
    return Path(base) / 'eltob-link' / 'last.json'


def load_last(path):
    try:
        data = json.loads(Path(path).read_text())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def save_last(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(fd, 'w') as f:
        json.dump(data, f)
    os.replace(tmp, path)


def pick(devices, last):
    """O celular mostrado: pareado e ao alcance, depois o último visto, depois qualquer pareado."""
    paired = [d for d in devices if d['paired']]
    last_id = (last or {}).get('id')
    paired.sort(key=lambda d: (not d['reachable'], d['id'] != last_id, d['name']))
    return paired[0] if paired else None


def build(devices, adb='unknown', last=None):
    """devices=None quer dizer que o kdeconnectd não respondeu. adb: online, offline ou unknown."""
    if devices is None:
        status, device, nearby = 'no_daemon', None, []
    else:
        device = pick(devices, last)
        nearby = [{'id': d['id'], 'name': d['name'], 'requested': d.get('requested', False),
                   'requested_by_peer': d.get('requested_by_peer', False), 'key': d.get('key', '')}
                  for d in devices if not d['paired'] and d['reachable']]
        if device is None:
            status = 'no_device'
        elif not device['reachable']:
            status = 'offline'
        else:
            status = 'no_adb' if adb == 'offline' else 'connected'
    notifications = []
    if device is not None:
        device = dict(device)
        notifications = device.pop('notifications', [])
    return {'status': status, 'device': device, 'notifications': notifications[:RECENT],
            'notification_count': len(notifications), 'nearby': nearby, 'adb': adb,
            'last_seen': last if status in ('offline', 'no_daemon') else None}
