# 36. A static Display shows one chosen Favourite, and the Library page is the Displays' home

Date: 2026-12-06

## Status

Accepted. Builds on ADR 0035: static is a **Display**'s own **mode**, so it lives in the per-Display row that
ADR added. Departs from the desktop manager spec's "Settings gains ... per-Display settings when unlinked"
(Cameron's choice, below). Recorded on wallpapi-vjs.4. Amended by ADR 0037: Show on Display is offered,
and allowed, only on the **Displays** a **Favourite** suits under each one's **Match**.

## Context

The spec gives the Library page a Show on Display button per **Favourite** and a Display map that shows each
**Display**'s **mode**, what it shows and what comes next. It gives static as a **mode**: one chosen
**Favourite**, no **ring**, never advancing. It leaves open what Show on Display does to an unlinked or an
absent **Display**, how a static one leaves static, whether static can be linked, and what the map says when
a **Display** has nothing to show. Until now every **Display** control sat in Settings' Displays article.

## Decision

**The Displays move to the Library page whole (Q0, Cameron, 2026-12-06).** The Display map has Next and
Pause for all, the Link Displays switch, and a card for every remembered **Display**, linked or not: its
number, size and place, a mark when it is not attached, its **mode**, what it shows, what comes next and
when, why when nothing is available, and the controls that fit it. A linked card has Unlink, which copies the
**Linked settings** into that one row; an unlinked one has its own **mode** and interval lists, Next, Pause
or Resume, and Link; a static one has its **mode** list and Link. Settings keeps rotation on or off and the
**Linked settings**' **mode** and interval, with a line pointing to the Library page. Each **Display** has one
home, so a card's Unlink and the lists it reveals sit together. While rotation is off every card still
shows its **mode**, what it shows and what comes next, as the Settings article did, and only the controls
go: there is nothing to press while nothing moves.

**Show on Display on an unlinked Display keeps its interval; on an absent one it is recorded (Q1).** The row
becomes static on that **Favourite**, its paused cleared, and due now. Its own interval stays, so choosing a
rotating **mode** later brings back its pace. A linked **Display** is unlinked alone first. An absent one
shows the **Favourite** on its first **tick** back, and its card and button say "not attached", as ADR 0035
has an absent row wait, settings and all.

**One reason per Display, worked out on read (Q2).** When a **Display** has nothing available the map says
why: no **Favourites** yet; none of them **Available**; a static picture no longer a **Favourite**; a static
**Favourite** not **Available**. Each names its repair. Rotation off is said once for the map, and on each
up next, which then has no time; absence is the mark, not a reason. Nothing is stored: the map walks the
**ring** the **tick** walks. A **Display** that shows nothing yet changes at the next **tick**, paused or
not, so its up next is now.

**A static Display leaves static two ways (Q3).** Choosing a rotating **mode** on its card clears the static
**Favourite**, and its next change is the next grid point (ADR 0035's rule for a change made off the
schedule); it walks on from the static picture. Link, for that **Display** alone or Link Displays for all,
drops its own settings, static included, and puts it on the grid.

**Static is a Display's own mode only (Q4).** It is never one of the **Linked settings**, which would put one
picture on every monitor. A card offers Static only as what a static **Display** already is, so Show on
Display is the one way in, and a hand-made post of it elsewhere is refused as any unlisted choice is.

**Which Displays are attached is kept in memory by the tick.** The **tick** already asks the **Desktop**
every second; it keeps the set it saw, replaced whole, and the map reads it. While rotation is off, before
the first **tick**, and after the **Desktop** refuses to list them, it is unknown, and no card is marked.

## Consequences

- Next and Resume pass over a static **Display** that shows its **Favourite**. One not yet showing it is
  retried, by Next at once and otherwise on its interval's grid.
- A static **Display** keeps what it shows while its **Favourite** is overturned in **History** or its file
  is gone, and shows it once the file is back.
- After a restart the map marks nothing absent until the first **tick**, about a second.
- A **tick** decides a **Display**'s next change from its row as it stands inside the write: static on the
  picture just shown, none; otherwise the next grid point, unless a request moved it meanwhile (vjs.19). A
  Link or a rotating **mode** that lands while a **tick** shows a static **Display** its first picture so
  leaves it walking.
- The Library page is a fifth page on the shell ADR 0014 describes: `library.html`, with the map in
  `display_map.html` and each card in `display_card.html` (formerly Settings' `rotation_controls.html` and
  `rotation_display.html`). `base.css` gains what Pico cannot say for it: the cards (`.display-cards`,
  `.display-card`, `.display-pictures`), the positional layout (`.display-layout`, `.display-box`), the
  **Favourites** grid (`.library-grid`) and the Show on buttons (`.show-on`). ADR 0014's own count of pages
  is left to a ticket that owns it.
- wallpapi-vjs.5's Match narrows the Show on buttons to the **Displays** a **Favourite** suits, and adds a
  reason of its own; the reasons are an enum for that.

## Alternatives considered

**Q0: the spec's split.** Settings keeps Link Displays and the per-Display lists, and the map holds only what
each shows, with Next and Pause. A **Display** unlinked on the map would get its lists on another page, and
Next and Pause would sit on two. The owner recommended moving them whole; Cameron chose it.

**Q1: refuse Show on Display on an unlinked Display, or relink it first.** Neither puts the picture on the
monitor at once. **Offer only attached Displays:** hides a docked monitor's setup until it is plugged in.

**Q2: the tick stores its last failure in the row.** Stored state that goes stale, and a write on a **tick**
that writes nothing when idle. **One generic "nothing available":** does not say what to fix.

**Q3: a separate "stop static" button.** A third way to say what the **mode** list says. **Link Displays
alone:** clears every other **Display**'s own settings to free one.

**Q4: static as a linked mode.** One picture on every monitor.

**Attachment in a column.** A write whenever the attached set changes, on a **tick** that writes nothing
when idle, and stale across a restart for the same second. **A staleness threshold on `last_seen_at`:**
wrong on any interval longer than the threshold, since a **tick** with nothing due writes nothing.
