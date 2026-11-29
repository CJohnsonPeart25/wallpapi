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

Also decided: **Linux leaves this spec's build.** Corrected in round 4: no Linux build or tooling choice is
made. The options are recorded, and the session that takes GNOME up decides, re-researching first.

Asked: Cameron has seen an app built with Electron that appears to serve a web front end, and asked whether
that would work for wallpapi or whether he is confused. Taken to round 4.

## Round 4

Asked and answered 2026-11-29.

Correction to round 3: Cameron has **not** decided the Linux build or its tooling. The spec records the
options without a pick, and the session that takes GNOME up decides, after researching again. The options as
`stack-additions-review.md` and `wallpaper.md` left them on 2026-11-29: GNOME has no per-monitor wallpaper,
so one stitched image set `spanned` through `org.gnome.desktop.background` (`picture-uri` and
`picture-uri-dark`); the `gsettings` command to write it; Displays listed from Mutter's `DisplayConfig` over
D-Bus, through jeepney (the review's lean: blocking API, pure Python), dbus-fast (asyncio or GLib loops
only, against ADR 0001), dbus-next, sdbus or pydbus, or the `gdbus` command; or listed by Qt instead, if
PySide6 is in, which needs a real machine to confirm.

Asked: would Electron solve the signing problem? Answered by `spec-desktop` in round 5's message: no.

1. **The journey as a derived ring.** Decided: a ring rebuilt on every addition and removal, never stored,
   with the current picture stored and Next its neighbour one way round. The rainbow was an example: with
   512 numbers per image the ring may jump about a fair bit, and Cameron does not see that as a problem now.
   Stability under a change is the last property, if it is mentioned at all.
2. **Random and order added.** Widened: random is the same journey idea, with the loop jiggled around on
   each lap (or each boot); order added is a loop, either stored or read from the database to know what is
   next. Cameron would like the modes to share one backbone, so there are fewer moving parts, without
   making a rod for his own back. Taken to round 5.
3. **Platforms.** Decided: Windows first, macOS second; Linux out of this spec, undecided (above). The stitch
   fallback drops out with it.
4. **Dedicated window.** Decided: the default browser stays the UI; pywebview is noted as the later route.
5. **Test seams.** Confirmed as proposed in round 4.

## Round 5

Asked and answered 2026-11-29.

Fact, given in round 5's message: Electron does not solve signing. Windows and macOS check the signature of
whatever executable ships, whatever built it; an unsigned Electron app meets the same warnings and blocks,
and Electron's macOS auto-update needs signing outright.

1. **One backbone.** Decided, in Cameron's words: every mode has the ring model, with different methods of
   populating it; adding (or removing) a Favourite updates the ring for every mode, which a derived ring does
   by itself; and all modes share one Next, which gets the next **available** image, handling a missing one.
   Read as: a Favourite whose Library file is not on disk is passed over, and the Favourite download repairs
   it; a Display with no available image keeps what it shows.
2. **Determinism.** Decided: required, random included, which is deterministic given its seed. In practice
   the seed comes from the clock or the system's random source rather than a fixed value; tests pass a fixed
   one. Random reshuffles each lap and each boot, keeping a seed and a step count per Display (proposed in
   round 5, not objected to). Stability under a change is not a requirement.

## Review of the draft

Received 2026-11-29, items numbered 2 to 8 as given. Applied to the spec at once, being no decision of
Cameron's: 4 (the mixed-shape grid is its own ticket, prototype first), 5 (Favourites and date added read
through the one resolution fragment, ADR 0030), 7 (two file names per Display used in turn; the contract test
checks a second show) and the Shapes ADR half of 3. Answered without a change: 6, each Display's own
interval, is not drift; Cameron's round 1 answer made each Display separate, and round 2's question 2
("every mode except static has its own interval, Next and Pause on each Display") was accepted.

## Round 6

Asked 2026-11-29, from the review: the first run (2), a Shape whose stock runs dry (3) and where the
Windows contract test runs (8). Answered the same day.

1. **First run.** Not commented on, so taken as accepted (Cameron's habit: comment only on what changes);
   to confirm in round 7's message.
2. **A Shape that runs dry.** Misread as being about the rings: Cameron confirmed each Display (or rather
   its ratio setting) has its own computed loop for each mode except static, and a 10-image loop on one
   Display beside a 200-image loop on another is fine. That matches the spec. The question, about the
   Refill's Pool target, is asked again in plainer words in round 7.
3. **Where the Windows contract test runs.** Cameron has not run Windows CI from GitHub and does not know
   how it would be a check. Explained and asked again in round 7.

Raised by Cameron:

- **A shared tick after all.** The rotation can tick every second or so, with each Display's interval a
  length on that one clock, not sub-second: with 10 seconds, 30 seconds and a minute, all three change
  together once a minute (the lowest common multiple) and the first also changes on its own. Shared tick,
  different Display lengths. Taken to round 7 for the details.
- **Why prepare images at all?** Cameron asked whether wallpapi could simply change the set wallpaper and
  control the OS's own setting, as he assumed Wallpaper Engine and other apps do. Taken to round 7.

## Round 7

Asked and answered 2026-11-29.

1. **Next and the shared tick.** Decided, against the recommendation: "shared tick" means only that changes
   due at the same moment happen together; Displays need not stay aligned. Next or Pause on a Display
   changes the tick its next change is scheduled at.
2. **Prepare images, or hand the OS the file?** Decided: one fit mode, a wallpapi setting the user picks,
   used for every Display and every image that does not match its Display. So wallpapi hands the OS the
   Library file, with no preparation; review item 7's two file names go with it.
3. **The Pool when a Shape runs dry.** Decided as recommended: the even split is a ceiling, the unfilled
   share goes to the other Shapes, and a Shape whose search comes back empty rests until the next day or
   until its Filters change; Settings shows each Shape's stock.
4. **Windows checks in GitHub.** Decided as recommended: a Windows CI job for the build and the suite; the
   Desktop contract test opt-in by an environment variable, run by hand before each release.

Round 6's first run stands as recommended, not commented on. The review's item 1 was asked after twice and
not given; the spec goes ahead without it.

The design tree is empty. The spec was rewritten whole to fold in rounds 6 and 7 and the review.

## Tickets

Sliced with `to-tickets` on 2026-11-29 into 17 children of `wallpapi-vjs`, `wallpapi-vjs.1` to `.17`,
published with native blocking edges and `ready-for-agent`. One decision came up in the slicing, not in the
spec: **"show on Display" on a linked Display unlinks that one Display** and sets it to static, leaving the
others as they were (Cameron, 2026-11-29). It is recorded in `wallpapi-vjs.4`; the parent bead and the spec
were left unchanged, as `to-tickets` asks.
