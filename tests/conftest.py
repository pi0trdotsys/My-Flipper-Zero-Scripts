"""Testy sprawdzają polskie teksty, a CI działa na angielskim systemie: język jest więc ustawiony na stałe."""

import pytest

import sub_analyser


@pytest.fixture(autouse=True)
def polski(monkeypatch):
    monkeypatch.setattr(sub_analyser, "LANG", "pl")
