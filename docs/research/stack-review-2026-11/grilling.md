# Grilling: the desktop-manager idea

Started 2026-11-22 by `spec-desktop`, with Cameron, before the spec
(`spec-desktop-manager.md`). Each round records the questions asked, the recommendation, and the answer.
Answers are Cameron's decisions; facts found along the way are marked as facts.

## Starting point

The handoff (`handoff-desktop-manager-spec.md`), the research `README.md` and the diagram's third tab.

Facts found before round 1:

- `CONTEXT.md` already uses **Screen** for where a judgement was asked (batch, history, compare). A monitor
  needs another word.
- `CONTEXT.md` says the **Library** is written one way only and wallpapi never reads a file back out of it.
  A rotation that shows Library files reverses that sentence, as well as "never touches the desktop".
- Windows applies fill or fit to every monitor at once (`IDesktopWallpaper::SetPosition` takes no monitor),
  so the core crops each image to its monitor's pixels and the adapter shows it with fill.

## Round 1
Asked 2026-11-22; answered 2026-11-29.

1. **Who runs it.** Decided: each install is its own wallpapi with its own Evidence log, Favourites and
   taste. No sharing between people.
2. **Rotation set.** Decided: Favourites only. Favouriting is how a user curates their own Library.
3. **Does the desktop teach the taste.** Decided: no. The rotation records nothing in the Evidence log.
4. **Rotation is a setting.** Decided, and widened: a Display's mode is one of **static**, **random** or
   **ordered**, and ordered is either **order added** or the **journey** (a path through the Library linking
   similar pictures, "like a DJ blending songs that fit together").
5. **Several monitors.** Decided: each Display is separate for now, and the user can control them linked
   or separately, so one can be static while another walks the journey. Later, not now: the images on all
   Displays chosen to complement each other.
6. **Portrait wallpapers.** Decided: one Pool. A wallpaper's shape, ratio and metadata are how it is
   filtered quickly to what a Display needs.
7. **The journey is derived.** Decided, with a condition: it must never end up cycling within a subset or
   pinging back and forth. Cameron asked how to guarantee that, noting the whole order may be cheap enough
   to precompute and regenerate whenever the Favourites change. Taken to round 2.
8. **Fitting an image.** Open: offer the usual fit modes (fill, fit, stretch, crop and so on) as Windows
   and other apps do. Cameron adds only exact ratios for his own monitors today and is unsure about other
   users. Taken to round 2.
9. **Day and night.** Decided: three modes, **none**, **day/night** (by the clock) and **system theme**.
   Concern: a Favourite that suits both, classified as night, would never be seen by day; the app may need
   to suggest light or dark and let the user override it. Taken to round 2.
10. **The word for a monitor.** Decided: **Display**.
11. **Stack change.** Not approved yet: Cameron wants one more review of the proposed additions and their
    alternatives (maintenance, how current, community support) before deciding. Sent to a research agent;
    its report goes beside the others as `stack-additions-review.md`.
12. **Spec scope.** Decided: one spec for the whole idea.

Fact, 2026-11-29: the Filters hold one minimum resolution (2560x1440 by default, `settings.py`), checked on
both axes, so a 1440x2560 portrait wallpaper fails it. Portrait Displays need a minimum per shape.

Fact, 2026-11-29: the stack additions review is back (`stack-additions-review.md`). Five proposals hold
(PySide6-Essentials, comtypes, pyobjc narrowed to `pyobjc-core` and `pyobjc-framework-Cocoa`, PyInstaller
one-folder, Inno Setup); the Linux D-Bus library, never named before, is jeepney plus the `gsettings` command,
because dbus-fast needs an asyncio or GLib loop against ADR 0001. Velopack is now stable and is the candidate
when self-update is wanted. `spec-desktop` spot-checked the versions and licences of velopack,
PySide6-Essentials, comtypes, jeepney and pyinstaller against PyPI.

## Round 2

Asked 2026-11-29; partly answered the same day. Unanswered questions carry to round 3.

1. **How the journey avoids loops.** Proposed: laps, with an append-only record of what each Display
   showed, from which "shown this lap" is derived. Challenged: Cameron asked why anything beyond the order
   and what is showing is needed, if what is generated is guaranteed a complete set. Taken to round 3.
2. **What each mode means** (static, random, order added, journey; interval, Next, Pause). Unanswered.
3. **Link Displays switch, on by default.** Unanswered.
4. **Fit modes, prepared by the core** (fill, fit, stretch, centre; span later). Unanswered.
5. **Which Favourites a Display draws.** Decided: matching shape by default. Widened: some users want exact
   pixels only, so no image is ever scaled up; shrinking a larger image is fine. Cameron proposed the match
   as a set of options: exact pixels, same ratio, same ratio but larger, or any. Taken to round 3.
6. **Filters by Shape** (ratios plus a minimum resolution per Shape, Refill walks each). Unanswered.
7. **Shapes from Displays.** Decided: wallpapi offers to add a new Display's Shape to the Filters, and the
   user confirms.
8. **Day and night per picture.** Deferred, with question 9, out of this spec: too much detail unrelated to
   the rest. It gets its own epic and grilling; what was decided and proposed is recorded in `wallpapi-9u1`.
9. **When day turns to night.** Deferred, as 8.
10. **A Library page.** Unanswered.
11. **Tray menu.** Partly decided: where there is no tray (stock Fedora), opening the browser on launch is a
    user setting, not automatic. The menu itself is unanswered.
12. **Displays coming and going.** Unanswered.
13. **Getting it and updating it.** Unanswered.
14. **Approve the stack additions.** Unanswered.
15. **Tray in the first release.** Unanswered.

Answered 2026-11-29: Cameron agreed with every round 2 recommendation he did not comment on, so questions 2,
3, 4, 6, 10, 11 (the menu), 12, 13, 14 and 15 are decided as recommended there.

## Round 3

Asked and answered 2026-11-29.

1. **Store the lap's order?** Rejected, KISS and YAGNI. No stored order: the order is recalculated on every
   addition and removal, because it puts similar pictures together. Cameron sees it as a rainbow: add a
   green and it lands between yellow and blue with the rest unchanged; remove orange and red goes on to
   yellow. A user on a week-long cycle will not remember what they saw yesterday, so only the links between
   images matter, and a Display needs nothing stored for it beyond what the order is built from. The exact
   algorithm may need time to settle or a session of its own. Taken to round 4 to confirm the shape.
2. **Match options.** Decided as recommended: exact pixels, same ratio and at least as large (the default),
   same ratio any size, any shape.
3. to 12. Decided as recommended in round 3 (they repeated round 2). Question 12: the tray stays in the
   Windows first release.

Also decided: **Linux leaves this spec's build.** The decision stays on record for later: jeepney plus the
`gsettings` command, not dbus-fast, as the option to explore when GNOME is taken up.

Asked: Cameron has seen an app built with Electron that appears to serve a web front end, and asked whether
that would work for wallpapi or whether he is confused. Taken to round 4.
