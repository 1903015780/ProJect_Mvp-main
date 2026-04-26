# Ant Design — Design System

## Overview

Ant Design is an enterprise-class UI design language and React component library created and maintained by Ant Group (Alibaba's financial arm). It serves as the foundational design system for internal and external B2B/enterprise products at Ant Group, Alibaba, Tencent, Baidu, Meituan, DiDi, Ele.me, and thousands of other organizations.

**Source:** GitHub repository — `ant-design/ant-design` (https://github.com/ant-design/ant-design)
**Docs reference:** https://ant.design/docs/spec/introduce-cn
**Version explored:** master branch (~v6.x)

---

## Products & Surfaces

| Product | Description |
|---|---|
| **Ant Design (antd)** | Core React component library — the main product |
| **Ant Design Pro** | Enterprise scaffold/template built on antd |
| **Ant Design X** | AI/conversational UI extension |
| **Ant Design Mobile** | Mobile-first component library |
| **Ant Design Charts** | Data visualization built on AntV/G2 |
| **Ant Design Web3** | Web3/blockchain UI components |
| **Ant Design Landing** | Marketing landing page templates |

The primary focus of this design system is the **antd** React component library for web enterprise UIs.

---

## Design Values

Ant Design is built on four core design values:
1. **Natural (自然)** — Behave in conformity with natural rules; reduce cognitive friction
2. **Certain (确定性)** — Minimize ambiguity and establish clear product features
3. **Meaningful (意义感)** — Help users accomplish real goals efficiently
4. **Growing (生长性)** — Evolve with users and contexts; support scalability

---

## Content Fundamentals

### Tone & Voice
- **Professional and efficient** — enterprise-grade, not casual or playful
- **Bilingual by design** — Chinese and English equally first-class (docs, components, i18n)
- **Terse and direct** — UI copy is minimal; labels are short and precise
- **No emoji in UI components** — emoji are absent from component labels; occasional use in docs/community content only
- **Sentence case for English** — "Select date", not "Select Date" (except proper names)
- **Action-oriented CTAs** — verbs lead: "Confirm", "Submit", "Cancel", "Reset"

### Example Patterns
- Buttons: "Submit" / "Cancel" / "Confirm" / "Reset" / "Add" / "Delete"
- Form labels: concise nouns — "Username", "Email", "Date range"
- Error messages: factual and solution-oriented — "Please enter a valid email address"
- Empty states: brief + actionable — "No data" / "暂无数据"
- Placeholders: descriptive hints — "Please select" / "Enter keywords"

### Casing
- English component labels: sentence case
- Chinese: no special casing rules (no ALL CAPS ever)
- Code identifiers: camelCase (tokens), kebab-case (CSS classes)

---

## Visual Foundations

### Color System
Primary blue `#1677ff` is the brand anchor. A 10-step palette is algorithmically generated for each hue using Ant Design's tinycolor-based generator (similar to material color systems).

**Semantic colors:**
- Primary: `#1677ff` (Daybreak Blue)
- Success: `#52c41a` (Polar Green)
- Warning: `#faad14` (Calendula Gold)
- Error: `#ff4d4f` (Dust Red)
- Info: `#1677ff`
- Link: inherits primary blue

**Text hierarchy (on white bg):**
- colorText: rgba(0,0,0,0.88) — primary text
- colorTextSecondary: rgba(0,0,0,0.65)
- colorTextTertiary: rgba(0,0,0,0.45)
- colorTextQuaternary: rgba(0,0,0,0.25)

**Backgrounds:**
- colorBgContainer: #ffffff
- colorBgLayout: #f5f5f5
- colorBgElevated: #ffffff (modals, dropdowns)

Both **Light** and **Dark** themes are first-class.

### Typography
- **Font stack:** `-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, 'Noto Sans', sans-serif`
- **Code font:** `'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, Courier, monospace`
- **Base size:** 14px
- **Scale (7 steps):** 12 / 14 / 16 / 20 / 24 / 30 / 38px
- **Line heights:** computed as `(fontSize + 8) / fontSize` — e.g. 22/14 ≈ 1.57 for body
- **Weight:** 400 normal, 600 semibold for headings/emphasis
- No custom brand typeface — relies on system UI stack + Noto Sans for CJK

### Spacing
- **Base unit:** 4px (`sizeUnit`)
- Scale: 4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 / 48 / 64px
- **Component control heights:** SM=24px, MD=32px, LG=40px
- **Padding inline:** SM=8px, MD=15px, LG=20px

### Border Radius
- XS: 2px
- SM: 4px
- Base: 6px
- LG: 8px
- Outer: 4px (popups/tooltips)
- Pill: full border-radius (for round buttons)

### Shadows / Elevation
Ant Design uses a three-tier shadow system:
- **Level 1** (cards): `0 1px 2px rgba(0,0,0,0.03), 0 1px 6px -1px rgba(0,0,0,0.02), 0 2px 4px rgba(0,0,0,0.02)`
- **Level 2** (dropdowns, menus): `0 3px 6px -4px rgba(0,0,0,0.12), 0 6px 16px rgba(0,0,0,0.08), 0 9px 28px 8px rgba(0,0,0,0.05)`
- **Level 3** (modals, drawers): `0 6px 16px -8px rgba(0,0,0,0.32), 0 9px 28px rgba(0,0,0,0.2), 0 12px 48px 16px rgba(0,0,0,0.12)`

### Animation / Motion
- **Token-based easing functions:**
  - `motionEaseOut`: `cubic-bezier(0.215, 0.61, 0.355, 1)` — standard decelerate
  - `motionEaseInOut`: `cubic-bezier(0.645, 0.045, 0.355, 1)` — standard in-out
  - `motionEaseOutCirc`: `cubic-bezier(0.08, 0.82, 0.17, 1)` — sharp decelerate
  - `motionEaseOutBack`: `cubic-bezier(0.12, 0.4, 0.29, 1.46)` — spring-like
- **Duration:** fast=0.1s, mid=0.2s, slow=0.3s
- **Motion can be disabled** globally via `motion: false` token
- Transitions on buttons: `all 0.2s cubic-bezier(0.645, 0.045, 0.355, 1)`
- Hover states: color/background shifts (no opacity tricks)
- Animations: fade+slide (modals), zoom (tooltips), slide (drawers), collapse (menus)

### Hover / Press / Focus States
- **Hover:** slightly lighter primary (blue-5 `#4096ff`) or light fill background
- **Active/Press:** slightly darker primary (blue-7 `#0958d9`)
- **Focus:** blue outline ring (`0 0 0 2px rgba(22,119,255,0.2)`) — no dotted browser default
- **Disabled:** colorTextDisabled + colorBgContainerDisabled — never remove from DOM

### Borders
- Border color: `#d9d9d9` (colorBorder)
- Secondary border: `#f0f0f0` (colorBorderSecondary)
- Line width: 1px solid
- Components use borders on form elements; cards use shadow instead of border by default

### Cards
- Background: white (colorBgContainer)
- Border radius: 8px (borderRadiusLG)
- Shadow: Level 1 (subtle)
- Optional: 1px border (`#f0f0f0`) instead of shadow
- No colored left-border accent pattern

### Backgrounds & Imagery
- Layout bg: `#f5f5f5` (light) or `#141414` (dark)
- No heavy gradients in UI components
- Illustrations: flat-style, blue-toned; used in empty states
- No background images or textures in UI
- Component backgrounds are white or near-white fills

### Iconography
See `README.md → ICONOGRAPHY` section below.

### Dark Mode
Full first-class dark theme. Background flips to `#141414`, borders to `rgba(255,255,255,0.15)`, text to `rgba(255,255,255,0.85)`. All semantic color tokens remap automatically.

---

## Iconography

Ant Design uses **@ant-design/icons** — a dedicated icon package with 500+ SVG icons in three styles:
- **Outlined** (default) — stroke-based line icons
- **Filled** — solid filled variants
- **TwoTone** — dual-color accent icons

**Usage:** Icons are React components: `<UserOutlined />`, `<CheckCircleFilled />`, `<HeartTwoTone twoToneColor="#eb2f96" />`

**CDN:** Available via `https://unpkg.com/@ant-design/icons/`
**No icon font** — SVG-based only
**No emoji** used in component UI
**Unicode chars:** occasionally used for spacing (CJK letter-spacing tricks)

The icon style is clean, geometric line-art at 1em size by default. Stroke weight is medium — consistent with the overall clean enterprise aesthetic.

> ⚠️ Icon SVG files are not copied into this design system due to the large size of the icon package (~500+ icons). Reference `@ant-design/icons` from CDN in UI kit files.

---

## File Index

```
/
├── README.md                    ← This file
├── SKILL.md                     ← Agent skill manifest
├── colors_and_type.css          ← CSS custom properties: colors, type, spacing, radii, shadows
├── assets/
│   └── logo.svg                 ← Ant Design logo
├── preview/
│   ├── colors-brand.html        ← Brand color scale
│   ├── colors-neutral.html      ← Neutral/text colors
│   ├── colors-semantic.html     ← Semantic status colors
│   ├── colors-palette.html      ← Full preset palette
│   ├── type-scale.html          ← Typography scale
│   ├── type-specimens.html      ← Heading specimens
│   ├── spacing-tokens.html      ← Spacing + radius + shadows
│   ├── components-buttons.html  ← Button variants
│   ├── components-inputs.html   ← Form inputs
│   ├── components-badges.html   ← Tags, badges, alerts
│   ├── components-cards.html    ← Card patterns
│   ├── components-menus.html    ← Navigation components
│   └── components-feedback.html ← Modals, notifications
└── ui_kits/
    └── antd/
        ├── README.md            ← UI kit documentation
        └── index.html           ← Interactive component showcase
```
