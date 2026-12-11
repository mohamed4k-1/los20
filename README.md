# LineageOS 20.0 (Android 13) for Lenovo K6 / K6 Note (`karate` / `karatep`)

Bring-up manifest, helper scripts, and GitHub Actions CI workflows for **Lenovo K6 (`karate` / K33)** and **Lenovo K6 Note (`karatep` / K53)** targeting **LineageOS 20.0** (`msm8937`, Linux kernel **4.9.236**).

## Status

Active initial bring-up (`lineage-20` branches).

## Source Repositories (`local_manifests/k6.xml`)

| Path | Repository | Branch |
|---|---|---|
| `device/lenovo/karate-common` | `mohamed4k-1/android_device_lenovo_karate-common` | `lineage-20` |
| `device/lenovo/karatep` | `mohamed4k-1/android_device_lenovo_karatep` | `lineage-20` |
| `device/lenovo/karate` | `mohamed4k-1/android_device_lenovo_karate` | `lineage-20` |
| `kernel/lenovo/msm8937` | `mohamed4k-1/k6_4.9` | `lineage-20` |
| `vendor/lenovo` | `mohamed4k-1/proprietary_vendor_lenovo` | `lineage-20` |
| `hardware/mithorium/display/hal` | `Mi-Thorium/android_hardware_qcom_display_mithorium` | `mithorium/LA.UM.9.6.4.r2-04300-89xx.QSSI13r2.0` |
| `hardware/sony/timekeep` | `LineageOS/android_hardware_sony_timekeep` | `lineage-20` |

## Bring-Up Order (GitHub Actions)

1. `build-kernel.yml` (`karatep-perf_defconfig` / `karate-perf_defconfig`) — fast standalone kernel + BPF defconfig check.
2. `build-lineage-20.yml`:
   - `bootimage` -> kernel + ramdisk + `fstab.qcom`
   - `vendorimage` -> HALs, `checkvintf`, and Android 13 SELinux policy (`device/qcom/sepolicy-legacy-um`)
   - `systemimage` -> Android 13 system build & `LenovoDoze`
3. `package-twrp-zip.yml` — packages `boot.img`, `vendor.img[.gz]`, and `system.img[.gz]` into `lineageos-20.0-<device>.zip`.

## Private Signing (`SIGNING_KEYS_B64`)

Add your base64-encoded `vendor/lineage-priv/keys/` `.tar.gz` as repository secret `SIGNING_KEYS_B64` to sign CI builds with your private keys.
