#!/usr/bin/env python3
"""Generate the Plasma .colors files from tokens.json (the single source).

Usage: gen_color_schemes.py [OUTDIR]   default: color-schemes/ next to this file
The test suite regenerates and compares, so the files cannot drift from tokens.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = {'dark': ('BookOSDark', 'BookOS Koyu'), 'light': ('BookOSLight', 'BookOS Açık')}


def rgb(h):
    return ','.join(str(int(h[i:i + 2], 16)) for i in (1, 3, 5))


def build(t, scheme, title):
    c = lambda k: rgb(t[k])  # noqa: E731
    # Disabled/inactive effects fade toward text.disabled instead of Breeze's grey.
    out = [
        '[ColorEffects:Disabled]', f'Color={c("text.disabled")}', 'ColorAmount=0.3',
        'ColorEffect=2', 'ContrastAmount=0.1', 'ContrastEffect=1', 'IntensityAmount=0',
        'IntensityEffect=0', '',
        '[ColorEffects:Inactive]', 'ChangeSelectionColor=true', f'Color={c("text.disabled")}',
        'ColorAmount=0.025', 'ColorEffect=2', 'ContrastAmount=0.1', 'ContrastEffect=2',
        'Enable=false', 'IntensityAmount=0', 'IntensityEffect=0', '']

    def block(name, bg, alt, fg=('text.primary', 'text.secondary'), active='accent.text',
              link='accent.text', visited='info'):
        out.extend([
            f'[Colors:{name}]', f'BackgroundAlternate={c(alt)}', f'BackgroundNormal={c(bg)}',
            f'DecorationFocus={c("focus")}', f'DecorationHover={c("accent.hover")}',
            f'ForegroundActive={c(active)}', f'ForegroundInactive={c(fg[1])}',
            f'ForegroundLink={c(link)}', f'ForegroundNegative={c("danger")}',
            f'ForegroundNeutral={c("warning")}', f'ForegroundNormal={c(fg[0])}',
            f'ForegroundPositive={c("success")}', f'ForegroundVisited={c(visited)}', ''])

    block('Button', 'surface', 'surface.high')
    block('Complementary', 'bg.base', 'bg.window')
    block('Header', 'bg.raised', 'bg.window')
    block('Selection', 'selection', 'accent.pressed', fg=('selection.text', 'selection.text'),
          active='selection.text', link='selection.text', visited='selection.text')
    block('Tooltip', 'bg.raised', 'bg.window')
    block('View', 'bg.base' if scheme == 'BookOSDark' else 'bg.raised', 'bg.window')
    block('Window', 'bg.window', 'bg.raised')
    out.extend([
        '[General]', f'ColorScheme={scheme}', f'Name={title}', 'shadeSortColumn=true', '',
        '[KDE]', 'contrast=4', '',
        '[WM]', f'activeBackground={c("bg.raised")}', f'activeBlend={c("text.primary")}',
        f'activeForeground={c("text.primary")}', f'inactiveBackground={c("bg.window")}',
        f'inactiveBlend={c("text.disabled")}', f'inactiveForeground={c("text.secondary")}', ''])
    return '\n'.join(out)


def generate():
    themes = json.loads((HERE / 'tokens.json').read_text(encoding='utf-8'))['themes']
    return {f'{NAMES[k][0]}.colors': build(themes[k], *NAMES[k]) for k in NAMES}


if __name__ == '__main__':
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'color-schemes'
    dest.mkdir(parents=True, exist_ok=True)
    for name, text in generate().items():
        (dest / name).write_text(text, encoding='utf-8', newline='\n')
