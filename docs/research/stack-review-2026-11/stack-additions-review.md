# Stack additions: a last check before approval (2026-11-29)

This checks and widens [shell.md](shell.md), [wallpaper.md](wallpaper.md) and [packaging.md](packaging.md)
(2026-11-22), for the six dependencies they propose adding to the locked stack. Release data comes from the
PyPI JSON API (`https://pypi.org/pypi/<name>/json`), stars, open issues and last push come from the GitHub API
(`https://api.github.com/repos/<owner>/<repo>`), and downloads for the last 30 days come from pypistats
(`https://pypistats.org/api/packages/<name>/recent`). All were read on 2026-11-29.

In the tables, "Rel. 2y" counts stable releases since 2024-11-29, "DL/mo" is downloads in the last 30 days,
and "Undeclared" means the package does not list Python 3.14. "Unverified" marks claims I could not confirm
from a primary source.

## Summary

| Addition | Proposed | Verdict | Deciding reason |
|---|---|---|---|
| Tray shell | PySide6-Essentials | Keep | Only maintained tray with 3.14 wheels on all three, no Linux libs |
| Windows wallpaper | comtypes | Keep | pywin32 lacks `IDesktopWallpaper`; comtypes is what projects use |
| macOS wallpaper | pyobjc | Keep, narrowed | Only `pyobjc-core` and `pyobjc-framework-Cocoa`, not `pyobjc` |
| Linux D-Bus | (not named) | jeepney + `gsettings` | Only maintained blocking API (ADR 0001); pure Python |
| Packaging | PyInstaller one-folder | Keep | Largest user base; Qt and onnxruntime hooks kept current |
| Windows installer | Inno Setup | Keep; Velopack later | Per-user, no admin, mature; Velopack for updates |

## What this changes in the earlier reports

- **Velopack is no longer "mostly dev builds".** Its Python package reached stable 1.0 in May 2026 (1.2.161 on
  2026-09-29), its docs mark Python "Ready" and its quick-start uses PyInstaller one-folder. It is now a real
  alternative to Inno Setup, and the obvious one once updates matter (section 6).
- **Inno Setup is at 7.1.1 (2026-10-28)**, a major version in 2026; its site asks commercial users to buy a
  licence. **WiX is at 7.0.1** and charges a maintenance fee on its binaries to users with revenue of
  US$10,000 or more. packaging.md had verified neither.
- **Nuitka changed its licence to AGPL-3.0 on 2026-01-28**, with a runtime exception. Its latest is 4.4
  (2026-11-26), not 4.3.
- **The Linux D-Bus library should not be dbus-fast**, the one wallpaper.md cited: it offers only asyncio and
  GLib buses, which clashes with ADR 0001. Writing the background keys needs no D-Bus library at all.
- **Two pieces ship no type information** (pyobjc and jeepney 0.9.0), so under pyright strict each wants a
  small typed wrapper module. PySide6 ships `.pyi` stubs, and comtypes 1.5.0 ships `py.typed`.
- **wallpapi has no licence file.** That is fine with PySide6 (LGPL) but would matter with PyQt6 (GPL).

## 1. Tray / desktop shell: PySide6-Essentials

**What it is.** PySide6 is the Qt Company's official Python binding for Qt, a C++ toolkit for desktop
programs. *Essentials* is the subset (core, GUI, widgets) without the web engine and add-ons. wallpapi would
use one class from it, `QSystemTrayIcon`: an icon by the clock with a menu.

**Facts.** 6.12.0 on 2026-10-08, with 6.11.3 on 2026-10-26 for the older branch. 18 stable releases in two
years, so about one every five or six weeks. Backed by the Qt Company. 5.5 million downloads a month. Requires
Python >=3.10,<3.16 and declares 3.14 and 3.15, through abi3 wheels for win_amd64, macOS universal2 and Linux
x86_64/aarch64. Licence `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`. Wheels are 82 MB (Windows) and
116 MB (macOS). Ships 26 `.pyi` stub files. Sources: https://pypi.org/project/PySide6-Essentials/, and the
GitHub mirror https://github.com/qtproject/pyside-pyside-setup, last push 2026-11-27.

On Linux, the Qt 6.12.1 docs say Qt uses the D-Bus StatusNotifierItem spec. They also say that "since GNOME
Shell version 3.26, not all activation reasons are supported" without extensions, and that the icon appears
by itself if a tray arrives later (https://doc.qt.io/qt-6/qsystemtrayicon.html, read 2026-11-29).

| Option | Latest | Rel. 2y | Py 3.14 | Licence | DL/mo | Blocker |
|---|---|---|---|---|---|---|
| PyQt6 | 6.12.1, 2026-11-14 | 10 | abi3 | GPL-3.0 or paid | 1.7M | wallpapi must ship as GPLv3 |
| pystray | 0.19.5, 2023-09-17 | 0 | Undeclared | LGPL-3.0 | 1.3M | Stale; Linux needs PyGObject |
| wxPython | 4.3.2, 2026-10-13 | 6 | Win, mac | LGPL + exception | 158k | No Linux wheels on PyPI |
| rumps | 0.4.0, 2022-10-15 | 0 | Unknown | BSD | 41k | macOS only; no release in 4 years |
| Toga | 0.5.7, 2026-10-01 | 9 | Declared | BSD-3 | 4k | GTK tray needs libxapp, PyGObject |
| Per OS, by hand | n/a | n/a | stdlib | n/a | n/a | Linux: SNI and dbusmenu by hand |
| No tray | n/a | n/a | n/a | n/a | n/a | Nothing visible shows it running |

- **PyQt6**: Riverbank Computing's rival Qt binding. Its Qt libraries come in the separate `PyQt6-Qt6`
  wheel, 78 MB on Windows.
- **pystray**: a small tray-only library. 575 stars, 44 open issues, last push 2025-03-27
  (https://github.com/moses-palmer/pystray).
- **wxPython**: the binding for wxWidgets, which draws with each OS's own widgets. 4.3.2 has wheels for
  Windows and macOS only.
- **rumps**: a macOS menu-bar library. 3.3k stars, last push 2026-02-27.
- **Toga**: BeeWare's native widget toolkit, 5.4k stars. Its docs say the GTK status icon needs the libxapp
  system packages and GObject bindings, and Toga issue #3001 reports a crash under Flatpak. This comes from a
  search summary, because the page redirected
  (https://toga.beeware.org/en/stable/reference/api/application/status-icons/).
- **Per OS, by hand**: `Shell_NotifyIcon` through ctypes on Windows, `NSStatusItem` through pyobjc on macOS,
  and a StatusNotifierItem over D-Bus on Linux.
- **No tray**: the UI only in the browser, with a windowless launcher; launching again just reopens the tab.

**Verdict: keep PySide6-Essentials.** It is the only option that is actively released, has 3.14 wheels on all
three platforms, reaches the Linux tray without system packages, and is LGPL rather than GPL. It costs about
80 MB of wheel per platform (frozen size not measured).

**Worth weighing.** The web UI must hold every control anyway, because stock Fedora shows no tray. A first
release with no tray would therefore need no Qt: a windowless launcher, and a second launch that only opens
the browser tab. Qt could then arrive later as a tray adapter. The hand-rolled per-OS tray would save the
80 MB, and pyobjc comes in anyway on macOS. On Linux, though, it means implementing StatusNotifierItem and the
dbusmenu protocol yourself (my estimate, not measured).

**Only a real machine can show** whether the menu-bar icon survives macOS 26/27 under a PyInstaller
bootloader (shell.md cites FB21015611), and where Windows 11 hides the icon on first run.

## 2. Windows wallpaper calls: comtypes

**What it is.** comtypes is a pure-Python library for calling COM interfaces, Windows' object-based system
API, by declaring them in Python. wallpapi needs one interface: `IDesktopWallpaper`, which sets an image per
monitor (Windows 8 and later).

**Facts.** 1.5.0 on 2026-11-09. 10 releases in two years. Lives in the `enthought` GitHub organisation,
maintained by volunteers (who exactly is unverified). 2.6 million downloads a month, 350 stars, 93 open
issues, last push 2026-11-28. Pure Python (`py3-none-any`, `>=3.9`). It declares no 3.14 classifier, so 3.14
support is inferred, not verified. MIT. The 1.5.0 wheel ships `py.typed` and `hints.pyi`. Sources:
https://pypi.org/project/comtypes/ and https://github.com/enthought/comtypes.

**Evidence for the choice.** A GitHub code search of the pywin32 repository finds no `IDesktopWallpaper`,
only `IActiveDesktop`, which sets one image for all monitors (search run 2026-11-29). The Python projects that
use `IDesktopWallpaper` and that I sampled (yasb, apod-wallpaper, todo-wallpaper, WallNote) all declare it
through comtypes.

| Option | Latest | Rel. 2y | Py 3.14 | Licence | DL/mo | Blocker |
|---|---|---|---|---|---|---|
| pywin32 | 312, 2026-06-04 | 4 | cp314 | PSF | 19.3M | No `IDesktopWallpaper` wrapper |
| Plain ctypes | stdlib | n/a | Yes | PSF | n/a | Vtable, refcounts, HRESULTs by hand |
| PowerShell | Built in | n/a | n/a | n/a | n/a | Process and C# compile per apply |
| `SystemParametersInfo` | Win32 | n/a | n/a | n/a | n/a | Per monitor only by stitching |

- **pywin32**: Mark Hammond's large Win32 binding, 5.6k stars.
- **Plain ctypes**: Python's standard-library foreign-function module, used to call the COM vtable directly.
- **PowerShell**: a script that compiles a little C# with `Add-Type` to reach the interface. Its per-call cost
  is unverified.
- **`SystemParametersInfo`**: one Win32 call that sets a single image for all monitors. Per monitor only with
  a stitched image and the "span" style.

**Verdict: keep comtypes.** pywin32 cannot reach the interface, and the community has settled on comtypes for
it. Plain ctypes, and `SystemParametersInfo` with a stitched, spanned image, are fallbacks with no dependency
if comtypes ever goes stale. **Real machine:** virtual desktops, per-monitor DPI (wallpaper.md risks 1 and 2).

## 3. macOS wallpaper calls: pyobjc

**What it is.** PyObjC is the bridge that lets Python call Apple's Objective-C frameworks. wallpapi needs one
AppKit call, `NSWorkspace.setDesktopImageURL_forScreen_options_error_`, plus `NSScreen` to list screens.

**Facts.** 13.1 on 2026-11-24. 10 releases in two years, each tracking a macOS SDK. Repository
https://github.com/ronaldoussoren/pyobjc (834 stars, 91 open issues, last push 2026-11-25). Ronald Oussoren
has maintained it for many years, effectively alone (how many others commit is unverified), so the bus factor
is one. `pyobjc-core` has 1.9 million downloads a month. Declares 3.14 and 3.15, with cp314 universal2 wheels.
MIT. Neither `pyobjc-core` nor `pyobjc-framework-Cocoa` ships `.pyi` files or `py.typed`, so pyright strict
wants a small typed wrapper. Sources: https://pypi.org/project/pyobjc-framework-Cocoa/ and
https://pypi.org/project/pyobjc/. Depend on `pyobjc-core` and `pyobjc-framework-Cocoa` only: the `pyobjc` meta
package pulls in every framework.

| Option | Latest | Rel. 2y | Py 3.14 | Licence | DL/mo | Blocker |
|---|---|---|---|---|---|---|
| osascript | Built in | n/a | n/a | n/a | n/a | Automation consent dialog |
| ctypes into libobjc | stdlib | n/a | Yes | PSF | n/a | Re-implements PyObjC by hand |

- **osascript**: runs AppleScript, which can set each desktop's picture through System Events. Apple's Mac
  User Guide says an app that controls another app needs the user to click Allow, and the user can turn it
  off under Privacy & Security > Automation (https://support.apple.com/guide/mac-help/mchl108e1718/mac, read
  2026-11-29). That is a confusing prompt for a non-technical user. Whether AppleScript's desktop order
  matches `NSScreen` is unverified.
- **ctypes into libobjc**: calling `objc_msgSend` directly. It is fragile across calling conventions
  (unverified).

**Verdict: keep pyobjc, limited to Core and Cocoa.** It is the direct, documented route, with no consent
prompt, and it is current within days of each macOS release. The main-thread rule (wallpaper.md) is met by
posting the call to Qt's main thread. **Real machine:** Spaces and macOS 27.

## 4. Linux: talking to Mutter over D-Bus

**What it is.** D-Bus is the Linux desktop's message bus between programs. Mutter, GNOME's compositor,
publishes the monitor layout on it (`org.gnome.Mutter.DisplayConfig.GetCurrentState`). wallpapi has two jobs.
It reads that layout over D-Bus. It also writes the background keys, which are GSettings (stored in dconf),
not a D-Bus API you call directly.

| Option | Latest | Rel. 2y | Py 3.14 | Licence | DL/mo | Blocker |
|---|---|---|---|---|---|---|
| **jeepney** | 0.9.0, 2025-02-27 | 1 | Pure Python | MIT | 150M | 0.9.0 ships no types |
| dbus-fast | 5.2.0, 2026-10-02 | 98 | cp314 | MIT | 2.6M | asyncio or GLib bus only |
| dbus-next | 0.2.3, 2021-07-25 | 0 | Undeclared | MIT | 451k | Dead; last push 2024-06 |
| sdbus | 0.14.3, 2026-08-20 | 5 | abi3 | LGPL-2.1+ | 175k | Compiled; more than needed |
| pydbus | 0.6.0, 2016-12-18 | 0 | Undeclared | LGPL-2.1+ | 34k | Dead; needs PyGObject |
| PyGObject | 3.58.1, 2026-10-09 | Not counted | sdist only | LGPL-2.1 | n/c | No wheels; needs system libs |
| `gdbus` CLI | System | n/a | n/a | LGPL | n/a | Prints GVariant text: fragile |
| **`gsettings` CLI** | System | n/a | n/a | LGPL | n/a | None: the right tool for writes |

- **jeepney**: a pure-Python D-Bus library by Thomas Kluyver. Its GitLab shows commits to 2026-09-25 (typing
  fixes, not yet released) and 12 open issues (https://gitlab.com/takluyver/jeepney). It offers blocking,
  threading, asyncio and trio integrations (https://jeepney.readthedocs.io/en/latest/integrate.html). Its
  downloads come largely through `keyring`.
- **dbus-fast**: a Cython-accelerated D-Bus library from the Bluetooth-Devices group around Home Assistant.
  Its docs list only `aio.MessageBus` and `glib.MessageBus` (https://dbus-fast.readthedocs.io/en/latest/).
- **dbus-next**: dbus-fast's asyncio parent, now dead.
- **sdbus**: a binding to systemd's sd-bus. Its README says libsystemd is statically linked into its wheels.
- **pydbus**: an old GLib-based library, dead since 2016.
- **PyGObject**: GNOME's own Python bindings (Gio has D-Bus and GSettings). "n/c" means not checked.
- **`gdbus` and `gsettings`**: GLib's command-line tools. Both ship in Debian's `libglib2.0-bin`
  (https://packages.debian.org/sid/amd64/libglib2.0-bin/filelist); on Fedora this is unverified.

**Verdict: jeepney's blocking API for `GetCurrentState`, and `subprocess` running `gsettings set` for
`picture-uri`, `picture-uri-dark` and `picture-options`.** jeepney is synchronous like the rest of wallpapi
(ADR 0001), pure Python, so it freezes trivially, and is a dependency of `keyring`, so it is not going away.
`gsettings` is always present where GNOME is. Wrap jeepney in a small typed module.

**Possible alternative, to check on a real machine:** if PySide6 is in, `QGuiApplication.screens()` already
gives each screen's name, geometry and scale with no D-Bus library. Whether its Wayland geometry matches
Mutter's layout-mode closely enough to stitch a spanned image is unverified.

## 5. Packaging: PyInstaller (one-folder)

**What it is.** PyInstaller collects a Python program, the interpreter and its libraries into a folder with a
small launcher executable, so the user needs no Python. One-folder mode leaves the files unpacked, rather
than unpacking them on every launch.

**Facts.** 6.22.3 on 2026-09-12. 16 releases in two years, roughly monthly. A volunteer team (the
`pyinstaller` organisation). 11.1 million downloads a month, 13.2k stars, 119 open issues, last push
2026-11-29. Python 3.14 since 6.15 and 3.15 since 6.21, both declared. GPLv2+ with an exception that lets the
bundled program carry any licence. The hooks package `pyinstaller-hooks-contrib` 2026.10 (2026-11-10) ships
monthly and has `hook-onnxruntime.py`. Sources: https://pypi.org/project/pyinstaller/ and
https://pyinstaller.org/en/stable/CHANGES.html.

On antivirus, PyInstaller's own issue template says heuristic antivirus engines "respond by blocking anything
PyInstaller", and that reports belong with the vendor, such as Microsoft's submission portal
(https://github.com/pyinstaller/pyinstaller/blob/develop/.github/ISSUE_TEMPLATE/antivirus.md).

| Option | Latest | Rel. 2y | Py 3.14 | Licence | DL/mo | Blocker |
|---|---|---|---|---|---|---|
| Nuitka | 4.4, 2026-11-26 | 62 | Declared | AGPL-3.0 + exception | 859k | Slow C builds |
| Briefcase | 0.4.7, 2026-10-27 | 14 | Declared | BSD-3 | 39k | Its own project layout |
| PyApp | 0.31.0, 2026-10-27 | 7 | 3.7 to 3.15 | MIT or Apache-2.0 | n/a | Network at first run; no `.app` |
| cx_Freeze | 8.7.4, 2026-10-27 | 24 | Declared | PSF-2.0 | 125k | onnxruntime untested |
| py2app | 0.28.10, 2026-02-13 | 2 | Undeclared | MIT or PSF | 27k | macOS only; 226 open issues |
| PyOxidizer | 0.24.0, 2022-12-30 | 0 | No | MPL-2.0 | n/a | Abandoned; last push 2024-12-24 |
| uv bundle | n/a | n/a | n/a | n/a | n/a | Does not exist (uv #5802 open) |

- **Nuitka**: compiles Python to C, then to a native binary. 15.3k stars. Its `LICENSE.txt` became AGPLv3 in
  the commit "Project: Changed license to AGPLv3" (2026-01-28), and its manual adds "the runtime exception
  granted in LICENSE-RUNTIME.txt" (https://pypi.org/project/Nuitka/). I did not read that exception file.
- **Briefcase**: BeeWare's tool that installs ordinary wheels into a native app and builds installers (MSI,
  DMG, deb/rpm). 3.4k stars. 0.4.5 added uv and 0.4.2 Windows ARM64
  (https://briefcase.beeware.org/en/stable/about/releases/).
- **PyApp**: a Rust launcher that installs Python and the wallpapi wheel on first run. 2.0k stars, one
  maintainer, Ofek Lev (https://github.com/ofek/pyapp/releases).
- **cx_Freeze**: a freezer like PyInstaller, with a smaller community (1.6k stars).
- **py2app**: a macOS-only freezer.
- **PyOxidizer**: embedded Python in a Rust binary; abandoned.
- **uv bundle**: no such command exists.

Antivirus issues opened since 2025, by GitHub search: PyInstaller 11 (its template closes them), Velopack 7,
Nuitka 4, Briefcase 1, cx_Freeze 0. Those counts reflect user numbers as much as detection rates.

**Verdict: keep PyInstaller one-folder.** It has the largest user base, current hooks for both Qt and
onnxruntime, a licence exception that leaves wallpapi's licence free, and Velopack's Python path is built on
it. Briefcase stays the runner-up if you want its installers instead of writing your own wrappers. Antivirus
false positives hit every freezer, and nothing I found measures one against another. **Real machine:** a clean
Windows 11 with Defender and Smart App Control on, before anything else ships.

## 6. Windows installer: Inno Setup

**What it is.** Inno Setup is a free, script-driven tool that builds one `Setup.exe`. The installer copies the
program folder, adds Start-menu entries and registers an uninstaller, and can install per user without admin
rights.

**Facts.** 7.1.1 on 2026-10-28, with 6.7.4 the same day for the 6.x line. A 7.2.0.0 pre-release came out
2026-11-23. Version 7.0.0 (2026-05-18) added a 64-bit edition and removed a few scripting functions. Eight
releases between May and October 2026. Jordan Russell's project (https://github.com/jrsoftware/issrc, 5.8k
stars, 30 open issues, last push 2026-11-26). The licence permits use "for any purpose, including commercial
applications" (https://jrsoftware.org/files/is/license.txt). The site adds that "all commercial users of Inno
Setup are requested to purchase a commercial license" (https://jrsoftware.org/isinfo.php). Both were read
2026-11-29, as was https://jrsoftware.org/files/is7-whatsnew.htm.

| Option | Latest | Licence | Blocker |
|---|---|---|---|
| NSIS | 3.13, 2026-09-27 | zlib (unverified) | Older scripting language; no gain over Inno Setup |
| WiX | 7.0.1, 2026-10-26 | Source OSI; fee on binaries | Fee at US$10k revenue; MSI authoring is complex |
| MSIX | n/a | n/a | Unsigned installs need PowerShell, usually as admin |
| Velopack | 1.2.161, 2026-09-29 | MIT | Python support six months old |
| A zip | n/a | n/a | No Start-menu entry, no uninstall |

- **NSIS**: Nullsoft's script-driven installer builder (https://nsis.sourceforge.io/Download; that page's
  history says 2020, so the date is unverified). 903 stars on the GitHub mirror.
- **WiX**: an XML toolset that builds MSI files, used by Briefcase. v6.0 came out 2025-04 and v7.0 2026-04
  (https://github.com/wixtoolset/wix/releases). Its `OSMFEULA.txt` says the fee "applies only to Users that
  use the Software as part of revenue-generating activities" with revenue of US$10,000 or more, and compiling
  from source is exempt.
- **MSIX**: Microsoft's modern app package. Unsigned packages need `Add-AppxPackage -AllowUnsigned`, usually
  as administrator, and Microsoft says "don't use this feature to distribute your app widely"
  (https://learn.microsoft.com/en-us/windows/msix/package/unsigned-package, updated 2026-04-15).
- **Velopack**: a Rust installer and auto-update framework, 2.5k stars, 28k downloads a month. Its
  `Setup.exe` installs to `%LocalAppData%\{packId}` with Start-menu and desktop shortcuts
  (https://docs.velopack.io/packaging/installer). The same `vpk pack` also makes a macOS `.pkg`, a
  self-updating Linux AppImage and delta updates (https://docs.velopack.io/packaging/overview). The Python
  quick-start uses `pyinstaller --onedir` and needs the .NET `vpk` tool at build time
  (https://docs.velopack.io/getting-started/python). Its docs warn that "if you do not code-sign, your
  application may fail to run". Two open issues, opened 2026-10-28 and 2026-11-27, report the Windows update
  step running slowly or failing under Defender (https://github.com/velopack/velopack/issues).
- **A zip**: the one-folder build, zipped.

**Verdict: keep Inno Setup for the first release.** It is mature, installs per user without admin rights, and
is free for a non-commercial program. Revisit **Velopack** when in-place updates matter. It would replace Inno
Setup and the macOS and Linux wrappers with one tool, but its Python support is six months old, its updates
have open Defender issues, and how it behaves unsigned needs a real machine.

## Weak spots

- **Python 3.14 is inferred, not declared**, for comtypes, jeepney and pystray. All three are pure Python;
  none was run on 3.14 here.
- **Frozen sizes are not measured.** The 80 MB for Qt is a wheel size; a PyInstaller spike that excludes
  unused Qt plugins is the only real number.
- **Antivirus rates are not comparable.** The issue counts above reflect user numbers as well as detection
  rates. No source measures freezers against one another.
- **Maintainers are partly unverified:** who maintains comtypes, how many people commit to PyObjC, and who
  else works on Inno Setup.
- **Toga's status-icon page redirected.** Its libxapp requirement comes from a search summary of its docs,
  not a page I read in full.
- **Nuitka's runtime exception was not read**, so whether compiled programs escape the AGPL is unverified.
- **NSIS's release date** comes from a download page whose history says 2020. WiX's MSI per-user
  awkwardness is from general knowledge.
- **osascript's screen mapping, QScreen geometry on Wayland, and Velopack's unsigned behaviour** on Windows
  and macOS all need a real machine.
- **Fedora's `gsettings` package** is assumed to be glib2's, like Debian's `libglib2.0-bin`; not checked.
