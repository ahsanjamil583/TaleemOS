# TaleemOS Design System — Forest Green Minimalist Enterprise SaaS

## 1. Design Philosophy
- **Theme:** Forest Green Minimalist Enterprise SaaS (`#EAECE7` canvas, `#FFFFFF` cards, `#294438` forest green primary & sidebar).
- **Goals:** Calm, trustworthy, nature-inspired, high-readability educational SaaS UI with low-bandwidth performance for schools, teachers, and parents in Pakistan.
- **Multi-Tenant Branding Separation:** Platform design tokens live in `:root` (`src/styles/tokens.css`). School-specific branding overrides (e.g., `branding.primary_color`, `branding.logo_url`) are applied via dedicated runtime branding variables (`--school-accent`) without mutating platform semantic tokens.

## 2. Exact Color Tokens (`src/styles/tokens.css`)
```css
:root {
  --background: #EAECE7;
  --card-background: #FFFFFF;
  --secondary-surface: #F0F1ED;
  --hover-background: #E4E8E1;

  --sidebar-background: #294438;
  --sidebar-secondary: #395649;

  --primary: #294438;
  --primary-hover: #20382D;

  --forest-green: #46594E;
  --sage-green: #698C77;
  --light-sage: #C0CFC2;
  --soft-accent: #EEF1EB;

  --text-primary: #27332B;
  --text-secondary: #536257;
  --text-muted: #69736B;

  --sidebar-text: #D2DED5;
  --sidebar-muted: #9DB5A6;

  --border: #E0E4DD;

  --success: #527561;
  --warning: #A66A27;
  --error: #B45353;
  --info: #46657A;

  --chart-blue: #46657A;
  --chart-green: #527561;
  --chart-amber: #A66A27;
  --chart-purple: #6C5B7B;

  --featured-gradient: linear-gradient(145deg, #698C77 0%, #46594E 45%, #294438 100%);
  --shadow-sm: 0 2px 8px rgba(41, 68, 56, 0.04);
  --shadow-md: 0 5px 20px rgba(41, 68, 56, 0.06);
  --shadow-lg: 0 10px 30px rgba(41, 68, 56, 0.08);
}
```

## 3. Typography System
- **Primary Font:** `"Inter", "Public Sans", system-ui, -apple-system, sans-serif` (with `font-display: swap` / system fallback so low-bandwidth connections never block rendering).
- **RTL & Urdu Preservation:** Existing `dir="rtl"` and Urdu text rendering (`Noto Nastaliq Urdu` / system Urdu fallback) remain intact.
- **Scale & Numeric Discipline:**
  - Page headings: `28–34px`, weight `700`, letter-spacing `-0.02em`
  - Section headings: `18–22px`, weight `600`
  - Card headings: `15–17px`, weight `600`
  - Body text: `14–16px`, weight `400–500`
  - Secondary labels: `12–14px`, weight `400–500`
  - Statistics: `28–36px`, weight `700`, `font-variant-numeric: tabular-nums`
  - Navigation: `14–15px`, weight `500–600`

## 4. Spacing, Radii & Motion
- **4px Base Grid:** `4px`, `8px`, `12px`, `16px`, `20px`, `24px`, `28px`, `32px`, `40px`, `48px`.
- **Radii:**
  - `--radius-card`: `20px` (range `18–24px`)
  - `--radius-modal`: `22px` (range `20–24px`)
  - `--radius-button`: `14px` (range `12–16px`)
  - `--radius-input`: `12px` (range `12–14px`)
  - `--radius-sidebar-item`: `14px` (range `14–16px`)
  - `--radius-pill`: `9999px`
- **Transitions:** `180ms cubic-bezier(0.2, 0.8, 0.2, 1)` with `@media (prefers-reduced-motion: reduce)` disabling non-essential motion.

## 5. Tailwind v4 Integration (`src/index.css`)
- Uses `@tailwindcss/vite` v4 `@theme` block to map semantic CSS variables into Tailwind utility classes (`bg-canvas`, `bg-surface`, `bg-surface-secondary`, `bg-sidebar`, `text-ink`, `text-ink-secondary`, `text-ink-muted`, `border-edge`, `bg-primary`, `shadow-card`, etc.) while keeping all existing Tailwind utilities working.
- Reusable semantic utility classes (`.t-card`, `.t-card-featured`, `.t-btn-primary`, `.t-btn-secondary`, `.t-btn-destructive`, `.t-input`, `.t-badge-*`, `.t-tabular`) live in `src/styles/utilities.css`.
- Print safety (`@media print`) strips dashboard backgrounds/navigation chrome and preserves clean white printable documents.
