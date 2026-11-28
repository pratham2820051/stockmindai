# StockMind AI — Design System

## 1. KartAI Reference Inspection
Inspected `https://kartai.app/` and `https://kartai.app/tanu/` (and their compiled stylesheet `/_next/static/css/584fe0d6ce86a5fe.css`) on 2026-11-28.

### Verified Observations from KartAI
- **Color Direction**: Vibrant violet/purple accents (`#7c3aed`, `#8b5cf6`, `#4c1d95`, `#c4b5fd`, `#ede9fe`, `#f5f2ff`) paired with deep ink (`#15121f`, `#0e0224`) and crisp neutral grays (`#e5e7eb`, `#9ca3af`).
- **Typography**: Expressive display headings (`Clash Display` / `--font-clash-display`) paired with clean geometric sans-serif body (`Satoshi` / `--font-satoshi`).
- **Voice-First Interaction**: Expressive animated voice orb/state variables (`--tanu-glow`, `--tanu-talk`, `--tanu-level`) that visibly react during listening, thinking, and speaking states.

## 2. Original StockMind AI Visual Identity
StockMind AI adopts a **light-theme-first** commerce & SaaS palette inspired by KartAI's approachable violet-and-white clarity, while remaining 100% original in brand, typography, iconography, and Copilot orb design.

### Core CSS Theme Tokens (`apps/web/src/index.css`)
| Token | Value | Purpose |
|---|---|---|
| `--sm-primary` | `#6D5EF8` | Primary brand violet, CTAs, active nav, Copilot orb core |
| `--sm-primary-hover` | `#5B4AE6` | Hover state for primary buttons and links |
| `--sm-primary-soft` | `#EFEFFD` | Subtle violet tint for badges, active sidebar items |
| `--sm-secondary` | `#16A394` | Teal accent for AI intelligence, positive stock health, return-aware savings |
| `--sm-secondary-soft` | `#E6F7F5` | Soft teal background for insight cards |
| `--sm-bg` | `#FFFFFF` | Primary page background |
| `--sm-surface` | `#F7F7F5` | Soft neutral card/section surface |
| `--sm-border` | `#E5E7EB` | Subtle 1px hairline borders |
| `--sm-text` | `#171717` | Primary dark readable headings & body |
| `--sm-text-muted` | `#6B7280` | Secondary labels, captions, metadata |
| `--sm-warning` | `#D97706` | Low-stock & medium return-risk alerts |
| `--sm-danger` | `#DC2626` | Stockout risk & high return-risk alerts |
| `--sm-success` | `#059669` | Healthy inventory & completed orders |

### Typography
- **Display / Headings**: `'Plus Jakarta Sans', system-ui, sans-serif` (weights 600–800, tight tracking `-0.02em`)
- **Body / UI**: `'Inter', system-ui, sans-serif` (weights 400–600)
- **Tabular Numerals**: `font-variant-numeric: tabular-nums` on all prices (`₹`), quantities, and analytics tables.

### Layout & Elevation
- **Storefront**: Full-bleed hero, 4-column responsive product grid, clean 3:4 fashion aspect-ratio cards, subtle `0 1px 3px rgba(0,0,0,0.06)` card shadows with `translateY(-2px)` hover lift.
- **Seller OS**: Fixed `256px` left sidebar, sticky `64px` top bar, `16px`–`24px` card grid with Recharts visualizations, and a floating bottom-right **StockMind Copilot** orb launcher.
