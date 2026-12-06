# 37. A Display's Match filters its Favourites before its ring, and the fit mode waits for a show

Date: 2026-12-06

## Status

Accepted. Amends ADR 0036: Show on Display is offered, and allowed, only on the **Displays** a **Favourite**
suits, and the map gains a reason of its own. Recorded on wallpapi-vjs.5.

## Context

The desktop manager spec gives each **Display** a **Match** (exact pixels; same ratio, at least as large;
same ratio, any size; any shape), with same ratio meaning the **Shapes**' `RATIO_TOLERANCE` band, and one fit
mode for every **Display**, set through the **Desktop**. It leaves open what Show on Display does with a
**Favourite** that does not suit a **Display**, when wallpapi sets the fit mode, and whether the band is measured
the way the **Shapes** measure it. Story 17 asks that the desktop be left exactly as it was until there is a
**Favourite** to show.

## Decision

**The Match filters before the ring.** Each **Display**'s **Favourites** pass through its **Match** in force,
by its size, before any **ring** is built; the ring builder is untouched. The **Match** in force is a
**Display**'s own once unlinked, else the linked one. A picture shown that stops suiting it is put back for the
walk, which carries on from where it sat, as an overturned **Favourite** is. The rule is a pure `taste/`
function over plain sizes (`taste/match.py`); a later day and night filter (wallpapi-9u1) joins the same step
as a second filter.

**Show on Display is refused as well as not offered (Q1).** Each **Favourite** on the Library page says which
**Displays** it suits, rotation on or off, and offers Show on for those alone. A post for another, from a
page left open while a **Match** changed, is a bare 400, `does_not_suit`, and writes nothing: what the page
does not offer is refused, as ADR 0036 has it for static. A static **Display** then shows its **Favourite**
whatever its **Match**: whether it suits was checked when it was chosen.

**The fit mode is set only on a desktop wallpapi shows, and on change (Q2).** On a **tick**, when the setting
is not what this process last set, and some attached **Display** shows a picture or one is about to. So a
first launch with no **Favourite** never touches it, a changed setting applies within a second, a restart
sets it once, and rotation off forgets it, so turning rotation back on sets it again. A refusal leaves it to
the next try, and the shows go ahead.

**The band is raw width over height, as the Shapes measure it (Q3).** It is lopsided: 0.08 is about 4.5% of
16:9 but 14% of 9:16, so a 10x16 picture is same ratio for a 9x16 **Display**. One band for admission and for
**Match**, so a picture the **Pool** admitted under a portrait **Shape** always suits a portrait **Display**.

## Consequences

- Upgraded **Displays** take the default **Match** (migration 23): a portrait monitor stops being shown
  landscape pictures. That is the feature.
- A **Display** whose **Match** leaves no **Favourite** keeps what it shows, and the map says none suits its
  **Match** (`none_suits`), with the way to loosen it.
- Exact pixels trusts the size the **Desktop** reports. Whether Windows reports physical pixels under display
  scaling is untested on a real machine (filed from wallpapi-vjs.5).

## Alternatives considered

**Q1: offer only, accept any post.** Two rules for one thing. **Offer all and warn:** shows a picture the
**Match** says does not suit.

**Q2: set it every tick.** A COM call a second for nothing. **Only just before a show:** a changed fit mode
would wait up to a day's interval.

**Q3: long side over short side.** Even both ways, but a picture admitted under a portrait **Shape**'s raw
band could then fail the portrait **Display**'s **Match**.
