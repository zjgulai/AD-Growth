---
name: Momcozy AD-Growth Tactical Workbench
colors:
  canvas-light: "#F6F7F9"
  surface-light: "#FFFFFF"
  surface-subtle: "#F0F2F5"
  glass-chrome: "rgba(255, 255, 255, 0.84)"
  ink-primary: "#14161A"
  ink-secondary: "#525866"
  ink-muted: "#5F6675"
  hairline: "#E2E5EC"
  primary: "#005CE6"
  accent-primary: "#005CE6"
  accent-hover: "#004BB8"
  accent-lapis-focus: "#4C639E"
  accent-active-bg: "#EBF1FC"
  status-danger-ink: "#B42318"
  status-danger-bg: "#FEF3F2"
  status-warn-ink: "#B54708"
  status-warn-bg: "#FFFAEB"
  status-ok-ink: "#067647"
  status-ok-bg: "#ECFDF3"
  canvas-dark: "#0F1115"
  surface-dark: "#171A21"
  hairline-dark: "#272C36"
  ink-primary-dark: "#F3F4F6"
  ink-secondary-dark: "#9CA3AF"
  accent-primary-dark: "#3B82F6"
typography:
  page-title:
    fontFamily: "Inter, -apple-system, 'PingFang SC', sans-serif"
    fontSize: "1.25rem"
    fontWeight: "600"
    lineHeight: "1.35"
  section-heading:
    fontFamily: "Inter, -apple-system, 'PingFang SC', sans-serif"
    fontSize: "0.9375rem"
    fontWeight: "600"
    lineHeight: "1.4"
  body:
    fontFamily: "Inter, -apple-system, 'PingFang SC', sans-serif"
    fontSize: "0.84375rem"
    fontWeight: "400"
    lineHeight: "1.5"
  meta-table:
    fontFamily: "Inter, -apple-system, 'PingFang SC', sans-serif"
    fontSize: "0.75rem"
    fontWeight: "500"
    lineHeight: "1.4"
  data-mono:
    fontFamily: "'JetBrains Mono', 'SF Mono', ui-monospace, monospace"
    fontSize: "0.8125rem"
    fontWeight: "500"
rounded:
  tag: "4px"
  control: "8px"
  panel: "12px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
---

# Visual Philosophy & Atmosphere

Momcozy AD-Growth is a high-frequency financial and ad-operations workbench used 30+ times a day by cross-border media buyers, affiliate managers, and growth leads — **never a marketing landing page**. Its visual character blends **Linear's tactical density**, **Stripe Dashboard's accounting clarity**, and **Atmospheric Glass restraint**.

- **Open straight into live work**: Every screen opens immediately into a compact single-row page bar and live operational data above the fold. Never waste vertical space on hero banners, decorative intros, or giant oversized headlines.
- **Restrained Atmospheric Glass**: Translucent frosted glass (`rgba(255, 255, 255, 0.84)` with `backdrop-filter: blur(16px) saturate(180%)` and a `1px` crisp bottom hairline `#E2E5EC`) is reserved strictly for the **sticky top navigation bar** and **slide-over inspection drawers**. All primary data tables, charts, and forms sit on solid, crisp matte surfaces (`#FFFFFF` on `#F6F7F9` light canvas; `#171A21` on `#0F1115` dark canvas) with zero gradients and zero drop-shadows on resting panels.

## Strict Typography Discipline (3-Tier Workspace Scale)

Following Google's `gemini-frontend-design` anti-slop rules, limit font families to at most two (`Inter / PingFang SC` for UI prose, `JetBrains Mono` for metrics/IDs) and enforce crisp hierarchy through **weight and ink contrast** rather than font-size inflation:
- **Page Title (`20px / 1.25rem`, SemiBold 600)**: Sits inline on the left of a compact header bar alongside primary page controls on the right. **NEVER append a Chinese period (`。`) or English period (`.`) to any UI heading.**
- **Section Heading (`15px / 0.9375rem`, SemiBold 600)**: Anchors table headers, chart titles, and drawer headers directly.
- **Body & Controls (`13.5px / 0.84375rem`)** and **Table / Meta Floor (`12px / 0.75rem`)**: Minimum text size anywhere in the product is strictly `12px`. Every currency figure, ROAS multiplier, percentage, timestamp, Ad ID, and Publisher ID must use `font-variant-numeric: tabular-nums`.

## Geometry & Shape Semantics (Eliminating "Pill Soup")

Never make every element a `9999px` rounded pill. Shape directly communicates interactivity:
1. **Buttons, Inputs & Dropdown Triggers (`8px` radius)**: Crisp tactical corners clearly signal clickable actions. Use at most **one** solid `#005CE6` primary button per view region; secondary actions use `#FFFFFF` fill with `1px solid #E2E5EC`.
2. **Segmented View Switchers (`8px` track / `6px` active thumb)**: Subtle `#F0F2F5` recessed track with a `#FFFFFF` active item (`1px` hairline) or `#EBF1FC` tint for primary navigation tabs. All sub-navigation items wrap cleanly (`flex-wrap: wrap`) with zero hidden overflow menus.
3. **Read-Only Status Tags (`4px` radius)**: Non-interactive status indicators (`P0 直跳劫持`, `3次累犯`, `对账正常`) use a `4px` rectangular badge with soft semantic background (`#FEF3F2` / `#FFFAEB` / `#ECFDF3`) and high-contrast ink — visually distinct from `8px` clickable buttons.
4. **Panels & Unified KPI Ledger Strip (`12px` radius, Zero Nested Boxes)**: Do **not** start every page with 4 bulky, identically shaped giant Bento cards, and do **not** nest bordered cards inside bordered cards. Render top summary metrics as **one compact horizontal ledger strip** (`56px–68px` tall, `22px–24px` tabular numbers) separated by `1px` vertical hairlines, and separate list items inside panels using clean `1px` horizontal row dividers.

## Anti-AI-Slop Prohibitions (Hard Veto List)

1. **NO Pre-Heading Eyebrows or Kickers**: Strictly ban ALL-CAPS English lines above titles (e.g., never write `STEP 02 · BRAND GUARD...`, `01 / 05 · EXECUTIVE COCKPIT`, or `AD-GROWTH / FIELD NOTES`).
2. **NO Backend Code, Booleans, or Defensive Prompt Leakage in UI Copy**:
   - Ban raw config keys or booleans (`max_cost_zero_lock = TRUE`, `allow_monid_paid_wallet = FALSE`, `live_tri_key`, `turbo_corpus`, `cold_shield_heating`).
   - Ban internal engineering mechanics (`显式 POST 触发`, `SSRF 防护已启用`, `200 COMPLETED`).
   - Ban defensive AI disclaimers (`— (未知，不推造)`, `未核实（保留回执）`). If a field has no value, render a clean em-dash `—`.
3. **NO Decorative Chinglish Banners**: Never write `TODAY'S TOP 3 DECISIONS`, `SHOWING 4 / 12 CASES`, `3 NEW LAUNCHES DETECTED`, `FORENSICS DRAWER`, or `LAST 30D`. Write concise, native Chinese operational terms (`今日必办 (3)`, `共 12 单`, `新捕获 3 款`, `取证详情`, `近 30 天`).
4. **Human Operational Microcopy**: Every alert card must read like a seasoned Momcozy ad director speaking to a buyer — concise subject, exact SKU/market, financial impact, and one clear verb button (`直达工单`, `生成拒付函`, `导出 12 组词单`).
