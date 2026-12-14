"""As seções desta fase: Início, Ajustes e Pareamento. As outras avisam quando chegam."""
import json
import time
from contextlib import contextmanager

from gi.repository import GLib, Gtk

from . import model
from .widgets import (avatar, badge, box, button, buttons, card, clear, clickable, face, grow, label,
                      load_thumbnails, row, steps, thumbnail, two_lines)

LEVELS = {'ok': 'ok', 'warn': 'warn', 'error': 'crit'}


def columns(*children):
    return row(*children, homogeneous=True, vexpand=True)


class Page(Gtk.ScrolledWindow):
    keys = ('State',)          # propriedades do serviço que redesenham a página

    def __init__(self, app):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, hexpand=True, vexpand=True)
        self.app = app
        self.body = box()
        self.set_child(self.body)

    def heading(self):
        """(título, subtítulo, selo ou None) para o cabeçalho da janela."""
        state = self.app.state
        return model.device_name(state), model.subtitle(state), model.BADGES.get(model.status(state))

    def opened(self):
        """Chamada quando a página é mostrada: hora de pedir dados ao celular."""

    def signature(self):
        return tuple(self.app.client.raw(k) for k in self.keys)

    def update(self):
        with self.keep_scroll():
            clear(self.body)
            self.build()

    @contextmanager
    def keep_scroll(self):
        """Redesenhar não pode jogar a pessoa de volta ao topo."""
        adjust = self.get_vadjustment()
        position = adjust.get_value()
        yield
        if position:
            GLib.idle_add(lambda: adjust.set_value(position) or False)

    def keep(self, content):
        """Conteúdo com campo de texto fica no lugar: tirar e pôr de volta perde o foco."""
        if content.get_parent() is not self.body:
            clear(self.body)
            self.body.append(content)

    def need(self, ok, text, action=None):
        """Cartão com o motivo quando a página não pode funcionar; devolve ok."""
        if not ok:
            self.body.append(card('Indisponível', label(text, 'link-meta', wrap=True), action))
        return ok

    def need_phone(self):
        return self.need(model.status(self.app.state) in ('connected', 'no_adb'),
                         'O celular não está ao alcance.',
                         button('Procurar de novo', lambda: self.app.client.call('Refresh'), 'primary'))

    def need_adb(self):
        return self.need(model.adb_ready(self.app.state), model.HELP_ADB,
                         button('Parear', lambda: self.app.show_page('pareamento'), 'primary'))


class Home(Page):
    keys = ('State', 'Media', 'Files', 'Conversations', 'Remote')

    def __init__(self, app):
        super().__init__(app)
        self.thumbs = {}          # caminho -> textura (None se não deu)

    def opened(self):
        if model.status(self.app.state) not in ('connected', 'no_adb'):
            return
        self.app.client.call('LoadConversations')
        if not ((self.app.client.get('Files') or {}).get('photos') or {}).get('items'):
            self.app.client.call('LoadPhotos')

    def build(self):
        state = self.app.state
        kind = model.status(state)
        if kind not in ('connected', 'no_adb'):
            if kind == 'no_device':
                action = button('Parear celular', lambda: self.app.show_page('pareamento'), 'primary')
            else:
                action = button('Procurar de novo', lambda: self.app.client.call('Refresh'), 'primary')
            text = {'no_device': 'Pareie o celular para começar.',
                    'offline': 'Confira se o celular está na mesma rede e com o KDE Connect aberto.',
                    'no_daemon': 'Não consegui falar com o KDE Connect neste PC.'}.get(kind, 'O serviço não respondeu.')
            self.body.append(card('Nada para mostrar', label(text, 'link-meta', wrap=True), action))
            return
        self.body.append(columns(box(*self.phone(state)), box(*self.news(state))))

    def phone(self, state):
        signal, extra = model.signal(state)
        battery = state['device'].get('battery')

        def figure(title, value, note=''):
            return box(label(title.upper(), 'link-section'),
                       row(label(value, 'link-figure'), label(note, 'link-meta', valign=Gtk.Align.END), spacing=4), spacing=4)
        status = card('', row(figure('Bateria', '—' if battery is None else f'{battery}%'),
                              figure('Sinal', signal, extra), homogeneous=True))
        shortcuts = card('Atalhos',
                         buttons(button('Tela', (lambda: self.app.mirror()) if model.adb_ready(state) else None,
                                        icon='phone-symbolic'),
                                 button('Enviar', self.app.pick_files, icon='document-send-symbolic')),
                         buttons(button('Colar no celular', self.app.paste, icon='edit-paste-symbolic'),
                                 button('Tocar', lambda: self.app.client.call('Ring'), icon='preferences-system-notifications-symbolic')))
        media = self.app.client.get('Media') or {}
        playing = None
        if media.get('title'):
            def act(name):
                return lambda: self.app.client.call('MediaAction', '(s)', name)
            playing = card('Tocando no celular',
                           two_lines(media['title'], ' · '.join(filter(None, [media.get('artist'), media.get('player')]))),
                           buttons(button('', act('Previous'), icon='media-skip-backward-symbolic'),
                                   button('', act('PlayPause'), 'primary', icon=(
                                       'media-playback-pause-symbolic' if media.get('playing')
                                       else 'media-playback-start-symbolic')),
                                   button('', act('Next'), icon='media-skip-forward-symbolic')))
        remote = self.app.client.get('Remote') or {}
        switch = Gtk.Switch(active=bool(remote.get('on')), valign=Gtk.Align.CENTER)
        switch.connect('notify::active', lambda w, _p: self.app.client.call(
            'SetSetting', '(ss)', 'remote_access', json.dumps(w.get_active())))
        seen = f"{remote['client']} está vendo a tela" if remote.get('client') else 'Ver e controlar este PC'
        access = card('', two_lines('Acesso pelo celular', seen, switch))
        received = [two_lines(model.file_name(item['url']), model.when(item['at']),
                              button('Abrir', lambda u=item['url']: Gtk.UriLauncher(uri=u).launch(self.app, None, None)))
                    for item in (self.app.client.get('Files') or {}).get('received', [])[:4]]
        files = grow(card('Recebidos do celular',
                          *(received or [label('Nada recebido ainda.', 'link-meta')])))
        return [status, shortcuts, playing, access, files]

    def news(self, state):
        notes = state.get('notifications') or []
        rows = [two_lines(n['title'] or n['app'], f"{n['app']} · {n['text']}" if n['title'] else n['text'],
                          label(time.strftime('%H:%M', time.localtime(n['at'])) if n['at'] else '', 'link-meta'),
                          avatar((n['app'] or n['title'] or '?')[:1].upper())) for n in notes[:4]]
        recent = card('Notificações', *(rows or [label('Nenhuma notificação', 'link-meta')]),
                      meta=f"{state.get('notification_count', 0)} no celular")
        talks = [clickable(two_lines(c['name'], c['last'], label(model.when(c['at']), 'link-meta'),
                                     face(c['name'], c['photo'])),
                           lambda: self.app.show_page('mensagens'))
                 for c in (self.app.client.get('Conversations') or [])[:3]]
        messages = card('Mensagens', *(talks or [label('Nenhuma conversa.', 'link-meta')]))
        return [recent, messages, grow(self.gallery())]

    def gallery(self):
        photos = (self.app.client.get('Files') or {}).get('photos') or {}
        items = photos.get('items', [])[:4]
        if not items:
            note = photos.get('error') or ('Lendo o celular…' if photos.get('loading') else 'Nenhuma foto.')
            return card('Fotos recentes', label(note, 'link-meta', wrap=True))
        strip = row(spacing=4, homogeneous=True, vexpand=True)
        missing = []
        for item in items:
            picture = thumbnail(self.thumbs, item['path'], missing, 80)
            strip.append(clickable(picture, lambda: self.app.show_page('fotos')))
        load_thumbnails(self.thumbs, missing)
        return card('Fotos recentes', strip)


class Settings(Page):
    keys = ('State', 'Diagnosis', 'Settings', 'Desk', 'Remote')

    def heading(self):
        return 'Ajustes', 'Valem na hora', model.BADGES.get(model.status(self.app.state))

    def build(self):
        state, client = self.app.state, self.app.client
        dev = (state or {}).get('device')
        kde_text = 'Pareado' if dev else 'Não pareado'
        adb_text, adb_kind = model.adb_status(state)
        paired_adb = (state or {}).get('adb') not in (None, 'never')
        desk = client.get('Desk') or {}
        helper = card('Reconexão sozinha',
                      label('Um app pequeno no celular religa a Depuração por Wi-Fi quando ele troca de rede.',
                            'link-meta', wrap=True),
                      button('Instalando…' if 'helper' in desk.get('busy', []) else 'Instalar no celular',
                             (lambda: client.call('Action', '(sas)', 'helper', [])) if paired_adb else None,
                             icon='phone-symbolic'))
        this = card(
            'Este celular',
            two_lines('KDE Connect', model.device_name(state) if dev else 'Obrigatório',
                      badge(kde_text, 'ok' if dev else 'warn')),
            two_lines('Depuração por Wi-Fi', 'Tela, apps e chamadas (opcional)', badge(adb_text, adb_kind)),
            buttons(button('Parear', lambda: self.app.show_page('pareamento'), 'primary'),
                    button('Diagnosticar', lambda: client.call('Diagnose'))),
            buttons(button('Desparear KDE Connect', (lambda: self.app.confirm(
                        'Desparear o celular?', 'Notificações e arquivos param até parear de novo.',
                        lambda: client.call('Unpair', '(s)', dev['id']))) if dev else None, 'danger'),
                    button('Esquecer no adb', (lambda: self.app.confirm(
                        'Esquecer a Depuração por Wi-Fi?', 'Tela e chamadas param até parear de novo.',
                        lambda: client.call('ForgetAdb'))) if paired_adb else None, 'danger')))
        diagnosis = client.get('Diagnosis') or {}
        lines = [row(badge({'ok': 'ok', 'warn': 'atenção', 'error': 'erro'}[i['level']], LEVELS[i['level']]),
                     label(i['text'], wrap=True, hexpand=True)) for i in diagnosis.get('items', [])]
        if diagnosis.get('running'):
            lines.append(label('Verificando…', 'link-meta'))
        elif diagnosis.get('text'):
            lines.append(label(diagnosis['text'], 'link-name', wrap=True))
            if diagnosis.get('hint'):
                lines.append(label(diagnosis['hint'], 'link-meta', wrap=True))
        right = card('Diagnóstico', *lines) if lines else card(
            'Diagnóstico', label('Verifica o PC, a rede, o adb e o celular.', 'link-meta', wrap=True))
        self.body.append(columns(box(this, helper, right), box(*self.options())))

    def options(self):
        settings = self.app.client.get('Settings') or {}
        if not settings:
            return []

        def switch(key, text, detail=''):
            out = Gtk.Switch(active=settings[key], valign=Gtk.Align.CENTER)
            out.connect('notify::active', lambda w, _p: self.save(key, w.get_active()))
            return two_lines(text, detail, out)

        def choice(key, text, values, names):
            out = Gtk.DropDown.new_from_strings(names)
            out.set_valign(Gtk.Align.CENTER)
            out.set_selected(values.index(settings[key]) if settings[key] in values else 0)
            out.connect('notify::selected', lambda w, _p: self.save(key, values[w.get_selected()]))
            return two_lines(text, '', out)
        remote = self.app.client.get('Remote') or {}
        seen = remote.get('error') or (f"{remote['client']} está vendo a tela agora" if remote.get('client') else
                                       'Só o celular pareado entra. O GNOME avisa enquanto ele vê.')
        access = card('Tela do PC no celular',
                      switch('remote_access', 'Acesso pelo celular', 'Ver e controlar este PC'),
                      label(seen, 'link-meta', wrap=True))
        sync = card('Sincronização',
                    switch('auto_clipboard', 'Enviar o que eu copiar', 'PC → celular, sozinho'),
                    switch('sync_dnd', 'Não perturbe junto com o PC', 'Usa a Depuração por Wi-Fi'))
        screen = card('Tela do celular',
                      choice('max_size', 'Resolução', [0, 1920, 1280, 1024, 800], ['Original', '1920', '1280', '1024', '800']),
                      choice('max_fps', 'Quadros por segundo', [30, 60, 90, 120], ['30', '60', '90', '120']),
                      choice('bit_rate', 'Qualidade', [4, 8, 16, 24], ['4 Mbps', '8 Mbps', '16 Mbps', '24 Mbps']),
                      choice('render_driver', 'Renderizador', ['opengl', 'opengles2', 'software', 'auto'],
                             ['OpenGL', 'OpenGL ES 2', 'Software', 'Automático']),
                      switch('audio', 'Áudio no PC'), switch('turn_screen_off', 'Apagar a tela do celular'),
                      switch('stay_awake', 'Manter o celular acordado'), switch('free_resize', 'Redimensionar livre'),
                      switch('fullscreen', 'Tela cheia'), switch('always_on_top', 'Sempre no topo'))
        safety = card('Proteções', switch('gpu_safe', 'Só a GPU integrada', 'Evita travamentos com a NVIDIA'),
                      switch('resource_limits', 'Limite de memória e CPU', 'Encerra o espelhamento que passar'))
        return [access, sync, screen, safety]

    def save(self, key, value):
        self.app.client.call('SetSetting', '(ss)', key, json.dumps(value))


class Pairing(Page):
    """Os campos ficam vivos entre atualizações para não perder o que foi digitado."""

    keys = ('State', 'Pairing')

    def __init__(self, app):
        super().__init__(app)
        self.kde = box()
        self.status = box()
        self.picture = Gtk.Picture(height_request=170, can_shrink=True)
        self.code = Gtk.Entry(placeholder_text='Código de 6 dígitos', max_length=6,
                              input_purpose=Gtk.InputPurpose.DIGITS)
        self.addr = Gtk.Entry(placeholder_text='IP:porta (opcional)')
        for entry in (self.code, self.addr):
            entry.add_css_class('link-input')
            entry.connect('activate', lambda *_: self.pair_by_code())

        self.qr_tab = Gtk.ToggleButton(label='QR code', active=True)
        self.code_tab = Gtk.ToggleButton(label='Código', group=self.qr_tab)
        self.qr_tab.connect('toggled', lambda *_: self.update())
        tabs = row(self.qr_tab, self.code_tab, spacing=4, homogeneous=True, css='link-seg')

        self.qr_box = box(steps('No celular, ligue a «Depuração por Wi-Fi».',
                                'Toque nela e em «Parear com QR code».'), self.picture)
        self.code_box = box(steps('Na «Depuração por Wi-Fi», toque em «Parear com código».',
                                  'Deixe a tela aberta e digite os 6 números aqui.'), self.code, self.addr)
        self.go = button('Gerar QR code', self.start, 'primary')
        self.cancel = button('Cancelar', lambda: app.client.call('CancelAdb'))
        adb = card('2 · Tela e chamadas', tabs, self.qr_box, self.code_box, self.status,
                   buttons(self.go, self.cancel), meta='opcional')
        self.body.append(columns(box(card('1 · KDE Connect', self.kde, meta='obrigatório')), box(adb)))

    def heading(self):
        return 'Parear celular', 'Dois canais, uma vez só', None

    def start(self):
        if self.code_tab.get_active():
            self.pair_by_code()
        else:
            self.app.client.call('PairAdb', '(ss)', '', '')

    def pair_by_code(self):
        code = self.code.get_text().strip()
        if len(code) != 6 or not code.isdigit():
            self.app.toast('O código tem 6 números.')
            return
        self.app.client.call('PairAdb', '(ss)', code, self.addr.get_text().strip())

    def update(self):
        state, client = self.app.state, self.app.client
        clear(self.kde)
        dev = (state or {}).get('device')
        if dev:
            self.kde.append(two_lines(dev['name'], 'Pareado', badge('ok', 'ok')))
        else:
            self.kde.append(steps('Instale o KDE Connect no celular.', 'Conecte os dois na mesma rede.',
                                  'Confira o código nos dois aparelhos e aceite.'))
        for near in (state or {}).get('nearby', []):
            call = lambda method, i=near['id']: (lambda: client.call(method, '(s)', i))
            if near['requested_by_peer']:
                actions = row(button('Recusar', call('CancelPair')), button('Aceitar', call('AcceptPair'), 'primary'))
                detail = f"Pediu para parear · {model.pin(near['key'])}"
            elif near['requested']:
                actions = button('Cancelar', call('CancelPair'))
                detail = f"Aceite no celular · {model.pin(near['key'])}"
            else:
                actions = button('Parear', call('RequestPair'), 'primary')
                detail = 'Por perto'
            self.kde.append(two_lines(near['name'], detail, actions))
        if not dev and not (state or {}).get('nearby'):
            self.kde.append(label('Procurando celulares na rede…', 'link-meta'))
            self.kde.append(button('Procurar de novo', lambda: client.call('Refresh'), icon='view-refresh-symbolic'))

        pairing = client.get('Pairing') or {}
        running = pairing.get('running', False)
        if running:
            (self.code_tab if pairing['mode'] == 'code' else self.qr_tab).set_active(True)
        by_code = self.code_tab.get_active()
        self.qr_box.set_visible(not by_code)
        self.code_box.set_visible(by_code)
        self.picture.set_filename(pairing.get('qr') or None)
        self.picture.set_visible(bool(pairing.get('qr')))
        clear(self.status)
        if pairing.get('state'):
            kind = {'paired': 'ok', 'error': 'crit'}.get(pairing['state'], '')
            self.status.append(row(badge({'ok': 'pronto', 'crit': 'erro'}.get(kind, 'aguarde'), kind),
                                   label(pairing.get('text', ''), wrap=True, hexpand=True)))
            if pairing.get('hint'):
                self.status.append(label(pairing['hint'], 'link-meta', wrap=True))
        self.go.get_child().get_last_child().set_label('Parear com o código' if by_code else 'Gerar QR code')
        self.go.set_sensitive(not running)
        self.cancel.set_visible(running)
