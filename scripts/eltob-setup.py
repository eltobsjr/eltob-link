#!/usr/bin/env python3
"""Instalação das extensões Eltob: gera o CSS e pergunta as opções no terminal.

  ask      pergunta as opções e grava as respostas num JSON
  apply    gera o stylesheet.css e grava as opções no GSettings
  render   gera um stylesheet.css (usado por `make pack` e `make check`)
  contrast confere se dá para ler todas as combinações de cor

Só usa a biblioteca padrão do Python 3. Sem terminal interativo (ou com --yes) não altera nenhuma opção.
O tema é a Moldura; para usar outras cores, a Central Eltob gera uma folha por cima.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / 'palettes.json').read_text())
CONF_DIR = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'eltob-indicators'

# ---------------------------------------------------------------- tema

def hex_rgb(h): return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
def rgb_hex(c): return '#%02x%02x%02x' % tuple(max(0, min(255, round(v))) for v in c)
def mix(a, b, t): return rgb_hex([x + (y - x) * t for x, y in zip(hex_rgb(a), hex_rgb(b))])

# Cores de destaque do GNOME (gsettings org.gnome.desktop.interface accent-color), como o libadwaita as define
GNOME_ACCENTS = {'blue': '#3584e4', 'teal': '#2190a4', 'green': '#3a944a', 'yellow': '#c88800', 'orange': '#ed5b00',
                 'red': '#e62d42', 'pink': '#d56199', 'purple': '#9141ac', 'slate': '#6f8396'}

def _lin(v):
    v /= 255
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
def lum(h):
    r, g, b = hex_rgb(h)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)
def ratio(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)

def ink_for(accent, candidates):
    """Texto sobre a cor de destaque: o candidato de maior contraste (garante ≥ 4,5:1 quando possível)."""
    for c in candidates:              # prefere a ordem dada (tinta da paleta antes do preto/branco puros)
        if ratio(c, accent) >= 4.5:
            return c
    return max(candidates, key=lambda c: ratio(c, accent))

def text_accent(accent, surface, minimum=4.5):
    """Versão do destaque para TEXTO/ícone sobre `surface`: clareia até passar o contraste mínimo."""
    c, t = accent, 0.0
    while ratio(c, surface) < minimum and t < 1.0:
        t += 0.05; c = mix(accent, '#ffffff', t)
    return c

def medidas():
    """Os tokens de tamanho de palettes.json: `grupo.nome`."""
    return {f'{g}.{k}': v for g, itens in DATA['geometry'].items() for k, v in itens.items()}

def completa(c):
    """As cores que saem de outras: estados, destaque para texto e destaque apertado."""
    return dict(c, ok=c['green'], warn=c['yellow'], crit=c['red'], off=c['subtext0'], accent_press=mix(c['accent'], c['base'], .18))

def rgb_de(cores): return {k: ', '.join(map(str, hex_rgb(v))) for k, v in cores.items()}

def fill(template, vals, rgb):
    def sub(m):
        key = m.group(1)
        if key.endswith('.rgb'): return rgb[key[:-4]]
        if key not in vals: raise SystemExit(f'token desconhecido no template: {{{{{key}}}}}')
        return str(vals[key])
    return re.sub(r'\{\{([\w.]+)\}\}', sub, template)

def scope(css, root):
    """Põe `root` na frente de cada seletor: o tema só vale quando a raiz da tela tem essa classe."""
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    out = []
    for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css):
        body = ' '.join(body.split())
        if body:
            out.append(', '.join(f'{root} {s.strip()}' for s in sel.split(',') if s.strip()) + ' { ' + body + ' }')
    return '\n'.join(out) + '\n'

def render_css(template, title):
    """O stylesheet.css de fábrica: as cores da Moldura. Os outros temas vêm da Central, numa folha à parte."""
    c = completa(DATA['cores'])
    return f"/* {title}: gerado de stylesheet.tpl.css. Mude lá, não aqui. */\n\n" + fill(template, {**c, **medidas()}, rgb_de(c))

# ---------------------------------------------------------------- perguntas

class Ui:
    def __init__(self, interactive): self.on = interactive
    def say(self, text=''): print(text)
    def pick(self, title, items, default, note=None):
        """items: [(valor, rótulo, dica)] -> valor escolhido."""
        if not self.on: return default
        self.say(f'\n\x1b[1m{title}\x1b[0m' + (f'  \x1b[2m{note}\x1b[0m' if note else ''))
        di = next((i for i, it in enumerate(items) if it[0] == default), 0)
        for i, (_, label, hint) in enumerate(items, 1):
            mark = '›' if i - 1 == di else ' '
            self.say(f' {mark} {i:>2}) {label}' + (f'  \x1b[2m{hint}\x1b[0m' if hint else ''))
        while True:
            raw = input(f'   Escolha [1-{len(items)}] (Enter = {di + 1}): ').strip()
            if not raw: return items[di][0]
            if raw.isdigit() and 1 <= int(raw) <= len(items): return items[int(raw) - 1][0]
            self.say('   Número inválido.')
    def yesno(self, title, default):
        if not self.on: return default
        d = 'S/n' if default else 's/N'
        while True:
            raw = input(f'\n\x1b[1m{title}\x1b[0m [{d}]: ').strip().lower()
            if not raw: return default
            if raw in ('s', 'sim', 'y', 'yes'): return True
            if raw in ('n', 'nao', 'não', 'no'): return False
            self.say('   Responda s ou n.')
    def text(self, title, default, check=None):
        if not self.on: return default
        while True:
            raw = input(f'\n\x1b[1m{title}\x1b[0m [{default}]: ').strip()
            val = raw or default
            if check is None or check(val): return val
            self.say('   Valor inválido.')

def gs(schemadir, *args):
    return subprocess.run(['gsettings', '--schemadir', str(schemadir), *args], capture_output=True, text=True)

def gs_value(raw, kind):
    raw = raw.strip()
    if kind == 'bool': return raw == 'true'
    if kind == 'int': return int(raw.split()[-1])
    if kind == 'enum': return raw.strip("'")
    if kind == 'strv': return re.findall(r"'([^']*)'", raw)
    return raw.strip("'")

def to_gs(value, kind):
    if kind == 'bool': return 'true' if value else 'false'
    if kind == 'int': return str(int(value))
    if kind == 'strv': return '[' + ', '.join("'%s'" % v for v in value) + ']'
    return "'%s'" % value

def cmd_ask(a):
    options = json.loads(Path(a.options).read_text()) if a.options and Path(a.options).exists() else {'settings': [], 'extras': []}
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not a.yes and os.environ.get('ELTOB_YES') != '1'
    ui = Ui(interactive)
    title = options.get('title', a.uuid)
    ui.say(f'\n\x1b[1m── {title} ──\x1b[0m')
    feito = CONF_DIR / f'{a.uuid}.json'
    perguntar = interactive and (a.reconfigure or not feito.exists())

    settings, extras = {}, {}
    schema_id, sdir = options.get('schema'), a.schema_dir
    for q in options.get('extras', []):
        extras[q['key']] = ui.yesno(q['label'], q.get('default', True)) if interactive else q.get('default', True)
    if perguntar and options.get('settings'):
        tmp = None
        if sdir and schema_id and not (Path(sdir) / 'gschemas.compiled').exists():
            tmp = tempfile.mkdtemp(); subprocess.run(['glib-compile-schemas', '--targetdir', tmp, sdir], check=False); sdir = tmp
        ui.say('\nOpções (Enter mantém o valor atual):')
        section = None
        for q in options['settings']:
            if q.get('section') and q['section'] != section:
                section = q['section']; ui.say(f'\n\x1b[1;34m{section}\x1b[0m')
            cur = None
            if schema_id and sdir:
                r = gs(sdir, 'get', schema_id, q['key'])
                if r.returncode == 0: cur = gs_value(r.stdout, q['type'])
            if cur is None: cur = q.get('default')
            kind = q['type']
            if kind == 'bool': val = ui.yesno(q['label'], bool(cur))
            elif kind == 'enum' or q.get('choices'):
                ch = [(c[0], c[1], None) for c in q['choices']]
                val = ui.pick(q['label'], ch, cur if cur in [c[0] for c in ch] else ch[0][0])
            elif kind == 'int':
                val = int(ui.text(q['label'] + (f" ({q['min']}–{q['max']})" if 'min' in q else ''), str(cur),
                                  lambda v, q=q: v.lstrip('-').isdigit() and q.get('min', -10**9) <= int(v) <= q.get('max', 10**9)))
            elif kind == 'strv':
                val = [s.strip() for s in ui.text(q['label'] + ' (separe por vírgula)', ', '.join(cur or []) or '', None).split(',') if s.strip()]
            else: val = ui.text(q['label'], str(cur or ''))
            if val != cur: settings[q['key']] = val
    Path(a.answers).write_text(json.dumps({'settings': settings, 'extras': extras, 'interactive': interactive}))
    return 0

def cmd_apply(a):
    ans = json.loads(Path(a.answers).read_text())
    dest = Path(a.dest)
    tpl = dest / 'stylesheet.tpl.css'
    if tpl.exists():
        (dest / 'stylesheet.css').write_text(render_css(tpl.read_text(), a.title or a.uuid))
        tpl.unlink()
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    (CONF_DIR / f'{a.uuid}.json').write_text('{"perguntado": true}\n')
    schema_id = a.schema
    for key, val in ans['settings'].items():
        opt = next((q for q in json.loads(Path(a.options).read_text())['settings'] if q['key'] == key), None)
        r = gs(dest / 'schemas', 'set', schema_id, key, to_gs(val, opt['type'] if opt else 'str'))
        print(f"  {key} = {val}" + ('' if r.returncode == 0 else f"  (falhou: {r.stderr.strip()})"))
    return 0

def cmd_render(a):
    Path(a.out).write_text(render_css(Path(a.template).read_text(), a.title or 'Extensão'))
    return 0

def cmd_extra(a):
    print('true' if json.loads(Path(a.answers).read_text())['extras'].get(a.key, True) else 'false')
    return 0

def cmd_contrast(_):
    """Falha se alguma combinação da Moldura ficar abaixo de 4,5:1."""
    c = completa(DATA['cores'])
    pares = [('tinta sobre o destaque', 'accent_ink', 'accent'), ('destaque como texto', 'accent_text', 'mantle'), ('texto', 'text', 'base'),
             ('texto nos cartões', 'text', 'surface0'), ('texto secundário', 'subtext0', 'base'), ('ok', 'ok', 'mantle'), ('atenção', 'warn', 'mantle'), ('erro', 'crit', 'mantle')]
    ruins = [(n, round(ratio(c[x], c[y]), 2)) for n, x, y in pares if ratio(c[x], c[y]) < 4.5]
    for r in ruins: print('contraste baixo:', *r)
    print('contraste ok' if not ruins else f'{len(ruins)} combinações abaixo de 4,5:1')
    return 1 if ruins else 0

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest='cmd', required=True)
    c = sp.add_parser('ask'); c.set_defaults(fn=cmd_ask)
    c.add_argument('--uuid', required=True); c.add_argument('--options'); c.add_argument('--schema-dir')
    c.add_argument('--answers', required=True); c.add_argument('--yes', action='store_true'); c.add_argument('--reconfigure', action='store_true')
    c = sp.add_parser('apply'); c.set_defaults(fn=cmd_apply)
    c.add_argument('--uuid', required=True); c.add_argument('--answers', required=True); c.add_argument('--dest', required=True)
    c.add_argument('--options'); c.add_argument('--schema'); c.add_argument('--title')
    c = sp.add_parser('render'); c.set_defaults(fn=cmd_render)
    c.add_argument('--template', required=True); c.add_argument('--out', required=True); c.add_argument('--title')
    c = sp.add_parser('extra'); c.set_defaults(fn=cmd_extra); c.add_argument('--answers', required=True); c.add_argument('key')
    c = sp.add_parser('contrast'); c.set_defaults(fn=cmd_contrast)
    a = p.parse_args()
    try: return a.fn(a)
    except (KeyboardInterrupt, EOFError): print('\nCancelado.'); return 130

if __name__ == '__main__':
    sys.exit(main())
