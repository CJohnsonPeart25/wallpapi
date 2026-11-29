"""The **Desktop**: the operating system's wallpaper, behind one small interface (ADR 0033).

List the **Displays**, set the fit mode, show one image file on one **Display**. That is all the rotation
asks, so adding a platform is only an adapter. Adapters hold no state, and a show is fire-and-forget: the
last wallpaper stays where it is when wallpapi stops. The OS reads the **Library** file it is handed and
scales it itself; wallpapi prepares no image.

`platform_desktop` chooses the adapter. A platform's adapter is imported only on that platform, so its
bindings (`comtypes` on Windows) are never needed anywhere else.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Display:
    """One monitor as the OS reports it: its id, which survives a reboot (a device path on Windows), and
    its position and pixel size on the virtual desktop, from which its orientation follows."""

    id: str
    x: int
    y: int
    width: int
    height: int


class FitMode(StrEnum):
    """How the OS scales an image whose shape is not its **Display**'s. One for every **Display**: on Windows
    it is a single setting."""

    FILL = "fill"
    FIT = "fit"
    STRETCH = "stretch"
    CENTRE = "centre"


class DesktopError(Exception):
    """The OS refused a call. The rotation leaves that **Display** as it was and tries again next **tick**."""


class Desktop(Protocol):
    """What the rotation needs of the operating system."""

    def displays(self) -> tuple[Display, ...]:
        """Every attached **Display**; a detached one is left out."""
        ...

    def set_fit_mode(self, mode: FitMode) -> None:
        """Scale every **Display**'s wallpaper this way."""
        ...

    def show(self, display_id: str, path: Path) -> None:
        """Make the image file at `path` this **Display**'s wallpaper."""
        ...


class NoDesktop:
    """A platform with no adapter yet: it reports no **Displays**, so the rotation never shows anything."""

    def displays(self) -> tuple[Display, ...]:
        return ()

    def set_fit_mode(self, mode: FitMode) -> None:
        del mode

    def show(self, display_id: str, path: Path) -> None:
        raise DesktopError(f"no Desktop on this platform to show {path} on {display_id}")


def platform_desktop() -> Desktop:
    """This platform's adapter: Windows' `IDesktopWallpaper`, or none."""
    if sys.platform == "win32":
        from wallpapi.desktop_windows import WindowsDesktop

        return WindowsDesktop()
    return NoDesktop()
