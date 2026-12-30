---
id: web-js-ts
paths:
  - "frontend/**/*.js"
  - "frontend/**/*.ts"
  - "frontend/**/*.tsx"
---
- Never allow hardcoded secrets, API tokens, or device credentials in browser code.
- Guard nullable DOM elements, external API/WebSocket responses (check `response.ok`), and numeric fields before formatting, splitting, or indexing.
- Validate coordinates and numeric IDs with `Number.isFinite` rather than truthy checks (do not treat `0` as missing, including normalized `[0, 1]` zone vertices).
- Escape untrusted/external values before inserting into HTML, and prefer React event handlers/`addEventListener` over inline `onclick` string interpolation.
- Prevent leaked timers, WebSocket reconnect loops, duplicate event listeners, and stale React effect closures.

