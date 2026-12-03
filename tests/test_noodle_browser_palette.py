"""The HOST'S PALETTE (noodle-host.js, owner 2026-12-03): the host steps the
chevrons on their poll, Commit seals the palette in the head, and a guest's
fresh browser opens the poll on it; a guest's own step stays local. And the
title's face: sand (the Tarid Change look) keeps Baskerville, every other
palette sets the title in its own text face."""
import hashlib

import pytest

pytestmark = pytest.mark.browser

UNLOCK = ("(NDV.step !== 'pick' && ndvCanNext() && ndvStep('pick'),"
          " !document.getElementById('nd-cal').classList.contains('nd-readonly'))")
CURRENT = "Object.keys(ndpList()).find(p => document.body.classList.contains(p))"
TITLE_FACE = "getComputedStyle(document.getElementById('nd-title')).fontFamily"


def _commit(page):
    page.wait_for_function("!document.querySelector('#nd-submit').disabled", timeout=20000)
    page.evaluate("NDV.committed = 0")
    page.click("#nd-submit")
    page.wait_for_function("NDV.committed > 0", timeout=20000)


def test_the_host_palette_is_saved_and_guests_open_on_it(browser, base_url):
    import httpx
    from conftest import API_KEY, TURNSTILE_SECRET
    if not API_KEY or not TURNSTILE_SECRET:
        pytest.skip("API_KEY / TURNSTILE_SECRET not set")
    cookie = hashlib.sha256(f"guest:{TURNSTILE_SECRET}".encode()).hexdigest()
    slug, ctxs = None, []

    def open_():
        ctx = browser.new_context(viewport={"width": 430, "height": 932})
        ctx.add_cookies([{"name": "guest_session", "url": base_url, "value": cookie}])
        ctxs.append(ctx)
        return ctx.new_page()

    try:
        host = open_()
        host.goto(f"{base_url}/noodle")
        host.click("#nd-create .nd-submit")
        host.wait_for_function("window.NDV && NDV.keyStr", timeout=10000)
        key, slug = host.evaluate("[NDV.keyStr, NDV.slug]")
        host.fill("#nd-name", "palette host")
        host.fill("#nd-pass", "host pass")
        host.wait_for_function(UNLOCK, timeout=20000)
        host.evaluate("NDV.cal.setSel(new Set([...NDV.cal.openSlots('0', '9')].slice(0, 2))); ndvSaveDraft()")
        _commit(host)
        start = host.evaluate(CURRENT)
        assert start == "noodle-sand"
        assert "Baskerville" in host.evaluate(TITLE_FACE), "sand keeps the Baskerville title"

        # the host steps once: unsaved until Commit, then sealed in the head
        host.click(".nd-pal.next")
        chosen = host.evaluate(CURRENT)
        assert chosen != start and host.evaluate("ndvDirty()")
        assert "Baskerville" not in host.evaluate(TITLE_FACE), "other palettes set the title in their own face"
        _commit(host)
        assert host.evaluate("NDV.poll.palette") == chosen
        assert not host.evaluate("ndvDirty()")

        # a guest's fresh browser (no palette of its own) opens on the host's
        guest = open_()
        guest.goto(f"{base_url}/noodle/{slug}#k={key}")
        guest.wait_for_function("NDV.poll", timeout=10000)
        assert guest.evaluate(CURRENT) == chosen
        # the guest's own step is theirs alone: it marks nothing unsaved
        guest.click(".nd-pal.next")
        assert guest.evaluate(CURRENT) != chosen
        assert guest.evaluate("NDV.pendingPalette") is None
    finally:
        for c in ctxs:
            c.close()
        if slug:
            httpx.delete(f"{base_url}/api/noodle-polls/{slug}", headers={"Authorization": f"Bearer {API_KEY}"})
