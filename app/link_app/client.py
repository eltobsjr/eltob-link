"""Ponte com o serviço: propriedades em JSON e chamadas assíncronas."""
import json

from gi.repository import Gio, GLib

BUS = 'io.github.eltobsjr.Link'
PATH = '/io/github/eltobsjr/Link'


class Client:
    def __init__(self, on_change, on_error):
        self.on_change, self.on_error = on_change, on_error
        self.proxy = None
        Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None, BUS, PATH, BUS, None, self._ready)

    def _ready(self, _source, result):
        try:
            self.proxy = Gio.DBusProxy.new_for_bus_finish(result)
        except GLib.Error as e:
            self.on_error(e.message)
            return
        self.proxy.connect('g-properties-changed', lambda *_: self.on_change())
        self.proxy.connect('notify::g-name-owner', lambda *_: self._owner())
        self.on_change()

    def _owner(self):
        if not self.proxy.get_name_owner():
            self.call('Refresh')          # o serviço caiu: chamar o traz de volta
        self.on_change()

    def raw(self, name):
        value = self.proxy.get_cached_property(name) if self.proxy and self.proxy.get_name_owner() else None
        return value.unpack() if value else None

    def get(self, name):
        text = self.raw(name)
        try:
            return json.loads(text) if text else None
        except ValueError:
            return None

    def call(self, method, signature=None, *args, done=None):
        if not self.proxy:
            return
        params = GLib.Variant(signature, args) if signature else None

        def finish(proxy, result):
            try:
                proxy.call_finish(result)
            except GLib.Error as e:
                Gio.DBusError.strip_remote_error(e)
                self.on_error(e.message)
                return
            if done:
                done()
        self.proxy.call(method, params, Gio.DBusCallFlags.NONE, 15000, None, finish)
