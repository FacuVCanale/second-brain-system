# Context

## Calendars

The ones the planner reads, with their exact name in Google Calendar:

- `you@example.com`: your own.
- `Store`: your own (shifts and suppliers).
- `Team`: a team's. An event is yours only if you are listed as a guest.

## Place and time zone

- Montevideo, America/Montevideo. The week is shown in this time.

## Own tools

- _none_

## Recurring (classes / meetings / non-negotiables)

Write `(attention: full | partial | passive)` after the title if you want the planner to be able to add concurrent tasks:
- **full** (default): full attention, nothing concurrent.
- **partial**: you can do admin/shallow work at the same time.
- **passive**: you can do anything at the same time (even deep work).

- Monday 11:00–13:00: Shift at the hardware store's counter (attention: passive)
- Wednesday 11:00–13:00: Shift at the hardware store's counter (attention: passive)
- Tuesday 18:00–19:00: Spinning class I teach (attention: full)
- Thursday 18:00–19:00: Spinning class I teach (attention: full)
- Friday 09:00–10:00: Meeting with suppliers (attention: partial)

## Daily habits

- Check the store's email.

These items show up every day in MUST-DO as habits, without becoming tasks or counting toward the cap of milestones.

## Energy windows

- **Mornings (08:00–11:00)**: high energy, ideal for deep work / complex code / studying.
- **Midday (13:00–14:00)**: lunch, avoid scheduling.
- **Afternoon (14:00–17:00)**: medium energy. Fine for shallow work, code review, writing.
- **Early evening (17:00–20:00)**: low energy. Admin, reading, planning.
- **Night (20:00+)**: rest. No work if it can be avoided.

## Calibration

How much an estimate stretches or shrinks, by type of work. It is the guide until `scripts/calibration.js` has enough data:

- Store things I've done a thousand times: ~0.8x.
- What I do for the first time: ~2x.
- Paperwork: ~1.5x.

## Overview

What the `overview` skill has to know about you:

- Not opened or reported: the family group and the store's accounts.
- The counter shifts are fixed: they go in one line, not one per day.

## Intake

What the `intake` skill has to know about you:

- Mail: `you@example.com`, through the Gmail connector.
- Customer orders at the counter aren't saved: they go in the store's notebook.

## Meetings

What the `yogurt-os` skill has to know about you:

- Folders in the app: Suppliers, Classes.
- The transcription gets it wrong: "Mary Sol" is the distributor Marisol.

## Short days

- Saturdays: the store closes at 13:00, free afternoon.
- Sundays: only planning + weekly review, no deep work.

## Other

- Effective hours available per day: ~5h (not counting classes, transitions, meals).
- Minimum buffer between blocks: 15min.
- No block > 3h without a break.
- If a day isn't enough: what isn't due moves to the next day.
