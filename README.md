
# GeekMagic Manager

**Home Assistant dashboards on your GeekMagic display — no flashing required.**

<img width="380" alt="GeekMagic display showing a Home Assistant dashboard" src="https://github.com/user-attachments/assets/ae68fc34-85c8-4bca-931a-8a5126bd3a94" />

Home Assistant renders each screen with Blitz (HTML/CSS) and pushes it over
Wi-Fi to the stock firmware. Compatible with the **SmallTV Ultra**,
**SmallTV-PRO** and **Smart Weather Clock**. Widgets, layouts and themes
based on geekmagic-hacs.

- Visual editor in the sidebar, with an exact preview of the display
- Views shared between displays and cycled automatically
- Brightness, sleep and current view as entities; `geekmagic_manager.notify` for
  alerts and camera snapshots
- Device management: firmware version, restart, backups, night mode with a pinned view,
  and an experimental firmware upload

Install through HACS as a custom repository.

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)

> **Status:** early version (0.2.4). Firmware upload is experimental and off by default.

## Device management

| Feature | Entity / action |
| --- | --- |
| Firmware version | `sensor` Firmware version (diagnostic), re-read every 10 minutes |
| Network address | `sensor` Network address (diagnostic) |
| Restart | `button` Reboot |
| Night mode | `switch` Night mode, `time` Night mode start / end, `number` Night brightness, `select` Night view |
| Backup of the GeekMagic Manager setup (not firmware) | `button` Backup GeekMagic Manager setup, `sensor` Last setup backup, actions `geekmagic_manager.backup_settings` and `geekmagic_manager.restore_settings` |
| Diagnostics | Download diagnostics on the device page (identifying data removed) |
| Import views | action `geekmagic_manager.import_views` (copies the views of another GeekMagic integration) |
| Official firmware update page | `button` Show official firmware update page (link to `http://<display IP>/update`) |
| Firmware upload from Home Assistant (**experimental**) | action `geekmagic_manager.upload_firmware`, `switch` Experimental firmware update armed |

**Night mode** dims the display between two times of day (it may cross midnight) and puts the previous brightness back afterwards. You choose the hours yourself with the *Night mode start* and *Night mode end* time entities and the brightness with *Night brightness*: nothing depends on daylight. With *Night view* you pick one of the display's views to stay on screen, not rotating, for as long as night mode is on; "Keep rotating" (the default) leaves View Cycling as it is. When night ends, cycling resumes and the display goes back to the view it was showing. Nothing is written to the display's options, so the View Cycling switch and its interval are untouched. A display you switched off with the Active switch is left alone.

**Backups** are of the **GeekMagic Manager setup**, not of the display's firmware: nothing is read from or written to the display's flash, and a backup cannot bring back an older firmware. After pressing *Backup GeekMagic Manager setup* a notification names the file, and the *Last setup backup* sensor shows when it was made. Backups are JSON files in `<config>/geekmagic_manager_backups/` (visible with the File editor or Samba add-ons). A backup records what the display reports (`/app.json`, `/brt.json`, `/album.json` when available), the integration's options for that display (views, layout, ...) and the night mode settings. Wi-Fi credentials are never read or saved. Restore applies brightness, night mode and the integration's options. It uses the newest backup when you give no file, and saves a safety backup of the current state first.

```yaml
action: geekmagic_manager.backup_settings
data:
  device_id: <your display>
```

**Firmware version** is read from the display and refreshed on its own, so it changes after an update without reloading the integration.

### Updating the firmware: use the official page

The safest way to update a display is its own firmware page, which comes from the manufacturer's firmware. Press *Show official firmware update page* (or open `http://<display IP>/update` yourself): Home Assistant posts a notification with the link, and the device page also has a **Visit** link to the display's web page. This integration does not touch the firmware in that case, and the *Network address* sensor lists both links as attributes. After the update, the *Firmware version* sensor picks up the new version by itself.

### Firmware upload from Home Assistant (EXPERIMENTAL)

> **Experimental.** This feature has not been verified on real firmware yet. Use it only if you are ready to recover the display yourself.

For SmallTV Ultra with stock firmware only. The upload route (`POST /update`) comes from a captured Ultra and has not been verified on every firmware, so treat it as a last-resort tool and keep the original firmware file.

1. Put the `.bin` in a folder Home Assistant may read (your config folder, or one listed in `allowlist_external_dirs`).
2. Enable the *Experimental firmware update armed* entity of the display (it is disabled by default) and turn it on. It switches itself off after any attempt and after a restart.
3. Call `geekmagic_manager.upload_firmware` with the display, the file path and *I understand this is experimental* switched on. A setup backup is saved first (it does not restore firmware), and the file must look like an ESP firmware image.

A wrong or interrupted firmware can leave a display unusable.

## Dashboards

Views, widgets, layouts, themes, the sidebar panel and the `geekmagic_manager.notify` action work as in any GeekMagic display integration: create views in the **GeekMagic Manager** panel, assign them to a display, and they rotate on the screen.

## Your own views and templates

Everything is made inside this integration, so none of it depends on another GeekMagic integration:

1. Open **GeekMagic Manager** in the sidebar and create a view: choose a layout and a theme, then fill each cell with a widget.
2. For a design of your own, set the cell's widget type to **HTML** and write the **HTML Template**: HTML and CSS with Jinja, with your entities available as `states('sensor.x')`, `state_attr(...)` and `is_state(...)`. A minimal one:

   ```html
   <style>
   .box { height: 100%; display: flex; flex-direction: column;
          align-items: center; justify-content: center; }
   .value { font-size: 64px; font-weight: 700; color: var(--primary); }
   .label { color: var(--text-secondary); }
   </style>
   <div class="box">
     <div class="label">Living room</div>
     <div class="value">{{ states('sensor.living_room_temperature') }}°</div>
   </div>
   ```

3. Any widget's **Label** (and the Text widget) also takes a Home Assistant template, for example `{{ states('sensor.x') | float | round(1) }} W`.
4. Assign the views to a display in the panel; they rotate on its screen. Use *Duplicate* on a view to start a new one from it.

The reference is in [docs/html-widget.md](docs/html-widget.md) (many ready-to-copy examples: dials, rings, charts, weather cards, animations) and [docs/widgets.md](docs/widgets.md).

### Bringing the views you made elsewhere

If you made views with another GeekMagic integration, copy them here without touching the other one. In **Developer tools → Actions** run **Import views** (`geekmagic_manager.import_views`) and press *Perform action*. It works from the phone app too. It copies the views with their ids, skips any that already exist here, and tells you the result in a notification. A display that has the same address as one of the other integration's displays and no views yet also gets the same views (and their rotation interval). Set `copy_assignments: false` to copy only the views. Afterwards you can remove the other integration.

## Installation

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/ndabar/geekmagic_manager` as an **Integration**.
2. Install **GeekMagic Manager** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → GeekMagic Manager**, then enter the display's IP address.

If another GeekMagic integration is installed, remove it first: the integrations would otherwise compete for the same devices.

Because the domain is `geekmagic_manager`, entities and actions are new: update automations that used the old `geekmagic.*` actions.

## Supported firmware

Detected automatically: SmallTV Ultra stock firmware, SmallTV-Pro stock firmware, Ultra SD_PRO-style firmware and the legacy Smart Weather Clock firmware. Management features depend on what the firmware exposes; the Ultra stock firmware is the one tested here (`Ultra-V9.0.50`, `Ultra-V9.0.55`).

## Releases

Tag the commit with the manifest version (for example `v0.2.4`) and the release workflow publishes a GitHub release with the integration zipped. HACS offers tagged releases over the default branch.

## License

MIT. See [LICENSE](LICENSE).
