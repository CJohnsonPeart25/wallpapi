"""The entry point: `uv run python -m wallpapi`, wiring the real dependencies together. Bound to `127.0.0.1`
and single-worker (`--workers N` is N writers and N refill threads). `uv run python -m wallpapi reset-pool`
runs a **Pool reset** instead of serving (ADR 0025); `uv run python -m wallpapi evaluate` prints the
evaluation, optionally against a candidate `--radius`, `--decay` and `--decided` set, and
`uv run python -m wallpapi verify-log` names each **Judgement** that no longer earns its id, both reading
and never writing.
"""

from __future__ import annotations

import argparse
import math
import os
import secrets
import sqlite3
from collections.abc import Callable, Iterable, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import uvicorn
from fastapi import FastAPI
from numpy.typing import NDArray

from wallpapi import evidence_log, settings, storage, workflows
from wallpapi.compose import Modules, compose
from wallpapi.desktop import platform_desktop
from wallpapi.library import DownloadingLibraryWriter
from wallpapi.similarity import DownloadedModel, EmbeddingCache, Embeddings, OnnxClipEmbedder
from wallpapi.taste import evaluation
from wallpapi.taste.clock import SystemClock
from wallpapi.taste.evaluation import (
    Accuracy,
    AllDecided,
    Comparison,
    DecidedSet,
    ExplicitOnly,
    MostRecent,
)
from wallpapi.taste.judgement import Instrument
from wallpapi.taste.rng import SeededRandom
from wallpapi.wallhaven import WallhavenClient
from wallpapi.web.app import create_app

HOST = "127.0.0.1"
DEFAULT_PORT = 8000

MODEL_FILENAME = "clip-vit-b32-vision-quantized.onnx"
"""The image tower's name on disk, under `models/` in the wallpapi home."""


def wallpapi_home() -> Path:
    """Where the **Evidence log**, the **Thumbnail cache** and the model live."""
    configured = os.environ.get("WALLPAPI_HOME")
    return Path(configured) if configured else Path.home() / ".wallpapi"


def build_similarity(root: Path, *, read_only: bool = False) -> Embeddings:
    """The **Similarity provider** (ADR 0013): nothing opened, imported or fetched until its thread asks.
    `read_only` for a command: its store only reads, and creates nothing."""
    model = root / "models" / MODEL_FILENAME
    store = EmbeddingCache(root / "embeddings.db", read_only=read_only)
    return Embeddings(store, OnnxClipEmbedder(model), DownloadedModel(model))


def build_modules(home: Path | None = None) -> Modules:
    """The real modules over the real collaborators. The seed is fresh per boot unless `WALLPAPI_SEED` pins
    it; the Refill draws its own stream from the one after it, the **Line-up** from the one after that, and
    the rotation's random seeds from the next.
    """
    root = wallpapi_home() if home is None else home
    root.mkdir(parents=True, exist_ok=True)
    pinned = os.environ.get("WALLPAPI_SEED")
    seed = int(pinned) if pinned else secrets.randbits(64)
    return compose(
        db_path=root / "wallpapi.db",
        thumbnail_dir=root / "thumbnails",
        wallhaven=WallhavenClient(),
        library_writer=DownloadingLibraryWriter(),
        similarity=build_similarity(root),
        random_source=SeededRandom(seed),
        refill_random_source=SeededRandom(seed + 1),
        lineup_random_source=SeededRandom(seed + 2),
        rotation_random_source=SeededRandom(seed + 3),
        clock=SystemClock(),
        desktop=platform_desktop(),
    )


@dataclass(frozen=True, slots=True)
class Stored:
    """What a reading command reads: a read-only connection to a database at the current schema, and the
    **Similarity provider** over the stored **Embeddings**, which only `evaluate` asks, and only for those."""

    connection: sqlite3.Connection
    embeddings: Embeddings


def open_stored(home: Path | None = None) -> Stored:
    """The database and the stored **Embeddings** in the wallpapi home, opened only to read. Builds no
    modules: nothing is created, migrated or fetched, not even the home. Raises `storage.NotCurrent` for a
    missing database or one at another schema version.
    """
    root = wallpapi_home() if home is None else home
    return Stored(storage.connect_current(root / "wallpapi.db"), build_similarity(root, read_only=True))


def build_app() -> FastAPI:
    """The real app with its background loops. `refill=True` appears here and nowhere else, and nothing
    tests it: lose that line and nothing fills.
    """
    return create_app(build_modules(), refill=True)


def run_server() -> None:
    port = int(os.environ.get("WALLPAPI_PORT", DEFAULT_PORT))
    uvicorn.run(build_app(), host=HOST, port=port)


def main(
    argv: Sequence[str] | None = None,
    *,
    build: Callable[[], Modules] = build_modules,
    read: Callable[[], Stored] = open_stored,
    serve: Callable[[], None] = run_server,
) -> None:
    """Serve, or run the command named; each is safe beside a running server. `reset-pool` builds the modules
    without the background loops, migrating as serving does, and every write takes `BEGIN IMMEDIATE`.
    `evaluate` and `verify-log` build nothing and write nothing: each reads what `read` opens, and a database
    it cannot read as it is, missing or at another schema version, ends it with a message and exit status 1.
    `verify-log` ends with exit status 1 too when any **Judgement** fails.
    """
    parser = argparse.ArgumentParser(prog="wallpapi", description="Serve wallpapi, or run one command.")
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.add_parser(
        "reset-pool",
        help="Empty the Pool and discard the live Batch and Line-up; the refill restocks to the Pool target "
        "size.",
    )
    evaluate = commands.add_parser(
        "evaluate",
        help="Print how well the Score orders what you said, replaying the Evidence log; with a candidate "
        "radius or decay, whether it does better. Reads only.",
    )
    evaluate.add_argument("--radius", type=_radius, help="A candidate Similarity radius, 0 to 1.")
    evaluate.add_argument(
        "--decay", type=_decay, help=f"A candidate Similarity decay, 0 to {settings.MAX_SIMILARITY_DECAY:g}."
    )
    evaluate.add_argument(
        "--decided",
        type=decided_set,
        help="A candidate decided set to score over: all, explicit (the Explicit Verdicts only) or "
        "recent:N (the Wallpapers the most recent N Judgements decided).",
    )
    commands.add_parser(
        "verify-log",
        help="Check that every Judgement in the Evidence log still earns its id, rehashing each from its "
        "rows; name each that does not. Reads only.",
    )
    arguments = parser.parse_args(argv)
    if arguments.command is None:
        serve()
        return
    if arguments.command in ("evaluate", "verify-log"):
        try:
            stored = read()
        except storage.NotCurrent as refused:
            parser.exit(1, _not_current(refused, arguments.command))
        if arguments.command == "verify-log":
            with closing(stored.connection), storage.read_only(stored.connection) as connection:
                verified = evidence_log.verify(connection)
            if not _print_verification(verified):
                raise SystemExit(1)
            return
        with closing(stored.connection):
            evaluated = _evaluate(
                stored, radius=arguments.radius, decay=arguments.decay, decided=arguments.decided
            )
        _print_evaluation(evaluated)
        return
    reset = workflows.reset_pool(build())
    print(f"Pool members removed: {reset.members}")
    print(f"Live Batch discarded: {'yes' if reset.batches_discarded else 'no'}")
    print(f"Live Line-up discarded: {'yes' if reset.lineups_discarded else 'no'}")
    print(f"Thumbnails evicted: {len(reset.eviction.evicted)}")


@dataclass(frozen=True, slots=True)
class _Candidate:
    """A candidate radius, decay and decided set, its accuracy and its paired comparison with the current
    settings, which score over every decided **Wallpaper**."""

    radius: float
    decay: float
    decided: DecidedSet
    accuracy: tuple[Accuracy, ...]
    comparisons: tuple[Comparison, ...]


@dataclass(frozen=True, slots=True)
class _Evaluated:
    """What `evaluate` prints: the current settings' accuracy, a candidate's and the comparison where one was
    given, and how many tested **Wallpapers** had no **Embedding**."""

    radius: float
    decay: float
    current: tuple[Accuracy, ...]
    candidate: _Candidate | None
    tested: int
    unembedded: int


def _not_current(refused: storage.NotCurrent, command: str) -> str:
    """What a reading command says of a database it will not read, and what to do about it, by its name."""
    if refused.version is None:
        return (
            f"No database at {refused.path}, so {command} has nothing to read. {command} creates nothing: "
            "serving wallpapi makes the database.\n"
        )
    found = f"The database at {refused.path} is at schema version {refused.version}"
    if refused.version < storage.SCHEMA_VERSION:
        return (
            f"{found}, and this wallpapi reads version {storage.SCHEMA_VERSION}. {command} migrates nothing: "
            f"stop any older server and serve this wallpapi once to migrate it, then run {command} again.\n"
        )
    return (
        f"{found}, newer than the version {storage.SCHEMA_VERSION} this wallpapi reads: run {command} with "
        "the wallpapi that migrated it.\n"
    )


def _evaluate(
    stored: Stored, *, radius: float | None, decay: float | None, decided: DecidedSet | None
) -> _Evaluated:
    """Replay the **Evidence log** under the current settings and, if any is given, under a candidate
    radius, decay and decided set, each not given the current one, through one read-only snapshot.
    **Similarity** is the stored **Embeddings** alone, as once the model is open (ADR 0024): the model is
    never opened or fetched, nor the fallback asked."""
    with storage.read_only(stored.connection) as connection:
        judgements = evidence_log.judgements(connection)
        current = settings.get(connection)
    embeddings = stored.embeddings

    def similarity(rows: Sequence[str], columns: Sequence[str]) -> NDArray[np.float32]:
        return embeddings.stored_similarities(
            [evidence_log.wallpaper_id(key) for key in rows],
            [evidence_log.wallpaper_id(key) for key in columns],
        )

    baseline = evaluation.replay(
        judgements, similarity, radius=current.similarity_radius, decay=current.similarity_decay
    )
    candidate = None
    if radius is not None or decay is not None or decided is not None:
        radius = current.similarity_radius if radius is None else radius
        decay = current.similarity_decay if decay is None else decay
        decided = evaluation.ALL_DECIDED if decided is None else decided
        replayed = evaluation.replay(judgements, similarity, radius=radius, decay=decay, decided=decided)
        candidate = _Candidate(
            radius,
            decay,
            decided,
            accuracy=evaluation.pairwise_accuracy(replayed),
            comparisons=evaluation.compare(baseline, replayed),
        )
    tested = list(dict.fromkeys(evidence_log.wallpaper_id(key) for each in baseline for key in each.items))
    return _Evaluated(
        radius=current.similarity_radius,
        decay=current.similarity_decay,
        current=evaluation.pairwise_accuracy(baseline),
        candidate=candidate,
        tested=len(tested),
        unembedded=len(embeddings.unembedded(tested)),
    )


def _print_evaluation(evaluated: _Evaluated) -> None:
    print(
        f"Evaluation reading {evaluation.READING_VERSION}: {evaluation.WARM_UP} warm-up Judgements, 95% "
        f"ranges from {evaluation.RESAMPLES} resamples (seed {evaluation.SEED})."
    )
    if not evaluated.current:
        print(
            f"No test Judgements yet: the first {evaluation.WARM_UP} Judgements are warm-up, and only "
            "screens that order two Wallpapers are tested."
        )
        return
    print()
    print(f"Current settings: radius {evaluated.radius:g}, decay {evaluated.decay:g}")
    _print_accuracy(evaluated.current)
    candidate = evaluated.candidate
    if candidate is not None:
        print()
        print(
            f"Candidate: radius {candidate.radius:g}, decay {candidate.decay:g}"
            f"{_decided_words(candidate.decided)}"
        )
        _print_accuracy(candidate.accuracy)
        print()
        print("Candidate minus current")
        _print_comparisons(candidate.comparisons)
    print()
    print(f"Tested Wallpapers with no Embedding: {evaluated.unembedded} of {evaluated.tested}")


def _print_accuracy(accuracy: Sequence[Accuracy]) -> None:
    width = _instrument_width(each.instrument for each in accuracy)
    print(f"{'Instrument':<{width}}  Tests  Accuracy  95% range")
    for each in accuracy:
        print(
            f"{_instrument(each.instrument):<{width}}  {each.judgements:>5}  {each.accuracy:>8.3f}  "
            f"{each.range.low:.3f} to {each.range.high:.3f}"
        )


def _print_comparisons(comparisons: Sequence[Comparison]) -> None:
    width = _instrument_width(each.instrument for each in comparisons)
    spans = [f"{each.range.low:+.3f} to {each.range.high:+.3f}" for each in comparisons]
    span_width = max(len("95% range"), *(len(span) for span in spans))
    print(f"{'Instrument':<{width}}  Tests  Difference  {'95% range':<{span_width}}  Verdict")
    for each, span in zip(comparisons, spans, strict=True):
        print(
            f"{_instrument(each.instrument):<{width}}  {each.judgements:>5}  {each.difference:>+10.3f}  "
            f"{span:<{span_width}}  {each.outcome.value}"
        )


def _decided_words(decided: DecidedSet) -> str:
    """How the candidate line names a decided set, and nothing for every decided **Wallpaper**, as the
    current settings have it."""
    match decided:
        case AllDecided():
            return ""
        case ExplicitOnly():
            return ", decided set Explicit Verdicts only"
        case MostRecent(judgements=n):
            return f", decided set the most recent {n} Judgement{'' if n == 1 else 's'}"


def _instrument(instrument: Instrument) -> str:
    return f"{instrument.name} v{instrument.version}"


def _instrument_width(instruments: Iterable[Instrument]) -> int:
    return max(len("Instrument"), *(len(_instrument(each)) for each in instruments))


def _print_verification(verified: evidence_log.Verification) -> bool:
    """Print what `verify` found, and say whether the log held: every screen earning its id, and no tiles
    without their screen. Those tiles are not a screen checked, so they are counted on a line of their own.
    """
    failures, orphans = verified.failures, verified.orphans
    if not failures and not orphans:
        print(f"Every Judgement in the Evidence log earns its id: {verified.checked} checked.")
        return True
    print(f"{len(failures)} of {verified.checked} Judgements fail{':' if failures else '.'}")
    for failure in failures:
        print(f"  {failure.judgement_id}, recorded {failure.recorded_at}: {failure.reason}")
    if orphans:
        print(f"Judgements with tiles but no screen: {len(orphans)}")
        for orphan in orphans:
            print(f"  {orphan.judgement_id}: {orphan.reason}")
    return False


def _radius(text: str) -> float:
    return _bounded(text, 1.0, "a candidate radius is a number from 0 to 1")


def _decay(text: str) -> float:
    maximum = settings.MAX_SIMILARITY_DECAY
    return _bounded(text, maximum, f"a candidate decay is a number from 0 to {maximum:g}")


def decided_set(text: str) -> DecidedSet:
    """A decided set as `evaluate --decided` and `scripts/bench_draw.py --decided` spell it: `all`,
    `explicit`, or `recent:N` with N a whole number of **Judgements** from 1; else argparse's error."""
    refusal = "a decided set is all, explicit, or recent:N with N a whole number of Judgements from 1"
    if text == "all":
        return AllDecided()
    if text == "explicit":
        return ExplicitOnly()
    prefix, separator, count = text.partition(":")
    if prefix != "recent" or not separator or not count.isdecimal():
        raise argparse.ArgumentTypeError(refusal)
    try:
        return MostRecent(int(count))
    except ValueError:
        raise argparse.ArgumentTypeError(refusal) from None


def _bounded(text: str, maximum: float, refusal: str) -> float:
    """A finite number in `[0, maximum]`, as the setting it stands in for accepts, or argparse's error."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(refusal) from None
    if not math.isfinite(value) or not 0.0 <= value <= maximum:
        raise argparse.ArgumentTypeError(refusal)
    return value


if __name__ == "__main__":
    main()
