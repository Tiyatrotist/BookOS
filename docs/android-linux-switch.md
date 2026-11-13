# Android <-> Linux canlı geçiş

## Kullanıcı bölümü

Tablet açılışta BookOS masaüstüyle gelir. Yeniden başlatmadan Android'e (HyperOS)
geçebilir, Android'deyken tekrar BookOS'a dönebilirsiniz.

Üç yol var:

1. **Tuş kombinasyonu (iki modda da çalışır):** Ses Artır + Ses Azalt tuşlarına
   birlikte 2 saniye basılı tutun. Linux'tayken Android'e, Android'deyken Linux'a geçer.
   Android'in erişilebilirlik kısayolu 3 saniye ister; 2. saniyede geçiş başladığı için
   o kısayol genelde tetiklenmez. Geçişte ses seviyesi bir an oynayabilir.
2. **Masaüstü:** uygulama menüsünden "Android'e Geç" (onay sorar).
3. **Komut satırı:** `bookos gecis android`, `bookos gecis linux`, `bookos gecis durum`.

Süre: Android'e geçiş yaklaşık 1 dakika, Linux'a dönüş 1-2 dakika. Ekran bu sürede
kararabilir veya Android açılış animasyonu görünebilir; tuşlara tekrar tekrar basmayın.
Geçiş sırasında kaydedilmemiş işler kaybolur (uygulamalar uyarı almadan kapatılır).

Sınırlar:
- Android'e geçişler arasında en az 5 dakika olmalı (Android'in çökme koruması
  "fabrika ayarlarına sıfırla" ekranına yol açmasın diye). Daha erken denerseniz geçiş reddedilir.
- Android açılmazsa (zaman aşımı veya sistem çökme döngüsü) otomatik Linux'a dönülür.
- Android'deyken Wi-Fi ve Bluetooth Android'indir; SSH (port 2222) çalışmaya devam eder.
- Android'deyken `bookos doktor` "masaüstü hazır değil" diye uyarabilir; bu normaldir.

## Teknik bölüm

Canlı geçiştir: yeniden başlatma yok, slot değişimi yok, bölüm/bootloader yazımı yok.
Slot B (kurtarma çapası) hiçbir şekilde kullanılmaz.

Parçalar (`device/yunluo/`):
- `switch/bookos-switchd.py` (Debian chroot, root, `bookos-start.sh` sshd'den sonra başlatır):
  `/dev/input/event*` salt okunur açılır (grab yok), ses tuşu taşıyan, adı `BookOS` ile
  başlamayan aygıtlar yetenekle seçilir; iki ses tuşu 2 sn basılı kalınca (`Chord`) 30 sn
  bekleme süresiyle `bookos-switch <hedef>` çağırır. Aygıtlar 10 sn'de bir yeniden taranır.
- `libexec/bookos-switch` (root, sudoers'ta `android` ve `linux` olarak sabit): argümanı
  doğrular, kendini ayırır (`setsid`), `/run/bookos-switch.lock` ile tek geçişe izin verir,
  Android tarafı betiklerini kök sahipli kopyalardan (`/usr/local/libexec/bookos/android/`)
  `/dev` altında geçici dosyaya yazıp çalıştırır (`/data` yolu çözülmez).
- `switch/common.sh`: seri no / slot A / kilitsiz bootloader / `bookos.runtime=1` kapısı
  (çıkış 47) ve `sys.boot_completed=1` şartı (çıkış 4); ikisinde de hiçbir şey değişmez.
- `switch/android_mode.sh`: masaüstü ve devralmaları (seat broker, dokunmatik köprüsü, OSK,
  güç tuşu, ses yolu, NetworkManager, Bluetooth köprüsü) kapatılır; `card0` tutan süreç
  kalmadığı doğrulanır; `bookos-mtk-pq-bypass vendor`; ses HAL + audioserver; Wi-Fi iade
  (`/dev/wmtWifi` 0); sonra sırayla `vendor.hwcomposer-2-3`, `pq-2-2`, `surfaceflinger`,
  Wi-Fi HAL, `wificond`, `zygote`. Başarı = 15 sn boyunca aynı `system_server` PID'si
  (`sys.boot_completed` zaten 1 olduğu için kanıt değildir). PID iki kez değişirse (çökme
  döngüsü) çıkış 3.
- `switch/linux_mode.sh` + `bookos-gui.sh` + `bookos-network.sh` + Bluetooth başlatıcı:
  zygote orderly durdurulur, sonra açılıştaki yol aynen çalışır.
- `sys.boot_completed` hiçbir zaman yazılmaz veya 0'a çekilmez; BootMonitor yeniden kurulmaz.

Durum: `/run/bookos-mode` (android|linux), `/run/bookos-switch.result`.
Günlük: `/mnt/android-data/local/tmp/bookos-switch.log` (256 KB'ta `.1`e döner; dizin
gerçek yolu doğrulanamazsa `/var/log/bookos-switch.log`). Android başlatma zamanları
`/var/lib/bookos/switch-android-starts` içinde (5 dk bekleme için).

Hata geri alma: Android açılmazsa sarmalayıcı Linux'a döner. Linux dönüşü başarısız olursa
(`bookos-gui.sh` 46/48/49 çıkışları) Android'e geri DÖNÜLMEZ; açılıştaki hata davranışı aynıdır
(ekran kararır, SSH açık). `bookos-gui.sh` 45 ise Android'i kendisi geri başlatır.

Kurulum: `install-ui.sh` dosyaları yükler. Sudoers satırları yalnızca `sudo bookos-harden-sudo`
ile mevcut cihaza gelir; o çalıştırılmadan "Android'e Geç" menüsü ve `bookos gecis` sudo'da
takılır (tuş kombinasyonu root olduğu için sudoers'tan bağımsız çalışır).

## Takılırsa

1. Ekran kararmış ama cihaz yanıt veriyorsa: SSH (`ssh -p 2222 ...`, Wi-Fi yoksa USB/adb
   yönlendirmesi) ile `sudo bookos gecis linux`, ardından `bookos gecis durum` ve günlük.
2. Takılı kalan geçiş kilidi yoksa durum dosyası şaşmışsa: `sudo rm /run/bookos-mode`
   (mod ekrandaki süreçlerden yeniden tahmin edilir).
3. Hiçbiri olmazsa: cihazı yeniden başlatın (güç tuşu uzun basış veya Ses Azalt + Güç
   zorla kapatma). Açılış her zaman BookOS'a döner; Android'e kalıcı geçiş yoktur.
4. Kurtarma ekranı "veriyi sil" sorarsa onaylamayın; slot B kurtarma çapası ayrı belgelenmiştir.

## Doğrulanmamış cihaz varsayımları (ilk denemeden önce salt okunur kontrol edin)

- `getprop | grep init.svc` içinde ek servisler (zygote_secondary, wpa_supplicant HAL, BT HAL).
- Ses tuşlarının hangi `/proc/bus/input/devices` aygıtlarında olduğu.
- `/dev/wmtWifi` değerine 0 yazılabildiği.
- PackageWatchdog / RescueParty eşikleri (5 dk bekleme bir tahmindir).
- Ses Artır/Azalt tuşlarının Linux'ta (KWin) olay almadığı; Android erişilebilirlik 3 sn kısayolu.
