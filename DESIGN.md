# Design System — Telegram Group Year Recap Infographics

This visual system governs the local PNG infographic generator ([`app/infographics.py`](app/infographics.py)) and follows the craft principles of the installed `design-taste-frontend`, `taste-copywriting`, and `impeccable` skills in `.agents/skills/`.

## Visual World: Warm Editorial Almanac

Instead of generic dark-navy gradients, neon glows, and repetitive pill-badge grids, the year-in-review cards use a restrained, print-inspired dark editorial almanac aesthetic designed for mobile Telegram viewing (`1080 × 1350`, 4:5 portrait).

### Palette (High-Contrast Matte Ink & Paper)

| Role | Hex | RGB | Usage |
| :--- | :--- | :--- | :--- |
| Ground (`PAPER_DARK`) | `#141311` | `(20, 19, 17)` | Primary matte editorial canvas |
| Elevated Surface (`SURFACE`) | `#1C1A17` | `(28, 26, 23)` | Spotlight blocks, chart containers, peak-moments ledger |
| Subtle Surface (`SURFACE_ALT`) | `#24211D` | `(36, 33, 29)` | Track backgrounds, night-zone band |
| Hairline Rule (`RULE`) | `#2E2B26` | `(46, 43, 38)` | 1px structural dividers and single-declaration borders |
| Primary Ink (`INK_PRIMARY`) | `#F5F1E8` | `(245, 241, 232)` | Headlines, hero metrics, winner names (16.7:1 on ground) |
| Secondary Ink (`INK_MUTED`) | `#A8A196` | `(168, 161, 150)` | Subtitles, axis labels, habit summaries (7.2:1 on ground) |
| Quiet Ink (`INK_DIM`) | `#736D64` | `(115, 109, 100)` | Subtle grid annotations, secondary metadata |
| Primary Accent (`VERMILION`) | `#E85D3F` | `(232, 93, 63)` | Single decisive highlight: peak month, folio year, lead honor label |
| Gold (`GOLD` / `OCHRE`) | `#E4B252` | `(228, 178, 82)` | 1st place / Gold podiums, peak hour highlight |
| Silver (`SILVER`) | `#C6C0B7` | `(198, 192, 183)` | 2nd place / Silver podiums |
| Bronze (`BRONZE`) | `#C48358` | `(196, 131, 88)` | 3rd place / Bronze podiums |
| Night Data Series (`SAGE`) | `#6F9E95` | `(111, 158, 149)` | Night-owl band (00:00–05:00) on hourly rhythm chart |
| Standard Data Bar (`STONE_BAR`) | `#544E46` | `(84, 78, 70)` | Baseline bars so highlighted peaks read immediately |

### Typography (Self-Hosted OFL, Full Latin + Cyrillic / Ukrainian)

Bundled in `app/assets/fonts/` with their `OFL.txt` licenses:
- **Display (`Unbounded`)**: Card headlines, hero numbers, featured winner names, folio year.
- **Body (`IBM Plex Sans`)**: Section titles, member names, subtitles, plain-language copy.
- **Tabular Data (`IBM Plex Mono`)**: Dates, hours, counts, percentages, rank indices, chart values (strictly for data and measurements).

### Craft Floor Rules Applied

- **No eyebrow/kicker pills above headings** and no decorative corner glow blobs or neon gradients.
- **No one-sided accent bars** inside rounded boxes and no nested cards.
- **Asymmetric editorial hierarchy**: Card 1 leads with a single giant hero metric followed by a hairline-divided 3-column strip and a peak-moments ledger; Card 3 and Card 4 elevate #1 in a full-width spotlight above a clean hairline-ruled ledger/grid.
- **Zero chart/legend collisions**: Legends sit cleanly on the section-header baseline; axis labels have generous clearance.
- **Plain-language localized copy** in English and Ukrainian without generic AI fluff.
