"""The Windows **Desktop**: `IDesktopWallpaper`, through `comtypes` (ADR 0033).

Imported only on Windows (`desktop.platform_desktop`); the assert below makes the rest unreachable to a type
checker on any other platform, so `comtypes` need not be installed there.

Each call stands alone, on whatever thread makes it: initialise COM on this thread, create the object, call
it, release the object, uninitialise. A thread that never initialised COM cannot create the object (seen on
Windows 11 from a fresh `threading.Thread`: `CoInitialize has not been called`), and the rotation's thread is
not the one that imported `comtypes`. Holding nothing between calls keeps the adapter stateless, as the
**Desktop** asks. A refused call, from COM or from `ctypes`, comes out as `DesktopError`.
"""

from __future__ import annotations

import sys

assert sys.platform == "win32"

import traceback
from _ctypes import COMError
from collections.abc import Callable
from ctypes import HRESULT, POINTER, byref, c_uint
from ctypes.wintypes import BOOL, DWORD, LPCWSTR, LPWSTR, RECT, UINT
from pathlib import Path
from typing import TYPE_CHECKING, Final

import comtypes
import comtypes.client
from comtypes import COMMETHOD, GUID, IUnknown

from wallpapi.desktop import DesktopError, Display, FitMode


class IDesktopWallpaper(IUnknown):
    """The shell's wallpaper object, declared by hand: no type library ships it, and its vtable needs every
    method in order, used or not. `GetMonitorRECT` takes its rectangle as an in pointer so the call returns
    its success code, because `S_FALSE` there means a detached monitor."""

    _iid_ = GUID("{B92B56A9-8B55-4E14-9A89-0199BBB6F93B}")
    _methods_ = [  # noqa: RUF012 (comtypes reads this class attribute as declared)
        COMMETHOD(
            [], HRESULT, "SetWallpaper", (["in"], LPCWSTR, "monitorID"), (["in"], LPCWSTR, "wallpaper")
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetWallpaper",
            (["in"], LPCWSTR, "monitorID"),
            (["out"], POINTER(LPWSTR), "wallpaper"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetMonitorDevicePathAt",
            (["in"], UINT, "index"),
            (["out"], POINTER(LPWSTR), "monitorID"),
        ),
        COMMETHOD([], HRESULT, "GetMonitorDevicePathCount", (["out"], POINTER(UINT), "count")),
        COMMETHOD(
            [],
            HRESULT,
            "GetMonitorRECT",
            (["in"], LPCWSTR, "monitorID"),
            (["in"], POINTER(RECT), "displayRect"),
        ),
        COMMETHOD([], HRESULT, "SetBackgroundColor", (["in"], DWORD, "color")),
        COMMETHOD([], HRESULT, "GetBackgroundColor", (["out"], POINTER(DWORD), "color")),
        COMMETHOD([], HRESULT, "SetPosition", (["in"], c_uint, "position")),
        COMMETHOD([], HRESULT, "GetPosition", (["out"], POINTER(c_uint), "position")),
        COMMETHOD([], HRESULT, "SetSlideshow", (["in"], POINTER(IUnknown), "items")),
        COMMETHOD([], HRESULT, "GetSlideshow", (["out"], POINTER(POINTER(IUnknown)), "items")),
        COMMETHOD([], HRESULT, "SetSlideshowOptions", (["in"], c_uint, "options"), (["in"], UINT, "tick")),
        COMMETHOD(
            [],
            HRESULT,
            "GetSlideshowOptions",
            (["out"], POINTER(c_uint), "options"),
            (["out"], POINTER(UINT), "tick"),
        ),
        COMMETHOD(
            [], HRESULT, "AdvanceSlideshow", (["in"], LPCWSTR, "monitorID"), (["in"], c_uint, "direction")
        ),
        COMMETHOD([], HRESULT, "GetStatus", (["out"], POINTER(c_uint), "state")),
        COMMETHOD([], HRESULT, "Enable", (["in"], BOOL, "enable")),
    ]

    if TYPE_CHECKING:
        # What comtypes makes of `_methods_`: an out argument becomes the return value, and a call with none
        # returns its success code.
        def SetWallpaper(self, monitor_id: str, wallpaper: str) -> int: ...
        def GetWallpaper(self, monitor_id: str) -> str: ...
        def GetMonitorDevicePathAt(self, index: int) -> str: ...
        def GetMonitorDevicePathCount(self) -> int: ...
        def GetMonitorRECT(self, monitor_id: str, rect: object) -> int: ...
        def SetPosition(self, position: int) -> int: ...
        def GetPosition(self) -> int: ...
        def SetSlideshow(self, items: IUnknown) -> int: ...
        def GetSlideshow(self) -> IUnknown: ...
        def SetSlideshowOptions(self, options: int, tick: int) -> int: ...
        def GetSlideshowOptions(self) -> tuple[int, int]: ...
        def GetStatus(self) -> int: ...


CLSID_DESKTOP_WALLPAPER: Final = GUID("{C2CF3110-460E-4fc1-B9D0-8A1C0C9CC4BD}")

S_FALSE: Final = 1

SLIDESHOW: Final = 0x2
"""`DSS_SLIDESHOW` in `GetStatus`: a slideshow is running."""

POSITIONS: Final = {FitMode.CENTRE: 0, FitMode.STRETCH: 2, FitMode.FIT: 3, FitMode.FILL: 4}
"""`DESKTOP_WALLPAPER_POSITION` for each **FitMode**. Tile (1) and span (5) are Windows' own; wallpapi sets
neither."""


def using_desktop_wallpaper[T](call: Callable[[IDesktopWallpaper], T]) -> T:
    """`call` given a fresh `IDesktopWallpaper` on this thread, released before COM is uninitialised.

    A refusal becomes `DesktopError`. The refusal's traceback frames are cleared first: a frame holding the
    object would release it after `CoUninitialize`, when it may already be gone.
    """
    try:
        # comtypes leaves `flags` unannotated.
        comtypes.CoInitializeEx(comtypes.COINIT_APARTMENTTHREADED)  # pyright: ignore[reportUnknownMemberType]
    except OSError as error:
        raise DesktopError(f"COM would not start on this thread: {error}") from None
    try:
        wallpaper = comtypes.client.CreateObject(CLSID_DESKTOP_WALLPAPER, interface=IDesktopWallpaper)
        try:
            return call(wallpaper)
        finally:
            del wallpaper
    except (COMError, OSError) as error:
        traceback.clear_frames(error.__traceback__)
        raise DesktopError(f"Windows refused a wallpaper call: {error}") from None
    finally:
        comtypes.CoUninitialize()


class WindowsDesktop:
    """Every attached monitor, by device path, which survives a reboot."""

    def displays(self) -> tuple[Display, ...]:
        return using_desktop_wallpaper(_attached)

    def set_fit_mode(self, mode: FitMode) -> None:
        using_desktop_wallpaper(lambda wallpaper: wallpaper.SetPosition(POSITIONS[mode]))

    def show(self, display_id: str, path: Path) -> None:
        using_desktop_wallpaper(lambda wallpaper: wallpaper.SetWallpaper(display_id, str(path)))

    def showing(self, display_id: str) -> str:
        """The file this **Display** shows, as Windows reports it: for reading a show back."""
        return using_desktop_wallpaper(lambda wallpaper: wallpaper.GetWallpaper(display_id))

    def fit_mode(self) -> FitMode | None:
        """How Windows scales every wallpaper now; `None` for tile or span, which wallpapi never sets."""
        position = using_desktop_wallpaper(lambda wallpaper: wallpaper.GetPosition())
        return next((mode for mode, value in POSITIONS.items() if value == position), None)


def _attached(wallpaper: IDesktopWallpaper) -> tuple[Display, ...]:
    """Each monitor Windows knows of, less the detached: on Windows 11 their rectangle comes back `E_FAIL`
    (raised), where the documentation says `S_FALSE`; either, or an empty rectangle, leaves one out."""
    attached: list[Display] = []
    for index in range(wallpaper.GetMonitorDevicePathCount()):
        monitor_id = wallpaper.GetMonitorDevicePathAt(index)
        rect = RECT()
        try:
            found = wallpaper.GetMonitorRECT(monitor_id, byref(rect))
        except COMError:
            continue
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if found == S_FALSE or width <= 0 or height <= 0:
            continue
        attached.append(Display(monitor_id, x=rect.left, y=rect.top, width=width, height=height))
    return tuple(attached)
