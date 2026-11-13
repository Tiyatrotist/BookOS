#!/usr/bin/python3
"""bookos: BookOS yönetim komutu (durum, doktor, performans, günlük, güncelleme).

Installed as /usr/local/bin/bookos. python3 standard library only. Human output
is Turkish; --json prints the same facts with stable English keys. Every file
the commands read goes through paths() so tests can point them at a fake root.
"""
import argparse
import csv
import datetime
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time

EXIT_USAGE, EXIT_NOBUNDLE, EXIT_BADSUM, EXIT_FAILED = 64, 66, 65, 70
EXIT_BADBUNDLE, EXIT_NOTROOT, EXIT_UNCOMMITTED = 78, 77, 79
DOCTOR_EXIT_CAP = 100
HELPERS = ('power_button', 'dpms_wayland', 'autorotate', 'bookos-osk-keys', 'maliit-keyboard')
LIBEXEC = '/usr/local/libexec/bookos'
# Must mirror rootfs-overlay/etc/sudoers.d/bookos (checked by `bookos doktor`).
PINNED_SUDO = ((LIBEXEC + '/bookos-panel-restore', ''), (LIBEXEC + '/bookos-osk-udev', ''),
               (LIBEXEC + '/bookos-power-helper', None), (LIBEXEC + '/bookos-sysinfo', ''),
               (LIBEXEC + '/bookos-switch', 'android'), (LIBEXEC + '/bookos-switch', 'linux'),
               ('/usr/local/sbin/bookos-mtk-pq-bypass', 'neutral'))
THEME_FILES = ('/usr/share/plasma/look-and-feel/org.bookos.splash/contents/splash/Splash.qml',
               '/etc/xdg/ksplashrc')
HISTORY_FIELDS = ('timestamp', 'version', 'uptime_s', 'boot_to_ready_s', 'cpu_busy_pct',
                  'load1', 'ram_used_mb')
BACKUP_RE = re.compile(r'^\d{8}T\d{6}$')
SHA_RE = re.compile(r'^[0-9a-fA-F]{64}$')
STAMP_RE = re.compile(r'^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d{4}) (.*)$')


def paths(root=''):
    """All filesystem locations used, prefixed by `root` (empty on the device)."""
    p = {
        'release': '/etc/bookos-release', 'mounts': '/proc/mounts', 'stat': '/proc/stat',
        'uptime': '/proc/uptime', 'meminfo': '/proc/meminfo', 'loadavg': '/proc/loadavg',
        'proc': '/proc', 'power': '/sys/class/power_supply', 'thermal': '/sys/class/thermal',
        'net': '/sys/class/net', 'input': '/sys/class/input', 'udev': '/run/udev/data',
        'switch_mode': '/run/bookos-mode', 'switch_result': '/run/bookos-switch.result',
        'android_data': '/mnt/android-data', 'tmp': '/tmp', 'rootfs': '/',
        'runtime_log': '/mnt/android-data/local/tmp/bookos-runtime.log',
        'gui_ready': '/mnt/android-data/local/tmp/bookos-gui.ready',
        'android_tmp': '/mnt/android-data/local/tmp', 'history': '/var/lib/bookos/history.log',
        'backups': '/var/backups/bookos-ui', 'stage': '/root/bookos-stage',
        'sysinfo': LIBEXEC + '/bookos-sysinfo', 'perf_history': '~/.local/share/bookos/perf-history.csv',
    }
    out = {k: (root + v if k != 'perf_history' else v) for k, v in p.items()}
    if root:
        out['rootfs'] = root or '/'
    return out


def run_cmd(cmd, timeout=10):
    """(returncode, stdout); (127, '') when the command cannot run at all."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        return 127, ''


def read_text(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return f.read()
    except OSError:
        return None


def parse_kv(text):
    out = {}
    for line in (text or '').splitlines():
        key, sep, value = line.partition('=')
        if sep and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key.strip()):
            out[key.strip()] = value.strip().strip('"\'')
    return out


def read_kv(path):
    return parse_kv(read_text(path))


# ---------------------------------------------------------------- collectors

def boot_committed(mounts_text):
    """False while Android's /data checkpoint is active; None when unreadable."""
    if mounts_text is None:
        return None
    pattern = re.compile(r'^[^ ]+ (?:/mnt/android-data|/data) f2fs [^ ]*checkpoint=disable')
    return not any(pattern.match(line) for line in mounts_text.splitlines())


def parse_proc_stat(text):
    """(cpu counters [user..steal], btime epoch) from /proc/stat text."""
    cpu, btime = None, None
    for line in (text or '').splitlines():
        parts = line.split()
        if parts[:1] == ['cpu']:
            cpu = [int(x) for x in parts[1:9]]
        elif parts[:1] == ['btime']:
            btime = int(parts[1])
    return cpu, btime


def cpu_busy_pct(a, b):
    """Busy percentage between two /proc/stat samples (idle = idle + iowait)."""
    total = sum(b) - sum(a)
    if total <= 0:
        return 0.0
    idle = (b[3] + b[4]) - (a[3] + a[4])
    return round(max(0.0, min(100.0, 100.0 * (1 - idle / total))), 1)


def parse_meminfo(text):
    kb = {}
    for line in (text or '').splitlines():
        m = re.match(r'(\w+):\s+(\d+) kB', line)
        if m:
            kb[m.group(1)] = int(m.group(2))
    mb = lambda k: kb.get(k, 0) // 1024
    return {'total_mb': mb('MemTotal'), 'available_mb': mb('MemAvailable'),
            'swap_total_mb': mb('SwapTotal'), 'swap_free_mb': mb('SwapFree')}


def battery(p):
    for d in sorted(glob.glob(p['power'] + '/*')):
        if (read_text(d + '/type') or '').strip() != 'Battery':
            continue
        cap = (read_text(d + '/capacity') or '').strip()
        status = (read_text(d + '/status') or '').strip()
        return {'percent': int(cap) if cap.isdigit() else None, 'charging': status == 'Charging',
                'status': status}
    return None


def max_temp(p):
    """Hottest plausible thermal zone in Celsius, or None."""
    best = None
    for d in glob.glob(p['thermal'] + '/thermal_zone*'):
        raw = (read_text(d + '/temp') or '').strip()
        try:
            c = int(raw) / 1000.0
        except ValueError:
            continue
        if -20 < c < 150 and (best is None or c > best['celsius']):
            best = {'celsius': round(c, 1), 'zone': (read_text(d + '/type') or '').strip()}
    return best


def disk(path):
    try:
        u = shutil.disk_usage(path)
    except OSError:
        return None
    return {'total_mb': u.total // 2**20, 'free_mb': u.free // 2**20,
            'free_pct': round(100.0 * u.free / u.total, 1) if u.total else 0.0}


def wifi_up(p):
    seen = False
    for d in glob.glob(p['net'] + '/*'):
        if re.match(r'(wlan|wl)', os.path.basename(d)):
            seen = True
            if (read_text(d + '/operstate') or '').strip() == 'up':
                return True
    return False if seen else None


def running_helpers(p, names=HELPERS):
    found = set()
    for d in glob.glob(p['proc'] + '/[0-9]*'):
        if os.path.basename(d) == str(os.getpid()):
            continue
        cmd = (read_text(d + '/cmdline') or '').replace('\0', ' ')
        found.update(n for n in names if n in cmd)
    return {n: n in found for n in names}


def osk_state(p):
    """Whether the BookOS OSK uinput device exists and has a udev record."""
    for name in glob.glob(p['input'] + '/input*/name'):
        if (read_text(name) or '').strip() != 'BookOS OSK':
            continue
        for dev in glob.glob(os.path.dirname(name) + '/event*/dev'):
            majmin = (read_text(dev) or '').strip()
            if majmin:
                return {'present': True,
                        'published': os.path.exists('%s/c%s' % (p['udev'], majmin))}
    return {'present': False, 'published': False}


def sysinfo(p, run=run_cmd, euid=None):
    cmd = [p['sysinfo']] if (os.geteuid() if euid is None else euid) == 0 else ['sudo', '-n', p['sysinfo']]
    rc, out = run(cmd)
    return parse_kv(out) if rc == 0 else {}


def collect(p, run=run_cmd, euid=None):
    """Every fact `durum` prints; also the input to the doctor checks."""
    ready = read_kv(p['gui_ready'])
    release = read_kv(p['release'])
    up = (read_text(p['uptime']) or '').split()
    s = {
        'release': release, 'version': release.get('VERSION', 'bilinmiyor'),
        'sysinfo': sysinfo(p, run, euid),
        'gui_ready': ready.get('status') == 'ready',
        'boot_committed': boot_committed(read_text(p['mounts'])),
        'uptime_s': int(float(up[0])) if up else None,
        'battery': battery(p), 'temp': max_temp(p),
        'memory': parse_meminfo(read_text(p['meminfo'])),
        'disk': {'rootfs': disk(p['rootfs']), 'android_data': disk(p['android_data'])},
        'wifi_up': wifi_up(p), 'helpers': running_helpers(p),
    }
    s['slot'] = s['sysinfo'].get('slot')
    return s


def collect_doctor_extras(p, s, run=run_cmd, euid=None):
    """Facts only the doctor needs; kept apart so `durum` stays cheap."""
    root = 0 if (os.geteuid() if euid is None else euid) == 0 else None
    sudo = {}
    for path, arg in PINNED_SUDO:
        if root == 0:
            sudo[path] = True
            continue
        cmd = ['sudo', '-n', '-l', path] + ([arg] if arg else [])  # "" in sudoers means no arguments
        sudo[path] = run(cmd)[0] == 0
    files = {}
    for path, _ in PINNED_SUDO:
        try:
            st = os.stat(p['rootfs'].rstrip('/') + path)
            files[path] = st.st_uid == 0 and not st.st_mode & 0o022
        except OSError:
            files[path] = None
    s['sudo'], s['libexec_files'] = sudo, files
    s['osk'] = osk_state(p)
    s['theme_missing'] = [f for f in THEME_FILES if not os.path.exists(p['rootfs'].rstrip('/') + f)]
    return s


# -------------------------------------------------------------------- doctor

def res(rid, level, title, detail='', hint=''):
    return {'id': rid, 'level': level, 'title': title, 'detail': detail, 'hint': hint}


def check_boot_committed(s):
    c = s.get('boot_committed')
    if c is None:
        return [res('boot_committed', 'WARN', 'Açılış kalıcılığı okunamadı', '/proc/mounts okunamadı.')]
    if c:
        return [res('boot_committed', 'PASS', 'Açılış kalıcı (checkpoint bitti)')]
    return [res('boot_committed', 'FAIL', 'Açılış kalıcı değil: /data checkpoint etkin',
                'Bu oturumdaki tüm yazmalar yeniden başlatmada geri alınır.',
                'gui.ready içinde boot_committed=committed görünmesini bekleyin. Görünmezse '
                'B slotundan dağıtım yapın (docs/slot-a-checkpoint.md).')]


def check_boot_monitor(s):
    si = s.get('sysinfo') or {}
    if not si:
        return [res('boot_monitor', 'WARN', 'BootMonitor durumu okunamadı',
                    'bookos-sysinfo çalıştırılamadı.',
                    'sudoers kuralını ve /usr/local/libexec/bookos/bookos-sysinfo dosyasını '
                    'kontrol edin (bookos-harden-sudo ile yeniden kurun).')]
    if si.get('boot_completed') == '1':
        return [res('boot_monitor', 'PASS', 'BootMonitor: açılış tamamlandı olarak işaretli')]
    return [res('boot_monitor', 'FAIL', 'BootMonitor: sys.boot_completed ayarlı değil',
                'Xiaomi BootMonitor 20 dakika sonra cihazı yeniden başlatır.',
                'Masaüstü hazır olmadan bu işaret konmaz: gui günlüğünü inceleyin '
                '(bookos gunluk --kategori gui).')]


def check_gui_ready(s):
    if s.get('gui_ready'):
        return [res('gui_ready', 'PASS', 'Masaüstü hazır')]
    return [res('gui_ready', 'FAIL', 'Masaüstü hazır işareti yok (bookos-gui.ready)', '',
                'Günlüğe bakın: bookos gunluk --kategori gui; gerekirse bookos-restart-plasma çalıştırın.')]


def check_osk(s):
    o = s.get('osk') or {}
    if not o.get('present'):
        return [res('osk', 'FAIL', 'Ekran klavyesi aygıtı (BookOS OSK) yok', '',
                    'bookos-osk-keys çalışmıyor: oturumu yeniden başlatın, günlük: '
                    'bookos gunluk --kategori osk-keys.')]
    if not o.get('published'):
        return [res('osk', 'FAIL', 'Klavye aygıtı /run/udev/data içine yayımlanmamış',
                    'KWin libinput kaydı olmayan aygıtı yok sayar; Esc/Tab/Ctrl çalışmaz.',
                    'Çalıştırın: sudo -n /usr/local/libexec/bookos/bookos-osk-udev, sonra oturumu yeniden başlatın.')]
    return [res('osk', 'PASS', 'Ekran klavyesi aygıtı yayımlanmış')]


def check_disk(s):
    out = []
    for key, label, hint in (('rootfs', 'Kök disk', 'Paket önbelleğini temizleyin: sudo apt clean; '
                              'büyük dosyaları silin.'),
                             ('android_data', 'Android veri alanı (/mnt/android-data)',
                              'Eski yedekleri ve günlükleri silin (/var/backups/bookos-ui).')):
        d = s['disk'].get(key)
        if d is None:
            out.append(res('disk_' + key, 'WARN', label + ' okunamadı'))
            continue
        detail = 'Boş: %d MB (%%%.0f)' % (d['free_mb'], d['free_pct'])
        if d['free_pct'] < 10:
            out.append(res('disk_' + key, 'FAIL', label + ' %10 altında dolu', detail, hint))
        elif d['free_pct'] < 20:
            out.append(res('disk_' + key, 'WARN', label + ' azalıyor', detail, hint))
        else:
            out.append(res('disk_' + key, 'PASS', label + ' yeterli', detail))
    return out


def check_temp(s):
    t = s.get('temp')
    if t is None:
        return [res('temp', 'WARN', 'Sıcaklık okunamadı')]
    detail = '%.1f °C (%s)' % (t['celsius'], t['zone'] or 'bölge')
    hint = 'Cihazı sıcak ortamdan alın, ekran parlaklığını düşürün, ağır süreçleri bookos performans ile bulun.'
    if t['celsius'] > 70:
        return [res('temp', 'FAIL', 'Sıcaklık 70 °C üstünde', detail, hint)]
    if t['celsius'] > 60:
        return [res('temp', 'WARN', 'Sıcaklık yüksek', detail, hint)]
    return [res('temp', 'PASS', 'Sıcaklık normal', detail)]


def check_memory(s):
    m = s['memory']
    if not m['total_mb']:
        return [res('memory', 'WARN', 'Bellek bilgisi okunamadı')]
    pct = 100.0 * m['available_mb'] / m['total_mb']
    detail = 'Kullanılabilir: %d / %d MB' % (m['available_mb'], m['total_mb'])
    if pct < 10:
        return [res('memory', 'WARN', 'Kullanılabilir bellek %10 altında', detail,
                    'Gereksiz uygulamaları kapatın; bookos performans en çok bellek kullananları listeler.')]
    return [res('memory', 'PASS', 'Bellek yeterli', detail)]


def check_wifi(s):
    w = s.get('wifi_up')
    if w is None:
        return [res('wifi', 'WARN', 'Wi-Fi arayüzü bulunamadı')]
    if w:
        return [res('wifi', 'PASS', 'Wi-Fi bağlı')]
    return [res('wifi', 'WARN', 'Wi-Fi kapalı veya bağlı değil', '',
                'Ağ simgesinden bağlanın; sürmezse bookos gunluk --kategori network ile bakın.')]


def check_battery(s):
    b = s.get('battery')
    if b is None or b['percent'] is None:
        return [res('battery', 'WARN', 'Pil bilgisi okunamadı')]
    if b['percent'] < 15 and not b['charging']:
        return [res('battery', 'WARN', 'Pil %%%d ve şarj olmuyor' % b['percent'], '', 'Şarj cihazını takın.')]
    return [res('battery', 'PASS', 'Pil %%%d' % b['percent'])]


def check_helpers(s):
    out = []
    for name, up in s['helpers'].items():
        if up:
            out.append(res('helper_' + name, 'PASS', 'Yardımcı çalışıyor: ' + name))
        else:
            out.append(res('helper_' + name, 'FAIL', 'Yardımcı çalışmıyor: ' + name, '',
                           'Oturumu yeniden başlatın (bookos-restart-plasma); '
                           'günlük: /tmp/bookos-*.log, bookos gunluk.'))
    return out


def check_theme(s):
    missing = s.get('theme_missing') or []
    if not missing:
        return [res('theme', 'PASS', 'Açılış/tema dosyaları yerinde')]
    return [res('theme', 'WARN', 'Tema dosyaları eksik', ', '.join(missing),
                'Paketi yeniden kurun: bookos guncelle <paket> <sha256> (install-ui.sh bootanim kurar).')]


def check_sudoers(s):
    bad = [p for p, ok in (s.get('sudo') or {}).items() if not ok]
    odd = [p for p, ok in (s.get('libexec_files') or {}).items() if ok is False]
    if bad:
        return [res('sudoers', 'FAIL', 'sudoers kuralı uyuşmuyor', ', '.join(bad),
                    'Yönetici hesabıyla çalıştırın: sudo bookos-harden-sudo (kural '
                    '/usr/local/share/bookos/hardening/sudoers-bookos içinden kurulur).')]
    if odd:
        return [res('sudoers', 'FAIL', 'Kök yardımcı dosyalarının sahibi/izni güvenli değil', ', '.join(odd),
                    'Paketi yeniden kurun: bookos guncelle <paket> <sha256>.')]
    return [res('sudoers', 'PASS', 'sudoers kuralları ve kök yardımcılar tamam')]


def check_release(s):
    if s['release'].get('VERSION'):
        return [res('release', 'PASS', 'Sürüm: ' + s['release']['VERSION'])]
    return [res('release', 'WARN', '/etc/bookos-release içinde VERSION yok', '',
                'Paketi yeniden kurun: bookos guncelle <paket> <sha256>.')]


CHECKS = (check_boot_committed, check_boot_monitor, check_gui_ready, check_osk, check_helpers,
          check_sudoers, check_disk, check_temp, check_memory, check_battery, check_wifi,
          check_theme, check_release)


def run_doctor(s):
    results = [r for check in CHECKS for r in check(s)]
    counts = {lv: sum(r['level'] == lv for r in results) for lv in ('PASS', 'WARN', 'FAIL')}
    return {'checks': results, 'summary': counts,
            'exit_code': min(counts['FAIL'], DOCTOR_EXIT_CAP)}


# --------------------------------------------------------------- performance

def parse_runtime_log(text, btime=None):
    """Timeline of the newest launcher start: offsets in seconds from that line."""
    events = []
    for line in (text or '').splitlines():
        m = STAMP_RE.match(line)
        if m:
            try:
                ts = datetime.datetime.strptime(m.group(1), '%Y-%m-%dT%H:%M:%S%z').timestamp()
            except ValueError:
                continue
            events.append((ts, m.group(2)))
    starts = [i for i, (_, msg) in enumerate(events) if msg.startswith('BookOS launcher start')]
    if not starts:
        return {'start_epoch': None, 'stale': None, 'events': []}
    first = events[starts[-1]:]
    start = first[0][0]
    return {'start_epoch': start,
            'stale': bool(btime is not None and start < btime - 5),
            'events': [{'t': round(ts - start, 1), 'msg': msg} for ts, msg in first]}


def top_rss(p, n=10):
    rows = []
    for d in glob.glob(p['proc'] + '/[0-9]*'):
        st = parse_status(read_text(d + '/status'))
        if st:
            rows.append({'pid': int(os.path.basename(d)), 'name': st[0], 'rss_mb': round(st[1] / 1024, 1)})
    return sorted(rows, key=lambda r: -r['rss_mb'])[:n]


def parse_status(text):
    name = rss = None
    for line in (text or '').splitlines():
        if line.startswith('Name:'):
            name = line.split(None, 1)[1].strip() if len(line.split(None, 1)) > 1 else '?'
        elif line.startswith('VmRSS:'):
            rss = int(line.split()[1])
    return (name, rss) if name and rss is not None else None


def perf(p, seconds=3.0, sleep=time.sleep):
    a_cpu, btime = parse_proc_stat(read_text(p['stat']))
    sleep(seconds)
    b_cpu, _ = parse_proc_stat(read_text(p['stat']))
    load = (read_text(p['loadavg']) or '').split()[:3]
    log = parse_runtime_log(read_text(p['runtime_log']), btime)
    ready_s = None
    try:
        mtime = os.path.getmtime(p['gui_ready'])
        if btime is not None and mtime >= btime:
            ready_s = round(mtime - btime)
    except OSError:
        pass
    return {
        'boot_to_ready_s': ready_s, 'launcher_start_s': (round(log['start_epoch'] - btime) if
                                                         log['start_epoch'] and btime and not log['stale'] else None),
        'timeline': [] if log['stale'] else log['events'], 'timeline_stale': log['stale'],
        'cpu_busy_pct': cpu_busy_pct(a_cpu, b_cpu) if a_cpu and b_cpu else None,
        'sample_s': seconds, 'load': [float(x) for x in load] if len(load) == 3 else None,
        'top_rss': top_rss(p), 'memory': parse_meminfo(read_text(p['meminfo'])),
    }


def append_history(p, perf_result, version, uptime_s, now=None):
    """Append one trend line; the CSV is a convenience, so failures only warn."""
    path = os.path.expanduser(p['perf_history'])
    mem = perf_result['memory']
    row = {'timestamp': (now or datetime.datetime.now().astimezone()).isoformat(timespec='seconds'),
           'version': version, 'uptime_s': uptime_s, 'boot_to_ready_s': perf_result['boot_to_ready_s'],
           'cpu_busy_pct': perf_result['cpu_busy_pct'],
           'load1': (perf_result['load'] or [None])[0], 'ram_used_mb': mem['total_mb'] - mem['available_mb']}
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        new = not os.path.exists(path)
        with open(path, 'a', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, HISTORY_FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)
        return path
    except OSError:
        return None


# ---------------------------------------------------------------------- logs

def tail(path, n):
    try:
        with open(path, 'rb') as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 65536))
            data = f.read()
    except OSError:
        return []
    return data.decode('utf-8', 'replace').splitlines()[-n:]


def log_files(p):
    found = {}
    for d in (p['tmp'], p['android_tmp']):
        for f in glob.glob(d + '/bookos-*.log'):
            found[f] = re.sub(r'^bookos-|\.log$', '', os.path.basename(f))
    return sorted(found.items(), key=lambda kv: kv[1])


def gather_logs(p, category=None, lines=20):
    out = []
    for path, cat in log_files(p):
        if category and category.lower() not in cat.lower():
            continue
        out.append({'category': cat, 'path': path, 'lines': tail(path, lines)})
    return out


# -------------------------------------------------------------------- update

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def safe_extract(bundle, dest):
    """Extract only plain files/dirs under yunluo-ui/; anything else is refused."""
    with tarfile.open(bundle, 'r:gz') as tar:
        members = tar.getmembers()
        for m in members:
            parts = m.name.split('/')
            if (m.name.startswith('/') or '..' in parts or parts[0] != 'yunluo-ui'
                    or not (m.isfile() or m.isdir())):
                raise ValueError('güvensiz paket girdisi: %r' % m.name)
        names = {m.name for m in members}
        if not {'yunluo-ui/install-ui.sh', 'yunluo-ui/SHA256SUMS'} <= names:
            raise ValueError('paket install-ui.sh veya SHA256SUMS içermiyor')
        try:
            tar.extractall(dest, members, filter='data')
        except TypeError:  # Python < 3.12 has no extraction filters
            tar.extractall(dest, members)


def stream(cmd):
    """Run cmd, echo its output live, return (rc, full output)."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            errors='replace')
    lines = []
    for line in proc.stdout:
        sys.stdout.write(line)
        lines.append(line)
    return proc.wait(), ''.join(lines)


def append_update_history(p, result, version, sha, backup, now=None):
    try:
        os.makedirs(os.path.dirname(p['history']), exist_ok=True)
        with open(p['history'], 'a', encoding='utf-8') as f:
            f.write('%s\t%s\tversion=%s\tsha256=%s\tbackup=%s\n' % (
                (now or datetime.datetime.now().astimezone()).isoformat(timespec='seconds'),
                result, version, sha, backup or '-'))
    except OSError as e:
        print('uyarı: geçmiş kaydı yazılamadı: %s' % e, file=sys.stderr)


def update(bundle, sha, p, euid, runner=stream, dry_run=False, say=print):
    """Returns the exit code. Refuses before touching anything unless it is safe."""
    if euid != 0:
        say('Bu komut root yetkisi ister ve kendini sudo ile yeniden başlatmaz.')
        say('Yönetici hesabıyla çalıştırın: sudo bookos guncelle %s %s' % (bundle, sha))
        return EXIT_NOTROOT
    if not SHA_RE.match(sha):
        say('Geçersiz sha256: 64 onaltılık karakter bekleniyor.')
        return EXIT_USAGE
    if not os.path.isfile(bundle) or os.path.islink(bundle):
        say('Paket bulunamadı veya düz dosya değil: %s' % bundle)
        return EXIT_NOBUNDLE
    actual = sha256_file(bundle)
    if actual != sha.lower():
        say('sha256 uyuşmuyor, kurulum yapılmadı.\n  beklenen: %s\n  bulunan:  %s' % (sha.lower(), actual))
        return EXIT_BADSUM
    if boot_committed(read_text(p['mounts'])) is not True:
        say('Bu açılış kalıcı değil (/data checkpoint etkin ya da okunamadı): kurulum yeniden '
            'başlatmada geri alınırdı. gui.ready içinde boot_committed=committed görünene kadar '
            'bekleyin (docs/slot-a-checkpoint.md).')
        return EXIT_UNCOMMITTED
    stage = p['stage']
    if os.path.islink(stage):
        say('Hazırlık dizini sembolik bağ: %s' % stage)
        return EXIT_BADBUNDLE
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage, mode=0o700)
    try:
        safe_extract(bundle, stage)
    except (ValueError, tarfile.TarError, OSError) as e:
        say('Paket açılamadı: %s' % e)
        return EXIT_BADBUNDLE
    src = os.path.join(stage, 'yunluo-ui')
    version = (read_text(os.path.join(src, 'VERSION')) or 'bilinmiyor').strip()
    if dry_run:
        say('Deneme: paket doğrulandı (sürüm %s), kurulum çalıştırılmadı.' % version)
        return 0
    say('Kuruluyor: sürüm %s' % version)
    rc, out = runner(['/bin/sh', os.path.join(src, 'install-ui.sh'), src])
    m = re.findall(r'Backup: (\S+)', out)
    backup = m[-1] if m else None
    append_update_history(p, 'OK' if rc == 0 else 'FAIL rc=%d' % rc, version, actual, backup)
    if rc != 0:
        say('Kurulum başarısız (çıkış %d). Yedek: %s. Geri almak için: bookos geri-al' % (rc, backup or 'yok'))
        return EXIT_FAILED
    say('Kurulum tamam. Sürüm %s, yedek: %s' % (version, backup or 'yok'))
    return 0


def latest_backup(p):
    try:
        names = sorted(n for n in os.listdir(p['backups']) if BACKUP_RE.match(n))
    except OSError:
        return None
    return os.path.join(p['backups'], names[-1]) if names else None


def rollback_info(p):
    backup = latest_backup(p)
    stage = p['stage'] + '/yunluo-ui'
    cmds = []
    if backup:
        cmds = [
            ('Dokunmatik arayüz ayarları (bookos kullanıcısı)',
             'runuser -u bookos -- /bin/sh /usr/local/lib/bookos/bookos-tablet-ux.sh --rollback'),
            ('Açılış animasyonu ve ekran karşılama', 'sh %s/bootanim/install.sh --rollback' % stage),
            ('Ekran klavyesi (stok Maliit)', 'sh %s/maliit/rollback-osk.sh' % stage),
            ('Sürüm kaydı', 'cp -p %s/bookos-release /etc/bookos-release' % backup),
            ('Tek dosya (örnek: başlatıcı betik)',
             'cp -p %s/bookos-start.sh /mnt/android-data/local/tmp/bookos-start.sh' % backup),
        ]
    return {'latest_backup': backup, 'commands': [{'what': w, 'command': c} for w, c in cmds]}


# ----------------------------------------------------------------- rendering

def fmt_duration(sec):
    if sec is None:
        return 'bilinmiyor'
    sec = int(sec)
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if d:
        return '%d gün %d sa' % (d, h)
    if h:
        return '%d sa %d dk' % (h, m)
    return '%d dk %d sn' % (m, s) if m else '%d sn' % s


def yn(v):
    return 'bilinmiyor' if v is None else ('evet' if v else 'hayır')


def render_status(s):
    si = s['sysinfo']
    b, t, m = s['battery'], s['temp'], s['memory']
    rows = [
        ('Sürüm', '%s %s (%s)' % (s['release'].get('NAME', 'BookOS'), s['release'].get('CODENAME', ''),
                                  s['version'])),
        ('Slot', si.get('slot') or 'okunamadı'),
        ('Açılış kalıcı', yn(s['boot_committed'])),
        ('BootMonitor', 'tamamlandı' if si.get('boot_completed') == '1' else
                        ('bekliyor' if si else 'okunamadı')),
        ('Çalışma süresi', fmt_duration(s['uptime_s'])),
        ('Masaüstü hazır', yn(s['gui_ready'])),
        ('Pil', 'bilinmiyor' if not b else '%%%s, %s' % (b['percent'], 'şarj oluyor' if b['charging'] else 'şarj olmuyor')),
        ('En yüksek sıcaklık', 'bilinmiyor' if not t else '%.1f °C (%s)' % (t['celsius'], t['zone'])),
        ('Bellek', '%d / %d MB kullanılabilir' % (m['available_mb'], m['total_mb'])),
        ('Takas', '%d / %d MB boş' % (m['swap_free_mb'], m['swap_total_mb'])),
    ]
    for key, label in (('rootfs', 'Disk (kök)'), ('android_data', 'Disk (/mnt/android-data)')):
        d = s['disk'][key]
        rows.append((label, 'bilinmiyor' if not d else '%d MB boş (%%%.0f)' % (d['free_mb'], d['free_pct'])))
    rows.append(('Wi-Fi bağlı', yn(s['wifi_up'])))
    rows.append(('Yardımcılar', ', '.join('%s %s' % (n, 'çalışıyor' if u else 'YOK') for n, u in s['helpers'].items())))
    return ['%-24s %s' % (k + ':', v) for k, v in rows]


def render_doctor(d):
    mark = {'PASS': 'TAMAM', 'WARN': 'UYARI', 'FAIL': 'HATA '}
    lines = []
    for r in d['checks']:
        lines.append('[%s] %s' % (mark[r['level']], r['title']) + (' (%s)' % r['detail'] if r['detail'] else ''))
        if r['level'] != 'PASS' and r['hint']:
            lines.append('        Çözüm: ' + r['hint'])
    c = d['summary']
    lines.append('')
    lines.append('Özet: %d tamam, %d uyarı, %d hata' % (c['PASS'], c['WARN'], c['FAIL']))
    return lines


def render_perf(r):
    lines = ['Açılıştan masaüstü hazır olana: ' + fmt_duration(r['boot_to_ready_s'])]
    if r['launcher_start_s'] is not None:
        lines.append('Başlatıcı çekirdek açılışından %d sn sonra başladı.' % r['launcher_start_s'])
    if r['timeline_stale']:
        lines.append('Çalışma günlüğündeki son başlatma bu açılışa ait değil; zaman çizelgesi gösterilmiyor.')
    for e in r['timeline']:
        lines.append('  +%6.1f sn  %s' % (e['t'], e['msg']))
    lines.append('CPU meşgul (%g sn örnek): %s' % (r['sample_s'], 'bilinmiyor' if r['cpu_busy_pct'] is None
                                                  else '%%%.1f' % r['cpu_busy_pct']))
    lines.append('Yük (1/5/15 dk): ' + ('bilinmiyor' if not r['load'] else ' '.join('%.2f' % x for x in r['load'])))
    lines.append('En çok bellek kullanan 10 süreç (root değilseniz yalnızca kendi süreçleriniz görünür):')
    lines += ['  %6.1f MB  %-24s pid %d' % (x['rss_mb'], x['name'], x['pid']) for x in r['top_rss']]
    return lines


def render_logs(entries):
    if not entries:
        return ['Eşleşen günlük bulunamadı.']
    lines = []
    for e in entries:
        lines.append('==> %s (%s) <==' % (e['category'], e['path']))
        lines += e['lines'] or ['(boş)']
    return lines


def render_version(s, kernel):
    r = s['release']
    return ['%s %s' % (r.get('PRETTY_NAME') or r.get('NAME', 'BookOS'), r.get('CODENAME', '')),
            'Sürüm:   %s' % s['version'], 'Çekirdek: %s' % kernel]


# ---------------------------------------------------------------------- main

def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--json', action='store_true', default=argparse.SUPPRESS,
                        help='çıktıyı JSON olarak yaz')
    ap = argparse.ArgumentParser(prog='bookos', description='BookOS yönetim komutu', parents=[common])
    sub = ap.add_subparsers(dest='command', metavar='komut')
    sub.required = True
    sub.add_parser('durum', parents=[common], help='sistem durumunu göster')
    sub.add_parser('doktor', parents=[common], help='sağlık denetimi, hata sayısı çıkış kodudur')
    pf = sub.add_parser('performans', parents=[common], help='açılış süresi, CPU, bellek')
    pf.add_argument('--sure', type=float, default=3.0, help='CPU örnekleme süresi (sn, varsayılan 3)')
    pf.add_argument('--kayit-yok', action='store_true', help='geçmiş CSV dosyasına satır ekleme')
    sub.add_parser('surum', parents=[common], help='sürüm bilgisi')
    lg = sub.add_parser('gunluk', parents=[common], help='son günlük satırları')
    lg.add_argument('--kategori', help='günlük adında geçen metin (örn. gui, osk-keys, runtime)')
    lg.add_argument('--satir', type=int, default=20, help='dosya başına satır sayısı')
    up = sub.add_parser('guncelle', parents=[common], help='paketi kur (root)')
    up.add_argument('paket', help='bookos-yunluo-ui.tar.gz yolu')
    up.add_argument('sha256', help='paketin beklenen SHA-256 değeri')
    up.add_argument('--deneme', action='store_true', help='yalnızca doğrula ve aç, kurma')
    sub.add_parser('geri-al', parents=[common], help='son yedeği ve geri alma komutlarını göster')
    gc = sub.add_parser('gecis', parents=[common], help='Android <-> Linux canlı geçiş')
    gc.add_argument('hedef', choices=('android', 'linux', 'durum'), help='geçilecek mod veya durum')
    return ap


def emit(args, data, lines):
    if getattr(args, 'json', False):
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print('\n'.join(lines))


def main(argv=None, p=None, run=run_cmd, euid=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = build_parser().parse_args(argv)
    p = p or paths()
    euid = (os.geteuid() if euid is None else euid)
    cmd = args.command
    if cmd == 'durum':
        s = collect(p, run, euid)
        emit(args, s, render_status(s))
    elif cmd == 'doktor':
        s = collect_doctor_extras(p, collect(p, run, euid), run, euid)
        d = run_doctor(s)
        emit(args, d, render_doctor(d))
        return d['exit_code']
    elif cmd == 'performans':
        r = perf(p, args.sure)
        if not args.kayit_yok:
            s = collect(p, run, euid)
            r['history_file'] = append_history(p, r, s['version'], s['uptime_s'])
        emit(args, r, render_perf(r))
    elif cmd == 'surum':
        s = collect(p, run, euid)
        kernel = os.uname().release if hasattr(os, 'uname') else 'bilinmiyor'
        emit(args, {'release': s['release'], 'version': s['version'], 'kernel': kernel},
             render_version(s, kernel))
    elif cmd == 'gunluk':
        entries = gather_logs(p, args.kategori, args.satir)
        emit(args, {'logs': entries}, render_logs(entries))
    elif cmd == 'guncelle':
        return update(args.paket, args.sha256, p, euid, dry_run=args.deneme)
    elif cmd == 'geri-al':
        info = rollback_info(p)
        if info['latest_backup']:
            lines = ['En son yedek: ' + info['latest_backup'],
                     'Geri alma komutları (root olarak, gerekeni elle çalıştırın; sistem otomatik geri yüklenmez):']
            lines += ['  # %s\n  %s' % (c['what'], c['command']) for c in info['commands']]
        else:
            lines = ['Yedek bulunamadı: ' + p['backups']]
        emit(args, info, lines)
    elif cmd == 'gecis':
        return switch_mode(args, p, run, euid)
    return 0


def switch_state(p):
    mode = (read_text(p['switch_mode']) or '').strip() or 'bilinmiyor'
    result = (read_text(p['switch_result']) or '').strip().split(' ', 1)
    return {'mode': mode, 'last_result': result[1] if len(result) > 1 else None,
            'last_result_epoch': int(result[0]) if result[0].isdigit() else None}


def switch_mode(args, p, run, euid):
    """`bookos gecis android|linux|durum`; the root wrapper detaches and logs by itself."""
    if args.hedef == 'durum':
        s = switch_state(p)
        emit(args, s, ['Mod: %s' % s['mode'], 'Son sonuç: %s' % (s['last_result'] or 'yok'),
                       'Günlük: /mnt/android-data/local/tmp/bookos-switch.log'])
        return 0
    wrapper = LIBEXEC + '/bookos-switch'
    cmd = [wrapper, args.hedef] if (os.geteuid() if euid is None else euid) == 0 \
        else ['sudo', '-n', wrapper, args.hedef]
    code, out = run(cmd, 30)
    emit(args, {'started': code == 0, 'target': args.hedef},
         [out.strip() or ('Geçiş başlatılamadı (çıkış %d)' % code),
          'İlerleme için: bookos gecis durum'])
    return 0 if code == 0 else EXIT_FAILED


if __name__ == '__main__':
    sys.exit(main())
