"""Testy analizatora plików .sub (sub_analyser.py) na syntetycznych sygnałach, bez sprzętu."""

import pytest

import sub_analyser as sa


# ── pomocnicze generatory sygnału ───────────────────────────────────────────
def ppm_frame(bits, pulse=400, short=400, long=1200):
    """Ramka PPM: stały impuls, bit zakodowany w długości przerwy (dłuższa = 1)."""
    raw = []
    for b in bits:
        raw += [pulse, -(long if b == "1" else short)]
    return raw


def ppm_signal(bits, repeats=3, separator=9000, pulse=400):
    """Powtórzone ramki rozdzielone impulsem stop i długą przerwą (separatorem)."""
    raw = []
    for i in range(repeats):
        raw += ppm_frame(bits, pulse=pulse)
        if i < repeats - 1:
            raw += [pulse, -separator]
    return raw


# ── parse_sub ───────────────────────────────────────────────────────────────
def test_parse_sub_reads_header_and_raw_data(tmp_path):
    path = tmp_path / "sig.sub"
    path.write_text(
        "Filetype: Flipper SubGhz RAW File\n"
        "Frequency: 433920000\n"
        "RAW_Data: 400 -400 400 -1200\n"
        "\n"
        "RAW_Data: 400 -9000\n",
        encoding="utf-8",
    )
    meta, raw = sa.parse_sub(str(path))
    assert meta["Frequency"] == "433920000"
    assert meta["Filetype"] == "Flipper SubGhz RAW File"
    assert raw == [400, -400, 400, -1200, 400, -9000]


def test_parse_sub_without_raw_data_returns_empty_raw(tmp_path):
    path = tmp_path / "parsed.sub"
    path.write_text("Protocol: Princeton\nBit: 24\nKey: 00 00 00\n", encoding="utf-8")
    meta, raw = sa.parse_sub(str(path))
    assert raw == []
    assert meta["Protocol"] == "Princeton"


# ── cluster ─────────────────────────────────────────────────────────────────
def test_cluster_splits_short_and_long():
    values = [400] * 10 + [410, 390] + [1200] * 8
    assert sa.cluster(values) == [(400, 12), (1200, 8)]


def test_cluster_ignores_non_positive_and_empty():
    assert sa.cluster([]) == []
    assert sa.cluster([-5, 0]) == []


def test_cluster_drops_rare_outliers():
    values = [400] * 100 + [5000]  # 1/101 < 3 %
    assert sa.cluster(values) == [(400, 100)]


# ── text_histogram ──────────────────────────────────────────────────────────
def test_text_histogram_reports_range_and_count():
    out = sa.text_histogram([100, 200, 300], "IMPULSY", bins=3)
    assert "IMPULSY [100 .. 300 us], n=3" in out
    assert out.count("|") == 3


def test_text_histogram_handles_empty_input():
    assert "brak X" in sa.text_histogram([], "X")


# ── guess_encoding ──────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "pulses, gaps, expected",
    [
        ([(400, 10), (1200, 10)], [(400, 20)], "PWM (bit"),
        ([(400, 20)], [(400, 10), (1200, 10)], "PPM"),
        ([(500, 10), (1000, 10)], [(480, 10), (980, 10)], "Manchester"),
        ([(300, 10), (1500, 10)], [(2000, 10), (6000, 10)], "PWM ze zmienną"[:6]),
        ([(400, 20)], [(400, 20)], "Nierozpoznane"),
    ],
)
def test_guess_encoding(pulses, gaps, expected):
    guess, notes = sa.guess_encoding(pulses, gaps)
    assert guess.startswith(expected) or expected in guess
    assert isinstance(notes, list)
    assert bool(notes) == (expected != "Nierozpoznane")


def test_guess_encoding_reports_length_ratios():
    _, notes = sa.guess_encoding([(400, 5), (1200, 5)], [(400, 10)])
    assert any("Stosunek dlugi/krotki impuls = 3.0" in n for n in notes)


# ── separatory, powtórzenia, preambuła ──────────────────────────────────────
def test_split_gaps_separates_frame_separators():
    gaps = [400, 1200] * 10 + [9000, 9000]
    data, seps = sa.split_gaps(gaps)
    assert seps == [9000, 9000]
    assert len(data) == 20


def test_split_gaps_without_separators():
    data, seps = sa.split_gaps([400, 1200, 400, 1200])
    assert seps == [] and len(data) == 4
    assert sa.split_gaps([]) == ([], [])


def test_find_repeats_counts_frames():
    raw = ppm_signal("10110010", repeats=3)
    count, avg = sa.find_repeats(raw)
    assert count == 3
    assert avg == 9000


def test_find_repeats_single_frame_and_no_gaps():
    assert sa.find_repeats(ppm_frame("1010")) == (1, None)
    assert sa.find_repeats([400, 400]) == (0, None)


def test_find_preamble_detects_leading_sync_pulses():
    raw = []
    for _ in range(5):
        raw += [300, -300]  # preambuła: 5 podobnych impulsów
    for p in (900, 1500, 800, 1600, 700, 1700, 850, 1450, 760, 1520) * 2:
        raw += [p, -400]
    assert sa.find_preamble(raw) == 5  # 5 z 25 impulsów, czyli poniżej progu 30 %


def test_find_preamble_ignores_uniform_ppm_signal():
    assert sa.find_preamble(ppm_signal("10110010", repeats=2)) == 0
    assert sa.find_preamble([400, -400]) == 0


# ── ramki i dekodowanie ─────────────────────────────────────────────────────
def test_split_frames_cuts_on_separators():
    raw = ppm_signal("10110010", repeats=3)
    frames = sa.split_frames(raw)
    assert len(frames) == 3
    assert all(f[0] == (1, 400) for f in frames)


def test_decode_frame_ppm_gap_width():
    raw = ppm_frame("10110010")
    frame = [(1 if v > 0 else 0, abs(v)) for v in raw]
    pc = [(400, 8)]
    gc = [(400, 4), (1200, 4)]
    assert sa.decode_frame(frame, "gap", pc, gc) == "10110010"
    assert sa.decode_frame(frame, "gap", pc, gc, long_is_one=False) == "01001101"


def test_decode_frame_pwm_pulse_width_and_preamble_drop():
    frame = []
    for width in (300, 300, 1000, 300, 1000, 1000):
        frame += [(1, width), (0, 400)]
    pc = [(300, 3), (1000, 3)]
    assert sa.decode_frame(frame, "pulse", pc, [(400, 6)]) == "001011"
    assert sa.decode_frame(frame, "pulse", pc, [(400, 6)], drop_preamble=2) == "1011"


def test_decode_frame_needs_two_clusters():
    frame = [(1, 400), (0, 400)] * 4
    assert sa.decode_frame(frame, "gap", [(400, 4)], [(400, 4)]) is None
    assert sa.decode_frame(frame, "other", [(400, 4)], [(400, 4)]) is None


@pytest.mark.parametrize(
    "bits, expected",
    [
        ("10110010", "B2"),
        ("1011001011110000", "B2 F0"),
        ("101100101", "B2  (+1b: 1)"),
        ("101", "  (+3b: 101)"),
        ("", ""),
    ],
)
def test_bits_to_hex(bits, expected):
    assert sa.bits_to_hex(bits) == expected


def test_full_decode_roundtrip_through_helpers():
    bits = "1011001011110000"
    raw = ppm_signal(bits, repeats=4)
    gaps = [abs(v) for v in raw if v < 0]
    data_gaps, _ = sa.split_gaps(gaps)
    pc, gc = sa.cluster([v for v in raw if v > 0]), sa.cluster(data_gaps)
    assert sa.guess_encoding(pc, gc)[0].startswith("PPM")
    decoded = [sa.decode_frame(f, "gap", pc, gc) for f in sa.split_frames(raw)]
    assert decoded == [bits] * 4


# ── tryb --isolate ──────────────────────────────────────────────────────────
def test_pairs_from_raw_handles_missing_trailing_gap():
    assert sa.pairs_from_raw([400, -800, 500]) == [(400, 800), (500, None)]


def test_isolate_gaps_keeps_only_dominant_transmitter():
    raw = [400, -800, 3000, -700, 410, -1200, 390, -800]
    gaps = sa.isolate_gaps(raw, 400)
    assert gaps == [800, 1200, 800]  # przerwa po impulsie 3000 us (obcy nadajnik) odrzucona


def test_frames_from_gaps_and_decode_gap_frame():
    frame = [400, 1200, 1200, 400, 1200, 400, 400, 1200]
    gaps = frame + [9000] + frame + [9000] + frame
    frames, data_thr, sep_thr, clusters = sa.frames_from_gaps(gaps)
    assert len(frames) == 3 and data_thr == pytest.approx(800)
    assert sep_thr is not None and sep_thr > 1200
    assert sa.decode_gap_frame(frames[0], data_thr) == "01101001"
    assert sa.decode_gap_frame(frames[0], data_thr, long_is_one=False) == "10010110"
    assert sa.decode_gap_frame(frames[0], None) is None


def test_frames_from_gaps_with_one_cluster_returns_input():
    frames, thr, sep, _ = sa.frames_from_gaps([400, 400, 400])
    assert frames == [[400, 400, 400]] and thr is None and sep is None


# ── CLI (main) ──────────────────────────────────────────────────────────────
def write_raw_sub(tmp_path, raw):
    path = tmp_path / "sig.sub"
    path.write_text("Frequency: 433920000\nRAW_Data: " + " ".join(map(str, raw)) + "\n", encoding="utf-8")
    return str(path)


def test_main_decodes_and_prints_hex(tmp_path, monkeypatch, capsys):
    path = write_raw_sub(tmp_path, ppm_signal("1011001011110000", repeats=4))
    monkeypatch.setattr("sys.argv", ["sub_analyser.py", path, "--no-color"])
    sa.main()
    out = capsys.readouterr().out
    assert "PPM" in out and "HEX: B2 F0" in out
    assert "Ramek zdekodowanych: 4 | zgodnych z dominujaca: 4/4" in out


def test_main_reports_parsed_files_without_raw_data(tmp_path, monkeypatch, capsys):
    path = tmp_path / "parsed.sub"
    path.write_text("Filetype: Flipper SubGhz Key File\nProtocol: Princeton\n", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["sub_analyser.py", str(path), "--no-color"])
    sa.main()
    assert "Brak RAW_Data" in capsys.readouterr().out


def test_main_without_arguments_prints_usage_and_exits(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["sub_analyser.py"])
    with pytest.raises(SystemExit) as exc:
        sa.main()
    assert exc.value.code == 1
    assert "sub_analyser.py" in capsys.readouterr().out
