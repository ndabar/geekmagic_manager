
# GeekMagic Manager

**Home Assistant dashboards on your GeekMagic display — no flashing required.**

<img width="380" alt="GeekMagic display showing a Home Assistant dashboard" src="https://github.com/user-attachments/assets/ae68fc34-85c8-4bca-931a-8a5126bd3a94" />

</div>

Home Assistant renders each screen with Blitz (HTML/CSS) and pushes it over
Wi-Fi to the stock firmware. Compatible with the **SmallTV Ultra**,
**SmallTV-PRO** and **Smart Weather Clock**. Widgets, layouts and themes
based on geekmagic-hacs.

- Visual editor in the sidebar, with an exact preview of the display
- Views shared between displays and cycled automatically
- Brightness, sleep and current view as entities; `geekmagic.notify` for
  alerts and camera snapshots
- Firmware check/update and night mode from Home Assistant

Install through HACS as a custom repository.

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)

> **Status:** early version (0.2.1). Firmware upload is experimental and off by default.

## Device management

| Feature | Entity / action |
| --- | --- |
| Firmware version | `sensor` Firmware version (diagnostic), re-read every 10 minutes |
| Network address | `sensor` Network address (diagnostic) |
| Restart | `button` Reboot |
| Night mode | `switch` Night mode, `time` Night mode start / end, `number` Night brightness |
| Backup settings | `button` Backup settings, actions `geekmagic_manager.backup_settings` and `geekmagic_manager.restore_settings` |
| Diagnostics | Download diagnostics on the device page (identifying data removed) |
| Firmware upload (experimental) | action `geekmagic_manager.upload_firmware`, `switch` Firmware update armed |

**Night mode** dims the display between two times of day (it may cross midnight) and puts the previous brightness back afterwards. You choose the hours yourself with the *Night mode start* and *Night mode end* time entities and the brightness with *Night brightness*: nothing depends on daylight. A display you switched off with the Active switch is left alone.

**Backups** are JSON files in `<config>/geekmagic_manager_backups/`. A backup records what the display reports (`/app.json`, `/brt.json`, `/album.json` when available), the integration's options for that display (views, layout, ...) and the night mode settings. Wi-Fi credentials are never read or saved. Restore applies brightness, night mode and the integration's options. It uses the newest backup when you give no file, and saves a safety backup of the current state first.

```yaml
action: geekmagic_manager.backup_settings
data:
  device_id: <your display>
```

**Firmware version** is read from the display and refreshed on its own, so it changes after an update without reloading the integration.

### Firmware upload (experimental)

For SmallTV Ultra with stock firmware only. The upload route (`POST /update`) comes from a captured Ultra and has not been verified on every firmware, so treat it as a last-resort tool and keep the original firmware file.

1. Put the `.bin` in a folder Home Assistant may read (your config folder, or one listed in `allowlist_external_dirs`).
2. Enable the *Firmware update armed* entity of the display (it is disabled by default) and turn it on. It switches itself off after any attempt and after a restart.
3. Call `geekmagic_manager.upload_firmware` with the display and the file path. A settings backup is saved first, and the file must look like an ESP firmware image.

A wrong or interrupted firmware can leave a display unusable.

## Dashboards

Views, widgets, layouts, themes, the sidebar panel and the `geekmagic_manager.notify` action work as in any GeekMagic display integration: create views in the **GeekMagic Manager** panel, assign them to a display, and they rotate on the screen.

## Installation

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/ndabar/geekmagic_manager` as an **Integration**.
2. Install **GeekMagic Manager** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → GeekMagic Manager**, then enter the display's IP address.

If another GeekMagic integration is installed, remove it first: the integrations would otherwise compete for the same devices.

Because the domain is `geekmagic_manager`, entities and actions are new: update automations that used the old `geekmagic.*` actions.

## Supported firmware

Detected automatically: SmallTV Ultra stock firmware, SmallTV-Pro stock firmware, Ultra SD_PRO-style firmware and the legacy Smart Weather Clock firmware. Management features depend on what the firmware exposes; the Ultra stock firmware is the one tested here (`Ultra-V9.0.50`, `Ultra-V9.0.55`).

## Releases

Tag the commit with the manifest version (for example `v0.2.1`) and the release workflow publishes a GitHub release with the integration zipped. HACS offers tagged releases over the default branch.

## License

MIT. See [LICENSE](LICENSE).
