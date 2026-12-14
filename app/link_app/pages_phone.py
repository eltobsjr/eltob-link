"""Avisos, Mensagens e Ligar."""
from gi.repository import Gio, GLib, Gtk

from . import model
from .pages import Page
from .widgets import box, button, buttons, card, clear, clickable, face, grow, label, row, two_lines


def entry(placeholder, activate=None, **props):
    out = Gtk.Entry(placeholder_text=placeholder, hexpand=True, **props)
    out.add_css_class('link-input')
    if activate:
        out.connect('activate', lambda *_: activate())
    return out


class Notices(Page):
    keys = ('State', 'Notifications')

    def __init__(self, app):
        super().__init__(app)
        self.drafts = {}          # resposta digitada sobrevive à chegada de outra notificação
        self.typing = None

    def signature(self):
        # bateria e sinal mudam o tempo todo e não podem redesenhar os campos
        return model.status(self.app.state), self.app.client.raw('Notifications')

    def heading(self):
        return 'Avisos', 'Notificações do celular', model.BADGES.get(model.status(self.app.state))

    def build(self):
        if not self.need_phone():
            return
        items = self.app.client.get('Notifications') or []
        if not items:
            self.body.append(card('Tudo em dia', label('Nenhuma notificação no celular.', 'link-meta')))
        # várias notificações lado a lado em vez de uma fita larga e baixa
        wide = [box(), box()] if len(items) > 1 else [box()]
        for index, n in enumerate(items):
            def reply(field, nid=n['id']):
                if field.get_text().strip():
                    self.app.client.call('Reply', '(ss)', nid, field.get_text(),
                                         done=lambda: self.app.toast('Resposta enviada'))
                    self.drafts.pop(nid, None)
                    field.set_text('')
            answer = None
            if n['reply']:
                field = entry('Responder…', text=self.drafts.get(n['id'], ''))
                def typed(f, nid=n['id']):
                    self.drafts[nid] = f.get_text()
                    self.typing = nid
                field.connect('changed', typed)
                if self.typing == n['id'] and field.get_text():
                    GLib.idle_add(lambda f=field: f.grab_focus_without_selecting() and f.set_position(-1) and False)
                field.connect('activate', reply)
                answer = row(field, button('Enviar', lambda f=field, r=reply: r(f), 'primary'))
            dismiss = button('', lambda nid=n['id']: self.app.client.call('Dismiss', '(s)', nid),
                             'icon', icon='window-close-symbolic', valign=Gtk.Align.START) if n['dismissable'] else None
            head = two_lines(n['title'] or n['app'], f"{n['app']} · {model.when(n['at'])}".rstrip(' ·'),
                             dismiss, face(n['app'], n['icon']))
            wide[index % len(wide)].append(card('', head, label(n['text'], 'link-text', wrap=True), answer))
        if items:
            self.body.append(row(*wide, homogeneous=True))


class Messages(Page):
    keys = ('Conversations', 'Messages', 'Contacts')

    def __init__(self, app):
        super().__init__(app)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.thread = None
        self.show_all = False
        self.files = []
        self.search = entry('Procurar ou digitar um número', self.start_new)
        self.search.connect('changed', lambda *_: self.fill_list())
        self.list = box(spacing=4)
        left = card('', self.search, Gtk.ScrolledWindow(child=self.list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        left.set_size_request(270, -1)
        self.head = label('Escolha uma conversa', 'link-name')
        self.bubbles = box(spacing=4)
        self.scroll = Gtk.ScrolledWindow(child=self.bubbles, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.field = entry('Escreva a mensagem', self.send)
        self.clip = button('', self.attach, 'icon', icon='mail-attachment-symbolic')
        composer = row(self.clip, self.field, button('Enviar', self.send, 'primary'))
        right = card('', self.head, self.scroll, composer)
        right.set_hexpand(True)
        self.body.append(row(left, right, vexpand=True))
        self.body.set_vexpand(True)
        self.number = None

    def heading(self):
        return 'Mensagens', 'SMS do celular', model.BADGES.get(model.status(self.app.state))

    def opened(self):
        self.app.client.call('LoadConversations')
        if self.show_all and model.adb_ready(self.app.state):
            self.app.client.call('Action', '(sas)', 'calllog', [])

    def signature(self):
        keys = self.keys + (('Notifications', 'Desk') if self.show_all else ())
        return tuple(self.app.client.raw(k) for k in keys)

    def update(self):
        self.resume()
        self.fill_list()
        self.fill_thread()

    def resume(self):
        """Janela reaberta: volta à conversa que o serviço ainda tem aberta."""
        if self.thread is not None or self.number is not None:
            return
        data = self.app.client.get('Messages') or {}
        found = next((c for c in self.app.client.get('Conversations') or [] if c['thread'] == data.get('thread')), None)
        if found:
            self.thread = found['thread']
            self.head.set_label(found['name'])

    def fill_list(self):
        clear(self.list)
        query = self.search.get_text()
        if self.show_all:
            self.fill_all(query)
            return
        items = [c for c in self.app.client.get('Conversations') or []
                 if model.matches(query, c['name'], c['number'], c['last'])]
        for c in items:
            end = label(model.when(c['at']), 'link-meta')
            child = two_lines(('• ' if c['unread'] else '') + c['name'], c['last'], end, face(c['name'], c['photo']))
            self.list.append(clickable(child, lambda c=c: self.open(c['thread'], c['name']),
                                       'link-item on' if c['thread'] == self.thread else 'link-item'))
        # sem conversa: os contatos que casam com a busca começam uma nova
        if query.strip() and not items:
            for person in [p for p in self.app.client.get('Contacts') or []
                           if p['numbers'] and model.matches(query, p['name'], *p['numbers'])][:8]:
                child = two_lines(person['name'], person['numbers'][0], None, face(person['name'], person['photo']))
                self.list.append(clickable(child, lambda p=person: self.compose(p['numbers'][0], p['name'])))
        if not self.list.get_first_child():
            self.list.append(label('Nenhuma conversa ainda. No app do celular, permita o acesso a SMS.'
                                   if not query else 'Aperte Enter para escrever a este número.', 'link-meta', wrap=True))

    def fill_all(self, query):
        client = self.app.client
        for at, kind, item in model.recent(client.get('Conversations') or [], client.get('Notifications') or [],
                                           (client.get('Desk') or {}).get('calls', [])):
            if kind == 'sms':
                name, detail, photo = item['name'], f"SMS · {item['last']}", item['photo']
                action, marked = (lambda c=item: self.open(c['thread'], c['name'])), item['thread'] == self.thread
            elif kind == 'aviso':
                name, photo, marked = item['title'] or item['app'], item['icon'], False
                detail = f"Aviso · {item['text']}"
                action = lambda: self.app.show_page('avisos')
            else:
                name, photo, marked = item['name'] or item['number'] or 'Sem número', '', False
                detail = f'Ligação · {model.call_text(item)}'
                action = lambda c=item: self.app.dial(c['number'])
            if model.matches(query, name, detail):
                child = two_lines(name, detail, label(model.when(at), 'link-meta'), face(name, photo))
                self.list.append(clickable(child, action, 'link-item on' if marked else 'link-item'))
        if not self.list.get_first_child():
            self.list.append(label('Nada por aqui.', 'link-meta'))

    def open(self, thread, name):
        self.thread, self.number = thread, None
        self.head.set_label(name)
        self.app.client.call('OpenConversation', '(s)', thread)
        self.fill_list()
        self.fill_thread()

    def compose(self, number, name=''):
        self.thread, self.number = None, number
        self.head.set_label(f'Nova mensagem para {name or number}')
        self.fill_list()
        self.fill_thread()
        self.field.grab_focus()

    def start_new(self):
        text = self.search.get_text().strip()
        if sum(c.isdigit() for c in text) >= 3:
            self.compose(text)

    def fill_thread(self):
        clear(self.bubbles)
        data = self.app.client.get('Messages') or {}
        if self.thread is None or data.get('thread') != self.thread:
            return
        for m in data['items']:
            side = Gtk.Align.END if m['out'] else Gtk.Align.START
            content = box(spacing=4, css=f"link-bubble {'out' if m['out'] else 'in'}", halign=side)
            for a in m['attachments']:
                content.append(self.attachment(a))
            if m['body']:
                content.append(label(m['body'], 'link-text', wrap=True, selectable=True))
            self.bubbles.append(content)
            self.bubbles.append(label(model.when(m['at']), 'link-meta', halign=side))
        adjust = self.scroll.get_vadjustment()
        GLib.idle_add(lambda: adjust.set_value(adjust.get_upper()) or False)

    def attachment(self, item):
        picture = None
        if item['thumb']:
            try:
                data = GLib.Bytes.new(GLib.base64_decode(item['thumb']))
                from gi.repository import Gdk
                picture = Gtk.Picture.new_for_paintable(Gdk.Texture.new_from_bytes(data))
                picture.set_size_request(160, 120)
            except GLib.Error:
                picture = None
        child = picture or label(f"Anexo ({item['mime']})", 'link-meta')
        return clickable(child, lambda: self.app.client.call('OpenAttachment', '(ss)', str(item['part']), item['id']))

    def attach(self):
        def chosen(dialog, result):
            try:
                files = dialog.open_multiple_finish(result)
            except GLib.Error:
                return
            self.files = [files.get_item(i).get_path() for i in range(files.get_n_items())]
            self.field.set_placeholder_text(f'{len(self.files)} anexo(s) · escreva a mensagem')
        Gtk.FileDialog(title='Anexar', initial_folder=Gio.File.new_for_path(GLib.get_home_dir())).open_multiple(
            self.app, None, chosen)

    def send(self):
        text = self.field.get_text().strip()
        if not text and not self.files:
            return
        if self.thread is not None:
            self.app.client.call('SendMessage', '(ssas)', self.thread, text, self.files, done=self.sent)
        elif self.number:
            self.app.client.call('NewMessage', '(ss)', self.number, text, done=self.sent)
        else:
            self.app.toast('Escolha uma conversa primeiro.')

    def sent(self):
        self.field.set_text('')
        self.field.set_placeholder_text('Escreva a mensagem')
        self.files = []
        self.app.toast('Mensagem enviada ao celular')
        if self.thread is not None:
            self.app.client.call('OpenConversation', '(s)', self.thread)


class Calls(Page):
    keys = ('State', 'Desk', 'Contacts')

    def __init__(self, app):
        super().__init__(app)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.number = entry('Número ou nome', self.call)
        self.number.connect('changed', lambda *_: self.fill())
        pad = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        for i, key in enumerate('123456789*0#'):
            pad.attach(button(key, lambda k=key: self.press(k), 'key'), i % 3, i // 3, 1, 1)
        left = card('Discar', self.number, pad,
                    buttons(button('Ligar', self.call, 'primary', icon='call-start-symbolic'),
                            button('', lambda: self.number.set_text(self.number.get_text()[:-1]),
                                   icon='edit-clear-symbolic')),
                    buttons(button('Atender', lambda: self.action('answer'), icon='call-start-symbolic'),
                            button('Desligar', lambda: self.action('hangup'), 'danger', icon='call-stop-symbolic')),
                    label('A conversa continua no celular.', 'link-meta', wrap=True))
        left.set_size_request(270, -1)
        self.title = label('HISTÓRICO', 'link-section')
        self.list = box(spacing=4)
        self.title.set_hexpand(True)
        right = card('', row(self.title, button('', lambda: self.action('calllog'), 'icon', icon='view-refresh-symbolic')),
                     Gtk.ScrolledWindow(child=self.list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        right.set_hexpand(True)
        self.content = row(left, right, vexpand=True)
        self.body.set_vexpand(True)

    def heading(self):
        return 'Ligar', 'Pela Depuração por Wi-Fi', model.BADGES.get(model.status(self.app.state))

    def action(self, name, *args):
        self.app.client.call('Action', '(sas)', name, list(args))

    def opened(self):
        if model.adb_ready(self.app.state):
            self.action('calllog')

    def press(self, key):
        self.number.set_text(self.number.get_text() + key)

    def call(self):
        text = self.number.get_text().strip()
        if sum(c.isdigit() for c in text) < 3:
            self.app.toast('Digite um número.')
            return
        self.action('call', text)

    def update(self):
        if model.adb_ready(self.app.state):
            self.keep(self.content)
            self.fill()
        else:
            clear(self.body)
            self.need_adb()

    def fill(self):
        clear(self.list)
        query = self.number.get_text()
        people = [p for p in self.app.client.get('Contacts') or []
                  if query.strip() and p['numbers'] and model.matches(query, p['name'], *p['numbers'])][:8]
        self.title.set_label('CONTATOS' if people else 'HISTÓRICO')
        for p in people:
            child = two_lines(p['name'], p['numbers'][0], None, face(p['name'], p['photo']))
            self.list.append(clickable(child, lambda p=p: self.number.set_text(p['numbers'][0])))
        if people:
            return
        desk = self.app.client.get('Desk') or {}
        for c in desk.get('calls', []):
            child = two_lines(c['name'] or c['number'] or 'Sem número', model.call_text(c),
                              label(model.when(c['date']), 'link-meta'), face(c['name'] or '#', ''))
            self.list.append(clickable(child, lambda c=c: self.number.set_text(c['number'])))
        if not desk.get('calls'):
            self.list.append(label('Carregando…' if 'calllog' in desk.get('busy', []) else 'Sem ligações para mostrar.', 'link-meta'))
