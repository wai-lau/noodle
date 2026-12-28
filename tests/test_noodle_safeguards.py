"""Safeguards a poll rests on that no other test held: the secret file behind the draft
tokens, a write that is on disk before it counts, replays signed in the same millisecond,
malformed bodies, the days at the edges of the host's crop, old plain files."""
import base64
import json
import os
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
from noodle import config, drafts, e2e, host, sig, store, votes  # noqa: E402
from noodle.votes import VoteError  # noqa: E402

NOW = 1_790_000_000_000


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    data = tmp_path / "new" / "data"
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(drafts, "_secret", None)
    monkeypatch.delenv("NOODLE_SECRET", raising=False)
    return data


def b64(raw):
    return base64.b64encode(raw).decode()


def pub(k):
    return b64(k.public_key().public_bytes_raw())


def signed(slug, k, ts, kind, **fields):
    msg = sig.canonical_action(poll=slug, ts=ts, kind=kind, **fields)
    return {"pub": pub(k), "ts": ts, "sig": b64(k.sign(msg)), **fields}


def fails(fn, *a, **kw):
    with pytest.raises(VoteError) as e:
        fn(*a, **kw)
    return e.value.status


def e2e_poll(k):
    """An end-to-end poll whose host is k, seated at NOW."""
    claim = base64.urlsafe_b64encode(k.public_key().public_bytes_raw()).decode().rstrip("=")
    d = drafts.new(claim)
    drafts.ensure(d["slug"], {"draft": d["token"]})
    proof = b64(k.sign(sig.canonical_action(kind="e2e-claim", poll=d["slug"], voter=pub(k))))
    body = signed(d["slug"], k, NOW, "e2e-vote", ct=b64(os.urandom(40)))
    e2e.vote(d["slug"], {**body, "claim": proof}, now=NOW)
    return d["slug"]


def test_the_secret_is_random_private_and_kept(folder, monkeypatch):
    claim = base64.urlsafe_b64encode(
        Ed25519PrivateKey.generate().public_key().public_bytes_raw()).decode().rstrip("=")
    d = drafts.new(claim)
    path = folder / "secret.key"
    first = path.read_bytes()
    assert len(first) == 32 and len(set(first)) > 8
    assert path.stat().st_mode & 0o777 == 0o600
    monkeypatch.setattr(drafts, "_secret", None)         # a restart
    assert drafts.valid(d["slug"], d["token"]), "a link made before a restart still opens"
    path.unlink()
    monkeypatch.setattr(drafts, "_secret", None)
    assert not drafts.valid(d["slug"], d["token"])
    assert path.read_bytes() != first


def test_a_write_is_on_disk_before_it_replaces_the_poll(monkeypatch):
    slug = store.create("t", "2026-09-27T00:00:00")["slug"]
    real_sync, real_replace, seen = os.fsync, os.replace, []

    def sync(fd):
        seen.append(("sync", os.fstat(fd).st_size))
        real_sync(fd)

    def replace(src, dst):
        seen.append(("replace", os.stat(src).st_size))
        real_replace(src, dst)
    monkeypatch.setattr(store.os, "fsync", sync)
    monkeypatch.setattr(store.os, "replace", replace)
    with store.edit(slug) as poll:
        poll["title"] = "a new title"
    [(first, synced), (second, size)] = seen
    assert (first, second) == ("sync", "replace") and synced == size > 0


def test_a_move_signed_no_later_than_the_vote_is_a_replay():
    k, new = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    slug = e2e_poll(k)
    body = signed(slug, k, NOW, "e2e-rekey", newpub=pub(new), ct=b64(os.urandom(40)))
    assert fails(e2e.rekey, slug, body, now=NOW) == 409
    assert list(store.load(slug)["voters"]) == [pub(k)]


def test_departures_are_remembered_for_the_replay_window_and_then_dropped():
    poll = {"gone": {"old": NOW - config.TS_SKEW_MS - 1, "recent": NOW - config.TS_SKEW_MS + 1}}
    e2e._bury(poll, "now", NOW, NOW)
    assert poll["gone"] == {"recent": NOW - config.TS_SKEW_MS + 1, "now": NOW}


@pytest.mark.parametrize("bad", [{"ts": None}, {"ts": "1"}, {"ts": True}, {"ts": 1.5}])
def test_a_malformed_time_is_a_refusal_everywhere(bad):
    k = Ed25519PrivateKey.generate()
    slug = e2e_poll(k)
    plain = store.create("t", "2026-09-27T00:00:00")["slug"]
    ct = b64(os.urandom(40))
    assert fails(e2e.vote, slug, {**signed(slug, k, NOW, "e2e-vote", ct=ct), **bad}, now=NOW) == 400
    body = {"name": "a", "pub": pub(k), "sig": "x", "slots": [], **bad}
    assert fails(votes.submit, plain, body, now=NOW) == 400
    assert fails(host.settings, plain, {**body, "halves": False}, now=NOW) == 400


@pytest.mark.parametrize("who", [None, 5, ["a"]])
def test_a_malformed_name_or_key_is_a_refusal_everywhere(who):
    k = Ed25519PrivateKey.generate()
    slug = e2e_poll(k)
    plain = store.create("t", "2026-09-27T00:00:00")["slug"]
    body = {**signed(slug, k, NOW, "e2e-vote", ct=b64(os.urandom(40))), "pub": who}
    assert fails(e2e.vote, slug, body, now=NOW) == 400
    body = {"name": who, "pub": pub(k), "sig": "x", "slots": [], "ts": NOW}
    assert fails(votes.submit, plain, body, now=NOW) == 400
    assert fails(host.settings, plain, {**body, "halves": False}, now=NOW) == 400


def test_the_first_and_last_day_of_the_crop_can_be_picked_and_are_kept():
    k = Ed25519PrivateKey.generate()
    slug = store.create("t", "2026-09-27T00:00:00")["slug"]
    lo, hi = "2026-10-04", "2026-10-17"
    edges = [f"{lo}:d", f"{hi}:d"]

    def crop(ts):
        fields = {"halves": False, "from": lo, "to": hi}
        msg = sig.canonical_action(name="h", poll=slug, ts=ts, kind="settings", **fields)
        host.settings(slug, {"name": "h", "pub": pub(k), "ts": ts, "sig": b64(k.sign(msg)),
                             **fields}, now=ts)

    def vote(slots, ts):
        body = {"name": "h", "pub": pub(k), "slots": slots, "ts": ts,
                "sig": b64(k.sign(sig.canonical(slug, "h", slots, ts)))}
        return votes.submit(slug, body, now=ts)
    crop(NOW)
    assert vote(edges, NOW + 1)["slots"] == edges
    crop(NOW + 2)
    assert store.load(slug)["voters"]["h"]["slots"] == edges


def test_a_plain_file_from_before_encryption_is_deleted_with_its_poll():
    made = store.create("t", "2026-09-27T00:00:00")
    slug = made["slug"]
    data = store.load(slug)
    store.delete(slug)
    plain = store._legacy_path(slug)
    plain.write_text(json.dumps(data))
    assert store.delete(slug) is True
    assert not plain.exists() and not store.exists(slug)
