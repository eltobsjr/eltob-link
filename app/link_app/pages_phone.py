"""Avisos, Mensagens e Ligar."""
from gi.repository import Gio, GLib, Gtk

from . import model
from .pages import Page
from .widgets import box, button, buttons, card, clear, clickable, face, fixed, grow, label, row, scrolled, two_lines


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
        self.by_app = False
        self.tools = row(spacing=4, css='link-seg', valign=Gtk.Align.CENTER)
        everything = Gtk.ToggleButton(label='Todas', active=True)
        grouped = Gtk.ToggleButton(label='Por app', group=everything)
        grouped.connect('toggled', lambda w: self.group(w.get_active()))
        self.tools.append(everything)
        self.tools.append(grouped)

    def group(self, on):
        self.by_app = on
        self.update()

    def signature(self):
        # bateria e sinal mudam o tempo todo e não podem redesenhar os campos
        return model.status(self.app.state), self.app.client.raw('Notifications')

    def heading(self):
        return 'Notificações', 'Do celular, com responder e dispensar', model.BADGES.get(model.status(self.app.state))

    def build(self):
        if not self.need_phone():
            return
        items = self.app.client.get('Notifications') or []
        if not items:
            self.body.append(card('Tudo em dia', label('Nenhuma notificação no celular.', 'link-meta')))
            return
        if self.by_app:
            for app in dict.fromkeys(n['app'] for n in items):
                self.body.append(label(app.upper(), 'link-section'))
                for n in (n for n in items if n['app'] == app):
                    self.body.append(self.notice(n))
        else:
            for n in items:
                self.body.append(self.notice(n))
        dismissable = [n['id'] for n in items if n['dismissable']]
        if dismissable:
            self.body.append(row(button('Dispensar todas', lambda: self.dismiss_all(dismissable), 'danger')))

    def dismiss_all(self, ids):
        for nid in ids:
            self.app.client.call('Dismiss', '(s)', nid)

    def notice(self, n):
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
            answer = row(field, button('Responder', lambda f=field, r=reply: r(f), 'primary'))
        dismiss = button('Dispensar', lambda nid=n['id']: self.app.client.call('Dismiss', '(s)', nid),
                         valign=Gtk.Align.CENTER) if n['dismissable'] else None
        head = two_lines(n['title'] or n['app'], ' · '.join(filter(None, [n['app'], model.when(n['at'])])),
                         dismiss, face(n['app'], n['icon']))
        return card('', head, label(n['text'], 'link-text', wrap=True), answer)


class Messages(Page):
    keys = ('Conversations', 'Messages', 'Contacts')

    def __init__(self, app):
        super().__init__(app)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        self.thread = None
        self.files = []
        self.search = entry('Procurar ou digitar um número', self.start_new)
        self.search.connect('changed', lambda *_: self.fill_list())
        self.list = box(spacing=4)
        left = fixed(box(self.search, grow(card('', scrolled(self.list))), button('Nova mensagem', self.fresh, 'primary')), 300)
        self.head = label('Escolha uma conversa', 'link-name')
        self.bubbles = box(spacing=4)
        self.scroll = scrolled(self.bubbles)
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

    def fresh(self):
        self.thread, self.number = None, None
        self.head.set_label('Digite o número ou o nome ao lado')
        self.search.set_text('')
        self.search.grab_focus()
        self.fill_thread()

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
        self.number = entry('Número', self.call)
        pad = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True, row_homogeneous=True, vexpand=True)
        for i, key in enumerate('123456789*0#'):
            pad.attach(button(key, lambda k=key: self.press(k), 'key'), i % 3, i // 3, 1, 1)
        erase = button('', lambda: self.number.set_text(self.number.get_text()[:-1]), icon='edit-clear-symbolic',
                       tooltip_text='Apagar')
        left = fixed(card('Teclado', row(self.number, erase), pad,
                          buttons(button('Ligar', self.call, 'primary', icon='call-start-symbolic'),
                                  button('Atender', lambda: self.action('answer')),
                                  button('Desligar', lambda: self.action('hangup'), 'danger')),
                          label('A conversa continua no celular.', 'link-meta', wrap=True)), 320)
        self.history = box(spacing=4)
        history = card('', row(label('HISTÓRICO', 'link-section', hexpand=True),
                               button('', lambda: self.action('calllog'), 'icon', icon='view-refresh-symbolic',
                                      tooltip_text='Atualizar')), scrolled(self.history))
        self.search = entry('Procurar contato')
        self.search.connect('changed', lambda *_: self.fill_contacts())
        self.people = box(spacing=4)
        contacts = card('Contatos', self.search, scrolled(self.people))
        right = box(grow(history), grow(contacts), hexpand=True)
        self.content = row(left, right, vexpand=True)
        self.body.set_vexpand(True)

    def heading(self):
        return 'Chamadas', 'Ligar e ver o histórico', model.BADGES.get(model.status(self.app.state))

    def action(self, name, *args):
        self.app.client.call('Action', '(sas)', name, list(args))

    def opened(self):
        self.app.client.call('LoadContacts')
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
            self.fill_contacts()
        else:
            clear(self.body)
            self.need_adb()

    def fill(self):
        clear(self.history)
        desk = self.app.client.get('Desk') or {}
        for c in desk.get('calls', []):
            child = two_lines(c['name'] or c['number'] or 'Sem número', model.call_text(c),
                              label(model.when(c['date']), 'link-meta'), face(c['name'] or '#', ''))
            self.history.append(clickable(child, lambda c=c: self.number.set_text(c['number'])))
        if not desk.get('calls'):
            self.history.append(label('Carregando…' if 'calllog' in desk.get('busy', []) else 'Sem ligações para mostrar.',
                                      'link-meta'))

    def fill_contacts(self):
        clear(self.people)
        query = self.search.get_text()
        found = [p for p in self.app.client.get('Contacts') or []
                 if p['numbers'] and model.matches(query, p['name'], *p['numbers'])][:30]
        for p in found:
            call = button('Ligar', lambda n=p['numbers'][0]: self.action('call', n), valign=Gtk.Align.CENTER)
            self.people.append(two_lines(p['name'], p['numbers'][0], call, face(p['name'], p['photo'])))
        if not found:
            self.people.append(label('Nenhum contato.', 'link-meta'))
