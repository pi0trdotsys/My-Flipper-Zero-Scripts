<div align="center">

# My Flipper Zero Scripts

**Skrypty w Pythonie dla właścicieli Flippera Zero: analizator nagrań radiowych działający offline i mała aplikacja na samo urządzenie.**

[🇬🇧 English](README.md) · 🇵🇱 Polski

[![CI](https://github.com/pi0trdotsys/My-Flipper-Zero-Scripts/actions/workflows/ci.yml/badge.svg)](https://github.com/pi0trdotsys/My-Flipper-Zero-Scripts/actions/workflows/ci.yml)
![Python 3](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
[![Licencja](https://img.shields.io/github/license/pi0trdotsys/My-Flipper-Zero-Scripts)](LICENSE)

[Zgłoś problem](https://github.com/pi0trdotsys/My-Flipper-Zero-Scripts/issues)

</div>

Masz nagrany Flipperem Zero nieznany sygnał radiowy, na przykład z bezprzewodowego czujnika temperatury, i chcesz wiedzieć, co w nim jest. `sub_analyser.py` czyta plik `.sub` na komputerze, mierzy impulsy, zgaduje kodowanie i zamienia sygnał na bity. Działa offline i potrzebuje tylko Pythona, podobnie jak `rtl_433 -A`, ale dla plików, które już masz. W repozytorium są też dwa przykładowe nagrania i mała aplikacja MicroPython na Flippera.

## Zrzuty ekranu

<img src="Manta+RAW.png" width="820" alt="Dwa histogramy przykładowego nagrania Manta CH1 w skali logarytmicznej: długości impulsów z wyraźnym szczytem przy 461 mikrosekundach oraz długości przerw ze szczytami przy 1019 i 2021 mikrosekundach">

Długości impulsów (u góry) i przerw (na dole) w przykładowym nagraniu `Manta CH1 (2).sub`. Żółty pas oznacza najsilniejszy nadajnik. Wykres powstał z opcjami `--isolate --plot`.

## Funkcje

- **Od pliku do bitów:** czyta nagrania RAW i wypisuje zdekodowaną ramkę dwójkowo i szesnastkowo.
- **Zgaduje kodowanie:** rozpoznaje PWM, PPM i Manchester po długościach impulsów i przerw.
- **Rozdziela nadajniki:** gdy w nagraniu jest kilka urządzeń naraz, `--isolate` zostawia tylko najsilniejsze.
- **Sprawdza ramkę:** znajduje preambułę i powtórzenia ramki i podaje, czy powtórzenia są zgodne.
- **Czyta też gotowe pliki:** dla plików `.sub` bez danych RAW pokazuje pola protokołu.
- **Wykresy:** histogram długości i surowy przebieg, jeśli masz `matplotlib`.
- **Aplikacja na Flippera:** `start_plus.py` pokazuje komunikat na ekranie urządzenia i zamyka się przyciskiem BACK, więc to dobry początek własnych skryptów w MicroPythonie.

## Jak zacząć

### Instalacja

Potrzebujesz Pythona 3. Niczego więcej nie trzeba instalować, chyba że chcesz mieć wykresy:

```bash
git clone https://github.com/pi0trdotsys/My-Flipper-Zero-Scripts.git
cd My-Flipper-Zero-Scripts
pip3 install matplotlib    # opcjonalnie, tylko do --plot i --waveform
```

### Analiza nagrania

Zacznij od przykładowego pliku, a potem użyj własnego (w Windows wpisz `py` zamiast `python3`):

```bash
python3 sub_analyser.py "Manta CH1 (2).sub"
python3 sub_analyser.py "Manta CH1 (2).sub" --isolate
```

| Opcja | Co robi |
|---|---|
| `--isolate` | kilka nadajników w jednym nagraniu: skupia się na najczęstszej długości impulsu i pomija resztę |
| `--plot` | pokazuje histogram długości w skali logarytmicznej |
| `--waveform` | pokazuje surowy przebieg w czasie |
| `--invert` | odwraca znaczenie bitów (długi = 0) |
| `--no-color` | wypisuje bez kolorów ANSI |

Raport jest po polsku na polskim systemie, a po angielsku na każdym innym. `SUB_LANG=pl` albo `SUB_LANG=en` ma pierwszeństwo.

### Uruchomienie aplikacji na Flipperze

`start_plus.py` działa na samym Flipperze, w aplikacji, która uruchamia skrypty MicroPython i udostępnia moduł `flipperzero`. Skrypt powstał z myślą o oprogramowaniu Momentum.

## Przykładowy wynik

Polski raport jest bez polskich znaków. Tak wygląda jego koniec dla przykładowego pliku z opcją `--isolate` (długie wiersze są skrócone):

```text
-- Izolacja sygnalu (--isolate) --
  Blokada na dominujacym impulsie: ~461us (odrzucam impulsy o innej szerokosci = obce nadajniki)
  Przerwy po izolacji: 387  |  klastry: 97us x44, 1005us x152, 1981us x170
  Prog danych krotka/dluga: ~1039us
  Ramek zdekodowanych: 1 | zgodnych: 1/1  (konwencja: dlugi=1)
  BIN: 0000000010000000000000000000011010011000000100011011111100111101...
  HEX: 00 80 00 06 98 11 BF 3D B4 C0 8D F9 ED A6 04 6F CF 6D 30 23 7E 7B...
```

Skrypt skupił się na impulsach o długości około 461 µs, pominął inne nadajniki, a przerwę krótszą niż około 1039 µs odczytał jako 0, dłuższą jako 1. Żeby mieć pewność, porównaj HEX z wynikiem `rtl_433 -A` dla tego samego czujnika: te same bity z dwóch odbiorników oznaczają poprawny odczyt.

## Technologie

- Python 3, tylko biblioteka standardowa (`matplotlib` jest opcjonalny)
- MicroPython na Flipperze Zero (`start_plus.py`)

## Dla deweloperów

```bash
pip3 install pytest
python3 -m pytest -q
```

Testy obejmują `sub_analyser.py`, a GitHub Actions uruchamia je przy każdym pull requeście.

## Status projektu

Stabilny, zmienia się rzadko. Znane ograniczenie: w przykładowych nagraniach przerwy między powtórzeniami ramki są zbyt rzadkie, żeby skrypt je rozpoznał, więc `--isolate` pokazuje wszystkie powtórzenia jako jedną długą ramkę.

## Licencja

MIT, zobacz [LICENSE](LICENSE).
