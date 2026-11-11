import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bookos_cli', ROOT / 'device/yunluo/bookos-cli.py')
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

SHA = 'a' * 64
COMMITTED = 'x / ext4 rw 0 0\n/dev/block/dm-9 /mnt/android-data f2fs rw,noatime,checkpoint=enable 0 0\n'
UNCOMMITTED = '/dev/block/dm-9 /mnt/android-data f2fs rw,noatime,checkpoint=disable:2812670 0 0\n'


def write(path, text, mode='w'):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text) if mode == 'w' else path.write_bytes(text)
    return path


def good_state(**over):
    s = {
        'release': {'VERSION': '1.2'}, 'version': '1.2',
        'sysinfo': {'slot': '_a', 'boot_completed': '1'}, 'gui_ready': True, 'boot_committed': True,
        'uptime_s': 100, 'battery': {'percent': 80, 'charging': False, 'status': 'Discharging'},
        'temp': {'celsius': 40.0, 'zone': 'cpu'},
        'memory': {'total_mb': 5800, 'available_mb': 4800, 'swap_total_mb': 0, 'swap_free_mb': 0},
        'disk': {'rootfs': {'total_mb': 8000, 'free_mb': 4000, 'free_pct': 50.0},
                 'android_data': {'total_mb': 100000, 'free_mb': 50000, 'free_pct': 50.0}},
        'wifi_up': True, 'helpers': {n: True for n in cli.HELPERS},
        'sudo': {p: True for p, _ in cli.PINNED_SUDO}, 'libexec_files': {p: True for p, _ in cli.PINNED_SUDO},
        'osk': {'present': True, 'published': True}, 'theme_missing': [],
    }
    s.update(over)
    return s


def levels(s):
    return {r['id']: r['level'] for r in cli.run_doctor(s)['checks']}


class ParsingTests(unittest.TestCase):
    def test_runtime_log_timeline_uses_last_launcher_start(self):
        log = ('2026-11-09T10:00:00+0000 BookOS launcher start\n'
               'noise without timestamp\n'
               '2026-11-10T16:43:00+0000 BookOS launcher start\n'
               '2026-11-10T16:43:07+0000 mounted rootfs\n'
               '2026-11-10T16:44:00+0300 odd zone line\n')
        t = cli.parse_runtime_log(log)
        self.assertEqual([e['msg'] for e in t['events'][:2]], ['BookOS launcher start', 'mounted rootfs'])
        self.assertEqual(t['events'][1]['t'], 7.0)
        self.assertLess(t['events'][2]['t'], 0)  # +0300 is three hours earlier: parsed, not dropped
        self.assertIsNone(cli.parse_runtime_log('nothing here')['start_epoch'])

    def test_runtime_log_stale_when_before_boot(self):
        log = '2026-11-09T10:00:00+0000 BookOS launcher start\n'
        start = cli.parse_runtime_log(log)['start_epoch']
        self.assertTrue(cli.parse_runtime_log(log, btime=start + 3600)['stale'])
        self.assertFalse(cli.parse_runtime_log(log, btime=start - 20)['stale'])

    def test_proc_stat_and_cpu_math(self):
        text = 'cpu  100 0 50 800 50 0 0 0 0 0\ncpu0 1 1 1 1 1 1 1 1\nbtime 1700000000\n'
        cpu, btime = cli.parse_proc_stat(text)
        self.assertEqual((cpu, btime), ([100, 0, 50, 800, 50, 0, 0, 0], 1700000000))
        later = [150, 0, 50, 850, 50, 0, 0, 0]  # +100 total, +50 idle
        self.assertEqual(cli.cpu_busy_pct(cpu, later), 50.0)
        self.assertEqual(cli.cpu_busy_pct(cpu, cpu), 0.0)
        self.assertEqual(cli.cpu_busy_pct(cpu, [100, 0, 50, 900, 50, 0, 0, 0]), 0.0)

    def test_meminfo_and_kv(self):
        m = cli.parse_meminfo('MemTotal: 6144 kB\nMemAvailable: 2048 kB\nSwapTotal: 0 kB\n')
        self.assertEqual((m['total_mb'], m['available_mb']), (6, 2))
        self.assertEqual(cli.parse_kv('NAME=BookOS\nVERSION="1.0"\n# x\nbad line\n'),
                         {'NAME': 'BookOS', 'VERSION': '1.0'})

    def test_boot_committed(self):
        self.assertTrue(cli.boot_committed(COMMITTED))
        self.assertFalse(cli.boot_committed(UNCOMMITTED))
        self.assertIsNone(cli.boot_committed(None))


class DoctorTests(unittest.TestCase):
    def test_all_good(self):
        d = cli.run_doctor(good_state())
        self.assertEqual(d['summary']['FAIL'], 0)
        self.assertEqual(d['exit_code'], 0)

    def test_each_failure_has_hint(self):
        s = good_state(boot_committed=False, gui_ready=False, sysinfo={'boot_completed': ''},
                       osk={'present': True, 'published': False},
                       temp={'celsius': 75.0, 'zone': 'cpu'},
                       sudo={cli.PINNED_SUDO[3][0]: False},
                       helpers={**{n: True for n in cli.HELPERS}, 'dpms_wayland': False},
                       disk={'rootfs': {'total_mb': 8000, 'free_mb': 400, 'free_pct': 5.0},
                             'android_data': None},
                       theme_missing=['/etc/xdg/ksplashrc'])
        d = cli.run_doctor(s)
        lv = levels(s)
        for rid in ('boot_committed', 'boot_monitor', 'gui_ready', 'osk', 'temp', 'sudoers',
                    'helper_dpms_wayland', 'disk_rootfs'):
            self.assertEqual(lv[rid], 'FAIL', rid)
        self.assertEqual(lv['theme'], 'WARN')
        self.assertEqual(lv['disk_android_data'], 'WARN')
        for r in d['checks']:
            if r['level'] == 'FAIL':
                self.assertTrue(r['hint'], r['id'])
        self.assertEqual(d['exit_code'], d['summary']['FAIL'])

    def test_exit_code_is_capped(self):
        s = good_state(helpers={f'h{i}': False for i in range(150)})
        self.assertEqual(cli.run_doctor(s)['exit_code'], cli.DOCTOR_EXIT_CAP)

    def test_sysinfo_unavailable_is_warning_not_failure(self):
        self.assertEqual(levels(good_state(sysinfo={}))['boot_monitor'], 'WARN')

    def test_temp_and_disk_thresholds(self):
        self.assertEqual(levels(good_state(temp={'celsius': 65.0, 'zone': ''}))['temp'], 'WARN')
        self.assertEqual(levels(good_state(temp={'celsius': 70.0, 'zone': ''}))['temp'], 'WARN')
        free = {'total_mb': 100, 'free_mb': 15, 'free_pct': 15.0}
        self.assertEqual(levels(good_state(disk={'rootfs': free, 'android_data': free}))['disk_rootfs'], 'WARN')

    def test_osk_state_reads_sysfs_and_udev(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = cli.paths(tmp)
            write(tmp + '/sys/class/input/input7/name', 'BookOS OSK\n')
            write(tmp + '/sys/class/input/input7/event7/dev', '13:71\n')
            self.assertEqual(cli.osk_state(p), {'present': True, 'published': False})
            write(tmp + '/run/udev/data/c13:71', 'I:1\n')
            self.assertEqual(cli.osk_state(p), {'present': True, 'published': True})

    def test_doctor_extras_sudo_probe_and_theme(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = cli.paths(tmp)
            seen = []

            def fake_run(cmd, timeout=10):
                seen.append(cmd)
                return (1 if cmd[-1] == 'neutral' else 0), ''

            s = cli.collect_doctor_extras(p, {}, fake_run, euid=1000)
            self.assertFalse(s['sudo']['/usr/local/sbin/bookos-mtk-pq-bypass'])
            self.assertTrue(s['sudo'][cli.LIBEXEC + '/bookos-sysinfo'])
            self.assertIn(['sudo', '-n', '-l', cli.LIBEXEC + '/bookos-sysinfo'], seen)
            self.assertEqual(len(s['theme_missing']), 2)
            self.assertEqual(levels(good_state(**{k: s[k] for k in ('sudo', 'theme_missing')}))['sudoers'], 'FAIL')

    def test_sysinfo_helper_is_pinned_in_sudoers(self):
        text = (ROOT / 'device/yunluo/rootfs-overlay/etc/sudoers.d/bookos').read_text()
        for path, arg in cli.PINNED_SUDO:
            self.assertIn(path, text)
        self.assertIn('/usr/local/libexec/bookos/bookos-sysinfo ""', text)


class PerfTests(unittest.TestCase):
    def test_perf_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = cli.paths(tmp)
            p['perf_history'] = tmp + '/home/perf.csv'
            stats = iter(['cpu 0 0 0 100 0 0 0 0\nbtime 1000\n', 'cpu 50 0 0 150 0 0 0 0\nbtime 1000\n'])
            real = cli.read_text
            cli.read_text = lambda path: next(stats) if path == p['stat'] else real(path)
            self.addCleanup(setattr, cli, 'read_text', real)
            write(p['loadavg'], '0.10 0.20 0.30 1/100 5\n')
            write(p['meminfo'], 'MemTotal: 10240 kB\nMemAvailable: 4096 kB\n')
            write(p['proc'] + '/42/status', 'Name:\tplasmashell\nVmRSS:\t204800 kB\n')
            write(p['proc'] + '/43/status', 'Name:\tkernelthread\n')
            write(p['gui_ready'], 'status=ready\n')
            os.utime(p['gui_ready'], (1042, 1042))
            r = cli.perf(p, 0, sleep=lambda s: None)
            self.assertEqual(r['cpu_busy_pct'], 50.0)
            self.assertEqual(r['boot_to_ready_s'], 42)
            self.assertEqual(r['top_rss'], [{'pid': 42, 'name': 'plasmashell', 'rss_mb': 200.0}])
            self.assertEqual(r['load'], [0.1, 0.2, 0.3])
            for _ in range(2):
                self.assertEqual(cli.append_history(p, r, '1.2', 100), p['perf_history'])
            rows = Path(p['perf_history']).read_text().splitlines()
            self.assertEqual(len(rows), 3)  # one header, two data lines
            self.assertEqual(rows[0].split(','), list(cli.HISTORY_FIELDS))

    def test_ready_file_from_previous_boot_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = cli.paths(tmp)
            write(p['stat'], 'cpu 0 0 0 100 0 0 0 0\nbtime 5000\n')
            write(p['gui_ready'], 'status=ready\n')
            os.utime(p['gui_ready'], (1000, 1000))
            self.assertIsNone(cli.perf(p, 0, sleep=lambda s: None)['boot_to_ready_s'])


class LogTests(unittest.TestCase):
    def test_category_filter_and_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = cli.paths(tmp)
            write(tmp + '/tmp/bookos-power-button.log', '\n'.join(f'l{i}' for i in range(50)))
            write(tmp + '/tmp/bookos-osk-keys.log', 'osk\n')
            write(p['runtime_log'], 'rt\n')
            self.assertEqual({c for _, c in cli.log_files(p)}, {'power-button', 'osk-keys', 'runtime'})
            got = cli.gather_logs(p, 'POWER', 3)
            self.assertEqual([e['lines'] for e in got], [['l47', 'l48', 'l49']])
            self.assertEqual(cli.gather_logs(p, 'nope'), [])


class UpdateTests(unittest.TestCase):
    def make_bundle(self, tmp, extra=None):
        bundle = Path(tmp) / 'b.tar.gz'
        files = {'install-ui.sh': b'#!/bin/sh\n', 'SHA256SUMS': b'', 'VERSION': b'1.2\n', **(extra or {})}
        with tarfile.open(bundle, 'w:gz') as t:
            for name, data in files.items():
                info = tarfile.TarInfo('yunluo-ui/' + name)
                info.size = len(data)
                t.addfile(info, __import__('io').BytesIO(data))
        return bundle, hashlib.sha256(bundle.read_bytes()).hexdigest()

    def setup_paths(self, tmp, mounts=COMMITTED):
        p = cli.paths(tmp)
        p['stage'] = tmp + '/stage'
        p['history'] = tmp + '/var/history.log'
        write(p['mounts'], mounts)
        return p

    def call(self, *a, **k):
        out = []
        code = cli.update(*a, say=out.append, **k)
        return code, '\n'.join(out)

    def test_refuses_non_root_with_exact_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, msg = self.call('/x/b.tgz', SHA, self.setup_paths(tmp), euid=1000)
            self.assertEqual(code, cli.EXIT_NOTROOT)
            self.assertIn('sudo bookos guncelle /x/b.tgz ' + SHA, msg)

    def test_refuses_bad_sha_format_missing_bundle_and_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.setup_paths(tmp)
            bundle, sha = self.make_bundle(tmp)
            self.assertEqual(self.call(str(bundle), 'zz', p, euid=0)[0], cli.EXIT_USAGE)
            self.assertEqual(self.call(tmp + '/none.tgz', SHA, p, euid=0)[0], cli.EXIT_NOBUNDLE)
            code, msg = self.call(str(bundle), SHA, p, euid=0)
            self.assertEqual(code, cli.EXIT_BADSUM)
            self.assertIn(sha, msg)
            self.assertFalse(os.path.exists(p['stage']))

    def test_refuses_uncommitted_boot(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle, sha = self.make_bundle(tmp)
            p = self.setup_paths(tmp, UNCOMMITTED)
            self.assertEqual(self.call(str(bundle), sha, p, euid=0)[0], cli.EXIT_UNCOMMITTED)
            self.assertFalse(os.path.exists(p['stage']))

    def test_refuses_unsafe_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle, sha = self.make_bundle(tmp, {'../evil': b'x'})
            code, _ = self.call(str(bundle), sha, self.setup_paths(tmp), euid=0)
            self.assertEqual(code, cli.EXIT_BADBUNDLE)

    def test_installs_and_records_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle, sha = self.make_bundle(tmp)
            p = self.setup_paths(tmp)
            calls = []

            def runner(cmd):
                calls.append(cmd)
                return 0, 'BookOS UI installed. Backup: /var/backups/bookos-ui/20261111T120000\n'

            code, _ = self.call(str(bundle), sha.upper(), p, euid=0, runner=runner)
            self.assertEqual(code, 0)
            self.assertEqual(calls[0][0], '/bin/sh')
            self.assertEqual(Path(calls[0][1]), Path(p['stage']) / 'yunluo-ui' / 'install-ui.sh')
            line = Path(p['history']).read_text().rstrip('\n').split('\t')
            self.assertEqual(line[1:], ['OK', 'version=1.2', 'sha256=' + sha,
                                        'backup=/var/backups/bookos-ui/20261111T120000'])

    def test_failed_install_is_recorded_and_dry_run_installs_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle, sha = self.make_bundle(tmp)
            p = self.setup_paths(tmp)
            self.assertEqual(self.call(str(bundle), sha, p, euid=0, runner=lambda c: self.fail('ran'),
                                       dry_run=True)[0], 0)
            self.assertFalse(os.path.exists(p['history']))
            self.assertEqual(self.call(str(bundle), sha, p, euid=0, runner=lambda c: (3, 'boom'))[0],
                             cli.EXIT_FAILED)
            self.assertIn('FAIL rc=3', Path(p['history']).read_text())

    def test_rollback_picks_newest_installer_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = cli.paths(tmp)
            for name in ('20261101T100000', '20261111T120000', 'boot-power-20260902T191316', 'bootanim-x'):
                os.makedirs(p['backups'] + '/' + name)
            info = cli.rollback_info(p)
            self.assertTrue(info['latest_backup'].endswith('20261111T120000'))
            self.assertTrue(any('--rollback' in c['command'] for c in info['commands']))
            self.assertIsNone(cli.rollback_info(cli.paths(tmp + '/empty'))['latest_backup'])


class MainTests(unittest.TestCase):
    def run_main(self, argv, p, euid=1000, run=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(argv, p=p, run=run or (lambda cmd, timeout=10: (1, '')), euid=euid)
        return code, out.getvalue()

    def fake_device(self, tmp):
        p = cli.paths(tmp)
        write(p['release'], 'NAME=BookOS\nCODENAME=Fusion\nVERSION=1.2\n')
        write(p['mounts'], COMMITTED)
        write(p['uptime'], '3700.5 1000.0\n')
        write(p['meminfo'], 'MemTotal: 6144000 kB\nMemAvailable: 4096000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n')
        write(p['gui_ready'], 'status=ready\nboot_committed=committed\n')
        write(p['power'] + '/battery/type', 'Battery\n')
        write(p['power'] + '/battery/capacity', '87\n')
        write(p['power'] + '/battery/status', 'Charging\n')
        write(p['thermal'] + '/thermal_zone0/temp', '45000\n')
        write(p['thermal'] + '/thermal_zone0/type', 'cpu\n')
        write(p['thermal'] + '/thermal_zone1/temp', '-274000\n')
        write(p['net'] + '/wlan0/operstate', 'up\n')
        write(p['proc'] + '/77/cmdline', '/usr/bin/python3\0-I\0/usr/local/lib/bookos/bookos-osk-keys.py\0')
        return p

    def test_durum_json_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.fake_device(tmp)
            code, out = self.run_main(['durum', '--json'],
                                      p, run=lambda c, timeout=10: (0, 'slot=_a\nboot_completed=1\n'))
            self.assertEqual(code, 0)
            d = json.loads(out)
            for key in ('version', 'slot', 'boot_committed', 'gui_ready', 'uptime_s', 'battery', 'temp',
                        'memory', 'disk', 'wifi_up', 'helpers', 'sysinfo'):
                self.assertIn(key, d)
            self.assertEqual((d['slot'], d['version'], d['uptime_s']), ('_a', '1.2', 3700))
            self.assertEqual(d['battery'], {'percent': 87, 'charging': True, 'status': 'Charging'})
            self.assertEqual(d['temp']['celsius'], 45.0)
            self.assertTrue(d['helpers']['bookos-osk-keys'])
            self.assertFalse(d['helpers']['power_button'])
            self.assertTrue(d['wifi_up'])

    def test_durum_human_output_is_turkish(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, out = self.run_main(['durum'], self.fake_device(tmp))
            self.assertIn('Çalışma süresi:', out)
            self.assertIn('1 sa 1 dk', out)
            self.assertIn('okunamadı', out)  # sysinfo helper failed: reported, not fatal

    def test_doktor_exit_code_counts_fails_and_json_flag_either_side(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.fake_device(tmp)
            code, out = self.run_main(['--json', 'doktor'], p)
            d = json.loads(out)
            self.assertEqual(code, d['summary']['FAIL'])
            self.assertGreater(code, 0)  # no helpers running, no OSK, sudo probe fails
            self.assertEqual(set(d), {'checks', 'summary', 'exit_code'})
            self.assertEqual(set(d['checks'][0]), {'id', 'level', 'title', 'detail', 'hint'})

    def test_arg_parsing(self):
        ap = cli.build_parser()
        a = ap.parse_args(['guncelle', 'b.tgz', SHA, '--deneme', '--json'])
        self.assertEqual((a.paket, a.sha256, a.deneme, a.json), ('b.tgz', SHA, True, True))
        a = ap.parse_args(['gunluk', '--kategori', 'gui', '--satir', '5'])
        self.assertEqual((a.kategori, a.satir), ('gui', 5))
        for bad in ([], ['bilinmeyen'], ['guncelle', 'only-one']):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                ap.parse_args(bad)

    def test_guncelle_via_main_refuses_non_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self.run_main(['guncelle', 'b.tgz', SHA], cli.paths(tmp), euid=1000)
            self.assertEqual(code, cli.EXIT_NOTROOT)
            self.assertIn('sudo bookos guncelle', out)


class PackagingTests(unittest.TestCase):
    def test_install_ui_ships_cli_helper_and_version(self):
        text = (ROOT / 'device/yunluo/install-ui.sh').read_text()
        self.assertIn('bookos-sysinfo', text)
        self.assertIn('/usr/local/bin/bookos', text)
        # Only the two version-derived keys are rewritten; NAME/CODENAME survive.
        self.assertIn("grep -Ev '^(VERSION|PRETTY_NAME)='", text)
        self.assertNotIn('/etc/os-release', text.split('Stamp the real build version')[1])


if __name__ == '__main__':
    unittest.main()
