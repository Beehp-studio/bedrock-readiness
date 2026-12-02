# Design, accessibility and device range (UX, A11Y, RANGE, I18N)

## Contents
- Direction first (UX-1)
- Generic-AI tells to check against
- Contrast and states (UX-2, UX-3)
- Accessibility: WCAG 2.2 AA (A11Y-1 to A11Y-10)
- Device range (RANGE-1 to 4, PLAT-2)
- Language and locale (I18N-1)

## A written design system (UX-1)
New UI is checked against a written design system (DESIGN.md or a token file). What it contains is the team's
choice; a useful template, which some teams lock as a "Direction" before building anything new:
1. Subject: what the product is and who it's for, in one line.
2. Palette with named hex values and its 60/30/10 split (base, support, accent).
3. Type: families, sizes, weights, tabular numbers where numbers line up.
4. Layout: widths, grid, density, where the main action lives on phone and desktop.
5. Components: buttons, fields, lists, empty and error states.
6. Motion: durations, easing, what moves and what never does.
7. Icons: one set, never AI-drawn.
8. 3-5 reference images.
9. A never-list.
10. Standing checks carried from past reviews.
Process: direction, then a static mock on phone and desktop shown to the owner, then build after their yes, then a
review by a fresh agent with no chat history.

## Optional house checks: generic-AI tells
Some teams also check new UI against a list of tells that make it look machine-made:
Pills everywhere, excessive italics, a default display serif, negative tracking on body text, over-detailed UI,
too many dividers or bordered containers, many shades and opacities of one colour, section numbering and eyebrows
above headings, ALL-CAPS subtitles, gradient backgrounds, dithering or ASCII loaders, squircles everywhere, too much
monospace, decorative side stripes on cards, verbose copy, full stops on headings (unless deliberate, like a wordmark).

## Contrast and states (UX-2, UX-3)
- Contrast: 4.5:1 for body text, 3:1 for large text and for control edges and focus indicators (WCAG 1.4.3, 1.4.11).
- Every slow action answers at once (within 100 ms), shows the wait (progress or a skeleton the shape of the content
  once it passes 400 ms), and confirms in place; a loader resolves into the result in place. A failed request says
  what happened and offers a retry, never an endless spinner or a blank screen.
- Empty, error, offline and "no permission" states are written, in plain words, with the next step.
- Form errors: one line under the field, only a wrong code shakes, never a modal for a field error.

## Accessibility: WCAG 2.2 AA (A11Y-1 to A11Y-10)
- **A11Y-1** Keyboard: everything reachable and usable; visible focus that isn't hidden by sticky bars (2.4.11 Focus Not Obscured).
- **A11Y-5** Targets at least 24 by 24 CSS px (2.5.8); 44 px for primary touch targets.
- **A11Y-3** Labels and names on every control (4.1.2); meaningful images have alt text (1.1.1); status messages announced (4.1.3).
- Dragging has a non-drag alternative (2.5.7); help is in a consistent place (3.2.6); no re-entering known data (3.3.7);
  sign-in doesn't rely on a memory test (3.3.8: passkeys and paste allowed).
- **A11Y-4** A screen-reader pass on the main flows (NVDA, VoiceOver or TalkBack), recorded as a manual check.
- **A11Y-2** Reduced motion respected; animation uses transform and opacity; nothing flashes more than 3 times a second.
- **A11Y-6** Forms: every field has a visible label and any instructions it needs; an error names the field in text
  beside it and says how to fix it (3.3.1 to 3.3.3).
- **A11Y-7** Reflow and language: usable at 320 px wide and with text at 200%, with no sideways scroll or lost
  content; `lang` on the page, and on any passage in another language; captions for audio and video, a text
  alternative for an audio-only or video-only clip, and audio description where the pictures carry meaning.
- **A11Y-8** Real structure. One `h1`, headings that don't skip a level, `main`, `nav` and `header` landmarks, a skip
  link or landmarks to pass repeated blocks, a `<title>` that names the page, real lists and tables, link and button
  text that makes sense out of context (never a bare "click here"), `autocomplete` on name, email, phone, address,
  password and one-time-code fields, real text instead of pictures of text, and more than one way to reach a page. Script proof: parse each page and
  template; an automatic checker (axe or similar) in a browser test covers the rendered result. Break: turn the page's
  `h1` into a styled `div`.
- **A11Y-9** Not by colour, hover, motion or the clock alone. State is never shown by colour, shape or position only
  (add text or an icon). Anything shown on hover or focus can be dismissed with Escape, can be hovered itself and
  stays until dismissed. Anything that moves, scrolls or updates by itself for more than 5 seconds can be paused,
  and sound that plays for more than 3 can be stopped. A time limit warns first and can be extended (a sign-in that
  expires by design says so). Line height 1.5, paragraph spacing 2 times, letter spacing 0.12 and word spacing 0.16
  times the font size don't cut anything off. Portrait and landscape both work. Nothing needs shaking or tilting.
  Mostly a `manual` pass with notes; the pause control and the Escape key can be tested (break: remove the pause
  control).
- **A11Y-10** Predictable and forgiving. Actions fire when the finger or button comes up, so sliding away cancels.
  Every swipe, pinch or drawn path has a one-finger tap alternative. The words you can see on a control are in its
  accessible name. Single-key shortcuts can be turned off or changed. Moving focus or typing never submits, navigates
  or opens something by surprise. Navigation and the help link sit in the same place on every page. Something
  already entered isn't asked for again. Anything legal, anything that costs money and anything that deletes can be
  reviewed, confirmed or undone. Test: the delete and pay flows need a second step or offer an undo. Break: delete
  on the first press.

## Device range (RANGE-1 to 4, PLAT-2)
- Phones 360-430 px wide, tablets, desktop up to 4K at 100-200% scaling. No sideways scroll; inputs at 16 px so
  phones don't zoom; safe areas respected; real tap targets.
- Light and dark; slow network (throttled 3G) and offline; a mid-range Android and an older iPhone, or throttled to match.
- High-DPI: icons and images sharp at 2x and 3x; desktop windows not clipped at 150-200% scaling.
- Every screen size (RANGE-4): a script opens each main page at 1280x800, 1920x1080, 2560x1440 and 3072x1728 (a 4K
  screen at 125%) through the project's browser launch helper (`templates/browser-launch.mjs`, ready to copy; UX-3,
  A11Y-9 and A11Y-10 use the same one), and fails when: the page scrolls sideways; the main
  content is under half the window width with no reason written down; a sticky or fixed element is taller than the
  window (its bottom can't be reached); body text is under 16 px or any text under 12 px; a paragraph runs past 90
  characters; or a font size isn't on the type scale in DESIGN.md. Break patch: cap the page at 1000 px, or make a
  sidebar sticky with more items than fit. Found on bedrock's own readiness page: a 1120 px strip on a 4K screen with
  a sticky column of 127 checks whose bottom couldn't be reached (23 Nov 2026).

## Language and locale (I18N-1)
Dates, times, numbers, currencies and plurals formatted by locale; no text baked into images; layouts survive text
30% longer and right-to-left scripts if the app ships in those markets.

