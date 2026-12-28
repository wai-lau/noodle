"""noodle polls are encrypted at rest, keyed by their link (noodle/store.py)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
from noodle import config, store  # noqa: E402

SLUG = "AbCdEfGhIjKlMnOpQrStUv"   # 22 chars, the generated shape


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    return tmp_path


def _files():
    return list(store.polls_dir().glob("*.json"))


def test_nothing_readable_on_disk():
    store.create_at(SLUG, "secret board games", "2026-10-08T00:00:00")
    with store.edit(SLUG) as p:
        p["voters"]["ada"] = {"name": "ada", "pub": "x", "slots": ["2026-10-09:d"], "ts": 1, "order": 0}
    [f] = _files()
    raw = f.read_text()
    for plain in (SLUG, "secret", "board", "ada", "2026-10-09", "voters"):
        assert plain not in raw and plain not in f.name
    assert set(json.loads(raw)) == {"v", "nonce", "ct"}
    assert store.load(SLUG)["voters"]["ada"]["slots"] == ["2026-10-09:d"]


def test_a_fresh_nonce_every_write():
    store.create_at(SLUG, "t", "2026-10-08T00:00:00")
    first = json.loads(_files()[0].read_text())
    with store.edit(SLUG):
        pass
    second = json.loads(_files()[0].read_text())
    assert first["nonce"] != second["nonce"] and first["ct"] != second["ct"]


def test_tampered_or_swapped_file_refuses_to_open():
    other = "ZyXwVuTsRqPoNmLkJiHgFe"
    store.create_at(SLUG, "a", "2026-10-08T00:00:00")
    store.create_at(other, "b", "2026-10-08T00:00:00")
    a, b = store._path(SLUG), store._path(other)
    a.write_text(b.read_text())   # b's blob under a's name: the AAD catches it
    with pytest.raises(ValueError):
        store.load(SLUG)
    blob = json.loads(b.read_text())
    blob["ct"] = blob["ct"][:-4] + ("AAAA" if blob["ct"][-4:] != "AAAA" else "BBBB")
    b.write_text(json.dumps(blob))
    with pytest.raises(ValueError):
        store.load(other)


def test_a_plain_poll_is_encrypted_on_first_touch():
    legacy = store.polls_dir() / f"{SLUG}.json"
    legacy.write_text(json.dumps({"slug": SLUG, "title": "old", "voters": {}}))
    assert store.exists(SLUG)
    assert store.load(SLUG)["title"] == "old"
    assert not legacy.exists() and [f.stem for f in _files()] == [store.poll_id(SLUG)]


def test_list_shows_ids_only_and_migrates():
    (store.polls_dir() / f"{SLUG}.json").write_text(json.dumps({"slug": SLUG, "title": "old", "voters": {}}))
    polls = store.all_polls()
    assert [p["id"] for p in polls] == [store.poll_id(SLUG)]
    assert set(polls[0]) == {"id", "modified"}


def test_delete_by_id_and_by_slug():
    store.create_at(SLUG, "t", "2026-10-08T00:00:00")
    assert store.delete_id(store.poll_id(SLUG)) is True
    assert store.delete_id(store.poll_id(SLUG)) is False
    store.create_at(SLUG, "t", "2026-10-08T00:00:00")
    assert store.delete(SLUG) is True and not store.exists(SLUG)
    with pytest.raises(KeyError):
        store.delete_id("../" + "0" * 61)


def test_a_poll_sealed_in_the_past_still_opens():
    """The file name and the key both come from the link: any change to how they are made leaves
    every stored poll unreadable for good. This one was sealed on 2026-12-28 (a made-up link)."""
    slug = "Golden-poll_not-a-real"
    name = "0d6a9346ac90e3182379d12a755afc0e57e7241b6f18325c3d8c307f18a8797b"
    sealed = {"v": 1, "nonce": "htRcVtYC4D3PwAQa",
              "ct": "MFQ6lxH8ab8KY/ZtLjrDVsl61QnzCWzQacwby3UaLovXWTK9mXjqyhkq1HK0vwPkr/rBqTDrd3dV"
                    "tK4Ke8eV78xnS8x8DjM8SmZ3f8dOLZ0="}
    (store.polls_dir() / f"{name}.json").write_text(json.dumps(sealed))
    assert store.load(slug) == {"slug": slug, "title": "tea", "voters": {}}
    with pytest.raises(ValueError):
        store._open(slug, {**sealed, "v": 2})


def test_a_write_that_fails_leaves_the_old_poll_and_no_scrap(monkeypatch):
    slug = store.create("tea", "2026-12-28T00:00:00")["slug"]
    before = store._path(slug).read_bytes()

    def full(*_):
        raise OSError("disk full")
    monkeypatch.setattr(store.os, "replace", full)
    with pytest.raises(OSError), store.edit(slug) as poll:
        poll["title"] = "lost"
    assert store._path(slug).read_bytes() == before
    assert [p.name for p in store.polls_dir().iterdir()] == [store._path(slug).name]


def test_every_old_plain_poll_is_sealed_and_counted():
    slugs = [c * 22 for c in "abc"]
    for slug in slugs:
        (store.polls_dir() / f"{slug}.json").write_text(json.dumps({"slug": slug, "voters": {}}))
    assert store.migrate_all() == 3 and store.migrate_all() == 0
    assert all(store.load(slug)["slug"] == slug for slug in slugs)
