# CampusMatch web design

## Surfaces and color

- Keep both light and dark palettes in `web/app/tokens.css`. Put a soft, colorful gradient behind the workspace so glass has visible color to blur.
- Use glass on the sticky search toolbar, assistant, and dialogs. Keep job cards solid. This limits the number of blurred surfaces.
- Use roughly 60–75% white in light mode and 8–14% in dark mode, with a 16–24px blur, saturation, a translucent 1px border, an inset highlight, soft shadow, and generous rounding. Keep the solid fallback for reduced transparency and browsers without the necessary support.

## Layout and readability

- Start at 360px and then adapt the layout for larger screens. Keep focus rings visible and meet WCAG AA text contrast in both themes.
- Keep listing titles, employers, locations, work mode, and employer evidence easy to scan. Give the verified HTTPS employer link priority and keep the verification timestamp quieter.
- Make stale or delayed information noticeable with a calm treatment. Keep empty, loading, and error states distinct.

## Motion

- Use quick, interruptible feedback for presses, filter changes, and panels. Keep blur static and avoid decorative motion that slows common tasks.
- Prefer opacity and transform. Respect reduced motion and keep the controls usable without their transitions.
