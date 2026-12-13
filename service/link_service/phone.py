"""O que vem do celular pelo KDE Connect: SMS, contatos, arquivos, fotos e mídia.

Assinaturas D-Bus conferidas no código do kdeconnect-kde (models/conversationmessage.h e
os cabeçalhos dos plugins). Nada aqui bloqueia o laço principal por muito tempo.
"""
import base64
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path

from gi.repository import Gio, GLib

from .kde import DEVICE_IFACE, NAME, ROOT

PAGE = 50
PHOTO_LIMIT = 60
PHOTO_DIRS = ('DCIM/Camera', 'DCIM/Screenshots', 'Pictures/Screenshots', 'DCIM', 'Pictures')
IMAGES = ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.gif')
RECEIVED_LIMIT = 30
INBOX = 1


def digits(number):
    """Chave para casar números com e sem +55, DDD ou espaços."""
    only = re.sub(r'\D', '', number or '')
    return only[-8:] if len(only) >= 8 else (only or (number or '').strip().lower())


def parse_message(raw):
    """(evento, texto, [(endereço,)], data_ms, tipo, lida, conversa, uid, chip, [(parte, mime, miniatura, id)])."""
    _event, body, addresses, date, kind, read, thread, uid, _sub, attachments = raw
    return {'thread': thread, 'uid': uid, 'body': body, 'at': date // 1000, 'out': kind != INBOX,
            'read': bool(read), 'numbers': [a[0] for a in addresses],
            'attachments': [{'part': p, 'mime': m, 'thumb': t, 'id': i} for p, m, t, i in attachments]}


def parse_vcard(text):
    name, numbers, photo, collecting = '', [], [], False
    for line in text.replace('\r\n', '\n').split('\n'):
        if collecting:
            if line.startswith((' ', '\t')):
                photo.append(line.strip())
                continue
            collecting = False
        key, _, value = line.partition(':')
        field = key.split(';')[0].upper()
        if field == 'FN':
            name = value.strip()
        elif field == 'TEL' and value.strip():
            numbers.append(value.strip())
        elif field == 'PHOTO' and 'BASE64' in key.upper() or field == 'PHOTO' and 'ENCODING=B' in key.upper():
            photo, collecting = [value.strip()], True
    return {'name': name, 'numbers': numbers, 'photo': ''.join(photo)}


def data_home():
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')


def cache_dir():
    return Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'eltob-link'


class Phone:
    def __init__(self, bus, publish, state_dir):
        self.bus, self.publish, self.state_dir = bus, publish, Path(state_dir)
        self.device = None
        self.pending = {}
        self.subs = [bus.signal_subscribe(NAME, f'{DEVICE_IFACE}.{iface}', member, None, None,
                                          Gio.DBusSignalFlags.NONE, self._signal)
                     for iface, member in (('conversations', 'conversationCreated'),
                                           ('conversations', 'conversationUpdated'),
                                           ('conversations', 'attachmentReceived'),
                                           ('share', 'shareReceived'))]
        try:
            self.received = json.loads((self.state_dir / 'received.json').read_text())
        except (OSError, ValueError):
            self.received = []
        self._reset()

    def _reset(self):
        self.threads, self.messages, self.thread = {}, {}, None
        self.contacts, self.names = [], {}
        self.photos = {'loading': False, 'items': [], 'error': ''}

    def set_device(self, dev_id):
        if dev_id and dev_id != self.device:
            self.device = dev_id
            self._reset()
            self.load_contacts()
            self.publish_files()

    # ---- chamadas D-Bus

    def _call(self, path, iface, method, args=None, reply=None, done=None, timeout=5000):
        """Assíncrono: done(valor, erro)."""
        def finish(bus, result):
            try:
                out = bus.call_finish(result)
            except GLib.Error as e:
                Gio.DBusError.strip_remote_error(e)
                if done:
                    done(None, e.message)
                return
            if done:
                done(out.unpack() if out is not None else None, None)
        self.bus.call(NAME, path, iface, method, args, GLib.VariantType(reply) if reply else None,
                      Gio.DBusCallFlags.NONE, timeout, None, finish)

    def _device(self, plugin, method, args=None, reply=None, done=None, sub=True, **kw):
        path = f'{ROOT}/devices/{self.device}' + (f'/{plugin}' if sub else '')
        self._call(path, f'{DEVICE_IFACE}.{plugin}', method, args, reply, done, **kw)

    def _signal(self, _bus, _sender, path, _iface, member, params):
        if not self.device or f'/devices/{self.device}' not in path:
            return
        value = params.unpack()
        if member in ('conversationCreated', 'conversationUpdated'):
            self._add(parse_message(value[0]))
        elif member == 'attachmentReceived':
            self._open(Path(value[0]).as_uri())
        elif member == 'shareReceived':
            self.received = ([{'url': value[0], 'at': int(time.time())}] +
                             [r for r in self.received if r['url'] != value[0]])[:RECEIVED_LIMIT]
            self.state_dir.mkdir(parents=True, exist_ok=True)
            (self.state_dir / 'received.json').write_text(json.dumps(self.received))
            self.publish_files()

    def _open(self, uri):
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error:
            pass

    # ---- mensagens (a tela de conversas fica nas interfaces do aparelho, não num subcaminho)

    def _later(self, key, func):
        if key not in self.pending:
            def run():
                self.pending.pop(key)
                func()
                return GLib.SOURCE_REMOVE
            self.pending[key] = GLib.timeout_add(150, run)

    def _add(self, message):
        current = self.threads.get(message['thread'])
        if not current or message['at'] >= current['at']:
            self.threads[message['thread']] = message
            self._later('conversations', self.publish_conversations)
        if message['thread'] == self.thread:
            self.messages[message['uid']] = message
            self._later('messages', self.publish_messages)

    def load_conversations(self):
        def got(value, _error):
            for raw in (value or ([],))[0]:
                self._add(parse_message(raw))
            self.publish_conversations()
        self._device('conversations', 'activeConversations', reply='(av)', done=got, sub=False)
        self._device('conversations', 'requestAllConversationThreads', sub=False)

    def open_conversation(self, thread):
        self.thread = thread
        last = self.threads.get(thread)
        self.messages = {last['uid']: last} if last else {}
        self.publish_messages()
        self._device('conversations', 'requestConversation', GLib.Variant('(xii)', (thread, 0, PAGE)), sub=False)

    def reply_conversation(self, thread, text, files, done):
        urls = [GLib.Variant('s', Path(f).as_uri()) for f in files]
        self._device('conversations', 'replyToConversation', GLib.Variant('(xsav)', (thread, text, urls)),
                     done=done, sub=False)

    def new_message(self, number, text, done):
        address = GLib.Variant('(s)', (number,))
        self._device('conversations', 'sendWithoutConversation', GLib.Variant('(avsav)', ([address], text, [])),
                     done=done, sub=False)

    def open_attachment(self, part, unique):
        self._device('conversations', 'requestAttachmentFile', GLib.Variant('(xs)', (part, unique)), sub=False)

    def who(self, numbers):
        found = [self.names.get(digits(n)) for n in numbers]
        name = ', '.join(c['name'] if c else n for c, n in zip(found, numbers))
        photo = found[0]['photo'] if len(found) == 1 and found[0] else ''
        return name or 'Sem número', photo

    def publish_conversations(self):
        items = []
        for m in sorted(self.threads.values(), key=lambda m: -m['at']):
            name, photo = self.who(m['numbers'])
            text = m['body'] or ('Anexo' if m['attachments'] else '')
            items.append({'thread': str(m['thread']), 'name': name, 'photo': photo, 'number': ', '.join(m['numbers']),
                          'last': text[:120], 'at': m['at'], 'unread': not m['read'] and not m['out']})
        self.publish('Conversations', items)

    def publish_messages(self):
        items = sorted(self.messages.values(), key=lambda m: (m['at'], m['uid']))
        self.publish('Messages', {'thread': str(self.thread) if self.thread is not None else '',
                                  'items': [{k: m[k] for k in ('uid', 'body', 'at', 'out', 'attachments')}
                                            for m in items]})

    # ---- contatos

    def load_contacts(self, sync=True):
        folder = data_home() / 'kpeoplevcard' / f'kdeconnect-{self.device}'
        photos = cache_dir() / 'contacts'
        contacts, names = [], {}
        for card in sorted(folder.glob('*.v*')) if folder.is_dir() else []:
            try:
                contact = parse_vcard(card.read_text(errors='replace'))
                if not contact['name']:
                    continue
                if contact['photo']:
                    raw = base64.b64decode(contact['photo'])
                    target = photos / f'{hashlib.sha1(raw).hexdigest()}.jpg'
                    if not target.exists():
                        photos.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(raw)
                    contact['photo'] = str(target)
            except (OSError, ValueError):
                continue
            contacts.append(contact)
            for number in contact['numbers']:
                names[digits(number)] = contact
        self.contacts, self.names = sorted(contacts, key=lambda c: c['name'].casefold()), names
        self.publish('Contacts', self.contacts)
        if self.threads:
            self.publish_conversations()
        if sync:
            self._device('contacts', 'synchronizeRemoteWithLocal')
            GLib.timeout_add_seconds(8, lambda: self.load_contacts(sync=False) or False)

    # ---- arquivos e fotos (SFTP)

    def publish_files(self):
        self.publish('Files', {'received': self.received, 'photos': self.photos})

    def _mounted(self, then):
        def mounted(value, error):
            if error or not value or not value[0]:
                return then(None, error or 'Não consegui montar. No app do celular, libere o acesso ao sistema de arquivos.')

            def point(value, error):
                then(value[0] if value else None, error)
            self._device('sftp', 'mountPoint', reply='(s)', done=point)
        self._device('sftp', 'mountAndWait', reply='(b)', done=mounted, timeout=45000)

    def browse(self):
        def opened(point, error):
            if point:
                root = Path(point) / 'storage/emulated/0'
                self._open((root if root.is_dir() else Path(point)).as_uri())
            else:
                self.photos['error'] = error or 'Não consegui abrir os arquivos'
                self.publish_files()
        self._mounted(opened)

    def load_photos(self):
        if self.photos['loading']:
            return
        self.photos = {'loading': True, 'items': self.photos['items'], 'error': ''}
        self.publish_files()
        device = self.device

        def finish(items, error):
            if device == self.device:
                self.photos = {'loading': False, 'items': items, 'error': error}
                self.publish_files()
            return GLib.SOURCE_REMOVE

        def listed(point, error):
            if not point:
                finish([], error or 'Não consegui ler as fotos')
                return
            # o sshfs pode ser lento: a varredura roda fora do laço principal
            threading.Thread(target=lambda: GLib.idle_add(finish, scan_photos(point), ''), daemon=True).start()
        self._mounted(listed)

    # ---- mídia do celular

    def media(self):
        if not self.device:
            return

        def got(value, _error):
            p = value[0] if value else {}
            self.publish('Media', {'player': p.get('player', ''), 'title': p.get('title', ''),
                                   'artist': p.get('artist', ''), 'playing': bool(p.get('isPlaying'))})
        self._call(f'{ROOT}/devices/{self.device}/mprisremote', 'org.freedesktop.DBus.Properties', 'GetAll',
                   GLib.Variant('(s)', (f'{DEVICE_IFACE}.mprisremote',)), '(a{sv})', got)

    def media_action(self, action):
        self._device('mprisremote', 'sendAction', GLib.Variant('(s)', (action,)))

    def close(self):
        for sub in self.subs:
            self.bus.signal_unsubscribe(sub)
        for source in self.pending.values():
            GLib.source_remove(source)


def scan_photos(point):
    base = Path(point)
    if (base / 'storage/emulated/0').is_dir():
        base = base / 'storage/emulated/0'
    found = {}
    for folder in PHOTO_DIRS:
        try:
            with os.scandir(base / folder) as entries:
                for e in entries:
                    if e.name.lower().endswith(IMAGES) and not e.name.startswith('.') and e.is_file():
                        found[e.path] = int(e.stat().st_mtime)
        except OSError:
            continue
    newest = sorted(found.items(), key=lambda item: -item[1])[:PHOTO_LIMIT]
    return [{'path': path, 'at': at} for path, at in newest]
