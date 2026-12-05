# 35. Displays change on one shared schedule and link one by one

Date: 2026-12-05

## Status

Accepted. Amends ADR 0033: "the next change steps on whole intervals" now counts those intervals from one
fixed anchor shared by every **Display**, not from each **Display**'s own first picture. Departs from the
desktop manager spec's "Next and Resume change the schedule: the Display's next change becomes one interval
from that moment" (Cameron's ruling, below). Recorded on wallpapi-vjs.3, with wallpapi-vjs.18 and
wallpapi-vjs.19.

## Context

The spec promises that **Displays** on intervals of 10 seconds, 30 seconds and a minute meet once a minute,
and that **Displays** due at one **tick** change together. ADR 0033 stepped each **Display** on whole
intervals from its own first picture, so a **Display** attached a few seconds late, refused once by the
**Desktop**, or moved by Next or Resume kept its own phase for good and never changed with the others.

The spec's own rule for Next and Resume has the same flaw. On 30 seconds, a Next pressed at :07 gives
changes at :37, 1:07, 1:37 and so on: 7 seconds off every multiple of 30, of 60 and of 10, so the spec's
"until their timings meet again" never comes.

The spec also says that "when linked, every Display uses the linked settings, and Next and Pause act on all",
while wallpapi-vjs.4's Show on Display unlinks that one **Display** only, so the others carry on.

## Decision

**Every Display's schedule is whole intervals from the Unix epoch, in UTC.** Every listed interval divides a
day and each divides the next one up, so **Displays** on any two meet whenever the longer one falls due, and
all of them meet at midnight UTC. A scheduled change steps one interval on this grid, and a **tick** late by
more than an interval goes to the first grid point after now.

**A change made off the schedule lands on the next grid point (option B, Cameron, 2026-12-05).** Next,
Resume, a **Display**'s first picture and a **Display** back after absence all set the next change to the
first grid point strictly after that moment. From then on the **Display** changes with every other on its
interval. The cost, accepted: the picture Next chose can show for less than an interval, as little as one
**tick** when Next lands just before a grid point.

**Linking is per Display.** Each `displays` row is linked or holds a **mode**, interval and paused of its own
(migration 21). A linked row holds none of its own and uses the **Linked settings**, which stay the
`rotation_mode`, `rotation_interval` and `rotation_paused` settings. The Link Displays switch is not a
setting: it acts on every row, and shows on while every remembered **Display** is linked, so on with none. A
**Display** seen for the first time is linked. Unlinking copies the **Linked settings** into each row and
leaves its schedule alone, so nothing on screen changes at the switch. Relinking clears each row's own
settings, and its schedule takes the linked paused: held while it is on, put on the grid if the row was
paused on its own while the **Linked settings** run, kept otherwise. Next, Pause and Resume for one
**Display** act only on an unlinked one; for all, they reach every row, Pause and Resume setting and clearing
each unlinked row's own paused.

**A Display that is not attached is skipped and its row left as it is**, settings and all, until it is
reported again. Its stored next change has passed by then, so it changes on its first **tick** back, and its
next change lands on the grid with the others.

## Consequences

- The **tick**'s one write keeps a next change a request moved while the **tick** was showing
  (wallpapi-vjs.19): it writes its own only if the row still holds the text it read, a compare-and-set in the
  one UPDATE. The same write holds a paused **Display**, by its own paused or the linked one, as both stand
  inside that write.
- Changing an interval does not move a schedule: the **Display**'s next change stays where the old interval
  put it, on that grid, and the change after it is the first point on the new interval's grid.
- The **mode** is stored and shown per **Display**, but only date added exists, so no behaviour yet depends
  on which **mode** a row holds (wallpapi-vjs.6 generalises the walk).

## Alternatives considered

**A: at least one interval, then the grid.** The next change after Next or Resume is the first grid point at
least one interval after the press: on 30 seconds, Next at :07 holds until 1:00, then changes with the others.
The chosen picture always gets its full time, never more than two intervals; on 1 day, a Next pressed on
Tuesday morning holds until midnight UTC on Thursday. Recommended by the owner; Cameron chose B, accepting its
shorter first hold.

**C: the spec as written.** Next at :07 changes at :37, 1:07, 1:37: out of step with every unmoved **Display**
for good, which is the defect this ADR fixes.

**D: exactly one interval, then the grid.** Next at :07 changes at :37, then 1:00. Closest to the spec's
words, but the picture after the chosen one gets whatever is left: Next at :29.5 shows a picture for half a
second at :59.5.

**Local midnight as the anchor.** Rejected: daylight saving moves it by an hour twice a year, which breaks the
whole-interval arithmetic.

**One `link_displays` setting as the truth.** Rejected: wallpapi-vjs.4 unlinks one **Display** while the
others stay linked, so a global flag would need per-row state beside it, and a rule for which of the two wins.

**Keep a row's own settings while linked, and restore them on unlink.** Rejected: a **Display** never
unlinked has nothing to restore, so unlinking would need two behaviours, and the desktop would jump to
settings the user may have forgotten.

**Hold a Display back after absence until its next grid point.** Rejected: the operating system may have shown
something else on that monitor meanwhile, and changing at once makes the screen match the row.
