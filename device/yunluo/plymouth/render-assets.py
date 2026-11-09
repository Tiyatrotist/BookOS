#!/usr/bin/env python3
"""Generate the minimal Plymouth theme assets; Pillow and DejaVu Sans required.

Only the infinity glyph rotates. No video player, gradients, glow or audio.
Run: python render-assets.py /path/to/DejaVuSans.ttf /path/to/bookos
"""
from pathlib import Path
import hashlib
import math
import sys
from PIL import Image, ImageDraw, ImageFont

font_path, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
scale = 4
font = ImageFont.truetype(str(font_path), 80 * scale)
letters = Image.new('RGBA', (400 * scale, 160 * scale))
draw = ImageDraw.Draw(letters)
for text, x in [('B', 17), ('kOS', 208)]:
    box = draw.textbbox((0, 0), text, font=font)
    draw.text((x * scale - box[0], 80 * scale - (box[1] + box[3]) / 2),
              text, font=font, fill='white')
letters = letters.resize((400, 160), Image.Resampling.LANCZOS)
letters.save(out / 'letters.png')
letters.transpose(Image.Transpose.ROTATE_90).save(out / 'letters-portrait.png')
glyph = Image.new('RGBA', (128 * scale, 128 * scale))
points = [(scale * (64 + 48 * math.cos(t * math.tau / 720)),
           scale * (64 + 24 * math.sin(t * math.tau / 360))) for t in range(721)]
ImageDraw.Draw(glyph).line(points, fill='white', width=6 * scale, joint='curve')
preview = []
for i in range(72):
    frame = glyph.rotate(-360 * i / 72, resample=Image.Resampling.BICUBIC)
    frame = frame.resize((128, 128), Image.Resampling.LANCZOS)
    frame.save(out / f'infinity-{i}.png')
    frame.transpose(Image.Transpose.ROTATE_90).save(out / f'infinity-portrait-{i}.png')
    screen = Image.new('RGBA', (1000, 600), 'black')
    screen.alpha_composite(letters, (300, 220))
    screen.alpha_composite(frame, (300 + 140 - 64, 300 - 64))
    preview.append(screen.convert('RGB'))
preview[0].save(out.parent / 'preview.png')
preview[0].save(out.parent / 'preview.gif', save_all=True, append_images=preview[1:],
                duration=[40, 40, 45] * 24, loop=0, disposal=2)
(out / 'assets.sha256').write_text(''.join(
    f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n'
    for p in sorted(out.glob('*.png'))))
print('font sha256:', hashlib.sha256(font_path.read_bytes()).hexdigest())
