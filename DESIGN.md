# CampusMatch Evidence Desk

The shared visual system for CampusMatch. App pages use the same light-first
workbench; public pages use the same type, colour and action tokens.

## Genre and structure

- Genre: modern-minimal.
- App pages: Workbench — full-height navigation, result list and evidence detail.
- Public landing: Split Studio — concise explanation beside a real, fixture-labelled
  employer quote; supporting sections pair each claim with a concrete action.
- App navigation: left side rail on desktop, icon rail at medium widths, bottom
  navigation on mobile. Search, Saved, Alerts and Account remain the mobile tabs.
- Public navigation: edge-aligned wordmark and sign-in link. Footer: one inline
  rule with Privacy, Terms and contact.

## Colour

Use the tokens in `web/app/tokens.css`; components must not introduce raw colours.
Light is the default. Dark follows the system unless the user chooses a theme.

The only use of `--evidence-mark` is the exact employer-text span shown inside a
verbatim quote. Pine is reserved for actions, links, focus and selected navigation.

## Typography

- UI: Instrument Sans, variable, weights 400–700.
- Employer quotations: Newsreader, variable, weights 400–700.
- UI sizes: 12/16, 13/20, 14/20, 16/24, 20/28, 24/32; 40/44 is landing-only.
- Quotes: 16/26. Use tabular numerals for pay, dates and counts.
- Sentence case. No italic headings or all-caps labels.

The font files and OFL licenses are self-hosted in `web/app/fonts/`.

## Geometry and interaction

- Four-pixel base spacing; use the named tokens.
- Controls: 6px radius. Panels and dialogs: 10px. Avatars and switches only may
  be fully round.
- One-pixel borders. Shadows only for floating menus, drawers, dialogs and toasts.
- Desktop controls are 36px high; mobile targets are at least 44px.
- Use Lucide icons only when they improve recognition.
- Motion is action feedback only: 120–180ms, transform/opacity, reduced-motion aware.
- Search results and evidence panes scroll independently; the app viewport does not.

## Shared invariants

- Listing text is untrusted and is always rendered as text, never HTML.
- Employer evidence is verbatim. Only exact evidence spans receive the marigold mark.
- Fixture content is labelled as fictional. Live status and source dates reflect
  backend fields without conflating observation and link-verification timestamps.
- The browser calls the API only through same-origin `/v1`.
- Static export remains supported. Routes use static pages and query parameters;
  no server actions, middleware, server cookie reads or unbounded dynamic routes.
