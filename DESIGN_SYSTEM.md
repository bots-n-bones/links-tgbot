# Bots and Bones design system — item 14

Source: `/Users/ilya/ALL PROJECTS/01_PROJECTS/design-system/site`.

The original eight token files and thirteen font/license files are copied unchanged into `api/static/design-system`. `system.css` imports them; `app.css` maps the application components to the guide. Local fonts remove the Google Fonts dependency.

Light / Night use the guide palettes. The selection persists in browser storage and synchronizes across tabs. Common navigation, search, forms, buttons, tags, tables, account, login, digest, channel parsing and Voice DNA reports share these styles. Charts and the existing game read the active palette. Chart data, metrics and game timing are unchanged.

Validation on 2026-10-29: 244 Python tests passed against the isolated test database. Theme, chart theme and metric help JavaScript checks passed. Tokens and fonts byte-compared against the source. Links in Light/Night and the Voice DNA report visually checked in Dia; Light report verified with the blue chart palette.

Items 15, 20 and 32 are excluded from this task.
