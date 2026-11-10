#!/usr/bin/python3
"""Native Qt power dialog for the Android-hosted Plasma session.

Only observes KEY_POWER; never grabs input or bypasses screen locking.
An explicit second confirmation is required, with Cancel/No as defaults.
"""
import fcntl
import os
from pathlib import Path
import struct
import subprocess
import sys
import threading
from PyQt6.QtCore import QSocketNotifier, QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout
from power_keys import HOLD_S, PowerKeys

DPMS='/sys/class/drm/card0-DSI-1/dpms'

BOOT=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
HELPER=['sudo','-n','/usr/local/libexec/bookos/bookos-power-helper']

def unlocked_session():
    try:
        r=subprocess.run(['qdbus6','org.freedesktop.ScreenSaver','/ScreenSaver','org.freedesktop.ScreenSaver.GetActive'],capture_output=True,text=True,timeout=3)
        return r.returncode == 0 and r.stdout.strip() == 'false'
    except subprocess.TimeoutExpired:return False


def toggle_screen():
    # Runs in a thread: kscreen-doctor can be slow. dpms_wayland.py restores the backlight on wake.
    try:
        on=Path(DPMS).read_text().strip() == 'On'
        subprocess.run(['kscreen-doctor','--dpms','off' if on else 'on'],capture_output=True,timeout=5,check=True)
    except (OSError,subprocess.SubprocessError) as e:
        print('Screen toggle failed:',e,file=sys.stderr,flush=True)


class PowerDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('BookOS — Güç')
        self.setMinimumWidth(380)
        layout=QVBoxLayout(self)
        layout.setSpacing(16)
        layout.addWidget(QLabel('Cihazla ne yapmak istiyorsun?'))
        for text,action in [('Yeniden başlat','reboot'),('Kapat','poweroff')]:
            b=QPushButton(text);b.setMinimumHeight(52);b.setAutoDefault(False)
            b.clicked.connect(lambda _,a=action:self.confirm(a));layout.addWidget(b)
        cancel=QPushButton('Vazgeç');cancel.setMinimumHeight(52);cancel.setDefault(True)
        cancel.clicked.connect(self.reject);layout.addWidget(cancel)
        self.guard=QTimer(self);self.guard.timeout.connect(self.check_lock);self.guard.start(700)
        self.finished.connect(self.guard.stop)

    def check_lock(self):
        if not unlocked_session():self.reject()

    def confirm(self,action):
        if not unlocked_session():self.reject();return
        label='yeniden başlatılacak' if action == 'reboot' else 'kapatılacak'
        answer=QMessageBox.question(self,'Onay',f'Cihaz {label}. Kaydedilmemiş çalışmalar kaybolabilir.\nDevam edilsin mi?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes or not unlocked_session():return
        check=subprocess.run(HELPER+['check',BOOT],capture_output=True,text=True,timeout=10)
        if check.returncode:
            QMessageBox.warning(self,'İşlem durduruldu','Cihaz güvenlik kontrolü geçmedi. Yeniden başlatılmadı.');return
        print('Explicit user power confirmation:',action,flush=True)
        r=subprocess.run(HELPER+[action,BOOT],capture_output=True,text=True,timeout=20)
        if r.returncode:QMessageBox.warning(self,'İşlem tamamlanamadı',r.stderr or r.stdout)
        self.accept()


def main():
    app=QApplication([]);app.setQuitOnLastWindowClosed(False)
    lock=(Path(os.environ.get('XDG_RUNTIME_DIR','/run/user/1000'))/'bookos-power-button.lock').open('w')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:return
    subprocess.run(HELPER+['check',BOOT],check=True,timeout=10)
    fd=os.open('/dev/input/event1',os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC)
    name=bytearray(128);fcntl.ioctl(fd,0x80804506,name,True)
    assert name.rstrip(b'\0') == b'mtk-pmic-keys'
    keys=PowerKeys()
    dialog=None
    timer=QTimer();timer.setSingleShot(True);timer.setInterval(int(HOLD_S*1000))
    def show_menu():
        nonlocal dialog
        if not unlocked_session():
            print('Power menu deferred: unlock the native session first',flush=True);return
        if dialog is not None and dialog.isVisible():return
        dialog=PowerDialog();dialog.show();dialog.raise_();dialog.activateWindow()
        print('Power menu shown; no action performed',flush=True)
    def on_hold():
        if keys.fire() == 'menu':show_menu()
    timer.timeout.connect(on_hold)
    def events(*_):
        try:data=os.read(fd,24*32)
        except BlockingIOError:return
        for offset in range(0,len(data),24):
            sec,usec,kind,code,value=struct.unpack_from('llHHi',data,offset)
            was_idle=keys.pressed_at is None
            action=keys.feed(kind,code,value,sec+usec/1e6)
            if kind == 1 and code == 116 and value == 1 and was_idle:timer.start()
            else:
                if keys.pressed_at is None:timer.stop()
                if action == 'toggle':threading.Thread(target=toggle_screen,daemon=True).start()
    notifier=QSocketNotifier(fd,QSocketNotifier.Type.Read);notifier.activated.connect(events)
    print('Power button listener ready: hold 1.2 seconds; no input grab',flush=True)
    if '--show' in sys.argv:QTimer.singleShot(0,show_menu)
    app.exec()
    os.close(fd)


if __name__ == '__main__':main()
