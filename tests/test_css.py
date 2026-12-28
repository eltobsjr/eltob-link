"""Os modelos de CSS só usam tokens e a escala do padrão, e o GTK aceita o resultado."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = [ROOT / 'extension/stylesheet.tpl.css', ROOT / 'app/style.tpl.css']
PARSE = '''
import sys, gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk
provider = Gtk.CssProvider()
provider.connect('parsing-error', lambda _p, section, error: print(section.to_string(), error.message))
provider.load_from_path(sys.argv[1])
'''


def render(template):
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'o.css'
        subprocess.run([sys.executable, str(ROOT / 'scripts/eltob-setup.py'), 'render', '--template', str(template),
                        '--out', str(out)], check=True)
        return out.read_text(encoding='utf-8')


class CssTest(unittest.TestCase):
    def test_no_literal_colours(self):
        for t in TEMPLATES:
            self.assertEqual(re.findall(r'#[0-9a-fA-F]{3,8}\b', t.read_text()), [], t.name)

    def test_type_and_radius_scale(self):
        popup, window = (t.read_text() for t in TEMPLATES)
        # o bloco @pecas é gerado e se confere no Eltob UI; o que é nosso só usa os tokens de letra
        ours, block, _rest = popup.partition('/* @pecas */')
        self.assertTrue(block)
        for name, text, fonts, radii in (
            ('pop-up', ours, set(), {'10', '13', '14', '16', '18'}),
            ('janela', window, {'12', '13', '14', '15', '18', '22'}, {'3', '12', '16', '999'}),
        ):
            self.assertLessEqual(set(re.findall(r'font-size: (\d+)px', text)), fonts, name)
            self.assertLessEqual(set(re.findall(r'border-radius: (\d+)px', text)), radii, name)

    def test_every_token_is_known(self):
        for t in TEMPLATES:
            self.assertNotIn('{{', render(t), t.name)

    def test_gtk_accepts_window_css(self):
        # processo à parte: o GTK se liga ao barramento da sessão, que não pode vazar para os outros testes
        env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS='disabled:')
        with tempfile.NamedTemporaryFile('w', suffix='.css', encoding='utf-8') as css:
            css.write(render(ROOT / 'app/style.tpl.css'))
            css.flush()
            out = subprocess.run([sys.executable, '-c', PARSE, css.name], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual((out.returncode, out.stdout), (0, ''), out.stderr)


if __name__ == '__main__':
    unittest.main()
