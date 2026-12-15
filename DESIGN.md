# Design Direction: Journal Desktop

Reading this as: student academic desktop client for TOP Academy, in a calm mint-and-slate utility style, dial `ENERGY 1 / RHYTHM 2 / MOTION 1`.

Dial: ENERGY 1 / RHYTHM 2 / MOTION 1

## Visual Identity & Palette (R-01, R-29)
- **Canvas (`#91BCB4`) & Surfaces (`#FFFFFF`, `#F2F6F5`)**: Calm mint-teal workspace frame separating white data cards from the window background without heavy shadows.
- **Navigation Rail (`#1F2D3A`)**: High-contrast dark slate sidebar anchoring the 4 primary sections (`Главная`, `Расписание`, `Успеваемость`, `Домашние задания`).
- **Primary Accent (`#00838F`, hover `#006974`)**: Deep teal used sparingly for active navigation indicators, primary actions, progress bars, and focus rings.
- **Semantic Status Tokens**: Checked (`#006974` on `#E0F2F1`), active/warning (`#B45309` on `#FEF3C7`), overdue/error (`#B91C1C` on `#FEE2E2`), submitted/demo (`#0369A1` on `#E0F2FE`), all verified at >= 4.5:1 WCAG AA contrast.

## Theme Policy (R-21)
- **Light-only desktop palette (`JOURNAL_LIGHT_THEME`)**: The app intentionally ships a single light theme tailored for daytime study readability and aligned with the TOP Journal web client, rather than maintaining an unverified dark mode.

## Typography (R-06)
- **Primary UI (`Segoe UI`, 10pt)**: Native Windows desktop legibility for Cyrillic schedules, grades, and homework descriptions.
- **Monospace (`Cascadia Code, Consolas`)**: Used strictly for tabular time ranges, pair indices, and numeric grade averages.

## Radius Hierarchy (R-11)
- **`4px`**: Compact badges, calendar cells, and scrollbars.
- **`6px` - `8px`**: Buttons, inputs (`QLineEdit`, `QComboBox`, `QPlainTextEdit`, `QDateEdit`), list/table containers, and homework cards.
- **`10px` - `12px`**: Top-level dashboard panels, modals, and login card.
- **`14px` (pill)**: Reserved exclusively for filter pills (`filterPill`), schedule mode switches (`scheduleModeBtn`), and card hover action pills (`hwOverlayBtn`).

## Icon Policy (R-04)
- **Navigation & Documents**: Programmatic `QPainter` vector-style pixmaps (`_make_nav_icon`, `_make_doc_pixmap`) so icons match the stroke weight and color tokens without external icon-pack bloat.
- **Directional Controls**: Compact typographic glyphs (`‹`, `›`, `▾`) used only for previous/next stepping and dropdown triggers, paired with explicit `setAccessibleName` labels.

## Motion (R-19)
- **MOTION 1**: Subtle smooth wheel scrolling (`SmoothScroller`) and short section cross-fade (`StackFadeTransition`, 170ms) only; no decorative bounce or idle animations.
