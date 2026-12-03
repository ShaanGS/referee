# Design

Referee's report pages, terminal output and images follow one small set of rules. The
point is that a verdict reads at a glance and nothing on the page competes with it.

## Colour

Everything is monochrome except a verdict. Colour means one thing each, everywhere:

| Verdict | Dark | Light | Terminal (256-colour) |
|---|---|---|---|
| PASS | `#45c97f` | `#16834a` | 78 |
| FAIL | `#ff6b6b` | `#d4342c` | 203 |
| TAMPER | `#f5b544` | `#a35f00` | 214 |
| INCONCLUSIVE | neutral grey | neutral grey | 250 |

Inside a chart the line is ink. Red marks only a late reply, and hatching marks a stretch
that was not judged (warm-up, or the host paused the VM). Limits are dashed and labelled,
for example "Deadline 200 µs".

A verdict is never shown by colour alone. It always comes with its word and an icon
(✓, ✕ or △).

## Surfaces

Dark is the default. Light follows `prefers-color-scheme`.

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#0a0a0b` | `#fafafa` | page |
| `--surface` | `#111113` | `#ffffff` | cards |
| `--raised` | `#17171a` | `#ffffff` | quotes, nested blocks |
| `--line` | white 8% | black 8% | hairlines and rings |
| `--ink` → `--ink4` | `#ededef` → `#4a4a50` | `#17171a` → `#b4b4bb` | text, from primary to faint |

Depth comes from hairlines, 1px box-shadow rings and one surface step. There are no drop
shadows and no gradients.

## Type

- **Geist** is used for words and numbers. Numbers use tabular figures so columns line up.
- **Geist Mono** is used only for code, paths, commands and ids.
- Use sentence case everywhere, with no all-caps eyebrows. Headlines say what happened,
  for example "Failed 2 of 5 checks" with the reason underneath.

Both fonts are subset to Latin and embedded in each report as base64 WOFF2
(`referee/assets/fonts/`, SIL Open Font License, see `OFL.txt`). A report opens offline and
looks the same on every machine.

## Mark and icons

The mark is a disc with referee stripes, drawn in `currentColor` (`MARK` in
`referee/report.py`). Icons are 1.75px stroke line icons drawn in the same file. There are
no logos in coloured squares, no sparkles and no decorative colour.

## Terminal

Colour is used only on a TTY. Piped output stays plain text. `NO_COLOR` turns colour off and
`FORCE_COLOR` turns it on. The words are identical either way, so nothing that parses the
output depends on colour (`referee/term.py`).

## Images

The README images and the gallery cards are screenshots of real report pages and real
terminal output from signed runs. No numbers are typed in by hand.
