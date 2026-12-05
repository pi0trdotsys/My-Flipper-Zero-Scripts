# My Flipper Zero Scripts

**My own Flipper Zero scripts with explanations · Moje skrypty do Flipper Zero z objaśnieniami**

[![License](https://img.shields.io/github/license/pi0trdotsys/My-Flipper-Zero-Scripts)](LICENSE)
![Python](https://img.shields.io/badge/language-Python-3776AB)

A collection of my own scripts written for use with a Flipper Zero device.

![Pulse and gap length histograms produced for Manta CH1 (2).sub](Manta+RAW.png)

*Example output: pulse (high) and gap (low) length histograms (log scale) for the included `Manta CH1 (2).sub` capture.*

## Features

- `start_plus.py` - a small MicroPython app for the Flipper (uses the `flipperzero` module): shows a "MICROPYTHON ONLINE / Momentum firmware" screen and exits on the BACK button.
- `sub_analyser.py` - an offline analyser for Flipper Zero `.sub` files (similar in spirit to `rtl_433 -A`), written for the Python standard library only:
  - parses RAW and parsed `.sub` files,
  - builds histograms of pulse and gap lengths and clusters them into short/long,
  - guesses the encoding (PWM / PPM / Manchester),
  - detects preambles and frame repetitions,
  - decodes a frame to bits (BIN + HEX) and checks that repetitions agree,
  - optionally plots the histogram (matplotlib) and the raw waveform.
- Sample captures: `Manta CH1 (2).sub` and `RAW-20260720-222441.sub`.

## Tech stack

- Python 3 (analyser uses only the standard library; `matplotlib` is optional, for `--plot` and `--waveform`)
- MicroPython on Flipper Zero (`start_plus.py`)

## Getting started

Analyse a capture (use `py` instead of `python3` on Windows):

```bash
python3 sub_analyser.py "Manta CH1 (2).sub"
python3 sub_analyser.py signal.sub --isolate    # several transmitters in one capture: lock onto the dominant pulse
python3 sub_analyser.py signal.sub --plot       # log-scale length histogram (pip3 install matplotlib)
python3 sub_analyser.py signal.sub --waveform   # also the raw waveform over time
python3 sub_analyser.py signal.sub --invert     # invert the bit convention (long = 0)
python3 sub_analyser.py signal.sub --no-color   # no ANSI colours
```

The docstring inside the script is written in Polish and refers to the file as `analiza_sub.py`; the file in this repository is `sub_analyser.py`.

`start_plus.py` is meant to be run on the Flipper itself with a MicroPython app runtime (the script mentions Momentum firmware).

## Project status

Stable / low activity

## License

MIT - see [LICENSE](LICENSE).
