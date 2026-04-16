```markdown
# Design System Specification: High-Tech Editorial

## 1. Overview & Creative North Star
This design system is built on the tension between machine precision and human narrative. We are moving away from the "SaaS-dashboard-in-a-box" aesthetic toward a **Creative North Star: The Informed Intelligence.**

The experience should feel like a premium AI research tool meets a top-tier data journalism publication. We achieve this by breaking the rigid, boxed-in grid of modern software. Instead of standard cards, we use intentional asymmetry, overlapping layers, and high-contrast typography scales. This is not just a tool; it is a curated environment for high-stakes decision-making.

---

## 2. Color & Surface Philosophy
The palette is anchored by a high-contrast relationship between deep charcoal (`on-background`) and a warm, paper-like off-white (`background`).

### The "No-Line" Rule
Standard UI relies on 1px borders to separate content. In this system, **borders are prohibited for sectioning.** Boundaries must be defined solely through background color shifts or subtle tonal transitions. For example, a sidebar should be defined by `surface-container-low` sitting against a `surface` background, not a line.

### Surface Hierarchy & Nesting
Treat the UI as a series of physical layers—like stacked sheets of fine paper or frosted glass.
- **Base Layer:** `surface` (#fafaf5) for main page real estate.
- **Secondary Containers:** `surface-container-low` (#f4f4ef) for grouping related content.
- **Interactive Layers:** `surface-container-highest` (#e2e3de) for elements that require the user's immediate focus, such as active states or elevated panels.

### The Glass & Gradient Rule
To achieve a "High-Tech" feel, use **Glassmorphism** for floating elements (modals, navigation bars, tooltips). 
- **Token:** `surface-container-lowest` at 80% opacity with a `24px` backdrop-blur.
- **CTAs:** Use a subtle linear gradient transitioning from `primary` (#0058be) to `primary-container` (#2170e4) at a 135-degree angle. This adds a "soul" to the blue that a flat hex code cannot provide.

---

## 3. Typography: The Dual-Tone Voice
The typography is the backbone of the editorial feel. We pair a high-utility sans-serif with a narrative-driven serif.

- **The Voice (Newsreader):** Used for `display`, `headline`, and narrative body text. It signals authority and deep-dive research.
- **The Engine (Inter):** Used for `title`, `label`, and `body-sm`. It signals technical precision and interface utility.

### Typography Scale
| Role | Font Family | Size | Intent |
| :--- | :--- | :--- | :--- |
| **Display LG** | Newsreader | 3.5rem | High-impact editorial headers |
| **Headline MD** | Newsreader | 1.75rem | Section titles for data narratives |
| **Title LG** | Inter | 1.375rem | Functional interface headers |
| **Label MD** | Inter | 0.75rem | Metadata, buttons, and tiny data points |

*Note: Always use a tight letter-spacing (-0.02em) for Inter labels to maintain a professional, "tech" look.*

---

## 4. Elevation & Depth
Depth is achieved through **Tonal Layering** rather than traditional structural shadows.

### The Layering Principle
Instead of a shadow, place a `surface-container-lowest` card on a `surface-container-low` section. This creates a soft, natural lift that mimics heavy-stock paper.

### Ambient Shadows
When a "floating" effect is mandatory (e.g., a dropdown), shadows must be extra-diffused:
- **Shadow:** `0px 12px 32px rgba(26, 28, 25, 0.06)`
- **Color:** The shadow should be a tinted version of `on-surface` to mimic natural ambient light.

### The "Ghost Border" Fallback
If a border is absolutely necessary for accessibility (e.g., input fields), use a **Ghost Border**: 
- `outline-variant` (#c2c6d6) at **20% opacity**. 
- **Strictly forbid** 100% opaque, high-contrast borders.

---

## 5. Components

### Buttons
- **Primary:** Gradient fill (`primary` to `primary-container`). Roundedness: `md` (0.375rem). Text: `label-md` in `on-primary`.
- **Secondary:** Transparent fill with a `surface-container-highest` background on hover. No border.
- **Tertiary:** Newsreader Serif text with a subtle underline in `surface-tint`.

### Cards & Narrative Blocks
- **Forbid dividers.** Use vertical white space or a shift to `surface-container-low`.
- **Editorial Asymmetry:** In large cards, align the `headline-md` to the top-left, but place the `body-sm` metadata in the bottom-right to create a dynamic visual path.

### Prediction Market Indicators
- **Positive/Growth:** Use `tertiary` (#186a22) for text and `tertiary-container` (#358438) for muted background chips.
- **Negative/Risk:** Use `error` (#ba1a1a) for text and `error_container` (#ffdad6) for backgrounds.
- *Direction:* These should feel "muted professional," never neon.

### Input Fields
- **Style:** A flat `surface-container-low` background with a `sm` (0.125rem) bottom-only "active" line in `primary` when focused. No box-outline.

---

## 6. Do's and Don'ts

### Do
- **Use "Breathing Room":** Increase your white space by 20% more than you think you need. Editorial design relies on the "unfilled" space.
- **Mix Font Families:** Use a `label-sm` (Inter) directly above a `display-md` (Newsreader) to show the relationship between metadata and the lead story.
- **Layer with Purpose:** Use `surface-bright` for highlights and `surface-dim` for background context.

### Don't
- **Don't use 1px solid lines.** They break the editorial flow and make the UI feel like a legacy spreadsheet.
- **Don't use pure black.** Use `on-background` (#1A1C19) for all text to maintain a soft, premium feel.
- **Don't over-round.** Stick to `md` (0.375rem) for cards and `full` for chips. Avoid "bubble" aesthetics.
- **Don't use standard icons.** Use thin-stroke (1px or 1.5px) icons to match the sharp weight of Inter.