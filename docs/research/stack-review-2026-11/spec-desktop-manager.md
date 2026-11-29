# Spec: wallpapi as a desktop wallpaper manager

Drafted 2026-11-29 by `spec-desktop` from the grilling (`grilling.md`, rounds 1 to 5) and the research beside
it. Words in bold are `CONTEXT.md`'s, or new ones listed under Further Notes. Published as the epic
`wallpapi-vjs` on 2026-11-29, before the review by `solo-wallpapi`; the review's changes go to both.

## Problem Statement

wallpapi learns what I like and downloads my **Favourites** into the **Library**, but it stops there: Windows'
own slideshow does the rotating, so it shuffles blindly, puts the same picture on every monitor, crops a
portrait monitor's wallpaper from a landscape image, and knows nothing of which pictures belong together.
The **Pool** only admits one set of ratios at one minimum resolution, so a portrait monitor has nothing made
for it at all.

And wallpapi is a developer's tool. It is started from a terminal with `uv`, serves a page on localhost, and
nothing shows it is running. I want to share it with a colleague, a partner and a friend on a Mac, none of
whom will install Python or open a terminal.

## Solution

wallpapi becomes a desktop program you install like any other. It sits in the tray (Windows first, macOS
second), serves the same web UI in your browser, and takes over the wallpaper itself: each **Display** gets
its own picture, from your **Favourites**, prepared at that Display's exact pixels and shape.

Each Display has a **mode**: **static** (one Favourite you pick), **random**, **date added** or **journey**,
a path through your Library that keeps similar pictures together, like a DJ blending songs that fit. Every
rotating mode walks a **ring** of the Display's matching Favourites, so nothing gets stuck in a subset or
bounces back and forth. Displays can be linked (one set of settings for all) or set separately.

Learning is unchanged, except that the **Filters** become a list of **Shapes**, so portrait wallpapers enter
the one Pool beside landscape ones, and wallpapi offers to add a Shape for each Display it finds. Stopping
wallpapi leaves the last wallpapers in place.

## User Stories

Getting it and running it

1. As a non-technical user on Windows, I want to download an installer and run it, so that I can use
   wallpapi without Python, `uv` or a terminal.
2. As a non-technical user, I want the installer to work without administrator rights, so that I can
   install it on a work machine.
3. As a non-technical user, I want to be told plainly that Windows may warn about an unsigned program and
   how to get past the warning, so that I am not frightened off.
4. As a user, I want a wallpapi icon in the tray while it runs, so that I can see it is running.
5. As a user, I want the tray menu to offer Open wallpapi, Next, Pause/Resume and Quit, so that the common
   actions are one click away.
6. As a user, I want Quit to leave my current wallpapers in place, so that stopping wallpapi never leaves a
   blank desktop.
7. As a user whose desktop has no tray, I want a setting that opens wallpapi in my browser on launch, on by
   default where no tray is found, so that I can still reach it.
8. As a user, I want every control to be in the web UI, so that nothing depends on the tray existing.
9. As a user on a Mac with Apple Silicon, I want a macOS build after the Windows one, so that I can use
   wallpapi too.
10. As a user, I want to update by downloading the new installer, so that updating needs nothing new.
11. As a user, I want my own Evidence log, Favourites and taste on my own machine, so that what I like is
    never mixed with anyone else's.
12. As a user without a Wallhaven API key, I want wallpapi to work, SFW only, so that I need no account.

Displays

13. As a user with several monitors, I want each Display to show its own wallpaper, so that my desktop
    isn't one picture repeated.
14. As a user with a portrait monitor, I want it to get portrait wallpapers, so that nothing is cropped from
    a landscape image.
15. As a user with monitors of different sizes, I want each image prepared at its Display's exact pixels,
    so that it looks right on every one.
16. As a user, I want to see a map of my Displays with what each shows and what comes next, so that I know
    what wallpapi is doing.
17. As a laptop user who docks, I want a Display that comes back to get its old settings back, so that I set
    each monitor up once.
18. As a user, I want a Display seen for the first time to take the linked settings, so that a new monitor
    just works.
19. As a user, I want a detached Display to be ignored, so that wallpapi never sets a wallpaper on a monitor
    that isn't there.

Modes and the ring

20. As a user, I want to pick a mode per Display (static, random, date added or journey), so that each
    monitor rotates the way I like.
21. As a user, I want static mode to show one Favourite I choose, so that a monitor can keep a picture I
    love.
22. As a user, I want journey mode to move between similar pictures, so that each change flows from the
    last.
23. As a user, I want date added mode to go through my Favourites in the order I added them, wrapping round
    to the oldest, so that I can relive how my taste grew.
24. As a user, I want random mode to show every matching Favourite once before reshuffling, so that random
    never repeats a picture while others wait.
25. As a user, I want random to reshuffle on each lap and each start, so that it doesn't settle into one
    order.
26. As a user, I want no mode ever to get stuck among a few pictures or flip between two, so that the whole
    Library gets its turn.
27. As a user, I want a new Favourite to join every Display's ring straight away, so that I see it soon.
28. As a user, I want an un-favourited picture to leave every ring, and the walk to carry on from where it
    was, so that changing my mind in History never breaks the rotation.
29. As a user, I want the journey to be the same every time for the same Favourites, so that a restart
    doesn't re-route it.
30. As a user, I want Next to go to the next available picture, passing over a Favourite whose file is
    missing, so that a deleted file never leaves a Display stuck.
31. As a user, I want a Display with nothing available to keep what it shows and the Library page to say
    why, so that I know what to fix.
32. As a user, I want an interval per rotating Display, so that I choose how often it changes.
33. As a user, I want Next and Pause per Display and for all of them, so that I can move on or hold a
    picture I like.
34. As a user, I want rotation to be a setting I can turn off, so that I can go back to pointing Windows'
    slideshow at the Library folder.
35. As a user, I want the rotation to record nothing in my Evidence log, so that skipping a wallpaper out
    of boredom doesn't teach wallpapi I dislike it.

Linking

36. As a user, I want a Link Displays switch, on by default, so that one set of settings covers every
    monitor until I want more.
37. As a user, I want linked Displays still to draw pictures of their own shape, so that linking never puts
    a landscape picture on a portrait monitor.
38. As a user, I want to unlink and set each Display separately, so that one can stay static while another
    walks the journey.

Match and fit

39. As a user, I want a Match setting per Display, so that I choose which Favourites suit it.
40. As a user who cares about pixels, I want an exact pixels Match, so that no image is ever scaled or
    cropped.
41. As a user, I want same ratio, at least as large to be the default Match, so that an image can shrink to
    fit but never be blown up.
42. As a user, I want same ratio, any size, so that I can accept smaller images when I have few Favourites.
43. As a user, I want any shape, so that every Favourite can appear on every Display.
44. As a user, I want a fit mode per Display (fill, fit, stretch or centre), so that a mismatched image is
    shown the way I prefer.
45. As a user, I want fill to be the default, so that there are no black bars unless I ask for them.

Shapes and the Pool

46. As a user, I want the Filters to hold several Shapes, each with its own ratios and minimum resolution,
    so that portrait and landscape wallpapers both enter the Pool at the right quality.
47. As a user, I want my current Filters to become one landscape Shape when I upgrade, so that nothing I set
    is lost.
48. As a user, I want wallpapi to offer to add a Shape for a Display none of my Shapes covers, and to add it
    only when I confirm, so that a new monitor gets suitable wallpapers without my learning the Filters.
49. As a user, I want the Refill to keep every Shape stocked, so that a portrait monitor's Batches aren't
    starved by landscape ones.
50. As a user, I want Batches and Line-ups to show portrait and landscape tiles in their real proportions,
    so that I judge each as it would look.
51. As a user, I want my taste from landscape Favourites to rank portrait wallpapers too, so that a new
    portrait monitor starts with good suggestions.

The Library page

52. As a user, I want a Library page listing my Favourites with their Shape and the Displays each fits, so
    that I can see what each monitor draws from.
53. As a user, I want a "show on Display" action on each Favourite, so that I can put it on a monitor at
    once (setting that Display to static).
54. As a user, I want to see what comes next on each Display, so that I know what the journey holds.

Developers

55. As a developer, I want the operating system behind one small Desktop interface, so that adding a
    platform is only an adapter.
56. As a developer, I want the rotation tested on Linux CI with a fake Desktop, so that no test needs a real
    monitor.
57. As a developer, I want each real Desktop adapter to have a short contract test on its own OS, so that
    an adapter's break is caught where it runs.
58. As a developer, I want the ring builders, the match and the fit geometry in `taste/` as pure functions,
    so that they are tested with plain data.
59. As a developer, I want the build made per OS in CI, so that a release needs no one's own machine.

## Implementation Decisions

The shape of the program

- Qt (PySide6-Essentials) owns the main thread on every OS and draws the tray. The server (uvicorn) and the
  background loops run on threads, as today; uvicorn runs off the main thread without changes. Quit stops
  the server and sets the stop event, so every loop ends through its existing cancellable wait (invariant
  12). The tray and the launcher stay thin, like `build_app` today. Where no tray is available, the
  browser-on-launch setting is the way in.
- The frozen program is a PyInstaller one-folder build per OS in CI. On Windows, Inno Setup wraps it in a
  per-user installer. Releases go to GitHub Releases, unsigned. No updater.
- One new background loop, the **rotation loop**, joins the three in `compose.background_loops`, so it runs
  only when `create_app` is asked for the loops (the commands still build without it).

The Desktop seam

- A **Desktop** interface hides the operating system: list the Displays (each with its id, position and
  pixel size, from which its orientation follows) and show one ready-made image file on one Display.
  `compose.py` picks the adapter by platform. Adapters hold no state, and a show is fire-and-forget: the
  last wallpaper stays if wallpapi stops.
- Windows: `IDesktopWallpaper` through comtypes, with the interface declared by hand; detached monitors
  (whose rectangle comes back `S_FALSE`) are dropped; the position is set to fill once, since the image is
  already exact. A Display's id is its device path, which survives a reboot.
- macOS (second): `NSWorkspace` through `pyobjc-core` and `pyobjc-framework-Cocoa` only, on the main thread
  (the adapter hands the call to Qt's thread). It sets the current Space only; there is no API for all.
- pyobjc ships no type information, so its adapter sits behind a small typed wrapper for pyright strict.

The rotation module

- A new module owns the rotation: its interface takes a connection, the Desktop, the clock, the
  Embeddings and a random source, and offers advance (on the interval), Next and Pause, per Display and for
  all. It reads the Favourites from the Evidence log's standing and their files from the Library's records.
- **One backbone for every rotating mode**: a **ring** of the Display's matching, available Favourites, the
  stored current picture, and one Next, which goes to the following picture one way round the ring. The
  ring is never stored: it is rebuilt from the Favourites whenever it is needed, so an addition or removal
  changes it for every mode. If the current picture has left the ring, the walk carries on from where it
  would sit.
- The ring builders are pure functions in `taste/`, one per mode:
  - **journey**: a loop through the Favourites' **Embeddings** keeping similar pictures adjacent. It must be
    **deterministic**: the same Favourites always give the same ring (a fixed start, such as the oldest).
    Stability under an addition or removal is not a requirement. The algorithm (nearest neighbour then
    2-opt was the research's starting point) is its own ticket. A Favourite not yet embedded joins the end
    of the ring in date added order until it is.
  - **date added**: the Favourites by the recorded time of the Judgement that made each one's current
    standing a Favourite, oldest first; read from the database, nothing stored.
  - **random**: a shuffle from a seed, deterministic given the seed. Each Display stores its seed and its
    steps since the seed was chosen; a new seed (from the clock or the system's random source) is chosen
    at each start and when the steps reach the ring's size. Tests pass a fixed seed.
- **static** shows one chosen Favourite and has no ring; its Display never advances.
- **Available** means the Favourite's recorded Library file is on disk. Next passes over one that is not,
  and leaves the repair to the **Favourite download**. A Display with nothing available keeps what it
  shows, and the Library page says why.
- The rotation records nothing in the Evidence log.

Match and fit

- Each Display has a **Match**: **exact pixels** (the image's width and height equal the Display's),
  **same ratio, at least as large** (the default), **same ratio, any size**, or **any shape**. "Same ratio"
  is within the existing `RATIO_TOLERANCE` band. Orientation follows from the ratio. Match is one filter
  step over the Favourites, so a later filter (day and night, `wallpapi-9u1`) can join it.
- The core prepares every image at its Display's exact pixel size with pillow, for the Display's **fit
  mode**: **fill** (centred crop, the default), **fit** (whole image, black bars), **stretch** or
  **centre**. The geometry (the crop and scale boxes) is a pure function in `taste/`; the pixel work is the
  app's. Prepared images are written atomically into a folder of wallpapi's own beside its database, never
  into the Library, one per Display, replaced on each change.

Settings and schema (migrations by `user_version`, as today)

- A Displays table, keyed by the OS's Display id: its last known position and size, when it was last seen,
  and its own settings (mode, interval, Match, fit mode, the static Favourite, paused), the current
  picture, and random's seed and step count.
- New Settings: rotation on or off, Link Displays (on by default), the linked settings a new or linked
  Display takes, and open the browser on launch.
- When linked, every Display uses the linked settings, and Next and Pause act on all; each still builds its
  ring from its own Match. When unlinked, each uses its own row.
- The Filters' one minimum resolution and one ratio list become a list of **Shapes**, each a set of
  Wallhaven ratios with its own minimum resolution. The migration turns today's Filters into one Shape.
  The local Filters check admits a wallpaper that satisfies any one Shape, plus the SFW and minimum
  favourites rules as today.
- The Refill walks each enabled Shape in turn (Wallhaven takes one `atleast` per search) and splits the
  **Pool target size** evenly across them. How a **Lookalike search** carries a Shape is settled in that
  ticket; the local check is the guarantee either way.
- When the Desktop reports a Display that no Shape covers, the web UI offers to add one (its ratio, at its
  pixel size as the minimum), and adds it only when the user confirms.

The web UI

- A **Library** page: the Favourites with their Shape and the Displays each fits, "show on Display" (which
  sets that Display to static on that Favourite), and a map of the Displays with each one's mode, current
  picture, what comes next, Next and Pause.
- Settings gains the rotation settings, Link Displays, per-Display settings when unlinked, the Shapes, and
  the browser-on-launch setting. Batches and Line-ups show each tile in its real proportions.
- Every control lives in the web UI; the tray only repeats Open, Next, Pause/Resume and Quit.

Decision records

- An ADR for wallpapi setting the desktop itself: it reverses `CONTEXT.md`'s "never touches the desktop" and
  the Library's "never reads a file back out of it". ADR 0006 still holds: the Library stays derived from
  the Evidence log, confined, and written one way.
- An ADR for the stack additions (PySide6-Essentials, comtypes, `pyobjc-core` and
  `pyobjc-framework-Cocoa`, PyInstaller, Inno Setup), Qt owning the main thread, and the rejected options
  with their reasons (pystray, PyQt6, Nuitka, dbus-fast, Electron). `AGENTS.md`'s Stack section changes
  when it lands.

## Testing Decisions

- A good test drives a module through its interface and checks what comes out: what the fake Desktop was
  asked to show, rows a page renders, a ring for given arrays. Never a private function or the order of
  calls inside.
- **The rotation module** is the main seam: a real in-memory database, a **fake Desktop** that reports given
  Displays and records which image file each was shown and that file's pixel size, a fixed clock and a
  fixed seed (invariant 14, as the Wallhaven client is faked today). Modes, Match, fit modes, linking, Next
  and Pause, missing files, Favourites added and overturned, and Displays coming and going are all tested
  through what the fake receives. Prior art: `test_pool.py` and `test_library.py` with `tests/fakes.py`.
- **`taste/` pure functions** with plain arrays: the ring builders (complete, one way, deterministic; random
  deterministic given a seed), the Match, and the fit geometry. The `ast` boundary test keeps them pure.
  Prior art: `test_ranking.py`, `test_clip.py`, `test_taste_boundary.py`.
- **The Pool's existing seam** for Shapes: the local check per Shape, the Refill walking each, the target
  split, and the Filters migration. Prior art: `test_pool.py`, `test_settings.py`, `test_migrations.py`.
- **A Desktop contract test per real adapter**, run only on its own OS (Windows now, macOS later): it lists
  the Displays and shows a file. `docs/agents/environment.md`'s expected skip counts change with it.
- **App-level tests and the smoke test** cover the Library page, the Display settings and the Shape offer.
  Prior art: `test_web_pages.py`, `test_web_routes.py`.
- The tray, the launcher and the frozen build stay untested, as `build_app` is. A real boot of the Windows
  installer on a real machine is the check for them, Smart App Control included.

## Out of Scope

- **Linux.** No build, adapter or tooling choice is made here. The options as the research left them on
  2026-11-29, for the session that takes GNOME up to decide after researching again: GNOME has no
  per-monitor wallpaper, so one stitched image set `spanned` through `org.gnome.desktop.background` (both
  `picture-uri` and `picture-uri-dark`); the `gsettings` command to write it; Displays from Mutter's
  `DisplayConfig` over D-Bus through jeepney (the review's lean), dbus-fast (asyncio or GLib loops only),
  dbus-next, sdbus or pydbus, or the `gdbus` command; or from Qt, which needs a real machine. Stock Fedora
  GNOME shows no tray.
- The **stitch fallback** and **span**: only GNOME needs them. The Desktop interface leaves room.
- **Day and night**: deferred to `wallpapi-9u1`, with its own grilling.
- Code signing, autostart, and an automatic updater (Velopack is the candidate when wanted).
- Displays chosen to complement each other: later.
- The desktop as an **Instrument** (a Next as evidence): not now.
- A window of its own instead of the browser, smart (saliency) cropping, Intel Macs (onnxruntime ships
  Apple Silicon macOS wheels only), KDE.

## Further Notes

- New words for `CONTEXT.md`, through `domain-modeling`: **Display** (chosen because **Screen** already
  names where a judgement is asked), **Desktop**, **ring**, **mode**, **Match**, **fit mode**, **Shape**,
  **available**. "Date added" is used rather than "order", which names an **Instrument**.
- Open questions only a real machine answers: whether Windows 11 sets a wallpaper on every virtual desktop
  or only the current one; what Smart App Control does with the unsigned installer; whether a Display's
  size comes back in physical pixels under Windows display scaling; what an unsigned, downloaded app does
  on current macOS.
- Electron was considered and rejected: it is excluded by name, would ship a second runtime beside the
  frozen Python, and would not solve signing, which the OS checks whatever built the program. If a window
  of its own is wanted later, pywebview (the OS's own web view) is the lighter route, unverified.
- Research behind this spec, all in this folder: `README.md`, `shell.md`, `packaging.md`, `wallpaper.md`,
  `model.md`, `web.md`, `tooling.md`, `stack-additions-review.md`, and the grilling record `grilling.md`.
- Suggested slicing for `to-tickets`, not binding: the Desktop seam with the fake and the Windows adapter;
  the rotation module with static and date added; the journey ring (its own ticket); random; Match and fit;
  Shapes in the Filters and the Refill; the Library page; linking; the tray, launcher and installer; the two
  ADRs; the macOS adapter and build.
