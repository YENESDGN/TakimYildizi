# Design

Visual system of the web demo (`web/`). Product truth lives in [PRODUCT.md](PRODUCT.md). Source of truth for values: `web/style.css` `:root`.

## World
A star table from a manuscript star catalogue: the sky shown twice (photo and result), and every number in a ruled table. Mode: Operate. The world lends only type, palette, density and one signature move. Layout and controls are standard web controls: tabs, segmented buttons, range input, details, table, dialog.

Light work ground on purpose: the demo is shown on a projector in a lit classroom, where dark UIs wash out.

## Color (Committed shell + meaning colors)
| Role | Token | Value |
|---|---|---|
| Header | `--lapis-800` | #16296a |
| Rail, zoom dialog | `--lapis-900` | #0f1f4d |
| Primary action, selected tab/segment, step numbers | `--lapis-700` | #1e3889 |
| Work ground | `--paper` | #f2f3f7 |
| Sheets (plate, verdict) | `--sheet` | #ffffff |
| Text | `--ink` / `--ink-2` | #161a26 / #4a5068 |
| Table head rule, header underline | `--gold` | #a98326 |
| **Stars and the matched constellation only** | `--vermilion` | #d23b1e |
| Recognized, confidence, passing score | `--verdigris` | #1d7a5c on #e3f2ec |
| Not recognized, failing score | `--ochre` | #9a6400 on #fbf0d9 |
| Errors | `--danger` | #b42318 on #fdecea |

Vermilion is reserved: never use it for buttons, links or decoration.

## Type
- `Alegreya` (self-hosted, `web/fonts/`): constellation name, section headings, step titles, page title.
- `Alegreya Sans` 400/500/700: all UI text. Body 17px.
- Lining figures everywhere (`font-feature-settings: "lnum"`); `tabular-nums` in tables, stats, counters.
- Numbers use the Turkish format (`0,92`, `%65`). When two decimals would hide a miss against the threshold, show three.

## Components
- **Plate**: white sheet holding the paired view. Segmented control: Sonuç / Karşılaştır / Orijinal.
- **Verdict**: state pill, Alegreya name with a vermilion star, confidence meter. "Tanınamadı" turns the whole verdict ochre and lists the reasons plus one tip.
- **Ruled tables**: gold head rule, hairline row rules, right-aligned numbers.
- **Steps**: 3-column grid of numbered figures (lapis number disc + Alegreya title + caption). Clicking opens a dialog with prev/next and pixel-honest zoom (`image-rendering: pixelated`).
- Icons: inline SVG sprite in `index.html`, 1.6 stroke. No emoji or Unicode glyph icons.

## Signature move and motion
- **Paired view**: compare slider (`--cut`, `clip-path: inset`) between original and result.
- One authored moment: when a result arrives, the result layer wipes in over the original (0.9s, `cubic-bezier(.16,1,.3,1)`). The confidence meter fills at the same time.
- `prefers-reduced-motion` disables both.

## Layout
- Desktop: 320px lapis rail + work area. Result grid: plate (fluid) + 360px side column; stats strip under the plate.
- ≤1280px: 320px side column, 2-column steps. ≤1040px: single column. ≤820px: rail stacks on top, catalog hidden, steps 1 column, view scrolls to the result after recognition.
