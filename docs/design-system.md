# AEGIS / DPDP Shield — Design System (Phase 8)

## Aesthetic Direction
Precision security operations interface combining crisp hairline borders, tabular numerals, dark-first high-contrast surfaces, and disciplined semantic accent tokens. Zero gratuitous glassmorphism, glow spam, or decorative illustrations.

## Semantic Color Tokens (`frontend/app/globals.css`)
| Token | Dark Theme | Light Theme | Semantic Usage |
| :--- | :--- | :--- | :--- |
| `--aegis-bg` | `#101522` | `#F4F7FC` | Main canvas |
| `--aegis-sidebar` | `#141B2B` | `#EAF0FA` | Navigation rail & header |
| `--aegis-card` | `#192337` | `#FFFFFF` | Primary panels & tables |
| `--aegis-elevated` | `#202C42` | `#F0F4FC` | Popovers, tooltips, hover rows |
| `--aegis-border` | `#303B50` | `#CBD5E6` | Structural dividers |
| `--aegis-text` | `#F4F7FF` | `#0F172A` | Primary text |
| `--aegis-muted` | `#AAB8D0` | `#475569` | Secondary labels & timestamps |
| `--aegis-mint` | `#55E6C1` | `#0D9473` | Healthy states, verified erasure, protected |
| `--aegis-indigo` | `#7C83FF` | `#4F56E8` | Tokenization, policy intelligence, charts |
| `--aegis-cyan` | `#35B8F4` | `#0284C7` | Request IDs, providers, infrastructure |
| `--aegis-amber` | `#F4B860` | `#B45309` | Pending, retention holds, unknown retention |
| `--aegis-coral` | `#FF647C` | `#DC2645` | Blocked requests, critical errors, destructive actions |

## Reference Patterns Adopted
Patterns were studied conceptually from standard Next.js App Router, Tailwind CSS, TanStack Query, and Recharts dashboard conventions (without running untrusted remote scripts or blindly cloning templates): collapsible grouped sidebar, semantic CSS variables for dark/light themes, real-data-only widgets, tabular numerals, and explicit empty/error states.
