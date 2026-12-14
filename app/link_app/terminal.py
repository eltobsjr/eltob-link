"""O terminal dentro da janela: um cliente do tmux num VTE."""
import os
import signal

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

try:
    gi.require_version('Vte', '3.91')
    from gi.repository import Vte
except (ImportError, ValueError):       # sem o vte291-gtk4 sobra o terminal separado
    Vte = None


class Terminal(Gtk.Box):
    def __init__(self, command, on_exit):
        super().__init__(vexpand=True, hexpand=True)
        self.add_css_class('link-term')
        self.pid, self.closed, self.on_exit = 0, False, on_exit
        self.view = Vte.Terminal(vexpand=True, hexpand=True, scrollback_lines=0)     # a rolagem é do tmux
        self.append(self.view)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self.key)
        self.view.add_controller(keys)
        self.view.connect('child-exited', lambda *_: self.closed or self.on_exit())
        self.view.connect('realize', self.paint)
        env = [f'{k}={v}' for k, v in os.environ.items() if k not in ('TMUX', 'TERM')]
        self.view.spawn_async(Vte.PtyFlags.DEFAULT, os.path.expanduser('~'), command,
                              [*env, 'TERM=xterm-256color'], GLib.SpawnFlags.SEARCH_PATH,
                              None, None, -1, None, self.spawned)

    def spawned(self, _view, pid, error):
        if error:
            self.on_exit()
        elif self.closed:
            os.kill(pid, signal.SIGHUP)
        else:
            self.pid = pid

    def paint(self, view):
        """As cores vêm do style.css, para seguir o tema."""
        style = view.get_style_context()
        found = [style.lookup_color(f'link_term_{name}') for name in ('fg', 'bg', *range(8))]
        if all(ok for ok, _color in found):
            fg, bg, *colors = (color for _ok, color in found)
            view.set_colors(fg, bg, colors * 2)          # as cores claras repetem as normais
        view.grab_focus()

    def key(self, _controller, keyval, _code, state):
        both = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK
        if state & both != both:
            return False
        if Gdk.keyval_to_lower(keyval) == Gdk.KEY_c:
            self.view.copy_clipboard_format(Vte.Format.TEXT)
        elif Gdk.keyval_to_lower(keyval) == Gdk.KEY_v:
            self.view.paste_clipboard()
        else:
            return False
        return True

    def close(self):
        """Solta a sessão sem encerrá-la."""
        self.closed = True
        if self.pid:
            try:
                os.kill(self.pid, signal.SIGHUP)
            except ProcessLookupError:
                pass
            self.pid = 0
