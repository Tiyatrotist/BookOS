# Android <-> Linux geçişi

## Kullanıcı bölümü

Tablet açılışta BookOS masaüstüyle gelir. Android'e (HyperOS) yeniden başlatmadan
geçebilir, Android'deyken tekrar BookOS'a dönebilirsiniz.

Üç yol var:

1. **Tuş kombinasyonu (iki modda da çalışır):** Ses Artır + Ses Azalt tuşlarına
   birlikte 2 saniye basılı tutun. Linux'tayken Android'e, Android'deyken Linux'a geçer.
   Android'in erişilebilirlik kısayolu 3 saniye ister; 2. saniyede geçiş başladığı için
   o kısayol genelde tetiklenmez. Geçişte ses seviyesi bir an oynayabilir.
2. **Masaüstü:** uygulama menüsünden "Android'e Geç" (onay sorar).
3. **Komut satırı:** `bookos gecis android`, `bookos gecis linux`, `bookos gecis durum`.

Ne olur, ne kadar sürer (cihazda ölçüldü, 2026-11-13):
- **Linux → Android:** canlı geçiş, yeniden başlatma yok. Masaüstü kapanır, yaklaşık
  45 saniye sonra Android kilit ekranı gelir (Android'in kendi açılışı ~20 sn).
- **Android → Linux:** tablet yeniden başlar ve BookOS ile açılır (~1,5-2 dakika).
  Android uygulamaları kapanır; kaydedilmemiş işleri önce kaydedin.

Bilinen durumlar:
- Android açıldığında "There's an internal problem with your device" penceresi
  çıkabilir. BookOS çekirdeğiyle çalışan HyperOS'un uyarısıdır; OK ile kapatın.
- Android'e geçişler arasında en az 5 dakika olmalı, 30 dakikada en çok 3 geçiş yapılır.
  Android'in çökme koruması (RescueParty) kısa sürede çok sayıda başlatmayı arıza sayar
  ve sonunda "veriyi sil" ekranına götürebilir; sınırlar bunu önler. Erken denemeler reddedilir.
- Android açılmazsa (zaman aşımı veya sistem çökme döngüsü) tablet BookOS'a yeniden başlar.
- Android'deyken Wi-Fi ve Bluetooth Android'indir; SSH (port 2222) çalışmaya devam eder.

## Teknik bölüm

Slot değişimi yok, bölüm/bootloader yazımı yok; slot B (kurtarma çapası) kullanılmaz.

Parçalar (`device/yunluo/`):
- `switch/bookos-switchd.py` (Debian chroot, root, `bookos-start.sh` başlatır):
  `/dev/input/event*` salt okunur açılır (grab yok); ses tuşu taşıyan ve adı `BookOS` ile
  başlamayan aygıtlar seçilir (yunluo'da `mtk-pmic-keys` = Ses Artır + Güç, `mtk-kpd` =
  Ses Azalt). İki ses tuşu 2 sn basılı kalınca 30 sn bekleme süresiyle
  `bookos-switch <hedef>` çağırır.
- `libexec/bookos-switch` (root, sudoers'ta `android` ve `linux` olarak sabit): argümanı
  doğrular, kendini ayırır (`setsid`), tek geçişe izin verir, Android tarafı betiklerini kök
  sahipli kopyalardan `/dev` altında geçici dosyaya yazıp çalıştırır. Android başlatma
  zamanları duvar saatiyle `/var/lib/bookos/switch-android-starts` içinde tutulur (uptime
  her açılışta sıfırlandığı için kullanılmaz).
- `switch/common.sh`: cihaz/slot kapısı (çıkış 47), `sys.boot_completed=1` şartı (çıkış 4),
  `safe_sync` (çöken system_server'ın bıraktığı FUSE bağlantısı `sync`'i sonsuza dek
  bekletebildi; arka planda en çok 10 sn beklenir).
- `switch/android_mode.sh`: masaüstü ve devralmaları kapatır, `card0` boşalır,
  `bookos-mtk-pq-bypass vendor`, ses ve Wi-Fi iadesi. Sonra:
  - **Arka ışık:** BookOS çekirdeğindeki `led-backlight` sürücüsü `lcd-backlight` LED'inin
    sysfs yazmasını kapatır (`led_sysfs_disable`); Android'in ışık HAL'i EBUSY alır ve
    system_server `setBrightness`'ta çöker. `bookos-backlight` aygıtı sürücüden ayrılır
    (`unbind`, `echo -n` ile tek yazım: toybox `printf` sysfs'e parça parça yazıp ENODEV
    aldı) ve `vendor.light-default` yeniden başlatılır. Bir sonraki açılışta sürücü tekrar bağlanır.
  - **zygote onrestart:** `ctl.start zygote`, init'in `init.zygote64.rc` içindeki onrestart
    adımlarını çalıştırmaz; netd yeniden başlamazsa system_server `DnsManager`'da çöker.
    Elle tekrarlanır: `vdc volume abort_fuse`, audioserver, cameraserver, media, media.tuner
    (bu cihazda yok, zararsız), netd, wificond. `zygote_secondary` durdurulup zygote ile başlatılır.
  - Başarı = 15 sn boyunca aynı `system_server` PID'si; PID iki kez değişirse çıkış 3.
- `switch/linux_mode.sh`: yeniden başlatma. Önce `svc power reboot bookos-linux` denenir; bu
  kök (kernel alanı) kabuktan 0 dönüp hiçbir şey yapmadı, bu yüzden 20 sn sonra
  `setprop sys.powerctl reboot,bookos-linux` ile init'e bırakılır. Açılış nedeni
  `reboot,bookos-linux` olarak kaydedilir.
- Masaüstünü canlı sistemde yeniden başlatmak denendi: KWin seat broker ile yarışıp D-Bus
  doğrulamasıyla (`dbus_pending_call_block ... pending != NULL`) çöktü ve `bookos-gui.sh`
  X11 yedeğine düştü. Bu yarış normal açılışta da nadiren görülüyor (175 başlatmada 10);
  çözülene kadar dönüş yeniden başlatmayla yapılır.
- `sys.boot_completed` hiçbir zaman yazılmaz; BootMonitor yeniden kurulmaz.

Durum: `/run/bookos-mode`, `/run/bookos-switch.result`.
Günlük: `/mnt/android-data/local/tmp/bookos-switch.log`.

Kurulum: `install-ui.sh`. Sudoers satırları mevcut cihaza `sudo bookos-harden-sudo` ile gelir;
tuş kombinasyonu root olduğu için sudoers'tan bağımsız çalışır.

## Takılırsa

1. SSH (`ssh -p 2222 ...`, Wi-Fi yoksa USB/adb yönlendirmesi) ile `sudo bookos gecis linux`.
2. Hiçbiri olmazsa cihazı yeniden başlatın (güç tuşu uzun basış). Açılış her zaman BookOS'a döner.
3. Kurtarma ekranı "veriyi sil" sorarsa onaylamayın; ekrana dokunmadan bekleyin (120 sn sonra
   kendiliğinden yeniden başlar) veya güç tuşuyla yeniden başlatın.

## Açık konu

Her normal açılışta da system_server, BookOS ekranı devralmadan önce (~28. sn) aynı arka ışık
EBUSY hatasıyla bir kez çöküyor; bu RescueParty sayacına eklenir. Kalıcı çözüm çekirdekte:
`led-backlight`'ın `led_sysfs_disable` çağrısını kaldırmak ya da sürücüyü BookOS masaüstü
başlarken bağlamak (yeni çekirdek derlemesi ve slot A yazımı gerektirir).
