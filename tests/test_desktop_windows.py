"""The Windows **Desktop** against the real `IDesktopWallpaper`. Opt-in by `WALLPAPI_DESKTOP_CONTRACT=1`,
because it changes the wallpaper of whoever runs it; skipped off Windows.

Each test first reads what Windows shows: every **Display**'s file, the fit position, the status and any
slideshow, with its pictures and options. It puts all of that back after, pass or fail. The first test does
only that, so a restore that does not read back equal is seen before anything is shown.

The slideshow's pictures come back from Windows as a COM pointer, which must outlive the call that fetched
it: pytest runs on the main thread, which `comtypes` initialised on import and keeps so until exit.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

import pytest

if sys.platform == "win32":
    from collections.abc import Generator
    from contextlib import contextmanager
    from dataclasses import dataclass

    from comtypes import IUnknown
    from PIL import Image

    from wallpapi.desktop import DesktopError, Display, FitMode
    from wallpapi.desktop_windows import SLIDESHOW, IDesktopWallpaper, WindowsDesktop, using_desktop_wallpaper

    @dataclass(frozen=True)
    class _Shown:
        """What Windows shows, as read before a test changes it."""

        status: int
        slideshow: IUnknown | None
        options: tuple[int, int]
        position: int
        paths: dict[str, str]

        def readable(self) -> tuple[int, tuple[int, int], int, dict[str, str]]:
            """Everything but the slideshow's pointer, which is a new object on every read."""
            return self.status, self.options, self.position, self.paths

    def _read() -> _Shown:
        ids = [display.id for display in WindowsDesktop().displays()]

        def read(wallpaper: IDesktopWallpaper) -> _Shown:
            status = wallpaper.GetStatus()
            options, tick = wallpaper.GetSlideshowOptions()
            return _Shown(
                status=status,
                slideshow=wallpaper.GetSlideshow() if status & SLIDESHOW else None,
                options=(options, tick),
                position=wallpaper.GetPosition(),
                paths={each: wallpaper.GetWallpaper(each) for each in ids},
            )

        return using_desktop_wallpaper(read)

    def _put_back(shown: _Shown) -> None:
        """Each file, then the position, then the slideshow, which a `SetWallpaper` ends."""

        def put_back(wallpaper: IDesktopWallpaper) -> None:
            for display_id, path in shown.paths.items():
                wallpaper.SetWallpaper(display_id, path)
            wallpaper.SetPosition(shown.position)
            if shown.slideshow is not None:
                wallpaper.SetSlideshow(shown.slideshow)
                wallpaper.SetSlideshowOptions(*shown.options)

        using_desktop_wallpaper(put_back)

    @contextmanager
    def _restored() -> Generator[_Shown]:
        before = _read()
        try:
            yield before
        finally:
            _put_back(before)

    def _read_back(before: _Shown) -> tuple[int, tuple[int, int], int, dict[str, str]]:
        """What Windows shows once it has settled: a slideshow put back resumes a moment after the call
        returns, sometimes seconds after (seen on a real boot), so read again until it matches or time is up.
        """
        deadline = time.monotonic() + SETTLE_SECONDS
        while (after := _read().readable()) != before.readable() and time.monotonic() < deadline:
            time.sleep(0.25)
        return after

    def _image(path: Path, colour: str) -> Path:
        Image.new("RGB", (64, 36), colour).save(path)
        return path


CONTRACT = "WALLPAPI_DESKTOP_CONTRACT"

SETTLE_SECONDS = 10.0

# The marker skips off Windows; each test's first line, an assert of the same, is for the type checker,
# which then leaves the Windows-only names alone on other platforms.
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the Windows Desktop")


def _skip_unless_opted_in() -> None:
    if os.environ.get(CONTRACT) != "1":
        pytest.skip(f"changes the real wallpaper: set {CONTRACT}=1 to run it")


def test_what_is_shown_put_back_unchanged_reads_back_as_it_was() -> None:
    assert sys.platform == "win32"
    _skip_unless_opted_in()

    with _restored() as before:
        pass

    assert _read_back(before) == before.readable()


def test_each_display_shows_one_file_then_another_and_the_fit_mode_holds(tmp_path: Path) -> None:
    assert sys.platform == "win32"
    _skip_unless_opted_in()
    desktop = WindowsDesktop()
    first, second = _image(tmp_path / "first.png", "darkred"), _image(tmp_path / "second.png", "navy")

    with _restored() as before:
        displays = desktop.displays()
        assert displays
        assert all(display.width > 0 and display.height > 0 for display in displays)
        for display in displays:
            desktop.show(display.id, first)
            assert desktop.showing(display.id) == str(first)
            desktop.show(display.id, second)
            assert desktop.showing(display.id) == str(second)
        other = FitMode.FIT if desktop.fit_mode() is FitMode.FILL else FitMode.FILL
        desktop.set_fit_mode(other)
        assert desktop.fit_mode() is other

    assert _read_back(before) == before.readable()


def test_a_fresh_thread_lists_the_displays_and_a_refusal_comes_out_as_a_desktop_error(tmp_path: Path) -> None:
    """The rotation calls from its own thread, which never initialised COM; and it retries a refused show.
    Windows refuses a missing file. It does not refuse a monitor id it does not know: it ignores the call."""
    assert sys.platform == "win32"
    _skip_unless_opted_in()
    desktop = WindowsDesktop()
    listed: list[tuple[Display, ...]] = []

    with _restored() as before:
        thread = threading.Thread(target=lambda: listed.append(desktop.displays()))
        thread.start()
        thread.join(timeout=10)
        (first, *_) = listed[0]
        with pytest.raises(DesktopError):
            desktop.show(first.id, tmp_path / "missing.png")

    assert listed == [desktop.displays()]
    assert _read_back(before) == before.readable()
