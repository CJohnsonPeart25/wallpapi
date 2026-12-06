"""The settings rules, through `settings` alone: a real database, no `compose`. One refusal table across
the fields, what is accepted, a partial update, a restart, and a refusal that writes nothing; and which
**Mixes** can be deleted. What each **Filter** excludes is `test_pool.py`; making and editing **Mixes** is
`test_mix.py`; a new batch size reaching the next **Batch** is `test_batches.py`.
"""

from __future__ import annotations

import itertools
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from wallpapi import pool, settings, storage
from wallpapi.desktop import FitMode
from wallpapi.model import Mix
from wallpapi.settings import (
    DEFAULT_API_CALLS_PER_MINUTE,
    DEFAULT_SHAPES,
    EXPLORE_MIX,
    FIELDS,
    MAX_API_CALLS_PER_MINUTE,
    MAX_BATCH_SIZE,
    MAX_FILTER_PIXELS,
    MAX_POOL_TARGET_SIZE,
    MAX_SIMILARITY_DECAY,
    MIN_BATCH_SIZE,
    REFINE_MIX,
    WALLHAVEN_RATIOS,
    MixForm,
    MixFormRow,
    MixListing,
    Settings,
    SettingsRefused,
    ShapeForm,
    ShapeFormRow,
)
from wallpapi.taste.match import Match
from wallpapi.taste.shape import Shape

Reason = SettingsRefused.Reason

LANDSCAPE = Shape(ratios=("16x9", "21x9"), min_width=2560, min_height=1440)
PORTRAIT = Shape(ratios=("9x16", "10x16"), min_width=1440, min_height=2560)


def update(connection: sqlite3.Connection, **fields: object) -> Settings | SettingsRefused:
    """One `settings.update` in its own write transaction, as the workflows call it."""
    with storage.write(connection) as write:
        return settings.update(write, **fields)


REFUSALS = [
    *[("batch_size", bad, Reason.OUT_OF_RANGE) for bad in ("0", "-1", str(MAX_BATCH_SIZE + 1))],
    *[("batch_size", bad, Reason.NOT_A_NUMBER) for bad in ("eight", "1.5", "")],
    # A Line-up of one compares nothing; more than eight do not fit a screen side by side.
    *[("lineup_size", bad, Reason.OUT_OF_RANGE) for bad in ("0", "1", "9", "-4")],
    *[("lineup_size", bad, Reason.NOT_A_NUMBER) for bad in ("four", "2.5", "")],
    *[("library_path", bad, Reason.EMPTY) for bad in ("", "   ")],
    # Absolute or nothing (invariant 9): a relative path moves with the working directory, and every file
    # written into it is recorded at a path that cannot be found again.
    *[("library_path", bad, Reason.NOT_ABSOLUTE) for bad in ("Wallpapers", "Pictures/wallpapi", ".")],
    # A Pool of none is a page with nothing on it; above the cap, every whole-Pool scan slows for ever.
    *[("pool_target_size", bad, Reason.OUT_OF_RANGE) for bad in ("0", "-1", MAX_POOL_TARGET_SIZE + 1)],
    *[("pool_target_size", bad, Reason.NOT_A_NUMBER) for bad in ("two thousand", "1.5", "")],
    # Above Wallhaven's own 45 is no budget at all; none a minute is a Refill that never runs.
    *[("api_calls_per_minute", bad, Reason.OUT_OF_RANGE) for bad in ("0", "46")],
    *[("api_calls_per_minute", bad, Reason.NOT_A_NUMBER) for bad in ("1.5", "")],
    # The Shapes are one row of JSON; a bad Shape inside it is dropped, so a list of nothing but bad ones is
    # as empty as `[]`, and no Shapes at all is a Pool nothing can enter.
    *[("shapes", bad, Reason.SHAPES_INVALID) for bad in ("", "16x9", '{"ratios": ["16x9"]}', "[")],
    *[
        ("shapes", bad, Reason.EMPTY)
        for bad in ("[]", (), '[{"ratios": ["16:9"], "min_width": 0, "min_height": 0}]')
    ],
    *[("min_favourites", "-1", Reason.OUT_OF_RANGE)],
    *[("min_favourites", bad, Reason.NOT_A_NUMBER) for bad in ("lots", "1e3")],
    *[("similarity_radius", bad, Reason.OUT_OF_RANGE) for bad in ("-0.1", "1.5")],
    # `float()` accepts nan and inf, and a NaN radius would turn the whole Pool Unknown, looking like a
    # broken Similarity provider rather than a bad setting.
    *[("similarity_radius", bad, Reason.NOT_A_NUMBER) for bad in ("wide", "nan")],
    *[("similarity_decay", bad, Reason.OUT_OF_RANGE) for bad in ("-1", str(MAX_SIMILARITY_DECAY + 1))],
    *[("similarity_decay", bad, Reason.NOT_A_NUMBER) for bad in ("fast", "inf")],
    *[("thumbnail_cache_max_mb", "-1", Reason.OUT_OF_RANGE)],
    *[("thumbnail_cache_max_mb", bad, Reason.NOT_A_NUMBER) for bad in ("lots", "0.5", "")],
    *[("active_mix", bad, Reason.ACTIVE_MIX_UNKNOWN) for bad in ("nope", "", "  ")],
    # A choice is one of its list and nothing else: the form only ever posts one, so anything else was typed.
    *[("rotation", bad, Reason.NOT_A_CHOICE) for bad in ("yes", "true", "1", "")],
    # Intervals outside the list would never meet the others on the shared tick.
    *[("rotation_interval", bad, Reason.NOT_A_CHOICE) for bad in ("15", "1800.0", "half an hour", "")],
    *[("rotation_paused", bad, Reason.NOT_A_CHOICE) for bad in ("yes", "true", "1", "")],
    *[("rotation_mode", bad, Reason.NOT_A_CHOICE) for bad in ("journey", "Date added", "")],
    *[("rotation_match", bad, Reason.NOT_A_CHOICE) for bad in ("exact pixels", "Any shape", "loose", "")],
    *[("fit_mode", bad, Reason.NOT_A_CHOICE) for bad in ("tile", "span", "Fill", "center", "")],
]


def test_the_refusal_table_covers_every_field() -> None:
    """A field added to the table without a row here is a rule nobody checked."""
    assert {field.key for field in FIELDS} == {field for field, _, _ in REFUSALS}


@pytest.mark.parametrize(("field", "posted", "reason"), REFUSALS)
def test_an_invalid_value_is_refused_with_a_reason_and_words_and_changes_nothing(
    memory: sqlite3.Connection, field: str, posted: object, reason: SettingsRefused.Reason
) -> None:
    """A refusal, not an exception, so the page has one error branch; and it says which field, in words."""
    before = settings.get(memory)

    refused = update(memory, **{field: posted})

    assert isinstance(refused, SettingsRefused)
    assert (refused.reason, refused.field) == (reason, field)
    assert refused.message and reason.value not in refused.message
    assert settings.get(memory) == before


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        pytest.param({"batch_size": MIN_BATCH_SIZE}, {"batch_size": MIN_BATCH_SIZE}, id="the smallest batch"),
        pytest.param({"batch_size": MAX_BATCH_SIZE}, {"batch_size": MAX_BATCH_SIZE}, id="the largest batch"),
        pytest.param({"lineup_size": "2"}, {"lineup_size": 2}, id="the smallest line-up"),
        pytest.param({"lineup_size": 8}, {"lineup_size": 8}, id="the largest line-up"),
        pytest.param({"pool_target_size": "50"}, {"pool_target_size": 50}, id="a pool target, as text"),
        pytest.param({"api_calls_per_minute": "1"}, {"api_calls_per_minute": 1}, id="the smallest budget"),
        pytest.param({"api_calls_per_minute": "45"}, {"api_calls_per_minute": 45}, id="the largest budget"),
        # Turning a Filter off is setting it to nothing, not a second "enabled" setting.
        pytest.param(
            {"shapes": (Shape(ratios=("16x9",), min_width=0, min_height=0),), "min_favourites": 0},
            {"shapes": (Shape(ratios=("16x9",), min_width=0, min_height=0),), "min_favourites": 0},
            id="zero minimums",
        ),
        pytest.param({"shapes": (LANDSCAPE, PORTRAIT)}, {"shapes": (LANDSCAPE, PORTRAIT)}, id="two shapes"),
        pytest.param(
            {
                "shapes": '[{"ratios": [" 9x16 ", "10x16", "9x16"], "min_width": 1440, "min_height": 2560},'
                ' {"ratios": ["16:9"], "min_width": 0, "min_height": 0},'
                ' {"ratios": ["9x16", "10x16"], "min_width": 1440, "min_height": 2560},'
                ' {"ratios": ["16x9"], "min_width": true, "min_height": 0}]'
            },
            {"shapes": (PORTRAIT,)},
            id="shapes tidied, a bad one and a repeat dropped",
        ),
        pytest.param(
            {"shapes": (Shape(ratios=tuple(sorted(WALLHAVEN_RATIOS)), min_width=0, min_height=0),)},
            {"shapes": (Shape(ratios=tuple(sorted(WALLHAVEN_RATIOS)), min_width=0, min_height=0),)},
            id="every ratio Wallhaven documents",
        ),
        pytest.param(
            {"similarity_radius": "0.7", "similarity_decay": 0},
            {"similarity_radius": 0.7, "similarity_decay": 0.0},
            id="similarity",
        ),
        # Zero is accepted: the cap never evicts an Explicit Verdict, so History still renders.
        pytest.param({"thumbnail_cache_max_mb": "0"}, {"thumbnail_cache_max_mb": 0}, id="no thumbnail cache"),
        pytest.param({"active_mix": " refine "}, {"active_mix": "refine"}, id="a stored mix, trimmed"),
        pytest.param({"rotation": "off"}, {"rotation": False}, id="rotation off, as text"),
        pytest.param({"rotation": True}, {"rotation": True}, id="rotation on, typed"),
        pytest.param({"rotation_interval": "10"}, {"rotation_interval": 10}, id="the shortest interval"),
        pytest.param({"rotation_interval": 86400}, {"rotation_interval": 86400}, id="the longest interval"),
        pytest.param({"rotation_match": "exact"}, {"rotation_match": Match.EXACT}, id="exact pixels"),
        pytest.param({"rotation_match": " any_shape "}, {"rotation_match": Match.ANY_SHAPE}, id="any shape"),
        pytest.param({"fit_mode": "centre"}, {"fit_mode": FitMode.CENTRE}, id="centre"),
    ],
)
def test_a_valid_value_is_saved_typed_and_read_back(
    memory: sqlite3.Connection, fields: dict[str, object], expected: dict[str, object]
) -> None:
    saved = update(memory, **fields)

    assert isinstance(saved, Settings)
    for field, value in expected.items():
        assert getattr(saved, field) == getattr(settings.get(memory), field) == value


def test_a_fresh_database_lines_up_four_and_a_refusal_says_two_to_eight(memory: sqlite3.Connection) -> None:
    """The spec's numbers as literals: four by default, so the bounds and default cannot drift together."""
    refused = update(memory, lineup_size="9")

    assert settings.get(memory).lineup_size == 4
    assert isinstance(refused, SettingsRefused)
    assert refused.message == "Line-up size must be between 2 and 8."


@pytest.mark.parametrize("posted", ["0", "46", "1.5", ""])
def test_a_refused_api_budget_says_its_range(memory: sqlite3.Connection, posted: str) -> None:
    refused = update(memory, api_calls_per_minute=posted)

    assert isinstance(refused, SettingsRefused)
    assert refused.message == "API calls a minute must be a whole number between 1 and 45."


def test_a_fresh_database_budgets_below_wallhavens_own_limit(memory: sqlite3.Connection) -> None:
    """Wallhaven allows 45 a minute per IP address, so the default leaves the rest for anything else on it;
    the ceiling is that same 45, written out because `settings` cannot import `pool`."""
    assert settings.get(memory).api_calls_per_minute == DEFAULT_API_CALLS_PER_MINUTE == 35
    assert MAX_API_CALLS_PER_MINUTE == pool.CALLS_PER_MINUTE


def test_a_database_from_before_the_budget_reads_the_default(memory: sqlite3.Connection) -> None:
    """No migration adds the row: a missing row falls back to its default."""
    memory.execute("DELETE FROM settings WHERE key = 'api_calls_per_minute'")

    assert settings.get(memory).api_calls_per_minute == DEFAULT_API_CALLS_PER_MINUTE


def test_an_unknown_field_is_a_programming_error(memory: sqlite3.Connection) -> None:
    """Not a refusal: no form posts a field the table does not have."""
    with pytest.raises(TypeError, match="revisit_weight"):
        update(memory, revisit_weight="2")


def test_the_library_path_is_saved_without_creating_the_folder(
    memory: sqlite3.Connection, tmp_path: Path
) -> None:
    """The writer creates it on the first **Favourite**; creating it here would litter a folder onto every
    path the user typed and thought better of."""
    chosen = tmp_path / "not-yet"

    assert isinstance(update(memory, library_path=chosen), Settings)

    assert settings.get(memory).library_path == chosen
    assert not chosen.exists()


def test_updating_one_setting_leaves_the_others_alone(memory: sqlite3.Connection, tmp_path: Path) -> None:
    """`None` means "leave this one alone" (ADR 0004), so a form that omits a field does not reset it."""
    chosen = tmp_path / "Wallpapers"
    update(memory, library_path=chosen, shapes=(PORTRAIT,), min_favourites=99)

    update(memory, batch_size=4, shapes=None)

    current = settings.get(memory)
    assert (current.batch_size, current.library_path) == (4, chosen)
    assert (current.shapes, current.min_favourites) == ((PORTRAIT,), 99)


def test_a_refused_update_writes_nothing_at_all(memory: sqlite3.Connection, tmp_path: Path) -> None:
    """Every field is validated before any is written, so a good value beside a bad one does not
    half-apply and then get reported as a failure."""
    update(memory, batch_size=4, library_path=tmp_path / "Wallpapers")
    before = settings.get(memory)

    refused = update(memory, batch_size=2, library_path="Wallpapers", shapes=(PORTRAIT,))

    assert isinstance(refused, SettingsRefused)
    assert settings.get(memory) == before


def test_settings_survive_a_restart(db_path: Path, tmp_path: Path) -> None:
    """A second connection over the file, migrated again, which also proves the seeding migration does not
    stamp the defaults back over what the user chose."""
    chosen = tmp_path / "Wallpapers"
    with closing(storage.connect(db_path)) as first:
        storage.migrate(first)
        update(
            first,
            batch_size=3,
            library_path=chosen,
            shapes=(LANDSCAPE, PORTRAIT),
            min_favourites=250,
        )

    with closing(storage.connect(db_path)) as second:
        storage.migrate(second)
        current = settings.get(second)

    assert (current.batch_size, current.library_path) == (3, chosen)
    assert (current.shapes, current.min_favourites) == ((LANDSCAPE, PORTRAIT), 250)


def test_a_hand_edited_bad_row_reads_as_its_default(memory: sqlite3.Connection) -> None:
    """`get` never refuses, so the settings page still opens to fix the row."""
    seeded = settings.get(memory)
    memory.execute("UPDATE settings SET value = 'lots' WHERE key = 'batch_size'")
    memory.execute("UPDATE settings SET value = '[]' WHERE key = 'shapes'")
    memory.execute("DELETE FROM settings WHERE key = 'min_favourites'")

    assert settings.get(memory) == seeded


def test_the_form_values_are_the_settings_as_text_and_read_back_unchanged(memory: sqlite3.Connection) -> None:
    """What the page shows is what saving it unedited would store: a round trip changes nothing."""
    before = settings.get(memory)

    values = settings.form_values(before)

    assert "active_mix" not in values
    assert isinstance(update(memory, **values), Settings)
    assert settings.get(memory) == before


def test_the_form_is_the_table_grouped_by_section_in_declaration_order() -> None:
    """The page's grouping and order are the table's: a setting in a new section needs no template edit."""
    sections = settings.form_sections()

    assert [(section.heading, [field.key for field in fields]) for section, fields in sections] == [
        (None, ["batch_size", "lineup_size", "library_path"]),
        ("Filters", ["min_favourites"]),
        ("Pool", ["pool_target_size", "api_calls_per_minute"]),
        ("Scoring", ["similarity_radius", "similarity_decay"]),
        ("Thumbnails", ["thumbnail_cache_max_mb"]),
        ("Rotation", ["rotation", "rotation_mode", "rotation_interval", "rotation_match", "fit_mode"]),
    ]
    assert [section.intro is not None for section, _ in sections] == [False, True, False, True, False, True]


def test_every_form_field_says_how_the_form_shows_it() -> None:
    """A step makes a number input, choices a list to pick from; the one free-text setting has neither."""
    steps = {field.key: field.step for field in settings.FORM_FIELDS}
    choices = {field.key for field in settings.FORM_FIELDS if field.choices}

    assert steps == {
        "batch_size": "1",
        "lineup_size": "1",
        "library_path": None,
        "min_favourites": "1",
        "pool_target_size": "1",
        "api_calls_per_minute": "1",
        "similarity_radius": "0.01",
        "similarity_decay": "0.1",
        "thumbnail_cache_max_mb": "1",
        "rotation": None,
        "rotation_mode": None,
        "rotation_interval": None,
        "rotation_match": None,
        "fit_mode": None,
    }
    assert choices == {"rotation", "rotation_mode", "rotation_interval", "rotation_match", "fit_mode"}
    assert all(field.label and field.help for field in settings.FORM_FIELDS)


def test_a_choice_offers_exactly_what_it_accepts_and_stores() -> None:
    """Every option's text parses to a value that stores as the same text, so the list on the page and the
    rule cannot disagree."""
    for field in settings.FORM_FIELDS:
        for text, label in field.choices:
            parsed = field.parse(text)
            assert not isinstance(parsed, SettingsRefused.Reason), f"{field.key} offers {text} and refuses it"
            assert field.text(parsed) == text
            assert label
    assert [label for _, label in Settings.rotation.choices] == ["On", "Off"]


def test_rotation_is_on_by_default_and_intervals_each_divide_the_next() -> None:
    """On, though it touches no **Display** until a **Favourite** is available. Each interval divides the
    next, so **Displays** on any two meet on the shared **tick**."""
    intervals = [int(text) for text, _ in Settings.rotation_interval.choices]

    assert settings.seeds()["rotation"] == "on"
    assert intervals[0] == 10
    assert all(later % earlier == 0 for earlier, later in itertools.pairwise(intervals))
    assert str(Settings.rotation_interval.default) in {text for text, _ in Settings.rotation_interval.choices}


def test_the_match_is_same_ratio_at_least_as_large_and_the_fit_mode_fill_by_default() -> None:
    """The spec's defaults: a picture may shrink to fit but never be blown up, and no black bars unless asked
    for. All four of each are offered, in the spec's order."""
    assert settings.seeds()["rotation_match"] == "at_least"
    assert settings.seeds()["fit_mode"] == "fill"
    assert [text for text, _ in Settings.rotation_match.choices] == [
        "exact",
        "at_least",
        "same_ratio",
        "any_shape",
    ]
    assert [text for text, _ in Settings.fit_mode.choices] == ["fill", "fit", "stretch", "centre"]


def test_the_help_fills_in_the_fields_own_bounds() -> None:
    """Formatted like the refusal, so the hint and the rule cannot disagree."""
    assert Settings.batch_size.hint.startswith(f"Wallpapers per batch, {MIN_BATCH_SIZE} to {MAX_BATCH_SIZE}.")
    assert Settings.similarity_decay.hint.startswith(f"From 0 to {MAX_SIMILARITY_DECAY}.")


@pytest.mark.parametrize(
    ("ratios", "min_width", "min_height", "expected"),
    [
        pytest.param(" 9x16 , 10x16 ,9x16 ", "1440", "2560", PORTRAIT, id="ratios tidied, numbers as text"),
        pytest.param(["16x9", "21x9"], 2560, 1440, LANDSCAPE, id="ratios listed, numbers typed"),
        # Zero is "no minimum" on that axis.
        pytest.param("1x1", 0, 0, Shape(ratios=("1x1",), min_width=0, min_height=0), id="no minimum"),
        pytest.param(
            "16x9",
            MAX_FILTER_PIXELS,
            MAX_FILTER_PIXELS,
            Shape(("16x9",), MAX_FILTER_PIXELS, MAX_FILTER_PIXELS),
            id="the largest minimum",
        ),
        # Wallhaven does not report an unknown `ratios=`, it quietly searches for something else; and a blank
        # field reads as a mistake, so "every ratio" is written as the full list.
        *[
            pytest.param(bad, 0, 0, Reason.SHAPE_RATIOS_INVALID, id=f"ratios {bad!r}")
            for bad in ("", "   ", ",", "16:9", "16x9,widescreen", "4000x3000")
        ],
        pytest.param([], 0, 0, Reason.SHAPE_RATIOS_INVALID, id="no ratios listed"),
        # A negative or more than any display is a typo that empties the Pool.
        *[
            pytest.param("16x9", bad, 0, Reason.SHAPE_RESOLUTION_INVALID, id=f"width {bad!r}")
            for bad in ("-1", MAX_FILTER_PIXELS + 1, "wide", "2560.5", "")
        ],
        *[
            pytest.param("16x9", 0, bad, Reason.SHAPE_RESOLUTION_INVALID, id=f"height {bad!r}")
            for bad in (-1, str(MAX_FILTER_PIXELS + 1), "tall")
        ],
    ],
)
def test_a_shape_is_validated_in_one_place(
    ratios: str | list[str], min_width: int | str, min_height: int | str, expected: Shape | Reason
) -> None:
    """The page's add and edit and the stored list all go through `validated_shape`, so one table holds what
    a **Shape** may be, and its refusal says which of the two inputs is wrong."""
    assert settings.validated_shape(ratios, min_width=min_width, min_height=min_height) == expected


def save_shape(
    connection: sqlite3.Connection, original: Shape | None, ratios: str, min_width: str, min_height: str
) -> Settings | SettingsRefused:
    """One `settings.save_shape` in its own write transaction, `original` posted as the form posts it."""
    with storage.write(connection) as write:
        return settings.save_shape(
            write,
            "" if original is None else settings.shape_key(original),
            ratios=ratios,
            min_width=min_width,
            min_height=min_height,
        )


def remove_shape(connection: sqlite3.Connection, original: Shape) -> Settings | SettingsRefused:
    with storage.write(connection) as write:
        return settings.remove_shape(write, settings.shape_key(original))


def test_a_shape_is_added_last_and_edited_in_its_place(memory: sqlite3.Connection) -> None:
    """List order is the order a wallpaper satisfying two counts for, so an edit keeps the position."""
    (default,) = DEFAULT_SHAPES
    save_shape(memory, None, " 9x16 , 10x16", "1440", "2560")

    edited = save_shape(memory, default, "16x9,21x9", "2560", "1440")

    assert isinstance(edited, Settings)
    assert edited.shapes == (LANDSCAPE, PORTRAIT)
    assert settings.get(memory).shapes == (LANDSCAPE, PORTRAIT)


def test_a_shape_is_removed_and_the_rest_keep_their_order(memory: sqlite3.Connection) -> None:
    update(memory, shapes=(LANDSCAPE, PORTRAIT, *DEFAULT_SHAPES))

    removed = remove_shape(memory, PORTRAIT)

    assert isinstance(removed, Settings)
    assert settings.get(memory).shapes == (LANDSCAPE, *DEFAULT_SHAPES)


@pytest.mark.parametrize(
    ("original", "posted", "reason"),
    [
        pytest.param(None, ("16x9, 21x9", "2560", "1440"), Reason.SHAPE_DUPLICATE, id="added twice"),
        pytest.param(
            PORTRAIT, ("16x9,21x9", "2560", "1440"), Reason.SHAPE_DUPLICATE, id="edited into another"
        ),
        pytest.param(DEFAULT_SHAPES[0], ("16x9", "2560", "1440"), Reason.SHAPE_UNKNOWN, id="edited, gone"),
        pytest.param(
            None, ("16:9", "2560", "1440"), Reason.SHAPE_RATIOS_INVALID, id="a ratio wallhaven lacks"
        ),
        pytest.param(None, ("16x9", "-1", "1440"), Reason.SHAPE_RESOLUTION_INVALID, id="out of range"),
    ],
)
def test_a_refused_shape_says_why_and_changes_nothing(
    memory: sqlite3.Connection, original: Shape | None, posted: tuple[str, str, str], reason: Reason
) -> None:
    update(memory, shapes=(LANDSCAPE, PORTRAIT))

    refused = save_shape(memory, original, *posted)

    assert refused == SettingsRefused(reason=reason, field="shapes")
    assert settings.get(memory).shapes == (LANDSCAPE, PORTRAIT)


@pytest.mark.parametrize(
    ("listed", "removed", "reason"),
    [
        pytest.param((LANDSCAPE,), LANDSCAPE, Reason.SHAPE_LAST, id="the last"),
        pytest.param((LANDSCAPE, PORTRAIT), DEFAULT_SHAPES[0], Reason.SHAPE_UNKNOWN, id="one not listed"),
    ],
)
def test_a_refused_removal_says_why_and_changes_nothing(
    memory: sqlite3.Connection, listed: tuple[Shape, ...], removed: Shape, reason: Reason
) -> None:
    update(memory, shapes=listed)

    assert remove_shape(memory, removed) == SettingsRefused(reason=reason, field="shapes")
    assert settings.get(memory).shapes == listed


def test_an_original_that_is_not_a_shape_is_unknown(memory: sqlite3.Connection) -> None:
    """Only a hand-made post sends one: it names no listed **Shape**, so the refusal is that."""
    with storage.write(memory) as write:
        refused = settings.remove_shape(write, "16x9 2560x1440")

    assert refused == SettingsRefused(reason=Reason.SHAPE_UNKNOWN, field="shapes")


def test_every_shape_refusal_is_in_words_and_the_ratio_one_names_the_ratios_that_work() -> None:
    reasons = (
        Reason.SHAPE_RATIOS_INVALID,
        Reason.SHAPE_RESOLUTION_INVALID,
        Reason.SHAPE_UNKNOWN,
        Reason.SHAPE_DUPLICATE,
        Reason.SHAPE_LAST,
    )
    said = {reason: SettingsRefused(reason=reason, field="shapes").message for reason in reasons}

    assert not any("was refused" in words for words in said.values())
    assert all(ratio in said[Reason.SHAPE_RATIOS_INVALID] for ratio in WALLHAVEN_RATIOS)
    assert str(MAX_FILTER_PIXELS) in said[Reason.SHAPE_RESOLUTION_INVALID]


def test_the_shape_form_shows_each_shape_as_text_and_a_blank_add_row(memory: sqlite3.Connection) -> None:
    """A row posts its **Shape** back as `original`, so an edit names what it replaces."""
    update(memory, shapes=(LANDSCAPE, PORTRAIT))

    form = settings.shape_form(memory)

    assert form == ShapeForm(
        rows=(
            ShapeFormRow(settings.shape_key(LANDSCAPE), "16x9, 21x9", "2560", "1440", removable=True),
            ShapeFormRow(settings.shape_key(PORTRAIT), "9x16, 10x16", "1440", "2560", removable=True),
        ),
        add=BLANK_SHAPE_ROW,
    )
    assert settings.SHAPE_FORM_FIELDS == ("original", "ratios", "min_width", "min_height")


def test_the_last_shape_offers_no_removal(memory: sqlite3.Connection) -> None:
    (row,) = settings.shape_form(memory).rows

    assert not row.removable


@pytest.mark.parametrize(
    ("original", "row"), [pytest.param(PORTRAIT, 1, id="an edit"), pytest.param(None, None, id="an addition")]
)
def test_a_refused_shape_comes_back_where_it_was_typed(
    memory: sqlite3.Connection, original: Shape | None, row: int | None
) -> None:
    update(memory, shapes=(LANDSCAPE, PORTRAIT))
    key = "" if original is None else settings.shape_key(original)
    posted = {"original": key, "ratios": "9x16, tall", "min_width": "1440", "min_height": "2560"}

    form = settings.shape_form(memory, posted)

    typed = ShapeFormRow(key, "9x16, tall", "1440", "2560", removable=original is not None)
    shown = settings.shape_form(memory)
    if row is None:
        assert form == replace(shown, add=typed)
    else:
        assert form == replace(shown, rows=(shown.rows[0], typed))


def test_every_mix_says_whether_it_can_be_deleted(memory: sqlite3.Connection) -> None:
    """**Explore** and **Refine** never, the active **Mix** not while it is active, anything else yes."""
    with storage.write(memory) as write:
        settings.save_mix(write, "duds only", unknown=0, banger=0, dud=100)
        settings.save_mix(write, "night", unknown=10, banger=80, dud=10)
        settings.update(write, active_mix="night")

    assert settings.list_mixes(memory) == (
        MixListing(Mix(name="duds only", unknown=0, banger=0, dud=100), deletable=True),
        MixListing(EXPLORE_MIX, deletable=False),
        MixListing(Mix(name="night", unknown=10, banger=80, dud=10), deletable=False),
        MixListing(REFINE_MIX, deletable=False),
    )


BLANK_SHAPE_ROW = ShapeFormRow(original="", ratios="", min_width="", min_height="", removable=False)

BLANK_ADD_ROW = MixFormRow(name="", unknown="", banger="", dud="", active=False, deletable=False)


def test_the_mix_form_shows_each_stored_mix_as_text_and_a_blank_add_row(memory: sqlite3.Connection) -> None:
    with storage.write(memory) as write:
        settings.save_mix(write, "night", unknown=10, banger=80, dud=10)

    form = settings.mix_form(memory)

    assert form == MixForm(
        rows=(
            MixFormRow(name="explore", unknown="75", banger="20", dud="5", active=True, deletable=False),
            MixFormRow(name="night", unknown="10", banger="80", dud="10", active=False, deletable=True),
            MixFormRow(name="refine", unknown="25", banger="70", dud="5", active=False, deletable=False),
        ),
        add=BLANK_ADD_ROW,
    )
    assert set(settings.MIX_FORM_FIELDS) == {"name", "unknown", "banger", "dud"}


def test_a_refused_mix_post_comes_back_on_the_row_of_the_mix_it_names(memory: sqlite3.Connection) -> None:
    """Fixing one number is not retyping three. The name is matched as `save_mix` would store it, trimmed."""
    posted = {"name": " refine ", "unknown": "30", "banger": "30", "dud": "30"}

    form = settings.mix_form(memory, posted)

    assert form.rows == (
        MixFormRow(name="explore", unknown="75", banger="20", dud="5", active=True, deletable=False),
        MixFormRow(name="refine", unknown="30", banger="30", dud="30", active=False, deletable=False),
    )
    assert form.add == BLANK_ADD_ROW


def test_a_refused_new_mix_comes_back_on_the_add_row(memory: sqlite3.Connection) -> None:
    posted = {"name": "night", "unknown": "10", "banger": "80", "dud": "x"}

    form = settings.mix_form(memory, posted)

    assert form.rows == settings.mix_form(memory).rows
    assert form.add == MixFormRow(
        name="night", unknown="10", banger="80", dud="x", active=False, deletable=False
    )
