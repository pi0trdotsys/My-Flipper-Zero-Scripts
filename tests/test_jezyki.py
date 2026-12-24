"""Każdy tekst analizatora jest po polsku i po angielsku."""

import ast
import re
from pathlib import Path

import pytest

import sub_analyser as sa

DRZEWO = ast.parse(Path(sa.__file__).read_text(encoding="utf-8"))
# wspólne w obu językach: opcje, nazwy pól, zapis wyniku
WSPOLNE = {"us x", "BIN: ", "HEX: ", "separator", "], n=", " us", "us", "[", "] ", "b: ", "n=", "x", "m", "—",
           "      - ", "  >>> ", "        python3 ", '" --isolate', "    python3 "}


def teksty(wezel):
    return [n.value for n in ast.walk(wezel) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def wywolania_tr():
    return [n for n in ast.walk(DRZEWO) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr"]


def test_kazde_tr_ma_dwa_rozne_teksty():
    pary = wywolania_tr()
    assert len(pary) > 40
    for w in pary:
        assert len(w.args) == 2, ast.unparse(w)
        assert ast.unparse(w.args[0]) != ast.unparse(w.args[1]), ast.unparse(w)
        assert all("".join(teksty(a)).strip() or isinstance(a, ast.Name) for a in w.args), ast.unparse(w)


def test_nic_nie_jest_drukowane_poza_tr():
    w_tr = {id(n) for w in wywolania_tr() for n in ast.walk(w)}
    zle = []
    for w in ast.walk(DRZEWO):
        nazwa = getattr(getattr(w, "func", None), "attr", getattr(getattr(w, "func", None), "id", ""))
        if not isinstance(w, ast.Call) or nazwa not in {"print", "set_xlabel", "set_ylabel", "xlabel", "ylabel"}:
            continue
        for n in ast.walk(w):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in w_tr:
                if re.search(r"[a-z]{3}", n.value, re.I) and not any(s.strip() and s.strip() in n.value for s in WSPOLNE):
                    zle.append(n.value)
    assert not [z for z in zle if z not in {"Frequency", "Preset", "Protocol", "join", "pulse", "gap"}]


@pytest.mark.parametrize("srodowisko, jezyk", [
    ({"LANG": "pl_PL.UTF-8"}, "pl"), ({"LANG": "en_US.UTF-8"}, "en"), ({"LANG": "de_DE.UTF-8"}, "en"),
    ({"LANG": "en_US.UTF-8", "SUB_LANG": "pl"}, "pl"), ({"LANG": "pl_PL.UTF-8", "SUB_LANG": "en"}, "en"),
])
def test_wybor_jezyka(monkeypatch, srodowisko, jezyk):
    for k in ("SUB_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(k, raising=False)
    for k, v in srodowisko.items():
        monkeypatch.setenv(k, v)
    assert sa.pick_language() == jezyk


@pytest.mark.parametrize("opcje", [[], ["--isolate"], ["--invert"]])
def test_angielski_raport_nie_ma_polskich_slow(monkeypatch, capsys, opcje):
    plik = next(Path(sa.__file__).parent.glob("Manta*.sub"))
    monkeypatch.setattr(sa, "LANG", "en")
    monkeypatch.setattr(sa.sys, "argv", ["sub_analyser.py", str(plik), "--no-color", *opcje])
    sa.main()
    raport = capsys.readouterr().out
    assert "Frame structure" in raport
    assert not re.search(r"impuls|przerw|ramek|ramki|klast|zgod|dlug|krotk|separator ramek", raport.replace(str(plik), ""))
