# Spec: wallpapi as a desktop wallpaper manager

Drafted 2026-11-29 by `spec-desktop` from the grilling (`grilling.md`, rounds 1 to 7, and the review of the
first draft) and the research beside it. Words in bold are `CONTEXT.md`'s, or new ones listed under Further
Notes. Published as the epic `wallpapi-vjs`; this file and the bead are kept the same.

## Problem Statement

wallpapi learns what I like and downloads my **Favourites** into the **Library**, but it stops there: Windows'
own slideshow does the rotating, so it shuffles blindly, puts the same picture on every monitor, crops a
portrait monitor's wallpaper from a landscape image, and knows nothing of which pictures belong together.
The **Pool** only admits one set of ratios at one minimum resolution, so a portrait monitor has nothing made
for it at all.

And wallpapi is a developer's tool. It is started from a terminal with `uv`, serves a page on localhost, and
nothing shows it is running. I want to share it with a colleague, a partner and a friend on a Mac, none of
whom will install Python or open a terminal, and none of whom has a single Favourite on day one.

## Solution

wallpapi becomes a desktop program you install like any other. It sits in the tray (Windows first, macOS
second), serves the same web UI in your browser, and takes over the wallpaper itself: each **Display** gets
its own picture from your **Favourites**, of a shape that suits it, shown with the one **fit mode** you
choose.

Each Display has a **mode**: **static** (one Favourite you pick), **random**, **date added** or **journey**,
a path through your Library that keeps similar pictures together, like a DJ blending songs that fit. Every
rotating mode walks a **ring** of the Display's matching Favourites, so nothing gets stuck in a subset or
bounces back and forth. Each Display has its own interval on one shared tick, so Displays whose changes fall
due together change together. Displays can be linked (one set of settings for all) or set separately.

A first launch welcomes you, offers Filters that suit your monitors, and takes you to your first Batches; your
desktop is left alone until you have a Favourite to show. Learning is unchanged, except that the **Filters**
become a list of **Shapes**, so portrait wallpapers enter the one Pool beside landscape ones. Stopping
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

The first run

13. As a brand-new user, I want wallpapi to open in my browser on its first launch, tray or not, so that I
    am not left wondering whether anything happened.
14. As a brand-new user, I want a short welcome that says what to do in plain words (judge some Batches,
    star the ones you love, and they will start appearing on your desktop), so that I know how it works.
15. As a brand-new user, I want wallpapi to offer Shapes for the Displays it finds before its first Refill,
    so that my first Batches already suit my monitors.
16. As a brand-new user, I want a plain "fetching wallpapers" state while the Pool fills and the model
    downloads, so that an empty first Batch doesn't look broken.
17. As a brand-new user, I want my desktop left exactly as it was until I have a Favourite to show, so that
    installing wallpapi never blanks or changes my wallpaper by surprise.
18. As a brand-new user, I want my first Favourite to start the rotation, so that I see the point at once.

Displays

19. As a user with several monitors, I want each Display to show its own wallpaper, so that my desktop
    isn't one picture repeated.
20. As a user with a portrait monitor, I want it to get portrait wallpapers, so that nothing is cropped from
    a landscape image.
21. As a user, I want to see a map of my Displays with what each shows and what comes next, so that I know
    what wallpapi is doing.
22. As a laptop user who docks, I want a Display that comes back to get its old settings back, so that I set
    each monitor up once.
23. As a user, I want a Display seen for the first time to take the linked settings, so that a new monitor
    just works.
24. As a user, I want a detached Display to be ignored, so that wallpapi never sets a wallpaper on a monitor
    that isn't there.

Modes and the ring

25. As a user, I want to pick a mode per Display (static, random, date added or journey), so that each
    monitor rotates the way I like.
26. As a user, I want static mode to show one Favourite I choose, so that a monitor can keep a picture I
    love.
27. As a user, I want journey mode to move between similar pictures, so that each change flows from the
    last.
28. As a user, I want date added mode to go through my Favourites in the order I added them, wrapping round
    to the oldest, so that I can relive how my taste grew.
29. As a user, I want random mode to show every matching Favourite once before reshuffling, so that random
    never repeats a picture while others wait.
30. As a user, I want random to reshuffle on each lap and each start, so that it doesn't settle into one
    order.
31. As a user, I want no mode ever to get stuck among a few pictures or flip between two, so that the whole
    Library gets its turn.
32. As a user, I want each Display's ring built from its own matching Favourites, so that a portrait
    monitor with ten Favourites and a landscape one with two hundred each walk their own.
33. As a user, I want a new Favourite to join every Display's ring straight away, so that I see it soon.
34. As a user, I want an un-favourited picture to leave every ring, and the walk to carry on from where it
    was, so that changing my mind in History never breaks the rotation.
35. As a user, I want the journey to be the same every time for the same Favourites, so that a restart
    doesn't re-route it.
36. As a user, I want Next to go to the next available picture, passing over a Favourite whose file is
    missing, so that a deleted file never leaves a Display stuck.
37. As a user, I want a Display with nothing available to keep what it shows and the Library page to say
    why, so that I know what to fix.
38. As a user, I want to rotate only when I choose, so that I can go back to pointing Windows' slideshow at
    the Library folder by turning rotation off.
39. As a user, I want the rotation to record nothing in my Evidence log, so that skipping a wallpaper out
    of boredom doesn't teach wallpapi I dislike it.

Timing

40. As a user, I want to choose each rotating Display's interval from a list (from ten seconds up), so that
    each monitor changes as often as I like.
41. As a user with Displays on 10 seconds, 30 seconds and a minute, I want them all to change at the same
    moment once a minute, and the faster ones in between, so that the desktop changes together when the
    timings meet.
42. As a user, I want Next and Pause per Display and for all of them, so that I can move on or hold a
    picture I like.
43. As a user, I want Next or Resume to restart that Display's interval from that moment, so that a picture
    I just chose gets its full time.

Linking

44. As a user, I want a Link Displays switch, on by default, so that one set of settings covers every
    monitor until I want more.
45. As a user, I want linked Displays still to draw pictures of their own shape, so that linking never puts
    a landscape picture on a portrait monitor.
46. As a user, I want to unlink and set each Display separately, so that one can stay static while another
    walks the journey.

Match and fit

47. As a user, I want a Match setting per Display, so that I choose which Favourites suit it.
48. As a user who cares about pixels, I want an exact pixels Match, so that no image is ever scaled.
49. As a user, I want same ratio, at least as large to be the default Match, so that an image can shrink to
    fit but never be blown up.
50. As a user, I want same ratio, any size, so that I can accept smaller images when I have few Favourites.
51. As a user, I want any shape, so that every Favourite can appear on every Display.
52. As a user, I want one fit mode setting (fill, fit, stretch or centre) that wallpapi applies to every
    Display, so that an image that doesn't match its monitor is shown the way I prefer.
53. As a user, I want fill to be the default fit mode, so that there are no black bars unless I ask for
    them.

Shapes and the Pool

54. As a user, I want the Filters to hold several Shapes, each with its own ratios and minimum resolution,
    so that portrait and landscape wallpapers both enter the Pool at the right quality.
55. As a user, I want my current Filters to become one landscape Shape when I upgrade, so that nothing I set
    is lost.
56. As a user, I want wallpapi to offer to add a Shape for a Display none of my Shapes covers, and to add it
    only when I confirm, so that a new monitor gets suitable wallpapers without my learning the Filters.
57. As a user, I want each Shape to have a fair share of the Pool, so that a portrait monitor's wallpapers
    aren't crowded out by landscape ones.
58. As a user, I want a share a Shape cannot fill to go to the other Shapes, so that the Pool stays full
    when Wallhaven runs short of portrait wallpapers.
59. As a user, I want a Shape whose searches come back empty to rest for a day, so that wallpapi doesn't
    spend its API budget on searches that find nothing.
60. As a user, I want Settings to show each Shape's stock and suggest a lower minimum resolution when one
    has run dry, so that I can widen it if I want more.
61. As a user, I want Batches and Line-ups to show portrait and landscape tiles in their real proportions,
    so that I judge each as it would look.
62. As a user, I want my taste from landscape Favourites to rank portrait wallpapers too, so that a new
    portrait monitor starts with good suggestions.

The Library page

63. As a user, I want a Library page listing my Favourites with their Shape and the Displays each fits, so
    that I can see what each monitor draws from.
64. As a user, I want a "show on Display" action on each Favourite, so that I can put it on a monitor at
    once (setting that Display to static).
65. As a user, I want to see what comes next on each Display, so that I know what the journey holds.

Developers

66. As a developer, I want the operating system behind one small Desktop interface, so that adding a
    platform is only an adapter.
67. As a developer, I want the rotation tested on Linux CI with a fake Desktop, so that no test needs a real
    monitor.
68. As a developer, I want each real Desktop adapter to have a short contract test, run by hand on a real
    machine of its OS, so that an adapter's break is caught where it runs.
69. As a developer, I want the ring builders and the Match in `taste/` as pure functions, so that they are
    tested with plain data.
70. As a developer, I want the Windows build and the full test suite run on a Windows CI job, so that a
    release needs no one's own machine and Windows-only breaks show on the PR.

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

The first run

- wallpapi knows a first run by having no record of a past launch. On it, the browser opens whatever the
  tray or the setting says, to a short welcome, then the offer of a Shape per Display (below), then
  Batches, with a "fetching wallpapers" state while the Pool is empty and the model downloads.
- Rotation is on by default but touches no Display until it has an available Favourite, so a new user's
  wallpaper stays exactly as it was until their first Favourite.

The Desktop seam

- A **Desktop** interface hides the operating system: list the Displays (each with its id, position and
  pixel size, from which its orientation follows), set the fit mode, and show one image file on one
  Display. `compose.py` picks the adapter by platform. Adapters hold no state, and a show is
  fire-and-forget: the last wallpaper stays if wallpapi stops.
- wallpapi hands the OS the Favourite's Library file itself; there is no image preparation and no folder of
  prepared images. The OS scales the image by the fit mode.
- Windows: `IDesktopWallpaper` through comtypes, with the interface declared by hand. Detached monitors
  (whose rectangle comes back `S_FALSE`) are dropped. The fit mode is its one position setting, which is
  global on Windows, hence one fit mode for every Display. A Display's id is its device path, which
  survives a reboot.
- macOS (second): `NSWorkspace` through `pyobjc-core` and `pyobjc-framework-Cocoa` only, on the main thread
  (the adapter hands the call to Qt's thread), with the same fit mode passed for every screen. It sets the
  current Space only; there is no API for all. pyobjc ships no type information, so the adapter sits
  behind a small typed wrapper for pyright strict.

The rotation module

- A new module owns the rotation: its interface takes a connection, the Desktop, the clock, the
  Embeddings and a random source, and offers tick, Next and Pause, per Display and for all. It reads the
  Favourites through the Evidence log module's one resolution fragment (invariant 4, ADR 0030), which
  already gives each decided Item its deciding Judgement and the time it was decided; that fragment gains
  whatever the rotation needs, and no second query resolves Favourites beside it. Their files come from
  the Library's records.
- **One shared tick, a length per Display.** The rotation loop ticks about once a second (waiting with the
  stop event, invariant 12). Each rotating Display stores when its next change is due; every Display due
  at a tick changes on that tick, together, and its next change is set one interval on. Intervals come
  from a fixed list, ten seconds and up, so Displays on 10 seconds, 30 seconds and a minute meet once a
  minute. Next and Resume change the schedule: the Display's next change becomes one interval from that
  moment, so it leaves step with the others until their timings meet again. A paused Display has no next
  change.
- **One backbone for every rotating mode**: a **ring** of the Display's matching, available Favourites, the
  stored current picture, and one Next, which goes to the following picture one way round the ring. The
  ring is never stored: it is rebuilt from the Favourites whenever it is needed, so an addition or removal
  changes it for every mode. Each Display's ring comes from its own Match, so rings differ in size. If the
  current picture has left the ring, the walk carries on from where it would sit.
- The ring builders are pure functions in `taste/`, one per mode:
  - **journey**: a loop through the Favourites' **Embeddings** keeping similar pictures adjacent. It must be
    **deterministic**: the same Favourites always give the same ring (a fixed start, such as the oldest).
    Stability under an addition or removal is not a requirement. The algorithm (nearest neighbour then
    2-opt was the research's starting point) is its own ticket. A Favourite not yet embedded joins the end
    of the ring in date added order until it is.
  - **date added**: the Favourites by the time the resolution fragment says each was decided (the recorded
    time of the Judgement that made its current standing a Favourite), oldest first; nothing stored.
  - **random**: a shuffle from a seed, deterministic given the seed. Each Display stores its seed and its
    steps since the seed was chosen; a new seed (from the clock or the system's random source) is chosen
    at each start and when the steps reach the ring's size. Tests pass a fixed seed.
- **static** shows one chosen Favourite and has no ring; its Display never advances.
- **Available** means the Favourite's recorded Library file is on disk. Next passes over one that is not,
  and leaves the repair to the **Favourite download**. A Display with nothing available keeps what it
  shows, and the Library page says why.
- The rotation records nothing in the Evidence log.

Match and the fit mode

- Each Display has a **Match**: **exact pixels** (the image's width and height equal the Display's),
  **same ratio, at least as large** (the default), **same ratio, any size**, or **any shape**. "Same ratio"
  is within the existing `RATIO_TOLERANCE` band. Orientation follows from the ratio. Match is a pure
  function in `taste/` and one filter step over the Favourites, so a later filter (day and night,
  `wallpapi-9u1`) can join it.
- One **fit mode** for every Display, a wallpapi setting: **fill** (the default), **fit**, **stretch** or
  **centre**. With the default Match the image already has its Display's shape and the fit mode only
  scales it; the fit mode matters for any shape.

Settings and schema (migrations by `user_version`, as today)

- A Displays table, keyed by the OS's Display id: its last known position and size, when it was last seen,
  its own settings (mode, interval, Match, the static Favourite, paused), the current picture, when its
  next change is due, and random's seed and step count.
- New Settings: rotation on or off, the fit mode, Link Displays (on by default), the linked settings a new
  or linked Display takes, open the browser on launch, and the record of a first launch.
- When linked, every Display uses the linked settings, and Next and Pause act on all; each still builds its
  ring from its own Match. When unlinked, each uses its own row.
- The Filters' one minimum resolution and one ratio list become a list of **Shapes**, each a set of
  Wallhaven ratios with its own minimum resolution. The migration turns today's Filters into one Shape.
  The local Filters check admits a wallpaper that satisfies any one Shape, plus the SFW and minimum
  favourites rules as today.
- The Refill walks each enabled Shape in turn (Wallhaven takes one `atleast` per search). The **Pool target
  size** is split evenly across the Shapes as a **ceiling, not a quota**: a share a Shape cannot fill goes
  to the others. A Shape whose random walk comes back empty rests until the next day or until its Filters
  change, so no API budget goes on searches that find nothing. Settings shows each Shape's stock and, for
  one that has run dry, suggests a lower minimum resolution. How a **Lookalike search** carries a Shape is
  settled in that ticket; the local check is the guarantee either way.
- When the Desktop reports a Display that no Shape covers, the web UI offers to add one (its ratio, at its
  pixel size as the minimum), and adds it only when the user confirms.

The web UI

- A welcome page for the first run, as above.
- A **Library** page: the Favourites with their Shape and the Displays each fits, "show on Display" (which
  sets that Display to static on that Favourite), and a map of the Displays with each one's mode, current
  picture, what comes next, Next and Pause.
- Settings gains the rotation settings, the fit mode, Link Displays, per-Display settings when unlinked,
  the Shapes with their stock, and the browser-on-launch setting.
- Batches and Line-ups show each tile in its real proportions. This is more than a style change: a grid of
  mixed shapes changes how `wallpapi.js` sizes the Batch grid, the one job `AGENTS.md` gives it. It is its
  own ticket, with a prototype of the mixed grid first.
- Every control lives in the web UI; the tray only repeats Open, Next, Pause/Resume and Quit.

Decision records

- An ADR for wallpapi setting the desktop itself: it reverses `CONTEXT.md`'s "never touches the desktop" and
  the Library's "never reads a file back out of it" (the OS now reads the Library's files, at wallpapi's
  hand). ADR 0006 still holds: the Library stays derived from the Evidence log, confined, and written one
  way.
- An ADR for the Filters becoming Shapes: it redefines **Filters** in `CONTEXT.md` and changes how the
  Refill walks and fills the Pool (the ceiling split, a dry Shape resting), building on ADR 0005 (the Pool
  and its Refill) and ADR 0022 (lookalike turns).
- An ADR for the stack additions (PySide6-Essentials, comtypes, `pyobjc-core` and
  `pyobjc-framework-Cocoa`, PyInstaller, Inno Setup), Qt owning the main thread, and the rejected options
  with their reasons (pystray, PyQt6, Nuitka, dbus-fast, Electron). `AGENTS.md`'s Stack section changes
  when it lands.

## Testing Decisions

- A good test drives a module through its interface and checks what comes out: what the fake Desktop was
  asked to show, rows a page renders, a ring for given arrays. Never a private function or the order of
  calls inside.
- **The rotation module** is the main seam: a real in-memory database, a **fake Desktop** that reports given
  Displays and records the fit mode and which file each Display was shown, a fixed clock moved by hand and
  a fixed seed (invariant 14, as the Wallhaven client is faked today). Modes, Match, the shared tick and
  the interval lengths meeting, Next and Resume moving a schedule, linking, missing files, Favourites added
  and overturned, Displays coming and going, and a first run leaving the desktop alone are all tested
  through what the fake receives. Prior art: `test_pool.py` and `test_library.py` with `tests/fakes.py`.
- **`taste/` pure functions** with plain arrays: the ring builders (complete, one way, deterministic; random
  deterministic given a seed) and the Match. The `ast` boundary test keeps them pure. Prior art:
  `test_ranking.py`, `test_clip.py`, `test_taste_boundary.py`.
- **The Pool's existing seam** for Shapes: the local check per Shape, the Refill walking each, the ceiling
  split and a dry Shape's share going to the others, a dry Shape resting, and the Filters migration. Prior
  art: `test_pool.py`, `test_settings.py`, `test_migrations.py`.
- **A Desktop contract test per real adapter**, opt-in by an environment variable and run by hand on a real
  machine of its OS before each release (Windows now, macOS later): it lists the Displays, sets the fit
  mode, and shows a file then another and checks each took effect. `docs/agents/environment.md` names the
  variable beside the expected skip counts.
- **A Windows CI job** beside today's Linux one: it builds the installer and runs the full suite on Windows.
  It has no real monitor, so the contract test stays off there.
- **App-level tests and the smoke test** cover the welcome page, the Library page, the Display settings and
  the Shape offer. Prior art: `test_web_pages.py`, `test_web_routes.py`.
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
- A fit mode per Display, which would need wallpapi to prepare each image at its Display's pixels (Windows'
  fit setting is global). The Desktop interface leaves room for it.
- The **stitch fallback** and **span**: only GNOME needs them.
- **Day and night**: deferred to `wallpapi-9u1`, with its own grilling.
- Code signing, autostart, and an automatic updater (Velopack is the candidate when wanted).
- Displays chosen to complement each other: later.
- The desktop as an **Instrument** (a Next as evidence): not now.
- A window of its own instead of the browser, smart (saliency) cropping, Intel Macs (onnxruntime ships
  Apple Silicon macOS wheels only), KDE.

## Further Notes

- New words for `CONTEXT.md`, through `domain-modeling`: **Display** (chosen because **Screen** already
  names where a judgement is asked), **Desktop**, **ring**, **mode**, **Match**, **fit mode**, **Shape**,
  **available**, **tick**. "Date added" is used rather than "order", which names an **Instrument**.
- Open questions only a real machine answers: whether Windows 11 sets a wallpaper on every virtual desktop
  or only the current one; whether Windows shows a wallpaper set again to the same path (it matters only
  when a ring of one picture comes round); what Smart App Control does with the unsigned installer; whether
  a Display's size comes back in physical pixels under Windows display scaling; what an unsigned,
  downloaded app does on current macOS.
- Electron was considered and rejected: it is excluded by name, would ship a second runtime beside the
  frozen Python, and would not solve signing, which the OS checks whatever built the program. If a window
  of its own is wanted later, pywebview (the OS's own web view) is the lighter route, unverified.
- Research behind this spec, all in this folder: `README.md`, `shell.md`, `packaging.md`, `wallpaper.md`,
  `model.md`, `web.md`, `tooling.md`, `stack-additions-review.md`, and the grilling record `grilling.md`.
- Suggested slicing for `to-tickets`, not binding: the Desktop seam with the fake and the Windows adapter;
  the rotation module with the tick, static and date added; the journey ring (its own ticket); random;
  Match and the fit mode; Shapes in the Filters and the Refill; the mixed-shape grid (prototype first); the
  first run; the Library page; linking; the tray, launcher, installer and Windows CI job; the three ADRs;
  the macOS adapter and build.
