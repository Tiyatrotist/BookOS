# BookOS — askıda (2026-11-27)

Proje sahibinin kararıyla askıya alındı. Bu belge, kaldığı yerden devam etmek için
gereken her şeyi özetler. Ayrıntılar `docs/` altındadır; yol haritası
[`docs/product/bookos-1.0-plan.md`](docs/product/bookos-1.0-plan.md).

## Son durum (tablette doğrulandı, UI RC44, sürüm `afa78f7-20261113`)

- Xiaomi Redmi Pad (yunluo, MT6789): slot A'da BookOS çekirdeği, Android (HyperOS) önce
  açılır, ~30. sn'de çekirdek köprüsü (`kernel/bookos_runtime.c`) Debian 13 + KDE Plasma 6
  Wayland masaüstünü başlatır. Açılıştan masaüstüne ~60 sn. Slot B stok kurtarma çapasıdır.
- Çalışanlar: dokunmatik, döndürme, ses, Bluetooth, güç tuşu (kısa basış ekran, uzun basış
  menü), ekran klavyesi (Maliit motoru + BookOS arayüzü + uinput yardımcısı), BookOS markası
  (turuncu/lacivert, "B∞kOS" logosu, açılış animasyonu, KSplash, tema, duvar kâğıdı),
  `bookos` yönetim komutu (`durum`, `doktor`, `performans`, `guncelle`, `gecis`),
  Linux→Android canlı geçiş, Android→Linux yeniden başlatmayla
  ([`docs/android-linux-switch.md`](docs/android-linux-switch.md)).
- Düzeltilmiş kritik sorunlar: Xiaomi BootMonitor 20 dk yeniden başlatma döngüsü
  (`docs/slot-a-checkpoint.md`), userdata checkpoint geri alması, eski Plymouth açılış ekranı.

## Açık sorunlar (öncelik sırasıyla)

1. **Arka ışık / RescueParty:** çekirdekteki `led-backlight` sürücüsü `lcd-backlight`'ın sysfs
   yazmasını kapatıyor; Android'in system_server'ı her açılışta bir kez `setBrightness`'ta
   çöküyor ve RescueParty sayacına ekleniyor. Kalıcı çözüm çekirdekte (yeni derleme + slot A).
2. **Wi-Fi:** Plasma'da KDE Cüzdan (KWallet) hataları yüzünden Wi-Fi'ye bağlanılamıyor.
3. Firefox "güvenlik" hatası teşhis edilmedi (chroot içinde kullanıcı ad alanı yok).
4. Güvenlik planı Faz 3-5 yapılmadı: `bookos` kullanıcısının `sudo` yetkisi hâlâ sınırsız,
   parola/anahtar parolası kullanıcıya bırakıldı ([`docs/security-hardening-plan.md`](docs/security-hardening-plan.md)).
5. Ölçek 1.25'e sabit (KWin QPainter dönüşüm eklentisi 1600x960/1.25'e bağlı).

## Depoda olmayanlar (GitHub'a konmadı, bilerek)

| Yerel yol | Ne | Neden depoda değil / nasıl geri gelir |
|---|---|---|
| `config/device.local.conf` | Cihaz seri numarası (kapılar bunu kullanır) | Kişisel; `config/device.local.conf.example`'dan yeniden oluşturulur, seri `adb get-serialno` ile okunur |
| `stock/*.tgz`, `stock/yunluo_tr_global_images_*` | Xiaomi stok yazılımı (HyperOS OS1.0.8.0) | Xiaomi'nin dosyası; resmi kaynaktan yeniden indirilebilir |
| `kernel/upstream/` | Satıcı çekirdek ağacı | Bütün BookOS değişiklikleri `kernel/patches/bookos-kernel-tree.patch` içinde; başlıktaki commit'e uygulanır |
| `kernel/android-build/` | Android çekirdek derleme araçları ve çıktıları | Google/Android kaynaklarından yeniden kurulur |
| `build/`, `work/`, `out/` | rootfs, paket ve RC çıktıları | Betiklerle yeniden üretilir; `out/` paketleri seri numarası içerir |
| Tabletteki `/data/local/tmp/bookos-rootfs-rc13-8g.ext4` | Kurulu Debian rootfs (~8 GB) | Tablette durur; `scripts/build-rootfs-image.sh` ile yeniden üretilir |

## Devam etmek için

1. WSL Debian'da depoyu klonla, `config/device.local.conf`'u oluştur.
2. Windows'ta `tools/windows/dev.ps1` ve `ssh.ps1` (adb/fastboot kapıları, SSH yardımcıları).
3. UI paketi: `./scripts/build.sh ui out/bookos-yunluo-ui-wayland-rcNN.tar.gz`, tablette
   `sudo bookos guncelle <paket> <sha256>`. Testler: `python3 -m unittest discover -s tests`.
4. Çekirdek: `kernel/patches/bookos-kernel-tree.patch` + `kernel/android-build/build.config.yunluo.bookos`.
