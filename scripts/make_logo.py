# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Draws Garage Pro's own logo (NOTICE term 4: a distributed modified version uses its own name and logo).

    python scripts/make_logo.py

Writes the app icon (assets/garagepro-icon.svg, its PNG sizes, assets/garagepro.icns for macOS and
assets/garagepro.ico for Windows), the same icon at ui/art/garagepro-icon.svg for the page, and the wordmark at
ui/art/garagepro-wordmark.svg. The letters are outlines of Archivo (ui/fonts, SIL Open Font License), drawn as paths so
the SVGs look the same everywhere without loading a font. Needs fontTools, brotli, Pillow and rsvg-convert.

The design: a roof line over the letters GP on a night-navy tile, the roof in a fuchsia-to-orange gradient, a short bar
under the letters. Nothing in it comes from Save Garage's icon (a garage door opening onto a sunset).
"""
import io
import subprocess
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / 'ui' / 'fonts' / 'archivo-display.woff2'
NAVY_TOP, NAVY_BOTTOM = '#221650', '#0d0a1f'
GOLD, CORAL = '#ff2d8a', '#ff8a3d'      # the theme's fuchsia and sunset orange
WHITE = '#f6f3ff'


def font(weight, width):
    f = TTFont(FONT)
    return instancer.instantiateVariableFont(f, {'wght': weight, 'wdth': width})


def text_path(f, text, size, x, baseline, tracking=0.0):
    """(svg path data, advance width) for text set from x on baseline, at size px."""
    gs, cmap, hmtx = f.getGlyphSet(), f.getBestCmap(), f['hmtx']
    scale = size / f['head'].unitsPerEm
    pen = SVGPathPen(gs)
    cur = x
    for ch in text:
        name = cmap[ord(ch)]
        tp = TransformPen(pen, (scale, 0, 0, -scale, cur, baseline))
        gs[name].draw(tp)
        cur += hmtx[name][0] * scale + tracking * size
    return pen.getCommands(), cur - x - tracking * size


def ink_box(f, text, size):
    """The drawn box (xMin, yMin, xMax, yMax) of text set at x=0, baseline 0, in font units scaled to size."""
    gs, cmap, hmtx = f.getGlyphSet(), f.getBestCmap(), f['hmtx']
    scale = size / f['head'].unitsPerEm
    bp = BoundsPen(gs)
    cur = 0
    for ch in text:
        name = cmap[ord(ch)]
        gs[name].draw(TransformPen(bp, (scale, 0, 0, -scale, cur, 0)))
        cur += hmtx[name][0] * scale
    return bp.bounds


def icon_svg(f, size=512, rx=112):
    gp = gp_path(f)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="{size}" height="{size}">
<!-- Garage Pro app icon (scripts/make_logo.py): a roof line over GP. Letters: Archivo, SIL Open Font License. -->
<defs>
<linearGradient id="gp-tile" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{NAVY_TOP}"/><stop offset="1" stop-color="{NAVY_BOTTOM}"/></linearGradient>
<linearGradient id="gp-roof" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{GOLD}"/><stop offset="1" stop-color="{CORAL}"/></linearGradient>
<radialGradient id="gp-glow" cx=".5" cy=".18" r=".7"><stop offset="0" stop-color="{CORAL}" stop-opacity=".28"/><stop offset="1" stop-color="{CORAL}" stop-opacity="0"/></radialGradient>
</defs>
<rect width="512" height="512" rx="{rx}" fill="url(#gp-tile)"/>
<rect width="512" height="512" rx="{rx}" fill="url(#gp-glow)"/>
<path d="M84 196 L256 92 L428 196" fill="none" stroke="url(#gp-roof)" stroke-width="34" stroke-linecap="round" stroke-linejoin="round"/>
<path d="{gp}" fill="{WHITE}"/>
<rect x="176" y="404" width="160" height="18" rx="9" fill="url(#gp-roof)"/>
<rect x="0.5" y="0.5" width="511" height="511" rx="{rx - .5}" fill="none" stroke="#ffffff" stroke-opacity=".08"/>
</svg>
'''


def gp_path(f):
    """The GP letters of the icon, in its 512 x 512 frame."""
    x0, _, x1, _ = ink_box(f, 'GP', 236)
    return text_path(f, 'GP', 236, (512 - (x1 - x0)) / 2 - x0, 372)[0]


def wordmark_svg(f_bold, f_icon):
    h = 30
    size = 25
    mark = 30
    gap = 9
    garage, wg = text_path(f_bold, 'GARAGE', size, mark + gap, 24.5, tracking=0.02)
    pro_x = mark + gap + wg + 0.30 * size
    pro, wp = text_path(f_bold, 'PRO', size, pro_x, 24.5, tracking=0.02)
    width = round(pro_x + wp + 2)
    k = mark / 512
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {h}" width="{width}" height="{h}">
<!-- Garage Pro wordmark (scripts/make_logo.py). Letters: Archivo, SIL Open Font License. -->
<title>Garage Pro</title>
<defs>
<linearGradient id="gpw-tile" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{NAVY_TOP}"/><stop offset="1" stop-color="{NAVY_BOTTOM}"/></linearGradient>
<linearGradient id="gpw-roof" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{GOLD}"/><stop offset="1" stop-color="{CORAL}"/></linearGradient>
</defs>
<g transform="scale({k:.6f})">
<rect width="512" height="512" rx="112" fill="url(#gpw-tile)"/>
<path d="M84 196 L256 92 L428 196" fill="none" stroke="url(#gpw-roof)" stroke-width="38" stroke-linecap="round" stroke-linejoin="round"/>
<path d="{gp_path(f_icon)}" fill="{WHITE}"/>
<rect x="176" y="404" width="160" height="22" rx="11" fill="url(#gpw-roof)"/>
<rect x="0.5" y="0.5" width="511" height="511" rx="111.5" fill="none" stroke="#ffffff" stroke-opacity=".14"/>
</g>
<path d="{garage}" fill="{WHITE}"/>
<path d="{pro}" fill="url(#gpw-roof)"/>
</svg>
'''


def png(svg_path, size):
    return subprocess.run(['rsvg-convert', '-w', str(size), '-h', str(size), str(svg_path)], check=True,
                          capture_output=True).stdout


def main():
    f_icon = font(900, 72)
    f_word = font(800, 80)
    icon = ROOT / 'assets' / 'garagepro-icon.svg'
    icon.write_text(icon_svg(f_icon), encoding='utf-8')
    (ROOT / 'ui' / 'art' / 'garagepro-icon.svg').write_text(icon_svg(f_icon), encoding='utf-8')
    (ROOT / 'ui' / 'art' / 'garagepro-wordmark.svg').write_text(wordmark_svg(f_word, f_icon), encoding='utf-8')
    images = {}
    for size in (16, 32, 48, 64, 128, 256, 512, 1024):
        data = png(icon, size)
        images[size] = Image.open(io.BytesIO(data)).convert('RGBA')
        if size <= 512:
            (ROOT / 'assets' / f'garagepro-icon-{size}.png').write_bytes(data)
    images[1024].save(ROOT / 'assets' / 'garagepro.icns', sizes=[(s, s) for s in (16, 32, 64, 128, 256, 512, 1024)])
    images[256].save(ROOT / 'assets' / 'garagepro.ico', sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])
    print('wrote the Garage Pro icon, wordmark, PNGs, .icns and .ico')


if __name__ == '__main__':
    main()
