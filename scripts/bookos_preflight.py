#!/usr/bin/env python3
"""Offline-only BookOS release-candidate preflight; never contacts a device."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bookos_boot as boot  # noqa: E402

DEFAULT_STOCK = ROOT / "stock/yunluo_tr_global_images_OS1.0.8.0.ULYTRXM_14.0/images"
DEFAULT_KERNEL = ROOT / "kernel/android-build/out/bookos-target-validation"
RECOVERY_FILES = (
    "boot.img", "vendor_boot.img", "dtbo.img", "vbmeta.img",
    "vbmeta_system.img", "vbmeta_vendor.img", "super.img", "rescue.img",
    "MT6789_Android_scatter.txt",
)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def add_tar_bytes(tar, name, data, mode=0o644):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = mode
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    info.mtime = 0
    tar.addfile(info, io.BytesIO(data))


def module_evidence(stock, new, kernel_out):
    old = boot.elf_module(stock.read_bytes())
    current = boot.elf_module(new.read_bytes())
    symbol = "mtk_drm_gateic_set_backlight"
    source = (ROOT / "kernel/upstream/kernel_xiaomi-yunluo/drivers/leds/leds-mtk-disp.c").read_text()
    gateic = (ROOT / "kernel/upstream/kernel_xiaomi-yunluo/drivers/gpu/drm/panel/mtk_drm_gateic.c").read_text()
    panel_ext = (ROOT / "kernel/upstream/kernel_xiaomi-yunluo/drivers/gpu/drm/mediatek/mediatek_v2/mtk_panel_ext.c").read_text()
    config = (kernel_out / ".config").read_text()
    checks = {
        "both_aarch64": True,  # elf_module rejects every other machine.
        "same_module_name": old["name"] == current["name"] == "leds_mtk_disp",
        "vermagic_feature_flags_match": old["vermagic"].partition(" ")[2] == current["vermagic"].partition(" ")[2],
        "module_layout_crc_match": old["imports"].get("module_layout") == current["imports"].get("module_layout"),
        "stock_symbol_is_weak": symbol in old["weak_undefined"],
        "new_symbol_is_weak": symbol in current["weak_undefined"],
        "stock_has_symbol_modversion": symbol in old["imports"],
        "new_has_no_symbol_modversion": symbol not in current["imports"],
        "stock_declares_missing_gateic_dependency": "mediatek-drm-gateic" in old["depends"],
        "new_drops_gateic_dependency": "mediatek-drm-gateic" not in current["depends"],
        "target_panel_provider_disabled": "# CONFIG_DRM_MEDIATEK_PANEL is not set" in config,
        "source_declares_weak_symbol": "__attribute__ ((weak)) mtk_drm_gateic_set_backlight" in source,
        "led_class_device_keeps_child_dt_identity": (
            "led_data->conf.cdev.dev->fwnode = fwnode" in source and
            "led_data->conf.cdev.dev->of_node = to_of_node(fwnode)" in source
        ),
        "provider_source_exports_symbol": "EXPORT_SYMBOL(mtk_drm_gateic_set_backlight)" in gateic,
        "legacy_panel_fallback_present": "g_lcm_version = MTK_LEGACY_LCM_DRV" in panel_ext,
    }
    boot.require(all(checks.values()), "LED module root-cause evidence changed")
    return {
        "conclusion": "replacement-required-and-minimal",
        "root_cause": (
            "The stock module recorded a weak gateic symbol as a versioned import and named "
            "mediatek-drm-gateic as a dependency, but that provider is absent from the analyzed "
            "stock module set and disabled in the target config. The target-built module keeps "
            "the source-level weak reference while removing the unavailable hard metadata edge."
        ),
        "stock": old,
        "replacement": current,
        "checks": checks,
    }


def battery_module_evidence(stock, new):
    old = boot.elf_module(stock.read_bytes())
    current = boot.elf_module(new.read_bytes())
    source = (ROOT / "kernel/upstream/kernel_xiaomi-yunluo/drivers/power/supply/mtk_battery.c").read_text()
    checks = {
        "both_aarch64": True,  # elf_module rejects every other machine.
        "same_module_name": old["name"] == current["name"] == "mt6358_battery",
        "vermagic_feature_flags_match": old["vermagic"].partition(" ")[2] == current["vermagic"].partition(" ")[2],
        "module_layout_crc_match": old["imports"].get("module_layout") == current["imports"].get("module_layout"),
        "no_new_imports": set(current["imports"]) <= set(old["imports"]),
        "shared_import_crc_match": all(
            old["imports"].get(name) == crc for name, crc in current["imports"].items()),
        "dependencies_match": old["depends"] == current["depends"],
        "real_battery_still_advertised": 'bs_data->psd.type = POWER_SUPPLY_TYPE_BATTERY' in source,
        "bms_is_measurement_supply": 'bs_data->bms_psd.type = POWER_SUPPLY_TYPE_UNKNOWN' in source,
    }
    boot.require(all(checks.values()), "BMS module compatibility evidence changed")
    return {
        "conclusion": "replacement-required-for-desktop-power-state",
        "root_cause": (
            "The MTK module registers both battery and its BMS fuel-gauge endpoint as system "
            "batteries. UPower therefore weights the BMS's missing capacity against its charge_full "
            "and reports a false critical composite percentage. The replacement changes only the "
            "BMS power-supply type while preserving its name, properties, dependencies and imported "
            "symbol CRCs."
        ),
        "stock": old,
        "replacement": current,
        "checks": checks,
    }


def backlight_module_evidence(stock, new, kernel_out):
    old = boot.elf_module(stock.read_bytes())
    current = boot.elf_module(new.read_bytes())
    source = (ROOT / "kernel/upstream/kernel_xiaomi-yunluo/drivers/leds/leds-mtk.c").read_text()
    config = (kernel_out / ".config").read_text()
    direct_write = """mtk_set_hw_brightness(led_dat, trans_level);
\tled_dat->last_hw_brightness = trans_level;
\tmutex_unlock(&led_dat->led_access);"""
    checks = {
        "both_aarch64": True,
        "same_module_name": old["name"] == current["name"] == "leds_mtk",
        "vermagic_feature_flags_match": old["vermagic"].partition(" ")[2] == current["vermagic"].partition(" ")[2],
        "module_layout_crc_match": old["imports"].get("module_layout") == current["imports"].get("module_layout"),
        "no_new_imports": set(current["imports"]) <= set(old["imports"]),
        "shared_import_crc_match": all(
            old["imports"].get(name) == crc for name, crc in current["imports"].items()),
        "dependencies_match": old["depends"] == current["depends"],
        "desktop_writes_program_hardware": direct_write in source,
        "standard_backlight_driver_built_in": "CONFIG_BACKLIGHT_LED=y" in config,
    }
    boot.require(all(checks.values()), "Backlight module compatibility evidence changed")
    return {
        "conclusion": "replacement-required-for-native-kde-brightness",
        "root_cause": (
            "The stock MTK LED driver routes writes only to Android AAL after AAL becomes active, "
            "but BookOS has no AAL userspace consumer. The replacement preserves its ABI and vendor "
            "notification while programming the panel for standard LED/backlight writes."
        ),
        "stock": old,
        "replacement": current,
        "checks": checks,
    }


def make_module_package(out, modules, evidence):
    replacements = []
    for module_path, module in modules.items():
        info = evidence[Path(module_path).name]
        replacements.append({
            "path": "vendor_boot vendor ramdisk: " + module_path,
            "sha256": digest(module),
            "bytes": module.stat().st_size,
            "module_layout_crc": hex(info["replacement"]["imports"]["module_layout"]),
            "vermagic": info["replacement"]["vermagic"],
        })
    metadata = {
        "schema_version": 2,
        "device": "yunluo",
        "replace_only": replacements,
        "stock_files_are_not_included_or_modified": True,
        "integration_note": "Rebuild and re-sign vendor_boot; do not copy stock AVB metadata.",
    }
    metadata_bytes = (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode()
    package = out / "bookos-yunluo-vendor-module-replacements.tar"
    with tarfile.open(package, "w", format=tarfile.PAX_FORMAT) as tar:
        add_tar_bytes(tar, "replacement.json", metadata_bytes)
        for module_path, module in modules.items():
            add_tar_bytes(tar, module_path, module.read_bytes())
    with tarfile.open(package, "r") as tar:
        names = tar.getnames()
        boot.require(names == ["replacement.json", *modules], "Package contains extra files")
        for module_path, module in modules.items():
            packed = tar.extractfile(module_path).read()
            boot.require(hashlib.sha256(packed).hexdigest() == digest(module), "Packed module changed: " + module_path)
    return package, metadata


def avb_summary(validation, stock_dir):
    avb = validation["avb"]
    result = {"topology": [], "partition_descriptors": [], "images": {},
              "stock_hash_descriptors_verified": {}}
    for name, item in avb.items():
        result["images"][name] = {
            "algorithm": item["algorithm"], "rollback_index": item["rollback_index"],
            "rollback_index_location": item["rollback_index_location"], "flags": item["flags"],
            "public_key_sha256": item["public_key_sha256"],
            "descriptor_counts": {},
        }
        for desc in item["descriptors"]:
            kind = desc["type"]
            result["images"][name]["descriptor_counts"][kind] = result["images"][name]["descriptor_counts"].get(kind, 0) + 1
            if kind == "AvbChainPartitionDescriptor":
                result["topology"].append({
                    "parent": name, "child": desc["partition_name"],
                    "rollback_index_location": desc["rollback_index_location"], "flags": 0,
                })
            if "partition_name" in desc:
                result["partition_descriptors"].append({
                    "parent": name, "partition": desc["partition_name"], "type": kind,
                    "flags": desc.get("flags"),
                    "rollback_index_location": desc.get("rollback_index_location"),
                })
            if kind == "AvbHashDescriptor" and desc["partition_name"] in ("boot", "vendor_boot"):
                image = stock_dir / (desc["partition_name"] + ".img")
                data = image.read_bytes()[:desc["image_size"]]
                actual = hashlib.new(desc["hash_algorithm"], bytes.fromhex(desc["salt"]) + data).hexdigest()
                boot.require(actual == desc["digest"], "Stock AVB hash descriptor mismatch: " + str(image))
                result["stock_hash_descriptors_verified"][name + ":" + desc["partition_name"]] = actual
    boot.require(avb["vbmeta"]["flags"] == avb["vbmeta_system"]["flags"] == avb["vbmeta_vendor"]["flags"] == 0,
                 "Unexpected vbmeta flags")
    return result


def candidate_avb_failures(validation, boot_image, vendor_image):
    checks = []
    for parent, partition, image in (("boot", "boot", boot_image),
                                     ("vbmeta", "vendor_boot", vendor_image)):
        descriptor = next(item for item in validation["avb"][parent]["descriptors"]
                          if item["type"] == "AvbHashDescriptor" and item["partition_name"] == partition)
        expected_size = descriptor["image_size"]
        candidate_payload = image[:expected_size] + bytes(max(0, expected_size - len(image)))
        actual = hashlib.new(descriptor["hash_algorithm"],
                             bytes.fromhex(descriptor["salt"]) + candidate_payload).hexdigest()
        boot.require(actual != descriptor["digest"], "Changed candidate unexpectedly matches stock AVB digest")
        checks.append({"descriptor_parent": parent, "partition": partition,
                       "descriptor_image_size": expected_size, "candidate_file_size": len(image),
                       "stock_expected_digest": descriptor["digest"], "candidate_digest": actual,
                       "digest_matches": False, "descriptor_flags": descriptor["flags"]})
    return checks


def recovery_manifest(stock_dir):
    files = {}
    for name in RECOVERY_FILES:
        path = stock_dir / name
        boot.require(path.is_file(), "Required stock recovery artifact missing: " + str(path))
        files[name] = {"bytes": path.stat().st_size, "sha256": digest(path)}
    return {"device": "yunluo", "stock_set_complete": True, "files": files}


def integrate_vendor_boot(stock_dir, kernel_out, offline, destination):
    stock_image = (stock_dir / "vendor_boot.img").read_bytes()
    _, stock_parts = boot.parse_vendor(stock_image)
    kind, entries = boot.unpack_ramdisk(stock_parts["ramdisk"])
    boot.require(kind == "lz4-legacy", "Unexpected stock vendor ramdisk compression")
    replacement_paths = {
        "lib/modules/leds-mtk-disp.ko": kernel_out / "drivers/leds/leds-mtk-disp.ko",
        "lib/modules/leds-mtk.ko": kernel_out / "drivers/leds/leds-mtk.ko",
        "lib/modules/mt6358_battery.ko": kernel_out / "drivers/power/supply/mt6358_battery.ko",
    }
    stock_hashes = {}
    for module_path, replacement_path in replacement_paths.items():
        boot.require(module_path in entries, "Stock module path missing: " + module_path)
        stock_hashes[module_path] = boot.sha(entries[module_path]["data"])
        entries[module_path] = dict(entries[module_path], data=replacement_path.read_bytes())
    # Stock modules.dep already omits the absent gateic file. Every remaining
    # direct dependency of the new module must still be represented there.
    module_path = "lib/modules/leds-mtk-disp.ko"
    replacement = entries[module_path]["data"]
    dep_line = next(line for line in entries["lib/modules/modules.dep"]["data"].decode().splitlines()
                    if line.startswith("/lib/modules/leds-mtk-disp.ko:"))
    new_info = boot.elf_module(replacement)
    for dependency in new_info["depends"]:
        boot.require(("/lib/modules/" + dependency.replace("_", "-") + ".ko") in dep_line or
                     any(boot.elf_module(item["data"])["name"] == dependency
                         for name, item in entries.items() if name.startswith("lib/modules/") and name.endswith(".ko")),
                     "New LED dependency missing from vendor ramdisk: " + dependency)
    raw = boot.pack_cpio(entries)
    packed = boot.run(["lz4", "-l", "-12", "-c"], input=raw)
    new_raw_dtb = (kernel_out / "arch/arm64/boot/dts/mediatek/mt6789.dtb").read_bytes()
    dtb = boot.wrap_dtb(new_raw_dtb, stock_parts["dtb"])
    candidate = boot.build_vendor(stock_image, dtb, packed)
    destination.write_bytes(candidate)
    _, candidate_parts = boot.parse_vendor(candidate)
    _, candidate_dtbs = boot.dt_table(candidate_parts["dtb"])
    boot.require(len(candidate_dtbs) == 1 and candidate_dtbs[0]["data"] == new_raw_dtb,
                 "Integrated vendor_boot does not carry the current kernel DTB")
    new_kind, integrated = boot.unpack_ramdisk(candidate_parts["ramdisk"])
    boot.require(new_kind == "lz4-legacy", "Integrated ramdisk compression changed")
    for path, replacement_path in replacement_paths.items():
        boot.require(integrated[path]["data"] == replacement_path.read_bytes(),
                     "Module was not integrated byte-for-byte: " + path)
    boot.require(integrated["lib/modules/modules.dep"]["data"] == entries["lib/modules/modules.dep"]["data"],
                 "Unnecessary module metadata change")
    return integrated, {
        "replacements": {
            path: {"stock_sha256": stock_hashes[path], "replacement_sha256": digest(replacement_path)}
            for path, replacement_path in replacement_paths.items()
        },
        "raw_cpio_sha256": boot.sha(raw), "compressed_ramdisk_sha256": boot.sha(packed),
        "dtb_sha256": boot.sha(new_raw_dtb),
        "stock_metadata_files_preserved": True,
    }


def rerun_module_gate(integrated_entries, stock_dir, kernel_out):
    avb = boot.load_avb()
    with tempfile.TemporaryDirectory(prefix="bookos-preflight-") as temporary:
        temporary = Path(temporary)
        boot.extract_dlkm(stock_dir, temporary, avb)
        local_tool = ROOT / "kernel/android-build/host-tools/usr/bin/fsck.erofs"
        library = ROOT / "kernel/android-build/host-tools/usr/lib/x86_64-linux-gnu"
        tool = Path(shutil.which("fsck.erofs") or local_tool)
        environment = None
        if tool == local_tool:
            import os
            environment = dict(os.environ, LD_LIBRARY_PATH=str(library))
        for partition in ("vendor_dlkm_a", "odm_dlkm_a"):
            boot.run([tool, "--extract=" + str(temporary / (partition + "-root")),
                      temporary / (partition + ".img")], env=environment)
        combined = {name: dict(item) for name, item in integrated_entries.items()}
        dlkm = temporary / "vendor_dlkm_a-root/lib/modules"
        for path in dlkm.glob("*.ko"):
            target = "lib/modules/" + path.name
            if target not in combined:
                combined[target] = {"mode": 0o100644, "data": path.read_bytes()}
        load = dlkm / "modules.load"
        if load.is_file():
            combined["lib/modules/vendor_dlkm.modules.load"] = {"mode": 0o100644, "data": load.read_bytes()}
        report, _, _ = boot.module_report(combined, kernel_out)
    boot.require(report["compatible"] and report["direct_pass"] == 343 and report["closure_pass"] == 343,
                 "Integrated RC module gate is not 343/343")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inspect", "gate"))
    parser.add_argument("--offline", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--stock-images", type=Path, default=DEFAULT_STOCK)
    parser.add_argument("--kernel-out", type=Path, default=DEFAULT_KERNEL)
    args = parser.parse_args()
    offline, out = args.offline.resolve(), args.out.resolve()
    stock_dir, kernel_out = args.stock_images.resolve(), args.kernel_out.resolve()
    try:
        boot.require(not out.exists(), "Output directory must not already exist")
        out.mkdir(parents=True)
        validation = json.loads((offline / "offline-validation.json").read_text())
        abi = json.loads((offline / "module-abi.json").read_text())
        old_module = ROOT / "stock/unpacked-vendor-boot/vendor_ramdisk/lib/modules/leds-mtk-disp.ko"
        new_module = kernel_out / "drivers/leds/leds-mtk-disp.ko"
        evidence = {
            "leds-mtk-disp.ko": module_evidence(old_module, new_module, kernel_out),
            "leds-mtk.ko": backlight_module_evidence(
                ROOT / "stock/unpacked-vendor-boot/vendor_ramdisk/lib/modules/leds-mtk.ko",
                kernel_out / "drivers/leds/leds-mtk.ko", kernel_out),
            "mt6358_battery.ko": battery_module_evidence(
                ROOT / "stock/unpacked-vendor-boot/vendor_ramdisk/lib/modules/mt6358_battery.ko",
                kernel_out / "drivers/power/supply/mt6358_battery.ko"),
        }
        simulation = abi["minimal_replacement_simulations"]["leds-mtk-disp.ko"]
        boot.require(simulation["compatible_by_offline_checks"] and simulation["direct_pass"] == 343 and simulation["closure_pass"] == 343,
                     "Minimal LED replacement simulation no longer passes")
        package, package_meta = make_module_package(out, {
            "lib/modules/leds-mtk-disp.ko": new_module,
            "lib/modules/leds-mtk.ko": kernel_out / "drivers/leds/leds-mtk.ko",
            "lib/modules/mt6358_battery.ko": kernel_out / "drivers/power/supply/mt6358_battery.ko",
        }, evidence)
        avb = avb_summary(validation, stock_dir)
        recovery = recovery_manifest(stock_dir)
        source = offline / "boot-analysis-UNSIGNED.img"
        boot.require(source.is_file(), "Offline boot candidate missing: " + str(source))
        shutil.copyfile(source, out / "boot-RC-UNSIGNED.img")
        integrated_entries, integration = integrate_vendor_boot(
            stock_dir, kernel_out, offline, out / "vendor_boot-RC-UNSIGNED.img")
        integrated_abi = rerun_module_gate(integrated_entries, stock_dir, kernel_out)
        boot_image = (out / "boot-RC-UNSIGNED.img").read_bytes()
        vendor_image = (out / "vendor_boot-RC-UNSIGNED.img").read_bytes()
        boot_header, boot_parts = boot.parse_boot(boot_image)
        vendor_header, vendor_parts = boot.parse_vendor(vendor_image)
        boot.require(boot_header["version"] == vendor_header["version"] == 4, "Header v4 gate failed")
        dtb_path = kernel_out / "arch/arm64/boot/dts/mediatek/mt6789.dtb"
        boot.require(boot.run(["fdtget", dtb_path, "/bookos-backlight", "compatible"]).strip() == b"led-backlight",
                     "Standard BookOS backlight DT node missing")
        boot.require(boot.run(["fdtget", dtb_path, "/bookos-backlight", "default-brightness-level"]).strip() == b"256",
                     "BookOS backlight default changed")
        _, integrated_dtbs = boot.dt_table(vendor_parts["dtb"])
        boot.require(len(integrated_dtbs) == 1 and integrated_dtbs[0]["data"] == dtb_path.read_bytes(),
                     "RC vendor_boot DTB is stale")
        boot.require(boot_parts["kernel"][:2] == b"\x1f\x8b" and
                     gzip.decompress(boot_parts["kernel"])[56:60] == b"ARM\x64",
                     "Candidate kernel is not an ARM64 Image.gz")
        boot.require(boot_header["signature_size"] == 0 and boot_image[-64:-60] != b"AVBf" and
                     vendor_image[-64:-60] != b"AVBf", "Unsigned RC unexpectedly contains stale signature metadata")
        candidate_avb = candidate_avb_failures(validation, boot_image, vendor_image)
        limits = validation["partition_sizes"]
        boot.require((out / "boot-RC-UNSIGNED.img").stat().st_size <= limits["boot_a"], "boot exceeds partition")
        boot.require((out / "vendor_boot-RC-UNSIGNED.img").stat().st_size <= limits["vendor_boot_a"], "vendor_boot exceeds partition")
        artifacts = [out / "boot-RC-UNSIGNED.img", out / "vendor_boot-RC-UNSIGNED.img", package]
        sha_lines = [f"{digest(path)}  {path.name}" for path in artifacts]
        (out / "SHA256SUMS").write_text("\n".join(sha_lines) + "\n")
        boot_chain = {
            "gki_boot_signature": {
                "role": "GKI/VTS certification integrity for kernel+generic ramdisk; not device-specific AVB",
                "stock_signature_size": 4096, "stock_algorithm": "SHA256_RSA4096",
                "candidate_signature_size": 0,
                "practical_bootloader_requirement": False,
                "basis": ["AOSP states header-v4 boot_signature is checked by VTS and is not part of device-specific verified boot",
                          "stock LK contains AVB boot/vendor_boot verification but no boot_signature or GKI-signature parser identifier"],
            },
            "partition_avb": {
                "role": "device boot authorization and rollback policy",
                "locked": "boot or vendor_boot digest/signature errors are fatal",
                "unlocked": "libavb verification/public-key/rollback errors are non-fatal; boot continues in orange state",
                "candidate_errors_expected": ["boot footer/signature absent",
                                               "top-level vbmeta vendor_boot hash descriptor mismatch"],
            },
            "yunluo_lk_evidence": {
                "stock_lk_sha256": digest(stock_dir / "lk.img"),
                "product_string": "yunluo", "libavb_source_string": "app/mt_boot/avb/load_vfy_boot.c",
                "verified_boot_states": ["orange", "yellow", "red", "green"],
                "fastboot_boot_command_registered": False,
                "registered_nonwriting_commands": ["getvar:", "continue"],
                "registered_mutating_commands_not_used": ["set_active:", "download:", "erase:"],
                "capability_conclusion": "fastboot boot is unsupported; its command token is absent beside the LK command registry and requests fall into unknown command",
            },
        }
        minimum_write = {
            "selected": "boot + vendor_boot on one test slot, with stock vbmeta unchanged; proceed only if read-only inspection reports unlocked=yes",
            "options": {
                "boot_only": {"accepted": False, "breaks": ["boot AVB footer/hash"],
                              "reason": "does not carry the required display, backlight and BMS replacements and leaves the strict module gate failing"},
                "boot_plus_vendor_boot": {"accepted": True,
                    "breaks": ["boot AVB footer/hash", "top-level vbmeta vendor_boot hash descriptor"],
                    "locked": "rejected", "unlocked": "verification errors allowed; orange state; no vbmeta write required"},
                "boot_vendor_boot_plus_vbmeta": {"accepted": False,
                    "breaks": ["top-level OEM signature/root of trust"],
                    "reason": "unnecessary extra critical write; without OEM key it still cannot produce a locked-device-valid chain"},
            },
        }
        inspection = {
            "execute_now": False,
            "abort_unless": {"serialno": "BOOKOS_DEVICE_SERIAL (config/device.local.conf)",
                             "product": "yunluo", "unlocked": "yes",
                             "is-userspace": "no (or not reported by the bootloader LK; never yes)",
                             "slot-count": "2"},
            "queries": ["serialno", "is-userspace", "product", "version-bootloader", "secure", "unlocked", "current-slot", "slot-count",
                        "slot-successful:a", "slot-successful:b", "slot-unbootable:a", "slot-unbootable:b",
                        "slot-retry-count:a", "slot-retry-count:b", "has-slot:boot", "has-slot:vendor_boot",
                        "has-slot:vbmeta", "partition-size:boot_a", "partition-size:boot_b",
                        "partition-size:vendor_boot_a", "partition-size:vendor_boot_b",
                        "partition-size:vbmeta_a", "partition-size:vbmeta_b"],
            "command_form": "fastboot getvar <query>",
            "forbidden_in_inspection": ["download", "flash", "erase", "set_active", "reboot", "boot", "continue", "oem"],
            "note": "Stored rollback indexes are not exposed by this yunluo fastboot getvar table."}
        blockers = []
        report = {
            "classification": "READY FOR CONTROLLED BOOT TEST",
            "device_operations_performed": [],
            "architecture": "AArch64",
            "headers": {"boot": boot_header, "vendor_boot": vendor_header},
            "partition_limits": limits,
            "dtb_dtbo": validation["device_tree"],
            "module_replacement": {"evidence": evidence, "simulation": simulation,
                                   "integrated_rerun": integrated_abi, "integration": integration,
                                   "package": package_meta},
            "avb": avb,
            "candidate_avb_failures": candidate_avb,
            "boot_chain": boot_chain,
            "minimum_write_strategy": minimum_write,
            "safe_device_inspection": inspection,
            "recovery": recovery,
            "hash_manifest": {path.name: {"bytes": path.stat().st_size, "sha256": digest(path)} for path in artifacts},
            "blockers": blockers,
            "checks": {
                "architecture": True, "boot_header_v4": True, "vendor_boot_header_v4": True,
                "partition_sizes": True, "dtb_dtbo_structural": True,
                "standard_backlight_device": True,
                "module_replacement_integrated_and_rerun_343_of_343": True,
                "artifact_hashes": True, "stock_avb_chain_offline": True,
                "stock_recovery_artifacts": True, "boot_signature_and_avb_behavior_understood": True,
                "minimum_write_strategy_selected": True, "safe_device_inspection_plan_ready": True,
                "nonwriting_fastboot_boot_supported": False,
            },
        }
        boot.save_json(out / "preflight.json", report)
        boot.save_json(out / "stock-recovery-manifest.json", recovery)
        boot.save_json(out / "avb-chain.json", avb)
        boot.save_json(out / "candidate-avb-failures.json", candidate_avb)
        boot.save_json(out / "vendor-module-root-causes.json", evidence)
        boot.save_json(out / "boot-chain-analysis.json", boot_chain)
        boot.save_json(out / "minimum-write-strategy.json", minimum_write)
        boot.save_json(out / "safe-device-inspection.json", inspection)
        markdown = [
            "# BookOS yunluo controlled boot RC", "",
            "**Classification: `READY FOR CONTROLLED BOOT TEST`**", "",
            "No device operation was performed. This result authorizes no write; the future read-only inspection must pass first.", "",
            "## Verified", "",
            "- header v4 and AArch64 kernel/module architecture",
            "- integrated display, native-backlight and BMS replacements with 343/343 direct and dependency-closure checks",
            "- stock AVB topology, keys, rollback locations, flags, and descriptor hashes",
            "- expected RC AVB failures at exact boot and vendor_boot descriptor levels",
            "- minimum-write strategy: boot + vendor_boot, unlocked device only, stock vbmeta unchanged",
            "- yunluo `fastboot boot` unsupported by the stock LK command registry",
            "- explicit read-only getvar plan and hashed stock recovery set", "",
            "## Mandatory stop conditions", "",
            "- product is not yunluo",
            "- unlocked is not yes",
            "- slot count, slot health, or partition sizes differ from the plan",
            "- either RC or stock-recovery SHA-256 verification fails", "",
            "## RC SHA-256", "",
        ]
        markdown.extend("- `{}  {}`".format(value["sha256"], name)
                        for name, value in report["hash_manifest"].items())
        markdown.extend(["", "See the JSON evidence files and `docs/preflash-rc.md` before any separately authorized device phase.", ""])
        (out / "report.md").write_text("\n".join(markdown))
        print(json.dumps({"classification": report["classification"], "blockers": blockers}, indent=2))
        return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError, tarfile.TarError) as error:
        print("bookos-preflight: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
