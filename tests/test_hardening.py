import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEVICE = ROOT / 'device/yunluo'
OVERLAY = DEVICE / 'rootfs-overlay'


def committable_files():
    out = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'], cwd=ROOT,
                         check=True, capture_output=True).stdout.decode()
    return [ROOT / n for n in out.split('\0') if n and (ROOT / n).is_file()]


def sh(*args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)


class PolicyGuardTests(unittest.TestCase):
    """No committed code may weaken the hardening (docs/ and tests/ excluded)."""

    PATTERNS = [re.compile(rb'NOPASSWD:[ \t]*ALL\b'), re.compile(rb'openssl passwd'),
                re.compile(rb'-o +PasswordAuthentication'), re.compile(rb'PasswordAuthentication=yes')]

    def test_no_weakening_patterns(self):
        try:
            files = committable_files()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest('git not available')
        hits = []
        for path in files:
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith(('docs/', 'tests/')):
                continue
            data = path.read_bytes()
            hits += [f'{rel}: {p.pattern!r}' for p in self.PATTERNS if p.search(data)]
        self.assertEqual(hits, [])

    def test_start_script_sets_no_auth_policy_and_survives_sshd_failure(self):
        text = (DEVICE / 'bookos-start.sh').read_text()
        self.assertNotIn('PasswordAuthentication', text)
        self.assertNotIn('|| exit 30', text)
        self.assertNotIn('|| exit 29', text)
        self.assertEqual(sh('dash', '-n', str(DEVICE / 'bookos-start.sh')).returncode, 0)

    def test_dropin_is_key_only(self):
        lines = (OVERLAY / 'etc/ssh/sshd_config.d/10-bookos.conf').read_text().splitlines()
        for want in ('PasswordAuthentication no', 'KbdInteractiveAuthentication no',
                     'PermitRootLogin no', 'AuthenticationMethods publickey'):
            self.assertIn(want, lines)

    def test_install_ui_never_touches_sudo_or_sshd_policy(self):
        text = (DEVICE / 'install-ui.sh').read_text()
        self.assertNotRegex(text, r'install[^\n]*\s/etc/sudoers')
        self.assertNotRegex(text, r'\s/etc/ssh/sshd_config')
        self.assertIn('must be root-owned and not group/other-writable', text)

    def test_callers_use_wrappers_not_raw_chroot(self):
        for path in DEVICE.rglob('*.py'):
            text = path.read_text()
            self.assertFalse(re.search(r"sudo['\"],\s*['\"]-n['\"],\s*['\"]/usr/sbin/chroot", text), path)

    def test_sudoers_fragments_have_includable_names(self):
        for path in (OVERLAY / 'etc/sudoers.d').iterdir():
            self.assertNotIn('.', path.name, 'sudo @includedir skips names containing a dot')
            self.assertFalse(path.name.endswith('~'))

    @unittest.skipUnless(shutil.which('visudo') or Path('/usr/sbin/visudo').exists(), 'visudo not installed')
    def test_sudoers_fragments_parse(self):
        visudo = shutil.which('visudo') or '/usr/sbin/visudo'
        for name in ('bookos', 'bookosadm'):
            result = sh(visudo, '-cf', str(OVERLAY / 'etc/sudoers.d' / name))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class WrapperTests(unittest.TestCase):
    """Run the root wrappers with a stub chroot to check argument validation."""

    def run_wrapper(self, name, *args):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            helper = tmp / 'helper.sh'
            helper.write_text('echo android-helper\n')
            stub = tmp / 'chroot'
            stub.write_text('#!/bin/sh\nprintf "ARGS:%s\\n" "$*"\nprintf "STDIN:"; cat\n')
            stub.chmod(0o755)
            text = (DEVICE / 'libexec' / name).read_text()
            text = re.sub(r'(?m)^CHROOT=.*$', f'CHROOT={stub}', text)
            text = re.sub(r'(?m)^HELPER=.*$', f'HELPER={helper}', text)
            text = re.sub(r'(?m)^\[ "\$\(id -u\)" = 0 \].*$', ':', text)
            wrapper = tmp / name
            wrapper.write_text(text)
            return sh('sh', str(wrapper), *args)

    def test_panel_restore(self):
        ok = self.run_wrapper('bookos-panel-restore')
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn('ARGS:/proc/1/root /system/bin/sh -s -- restore', ok.stdout)
        self.assertIn('STDIN:echo android-helper', ok.stdout)
        self.assertEqual(self.run_wrapper('bookos-panel-restore', 'x').returncode, 64)

    def test_osk_udev_refuses_arguments_and_missing_device(self):
        self.assertEqual(self.run_wrapper('bookos-osk-udev', 'x').returncode, 64)
        text = (DEVICE / 'libexec' / 'bookos-osk-udev').read_text()
        self.assertIn('= "BookOS OSK" ]', text)
        self.assertNotIn('ID_INPUT_TOUCHSCREEN', text)
        self.assertIn('/usr/local/libexec/bookos/bookos-osk-udev ""',
                      (DEVICE / 'rootfs-overlay/etc/sudoers.d/bookos').read_text())

    def test_power_helper_validation(self):
        boot = '0123abcd-4567-89ab-cdef-0123456789ab'
        ok = self.run_wrapper('bookos-power-helper', 'check', boot)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn(f'ARGS:/proc/1/root /system/bin/sh -s -- check {boot}', ok.stdout)
        for bad in [(), ('check',), ('format', boot), ('check', 'not-a-uuid'),
                    ('check', boot.upper()), ('check', boot + ' x'), ('check', boot, 'extra'),
                    ('reboot', boot + '\nreboot'), ('check', '$(id)')]:
            self.assertEqual(self.run_wrapper('bookos-power-helper', *bad).returncode, 64, bad)


class CheckpointCommitTests(unittest.TestCase):
    """BookOS must commit Android's userdata checkpoint after a healthy boot
    (docs/slot-a-checkpoint.md). Mount lines below are from the real device."""

    ACTIVE = ('/dev/block/dm-58 /data f2fs rw,lazytime,seclabel,noatime,checkpoint=disable:2812670,'
              'checkpoint_merge,fsync_mode=nobarrier 0 0')
    DONE = '/dev/block/dm-58 /data f2fs rw,lazytime,seclabel,noatime,checkpoint_merge,fsync_mode=nobarrier 0 0'

    def pattern(self, path):
        m = re.search(r"grep -Eq '([^']+)' /proc/mounts", path.read_text())
        self.assertIsNotNone(m, path)
        return m.group(1)

    def matches(self, pattern, line):
        return subprocess.run(['grep', '-Eq', pattern], input=line + '\n', text=True).returncode == 0

    def test_gui_commits_after_ready_only_when_checkpointing(self):
        text = (DEVICE / 'bookos-gui.sh').read_text()
        commit = text.index('/system/bin/vdc checkpoint commitChanges')
        # After the last failure exit (panel restore), before ready is announced.
        self.assertLess(text.rindex('exit 46'), commit, 'commit only after the boot is proven healthy')
        self.assertLess(commit, text.index('echo "status=ready"'), 'status=ready must imply the commit ran')
        self.assertIn('echo "boot_committed=$BOOT_COMMIT"', text)
        self.assertIn('/system/bin/timeout 60 /system/bin/vdc', text)
        pattern = self.pattern(DEVICE / 'bookos-gui.sh')
        self.assertTrue(self.matches(pattern, self.ACTIVE))
        self.assertFalse(self.matches(pattern, self.DONE))

    def test_start_commits_only_without_gui_and_with_ssh(self):
        text = (DEVICE / 'bookos-start.sh').read_text()
        commit = text.index('/system/bin/timeout 60 /system/bin/vdc checkpoint commitChanges')
        block = text[text.index('When no GUI starts'):]
        self.assertIn('[ "$GUI_WILL_START" = no ]', block)
        self.assertIn('[ "$SSH_STATUS" = started ]', block)
        # Same predicate as the GUI launch, and after the background launches,
        # so a stalled vold cannot keep the desktop or network from starting.
        self.assertLess(text.index('GUI_WILL_START=yes'), commit)
        self.assertLess(text.index('bookos-network.sh >>"$LOG" 2>&1 &'), commit)

    def test_install_ui_refuses_uncommitted_boot(self):
        pattern = self.pattern(DEVICE / 'install-ui.sh')
        self.assertTrue(self.matches(pattern, self.ACTIVE.replace(' /data ', ' /mnt/android-data ')))
        self.assertFalse(self.matches(pattern, self.DONE.replace(' /data ', ' /mnt/android-data ')))
        self.assertFalse(self.matches(pattern, self.ACTIVE), 'chroot sees /data at /mnt/android-data')


class AddAdminKeyTests(unittest.TestCase):
    """bookos-add-admin must reject private keys before touching anything."""

    @unittest.skipIf(os.geteuid() == 0, 'root would pass the root check')
    def test_root_check_comes_first(self):
        result = sh('sh', str(DEVICE / 'hardening/bookos-add-admin'), '--uid', '4100', '--key', '/dev/null')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('must run as root', result.stderr)

    def test_key_filters(self):
        text = (DEVICE / 'hardening/bookos-add-admin').read_text()
        self.assertIn("grep -q 'PRIVATE KEY'", text)
        self.assertIn('4000', text)
        self.assertIn('trap cleanup EXIT', text)


class ScriptTests(unittest.TestCase):
    def test_hardening_scripts_parse_and_refuse_non_root(self):
        for name in ('bookos-add-admin', 'bookos-harden-sudo', 'bookos-harden-ssh'):
            path = DEVICE / 'hardening' / name
            self.assertEqual(sh('dash', '-n', str(path)).returncode, 0, name)
            if os.geteuid() != 0:
                result = sh('sh', str(path), '--rollback')
                self.assertNotEqual(result.returncode, 0, name)

    def test_breakglass_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = sh('sh', str(ROOT / 'scripts/make-breakglass.sh'), env={**os.environ, 'OUTPUT_DIR': tmp})
            self.assertEqual(result.returncode, 0, result.stderr)
            anchor = 'bind_mount /data "$ROOTFS_MOUNT/mnt/android-data" || exit 27'
            for name, marker in (('restore-sudo', 'sudo-original/bookos'), ('restore-ssh', '10-bookos.conf')):
                lines = (Path(tmp) / f'bookos-start.{name}.sh').read_text().splitlines()
                at = lines.index(anchor)
                self.assertTrue(lines[at + 1].startswith('# BREAK-GLASS'), name)
                self.assertIn(marker, '\n'.join(lines[at:at + 12]))
                self.assertIn('&& \\', '\n'.join(lines), 'backslash continuations must survive')
                self.assertLess(at, next(i for i, l in enumerate(lines) if 'ssh-keygen -A' in l))
            self.assertTrue((Path(tmp) / 'SHA256SUMS').read_text().count('bookos-start.') == 2)

    def test_rootfs_builder_refuses_without_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items() if not k.startswith('BOOKOS_')}
            img = Path(tmp) / 'img.ext4'
            result = sh('bash', str(ROOT / 'scripts/build-rootfs-image.sh'),
                        str(Path(tmp) / 'prep'), str(img), str(Path(tmp) / 'ex'), str(Path(tmp) / 'rootfs'), env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('build-rootfs-image:', result.stderr)
            self.assertFalse(img.exists())


if __name__ == '__main__':
    unittest.main()
