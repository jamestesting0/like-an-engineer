---
name: Like an Engineer
description: A calm, plain-language companion workspace for people who build software with an AI agent.
colors:
  accent: "#1f2924"
  accent-hover: "#36423c"
  accent-soft: "#e7e9e3"
  accent-ink: "#16201c"
  focus: "#1a6155"
  brand: "#1a6155"
  page: "#f3f3ee"
  surface: "#fbfbf8"
  sidebar: "#ecede6"
  raise: "#ffffff"
  sunk: "#eff0ea"
  ink: "#16201c"
  ink-2: "#46524d"
  ink-3: "#5d6963"
  line: "#dadfd5"
  line-2: "#e8eae3"
  selection: "#d8ddd2"
  neutral-soft: "#e6e8e1"
  ok: "#1c6a45"
  ok-mid: "#5fa781"
  ok-low: "#a9d2b9"
  ok-soft: "#ddefe3"
  warn: "#8a5200"
  warn-mid: "#d59a3a"
  warn-soft: "#f6ead1"
  bad: "#a2342a"
  bad-soft: "#f6e0db"
  info: "#2b5885"
  info-mid: "#6f9acb"
  info-soft: "#e0e9f3"
  dark-page: "#101412"
  dark-surface: "#161b18"
  dark-ink: "#e5ebe7"
  dark-accent: "#e5ebe7"
  dark-accent-hover: "#ffffff"
  dark-focus: "#86cfb1"
  dark-brand: "#86cfb1"
  dark-selection: "#2c3631"
  dark-neutral-soft: "#222925"
typography:
  page-title:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "28px"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  page-title-phone:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "24px"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-0.02em"
  section-title:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "17px"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  body:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  detail-title:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "22px"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-0.015em"
  wordmark:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "21px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.03em"
  lead:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  control:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "14px"
    fontWeight: 550
    lineHeight: 1.35
  meta:
    fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.45
  id:
    fontFamily: "ui-monospace, SF Mono, Menlo, Consolas, monospace"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  mark: "4px"
  tag: "6px"
  small: "8px"
  control: "9px"
  option: "10px"
  panel: "12px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "14px"
  lg: "22px"
  xl: "34px"
components:
  button-primary:
    backgroundColor: "#1a6155"   # dark theme #2f7a64; white text in both
    textColor: "#ffffff"
    rounded: "{rounded.control}"
    padding: "7px 14px"
  button-primary-hover:
    backgroundColor: "#154f46"   # dark theme #378a71
  button-secondary:
    backgroundColor: "transparent"
    border: "1px {colors.line}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "7px 14px"
  chip:
    backgroundColor: "transparent"
    border: "1px, the status colour at 42%"
    textColor: "the status colour, or {colors.ink-2}"
    rounded: "{rounded.pill}"
    padding: "2px 10px"
  count-badge:
    backgroundColor: "{colors.neutral-soft}"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.pill}"
    padding: "0 6px"
  tab-pill-current:
    backgroundColor: "{colors.selection}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "4px 14px"
  panel:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.panel}"
  input:
    backgroundColor: "{colors.raise}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 11px"
  nav-item-current:
    backgroundColor: "{colors.selection}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 10px"
---

# Design System: Like an Engineer

## Overview

**Creative North Star: "The engineer's notebook, opened for the owner"**

LAE's web app is where someone who doesn't code sees what their agent has done, and what it needs from them. It's a working surface, not a showcase:
- warm off-white paper, ink for anything you can act on, colour only where it means something, and hairline structure;
- plain words carry the meaning, so colour never has to;
- the system map and flows are the only spatial surfaces, drawn on a dot-grid canvas.

The world comes from the earlier LAE demo the owner pointed to, refined for non-coders and the UI clarity standard (`docs/UI-CLARITY-REQUIREMENTS.md`).

**Key Characteristics:**
- What needs the owner comes first. Proof of progress is shown honestly, in three strengths.
- Colour means state, never decoration. One sans family; mono only for IDs and commands.
- Every screen makes sense at a glance: nothing on it repeats, explains the obvious, or competes with what matters.
- Status is always a word plus a shape plus a tone.
- List and detail, inline actions, named disclosures for technical detail.

## Colors

### Actions
- **Action green** (`#1a6155`; dark theme `#2f7a64`, white text in both): the one main button of an area. Links and quiet actions are Ink.
- **Selection** (`#d8ddd2`; dark theme `#2c3631`): the one fill for whatever is selected (see Selection below), with Ink text. **Neutral Soft** (`#e6e8e1`; dark `#222925`) fills a state chip without a tone and a count badge; it is never used for a selection.
- **Focus** (`#1a6155`; dark theme `#86cfb1`): keyboard focus rings only, in the palette's own green (at least 3:1 against every surface in both themes; a ring is an outline, never a fill, so it never reads as a status).
- **Brand green** (`#1a6155`; dark theme `#86cfb1`): the logo mark only.

### Neutral
- **Paper** (`#f3f3ee`), **Surface** (`#fbfbf8`), **Sidebar** (`#ecede6`), **Raise** (`#ffffff`) and **Sunk** (`#eff0ea`): every surface is lightly tinted toward the green.
- **Ink** (`#16201c`), **Ink 2** (`#46524d`) and **Ink 3** (`#5d6963`): body text, secondary text, metadata. All at least 4.5:1 on Surface, on Neutral Soft, and on the Selection fill of a selected row (where muted words step up to Ink 2).
- **Lines** (`#dadfd5`, `#e8eae3`): hairline borders and dividers.

### Status tones
Green (`ok`), amber (`warn`), red (`bad`) and blue (`info`), each with `-soft` backgrounds for chips and `-mid` fills for progress segments.

**The Hatch Rule.** In progress bars, the *reported* segment is hatched, so unverified proof is distinguishable without colour. Hatching is used only for that meaning (and for "worked before later changes"), never as decoration.

**The Three Proofs Rule.** Confirmed, evidence attached and reported working use solid, mid and light green, plus a distinct glyph and word each. They're never merged into one "done".

**The Colour Means State Rule.** Colour is reserved for meaning, because too much colour is the most common reason dashboards are hard to read. Each hue has exactly one job:

| Hue | Means | Used for |
|---|---|---|
| Green | Works, and it's proven | Confirmed, still passing, checked with evidence, reported (hatched) |
| Amber | Needs a look | Built but not checked, needs re-check, worked before later changes, not saved yet, out of date, waiting a long time |
| Red | Broken | Problem reported, check now fails, an error |
| Blue | In progress | Being built |
| Grey | Not started, or inactive | Planned, not started, undone, paused, dropped |

- **Never colour alone** (WCAG 1.4.1): every coloured state also has its word and a shape. Green and red differ in shape (tick, triangle) and lightness, not only in hue.
- **Strength follows urgency.** Solid colour only where the owner should act (a red "Problem reported" chip); elsewhere just the glyph and word are coloured. At most one solid coloured element per row.
- **A calm page is mostly neutral.** When many rows would be amber or red, group them under one heading ("Needs attention") rather than colouring a whole list.
- **Same meaning in both themes:** dark-theme hues are lighter, with text at 4.5:1 and graphics at 3:1 on their backgrounds.
- **Design in grey first:** a screen must make sense in greyscale before colour is added.

## Typography

One system sans for everything. Mono is reserved for identifiers (`BK-4`, `DEC-…`), commands and checkpoints. Numbers are tabular.

### Hierarchy
Four sizes and two weights beyond regular, and nothing else (`app_lint.mjs` checks every text on every page):
- **Title** (600, 26px): the page's title, and a record's title on its own page.
- **Section title** (600, 16px): panel and section headings, and the lead under a title.
- **Body** (400, 15px / 1.5): prose and list items, capped near 70ch in reading panes. A row's title is 500, never bold; buttons and tabs are 500.
- **Meta** (400, 13px): dates, attribution, legends, counts, a row's one quiet line.
- **ID** (mono 12px, Ink 3): plain grey text beside, never inside, the title; never a box.
- **Wordmark** (600, 21px): "lae↗" in the sidebar only. Code and diagrams keep their own sizes.

**The No Kicker Rule.** No eyebrow labels above headings. The heading carries its own weight.

## Layout

- **Shell:** a 248px sidebar plus content up to 1160px wide.
- **Columns:** two-column screens use about 1.5fr / 1fr. The map uses about 2.1fr / 1fr, so the canvas gets the width.
- **Responsive:**
  - below 1080px everything collapses to one column;
  - below 760px or in short touch landscape, the phone gets a bottom dock with Home, Needs you, Map, History and Menu. Menu keeps the full sidebar, search and pending actions, opening above the dock. Safe-area insets keep the dock clear of screen edges;
  - on phones, buttons are at least 44px tall and inline links at least 24px.
- **Spacing rhythm:** 4 / 8 / 14 / 22 / 34px, with more space above a heading than below it.
- **Actions sit beside the record they change:** approve on the version row, "It works" inside the requirement.

## Elevation & Depth

The surface is flat. Hierarchy comes from borders, tint and spacing.

### Shadow Vocabulary
- **Toast:** `0 8px 24px rgb(0 0 0 / .18)`.
- **Mobile menu:** a light upward shadow, behind the dock.
- **Map controls and popovers:** the map's own controls on its corner (zoom and full screen) `0 1px 3px rgb(16 20 18 / .14)`, as they sit over the canvas; a popover (the map's Key) `0 10px 30px rgb(16 20 18 / .22)`.

Nothing else casts a shadow.

## Shapes

12px panels, 10px option cards, 9px controls, 8px small surfaces (skip link, code blocks), 6px ID tags, 4px inline highlights in version diffs, pill chips. The map's nodes are 10px-radius rectangles:
- **solid:** built parts;
- **dashed:** planned parts;
- **dotted on Sunk:** context ("Outside this part").

## Components

Every page builds from one shared set of components (`src/lae/web/static/app/components.js`) and one stylesheet (`app.css`); a page never writes its own markup or inline style for a pattern that has a component. The scripts are split by area (`core.js`, `components.js`, then one file per page or area), served as static files the page lists.

| Component | Function | Used for |
|---|---|---|
| Status chip | `chip(label, tone)` | a state: a thin outlined pill in its colour |
| Tab bar | `tabBar(label, items, current)` | the views of one place, as pills |
| Card heading row | `cardHead(title, end, id)` | a card's title and what sits at the row's end |
| Disclosure | `disclosure(summary, body)` | detail one click away |
| Count badge | `countBadge(n, unit)` | a number beside a heading, tab or row |
| Action | `action(label, {href \| attrs, aria, ic})` | an action standing on its own: a verb of at most two words, the full meaning in `aria` |
| Actor | `actor(who)` | who does a step: an icon only (a person for you, the agent's for your agent, a cloud for a service), the name in its tooltip and accessible name |
| Heading-row navigation | `iconLink(icon, label, href)` | going somewhere from a card's heading row |
| Segmented control | `segc(…)` | a choice of two to four |
| List row | `listRow({href, id, title, sub})` | a row that opens its record: a grey ID, the title at weight 500, one quiet line |
| Empty state | `emptyCard(text, action)`, `emptyLine(text)` | what will appear and how, when there is nothing to show |
| Focused review | `focusReview({key, label, items, body, answers})` | a long list of one question, asked one item at a time |
| Popover | `popover(id, trigger, body, {cls, label})` | a small panel a button opens over the page (the map's Key, what may be out of date); Esc or a click outside closes it |
| Date | `fmtAt(iso)` | "Today, 10:04", "4 Dec, 10:04"; a bare time only under a heading naming the day |

### Selection
There is one selected look: the **Selection** fill, Ink text, weight 600. It is used wherever a place or a choice is selected: the sidebar's current page, the current tab, a segmented control's choice, a filter that is on, a pressed toggle, a selected row, card or step, a highlighted suggestion. A selection is never shown only by an underline or a border. (A selected row of running text, such as a flow's step, keeps its weight: the fill marks it, so its words don't reflow under the pointer.) Tabs are a **pill bar**: quiet pills, the current one filled; a label keeps the width of its bold self, so selecting one moves nothing. A box on a diagram (a map part of any kind, a workflow's step) is selected the same way: the fill, no outline. An outline is keyboard focus only.

### Links and buttons
- **Underlined text links appear only inside sentences.** A row that opens something is the link itself (see Rows and cards), never underlined.
- **Related record links** use the secondary outline in their resting state, including inside expanded requirements. Align the label with the first line of the linked text.
- **A button's label is a verb of at most two words** ("Adopt", "Approve", "Save", "Copy", "Not now", "Set aside", "Show all", "Request changes"). What it acts on is in the heading or text around it and in the button's accessible name, which starts with the words it shows ("Adopt Email each order", "Approve version 2", "Copy as a message to Lena"). The same action has the same word everywhere: **Copy** for a message to paste, **See all** to go to the full list, **Show more** / **Show all** to open more in place, **Ask agent** to queue a request for your agent, **Approve** / **Request changes** for a version. `app_lint.mjs` fails a longer label; an exception needs a reason in its allow-list.
- **An action standing on its own** ("Open", "See all", "Show files", "Not now", "Show more") is the quiet button: its words alone, Ink 2, a soft fill under the mouse.
- **Navigation on a card's heading row** is an icon button whose tooltip and accessible name say where it goes ("All work in History"); it is not a line of its own.
- **Jumps within a page** (the guide's sections) are a row of pills.
- **A universal action is its icon:** Copy, Download and Export, Close, Back, Search, Filter, Undo, Edit, Remove, Add, Settings, Show on the map, Show files, More. One icon per meaning across the app; the button is quiet, 32 px (44 on touch), with its name in its tooltip and accessible name; Copy shows a check for a moment once it has copied. A decision keeps its words (Adopt, Approve, Agree, Save, Not now, Report problem, Check, Answer). The report form uses a labelled Add picture button so the attachment picker is discoverable before a picture has been added. A button with words has no icon.
- **A set of actions is one set:** beside a main button every button has its height, radius and type; the other is a secondary button (an outline on a raised face, ink words at 7:1 or more), never bare grey text. A quiet text button stands alone. **A label has one style everywhere**: Approve is primary wherever it is, Add idea is the outlined button, an optional chore ("Add reasons") is quiet.
- **A confirm/deny pair is one joined control** ("Right · Not right"): two halves of one outline.
- **A row that opens is itself the link** (a map card's title opens its part; never a row of identical "Open" buttons).
- **A record opens one way:** as its own page, with a crumb back to the list it came from (a decision, a piece of work, a client note, a plan).
- **Filters:** search, then one **Filter** button that says how many are on, at every width; the sort and filters open under it.
- **Primary:** Action green fill, white text. One per area. **Secondary:** a subtle outline, no fill; a soft fill under the mouse. **Quiet:** words alone, a soft fill under the mouse. Every button has hover, focus and disabled states.

### Rows and cards
- **One alignment line per row:** whatever trails a row's title (a count, a status, a time, a chevron, a button, the last cell of a table row, Copy beside a command) is centred on the title's first line, in every list, table, card heading and disclosure.
- **At most two framed surfaces nested** (a section, an item in it). A code block inside a disclosure has no frame of its own.
- **Dividers run straight across the row**, never with rounded ends; the row's hover box is drawn behind it.
- **Every list is the same row:** Features, All requirements, History, Home, Needs you, Plans, Studies, Search and decisions share the side padding, the title (15 px, 500), the hover box and the chevron. History's days are quiet labels inside one list, and a time trails its title. Nothing in a row is underlined under the mouse.
- **A row that opens something is one target:** the whole row is the link (its title link covers it), it fills under the mouse, and a chevron at its right says it opens. Buttons inside it stay their own targets. Nothing in it is underlined.
- **A short list (up to six rows) shows each row as its own card**, with an 8px gap. **A long list is one surface with dividers**; its row becomes a box only under the mouse. Tables whose rows open something follow the long-list rule.
- **A row that opens in place** (a risk, Technical detail, "What your agent reads") is a hover card too: the whole row toggles, its chevron at the right turns as it opens, and what it opens follows inside the same card. A risk's severity is a small dot in its colour, not a warning sign.
- **Who does a step is an icon only,** in the step's left column beside its number: never "You" or "Your agent" in words, and never on a line of its own. The name is in the icon's tooltip and accessible name.

### Chips and counts
- **Status chips:** a thin outlined pill in the status colour, with no fill and no icon (the owner's choice, 4 Dec): the word says the state, the colour its tone. A state without a tone (Idea, Planned, Adopted) is grey. At most one per row. Kinds and categories ("Bug fix", "Feature plan") are muted text, never pills.
- **Count badges:** a small number in a quiet pill beside a heading, a tab or a row, with no unit word where the heading or row already names what it counts ("Connections" with a badge "2"; a connection's row with a badge "1"). The unit is in the badge's tooltip and, for screen readers, in hidden words ("2 links").
- **Inside a sentence a count keeps its unit**, and a line on a diagram ("35 links") keeps it too, as nothing beside it names it. "All described" is said only when it isn't true ("2 not described").
- **The sidebar's Needs you count and the phone's "3 need you"** are quiet badges, not the loudest thing on the page.
- **A progress bar's sentence** ("2 reported working · 1 being built") is the feature's own; lists show the bar.
- **A status is a chip wherever it shows** (a requirement's status too), never coloured or grey text alone. IDs are plain grey text; a step's part and who can use a command are filled tags.

### Remove what the page already says
No line repeats what the same screen already shows: a disclosure listing the paths of files listed just above it, a "Show X on the map" line under every heading (the heading row carries a map button), a legend explaining what is obvious.

### Cards / Containers
Panels have a 1px line and a 12px radius. **Never nest a bordered panel inside another**; inside a panel, use dividers.

### Inputs / Fields
Persistent labels, realistic placeholders and a focus outline. Question options are large radio cards. The selected one has the Selection fill, and the recommended one carries a "Recommended" chip.

### Navigation
- Icon plus label, a distinct icon per destination.
- The current item has the selected look (Selection fill, Ink, weight 600).
- The "Needs you" count is a quiet badge, the only count in the sidebar.

### Status label (signature)
A word in the tone's colour inside a thin outline of that colour: a chip like every other state. The progress bar keeps the three proofs apart by fill (solid, mid, hatched).

### Map canvas (signature)
- A dot grid on `canvas`, with typed, labelled connectors.
- **Camera:** select without moving, explore one level, Up and breadcrumb, pan and zoom, and a Fit that never drops below a readable 85% zoom.

## Clean UI conventions

The owner should understand any screen within a few seconds. These conventions follow four well-established principles:
- **signal over noise:** remove what's irrelevant, but keep what's needed findable (NN/g's aesthetic and minimalist design heuristic);
- **progressive disclosure:** what matters first, everything else one obvious step away;
- **values that need no label;**
- **colour for meaning only.**

### Words
1. **No sentence that restates** the heading, a button, a count, or what the layout already shows. "Needs you" needs no "These things need you."
2. **No page introductions by default.** A line under a page title must tell the owner something the page can't show (for example "Nothing is sent from here" on a report someone might think is sent automatically).
3. **Write values, not label: value.** "Live since 29 Nov", "5 tests passed", "waiting 3 days". Not "Status: live", "Evidence: 5 tests".
4. **One line per row; a second only for an exception** (a problem, an agent assumption, something not agreed). Descriptions live on the detail page.
5. **Help appears only where a choice has a consequence that isn't obvious,** in one short line. How LAE works is explained once, in the Project guide, never repeated on every screen.
6. **Each number appears once per view:** in the badge, the heading or the list footer, not all three.
7. **Buttons are a verb of at most two words** ("Adopt", "Approve", "Save"); what they act on is in the text around them and in their accessible name.

### Layout
1. **One primary action per view.** Other actions are quiet. Rare or risky actions (undo, withdraw, take back) live on the record's own page or row, never repeated down a list.
2. **Lists identify; detail pages explain.** A list row shows what the thing is and its state. Everything else is one click away, by one obvious route.
3. **Two levels of emphasis per row at most:** the title in ink, one muted line.
4. **No box inside a box, no pill that isn't a state, no icon without a job.**
5. **The first screen answers the page's question** at 1440 × 900 without scrolling, and the most important card fits a phone's first screen.

### Review
Every UI change is checked against these conventions as well as `docs/UI-CLARITY-REQUIREMENTS.md`:
- read each visible string and delete it if the screen is as clear without it;
- check the screen in greyscale;
- count the colours that are not states (target: none).

## Do's and Don'ts

### Do:
- **Do** lead every screen with what needs the owner, or with the selected record.
- **Do** keep optional technical detail behind clearly marked disclosures such as “Files” or “Evidence”. Put commands that the reader needs to run directly under their instructions, with a Copy control.
- **Do** show every status as word + shape + tone.
- **Do** keep selection, filters, the map camera and typed text when anything re-renders.

### Don't:
- **Don't** use gradient text, glass, decorative glows or hard offset shadows.
- **Don't** add eyebrow labels, subtitles that repeat the title, or explanations of obvious controls.
- **Don't** put a bordered card inside another, or use a coloured side stripe for emphasis.
- **Don't** present an agent's report as verified, or a later explanation as the original reason.

## Detail standard

The owner judged an earlier build "not up to standard" on details no review had a rule for: raw backticks, a control row of mixed heights, a browser file button, a radio list with a blue focus box, text packed against the next block. Every rule here is measurable, and `tests/browser/app_lint.mjs` checks each one on every route, at 1440 × 900 and 390 × 844, in both themes, on the sample project and on a large real-shaped map.

### Text
- **Everything the agent writes is rendered, never shown raw.** `` `code` `` is code, `**bold**` is bold, `- ` lines are a list, wherever record text appears (summaries, steps, Try it, guides, quotes, plans, notes). No literal backticks, `**`, or leading `- ` in visible text.
- **Inline code** is mono at 0.9em on a tinted chip (`--code-bg`) with text at 4.5:1 in both themes; a chip never breaks inside a word or after a leading `/`: one of up to 24 characters stays on one line, a longer one (`/match base set store now`) wraps only at its spaces; against a bracket it takes no extra room, so `(x)` never reads as "( x )".
- **The owner's words, not the code's:** a function's or module's name (`save_order`, `shop.core`) never stands in an owner's sentence; it goes to the step's Technical detail or a quiet "In the code" aside. Commands, file names and settings the owner uses stay.
- **A number once per view:** a tab's count isn't repeated by the count under it; a heading's number isn't repeated beside it.
- **Breathing room:** prose is line-height 1.5; between stacked blocks (a paragraph and a list, a quote and its items, text and the tab bar below it) at least 8px, before a heading or a tab bar at least 22px. Nothing touches. Measured between the text, so a list's rows bring their own padding; a heading and the line under it, or two small lines of metadata, are one unit.
- **No silent truncation.** Text is cut only in a list row, with "…" and the full text one click away on the record's page; never inside a sentence the owner is reading.
- **Contrast:** every visible text node is at least 4.5:1 against what is actually behind it (3:1 at 18px and up, or 14px bold), in both themes, including placeholders, disabled labels and text on tinted chips.

### Controls
- **One height per row.** Controls on one line (search, selects, buttons, toggles) share one height: 36px on desktop, 44px on a phone, ±1px, and their centres line up.
- **Icons sit on the text's centre line:** 16px icons beside 14–15px text, vertically centred (±1px), with a 6px gap.
- **No native browser chrome where we have our own:**
  - choices of 2–4 (Appearance, Where?, a filter of few values) are a **segmented control**, never radio buttons or a dropdown;
  - longer choice lists use the app's own styled select, same height and border as the field beside it;
  - files are **pasted or dropped onto the field they belong to** (the description box takes a screenshot), with a quiet "Add a picture" text button as the fallback; never a browser "Browse…" button;
  - validation is the app's own message under the field, in words ("Say what happened"), never the browser's "Please fill out this field" bubble (`novalidate`).
- **Focus is for keyboards:** a 2px ring with a 2px offset on `:focus-visible` only; a click never leaves a ring or a box around a control, even where the browser treats a control focused again after a redraw as keyboard focus (Firefox does). A text field is the exception that proves it: it shows where the typing goes by its border, on click as on Tab.
- **Form cards on one page share one width.**
- **Attached controls look attached:** a select and its direction button share one border and one height; otherwise they get the 8px row gap.

### Containers and layout
- **Alignment:** within a panel, every left edge sits on the panel's 20px padding line; labels and their controls share a baseline.
- **Rows breathe:** list rows have at least 12px vertical padding; chips in a row have 6px gaps and wrap as whole chips.
- **A diagram can fill the screen:** every map and flow has a Full screen control (Esc to leave) that keeps the selection and camera.

### The component system, checked
- **No underlined link outside a sentence** (`underlined-link`), and no text link on a card's heading row (`heading-link`).
- **Every selected state has the selected look** (`selection`): the Selection fill, Ink text, weight 600.
- **Every status is a thin outlined pill** (`status-pill`): an outline in its colour, no fill, no icon.
- **Buttons say a verb in at most two words** (`button-words`), on every button of every page, the sidebar's and those in closed forms included.
- **Who does a step is an icon** (`actor-words`): named in its tooltip and accessible name, never in words beside it.
- **Four sizes and two weights** (`type-size`, `type-weight`): 26, 16, 15 and 13 px; 400, 500 and 600.
- **A row that opens is never underlined** (`underlined-row`).
- **No unit word in a count badge** (`count-unit`): "1 link" beside a row is the badge "1".
- **No two actions with the same words in one card or row** (`same-action`): rows and table columns are separate subjects.
- **No page wider than the screen** (`page-wide`): a long path or name breaks after a "/" or ".", or anywhere, rather than push the page sideways.
- **No block that is only punctuation** (`punct-only`): a guide row whose sentence was all in brackets leads with what the brackets say, never with a bare ":".

### Review that can't miss these
- `app_lint.mjs` fails on any breach of the measurable rules above, with the route, the element and the numbers.
- A person (or reviewer agent) still reads every route on the **owner's own project** in the theme the owner uses, not only on the sample, before a release.
