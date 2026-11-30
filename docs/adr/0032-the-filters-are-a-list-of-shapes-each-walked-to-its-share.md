# 32. The Filters are a list of Shapes, each walked to its share

Date: 2026-11-29

## Status

Accepted. Amends ADR 0005: the **Filters**' one minimum resolution and one ratio list become a list of
**Shapes**; the **Pool target size** is split across them; a random walk is per **Shape**, and an empty page
spends the **Shape** rather than starting a fresh seed. Builds on ADR 0022: a **Lookalike search** carries
the walkable **Shapes** together, and its turns stand as ADR 0022 has them. The even share walked to and
"spent until a restart" are interim, both to be replaced by wallpapi-vjs.9 ("When a Shape runs dry").
Recorded on wallpapi-vjs.8.

## Context

A portrait monitor needs portrait **Wallpapers**, and the **Filters** held one minimum resolution and one
ratio list: a 1440x2560 portrait fails a 2560x1440 landscape minimum. The spec (stories 54-58) asks for
several **Shapes**, each a set of Wallhaven ratios with its own minimum resolution, sharing the one **Pool**.
Wallhaven takes one `atleast` per search, so no one search can ask for two **Shapes** exactly.

## Decision

**A Shape is Wallhaven ratios with a minimum width and height; the Filters are a list of them, plus SFW and
the minimum favourites.** A **Wallpaper** enters the **Pool** when it satisfies any one **Shape**. The one
rule, its ratio band (`RATIO_TOLERANCE`) and "which **Shape** a size counts for" are `taste/shape.py`, pure,
so the **Pool**, the stock count and vjs.5's Match share them. Every listed **Shape** is in use: there is no
enabled flag, and removing the last one is refused.

**Stored as one `settings` row, `shapes`, a JSON list.** `Settings` stays the one typed view of the
settings, so `pool.admit` and `pool.prune` keep their signatures and the prune still follows every settings
save. Migration 19 builds one **Shape** from the three old rows (`min_width`, `min_height`,
`allowed_ratios`), a refused or missing part taking its old default, and deletes them.

**A member counts for the first Shape it satisfies, in list order.** The counts are a partition summing to
the **Pool**'s size, so while the **Pool** is below target some **Shape** is below its share. They are
derived on every step (`pool.stock`), never stored: a stored **Shape** would go stale on an edit, and a
like: result has no single **Shape**.

**The Pool target size is split evenly, the remainder to the first Shapes.** A **Shape** below its share is
walked. Admission never reads the shares: a like: result or a size satisfying two **Shapes** is admitted on
the **Filters** alone and may take a **Shape** past its share; the target still caps the whole **Pool**.
vjs.9 turns the share into a ceiling: a **Shape** whose random walk has come back empty, resting until the
next day, is the one that cannot fill its share, which goes to the others, and Settings will show each
**Shape**'s stock and suggest a lower minimum resolution for one that has run dry (spec, 300-303).

**Each Shape has its own random walk, and they take turns.** ADR 0022's strict alternation of random and
like: steps stays the outer turn. A random step goes to the next walkable **Shape** after the last one
walked, in list order, and searches with that **Shape**'s own `atleast` and `ratios`. Walkable is: below its
share, and not spent; at target nothing is. Walks are keyed by the **Shape**'s value, so an edited
**Shape** starts on a fresh seed with no signal needed; a **Shape** that reaches its share ends its walk,
the per-**Shape** form of ADR 0005's "a walk ends when the **Pool** reaches target".

**An empty page spends the Shape.** A random walk that reaches an empty page while its **Shape** is below
share has seen everything Wallhaven has of that **Shape**, so the **Shape** is spent: not searched until the
server restarts, the **Shape** is edited, or a **Pool reset** is made from the page. When nothing is
walkable the refill idles as it does at target, a cancellable wait and no API call, so the **Pool** comes to
rest below target rather than repeating a search that finds nothing.

- A **Pool reset** purges what a spent **Shape** had, so its tail calls `Refill.start_afresh()`, which
  clears every walk and spent mark. The request thread sets a lock-guarded flag that the refill thread
  consumes at its next look, so a step in flight, which writes its page's outcome afterwards, cannot spend
  the **Shape** again after the reset.
- The `reset-pool` command beside a running server cannot reach that server's refill: a restart is still
  needed there.
- vjs.9 replaces "spent" with a rest until the next day, which ends both of the above.

**A Lookalike search carries every walkable Shape at once**: `atleast` the smallest width and height among
them, `ratios` their ratios in list order. The local check sorts the results into **Shapes**. One like:
search a turn keeps ADR 0022's cost and turns; a spent **Shape** is left out, its random walk having seen
every **Wallpaper** of its kind. A like: walk keeps its page when the walkable **Shapes** change under it: it
is at most three relevance-sorted pages.

**The Settings page edits the Shapes by plain form posts**, one form a **Shape** and an add row, like the
**Mixes**. A **Shape** saved or removed prunes the **Pool** in the same transaction (ADR 0005), which changes
the **Pool reset** section's count, so the whole page comes back rather than a fragment.

## Consequences

- **The Pool can rest below target.** Until vjs.9 a spent **Shape**'s share stays empty, and the refill
  indicator, which compares the **Pool**'s size to its target, says it is refilling while it idles. A
  one-off empty page from Wallhaven spends a **Shape** until one of the three things above.
- **Overlapping Shapes skew the counts.** A size satisfying two **Shapes** counts for the first, so the
  second may stay below its share and keep searching for what the first already holds.
- **Settings shows no stock per Shape yet**: `pool.stock` is there for vjs.9's.

## Alternatives considered

- **A `shapes` table, like `mixes`.** `Settings` would no longer carry the **Filters**, `admit` and `prune`
  would grow a parameter, and nothing needs a row id: an edit names the **Shape** by its value.
- **An enabled flag.** A third state the spec never defines: does a disabled **Shape** still admit, and keep
  its stock?
- **A like: walk per Shape, or in the subject's own Shape.** Per **Shape** multiplies the like: calls, and
  with as many groups as **Shapes** the two turns alias, one taste always searched in one **Shape**. The
  subject's own **Shape** gives a portrait **Shape** no **Banger** stock until a portrait **Favourite**
  exists.
- **Walk state by list position.** An edit would carry a seed into another query.
- **The largest shortfall first.** It fills one **Shape** before the next starts; that is not turns.
- **An htmx swap of the Shapes section.** It would leave the **Pool reset** count stale without an
  out-of-band swap.
