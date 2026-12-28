"""The last value a poll takes and the first it refuses, old polls that lack a field, and what
each signed action answers: cases a break in noodle's Python got past before."""
import base64
import os
import sys
import time
from datetime import date
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
from noodle import config, drafts, e2e, host, limits  # noqa: E402
from noodle import rekey, rules, sig, slots, store, votes  # noqa: E402
from noodle.votes import VoteError  # noqa: E402

NOW = 1_790_000_000_000
NOWHERE = "A" * config.SLUG_LEN


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(drafts, "_secret", None)


def b64(raw):
    return base64.b64encode(raw).decode()


def pub(k):
    return b64(k.public_key().public_bytes_raw())


def key():
    return Ed25519PrivateKey.generate()


def signed(slug, k, ts, kind, **fields):
    msg = sig.canonical_action(poll=slug, ts=ts, kind=kind, **fields)
    return {"pub": pub(k), "ts": ts, "sig": b64(k.sign(msg)), **fields}


def ballot(slug, k, name, picks, ts):
    body = {"name": name, "pub": pub(k), "slots": picks, "ts": ts,
            "sig": b64(k.sign(sig.canonical(slug, name, sorted(picks), ts)))}
    return votes.submit(slug, body, now=ts)


def plain_poll(**fields):
    slug = store.create("t", "2026-09-27T00:00:00")["slug"]
    with store.edit(slug) as poll:
        poll.update(fields)
    return slug


def sealed_poll(k):
    claim = base64.urlsafe_b64encode(k.public_key().public_bytes_raw()).decode().rstrip("=")
    d = drafts.new_for("203.0.113.9", claim)
    assert drafts.ensure(d["slug"], {"draft": d["token"]}) is True
    proof = b64(k.sign(sig.canonical_action(kind="e2e-claim", poll=d["slug"], voter=pub(k))))
    e2e.vote(d["slug"], {**signed(d["slug"], k, NOW, "e2e-vote", ct=b64(os.urandom(40))),
                         "claim": proof}, now=NOW)
    return d["slug"]


def fails(fn, *a, **kw):
    with pytest.raises(VoteError) as e:
        fn(*a, **kw)
    return e.value.status


def test_the_clock_votes_are_checked_against_is_in_milliseconds():
    assert abs(votes.now_ms() - time.time() * 1000) < 60_000


@pytest.mark.parametrize("off, taken", [(120_000, True), (-120_000, True), (120_001, False)])
def test_a_vote_may_be_two_minutes_off_and_no_more(off, taken):
    k = key()
    slug = sealed_poll(k)
    body = signed(slug, k, NOW + 200_000, "e2e-vote", ct=b64(os.urandom(40)))
    if taken:
        assert e2e.vote(slug, body, now=body["ts"] - off) == {"pub": pub(k), "order": 0}
    else:
        assert fails(e2e.vote, slug, body, now=body["ts"] - off) == 400


@pytest.mark.parametrize("size, taken", [(27, False), (28, True), (4500, True), (4501, False)])
def test_a_sealed_vote_has_a_shortest_and_a_longest(size, taken):
    k = key()
    slug = sealed_poll(k)
    body = signed(slug, k, NOW + 1, "e2e-vote", ct=b64(os.urandom(size)))
    if taken:
        e2e.vote(slug, body, now=NOW + 1)
        assert store.load(slug)["voters"][pub(k)]["ct"] == body["ct"]
    else:
        assert fails(e2e.vote, slug, body, now=NOW + 1) == 400


def test_every_action_on_a_sealed_poll_answers_what_it_did():
    k, guest, new = key(), key(), key()
    slug = sealed_poll(k)
    ct = b64(os.urandom(40))
    assert e2e.vote(slug, signed(slug, guest, NOW, "e2e-vote", ct=ct), now=NOW)["order"] == 1
    assert e2e.head(slug, signed(slug, k, NOW + 1, "e2e-head", ct=ct), now=NOW) == {"ok": True}
    move = signed(slug, guest, NOW + 2, "e2e-rekey", newpub=pub(new), ct=ct)
    assert e2e.rekey(slug, move, now=NOW) == {"pub": pub(new)}
    out = signed(slug, k, NOW + 3, "e2e-remove", target=pub(new))
    assert e2e.remove(slug, out, now=NOW) == {"removed": pub(new)}
    assert list(store.load(slug)["voters"]) == [pub(k)]


def test_every_action_on_a_plain_poll_answers_what_it_did():
    k, guest, new = key(), key(), key()
    slug = plain_poll()
    crop = {"halves": False, "from": "2026-10-04", "to": "2026-10-17"}
    assert host.settings(slug, signed(slug, k, NOW, "settings", name="h", **crop), now=NOW) == crop
    ballot(slug, k, "h", ["2026-10-05:d"], NOW + 1)
    assert ballot(slug, guest, "g", ["2026-10-05:d"], NOW + 2)["order"] == 1
    move = signed(slug, guest, NOW + 3, "rekey", name="g", newpub=pub(new), newname="Gee")
    assert rekey.rekey(slug, move, now=NOW) == {"name": "gee"}
    out = signed(slug, k, NOW + 4, "remove", name="h", target="GEE")
    assert host.remove(slug, out, now=NOW) == {"removed": "gee"}
    assert list(store.load(slug)["voters"]) == ["h"]


def test_an_action_on_a_poll_that_is_gone_says_so():
    k, ct = key(), b64(os.urandom(40))
    for act, body in (
            (e2e.vote, signed(NOWHERE, k, NOW, "e2e-vote", ct=ct)),
            (e2e.head, signed(NOWHERE, k, NOW, "e2e-head", ct=ct)),
            (e2e.remove, signed(NOWHERE, k, NOW, "e2e-remove", target="x")),
            (e2e.rekey, signed(NOWHERE, k, NOW, "e2e-rekey", newpub=pub(k), ct=ct)),
            (host.settings, signed(NOWHERE, k, NOW, "settings", name="h", halves=False,
                                   **{"from": None, "to": None})),
            (host.remove, signed(NOWHERE, k, NOW, "remove", name="h", target="g")),
            (rekey.rekey, signed(NOWHERE, k, NOW, "rekey", name="h", newpub=pub(k), newname="g"))):
        assert fails(act, NOWHERE, body, now=NOW) == 404, act
    assert not store.exists(NOWHERE)


def test_an_old_poll_with_no_split_setting_has_split_days():
    """Polls stored before days could be whole hold no `halves`: they were all split."""
    k = key()
    slug = plain_poll()
    with store.edit(slug) as poll:
        del poll["halves"]
    picks = ["2026-10-05:m", "2026-10-05:n", "2026-10-06:m"]
    assert ballot(slug, k, "h", picks, NOW)["slots"] == picks
    whole = {"halves": False, "from": None, "to": None}
    host.settings(slug, signed(slug, k, NOW + 1, "settings", name="h", **whole), now=NOW)
    assert store.load(slug)["voters"]["h"]["slots"] == ["2026-10-05:d"]


def test_the_first_and_last_day_that_can_be_picked():
    today = date(2026, 10, 5)
    ok = ["2020-01-01:d", "2029-10-05:d"]
    assert slots.clean_slots(ok[::-1], halves=False, today=today) == ok
    for bad in ("2019-12-31:d", "2029-10-06:d"):
        with pytest.raises(ValueError):
            slots.clean_slots([bad], halves=False, today=today)


def test_a_range_counts_both_its_ends():
    day = "2026-10-05"
    assert slots.window_dates(day, day) == [date(2026, 10, 5)]
    assert len(slots.window_dates(day, "2026-10-11")) == 7
    assert slots.parse_window(day, "2026-10-11", max_days=7)
    for start, end, most in ((day, "2026-10-12", 7), (day, "2026-10-04", None), (day, None, None)):
        with pytest.raises(ValueError):
            slots.parse_window(start, end, most)


def test_polls_are_listed_newest_first():
    made = [plain_poll() for _ in range(3)]
    for slug, at in zip(made, (200, 300, 100)):
        os.utime(store._path(slug), (at, at))
    assert [p["modified"] for p in store.all_polls()] == [300, 200, 100]
    assert store.all_polls()[0]["id"] == store.poll_id(made[1])


def picked(where, *days):
    rule = {"action": "add", "blocks": ["night"], "where": where}
    return rules.apply([rule], [date.fromisoformat(d) for d in days])


def test_a_month_is_picked_by_its_number():
    ends = ("2026-01-31", "2026-10-05", "2026-12-01")
    assert picked({"month": [1, 12]}, *ends) == (["2026-01-31:n", "2026-12-01:n"], 0)
    assert picked({"month": [10]}, *ends) == (["2026-10-05:n"], 0)


@pytest.mark.parametrize("wrap", [lambda c: {"all": [c]}, lambda c: {"any": [c]},
                                  lambda c: {"not": c}])
@pytest.mark.parametrize("deep, dropped", [(8, 0), (9, 1)])
def test_conditions_nest_eight_deep(wrap, deep, dropped):
    cond = {"every": True}
    for _ in range(deep):
        cond = wrap(cond)
    assert picked(cond, "2026-10-05")[1] == dropped


@pytest.mark.parametrize("days, dropped", [(1, 0), (14, 0), (15, 1), (0, 1)])
def test_near_a_holiday_is_one_to_fourteen_days(days, dropped):
    assert picked({"holiday_within": days}, "2026-10-05")[1] == dropped


def test_a_refused_write_says_how_long_and_old_addresses_are_forgotten(monkeypatch):
    monkeypatch.setattr(config, "WRITE_IP_RATE", 1)
    monkeypatch.setattr(limits, "_SWEEP_EVERY", 2)
    monkeypatch.setattr(limits, "_calls", 0)
    limits._hits.clear()
    limits.take_write("a", "203.0.113.1", now=1000)
    with pytest.raises(limits.Limited) as e:
        limits.take_write("a", "203.0.113.1", now=1100.5)
    assert e.value.retry_after == 500       # 600 s from the first, rounded up
    later = 1000 + config.WRITE_POLL_WINDOW_S
    limits.take_write("b", "203.0.113.2", now=later)
    assert set(limits._hits) == {"ip:203.0.113.2", "poll:b"}
    limits._hits.clear()


def test_a_new_link_is_never_one_in_use(monkeypatch):
    taken, free = "T" * config.SLUG_LEN, "F" * config.SLUG_LEN
    store.try_create(taken, "t", "2026-12-28T00:00:00")
    offered = iter([taken, "too short", free])
    monkeypatch.setattr(drafts.secrets, "token_urlsafe", lambda n: next(offered))
    monkeypatch.setattr(drafts, "token", lambda slug, claim: "tok")
    claim = base64.urlsafe_b64encode(key().public_key().public_bytes_raw()).decode().rstrip("=")
    assert drafts.new(claim) == {"slug": free, "token": "tok"}


def test_a_range_lists_its_days_in_order():
    assert [d.isoformat() for d in slots.window_dates("2026-10-30", "2026-11-01")] == [
        "2026-10-30", "2026-10-31", "2026-11-01"]


def test_sealed_data_with_a_stray_character_is_refused():
    k = key()
    slug = sealed_poll(k)
    for ct in ("!" + b64(os.urandom(40)), b64(os.urandom(40)) + "\n", "é" * 60):
        body = signed(slug, k, NOW + 1, "e2e-vote", ct=ct)
        assert fails(e2e.vote, slug, body, now=NOW + 1) == 400


def test_a_name_that_cannot_be_one_is_refused_with_a_reason():
    k = key()
    slug = plain_poll()
    ballot(slug, k, "h", ["2026-10-05:d"], NOW)
    for target, status in ((None, 400), (5, 400), ("", 400), ("  ", 400), ("nobody", 404)):
        body = signed(slug, k, NOW + 1, "remove", name="h", target=target)
        assert fails(host.remove, slug, body, now=NOW + 1) == status, target
    blank = signed(slug, k, NOW + 1, "remove", name=" ", target="g")
    assert fails(host.remove, slug, blank, now=NOW + 1) == 400
    late = signed(slug, k, NOW + 1, "remove", name="h", target="g")
    assert fails(host.remove, slug, late, now=NOW + 200_000) == 400
    assert list(store.load(slug)["voters"]) == ["h"]
