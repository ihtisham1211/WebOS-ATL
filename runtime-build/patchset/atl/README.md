# ATL runtime patches

These patches apply after the pinned upstream checkout and the Oracle patches. For source review,
use the assembled tree. Patch numbers specify application order.

| Files | Contents |
|---|---|
| 0001 | Changes to the 17 files needed before applying the upstream backports |
| 0101–0123 | Original upstream series, with attribution and messages intact |
| 0200–0270 | Build targets, resources, startup and NDK APIs |
| 0300–0390 | Native rendering, media, windows and JNI bindings |
| 0400–0420 | Play Services and framework compatibility |
| 0500–0530 | Directional focus, canvas backends, content providers and application runtime |
| 0600–0640 | Accessibility, input, surfaces, windows and views |
| 0700–0750 | Activities, jobs, packages, resources and content |
| 0800–0820 | Drawables, image decoding and rendering |
| 0900–0940 | Android media APIs |
| 1000–1130 | Widgets, text, WebView, networking, platform and device services |
| 1140 | Worker access to decoded bitmap pixels |
| 1150 | AudioTrack PCM drain and restart |
| 1160 | SurfaceView redraw on hardware video attach and detach |
| 1170 | Frame callback ordering for views with internal D-pad focus |
| 1180 | Software-decoded video, OpenGL and canvas frames of surfaces inside a RenderNode |
| 1190 | Aligned native window buffers in the format the app asked for |
| 1200 | Java heap without its spare copy on TVs that give a process 2 GB of addresses |
| 1210 | `pthread_exit` runs the cleanup handlers the thread registered |
| 1220 | Closed OpenGL surfaces are freed, no endless wait for a buffer, `eglTerminate` keeps GTK's display |
| 1230 | `AudioTrack` without a sound device: a write larger than the buffer returns |
| 1240 | A valid native window for an app's own `SurfaceTexture` |
| 1250 | The TV's decoder also for an app that draws the video itself with OpenGL |
| 1260 | `MediaCodec`: Dolby Vision video, profiles 5 and 8 through the TV's player, 7 as HDR10 (`ATL_HWDEC_DV=0` off) |
| 1270 | A hidden view asks for no frame: an animation that goes on in it no longer redraws the window |
| 1280 | A reused bitmap takes its new size: pictures from an image loader's pool fill their view |
| 1290 | `Bitmap`: pixels copied from and to a buffer (visualisers, emulators and filters showed no picture) |
| 1300 | Views embedded in Jetpack Compose are drawn into its render nodes, not only video views |
| 1310 | Layers of render nodes and views (`setLayerType`): fading edges and shimmer masks work on their own content |
| 1320 | The background colour of a view that draws itself lies below its drawing |
| 1330 | Text is drawn as it was measured, with the colours and sizes of its spans; `Paint` measures for real |
| 1340 | Bold and italic text: a `Typeface` has a weight and a slant, for paints, text views, Compose and spans |
| 1350 | The buffers of an EGL surface follow the size of its view, and video behind them stays in its place |
| 1360 | The window starts with the size of the display, so a dialog that opens before the first frame gets the whole screen |
| 1370 | An activity and a dialog of the same size draw into buffers of their own; one that leaves the screen passes its buffer on |
| 1440 | USB devices, audio devices, sensors and features are reported as they are |
| 1470 | Network: cable or Wi-Fi, and changes while an app runs |
| 1480 | Hardware that is not there says so; a 4K display mode where the app's settings allow 4K |
| 1540 | Standard widgets are focus targets; the focus is kept when its view goes away |
| 1550 | SeekBar and Spinner with the remote |
| 1560 | Apps can keep the screen on (`ATL_AWAKE`, answered by the launcher's helper) |
| 1580 | 60 fps video in ExoPlayer leaves time for the sound (apps that see an Android before 5) |
| 1590 | Music players: a crash and a leak in the sound decoders, no silent playback of prepared tracks |
| 1600 | More free Java heap on TVs with 2 GB or more: fewer collections |
| 1610 | The app's frames come from the window's frame clock; `ATL_FRAME_STATS=1` logs them once a second |
| 1620 | A layer recorded with Skia says that it is valid: Compose no longer records the whole screen for every frame |
| 1630 | Two frames a second behind the TV's screen saver or with the picture off (rooted TV, launcher's root helper) |
| 1640 | The focus inside a Compose view returns to where it was lost: song after song in a list with the remote |
| 1650 | Transforming a path no longer leaks memory; `transform(matrix, out)` writes `out` |
| 1660 | A view is drawn again when only the transparency, place or scale of one of its layers changed: Compose menus that fade in |
| 1670 | Paints and text layouts give their native memory back when nobody uses them any more |
| 1680 | `ATL_FRAME_STATS=1` also logs the drawing time and what held late frames up |
| 1690 | What an app draws with OpenGL into a view reaches the window without a copy; a `TextureView` out of sight ends its surface |
| 1700 | The app's own fonts, icon fonts among them; `Paint.getTextBounds()` is the drawn shape |
| 1710 | Layout events for `ImageView`, `TextView` and `ProgressBar`; several attach listeners; overlay parents; `Space`; `android:translationX/Y` |
| 1720 | An `ImageView` draws its image in the image's own size and the view's state; no GTK button behind an `ImageButton` |
| 1730 | `View` scale, rotation, pivot and matrix; a view's size and place are read from `View`, not from an app's fields of the same names |
| 1740 | `TextView` line limits and ellipsis; letter spacing, underline and strike-through in `Paint`, layouts, spans and `TextView` |
| 1750 | Views cut off at their outline (round corners) and clip bounds; drawables' outlines; shadows of `Paint` and `TextView` |
| 1760 | ImageView: tints, colour filters, scale types, `adjustViewBounds`; `new Matrix(src)` copies |
| 1770 | Methods that had no native (`tests/natives.py`): OpenGL ES 1 projection and buffers, skewed matrices, system keys, signals |
| 1780 | TextView: text appearance, current colour, line count, line spacing, `setMaxLines` over paragraphs; text of check boxes; `fillViewport` |
| 1790 | Progress bars and sliders: tints, colours of the app's drawable, `max` and `progress` from a layout |
| 1790 | A video goes on in software when the TV's player fails after the start |
| 1800 | Every weight of an app's own font (they were rounded to normal and bold); weight and slant of variable fonts |
| 1810 | `android.view.animation`: fades, moves, turns and stretches run (AOSP's classes), `loadAnimation`, `clearAnimation`, listeners |
| 1820 | The Java heap is collected when the app goes still after a burst; `ATL_HEAP_DUMP=<MB>:<file>` |
| 1830 | `Shader.setLocalMatrix` for gradients |
| 1840 | Bold and slanted text in an app's font that has no such face (fontconfig's synthetic rules; the Skia side is in atlroot.inc) |
| 1850 | The focus frame is drawn above a dialog |
| 1860 | Dialogs darken what is behind them as their theme and the app say (always 50 % before) |
| 1860 | More calls find an app's data directory |
| 1870 | Audio session ids, `AudioRouting`, `AudioTrack.Builder.setSessionId` |
| 1880 | Colours between two colours, and values past the end of an animation (overshoot) |
| 1890 | `AnimatedVectorDrawable`, `<animation-list>`, drawable levels (`LevelListDrawable`, `ClipDrawable`, `RotateDrawable`), path morphing |
| 1895 | `Window.takeSurface` and `addContentView` |
| 1900 | Hue, saturation and value of colours; `Canvas.skew`, `drawRGB`, `drawDoubleRoundRect`, `Paint.getFontSpacing`, `Bitmap.sameAs` |
| 1900 | The release of a held arrow, native key queues, key listeners of plain views |
| 1905 | A native activity keeps its picture when the app shows a view |
| 1910 | `postInvalidateDelayed`, `onVisibilityAggregated`, `onWindowVisibilityChanged`, `setImageURI`, volume steps and muting |
| 1910 | `PopupWindow.update`, popups outside the window, no background without a theme |
| 1915 | `AudioTrack`: the old stereo constant, channel and format getters |
| 1920 | `CookieManager` reads and clears the cookies of the TV's web engine, so sign-in pages give the app its session |
| 1920 | Shared storage under its fixed names (`/sdcard`, `/storage/emulated/0`, ...) |
| 1930 | With the TV's web engine, an app's own user agent reaches its pages, and a page's `alert`, `confirm` and `prompt` reach the app |
| 1930 | OpenGL frames stay on the graphics chip on webOS 3.4 with PowerVR: textures without mipmaps are complete |
| 1935 | `MediaCodec`: keep a 2 MiB input buffer when `max-input-size` is smaller |
| 1940 | With the TV's web engine, the app's own pages find its objects (`addJavascriptInterface`) from their first script on |
| 1950 | A `Spinner` can have a background: apps with AppCompat's closed at the start |
| 1960 | A job that waits for a change of content (a new photo) waits, instead of running again and again |
| 1965 | `AudioTrack` notices at once that the video helper is gone: the position no longer stands still |
| 1970 | Game controllers: buttons, sticks, triggers, rumble and focus moves, also in native activities (`tests/padtest`) |
| 1980 | USB devices and protected input nodes through the helper on a rooted TV (`tests/hwtest`); without root nothing changes |
| 1990 | `ANDROID_ID`: 16 hex digits per app and TV, the same at every start |
| 2000 | `AccountManager` keeps accounts, passwords, data and tokens over a restart (`tests/session`) |
| 2010 | A settings file is whole at every moment, also after a power cut |
| 2020 | With the TV's web engine, an app's own pages keep their address, and with it their `localStorage` |
| 2030 | With the TV's web engine, `CookieManager.setCookie` works, and the app's cookies without an expiry date stay |
| 2040 | With the TV's web engine, an app's scripts also run on pages that refuse `eval()` (Trusted Types, Content-Security-Policy) |
| 2050 | Rooted TV: Google's sign-in in the TV's own browser, its cookies in the app's web engine |
| 2060 | Cookies that LG's engine of webOS 11 encrypts: `getCookie` takes their values from the helper |
| 2070 | Sign-in in the TV's browser: the app's engine is closed meanwhile, the cookies come from the browser's log at once |

## Read or compare the source

Run these commands from the repository root, using an unused destination.

```sh
sh runtime-build/patch-tree.sh atl /tmp/atl-source
git -C /tmp/atl-source diff HEAD^ HEAD -- src/api-impl/android/atl/DpadFocus.java
```

Set `PATCH_SOURCE` to a local upstream Git checkout containing the pinned revision for offline use.
The script prints a Git tree ID covering file names, contents, executable bits and symlinks.
When reorganizing patches, run it on each revision and compare the two tree IDs.

The original 807 patches and the first consolidated series both yield
`b1053b07ea04d0ac60a54a6658370f3e76e0dc5b`. Later functional changes will change this ID.
For older reports that cite a historical patch number, search the Git history for its filename.
For example, `git log --all --name-status -- 'runtime-build/patchset/atl/zzz93627*'`
shows the earlier patch for application startup failures.
