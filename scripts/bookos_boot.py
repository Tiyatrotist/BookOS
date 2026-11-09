#!/usr/bin/env python3
"""Offline BookOS boot analysis. Never loads modules or communicates with devices."""
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import subprocess
import sys
import zipimport

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STOCK = ROOT / 'stock/yunluo_tr_global_images_OS1.0.8.0.ULYTRXM_14.0/images'
DEFAULT_KERNEL = ROOT / 'kernel/android-build/out/bookos-target-validation'
DEFAULT_LOCK = ROOT / 'config/boot-inputs.lock.json'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, capture_output=True, **kwargs).stdout


def span(data, start, size):
    require(start >= 0 and size >= 0 and start + size <= len(data), 'Truncated binary range')
    return data[start:start + size]


def align(value, page=4096):
    return (value + page - 1) // page * page


def cstring(data):
    return data.split(b'\0', 1)[0].decode('utf-8', errors='strict')


def parse_boot(data):
    require(data[:8] == b'ANDROID!', 'Not an Android boot image')
    kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from('<4I', data, 8)
    version = struct.unpack_from('<I', data, 40)[0]
    require(version == 4 and header_size == 1584, 'Only boot header v4 / 1584 is supported')
    signature_size = struct.unpack_from('<I', data, 1580)[0]
    kernel_offset = 4096
    ramdisk_offset = kernel_offset + align(kernel_size)
    signature_offset = ramdisk_offset + align(ramdisk_size)
    header = {'version': version, 'header_size': header_size, 'os_version_raw': os_version,
              'cmdline': cstring(data[44:1580]), 'kernel_size': kernel_size,
              'ramdisk_size': ramdisk_size, 'signature_size': signature_size,
              'payload_size': signature_offset + align(signature_size)}
    require(header['payload_size'] <= len(data), 'Boot payload exceeds image')
    parts = {'kernel': span(data, kernel_offset, kernel_size),
             'ramdisk': span(data, ramdisk_offset, ramdisk_size),
             'boot_signature': span(data, signature_offset, signature_size)}
    return header, parts


def parse_vendor(data):
    require(data[:8] == b'VNDRBOOT', 'Not a vendor boot image')
    version, page, kernel_addr, ramdisk_addr, ramdisk_size = struct.unpack_from('<5I', data, 8)
    header_size, dtb_size = struct.unpack_from('<2I', data, 2096)
    require(version == 4 and header_size == 2128 and page == 4096,
            'Unsupported vendor header layout')
    dtb_addr = struct.unpack_from('<Q', data, 2104)[0]
    table_size, count, entry_size, bootconfig_size = struct.unpack_from('<4I', data, 2112)
    require(entry_size == 108 and table_size == count * entry_size, 'Invalid ramdisk table size')
    ramdisk_offset = align(header_size, page)
    dtb_offset = ramdisk_offset + align(ramdisk_size, page)
    table_offset = dtb_offset + align(dtb_size, page)
    bootconfig_offset = table_offset + align(table_size, page)
    ramdisk = span(data, ramdisk_offset, ramdisk_size)
    table = span(data, table_offset, table_size)
    entries = []
    ranges = []
    for i in range(count):
        entry = table[i * entry_size:(i + 1) * entry_size]
        size, offset, kind = struct.unpack_from('<3I', entry)
        span(ramdisk, offset, size)
        ranges.append((offset, offset + size))
        entries.append({'size': size, 'offset': offset, 'type': kind,
                        'name': cstring(entry[12:44]),
                        'board_id': list(struct.unpack_from('<16I', entry, 44))})
    ordered = sorted(ranges)
    require(all(ordered[i][1] <= ordered[i + 1][0] for i in range(len(ordered) - 1)),
            'Overlapping vendor ramdisk fragments')
    header = {'version': version, 'header_size': header_size, 'page_size': page,
              'kernel_addr': kernel_addr, 'ramdisk_addr': ramdisk_addr,
              'cmdline': cstring(data[28:2076]), 'tags_addr': struct.unpack_from('<I', data, 2076)[0],
              'board': cstring(data[2080:2096]), 'dtb_addr': dtb_addr, 'dtb_size': dtb_size,
              'ramdisk_size': ramdisk_size, 'entries': entries, 'bootconfig_size': bootconfig_size,
              'payload_size': bootconfig_offset + align(bootconfig_size, page)}
    require(header['payload_size'] <= len(data), 'Vendor payload exceeds image')
    return header, {'ramdisk': ramdisk, 'dtb': span(data, dtb_offset, dtb_size),
                    'table': table, 'bootconfig': span(data, bootconfig_offset, bootconfig_size)}


def parse_cpio(data):
    """Read newc entries without extracting paths, links, owners, or device nodes."""
    entries = {}
    offset = 0
    while True:
        header = span(data, offset, 110)
        require(header[:6] in (b'070701', b'070702'), 'Expected newc CPIO ramdisk')
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        ino, mode, uid, gid, nlink, mtime, size, devmajor, devminor, rmajor, rminor, namesize, checksum = fields
        require(namesize > 0, 'Empty CPIO name field')
        namebytes = span(data, offset + 110, namesize)
        require(namebytes[-1:] == b'\0', 'Unterminated CPIO name')
        name = cstring(namebytes)
        body_offset = align(offset + 110 + namesize, 4)
        body = span(data, body_offset, size)
        offset = align(body_offset + size, 4)
        if name == 'TRAILER!!!':
            require(not any(data[offset:]), 'Unexpected data after CPIO trailer')
            break
        path = PurePosixPath(name)
        require(not path.is_absolute() and '..' not in path.parts, 'Unsafe CPIO path')
        name = str(path)
        require(name not in entries, 'Duplicate CPIO path: ' + name)
        if header[:6] == b'070702':
            require(sum(body) & 0xffffffff == checksum, 'CPIO checksum mismatch')
        entries[name] = {'mode': mode, 'uid': uid, 'gid': gid, 'nlink': nlink, 'ino': ino,
                         'data': body, 'mtime': mtime, 'dev': [devmajor, devminor, rmajor, rminor]}
    return entries


def pack_cpio(entries):
    """Create a deterministic newc archive without extracting any entry."""
    output = bytearray()

    def append(name, item):
        body = item.get('data', b'')
        encoded = name.encode() + b'\0'
        devmajor, devminor, rmajor, rminor = item.get('dev', [0, 0, 0, 0])
        fields = (item.get('ino', 0), item.get('mode', 0), item.get('uid', 0),
                  item.get('gid', 0), item.get('nlink', 1), item.get('mtime', 0),
                  len(body), devmajor, devminor, rmajor, rminor, len(encoded), 0)
        output.extend(b'070701' + b''.join(('%08x' % value).encode() for value in fields))
        output.extend(encoded)
        output.extend(bytes((-len(output)) % 4))
        output.extend(body)
        output.extend(bytes((-len(output)) % 4))

    for name, item in entries.items():
        path = PurePosixPath(name)
        require(not path.is_absolute() and '..' not in path.parts and name != 'TRAILER!!!',
                'Unsafe CPIO output path')
        append(name, item)
    append('TRAILER!!!', {'mode': 0, 'nlink': 1, 'data': b''})
    return bytes(output)


def unpack_ramdisk(data):
    if data[:4] == b'\x02\x21\x4c\x18':
        raw = run(['lz4', '-d', '-c'], input=data)
        kind = 'lz4-legacy'
    elif data[:2] == b'\x1f\x8b':
        raw = gzip.decompress(data)
        kind = 'gzip'
    else:
        raise ValueError('Unsupported ramdisk compression')
    return kind, parse_cpio(raw)


def elf_module(data):
    require(data[:6] == b'\x7fELF\x02\x01', 'Expected ELF64 little-endian module')
    machine = struct.unpack_from('<H', data, 18)[0]
    require(machine == 183, 'Non-AArch64 module')
    shoff = struct.unpack_from('<Q', data, 40)[0]
    shsize, shnum, shstr = struct.unpack_from('<3H', data, 58)
    require(shsize == 64 and 0 < shstr < shnum, 'Unsupported ELF section table')
    headers = [struct.unpack('<IIQQQQIIQQ', span(data, shoff + i * shsize, shsize)) for i in range(shnum)]
    names = span(data, headers[shstr][4], headers[shstr][5])
    sections = {cstring(names[h[0]:]): h for h in headers}
    def section(name):
        h = sections.get(name)
        return span(data, h[4], h[5]) if h else b''
    info = {}
    for item in section('.modinfo').split(b'\0'):
        if b'=' in item:
            key, value = item.decode().split('=', 1)
            info.setdefault(key, []).append(value)
    versions = section('__versions')
    require(len(versions) % 64 == 0, 'Unsupported modversion record width')
    imports = {}
    for i in range(0, len(versions), 64):
        name = cstring(versions[i + 8:i + 64])
        require(name and name not in imports, 'Invalid modversion name')
        imports[name] = struct.unpack_from('<Q', versions, i)[0] & 0xffffffff
    exports, undefined, weak = {}, [], []
    symtab = sections.get('.symtab')
    require(symtab is not None and symtab[9] == 24, 'Module symbol table missing')
    strings_header = headers[symtab[6]]
    strings = span(data, strings_header[4], strings_header[5])
    symbols = section('.symtab')
    for i in range(0, len(symbols), 24):
        nameoff, info_byte, other, index, value, size = struct.unpack_from('<IBBHQQ', symbols, i)
        name = cstring(strings[nameoff:])
        if name.startswith('__crc_') and index == 0xfff1:
            exports[name[6:]] = value & 0xffffffff
        if name and index == 0 and info_byte >> 4 in (1, 2):
            (weak if info_byte >> 4 == 2 else undefined).append(name)
    require(info.get('vermagic'), 'Module vermagic missing')
    return {'name': info.get('name', [''])[0], 'vermagic': info['vermagic'][0],
            'depends': info.get('depends', [''])[0].split(',') if info.get('depends', [''])[0] else [],
            'import_ns': info.get('import_ns', []), 'license': info.get('license', []),
            'imports': imports, 'exports': exports, 'undefined': undefined, 'weak_undefined': weak,
            'sha256': sha(data)}


def read_symvers(path):
    symbols = {}
    for line in Path(path).read_text().splitlines():
        parts = line.split()
        require(len(parts) >= 4 and parts[1] not in symbols, 'Invalid or duplicate Module.symvers entry')
        symbols[parts[1]] = {'crc': int(parts[0], 16), 'provider': parts[2],
                             'export_type': parts[3], 'namespace': parts[4] if len(parts) > 4 else ''}
    return symbols


def module_report(entries, kernel_out):
    stock = {Path(name).name: elf_module(item['data']) for name, item in entries.items()
             if name.startswith('lib/modules/') and name.endswith('.ko') and item['mode'] & 0o170000 == 0o100000}
    require(stock, 'No vendor ramdisk modules found')
    built = {}
    for line in (kernel_out / 'modules.order').read_text().splitlines():
        path = kernel_out / line
        require(path.name not in built, 'Duplicate new module basename')
        built[path.name] = elf_module(path.read_bytes())
    symvers = read_symvers(kernel_out / 'Module.symvers')
    # Retain the entire stock vendor ramdisk set; do not assume the new .ko files
    # will replace them merely because Module.symvers lists those providers.
    retained_exports = {}
    for name, module in stock.items():
        for symbol, crc in module['exports'].items():
            retained_exports.setdefault(symbol, []).append({'provider': name, 'crc': crc})
    loads = {}
    for label in ('modules.load', 'modules.load.recovery', 'vendor_dlkm.modules.load'):
        entry = entries.get('lib/modules/' + label)
        if label == 'vendor_dlkm.modules.load' and entry is None:
            continue
        require(entry is not None, 'Missing stock load list ' + label)
        loads[label] = [line.strip() for line in entry['data'].decode().splitlines()
                        if line.strip() and not line.lstrip().startswith('#')]
    new_magic = next(iter(built.values()))['vermagic']
    rows = []
    for name, module in sorted(stock.items()):
        mismatches, missing, namespaces, only_new_modules = [], [], [], []
        for symbol, crc in module['imports'].items():
            provided = symvers.get(symbol)
            if provided and provided['provider'] == 'vmlinux':
                if crc != provided['crc']:
                    mismatches.append({'symbol': symbol, 'stock_crc': hex(crc),
                                       'new_crc': hex(provided['crc']), 'provider': 'vmlinux'})
                if provided['namespace'] and provided['namespace'] not in module['import_ns']:
                    namespaces.append(symbol)
            elif symbol in retained_exports:
                providers = retained_exports[symbol]
                if not any(p['crc'] == crc for p in providers):
                    mismatches.append({'symbol': symbol, 'stock_crc': hex(crc),
                                       'retained_providers': providers})
            else:
                missing.append(symbol)
                if provided:
                    only_new_modules.append({'symbol': symbol, 'provider': provided['provider']})
        # With MODVERSIONS and __versions the 5.10 loader ignores the release
        # substring in same_magic(); compare the remainder, not just uname.
        magic_ok = module['vermagic'].partition(' ')[2] == new_magic.partition(' ')[2]
        unversioned = sorted(set(module['undefined']) - set(module['imports']))
        absent_unversioned = [s for s in unversioned if not (symvers.get(s, {}).get('provider') == 'vmlinux'
                                                            or s in retained_exports)]
        collisions = [s for s in module['exports'] if symvers.get(s, {}).get('provider') == 'vmlinux']
        counterpart = built.get(name)
        counterpart_diffs = {'imports': [], 'exports': []}
        if counterpart:
            for kind in counterpart_diffs:
                counterpart_diffs[kind] = [s for s, crc in module[kind].items()
                                          if s in counterpart[kind] and crc != counterpart[kind][s]]
        rows.append({'file': name, 'stock_vermagic': module['vermagic'], 'vermagic_flags_match': magic_ok,
                     'module_layout_crc': hex(module['imports'].get('module_layout', 0)),
                     'import_count': len(module['imports']), 'crc_mismatches': mismatches,
                     'unresolved_imports': missing, 'namespace_mismatches': namespaces,
                     'unversioned_imports': unversioned, 'unresolved_unversioned': absent_unversioned,
                     'available_only_in_new_modules': only_new_modules,
                     'new_counterpart': name in built, 'depends': module['depends'],
                     'counterpart_changed_crcs': counterpart_diffs,
                     'duplicate_kernel_exports': collisions,
                     'load_lists': [label for label, names in loads.items() if name in names],
                     'direct_checks_pass': bool(module['imports']) and magic_ok and not (
                         mismatches or missing or namespaces or absent_unversioned or collisions)})
    by_file = {row['file']: row for row in rows}
    by_modname = {module['name'].replace('-', '_'): name for name, module in stock.items()}
    # A matching leaf module is not loadable if one of its retained providers fails.
    for row in rows:
        seen, pending, blockers = set(), list(row['depends']), []
        while pending:
            dep = pending.pop()
            if dep in seen:
                continue
            seen.add(dep)
            file = by_modname.get(dep.replace('-', '_'))
            if not file:
                blockers.append(dep + ': absent from vendor ramdisk')
                continue
            dependency = by_file[file]
            if not dependency['direct_checks_pass']:
                blockers.append(file)
            pending.extend(dependency['depends'])
        row['dependency_blockers'] = sorted(blockers)
        row['closure_checks_pass'] = row['direct_checks_pass'] and not blockers
    load_status = {label: {'count': len(names), 'missing': [n for n in names if n not in stock],
                          'failed': [n for n in names if n in by_file and not by_file[n]['closure_checks_pass']]}
                   for label, names in loads.items()}
    return {'scope': 'new kernel + unchanged stock vendor ramdisk (not a mixed replacement set)',
            'stock_module_count': len(stock), 'new_module_count': len(built), 'new_vermagic': new_magic,
            'new_module_layout_crc': hex(symvers['module_layout']['crc']),
            'modules_without_new_counterpart': sorted(set(stock) - set(built)),
            'load_lists': load_status, 'direct_pass': sum(r['direct_checks_pass'] for r in rows),
            'closure_pass': sum(r['closure_checks_pass'] for r in rows),
            'compatible': all(r['closure_checks_pass'] for r in rows) and all(not x['missing'] for x in load_status.values()),
            'limits': ['Symbol CRC/namespace/import checks are necessary, not a complete runtime ABI proof.',
                       'CFI type compatibility and semantics need matching source/build artifacts and device tests.',
                       'Modules outside vendor_boot (including vendor_dlkm) are not covered.'],
            'modules': rows}, stock, built


def load_avb():
    # The existing AOSP executable contains its Python module in a ZIP archive.
    path = ROOT / 'kernel/android-build/prebuilts/kernel-build-tools/linux-x86/bin/avbtool'
    return zipimport.zipimporter(str(path)).load_module('avbtool')


def avb_report(path, avb):
    image = avb.ImageHandler(str(path), read_only=True)
    try:
        footer, header, descriptors, size = avb.Avb()._parse_image(image)
        blob = avb.Avb()._load_vbmeta_blob(image)
        verified = avb.verify_vbmeta_signature(header, blob)
        require(verified, 'Invalid embedded AVB signature: ' + str(path))
        aux = 256 + header.authentication_data_block_size
        key = span(blob, aux + header.public_key_offset, header.public_key_size)
        details = []
        for desc in descriptors:
            item = {'type': type(desc).__name__}
            for field, value in vars(desc).items():
                item[field] = value.hex() if isinstance(value, (bytes, bytearray)) else value
            details.append(item)
        return {'algorithm': avb.lookup_algorithm_by_type(header.algorithm_type)[0],
                'signature_matches_embedded_key': verified if key else None,
                'public_key_sha256': sha(key) if key else None, 'rollback_index': header.rollback_index,
                'rollback_index_location': header.rollback_index_location, 'flags': header.flags,
                'footer_original_size': footer.original_image_size if footer else None,
                'footer_vbmeta_offset': footer.vbmeta_offset if footer else None,
                'image_size': size, 'descriptors': details}, descriptors
    finally:
        image._image.close()


def extract_dlkm(images, dest, avb):
    """Read only slot-0 liblp metadata and the two small DLKM extents, no mount."""
    image = avb.ImageHandler(str(images / 'super.img'), read_only=True)
    def read(offset, size):
        require(0 <= offset <= image.image_size and 0 <= size <= image.image_size - offset,
                'liblp extent outside super image')
        image.seek(offset)
        value = image.read(size)
        require(len(value) == size, 'Truncated super image')
        return value
    try:
        geometry = read(4096, 52)
        require(struct.unpack_from('<2I', geometry) == (0x616c4467, 52), 'Invalid liblp geometry')
        require(bytes.fromhex(sha(geometry[:8] + bytes(32) + geometry[40:])) == geometry[8:40],
                'liblp geometry checksum mismatch')
        require(read(8192, 52) == geometry, 'liblp geometry backup differs')
        max_size, slots, block = struct.unpack_from('<3I', geometry, 40)
        initial = read(12288, 128)
        magic, major, minor, header_size = struct.unpack_from('<IHHI', initial)
        require(magic == 0x414c5030 and major == 10 and minor <= 2 and header_size in (128, 256),
                'Unsupported liblp metadata')
        header = read(12288, header_size)
        require(bytes.fromhex(sha(header[:12] + bytes(32) + header[44:])) == header[12:44],
                'liblp header checksum mismatch')
        tables_size = struct.unpack_from('<I', header, 44)[0]
        require(header_size + tables_size <= max_size, 'Oversized liblp metadata')
        tables = read(12288 + header_size, tables_size)
        require(bytes.fromhex(sha(tables)) == header[48:80], 'liblp table checksum mismatch')
        require(read(12288 + max_size * slots, header_size + tables_size) == header + tables,
                'liblp slot-0 backup differs')
        po, pn, ps = struct.unpack_from('<3I', header, 80)
        eo, en, es = struct.unpack_from('<3I', header, 92)
        require(ps == 52 and es == 24, 'Unsupported liblp table entry size')
        span(tables, po, pn * ps)
        span(tables, eo, en * es)
        partitions = []
        for i in range(pn):
            entry = span(tables, po + i * ps, ps)
            name = cstring(entry[:36])
            attributes, first, count, group = struct.unpack_from('<4I', entry, 36)
            require(first + count <= en, 'liblp partition extents out of range')
            extents = []
            for j in range(first, first + count):
                sectors, kind, target, source = struct.unpack('<QIQI', span(tables, eo + j * es, es))
                extents.append({'sectors': sectors, 'kind': kind, 'target': target, 'source': source})
            partitions.append({'name': name, 'attributes': attributes, 'extents': extents})
            if name in ('vendor_dlkm_a', 'odm_dlkm_a'):
                require(sum(e['sectors'] for e in extents) * 512 <= 64 * 1024**2,
                        'Unexpectedly large DLKM partition')
                with (dest / (name + '.img')).open('xb') as stream:
                    for extent in extents:
                        require(extent['source'] == 0 and extent['kind'] == 0, 'Unsupported DLKM extent')
                        stream.write(read(extent['target'] * 512, extent['sectors'] * 512))
        return {'geometry_max_size': max_size, 'metadata_slots': slots, 'logical_block_size': block,
                'geometry_and_metadata_backup_match': True, 'partitions': partitions}
    finally:
        image._image.close()


def dt_table(data):
    magic, total, hs, es, count, offset, page, version = struct.unpack_from('>8I', data)
    require(magic == 0xd7b7ab1e and hs == 32 and es == 32 and version == 0,
            'Unsupported Android DT table')
    require(total <= len(data) and offset >= hs, 'Invalid DT table bounds')
    span(data, offset, count * es)
    entries = []
    for i in range(count):
        size, start, ident, rev, *custom = struct.unpack_from('>8I', data, offset + i * es)
        require(start >= offset + count * es and start + size <= total, 'Invalid DT entry bounds')
        blob = span(data, start, size)
        require(struct.unpack_from('>I', blob)[0] == 0xd00dfeed, 'Invalid FDT magic')
        require(struct.unpack_from('>I', blob, 4)[0] == len(blob), 'FDT size mismatch')
        entries.append({'size': size, 'offset': start, 'id': ident, 'rev': rev,
                        'custom': custom, 'data': blob})
    return {'total_size': total, 'entry_offset': offset, 'page_size': page, 'version': version}, entries


def wrap_dtb(raw_dtb, original):
    info, entries = dt_table(original)
    require(len(entries) == 1, 'This profile requires a single vendor DT entry')
    start = entries[0]['offset']
    prefix = bytearray(original[:start])
    struct.pack_into('>I', prefix, 4, start + len(raw_dtb))
    struct.pack_into('>I', prefix, info['entry_offset'], len(raw_dtb))
    result = bytes(prefix) + raw_dtb
    dt_table(result)
    return result


def build_boot(stock, kernel):
    header, parts = parse_boot(stock)
    # Keep the complete original v4 header, replacing only sizes and dropping
    # the stale GKI signature. Never reuse the OEM AVB footer/signature.
    page = bytearray(stock[:4096])
    struct.pack_into('<I', page, 8, len(kernel))
    struct.pack_into('<I', page, 1580, 0)
    return bytes(page) + kernel + bytes(align(len(kernel)) - len(kernel)) + parts['ramdisk'] + bytes(
        align(len(parts['ramdisk'])) - len(parts['ramdisk']))


def build_vendor(stock, dtb, ramdisk=None):
    header, parts = parse_vendor(stock)
    ramdisk = parts['ramdisk'] if ramdisk is None else ramdisk
    page = bytearray(stock[:4096])
    struct.pack_into('<I', page, 24, len(ramdisk))
    struct.pack_into('<I', page, 2100, len(dtb))
    table = bytearray(parts['table'])
    require(len(header['entries']) == 1 and header['entries'][0]['offset'] == 0,
            'This profile requires one vendor ramdisk fragment at offset zero')
    struct.pack_into('<I', table, 0, len(ramdisk))
    def padded(value):
        return value + bytes(align(len(value)) - len(value))
    return bytes(page) + padded(ramdisk) + padded(dtb) + padded(table) + padded(parts['bootconfig'])


def partition_sizes(scatter):
    # Read both storage variants and both slots; disagreement is an error.
    sizes, current = {}, None
    for line in Path(scatter).read_text().splitlines():
        key, _, value = line.strip().partition(':')
        if key == 'partition_name':
            current = value.strip()
        elif key == 'partition_size' and current:
            size = int(value.strip(), 0)
            require(current not in sizes or sizes[current] == size, 'Scatter variants disagree')
            sizes[current] = size
    for name in ('boot', 'vendor_boot', 'dtbo'):
        require(sizes[name + '_a'] == sizes[name + '_b'], 'A/B partition sizes differ')
    return {name: sizes[name] for name in ('boot_a', 'boot_b', 'vendor_boot_a', 'vendor_boot_b', 'dtbo_a', 'dtbo_b')}


def validate_lock(lock_path, images, kernel_out):
    lock = json.loads(Path(lock_path).read_text())
    require(lock.get('schema_version') == 1, 'Unsupported input lock version')
    actual = {}
    for group, base in (('stock', images), ('kernel', kernel_out)):
        actual[group] = {}
        for name, expected in lock[group].items():
            path = base / expected['path']
            require(path.is_file(), 'Locked input missing: ' + str(path))
            value = file_sha(path)
            require(value == expected['sha256'], 'Locked input changed: ' + str(path))
            actual[group][name] = value
    avbtool = ROOT / lock['avbtool']['path']
    require(file_sha(avbtool) == lock['avbtool']['sha256'], 'Locked avbtool changed')
    return actual


def pipeline(images, kernel_out, output, lock_path=DEFAULT_LOCK, inspect_only=False):
    require(images.is_dir() and kernel_out.is_dir(), 'Input directory missing')
    locked_inputs = validate_lock(lock_path, images, kernel_out)
    output.mkdir(parents=True, exist_ok=False)
    avb = load_avb()
    stock_paths = {name: images / (name + '.img') for name in
                   ('boot', 'vendor_boot', 'dtbo', 'vbmeta', 'vbmeta_system', 'vbmeta_vendor', 'super')}
    require(all(p.is_file() for p in stock_paths.values()), 'Stock image set incomplete')
    sizes = partition_sizes(images / 'MT6789_Android_scatter.txt')
    stock_boot = stock_paths['boot'].read_bytes()
    stock_vendor = stock_paths['vendor_boot'].read_bytes()
    boot_header, boot_parts = parse_boot(stock_boot)
    vendor_header, vendor_parts = parse_vendor(stock_vendor)
    ramdisk_kind, vendor_entries = unpack_ramdisk(vendor_parts['ramdisk'])
    require(ramdisk_kind == 'lz4-legacy', 'Unexpected vendor ramdisk format')

    avb_info = {}
    avb_descriptors = {}
    for name in ('boot', 'vendor_boot', 'vbmeta', 'vbmeta_system', 'vbmeta_vendor'):
        avb_info[name], avb_descriptors[name] = avb_report(stock_paths[name], avb)
    root_key = avb_info['vbmeta']['public_key_sha256']
    require(root_key and avb_info['boot']['public_key_sha256'] == root_key,
            'Stock boot and top-level vbmeta keys differ')
    chain = {d.partition_name: sha(d.public_key) for d in avb_descriptors['vbmeta']
             if type(d).__name__ == 'AvbChainPartitionDescriptor'}
    require(chain.get('boot') == root_key, 'Top-level boot chain key differs')
    require(chain.get('vbmeta_system') == avb_info['vbmeta_system']['public_key_sha256'],
            'System chain key differs')
    require(chain.get('vbmeta_vendor') == avb_info['vbmeta_vendor']['public_key_sha256'],
            'Vendor chain key differs')

    super_report = extract_dlkm(images, output, avb)
    local_tool = ROOT / 'kernel/android-build/host-tools/usr/bin/fsck.erofs'
    library = ROOT / 'kernel/android-build/host-tools/usr/lib/x86_64-linux-gnu'
    tool = Path(os.environ.get('BOOKOS_FSCK_EROFS') or shutil.which('fsck.erofs') or local_tool)
    require(tool.is_file(), 'fsck.erofs missing; install erofs-utils or set BOOKOS_FSCK_EROFS')
    erofs_env = dict(os.environ)
    if tool == local_tool:
        erofs_env['LD_LIBRARY_PATH'] = str(library)
    erofs_version = run([tool, '--version'], env=erofs_env, text=True).strip()
    for name in ('vendor_dlkm_a', 'odm_dlkm_a'):
        run([tool, '--extract=' + str(output / (name + '-root')), output / (name + '.img')], env=erofs_env)

    dlkm_root = output / 'vendor_dlkm_a-root/lib/modules'
    require(dlkm_root.is_dir(), 'vendor_dlkm has no lib/modules')
    extra = {}
    duplicate_files = []
    for path in dlkm_root.glob('*.ko'):
        if path.is_symlink() or not path.is_file():
            continue
        target = 'lib/modules/' + path.name
        if target in vendor_entries:
            require(vendor_entries[target]['data'] == path.read_bytes(),
                    'Differing duplicate module in vendor_boot and vendor_dlkm: ' + path.name)
            duplicate_files.append(path.name)
        else:
            vendor_entries[target] = {'mode': 0o100644, 'data': path.read_bytes()}
            extra[path.name] = file_sha(path)
    load_path = dlkm_root / 'modules.load'
    if load_path.is_file():
        vendor_entries['lib/modules/vendor_dlkm.modules.load'] = {
            'mode': 0o100644, 'data': load_path.read_bytes()}
    abi, stock_modules, new_modules = module_report(vendor_entries, kernel_out)
    abi['scope'] = 'new kernel + unchanged stock vendor_boot and vendor_dlkm modules'
    abi['identical_modules_present_in_both_stock_partitions'] = sorted(duplicate_files)
    abi['stock_vendor_dlkm_added_files'] = extra
    failed_files = [row['file'] for row in abi['modules'] if not row['closure_checks_pass']]
    module_paths = {Path(line).name: kernel_out / line
                    for line in (kernel_out / 'modules.order').read_text().splitlines()}
    simulations = {}
    for filename in failed_files:
        if filename not in module_paths:
            continue
        replaced = {name: dict(item) for name, item in vendor_entries.items()}
        targets = [name for name in replaced if name.startswith('lib/modules/') and
                   Path(name).name == filename and name.endswith('.ko')]
        require(targets, 'Failed module not found in vendor module set')
        new_data = module_paths[filename].read_bytes()
        for name in targets:
            replaced[name] = dict(replaced[name], data=new_data)
        simulated, _, _ = module_report(replaced, kernel_out)
        simulations[filename] = {
            'compatible_by_offline_checks': simulated['compatible'],
            'direct_pass': simulated['direct_pass'], 'closure_pass': simulated['closure_pass'],
            'scope': 'replace same basename everywhere in analyzed vendor module set',
            'limits': ['This is not a runtime or hardware proof.',
                       'A real package must update every duplicate copy and regenerate metadata/AVB.']}
    abi['minimal_replacement_simulations'] = simulations
    save_json(output / 'module-abi.json', abi)

    kernel = (kernel_out / 'arch/arm64/boot/Image.gz').read_bytes()
    require(kernel[:2] == b'\x1f\x8b' and gzip.decompress(kernel)[56:60] == b'ARM\x64',
            'Invalid new ARM64 Image.gz')
    new_raw_dtb = (kernel_out / 'arch/arm64/boot/dts/mediatek/mt6789.dtb').read_bytes()
    require(struct.unpack_from('>2I', new_raw_dtb) == (0xd00dfeed, len(new_raw_dtb)), 'Invalid new DTB')
    _, stock_vendor_dtbs = dt_table(vendor_parts['dtb'])
    dtbo_info, dtbos = dt_table(stock_paths['dtbo'].read_bytes())
    require(len(stock_vendor_dtbs) == 1 and dtbos, 'Unexpected stock DT table cardinality')
    wrapped_new_dtb = wrap_dtb(new_raw_dtb, vendor_parts['dtb'])
    (output / 'new-vendor-dtb.img').write_bytes(wrapped_new_dtb)
    # Apply every stock overlay to both bases. This establishes structural
    # applicability, not behavioral correctness on hardware.
    overlay_report = []
    for label, base in (('stock', stock_vendor_dtbs[0]['data']), ('new', new_raw_dtb)):
        base_path = output / (label + '-base.dtb')
        base_path.write_bytes(base)
        current = base_path
        for index, entry in enumerate(dtbos):
            overlay = output / ('stock-overlay-%d.dtbo' % index)
            overlay.write_bytes(entry['data'])
            combined = output / ('%s-overlay-%d.dtb' % (label, index))
            run(['fdtoverlay', '-i', current, '-o', combined, overlay])
            current = combined
        overlay_report.append({'base': label, 'overlays_applied': len(dtbos),
                               'result_sha256': file_sha(current)})

    boot_candidate = build_boot(stock_boot, kernel)
    vendor_candidate = build_vendor(stock_vendor, wrapped_new_dtb)
    boot_path = output / 'boot-analysis-UNSIGNED.img'
    vendor_path = output / 'vendor_boot-new-dtb-analysis-UNSIGNED.img'
    boot_path.write_bytes(boot_candidate)
    vendor_path.write_bytes(vendor_candidate)
    new_boot_header, new_boot_parts = parse_boot(boot_candidate)
    new_vendor_header, new_vendor_parts = parse_vendor(vendor_candidate)
    require(new_boot_parts['kernel'] == kernel and new_boot_parts['ramdisk'] == boot_parts['ramdisk'],
            'Boot candidate component mismatch')
    require(new_vendor_parts['ramdisk'] == vendor_parts['ramdisk'] and new_vendor_parts['dtb'] == wrapped_new_dtb,
            'Vendor candidate component mismatch')
    require(new_vendor_parts['table'] == vendor_parts['table'] and
            new_vendor_parts['bootconfig'] == vendor_parts['bootconfig'], 'Vendor metadata changed')
    require(len(boot_candidate) <= sizes['boot_a'] and len(vendor_candidate) <= sizes['vendor_boot_a'],
            'Candidate exceeds partition payload size')
    require(new_boot_header['signature_size'] == 0 and boot_candidate[-64:-60] != b'AVBf',
            'Candidate must not carry a copied stock signature or AVB footer')

    dt_report = {'stock_vendor_table': {k: v for k, v in dt_table(vendor_parts['dtb'])[0].items()},
                 'stock_dtbo_table': dtbo_info, 'new_wrapped_table': dt_table(wrapped_new_dtb)[0],
                 'overlay_application': overlay_report,
                 'limits': ['Overlay application proves only that references can be resolved.',
                            'DT semantic and hardware correctness remains unverified.']}
    save_json(output / 'device-tree.json', dt_report)
    manifest = {'status': 'offline-structure-valid-but-NOT-device-approved',
                'input_lock_verified': locked_inputs,
                'stock_inputs': {name: {'bytes': path.stat().st_size,
                                        'sha256': locked_inputs['stock'][name]}
                                 for name, path in stock_paths.items()},
                'kernel_inputs': {'Image.gz': file_sha(kernel_out / 'arch/arm64/boot/Image.gz'),
                                  'dtb': file_sha(kernel_out / 'arch/arm64/boot/dts/mediatek/mt6789.dtb'),
                                  'Module.symvers': file_sha(kernel_out / 'Module.symvers')},
                'headers': {'stock_boot': boot_header, 'new_boot': new_boot_header,
                            'stock_vendor_boot': vendor_header, 'new_vendor_boot': new_vendor_header},
                'partition_sizes': sizes, 'avb': avb_info, 'avb_chain_keys_match': True,
                'super': super_report, 'erofs_tool': erofs_version,
                'module_abi_compatible': abi['compatible'],
                'device_tree': dt_report,
                'artifacts': {path.name: {'bytes': path.stat().st_size, 'sha256': file_sha(path)}
                              for path in (boot_path, vendor_path, output / 'new-vendor-dtb.img')},
                'blockers': [], 'device_operations_performed': []}
    if not abi['compatible']:
        manifest['blockers'].append('Stock vendor module compatibility gate failed; see module-abi.json')
    manifest['blockers'].extend([
        'Candidate boot and vendor_boot images are unsigned and have no valid OEM AVB footer.',
        'GKI boot_signature was intentionally omitted because the stock signature is stale.',
        'Device-tree behavior and device boot remain untested.',
        'Current active slot and device rollback-index state are unknown offline.'])
    save_json(output / 'offline-validation.json', manifest)
    return manifest, (0 if inspect_only else 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('inspect', 'gate'))
    parser.add_argument('--stock-images', type=Path, default=DEFAULT_STOCK)
    parser.add_argument('--kernel-out', type=Path, default=DEFAULT_KERNEL)
    parser.add_argument('--lock', type=Path, default=DEFAULT_LOCK)
    parser.add_argument('--out', type=Path, required=True,
                        help='must be a new directory; inputs are never modified')
    args = parser.parse_args()
    try:
        manifest, status = pipeline(args.stock_images.resolve(), args.kernel_out.resolve(),
                                    args.out.resolve(), args.lock.resolve(), args.action == 'inspect')
        print(json.dumps({'status': manifest['status'], 'blockers': manifest['blockers']}, indent=2))
        if args.action == 'gate' and not manifest['blockers']:
            status = 0
        return status
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print('bookos-boot: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
