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
provider.load_from_string(sys.stdin.read())
'''


def render(template, palette='macchiato', accent='blue'):
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'o.css'
        subprocess.run([sys.executable, str(ROOT / 'scripts/eltob-setup.py'), 'render', '--template', str(template),
                        '--out', str(out), '--palette', palette, '--accent', accent], check=True)
        return out.read_text()


class CssTest(unittest.TestCase):
    def test_no_literal_colours(self):
        for t in TEMPLATES:
            self.assertEqual(re.findall(r'#[0-9a-fA-F]{3,8}\b', t.read_text()), [], t.name)

    def test_type_and_radius_scale(self):
        for t in TEMPLATES:
            # a Moldura tem escala própria (eltob-ui/scripts/desenho.py); o resto do arquivo segue o Clássico
            classic, _mark, frame = t.read_text().partition('/* @tema moldura */')
            for text, fonts, radii in (
                (classic, {'10', '11', '12', '13', '15', '22'}, {'8', '12', '16', '24', '999'}),
                (frame, {'13', '14', '15', '18'}, {'11', '14', '18'}),
            ):
                self.assertLessEqual(set(re.findall(r'font-size: (\d+)px', text)), fonts, t.name)
                self.assertLessEqual(set(re.findall(r'border-radius: (\d+)px', text)), radii, t.name)

    def test_every_palette_renders(self):
        for t in TEMPLATES:
            for palette in ('macchiato', 'frappe', 'mocha'):
                self.assertNotIn('{{', render(t, palette))

    def test_gtk_accepts_window_css(self):
        # processo à parte: o GTK se liga ao barramento da sessão, que não pode vazar para os outros testes
        env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS='disabled:')
        out = subprocess.run([sys.executable, '-c', PARSE], input=render(ROOT / 'app/style.tpl.css'),
                             env=env, capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(out.stdout, '')

if __name__ == '__main__':
    unittest.main()
