import importlib.util
from pathlib import Path
import struct
import unittest

MODULE = Path(__file__).resolve().parents[1] / 'scripts/bookos_boot.py'
spec = importlib.util.spec_from_file_location('bookos_boot', MODULE)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


class OfflineSafetyTests(unittest.TestCase):
    def test_cpio_path_traversal_is_rejected(self):
        name = b'../escape\0'
        body = b'x'
        fields = [1, 0o100644, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(name), 0]
        entry = b'070701' + b''.join(('%08x' % x).encode() for x in fields) + name
        entry += bytes((-len(entry)) % 4) + body
        entry += bytes((-len(entry)) % 4)
        with self.assertRaisesRegex(ValueError, 'Unsafe CPIO path'):
            b.parse_cpio(entry)

    def test_cpio_repack_preserves_entry_metadata_and_payload(self):
        entries = {
            'lib': {'ino': 1, 'mode': 0o040755, 'uid': 0, 'gid': 0, 'nlink': 2,
                    'mtime': 7, 'dev': [0, 0, 0, 0], 'data': b''},
            'lib/module.ko': {'ino': 2, 'mode': 0o100644, 'uid': 0, 'gid': 0,
                              'nlink': 1, 'mtime': 8, 'dev': [0, 0, 0, 0], 'data': b'ELF'},
        }
        self.assertEqual(b.parse_cpio(b.pack_cpio(entries)), entries)


class OfflineParserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = b.DEFAULT_STOCK
        cls.kernel = b.DEFAULT_KERNEL / 'arch/arm64/boot/Image.gz'
        if not cls.images.is_dir() or not cls.kernel.is_file():
            raise unittest.SkipTest('local stock/kernel fixtures are absent')
        cls.boot = (cls.images / 'boot.img').read_bytes()
        cls.vendor = (cls.images / 'vendor_boot.img').read_bytes()

    def test_candidate_drops_stale_boot_signatures(self):
        old_header, old_parts = b.parse_boot(self.boot)
        new_kernel = self.kernel.read_bytes()
        candidate = b.build_boot(self.boot, new_kernel)
        header, parts = b.parse_boot(candidate)
        self.assertEqual(old_header['signature_size'], 4096)
        self.assertEqual(header['signature_size'], 0)
        self.assertEqual(parts['kernel'], new_kernel)
        self.assertEqual(parts['ramdisk'], old_parts['ramdisk'])
        self.assertNotEqual(candidate[-64:-60], b'AVBf')

    def test_vendor_repack_changes_only_dtb_component(self):
        old_header, old_parts = b.parse_vendor(self.vendor)
        new_dtb = (b.DEFAULT_KERNEL / 'arch/arm64/boot/dts/mediatek/mt6789.dtb').read_bytes()
        wrapped = b.wrap_dtb(new_dtb, old_parts['dtb'])
        candidate = b.build_vendor(self.vendor, wrapped)
        new_header, new_parts = b.parse_vendor(candidate)
        self.assertEqual(new_parts['ramdisk'], old_parts['ramdisk'])
        self.assertEqual(new_parts['table'], old_parts['table'])
        self.assertEqual(new_parts['bootconfig'], old_parts['bootconfig'])
        self.assertEqual(new_parts['dtb'], wrapped)
        self.assertEqual(new_header['dtb_addr'], old_header['dtb_addr'])

    def test_vendor_repack_can_replace_ramdisk_and_updates_table(self):
        old_header, old_parts = b.parse_vendor(self.vendor)
        replacement = old_parts['ramdisk'] + b'bookos'
        candidate = b.build_vendor(self.vendor, old_parts['dtb'], replacement)
        new_header, new_parts = b.parse_vendor(candidate)
        self.assertEqual(new_parts['ramdisk'], replacement)
        self.assertEqual(new_header['ramdisk_size'], len(replacement))
        self.assertEqual(new_header['entries'][0]['size'], len(replacement))
        self.assertEqual(new_parts['dtb'], old_parts['dtb'])

    def test_parser_rejects_wrong_header_versions(self):
        image = bytearray(self.boot)
        struct.pack_into('<I', image, 40, 3)
        with self.assertRaisesRegex(ValueError, 'header v4'):
            b.parse_boot(bytes(image))


if __name__ == '__main__':
    unittest.main()
