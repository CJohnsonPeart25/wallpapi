# 33. wallpapi sets the desktop

Date: 2026-11-29

## Status

Accepted. Reverses `CONTEXT.md`'s "it never touches the desktop itself" and amends ADR 0006: the **Library**
is no longer write-only, though deciding what to write or delete still reads nothing but the log. The stack
ADR that lists `comtypes` is ADR 0034 (wallpapi-vjs.15). Recorded on wallpapi-vjs.1, the rotation tracer
bullet. Amended by ADR 0035: the whole intervals are counted from one anchor every **Display** shares, and
each **Display** is linked or has settings of its own.

## Context

Until now wallpapi downloaded **Favourites** into the **Library** folder and left the rest to Windows' own
slideshow. That slideshow cannot do what the desktop manager spec asks: it knows nothing of **Displays** of
different shapes, of the order the **Favourites** were added in, or of a **Favourite** overturned in
**History** a minute ago. Doing those things means wallpapi chooses each **Display**'s picture and tells
the operating system to show it.

## Decision

**wallpapi shows its Favourites on every Display itself, through a Desktop seam.** `desktop.Desktop` is
three calls: list the **Displays**, set the fit mode, show one file on one **Display**. Adapters hold no
state, a show is fire-and-forget, and the last wallpapers stay where they are when wallpapi stops. The OS
reads the **Library** file it is handed and scales it itself; wallpapi prepares no image.
`desktop.platform_desktop` picks the adapter, so `compose.py` stays platform-blind; a platform with none
reports no **Displays** and nothing is shown.

**On Windows the adapter is `IDesktopWallpaper`, through `comtypes`.** It is the shell's per-monitor
wallpaper object and the only Windows API that sets a different file on each monitor. `comtypes` declares a
COM interface in Python with no compiled code of ours and ships its own types; `pywin32` does not wrap this
interface, and raw `ctypes` would mean writing the vtable calls by hand. It is a dependency only on Windows
(`sys_platform == 'win32'`), and the adapter module asserts the platform first, so neither Linux nor its
type checker ever needs it. COM is initialised and released around every call, on whatever thread calls:
the rotation's thread never imported `comtypes`, and a thread that has not initialised COM cannot create
the object (seen on Windows 11). On that machine a detached monitor's rectangle raises `E_FAIL`, not the
documented `S_FALSE`; the adapter leaves out either, and an empty one.

**The rotation walks a ring on one shared tick, and stores no ring.** Every **Display** is due when its
interval has come; all due at one **tick** change on it, and the next change steps on whole intervals from
one anchor every **Display** shares (ADR 0035), so a late **tick** never puts one out of step. The ring is rebuilt from the **Favourites** whenever a **Display**
changes, so a **Favourite** added or overturned joins or leaves it at once; the `displays` table (migration
20) keeps each **Display**'s picture, that picture's date added and its next change, so a picture that has
left the ring is put back at its own place for the walk. Date added is a **Favourite**'s deciding
**Judgement**'s time, read from the one resolution fragment by the one reader of **Favourites** (invariant
4). A **Favourite** is **available** when its recorded, confined **Library** file is on the disk: the
rotation asks the folder that much, lazily along the walk, and nothing more.

**Known limit of the tracer bullet: same-shaped Displays move in lockstep.** Each **Display** walks the one
ring alone, from the same start, so two **Displays** of one shape show the same picture together. Keeping them
apart (story 19) needs a rule for what one **Display** holding a picture means to another's walk, which
Next (wallpapi-vjs.2) and random (wallpapi-vjs.6) also depend on; it is filed as its own issue.

## Consequences

- The Windows adapter is proved only on real Windows: an opt-in contract test
  (`WALLPAPI_DESKTOP_CONTRACT=1`) that changes the real wallpaper and puts every **Display**'s file, the fit
  position and any running slideshow back. CI's Windows job has no monitor and leaves it off.
- Starting the rotation ends a Windows slideshow running from the **Library** or anywhere else: the two
  cannot both own the desktop.
- Windows ignores a show on a monitor id it does not know (`S_OK`, nothing changes), so the rotation only
  shows on ids listed in the same **tick**.

## Alternatives considered

**Keep Windows' slideshow and only arrange the folder.** Rejected: the slideshow has one folder for all
**Displays**, its own order, and no idea of shapes; arranging files cannot express a ring per **Display**.

**Store the ring, or an index into it.** Rejected: an index shifts when a **Favourite** before it leaves,
and a stored ring goes stale on every **History** edit. Rebuilding costs one read of the **Favourites**, and
only when a **Display** changes.

**Wait until the next change is due instead of ticking each second.** Rejected: every settings save, a
first **Favourite** and a new **Display** would each need to wake the loop. A one-second `stop_event.wait`
keeps shutdown prompt (invariant 12) and sees every change on the next **tick**.
