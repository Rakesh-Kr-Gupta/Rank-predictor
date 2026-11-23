# Brand guide: PraveshIQ

## Name

**Pravesh** (प्रवेश, "admission / entry") + **IQ** (intelligence). It says what the product does in a word Indian families already use, and the IQ suffix signals a data-driven product.

- Write it as one word with a capital P and capital IQ: **PraveshIQ**.
- In the wordmark, "IQ" is set in royal blue.

## Logo

| Asset | File | Use |
|---|---|---|
| Full logo (mark + wordmark) | `web/public/logo.svg` | Header, documents, invoices |
| Mark | `web/public/logo-mark.svg` | App icon, favicon, avatars |
| Favicon | `web/public/favicon.svg` | Browser tab |
| Social card | `web/public/og-image.svg` | Open Graph / Twitter previews |

**The mark** is an arched doorway (entry, *pravesh*) in royal-to-indigo gradient, with a saffron upward arrow rising through it (progress, rank improvement).

**Usage rules:**

- Keep clear space of at least the arrow's width on all sides.
- Minimum size is 20 px for the mark and 96 px for the full logo.
- Don't recolour the arrow, stretch, rotate or add effects.
- On dark backgrounds, use the mark as is; set the wordmark in white with "IQ" in `royal-300`.

## Colour

| Token | Hex | Role |
|---|---|---|
| `ink-950` | `#0A0F2C` | Hero backgrounds, headings |
| `ink-500` | `#5B648F` | Secondary text |
| `ink-50` | `#F7F8FC` | App background |
| `royal-600` | `#3742CF` | Primary actions, links, focus |
| `royal-500` | `#4A57E8` | Gradients, charts |
| `saffron-500` | `#F2A12A` | Highlight CTA (hero), accent, the arrow |
| `emerald-600` | `#0C8564` | Strong match, success |
| `amber-500` | `#E5A000` | Competitive / warning |
| `rose-600` | `#BE2C40` | Errors, not eligible |

Classification colours are fixed across web, mobile and PDFs, so a parent learns them once:

- **Strong match:** emerald.
- **Competitive:** royal.
- **Aspirational:** saffron.
- **Eligibility concern / not eligible:** rose.

All text and background pairs used meet WCAG AA (4.5:1 for body text).

## Typography

- **Display:** Plus Jakarta Sans (variable), weights 700–800, tight tracking. Used for headings and numbers.
- **Text:** Inter (variable), weights 400–600. Used for UI and body text.
- **Numbers:** tabular figures for ranks, fees and tables.
- Fonts are self-hosted (`@fontsource`), so there are no third-party font requests (privacy, CSP and speed).
- Mobile uses the platform's system font for performance, with the same colour tokens (`mobile/lib/core/theme.dart`).

## Voice

- **Honest over hype.** "Range, not a guess." Never "guaranteed seat" and never "100% accurate".
- **Evidence-first.** Every number links to its source, and we say "no verified data yet" rather than fill a gap.
- **Calm and respectful to anxious families.** Plain English; Hindi support is planned for UI copy.
- **Required disclaimer near every estimate:** "Estimate from published historical data — not an official rank or admission guarantee. Official counselling rules prevail."

## Components

- Cards: 20 px radius, subtle shadow.
- Primary buttons: royal. Hero CTA: saffron.
- Status badges use the classification colours above.
- Icons: Lucide, 1.75 px stroke.
