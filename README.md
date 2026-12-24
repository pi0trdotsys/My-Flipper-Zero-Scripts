<div align="center">

# My Flipper Zero Scripts

**Python scripts for Flipper Zero owners: an offline analyzer of radio captures and a small app for the device itself.**

🇬🇧 English · [🇵🇱 Polski](README.pl.md)

[![CI](https://github.com/pi0trdotsys/My-Flipper-Zero-Scripts/actions/workflows/ci.yml/badge.svg)](https://github.com/pi0trdotsys/My-Flipper-Zero-Scripts/actions/workflows/ci.yml)
![Python 3](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
[![License](https://img.shields.io/github/license/pi0trdotsys/My-Flipper-Zero-Scripts)](LICENSE)

[Report a problem](https://github.com/pi0trdotsys/My-Flipper-Zero-Scripts/issues)

</div>

You recorded an unknown radio signal with a Flipper Zero, for example from a wireless temperature sensor, and want to know what is inside. `sub_analyser.py` reads the `.sub` file on your computer, measures the pulses, guesses the encoding and turns the signal into bits. It works offline and needs only Python, much like `rtl_433 -A` but for files that you already have. The repository also includes two sample captures and a small MicroPython app for the Flipper.

## Screenshots

<img src="Manta+RAW.png" width="820" alt="Two histograms of the sample capture Manta CH1 on a logarithmic scale: pulse lengths with a clear peak at 461 microseconds, and gap lengths with peaks at 1019 and 2021 microseconds">

Lengths of pulses (top) and gaps (bottom) in the sample capture `Manta CH1 (2).sub`. The yellow band marks the strongest transmitter. Made with the options `--isolate --plot`.

## Features

- **From a file to bits:** reads RAW captures and prints the decoded frame in binary and hexadecimal.
- **Guesses the encoding:** recognizes PWM, PPM and Manchester from the lengths of pulses and gaps.
- **Separates transmitters:** when several devices were recorded at once, `--isolate` keeps only the strongest one.
- **Checks the frame:** finds the preamble and repeated frames, and tells you whether the repetitions agree.
- **Reads parsed files too:** for `.sub` files without RAW data it shows the protocol fields.
- **Charts:** a histogram of lengths and the raw waveform, if you have `matplotlib`.
- **App for the Flipper:** `start_plus.py` shows a message on the device's screen and closes with the BACK button, so it is a good starting point for your own MicroPython scripts.

## Getting started

### Install

You need Python 3. There is nothing else to install, unless you want charts:

```bash
git clone https://github.com/pi0trdotsys/My-Flipper-Zero-Scripts.git
cd My-Flipper-Zero-Scripts
pip3 install matplotlib    # optional, only for --plot and --waveform
```

### Analyze a capture

Start with the sample file, then use your own (on Windows, type `py` instead of `python3`):

```bash
python3 sub_analyser.py "Manta CH1 (2).sub"
python3 sub_analyser.py "Manta CH1 (2).sub" --isolate
```

| Option | What it does |
|---|---|
| `--isolate` | several transmitters in one capture: locks on to the most common pulse length and ignores the rest |
| `--plot` | shows a histogram of lengths on a logarithmic scale |
| `--waveform` | shows the raw waveform over time |
| `--invert` | reverses the meaning of the bits (long = 0) |
| `--no-color` | prints without ANSI colors |

### Run the app on the Flipper

`start_plus.py` runs on the Flipper itself, in an app that runs MicroPython scripts and provides the `flipperzero` module. The script was written for the Momentum firmware.

## Example result

The report is in Polish. This is the end of it for the sample file with `--isolate` (long lines shortened):

```text
-- Izolacja sygnalu (--isolate) --
  Blokada na dominujacym impulsie: ~461us (odrzucam impulsy o innej szerokosci = obce nadajniki)
  Przerwy po izolacji: 387  |  klastry: 97us x44, 1005us x152, 1981us x170
  Prog danych krotka/dluga: ~1039us
  Ramek zdekodowanych: 1 | zgodnych: 1/1  (konwencja: dlugi=1)
  BIN: 0000000010000000000000000000011010011000000100011011111100111101...
  HEX: 00 80 00 06 98 11 BF 3D B4 C0 8D F9 ED A6 04 6F CF 6D 30 23 7E 7B...
```

The script locked on to pulses of about 461 µs, ignored the other transmitters, and read a gap shorter than about 1039 µs as 0 and a longer one as 1. To be sure of a result, compare the HEX with the output of `rtl_433 -A` for the same sensor: the same bits from two receivers mean a correct reading.

## Tech stack

- Python 3, standard library only (`matplotlib` is optional)
- MicroPython on the Flipper Zero (`start_plus.py`)

## Development

```bash
pip3 install pytest
python3 -m pytest -q
```

The tests cover `sub_analyser.py`, and GitHub Actions runs them on every pull request. The description at the top of the script is in Polish and uses its old name, `analiza_sub.py`.

## Project status

Stable, with low activity. Known limitation: in the sample captures the pauses between repeated frames are too rare to be recognized, so `--isolate` shows all repetitions as one long frame.

## License

MIT, see [LICENSE](LICENSE).
