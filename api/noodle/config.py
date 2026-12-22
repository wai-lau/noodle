"""Every noodle knob in one place. The KDF block is shipped to the browser as
data-* attributes, so the page and this file cannot disagree."""
import os
from pathlib import Path

# ── storage ──────────────────────────────────────────────────────────────────
# noodle's ONE directory. Nothing outside it is ever read or written
# (tests/test_noodle_isolation.py audits every open/replace).
DATA_DIR = Path(os.environ.get("NOODLE_DIR", "/app/data/noodle"))

# Link previews (Open Graph) need ABSOLUTE urls, and the page is rendered with
# no request in hand, so the public origin is configuration.
ORIGIN = os.environ.get("NOODLE_ORIGIN", "https://wai-lau.net")
OG_IMAGE = "/noodle-card.jpg?v=1"   # web/noodle-card.jpg, 1200x630
OG_DESC = "pick the times you're free"

# secrets.token_urlsafe(16) -> 22 chars of [A-Za-z0-9_-]. The slug IS the
# access control for voting, so it is validated to exactly this shape before
# it is ever used as a path component.
SLUG_BYTES = 16
SLUG_LEN = 22

# ── poll shape ───────────────────────────────────────────────────────────────
TITLE_MAX = 80
NAME_MAX = 40
# There is no date range on a poll: the calendar is endless and the host's
# picks decide what is on offer. These only bound what a request may carry.
# Per vote. NOT the binding limit through the API: BODY_MAX_VOTE (below) caps
# the whole request first, at roughly 500 slots (~15 bytes each plus the name,
# key and signature). This is the second guard, for any caller that skips the
# body cap -- raise BODY_MAX_VOTE alone and this starts to matter.
MAX_SLOTS = 800
SLOT_YEARS_AHEAD = 3             # no slot further out than this
VIEW_MAX_DAYS = 186              # the longest range Ask noodle will consider (web/noodle-ask.js ndaDays caps to the same)
BLOCKS = ("midday", "night")
BLOCK_CODES = {"midday": "m", "night": "n"}
# A poll is either SPLIT (midday + night per day, codes m/n) or not (one slot
# per day, code d -- the default for new polls; the host can split it).
DAY_CODE = "d"

# ── request bodies (bytes) ───────────────────────────────────────────────────
BODY_MAX_CREATE = 1024
BODY_MAX_VOTE = 8192
# Holds VIEW_MAX_DAYS dates (13 bytes each), ASK_MAX_CHARS four-byte characters
# and a draft token: about 3.7 KB. Raise it with either of them.
BODY_MAX_ASK = 4096

# ── identity ─────────────────────────────────────────────────────────────────
# Argon2id, run in a Web Worker in the browser. m is KiB (hash-wasm's unit).
# Tune t so a mid-range phone lands around 50-250ms; node on the droplet
# measured ~360ms at m=64MiB t=2.
KDF_M_KIB = 65536
KDF_T = 2
KDF_P = 1
KDF_LEN = 32          # bytes -> the Ed25519 seed
KDF_DEBOUNCE_MS = 1000
# PBKDF2-SHA256 rounds, for a seat made in a browser without WebAssembly
# (Safari Lockdown Mode; web/noodle-kdf.js NDK_PBKDF2). OWASP's 2023 figure.
# Changing it orphans every such seat's key.
KDF_PBKDF2_ITER = 600_000

# A signed vote's timestamp must be this close to server time, AND strictly
# newer than the voter's last accepted one (so a captured request cannot be
# replayed even inside the window).
TS_SKEW_MS = 120_000

# ── ask noodle (Claude Haiku) ───────────────────────────────────────────────
ASK_MODEL = "claude-haiku-4-5"
ASK_MAX_CHARS = 280
ASK_MAX_TOKENS = 1024   # a reading + a handful of rules; dates are applied by code
# Rate limits, never lifetime caps: `RATE` asks per rolling `WINDOW_S` seconds.
ASK_POLL_RATE = 60       # per poll, everyone together ...
ASK_POLL_WINDOW_S = 3600  # ... per hour
ASK_IP_RATE = 60         # per client IP ...
ASK_IP_WINDOW_S = 3600   # ... per this many seconds (in memory)
# ... and a ceiling on ALL asks together: each is a paid Haiku call, and the
# per-IP window alone let proxies spend without bound (<= ~$1/h at most here).
ASK_GLOBAL_RATE = 120
ASK_GLOBAL_WINDOW_S = 3600
# The model call blocks a thread. Asks get their own few, so slow ones queue
# behind each other and never hold the pool the whole app shares.
ASK_THREADS = 2
# Both tries together stay under nginx's 60s: the asker gets noodle's own error.
ASK_TIMEOUT_S = 20
ASK_RETRIES = 1

# Starting a poll (the public /noodle page): drafts per client IP.
NEW_RATE = 20
NEW_WINDOW_S = 3600

# ── abuse bounds on writes ───────────────────────────────────────────────────
# A poll seats at most this many keys: past it a NEW key is refused (a seat
# already there can always re-vote). A slug alone was enough to add junk seats
# without end, and every write re-seals the whole file under the one store lock.
MAX_VOTERS = 200
# A poll's sealed file never grows past this many bytes (~MAX_VOTERS full votes).
POLL_FILE_MAX = 2_000_000
# Signed writes (vote, settings, remove, rekey): rolling windows like Ask's.
WRITE_IP_RATE = 60          # per client IP ...
WRITE_IP_WINDOW_S = 600     # ... per 10 minutes
WRITE_POLL_RATE = 300       # per poll, everyone together ...
WRITE_POLL_WINDOW_S = 3600  # ... per hour

# The host's note under the poll's title.
NOTE_MAX = 280

# ── vote-page content security policy (noodle ARCHITECTURE.md 21m) ────────────
# EVERY noodle page (the vote page, and since 2026-11-10 the start page) frames
# nothing and nothing it fetches leaves the site; styles
# may be inline (seal inks are style="--seal-hsl:..."), scripts NEVER (no inline,
# no eval -- so a key cannot be lifted by injected JS). 'wasm-unsafe-eval' is the
# ONE narrow exception: it lets the key worker compile Argon2's WebAssembly, and
# nothing else -- it does NOT permit eval() or inline script, so the injection
# story is unchanged. It is needed because the worker is now PINNED by running it
# from a Blob (worker-src blob:; noodle-kdf.js), and a blob worker inherits this
# policy (a same-origin worker url did not, so plain polls never needed it).
# Sent BOTH as a response header (routes._PRIVATE_PAGE, _ADMIN_PAGE) AND mirrored
# into a <meta> in the document (pages._page): the header is invisible to a link
# holder inspecting the page, the <meta> is right there in the bytes they verify.
# CSP policies INTERSECT, so the <meta> can only tighten -- it never relaxes the
# header, so it never breaks a poll -- and a hostile server that strips it to
# inject inline code leaves its absence plainly in the served HTML.
VOTE_CSP = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self'; connect-src 'self'; worker-src 'self' blob:; "
            "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
# frame-ancestors is header-only (a <meta> ignores it and logs a console
# warning), so the <meta> copy drops exactly that one directive and nothing else.
VOTE_CSP_META = "; ".join(d for d in VOTE_CSP.split("; ") if not d.startswith("frame-ancestors"))
