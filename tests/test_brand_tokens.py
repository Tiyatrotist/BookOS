import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
YUNLUO = ROOT / 'device/yunluo'
BRAND = YUNLUO / 'brand'
TOKENS = json.loads((BRAND / 'tokens.json').read_text(encoding='utf-8'))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _lum(h):
    ch = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    ch = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def allowed_hexes():
    out = set(TOKENS['fixed'].values())
    for theme in TOKENS['themes'].values():
        out.update(theme.values())
    return out


def _png(w, h):
    def chunk(tag, data):
        c = tag + data
        return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IEND', b''))


class TokenTest(unittest.TestCase):
    def test_both_themes_define_the_same_keys(self):
        t = TOKENS['themes']
        self.assertEqual(set(t['dark']), set(t['light']))
        for theme in t.values():
            for v in theme.values():
                self.assertRegex(v, r'^#[0-9a-f]{6}$')

    def test_documented_pairs_meet_wcag_aa(self):
        self.assertGreaterEqual(len(TOKENS['pairs']), 40)
        for theme, fg, bg in TOKENS['pairs']:
            t = TOKENS['themes'][theme]
            ratio = contrast(t[fg], t[bg])
            self.assertGreaterEqual(ratio, TOKENS['minContrast'], f'{theme} {fg} on {bg}: {ratio:.2f}')

    def test_files_use_only_token_colours(self):
        ok = allowed_hexes()
        files = list((YUNLUO / 'maliit').rglob('*.qml')) + [
            YUNLUO / 'bootanim/render_bootanim.py', BRAND / 'logo/bookos_logo.py',
            YUNLUO / 'bootanim/ksplash/contents/splash/Splash.qml']
        for f in files:
            text = f.read_text(encoding='utf-8')
            for m in re.finditer(r'#(?:[0-9a-fA-F]{2})?([0-9a-fA-F]{6})\b', text):
                self.assertIn('#' + m.group(1).lower(), ok, f'{f.name}: {m.group(0)}')
            for m in re.finditer(r'QColor\((\d+),\s*(\d+),\s*(\d+)', text):
                h = '#%02x%02x%02x' % tuple(map(int, m.groups()))
                self.assertIn(h, ok, f'{f.name}: {m.group(0)}')
            self.assertNotRegex(text, r'color:\s*"(?!#)[a-z]+"', f.name)

    def test_one_accent_family(self):
        text = (YUNLUO / 'maliit/bookos/BKey.qml').read_text(encoding='utf-8')
        accent = TOKENS['themes']['dark']['accent']
        self.assertIn(accent, text)
        self.assertIn(accent, (YUNLUO / 'bootanim/render_bootanim.py').read_text(encoding='utf-8'))
        self.assertNotIn('#3d7bff', text)


class LogoTest(unittest.TestCase):
    def setUp(self):
        self.logo = _load('bookos_logo', BRAND / 'logo/bookos_logo.py')

    def test_lemniscate_fits_box_and_starts_at_crossing(self):
        pts = self.logo.lemniscate_points(100, 50, 400, 120, 64)
        self.assertAlmostEqual(pts[0][0], 100, places=6)
        self.assertAlmostEqual(pts[0][1], 50, places=6)
        self.assertAlmostEqual(max(x for x, _ in pts), 300, delta=1)
        self.assertAlmostEqual(min(x for x, _ in pts), -100, delta=1)
        self.assertAlmostEqual(max(y for _, y in pts) - min(y for _, y in pts), 120, delta=1)

    def test_logo_colours_are_brand_tokens(self):
        fixed = TOKENS['fixed']
        self.assertEqual(self.logo.ORANGE_LIGHT, fixed['brand.orange.light'])
        self.assertEqual(self.logo.ORANGE_DEEP, fixed['brand.orange.deep'])
        self.assertEqual(self.logo.WHITE, fixed['logo.white'])
        self.assertGreaterEqual(contrast(fixed['brand.navy'], fixed['brand.orange.light']), 4.5)

    def test_svgs_use_brand_colours(self):
        for name in ('bookos-logo.svg', 'bookos-mark.svg'):
            text = (BRAND / 'logo' / name).read_text(encoding='utf-8')
            self.assertIn('linearGradient', text)
            for m in re.finditer(r'#[0-9a-fA-F]{6}', text):
                self.assertIn(m.group(0).lower(), allowed_hexes(), f'{name}: {m.group(0)}')

    def test_svg_path_helper_is_closed(self):
        d = self.logo.lemniscate_svg(0, 0, 100, 40)
        self.assertTrue(d.startswith('M') and d.endswith('Z'))


class ColorSchemeTest(unittest.TestCase):
    def test_files_match_generator_and_tokens(self):
        gen = _load('gen_color_schemes', BRAND / 'gen_color_schemes.py')
        triples = {','.join(str(int(h[i:i + 2], 16)) for i in (1, 3, 5)) for h in allowed_hexes()}
        for name, text in gen.generate().items():
            on_disk = (BRAND / 'color-schemes' / name).read_text(encoding='utf-8')
            self.assertEqual(on_disk, text, f'{name} is stale: run gen_color_schemes.py')
            for sec in ('Button', 'Complementary', 'Header', 'Selection', 'Tooltip', 'View', 'Window'):
                self.assertIn(f'[Colors:{sec}]', text)
            for sec in ('ColorEffects:Disabled', 'ColorEffects:Inactive', 'General', 'KDE', 'WM'):
                self.assertIn(f'[{sec}]', text)
            for m in re.finditer(r'^(?!ColorAmount|Contrast|Intensity)\w+=(\d+,\d+,\d+)$', text, re.M):
                self.assertIn(m.group(1), triples, f'{name}: {m.group(0)}')
        self.assertIn('ColorScheme=BookOSDark',
                      (BRAND / 'color-schemes/BookOSDark.colors').read_text(encoding='utf-8'))


class WallpaperTest(unittest.TestCase):
    def setUp(self):
        self.mod = _load('render_wallpaper', BRAND / 'render_wallpaper.py')
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _package(self):
        (self.tmp / 'metadata.json').write_text(json.dumps(self.mod.META), encoding='utf-8')
        for sub, _ in self.mod.VARIANTS:
            for w, h in self.mod.SIZES:
                p = self.tmp / 'contents' / sub / f'{w}x{h}.png'
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(_png(w, h))
        (self.tmp / 'contents/screenshot.png').write_bytes(_png(*self.mod.PREVIEW))

    def test_check_accepts_complete_package(self):
        self._package()
        self.assertEqual(self.mod.check(self.tmp), [])

    def test_check_reports_missing_and_wrong_size(self):
        self.assertTrue(self.mod.check(self.tmp))
        self._package()
        (self.tmp / 'contents/images_dark/1600x960.png').write_bytes(_png(10, 10))
        (self.tmp / 'contents/images/2000x1200.png').unlink()
        errs = ' '.join(self.mod.check(self.tmp))
        self.assertIn('1600x960', errs)
        self.assertIn('2000x1200.png missing', errs)

    def test_check_cli_needs_no_qt(self):
        self._package()
        r = subprocess.run([sys.executable, str(BRAND / 'render_wallpaper.py'), '--check', str(self.tmp)])
        self.assertEqual(r.returncode, 0)


class LookAndFeelTest(unittest.TestCase):
    def test_package(self):
        lnf = BRAND / 'lnf/org.bookos.desktop'
        meta = json.loads((lnf / 'metadata.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['KPackageStructure'], 'Plasma/LookAndFeel')
        self.assertEqual(meta['KPlugin']['Id'], 'org.bookos.desktop')
        d = (lnf / 'contents/defaults').read_text(encoding='utf-8')
        for line in ('[kdeglobals][General]', 'ColorScheme=BookOSDark', 'widgetStyle=Breeze',
                     'Theme=breeze-dark', '[plasmarc][Theme]', 'name=default',
                     '[Wallpaper]', 'Image=org.bookos.wallpaper', '[KSplash]', 'Theme=org.bookos.splash'):
            self.assertIn(line, d)
        # A layout script would replace the user's panels.
        self.assertFalse(list(lnf.rglob('layout.js')))


class InstallScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = dict(os.environ, BOOKOS_BRAND_TEST_ROOT=str(self.tmp))
        (self.tmp / 'etc').mkdir()
        self.release = self.tmp / 'etc/bookos-release'
        self.release.write_text('NAME=BookOS\nCODENAME=Fusion\nVERSION=0.1-yunluo-rc3\n')

    def run_install(self, *args):
        return subprocess.run(['sh', str(BRAND / 'install.sh'), *args], env=self.env,
                              capture_output=True, text=True, check=True)

    def test_syntax_and_hook(self):
        subprocess.run(['dash', '-n', str(BRAND / 'install.sh')], check=True)
        ui = (YUNLUO / 'install-ui.sh').read_text(encoding='utf-8')
        self.assertIn('brand/install.sh" ||', ui)
        text = (BRAND / 'install.sh').read_text(encoding='utf-8')
        self.assertIn('--rollback', text)
        self.assertNotRegex(text, r'>\s*\S*os-release')

    def test_install_and_rollback(self):
        self.run_install()
        self.assertTrue((self.tmp / 'usr/share/color-schemes/BookOSDark.colors').is_file())
        self.assertTrue((self.tmp / 'usr/share/plasma/look-and-feel/org.bookos.desktop/contents/defaults').is_file())
        # The wallpaper is installed only once it has been rendered into brand/out.
        rendered = (BRAND / 'out/org.bookos.wallpaper/metadata.json').is_file()
        self.assertEqual((self.tmp / 'usr/share/wallpapers/org.bookos.wallpaper').exists(), rendered)
        text = self.release.read_text(encoding='utf-8')
        self.assertIn('PRETTY_NAME="BookOS 0.1-yunluo-rc3 (Debian 13 tabanlı)"', text)
        self.assertIn('CODENAME=Fusion', text)
        self.run_install()   # idempotent: no duplicate derived keys
        self.assertEqual(self.release.read_text(encoding='utf-8').count('PRETTY_NAME='), 1)
        self.run_install('--rollback')   # back to the state after the first run
        self.assertEqual(self.release.read_text(encoding='utf-8').count('PRETTY_NAME='), 1)


class SessionStepTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / 'home'
        (self.home / '.config').mkdir(parents=True)
        (self.home / '.config/kdeglobals').write_text('orig\n')
        stubs = self.tmp / 'stubs'
        stubs.mkdir()
        self.log = self.tmp / 'log'
        for name, body in (('qdbus6', 'echo "qdbus6 $*" >> "$LOG"\n'),
                           ('kreadconfig6', 'exit 0\n'),
                           ('kwriteconfig6', 'echo "kwrite $*" >> "$LOG"\necho changed >> "$HOME/.config/kdeglobals"\n'),
                           ('plasma-apply-colorscheme', 'echo "scheme $*" >> "$LOG"\n'),
                           ('plasma-apply-wallpaperimage', 'echo "wall $*" >> "$LOG"\n')):
            (stubs / name).write_text('#!/bin/sh\n' + body)
            (stubs / name).chmod(0o755)
        self.scheme = self.tmp / 'BookOSDark.colors'
        self.scheme.write_text('x')
        (self.tmp / 'wall').mkdir()
        self.env = {'HOME': str(self.home), 'LOG': str(self.log), 'PATH': f'{stubs}:/usr/bin:/bin',
                    'BOOKOS_BRAND_SCHEME': str(self.scheme), 'BOOKOS_BRAND_WALLPAPER': str(self.tmp / 'wall')}

    def ux(self, *args):
        return subprocess.run(['sh', str(YUNLUO / 'bookos-tablet-ux.sh'), *args], env=self.env,
                              capture_output=True, text=True, check=True)

    def test_applies_once_and_rolls_back(self):
        self.ux('--session')
        text = self.log.read_text()
        self.assertIn('scheme BookOSDark', text)
        self.assertIn('Theme breeze-dark', text)
        self.assertIn(f'wall {self.tmp / "wall"}', text)
        self.assertTrue((self.home / '.local/share/bookos/brand-v2').is_file())
        self.log.write_text('')
        self.ux('--session')
        self.assertNotIn('scheme', self.log.read_text())
        self.ux('--rollback')
        self.assertEqual((self.home / '.config/kdeglobals').read_text(), 'orig\n')
        self.assertFalse((self.home / '.local/share/bookos/brand-v2').exists())

    def test_missing_scheme_is_retried_later(self):
        self.scheme.unlink()
        self.ux('--session')
        self.assertFalse((self.home / '.local/share/bookos/brand-v2').exists())


if __name__ == '__main__':
    unittest.main()
