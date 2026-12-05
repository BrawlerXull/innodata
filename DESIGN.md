# Design

The results site (`samples/index.html`, `samples/explore.html`) is set as a **calibration certificate**: the dataset is the instrument under test, and the page is its certificate of verification. Source: `vtf/site.py` (markup, generated from data) and `vtf/site_assets/` (CSS, JS, fonts).

## Tokens (`vtf/site_assets/site.css`)

| Token | Value | Use |
|---|---|---|
| `--paper` | `#f1f4f8` | page ground, cool security paper |
| `--sheet` | `#fbfcfe` | certificate, cards, figures |
| `--ink` / `--ink-2` / `--ink-3` | `#1c1d22` / `#4a4b55` / `#6a6b75` | body, secondary, tertiary text |
| `--navy` / `--navy-2` | `#1b2f6b` / `#2c4590` | headings, rules, primary action, pass marks |
| `--navy-tint` | `#e7eaf3` | hover ground |
| `--rule` / `--rule-2` | `#cfd3e0` / `#e1e5ee` | table and card rules |
| `--red` | `#b3261e` | failures and rejection stamps only |
| `--opus` / `--sonnet` / `--haiku` | `#2a4fb0` / `#00897a` / `#c0661a` | model identity, fixed order, validated (lightness, chroma, CVD ≥ 8 ΔE, contrast) against `--sheet` |

Type: Source Serif 4 (self-hosted variable woff2) for headings, the certificate statement, questions and figures; the system sans for body and UI; system mono only for serials, ids and measured values. Labels are small caps tracked 0.04em. Tabular numerals everywhere.

## Components

- **Certificate**: sheet with a double navy rule (border + inset outline), a 3px double rule under the head, serial block at right.
- **Fields**: label / value rows separated by hairlines; values in the serif, navy.
- **Specimen**: real task image, question, a readings table (Reference, Measured, one row per model).
- **Stamp**: bordered uppercase mark rotated −6°; navy "Verified", red "Rejected". Verdicts always carry a check or cross icon, never colour alone.
- **Traceability chain**: one continuous navy line with five stations; vertical below 900px.
- **Tables**: small-caps head over a 2px navy rule; intervals drawn as a range bar plus point in the model colour.
- **Chart**: inline SVG, 2px lines at 0.6 opacity, 4px dots with a sheet ring, 95% whiskers, direct labels plus legend, table view in a `<details>`.
- **Explorer**: checkbox/radio chips (navy when selected), task cards (lift 2px on hover), `<dialog>` for task detail.

## Motion

Strong ease-out `cubic-bezier(0.23, 1, 0.32, 1)`. One authored moment: the specimen stamp presses in once on load (260ms, after 450ms). Buttons press to 0.97 (120ms); cards lift 2px on hover (fine pointers only); dialog enters at 0.97 scale + fade (200ms). Filters update instantly. Reduced motion: opacity only.

## Report and audit page

The full report (`vtf/report.py`) and the label audit (`vtf/audit.py`) share the stylesheet, top bar and palette through `vtf/theme.py`, which also installs `assets/` next to any data directory and styles every matplotlib chart (`apply_mpl`, `model_color`; prompt-style variants and baselines are dashed).

- **Report**: summary fields in a grid (value above label), a sticky contents rail, accuracy cells with the interval and n beneath (red under 90%), figures on sheets with a table view, task cards reused from the explorer.
- **Audit**: one card per task (image | question, stored answer, Correct / Wrong / Ambiguous segmented control, note), card border takes the mark's colour, fixed progress bar with a scaleX meter and the download action.
