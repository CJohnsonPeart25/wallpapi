"""Throwaway mutation for wallpapi-vjs.14: a break only Windows sees. Never merged."""

import os


def test_fails_only_on_windows() -> None:
    assert os.name != "nt"
