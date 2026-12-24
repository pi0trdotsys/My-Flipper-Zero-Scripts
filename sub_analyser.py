#!/usr/bin/env python3
"""
sub_analyser.py - a local analyser of .sub files from the Flipper Zero.

It does what `rtl_433 -A` does, but offline and with the standard library only:
  1. parses the .sub file (RAW or parsed),
  2. builds a histogram of pulse and gap lengths,
  3. groups them into "short/long",
  4. guesses the encoding (PWM / PPM / Manchester),
  5. finds the preamble and repeated frames,
  6. DECODES the frame to bits (BIN + HEX) and checks that the repetitions agree,
  7. draws the signal if you ask for it (matplotlib, when installed).

Usage:
    python3 sub_analyser.py signal.sub
    python3 sub_analyser.py signal.sub --isolate   # several transmitters in one capture:
                                                   # locks on to the dominant pulse and decodes its PPM
    python3 sub_analyser.py signal.sub --plot      # histogram of lengths on a LOG scale (pip3 install matplotlib)
    python3 sub_analyser.py signal.sub --waveform  # also the raw signal over time
    python3 sub_analyser.py signal.sub --invert    # reverse the meaning of bits (long=0)
    python3 sub_analyser.py signal.sub --no-color  # no ANSI colours

It works on Windows too (use `py` instead of `python3`).
matplotlib is OPTIONAL: the text report and the decoding work without it.

Compare the decoded HEX with the output of `rtl_433 -A` for the same sensor:
the same bits from two independent receivers mean a reliable reading.
"""

import locale
import os
import re
import sys
from collections import Counter

HELP_PL = """
sub_analyser.py — lokalny analizator plikow .sub z Flipper Zero.

Robi to, co `rtl_433 -A`, ale offline i na samym stdlib:
  1. parsuje .sub (RAW albo parsed),
  2. buduje histogram dlugosci impulsow i przerw,
  3. klastruje je na "krotki/dlugi",
  4. zgaduje kodowanie (PWM / PPM / Manchester),
  5. wykrywa preambule i powtorzenia ramki,
  6. DEKODUJE ramke do bitow (BIN + HEX) i sprawdza zgodnosc powtorzen,
  7. opcjonalnie rysuje przebieg (matplotlib, jesli dostepny).

Uzycie (macOS / M1 Pro):
    python3 sub_analyser.py sygnal.sub
    python3 sub_analyser.py sygnal.sub --isolate   # gdy w przechwycie jest kilka nadajnikow:
                                                  # blokuje sie na dominujacym impulsie i dekoduje jego PPM
    python3 sub_analyser.py sygnal.sub --plot      # histogram dlugosci w skali LOG (pip3 install matplotlib)
    python3 sub_analyser.py sygnal.sub --waveform  # dodatkowo surowy przebieg w czasie
    python3 sub_analyser.py sygnal.sub --invert    # odwroc konwencje bitow (dlugi=0)
    python3 sub_analyser.py sygnal.sub --no-color  # bez ANSI

Ten sam plik dziala tez na Windows (uzyj `py` zamiast `python3`).
matplotlib jest OPCJONALNY — bez niego dziala cala analiza tekstowa i dekodowanie.

Workflow na M1 Pro: zdekodowany HEX ustaw obok wyjscia `rtl_433 -A` na tym
samym czujniku — te same bity z dwoch niezaleznych odbiornikow = pewny odczyt.
"""


# ---------- jezyk ----------

def pick_language():
    """pl na polskim systemie, en na kazdym innym; SUB_LANG=pl|en wygrywa."""
    forced = os.environ.get("SUB_LANG", "").lower()
    if forced in ("pl", "en"):
        return forced
    env = next((v for v in map(os.environ.get, ("LC_ALL", "LC_MESSAGES", "LANG")) if v), "")
    if not env:
        env = locale.getlocale()[0] or ""  # Windows nie ustawia LANG
    return "pl" if env.lower().startswith(("pl", "polish")) else "en"


LANG = pick_language()


def tr(pl, en):
    return pl if LANG == "pl" else en


# ---------- parsowanie pliku .sub ----------

def parse_sub(path):
    """Zwraca (meta, raw) gdzie meta to dict naglowka, raw to lista intow (us)."""
    meta, raw = {}, []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("RAW_Data:"):
                raw += [int(x) for x in re.findall(r"-?\d+", line.split(":", 1)[1])]
            elif ":" in line and not line.startswith("RAW_Data"):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    return meta, raw


# ---------- proste klastrowanie 1D (bez numpy) ----------

def cluster(values, rel_gap=1.8, min_share=0.03):
    """
    Grupuje dodatnie czasy trwania w klastry.
    Nowy klaster zaczyna sie, gdy kolejna wartosc jest > rel_gap * srednia biezacego.
    Klastry ponizej min_share udzialu sa odrzucane jako szum/wyjatki.
    Zwraca liste (srodek, liczebnosc) posortowana rosnaco po srodku.
    """
    vals = sorted(v for v in values if v > 0)
    if not vals:
        return []
    clusters = [[vals[0]]]
    for v in vals[1:]:
        cur = clusters[-1]
        mean = sum(cur) / len(cur)
        if v > rel_gap * mean:
            clusters.append([v])
        else:
            cur.append(v)
    total = len(vals)
    out = []
    for c in clusters:
        if len(c) / total >= min_share:
            out.append((round(sum(c) / len(c)), len(c)))
    return sorted(out)


# ---------- histogram tekstowy ----------

def text_histogram(values, label, bins=12, width=40):
    vals = [v for v in values]
    if not vals:
        return tr(f"  (brak {label})", f"  (no {label})")
    lo, hi = min(vals), max(vals)
    span = max(hi - lo, 1)
    counts = Counter()
    for v in vals:
        idx = min(bins - 1, int((v - lo) / span * bins))
        counts[idx] += 1
    peak = max(counts.values())
    lines = [f"  {label} [{lo} .. {hi} us], n={len(vals)}"]
    for i in range(bins):
        c = counts.get(i, 0)
        bar = "#" * round(c / peak * width) if peak else ""
        edge_lo = round(lo + span * i / bins)
        edge_hi = round(lo + span * (i + 1) / bins)
        lines.append(f"    {edge_lo:>6}-{edge_hi:<6} | {bar} {c}")
    return "\n".join(lines)


# ---------- zgadywanie kodowania ----------

def guess_encoding(pulse_clusters, gap_clusters):
    np_, ng = len(pulse_clusters), len(gap_clusters)

    def ratio(cl):
        if len(cl) >= 2:
            return round(cl[-1][0] / cl[0][0], 2)
        return None

    notes = []
    if np_ >= 2 and ng <= 1:
        guess = tr("PWM (bit = szerokosc IMPULSU)", "PWM (bit = PULSE width)")
        notes.append(tr("Impulsy maja 2+ dlugosci, przerwy ~stale -> dane w czasie 'high'.", "Pulses have 2+ lengths, gaps are ~constant -> the data is in the 'high' time."))
    elif ng >= 2 and np_ <= 1:
        guess = tr("PPM / gap-width (bit = szerokosc PRZERWY)", "PPM / gap-width (bit = GAP width)")
        notes.append(tr("Przerwy maja 2+ dlugosci, impulsy ~stale -> dane w czasie 'low'. Typowe dla tanich czujnikow 433.", "Gaps have 2+ lengths, pulses are ~constant -> the data is in the 'low' time. Typical of cheap 433 sensors."))
    elif np_ >= 2 and ng >= 2:
        ps, gs = pulse_clusters[0][0], gap_clusters[0][0]
        if abs(ps - gs) / max(ps, gs) < 0.35:
            guess = tr("Manchester / bi-phase (prawdopodobnie)", "Manchester / bi-phase (probably)")
            notes.append(tr("Impulsy i przerwy o zblizonych, powtarzalnych dlugosciach -> kodowanie zboczem.", "Pulses and gaps have similar, repeating lengths -> edge encoding."))
        else:
            guess = tr("PWM ze zmienna przerwa (lub protokol zlozony)", "PWM with a variable gap (or a complex protocol)")
            notes.append(tr("Zarowno impulsy jak i przerwy zmienne -> mozliwy PWM z gap-guardem albo hybryda.", "Both pulses and gaps vary -> possibly PWM with a guard gap, or a hybrid."))
    else:
        guess = tr("Nierozpoznane (pojedyncza dlugosc obu) — sprawdz probkowanie / za krotki fragment", "Not recognized (one length of both) — check the sampling, or the capture is too short")
    r_p, r_g = ratio(pulse_clusters), ratio(gap_clusters)
    if r_p:
        notes.append(tr(f"Stosunek dlugi/krotki impuls = {r_p}", f"Long/short pulse ratio = {r_p}"))
    if r_g:
        notes.append(tr(f"Stosunek dluga/krotka przerwa = {r_g}", f"Long/short gap ratio = {r_g}"))
    return guess, notes


# ---------- preambula i powtorzenia ----------

def split_gaps(gaps, jump=5.0):
    """
    Rozdziela przerwy danych od separatorow miedzyramkowych.
    Separator to przerwa DUZO wieksza (>= jump x) od dluzszej przerwy danych —
    a nie po prostu wieksza od mediany (to gubilo dlugie przerwy w PPM).
    Zwraca (przerwy_danych, przerwy_separatory).
    """
    if not gaps:
        return [], []
    gc = cluster(gaps)  # klastry rosnaco po srodku
    if len(gc) <= 1:
        return list(gaps), []
    # szukaj od gory najwyzszego skoku >= jump miedzy sasiednimi klastrami
    sep_thr = None
    for i in range(len(gc) - 1, 0, -1):
        if gc[i][0] >= jump * gc[i - 1][0]:
            sep_thr = (gc[i][0] + gc[i - 1][0]) / 2
            break
    if sep_thr is None:
        return list(gaps), []
    data = [g for g in gaps if g < sep_thr]
    sep = [g for g in gaps if g >= sep_thr]
    return data, sep


def find_repeats(raw):
    """Separatory miedzyramkowe rozdzielaja powtorzenia ramki."""
    gaps = [abs(v) for v in raw if v < 0]
    if not gaps:
        return 0, None
    _, big = split_gaps(gaps)
    if not big:
        return 1, None
    return len(big) + 1, round(sum(big) / len(big))


def find_preamble(raw, tol=0.3):
    """
    Liczy poczatkowy ciag podobnych impulsow (preambula/sync).
    UWAGA: gdy wszystkie impulsy sa stalej dlugosci (typowe dla PPM),
    caly sygnal wygladalby jak 'preambula' — dlatego jesli run obejmuje
    wiecej niz ~30% impulsow, uznajemy go za brak wyraznej preambuly.
    """
    pulses = [v for v in raw if v > 0]
    if len(pulses) < 4:
        return 0
    first = pulses[0]
    n = 0
    for p in pulses:
        if abs(p - first) / first <= tol:
            n += 1
        else:
            break
    if n >= 4 and n <= 0.3 * len(pulses):
        return n
    return 0


# ---------- dekodowanie bitow ----------

def split_frames(raw):
    """Dzieli surowy sygnal na ramki po separatorach miedzyramkowych.
    Zwraca liste ramek; kazda to lista (poziom, czas_us), level 1=impuls, 0=przerwa."""
    gaps = [abs(v) for v in raw if v < 0]
    _, sep = split_gaps(gaps)
    sep_min = min(sep) if sep else None
    frames, cur = [], []
    for v in raw:
        if v < 0 and sep_min is not None and abs(v) >= sep_min:
            if cur:
                frames.append(cur)
                cur = []
        else:
            cur.append((1 if v > 0 else 0, abs(v)))
    if cur:
        frames.append(cur)
    return [f for f in frames if len(f) >= 4]


def decode_frame(frame, encoding, pc, gc, long_is_one=True, drop_preamble=0):
    """Zamienia jedna ramke na ciag bitow wg wykrytego kodowania.
    PWM -> bit z dlugosci impulsu; PPM -> bit z dlugosci przerwy."""
    if encoding == "pulse" and len(pc) >= 2:
        thr = (pc[0][0] + pc[-1][0]) / 2
        stream = [dur for lvl, dur in frame if lvl == 1]
    elif encoding == "gap" and len(gc) >= 2:
        thr = (gc[0][0] + gc[-1][0]) / 2
        stream = [dur for lvl, dur in frame if lvl == 0]
    else:
        return None
    stream = stream[drop_preamble:]
    bits = []
    for d in stream:
        one = d > thr
        bits.append("1" if (one == long_is_one) else "0")
    return "".join(bits)


def bits_to_hex(bits):
    out = []
    for i in range(0, len(bits) - 7, 8):
        out.append(f"{int(bits[i:i+8], 2):02X}")
    tail = bits[len(out) * 8:]
    return " ".join(out) + (f"  (+{len(tail)}b: {tail})" if tail else "")


# ---------- tryb izolacji jednego sygnalu (--isolate) ----------

def pairs_from_raw(raw):
    """Buduje pary (impuls, przerwa) z naprzemiennego ciagu RAW (odporne na drobne luki)."""
    pairs, i, n = [], 0, len(raw)
    while i < n:
        if raw[i] > 0:
            g = -raw[i + 1] if (i + 1 < n and raw[i + 1] < 0) else None
            pairs.append((raw[i], g))
            i += 2 if g is not None else 1
        else:
            i += 1
    return pairs


def isolate_gaps(raw, dom_center, tol=0.35):
    """Zostawia przerwy nastepujace TYLKO po impulsach ~ dom_center (jeden nadajnik).
    Odrzuca obce sygnaly o innej szerokosci impulsu."""
    return [g for p, g in pairs_from_raw(raw)
            if g is not None and abs(p - dom_center) / dom_center <= tol]


def frames_from_gaps(gaps):
    """Z ciagu przerw jednego sygnalu wydziela 2 klastry danych + separator ramek.
    Separator = najwyzszy klaster, jesli >=2x wiekszy od drugiego i wyraznie rzadszy.
    Zwraca (ramki, prog_danych, prog_separatora, klastry)."""
    gc = cluster(gaps)
    if len(gc) < 2:
        return [gaps], None, None, gc
    sep_thr = None
    if len(gc) >= 3 and gc[-1][0] >= 2.0 * gc[-2][0] and gc[-1][1] < 0.7 * gc[-2][1]:
        sep_thr = (gc[-1][0] + gc[-2][0]) / 2
        data_clusters = gc[:-1]
    else:
        data_clusters = gc
    data_thr = ((data_clusters[0][0] + data_clusters[-1][0]) / 2
                if len(data_clusters) >= 2 else None)
    frames, cur = [], []
    for g in gaps:
        if sep_thr is not None and g >= sep_thr:
            if cur:
                frames.append(cur)
                cur = []
        else:
            cur.append(g)
    if cur:
        frames.append(cur)
    return [f for f in frames if len(f) >= 4], data_thr, sep_thr, gc


def decode_gap_frame(frame, data_thr, long_is_one=True):
    if data_thr is None:
        return None
    return "".join("1" if ((g > data_thr) == long_is_one) else "0" for g in frame)


# ---------- histogram log (matplotlib) ----------

def _logspace(lo, hi, n):
    import math
    lo = max(lo, 1)
    a, b = math.log10(lo), math.log10(hi if hi > lo else lo * 10)
    return [10 ** (a + (b - a) * i / n) for i in range(n + 1)]


def plot_log_hist(pulses, gaps, pc, gc, path, iso_center=None, sep_thr=None):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print(tr("\n  [matplotlib niedostepny — pomijam wykres. Zainstaluj: pip3 install matplotlib]", "\n  [matplotlib is not installed, skipping the chart. Install it: pip3 install matplotlib]"))
        return
    fig, axes = plt.subplots(2, 1, figsize=(10, 6))
    panels = [(axes[0], [x for x in pulses if x > 0], pc, tr("impulsy (high)", "pulses (high)"), "#3b82f6"),
              (axes[1], [x for x in gaps if x > 0], gc, tr("przerwy (low)", "gaps (low)"), "#10b981")]
    for ax, data, clusters, label, col in panels:
        if not data:
            continue
        ax.hist(data, bins=_logspace(min(data), max(data), 60), color=col, alpha=0.8)
        ax.set_xscale("log")
        ax.set_ylabel(label)
        ax.set_xlabel(tr("czas trwania [us] (skala log)", "length [us] (log scale)"))
        top = ax.get_ylim()[1]
        for cc, cnt in clusters:
            ax.axvline(cc, color="#ef4444", ls="--", lw=0.8)
            ax.text(cc, top * 0.85, f"{cc}us\nx{cnt}", rotation=0, fontsize=7,
                    color="#ef4444", ha="center", va="top")
        if iso_center and ax is axes[0]:
            ax.axvspan(iso_center * 0.65, iso_center * 1.35, color="#fbbf24", alpha=0.25)
        if sep_thr and ax is axes[1]:
            ax.axvline(sep_thr, color="#111", ls=":", lw=1.2)
            ax.text(sep_thr, top * 0.5, "separator", rotation=90, fontsize=7, ha="right")
    fig.suptitle(path)
    fig.tight_layout()
    plt.show()


# ---------- raport ----------

def main():
    args = [a for a in sys.argv[1:]]
    if not args:
        print(tr(HELP_PL, __doc__))
        sys.exit(1)
    do_plot = "--plot" in args
    color = "--no-color" not in args
    paths = [a for a in args if not a.startswith("--")]
    if not paths:
        print(tr("Podaj sciezke do pliku .sub", "Give the path to a .sub file"))
        sys.exit(1)
    path = paths[0]

    def c(s, code):
        return f"\033[{code}m{s}\033[0m" if color else s

    meta, raw = parse_sub(path)

    print(c("=" * 60, "36"))
    print(c(tr(f" Plik: {path}", f" File: {path}"), "1;36"))
    print(c("=" * 60, "36"))
    for k in ("Frequency", "Preset", "Protocol"):
        if k in meta:
            print(f"  {k:10}: {meta[k]}")

    if not raw:
        print(tr("\n  Brak RAW_Data — to plik PARSED. Pola protokolu:", "\n  No RAW_Data — this is a PARSED file. Protocol fields:"))
        for k, v in meta.items():
            if k not in ("Filetype", "Version"):
                print(f"    {k}: {v}")
        print(tr("\n  (Analiza impulsow dotyczy tylko plikow RAW / Read RAW na Flipperze.)", "\n  (Pulse analysis works only with RAW files / Read RAW on the Flipper.)"))
        return

    pulses = [v for v in raw if v > 0]
    gaps = [abs(v) for v in raw if v < 0]
    # przerwy danych vs separatory miedzyramkowe — kodowanie liczymy TYLKO z danych
    data_gaps, sep_gaps = split_gaps(gaps)

    print(tr(f"\n  Probek RAW: {len(raw)}  (impulsy: {len(pulses)}, przerwy: {len(gaps)}",
             f"\n  RAW samples: {len(raw)}  (pulses: {len(pulses)}, gaps: {len(gaps)}") +
          (tr(f", w tym separatory ramek: {len(sep_gaps)}", f", frame separators among them: {len(sep_gaps)}") if sep_gaps else "") + ")")

    pc = cluster(pulses)
    gc = cluster(data_gaps)

    print(c("\n-- Histogram --", "1;33"))
    print(text_histogram(pulses, tr("IMPULSY (high)", "PULSES (high)")))
    print(text_histogram(data_gaps, tr("PRZERWY (low) ", "GAPS (low) ")))

    print(c(tr("\n-- Klastry dlugosci --", "\n-- Groups of lengths --"), "1;33"))
    print(tr("  Impulsy:", "  Pulses:"), ", ".join(f"{v}us x{n}" for v, n in pc) or "—")
    print(tr("  Przerwy:", "  Gaps:"), ", ".join(f"{v}us x{n}" for v, n in gc) or "—")

    preamble = find_preamble(raw)
    n_rep, big_gap = find_repeats(raw)
    print(c(tr("\n-- Struktura ramki --", "\n-- Frame structure --"), "1;33"))
    print(tr(f"  Preambula (podobne impulsy na starcie): {preamble or 'brak wyraznej'}", f"  Preamble (similar pulses at the start): {preamble or 'none clear'}"))
    print(tr(f"  Szacowana liczba powtorzen ramki: {n_rep}", f"  Estimated number of frame repetitions: {n_rep}") +
          (tr(f"  (przerwa rozdzielajaca ~{big_gap}us)", f"  (separating gap ~{big_gap}us)") if big_gap else ""))

    guess, notes = guess_encoding(pc, gc)
    print(c(tr("\n-- Zgadywane kodowanie --", "\n-- Guessed encoding --"), "1;32"))
    print(f"  >>> {c(guess, '1;32')}")
    for nline in notes:
        print(f"      - {nline}")

    # --- ostrzezenie o wielu sygnalach ---
    multi = len(pc) >= 3 or (len(pc) >= 2 and pc[-1][0] / pc[0][0] > 4)
    if multi and "--isolate" not in args:
        print(c(tr("\n  [!] Wiele skal czasu w impulsach — prawdopodobnie KILKA nadajnikow", "\n  [!] Pulses on several time scales — probably SEVERAL transmitters"), "1;31"))
        print(tr("      w jednym przechwycie (typowe na 433 MHz). 'Manchester' bywa wtedy", "      in one capture (typical at 433 MHz). 'Manchester' is then often"))
        print(tr("      falszywym alarmem. Sprobuj wyizolowac dominujacy sygnal:", "      a false alarm. Try to isolate the dominant signal:"))
        print(c(f"        python3 {sys.argv[0].split('/')[-1]} \"{path}\" --isolate", "1;33"))

    invert = "--invert" in args
    iso_center = iso_sep = None

    # --- tryb izolacji: blokuj sie na dominujacym impulsie i dekoduj PPM ---
    if "--isolate" in args:
        iso_center = max(pc, key=lambda t: t[1])[0]  # najliczniejszy klaster impulsow
        print(c(tr("\n-- Izolacja sygnalu (--isolate) --", "\n-- Signal isolation (--isolate) --"), "1;35"))
        print(tr(f"  Blokada na dominujacym impulsie: ~{iso_center}us (odrzucam impulsy o innej szerokosci = obce nadajniki)",
                 f"  Locked on to the dominant pulse: ~{iso_center}us (pulses of other widths are dropped = other transmitters)"))
        gseq = isolate_gaps(raw, iso_center)
        frames, data_thr, iso_sep, gc2 = frames_from_gaps(gseq)
        print(tr(f"  Przerwy po izolacji: {len(gseq)}  |  klastry: ", f"  Gaps after isolation: {len(gseq)}  |  groups: ") +
              ", ".join(f"{v}us x{n}" for v, n in gc2))
        if iso_sep:
            print(tr(f"  Separator ramek: ~{round(iso_sep)}us  -> ramek: {len(frames)}", f"  Frame separator: ~{round(iso_sep)}us  -> frames: {len(frames)}"))
        if data_thr is None:
            print(tr("  Za malo klastrow danych, by dekodowac (potrzebne 2 dlugosci przerw).", "  Too few groups of data to decode (2 gap lengths are needed)."))
        else:
            dec = [decode_gap_frame(f, data_thr, long_is_one=not invert) for f in frames]
            dec = [d for d in dec if d]
            if dec:
                top, cnt = Counter(dec).most_common(1)[0]
                print(tr(f"  Prog danych krotka/dluga: ~{round(data_thr)}us", f"  Short/long threshold: ~{round(data_thr)}us"))
                print(tr(f"  Ramek zdekodowanych: {len(dec)} | zgodnych: {cnt}/{len(dec)}  (konwencja: {'krotki=1' if invert else 'dlugi=1'})",
                         f"  Frames decoded: {len(dec)} | matching: {cnt}/{len(dec)}  (convention: {'short=1' if invert else 'long=1'})"))
                print(c(f"  BIN: {top}", "1;35"))
                print(c(f"  HEX: {bits_to_hex(top)}", "1;35"))
                if cnt < len(dec):
                    print(tr("  Uwaga: powtorzenia nie w pelni zgodne — zbierz czystszy przechwyt.", "  Note: the repetitions do not fully agree — record a cleaner capture."))
            else:
                print(tr("  Nie udalo sie zdekodowac ramek po izolacji.", "  Could not decode any frames after isolation."))
    else:
        # --- standardowe dekodowanie (jeden sygnal) ---
        enc = "pulse" if guess.startswith("PWM (bit") else "gap" if guess.startswith("PPM") else None
        if enc:
            frames = split_frames(raw)
            pre = preamble if enc == "pulse" else 0
            decoded = [decode_frame(f, enc, pc, gc, long_is_one=not invert,
                                    drop_preamble=pre) for f in frames]
            decoded = [d for d in decoded if d]
            print(c(tr("\n-- Zdekodowane bity --", "\n-- Decoded bits --"), "1;35"))
            if not decoded:
                print(tr("  Nie udalo sie zdekodowac (za malo klastrow / nietypowa ramka).", "  Could not decode (too few groups or an unusual frame)."))
            else:
                top, cnt = Counter(decoded).most_common(1)[0]
                print(tr(f"  Ramek zdekodowanych: {len(decoded)} | zgodnych z dominujaca: {cnt}/{len(decoded)}", f"  Frames decoded: {len(decoded)} | matching the most common one: {cnt}/{len(decoded)}"))
                print(tr(f"  Konwencja: {'krotki=1' if invert else 'dlugi=1'}  (jesli nie pasuje do rtl_433, dodaj --invert)", f"  Convention: {'short=1' if invert else 'long=1'}  (if it does not match rtl_433, add --invert)"))
                if enc == 'pulse' and pre:
                    print(tr(f"  (pominieto {pre} impulsow preambuly)", f"  (skipped {pre} preamble pulses)"))
                print(f"  BIN: {top}")
                print(f"  HEX: {bits_to_hex(top)}")
                if cnt < len(decoded):
                    print(tr("  Uwaga: nie wszystkie powtorzenia identyczne — mozliwy szum/kolizja, zbierz wiecej.", "  Note: not all repetitions are identical — possible noise or a collision, record more."))

    # --- wykres ---
    if do_plot:
        plot_log_hist(pulses, gaps, pc, gc, path, iso_center=iso_center, sep_thr=iso_sep)
    if "--waveform" in args:
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            print(tr("\n  [matplotlib niedostepny — pip3 install matplotlib]", "\n  [matplotlib is not installed: pip3 install matplotlib]"))
            return
        t, xs, ys = 0, [0], [0]
        for d in raw:
            xs += [t, t + abs(d)]
            ys += [1 if d > 0 else 0] * 2
            t += abs(d)
        plt.figure(figsize=(11, 2.5))
        plt.step(xs, ys, where="post", linewidth=0.6)
        plt.xlabel(tr("czas [us]", "time [us]")); plt.ylabel(tr("poziom", "level")); plt.title(path)
        plt.tight_layout(); plt.show()


if __name__ == "__main__":
    main()
