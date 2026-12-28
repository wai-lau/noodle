---
paths:
  - "web/**"
  - "api/templates/**"
---

# noodle front-end rules

Loaded when a file under `web/` or `api/templates/` is read or edited. Design:
`ARCHITECTURE.md` (§21f the vote page, §Front ends, §21j glyphs).

**The `<link>`/`<script>` ORDER in the noodle templates is the cascade and the
load order.** `noodle-vote.js` runs `ndvInit` at **DOMContentLoaded**, after every
script, so the poll never lands before a later file (2026-10-31: it did, and the
host's chosen time vanished). A file needing the started page (`NDV.slug`, key)
waits for DOMContentLoaded too, or asks lazily (`noodle-share.js`). Pinned by
`test_the_poll_loads_only_after_every_script`. One CSS/JS file per page part.

**`?v=` needs no bumping**: exec-fn fills every `?v=` in an HTML response with
the served file's content hash (`asset_version.py`, exec-fn §13c).

**Two front ends, one backend, one structure** (`pages.SKINS`): `/noodle` and
`/noodle-tc` serve the same templates, JS and Tarid Change structure
(`noodle-tc.css`, `noodle-tc-cal.css` + the wording table `noodle-tc-copy.js` + the pip legend
`noodle-tc-legend.js`) and every TOKENS-ONLY palette sheet (`pages.PALETTES`:
`noodle-sand.css`, `noodle-dark.css` + five editor-scheme sheets, 2026-12-02);
they differ ONLY by the palette they open on (both sand since 2026-12-02).
Chevrons beside Create a poll and the poll title switch it, kept in this browser
(`noodle-palette.js`, localStorage); a HOST's step on an end-to-end poll is
sealed into the head and every visitor opens on it (ARCHITECTURE §Front ends).

- A new colour role in the structure is a new `--tc-*` token in BOTH palettes;
  `tests/test_noodle_skins.py` + `test_noodle_browser_tc.py` fail on any drift.
- A new user-facing string in the shared JS needs a line in the wording table.
- A new front end needs the slug masks + guest lists in exec-fn and nginx.

**Every non-ASCII glyph is single-width** via `web/fonts/noodle-seal.woff2` (cut
from the full Iosevka Mayukai TTF in exec-fn's `web/fonts/`;
`tests/test_noodle_glyphs.py`).
