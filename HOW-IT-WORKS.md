# How ATL WebOS works

ATL WebOS runs Android apps (APKs) on LG webOS TVs. There is no emulator: the app's own code runs on the TV's processor,
against a rewritten Android framework (Android Translation Layer, ATL). Everything is 32-bit ARM. Root is not needed.

## The parts

| Part | Where | Job |
|---|---|---|
| Manager | `manager/build/manager/nrmgr.py`, page in `assets/manager.js` | Web page (port 8792, PIN) to install, set up, move and remove apps, and make problem reports |
| Launcher | `manager/build/manager/assets/launcher.sh` | Starts one app and its helpers, records how it ended |
| Runtime | `runtime-build/` | Android's Java engine (ART), the framework in Java (`api-impl`) and C (`api-impl-jni`), GTK, FFmpeg, Skia |
| Window helper | `manager/xdgshim/proxy.c` | Sits between the app and the TV's Wayland compositor: remote keys, cursor, text entry, the hole video shows through |
| Video helper | `native/atlvdec/` | Feeds the TV's hardware player, keeps sound and picture together, keeps the screen saver off |
| Web helper | `native/atlcbe/` | Shows WebViews with the TV's own browser engine |
| Root helper | `native/atlvdec/rootd.c` | Rooted TVs only: devices and speed |
| Preload | `native/atlfix/` | Small fixes for the TV's C library and sound server |

## Installing an app

1. The manager takes an uploaded APK or a link. `bundleapk.py` merges split APKs.
2. `apkinfo.py` reads the package name, title, icon and whether it is a TV (Leanback) app.
3. `wrapper_ipk.py` makes a small webOS app around the APK: launcher, helper binaries, icon, `apk.conf`. LG's developer
   installer installs it, so each Android app has its own tile.
4. The app's code is compiled for the TV, on first start or ahead of it. `storage_files.py` can keep the APK and the
   compiled code on a USB stick.

Settings of one app are in its `run/settings.conf`, those of all apps in the manager's `run/general.conf`. Lines that
start with `ENV_` become environment variables of the app.

## Starting an app

webOS starts `bin/run`. That file is the video helper, because LG's player only shows a picture for the app's own
program; without arguments it hands over to the launcher, which then:

1. rotates the logs and reads the settings;
2. on a rooted TV, asks Homebrew Channel to start the root helper, and waits for it for up to 2 seconds;
3. starts the video helper, or only its screen saver part when hardware video is off;
4. starts the window helper and waits for its socket;
5. starts the runtime through `AppRun`, which tests the TV's graphics driver and picks GPU or CPU drawing;
6. waits. An app that fails within a minute on the GPU is started again on the CPU; two failures in a row turn the GPU
   off for that app until ATL WebOS or the TV's software changes.

## While it runs

**Drawing.** Android views and Compose draw through Skia, on the GPU when the driver allows it.

**Remote.** The TV sends keys to the window helper, which passes them on. `DpadFocus.java` decides what an arrow key
does: the focused widget first (lists, sliders, spinners, web pages), then the nearest focusable view in that direction.
OK clicks, BACK goes back.

**Controllers.** `AtlGamepads.java` finds controllers in `/sys/class/input`, reads `/dev/input/eventN` and makes Android
key and motion events. What an app does not use becomes arrows, OK and BACK.

**Video.** `MediaCodec` and `MediaPlayer` send compressed video to the video helper, which uses one of LG's two players:
Starfish (4K, HDR, Dolby Vision) or NDL. In Mode B, the default, the app's sound goes through the same player, so both
share one clock. In Mode A sound goes to PulseAudio beside the video. When a TV refuses a stream, the helper tries
without Dolby Vision or sound, then NDL, and the app can still decode in software.

**Web pages.** The web helper opens LG's Chromium in a window that joins the app's.

## Hardware

| Hardware | Without root | With root |
|---|---|---|
| Video decoder, HDR10, Dolby Vision | Yes | Yes |
| 4K decoding | Yes, setting per app (memory) | Same |
| GPU | Yes, where the TV's driver works | Yes; full speed requested |
| Processor | Yes | Yes; higher priority, full speed requested |
| Sound: PCM, AC-3, E-AC-3 | Yes | Yes |
| Microphone | Yes, setting per app | Same |
| Remote, keyboard, mouse | Yes | Yes |
| Game controllers, rumble | If the TV lets apps read them | Yes, through the root helper |
| USB drives | Files, through the TV | Same; raw access is refused on purpose |
| Other USB devices | Listed only | Yes, setting per app (`UsbManager`) |
| Webcams | No | USB access only; no Android camera API |
| Network state | Yes | Yes |
| Tuner, HDMI-CEC, Bluetooth API | No | Not built |
| Widevine DRM | No (needs Google's licence) | No |

### The root helper

Homebrew Channel leaves `/tmp/webosbrew_startup` when it starts as root. Only then does the launcher ask it to run
`bin/run --rootd`. The helper:

- opens game controllers and, if the app's **USB devices** setting is on, USB devices, and passes the open file to the
  app. Keyboards, drives, hubs and every other path are refused, and so is every other user;
- raises the app's priority and sets the processor's and GPU's governor to `performance`, and puts it back at the end;
- ends with the app. It installs nothing and changes no system file.

## Building

- `runtime-build/patchset/<project>/NNNN-name.patch` are the changes to each upstream project, applied in order.
  `sh runtime-build/patch-tree.sh atl DIR` makes the patched source to read or change.
- The workflow `atl-build32` builds the runtime in containers, `Build ATL WebOS` builds the helpers and the manager's
  package around it, `Publish update` releases it. `versions.env` and `pins.env` fix the versions used.

## Tests

| Tests | What they check |
|---|---|
| `manager/build/tests/` | The manager, launcher and window helper |
| `native/atlvdec/*test.py` | The video helper against simulated LG players; `rootdtest.py` the root helper |
| `runtime-build/tests/navtest`, `padtest`, `hwtest` | Remote, controllers and hardware reports with a real app on the runtime. `ROOTED=1` runs `padtest` through the root helper; `hwtest` always has it |

LG's simulator runs web apps only, so the runtime tests need a machine or container that runs 32-bit ARM. Emulated ones
(qemu-user) run stale code from ART's code cache; the scripts give it a cache that is never reused.

## When something goes wrong

Each app keeps its last three runs' logs in its `run/` folder: `nr.log` (launcher), `app.log`, `shim.log`, `vdec.log`,
`cbe/`. **Get report** on the manager's page collects them; see `REPORTING.md`.
