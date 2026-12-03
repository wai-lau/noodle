# noodle

Standalone Doodle-style scheduling poll at `wai-lau.net/noodle` (start one,
guest tier) and `wai-lau.net/noodle/<slug>` (vote, public by unguessable link).
Full design, crypto and every trap: **ARCHITECTURE.md** (this repo, §21a–m);
incidents: **ARCHAEOLOGY.md**.

---

## RULES — READ FIRST

**A git SUBMODULE of exec-fn at `apps/noodle`** (repo `wai-lau/noodle`, since
2026-10-14). It MIRRORS exec-fn's layout, so the parent finds each piece the
way it finds its own (exec-fn ARCHITECTURE.md §1e):

| Here | Served / loaded as |
|------|--------------------|
| `api/noodle/` (package) | on exec-fn's `sys.path` (`api/app_paths.py`); mounted by exec-fn's `routers.py` |
| `api/templates/noodle-*.html` | read by `noodle/pages.py` (its own loader, `../templates`) |
| `web/noodle-*.{js,css}`, `noodle-card.jpg`, `fonts/noodle-seal.woff2`, `vendor/hash-wasm-*` | flat at `/` (`/noodle-vote.js`, `/fonts/…`, `/vendor/…`) |
| `tests/` | collected by exec-fn's pytest (fixtures: exec-fn's root `conftest.py`) |

**Commit HERE** (`git -C apps/noodle commit …` from exec-fn). exec-fn's push
hook pushes this repo first, then bumps + pushes exec-fn's pointer. 

**Lints, hooks and checks are exec-fn's, not this repo's.** `scripts/pre-commit` here is a SHIM (verbatim copy of exec-fn's `scripts/subrepo-pre-commit`; git runs it via `core.hooksPath=scripts`, which exec-fn's session hook sets). Inside exec-fn it runs exec-fn's `scripts/pre-commit`; cloned on its own it sparse-pulls ONLY the lint files (exec-fn `scripts/tooling-paths.txt`) into the gitignored `.exec-fn/` and runs that (lints only; tests need exec-fn). Never edit the shim here — change checks in exec-fn. A standalone clone: `git config core.hooksPath scripts` once. exec-fn ARCHITECTURE.md §1e.

**noodle IMPORTS NO OTHER APP MODULE** — not exec-fn's, not another app's.
Pinned by `tests/test_noodle_isolation.py` (the module list is DERIVED from
exec-fn's `api/` + every other `apps/*/api`). The owner tier, nav and owner
detection are INJECTED by exec-fn's `routers.py` (`set_owner`); no site nav
(the favicon at the bottom centre links home).
What it does use from exec-fn is by URL only: `/chrome.css` tokens,
`/fonts/iosevka-500.woff2`, `/qc-holidays.js` (shared with /rd), `/favicon.png`.

**`?v=` needs no bumping**: exec-fn fills every `?v=` in an HTML response with
the served file's content hash (`asset_version.py`, exec-fn §13c).

**State is encrypted at rest, keyed by the link** (`data/noodle/polls/` in
exec-fn's `api/data`): two HKDF-SHA256 outputs of the slug name the file and key
AES-256-GCM; the server stores no links. **Polls started since 2026-10-09 are end-to-end** (key
in the `#k=` fragment, never sent). §21d, §21m.

**Code is verifiable** (no build step → served `.js` == the public repo; both repos public). EVERY page (vote and start, since 2026-11-10) pins every script with SRI (`pages._apply_sri`), is sent the strict CSP header, AND mirrors it into a `<meta>` (`config.VOTE_CSP`/`VOTE_CSP_META`, injected in `pages._page`; CSP intersects so it only tightens, never breaks a poll) so "no inline/eval scripts" is visible in the served HTML, not just a strippable header (adversarial audit 2026-10-17, noodle imports no app module). Voter recipe: `VERIFY.md` → the GitHub-Pages verifier `docs/verify.html` (`wai-lau.github.io/noodle/verify.html`; paste the DevTools Network Response, NOT view-source: which re-fetches; it checks pins-vs-repo + the CSP meta + no inline script, from a neutral origin). The `/noodle` create page and the vote page's e2e note both link to it. The KDF Web Worker + its Argon2 (`new Worker`/`importScripts`, unpinnable by SRI) are pinned by a `sha384` hard-coded in the SRI-pinned `noodle-kdf.js` (`NDK_PIN`) and run from a verified Blob — needs CSP `worker-src 'self' blob:` + `script-src 'wasm-unsafe-eval'` (wasm only, not eval/inline); `test_noodle_kdf_pin.py`. Sealed objects are padded to 256-byte buckets (`ndePad`) so size stops leaking name length / pick count — trailing spaces `JSON.parse` ignores, so old records open unchanged. §21m.

**The `<link>`/`<script>` ORDER in the noodle templates is the cascade and the
load order.** `noodle-vote.js` runs `ndvInit` at **DOMContentLoaded**, after every
script, so the poll never lands before a later file (2026-10-31: it did, and the
host's chosen time vanished). A file needing the started page (`NDV.slug`, key)
waits for DOMContentLoaded too, or asks lazily (`noodle-share.js`). Pinned by
`test_the_poll_loads_only_after_every_script`. One CSS/JS file per page part.

**Owner key reset** (the package now lives in the submodule, so run it there):
`docker compose exec -w /app/apps/noodle/api api python -m noodle.reset <slug> "<name>"`.

**Two front ends, one backend, one structure** (`pages.SKINS`): `/noodle` and
`/noodle-tc` serve the same templates, JS and Tarid Change structure
(`noodle-tc.css` + the wording table `noodle-tc-copy.js` + the pip legend
`noodle-tc-legend.js`) and every TOKENS-ONLY palette sheet (`pages.PALETTES`:
`noodle-sand.css`, `noodle-dark.css` + five editor-scheme sheets, 2026-12-02); they differ ONLY by the palette they
open on (both sand since 2026-12-02). Chevrons beside Create a poll and the poll title switch
it, kept in this browser (`noodle-palette.js`, localStorage); a HOST's step on an
end-to-end poll is sealed into the head and every visitor opens on it
(ARCHITECTURE §Front ends). A new colour
role in the structure is a new `--tc-*` token in BOTH palettes;
`tests/test_noodle_skins.py` + `test_noodle_browser_tc.py` fail on any drift.
A new user-facing string in the shared JS needs a line in the wording table;
a new front end needs the slug masks + guest lists in exec-fn and nginx.
§Front ends.

**Every non-ASCII glyph is single-width** via `web/fonts/noodle-seal.woff2`
(cut from the full Iosevka Mayukai TTF in exec-fn's `web/fonts/`; `tests/test_noodle_glyphs.py`).

**Docs rule**: this file is an INDEX; measurements, traps and stories go in
ARCHITECTURE.md / ARCHAEOLOGY.md.
