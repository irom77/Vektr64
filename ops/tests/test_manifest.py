import copy
import json

import pytest

from vektr_ops.manifest import (
    Manifest,
    NotPromotable,
    add_candidate,
    load,
    promote,
    reject,
    rollback,
    save,
    version_id,
)
from vektr_ops.store import LocalStore

A, B, C = "a" * 40, "b" * 40, "c" * 40
ACCEPT = {"decision": "accept", "llr": 3.0}


def boot():
    m = Manifest(None, [])
    add_candidate(m, A, "t0")
    promote(m, A[:12], bootstrap=True)
    return m


def test_empty_store_gives_empty_manifest(tmp_path):
    assert load(LocalStore(tmp_path)) == Manifest(None, [])


def test_save_and_load_round_trip(tmp_path):
    s = LocalStore(tmp_path)
    m = boot()
    save(s, m)
    assert load(s) == m


def test_bootstrap_only_when_there_is_no_champion():
    m = boot()
    add_candidate(m, B, "t1")
    with pytest.raises(NotPromotable):
        promote(m, B[:12], bootstrap=True)


def test_promotion_needs_an_accepted_gate():
    m = boot()
    v = add_candidate(m, B, "t1")
    with pytest.raises(NotPromotable):
        promote(m, v.id)
    v.gate = {"decision": "reject"}
    with pytest.raises(NotPromotable):
        promote(m, v.id)


def test_promote_retires_the_old_champion_and_links_parent():
    m = boot()
    v = add_candidate(m, B, "t1")
    v.gate = ACCEPT
    promote(m, v.id)
    assert m.champion == B[:12] and v.status == "champion" and v.parent == A[:12]
    assert m.get(A[:12]).status == "retired"


def test_rollback_restores_the_parent():
    m = boot()
    v = add_candidate(m, B, "t1")
    v.gate = ACCEPT
    promote(m, v.id)
    restored = rollback(m)
    assert restored.id == A[:12] and m.champion == A[:12]
    assert restored.status == "champion" and m.get(B[:12]).status == "retired"


def test_rollback_without_a_parent_fails():
    with pytest.raises(NotPromotable):
        rollback(boot())


def test_reject_records_the_gate_and_never_plays():
    m = boot()
    v = add_candidate(m, B, "t1")
    reject(m, v.id, {"decision": "reject"})
    assert v.status == "rejected" and m.champion == A[:12] and m.candidates() == []


def test_adding_the_same_commit_twice_is_one_version():
    m = boot()
    assert add_candidate(m, A, "t9") is m.get(A[:12]) and len(m.versions) == 1


def test_promoting_the_champion_again_changes_nothing():
    m = boot()
    before = copy.deepcopy(m)
    promote(m, A[:12], bootstrap=True)
    assert m == before


def test_save_refuses_to_overwrite_a_newer_manifest(tmp_path):
    from helpers import B, store_with_champion

    from vektr_ops.manifest import add_candidate, load, save
    from vektr_ops.store import StoreConflict

    s = store_with_champion(tmp_path)
    mine, theirs = load(s), load(s)
    theirs.champion_version().box_nps = 1
    save(s, theirs)
    add_candidate(mine, B, "2026-11-28T00:00:00Z")
    with pytest.raises(StoreConflict):
        save(s, mine)
    assert load(s).champion_version().box_nps == 1


def test_update_applies_the_change_on_top_of_a_concurrent_write(tmp_path):
    from helpers import A, B, store_with_champion

    from vektr_ops.manifest import add_candidate, load, save, update

    s = store_with_champion(tmp_path)
    attempts = []

    def change(m):
        if not attempts:  # another machine writes between this load and this save
            other = load(s)
            other.champion_version().box_nps = 7
            save(s, other)
        attempts.append(1)
        return add_candidate(m, B, "2026-11-28T00:00:00Z").id

    assert update(s, change) == B[:12]
    after = load(s)
    assert len(attempts) == 2 and after.get(A[:12]).box_nps == 7 and after.get(B[:12]).status == "candidate"


def test_update_saves_nothing_when_the_change_raises(tmp_path):
    from helpers import store_with_champion

    from vektr_ops.manifest import NotPromotable, load, rollback, update

    s = store_with_champion(tmp_path)
    before = s.read_bytes("nets", "manifest.json")
    with pytest.raises(NotPromotable):
        update(s, rollback)
    assert s.read_bytes("nets", "manifest.json") == before


def test_add_candidate_records_the_network():
    m = boot()
    v = add_candidate(m, B, "t1", net="0123456789abcdef")
    assert v.net == "0123456789abcdef" and m.get(B[:12]).net == "0123456789abcdef"
    assert add_candidate(m, C, "t2").net is None


def test_version_id_is_the_commit_for_a_committed_network():
    assert version_id("5ba3789a5954aaaa", "d68bb16d42047a19") == "5ba3789a5954"


def test_version_id_joins_a_store_network():
    assert version_id("5ba3789a5954aaaa", "0123456789abcdef", "store") == "5ba3789a5954-01234567"


def test_store_candidate_and_commit_candidate_are_different_versions():
    m = Manifest()
    a = add_candidate(m, "5ba3789a5954aaaa", "t", "d68bb16d42047a19")
    b = add_candidate(m, "5ba3789a5954aaaa", "t", "0123456789abcdef", "store")
    assert (a.id, b.id, b.net_source) == ("5ba3789a5954", "5ba3789a5954-01234567", "store")
    assert add_candidate(m, "5ba3789a5954aaaa", "t", "0123456789abcdef", "store") is b


def test_a_manifest_saved_before_net_source_still_loads(tmp_path):
    store = LocalStore(tmp_path)
    body = {
        "schema": 1,
        "champion": "5ba3789a5954",
        "versions": [
            {"id": "5ba3789a5954", "engine_commit": "5ba3789a5954aaaa", "net": "d68bb16d42047a19",
             "parent": None, "status": "champion", "created": "t", "gate": None, "anchor": None,
             "box_nps": None}
        ],
    }
    store.write_bytes("nets", "manifest.json", json.dumps(body).encode(), overwrite=True)
    m = load(store)
    assert m.get("5ba3789a5954").net_source is None


def saved_versions(store):
    raw, _ = store.read_versioned("nets", "manifest.json")
    return json.loads(raw)["versions"]


def test_committed_network_versions_are_saved_without_net_source(tmp_path):
    store = LocalStore(tmp_path)
    save(store, boot())
    assert all("net_source" not in v for v in saved_versions(store))


def test_a_store_version_is_saved_with_net_source_and_loads_back(tmp_path):
    store = LocalStore(tmp_path)
    m = Manifest()
    add_candidate(m, "5ba3789a5954aaaa", "t", "0123456789abcdef", "store")
    save(store, m)
    assert saved_versions(store)[0]["net_source"] == "store"
    back = load(store).get("5ba3789a5954-01234567")
    assert back.net_source == "store"


def test_version_id_of_a_store_version_needs_a_network():
    with pytest.raises(ValueError):
        version_id("5ba3789a5954aaaa", None, "store")


def test_a_version_with_an_unknown_key_loads(tmp_path):
    import json

    from helpers import store_with_champion

    s = store_with_champion(tmp_path / "s")
    raw = json.loads(s.read_bytes("nets", "manifest.json"))
    raw["versions"][0]["from_the_future"] = 1
    s.write_bytes("nets", "manifest.json", json.dumps(raw).encode(), overwrite=True)
    m = load(s)
    assert m.champion_version().id == raw["champion"]


def test_bounds_are_left_out_when_unset_and_round_trip_when_set(tmp_path):
    from vektr_ops.manifest import Version, saved
    from vektr_ops.store import LocalStore

    assert "bounds" not in saved(Version(id="x", engine_commit="x"))
    s = LocalStore(tmp_path / "store")
    m = Manifest(None, [])
    add_candidate(m, B, "t1", bounds=[-3.0, 1.0])
    add_candidate(m, C, "t1")
    save(s, m)
    after = load(s)
    assert after.get(B[:12]).bounds == [-3.0, 1.0] and after.get(C[:12]).bounds is None
    assert add_candidate(after, B, "t2", bounds=[0.0, 5.0]).bounds == [-3.0, 1.0]  # an existing version keeps its own


OVERRIDE = {"reason": "3 threads gain far more than the 1-thread loss", "date": "t2"}


def test_override_promotes_a_rejected_version_and_records_why():
    m = boot()
    v = add_candidate(m, B, "t1")
    reject(m, v.id, {"decision": "reject", "games": 5800})
    promote(m, v.id, override=OVERRIDE)
    assert m.champion == v.id and v.status == "champion" and v.parent == A[:12]
    assert v.override == OVERRIDE and v.gate["decision"] == "reject"


def test_override_is_only_for_a_rejected_version():
    m = boot()
    v = add_candidate(m, B, "t1")
    with pytest.raises(NotPromotable):
        promote(m, v.id, override=OVERRIDE)  # an open candidate: finish or reject its test first
    assert m.champion == A[:12] and v.override is None


def test_override_is_left_out_when_unset_and_round_trips_when_set(tmp_path):
    s = LocalStore(tmp_path)
    m = boot()
    v = add_candidate(m, B, "t1")
    reject(m, v.id, {"decision": "reject"})
    promote(m, v.id, override=OVERRIDE)
    save(s, m)
    by_id = {x["id"]: x for x in saved_versions(s)}
    assert "override" not in by_id[A[:12]]
    assert load(s).get(v.id).override == OVERRIDE


def test_hash_mb_is_left_out_when_unset_and_round_trips_when_set(tmp_path):
    from vektr_ops.manifest import Version, saved
    from vektr_ops.store import LocalStore

    assert "hash_mb" not in saved(Version(id="x", engine_commit="x"))
    s = LocalStore(tmp_path / "store")
    m = Manifest(None, [])
    add_candidate(m, B, "t1", hash_mb=4)
    save(s, m)
    assert load(s).get(B[:12]).hash_mb == 4


def accept(m, commit):
    v = add_candidate(m, commit, "t1")
    v.gate = ACCEPT
    promote(m, v.id)
    return v


def test_the_first_champion_is_release_0_1_0_and_each_promotion_counts_up():
    m = boot()
    assert m.get(A[:12]).release == "0.1.0"
    assert [accept(m, B).release, accept(m, C).release] == ["0.2.0", "0.3.0"]


def test_a_champion_from_before_releases_counts_as_0_1_0():
    m = boot()
    m.get(A[:12]).release = None  # promoted by code that did not number releases
    assert accept(m, B).release == "0.2.0"


def test_a_rollback_keeps_the_releases_and_a_rejected_candidate_gets_none():
    m = boot()
    v = accept(m, B)
    rollback(m)
    assert m.get(A[:12]).release == "0.1.0" and v.release == "0.2.0"
    w = add_candidate(m, C, "t2")
    reject(m, w.id, {"decision": "reject"})
    assert w.release is None


def test_a_release_after_a_rollback_is_still_new():
    m = boot()
    accept(m, B)
    rollback(m)
    assert accept(m, C).release == "0.3.0"


def test_an_override_gives_a_release_too():
    m = boot()
    v = add_candidate(m, B, "t1")
    reject(m, v.id, {"decision": "reject"})
    promote(m, v.id, override=OVERRIDE)
    assert v.release == "0.2.0"


def test_release_is_left_out_when_unset_and_round_trips_when_set(tmp_path):
    s = LocalStore(tmp_path)
    m = boot()
    add_candidate(m, B, "t1")
    save(s, m)
    by_id = {x["id"]: x for x in saved_versions(s)}
    assert "release" not in by_id[B[:12]] and by_id[A[:12]]["release"] == "0.1.0"
    assert load(s).get(A[:12]).release == "0.1.0"
