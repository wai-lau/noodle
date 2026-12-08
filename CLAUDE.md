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
| `web/noodle-*.{js,css}`, `noodle-card.jpg`, fonts, `vendor/hash-wasm-*` | flat at `/` (`/noodle-vote.js`, `/fonts/…`, `/vendor/…`) |
| `tests/` | collected by exec-fn's pytest (fixtures: exec-fn's root `conftest.py`) |

**Commit HERE** (`git -C apps/noodle commit …` from exec-fn). exec-fn's push
hook pushes this repo first, then bumps + pushes exec-fn's pointer.

**Lints, hooks and checks are exec-fn's, not this repo's**: `scripts/pre-commit`
and `scripts/pre-push` here are verbatim copies of exec-fn's shims, never edited
here. What they run (lints, the 100-character line check on staged lines, the
leak check before a push) and how a standalone clone uses them: exec-fn
ARCHITECTURE.md §1e.

**noodle IMPORTS NO OTHER APP MODULE** — not exec-fn's, not another app's.
Pinned by `tests/test_noodle_isolation.py` (the module list is DERIVED from
exec-fn's `api/` + every other `apps/*/api`). The owner tier, nav and owner
detection are INJECTED by exec-fn's `routers.py` (`set_owner`); no site nav
(the favicon at the bottom centre links home).
What it does use from exec-fn is by URL only: `/chrome.css` tokens,
`/fonts/iosevka-500.woff2`, `/qc-holidays.js` (shared with /rd), `/favicon.png`.

**State is encrypted at rest, keyed by the link** (`data/noodle/polls/` in
exec-fn's `api/data`): two HKDF-SHA256 outputs of the slug name the file and key
AES-256-GCM; the server stores no links. **Polls started since 2026-10-09 are
end-to-end** (key in the `#k=` fragment, never sent). §21d, §21m.

**Code is verifiable**: no build step, so the served `.js` is the public repo's
(both repos public). EVERY page pins every script with SRI (`pages._apply_sri`),
is sent the strict CSP header and mirrors it into a `<meta>`; the KDF worker,
which SRI cannot pin, is pinned by a hash in `noodle-kdf.js` (`NDK_PIN`). A
change to a script, the CSP or the worker keeps all of that true
(`test_noodle_kdf_pin.py`; the voter's recipe is `VERIFY.md`). How and why: §21m.

**Editing `web/**` or `api/templates/**`:** the rules in `.claude/rules/web.md`
apply (template order, the two front ends and their palettes, glyphs, `?v=`). It
loads on those paths when noodle is the project; from exec-fn, read it first.

**Owner key reset** (the package now lives in the submodule, so run it there):
`docker compose exec -w /app/apps/noodle/api api python -m noodle.reset <slug> "<name>"`.

**Docs rule**: this file is an INDEX; measurements, traps and stories go in
ARCHITECTURE.md / ARCHAEOLOGY.md.
