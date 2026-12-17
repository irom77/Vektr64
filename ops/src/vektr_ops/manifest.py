"""The version manifest: which engine builds exist, and which one plays."""

from dataclasses import asdict, dataclass, field, fields

import json

from vektr_ops.store import Store, StoreConflict

PATH = "manifest.json"
SCHEMA = 1


class NotPromotable(Exception):
    """The requested promotion or rollback is not allowed."""


@dataclass
class Version:
    id: str
    engine_commit: str
    net: str | None = None
    parent: str | None = None
    status: str = "candidate"  # candidate, champion, rejected or retired
    created: str = ""
    gate: dict | None = None
    anchor: dict | None = None
    box_nps: int | None = None
    net_source: str | None = None  # None: the network committed at engine_commit; "store": nets:nets/<net>.vknn
    bounds: list[float] | None = None  # SPRT [elo0, elo1] for this candidate's test; None: the gate's default
    hash_mb: int | None = None  # both engines' table size (MiB) in this candidate's test; None: the gate's default
    override: dict | None = None  # {"reason", "date"} when the owner promoted it over a rejected gate
    release: str | None = None  # "0.N.0", given when it first becomes champion; the engine's name shows it


@dataclass
class Manifest:
    champion: str | None = None
    versions: list[Version] = field(default_factory=list)
    # The store state this was loaded from; never saved. A manifest is saved once per load.
    revision: str | None = field(default=None, compare=False)

    def get(self, id: str) -> Version:
        for version in self.versions:
            if version.id == id:
                return version
        raise KeyError(id)

    def champion_version(self) -> Version | None:
        return self.get(self.champion) if self.champion else None

    def candidates(self) -> list[Version]:
        return [v for v in self.versions if v.status == "candidate"]


def saved(v: Version) -> dict:
    """A version as saved; `net_source`, `bounds`, `hash_mb`, `override` and `release` are left out when None so older code can still read it."""
    d = asdict(v)
    for key in ("net_source", "bounds", "hash_mb", "override", "release"):
        if d[key] is None:
            del d[key]
    return d


def load(store: Store) -> Manifest:
    """Read the newest manifest; an empty one when the store has none yet."""
    raw, revision = store.read_versioned("nets", PATH)
    if raw is None:
        return Manifest(revision=revision)
    body = json.loads(raw)
    known = {f.name for f in fields(Version)}  # a key from newer code is ignored, not an error
    versions = [Version(**{k: x for k, x in v.items() if k in known}) for v in body.get("versions", [])]
    return Manifest(body.get("champion"), versions, revision)


def save(store: Store, m: Manifest) -> None:
    """Write the manifest; `StoreConflict` if someone else wrote it since `m` was loaded."""
    body = {"schema": SCHEMA, "champion": m.champion, "versions": [saved(v) for v in m.versions]}
    data = json.dumps(body, indent=1, sort_keys=True).encode()
    store.write_bytes("nets", PATH, data, overwrite=True, expect=m.revision)


def update(store: Store, change, attempts: int = 5):
    """Load, apply `change(manifest)`, save; start over if another machine wrote in between.

    Returns what `change` returned. Nothing is saved if `change` raises or changes nothing.
    """
    for attempt in range(attempts):
        m = load(store)
        before = (m.champion, [saved(v) for v in m.versions])
        result = change(m)
        if before == (m.champion, [saved(v) for v in m.versions]):
            return result
        try:
            save(store, m)
        except StoreConflict:
            if attempt == attempts - 1:
                raise
            continue
        return result


def version_id(engine_commit: str, net: str | None = None, net_source: str | None = None) -> str:
    """A version is named by its engine commit; a network from the store joins it."""
    if net_source == "store":
        if not net:
            raise ValueError("a store version needs a network")
        return f"{engine_commit[:12]}-{net[:8]}"
    return engine_commit[:12]


def add_candidate(
    m: Manifest,
    engine_commit: str,
    now: str,
    net: str | None = None,
    net_source: str | None = None,
    bounds: list[float] | None = None,
    hash_mb: int | None = None,
) -> Version:
    """Register a commit as a candidate; returns the existing version (bounds and table size untouched) if already known."""
    id = version_id(engine_commit, net, net_source)
    try:
        return m.get(id)
    except KeyError:
        version = Version(id=id, engine_commit=engine_commit, net=net, created=now, net_source=net_source, bounds=bounds, hash_mb=hash_mb)
        m.versions.append(version)
        return version


def usable_ratio(value) -> float | None:
    """A recorded speed ratio as a number, or None unless it is a real one in 0.1 to 1.0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0.1 <= value <= 1.0 else None  # False for NaN too


def release_number(release: str | None) -> int | None:
    """N of a release "0.N.0"; None for anything else."""
    parts = (release or "").split(".")
    if len(parts) == 3 and parts[0] == "0" and parts[2] == "0" and parts[1].isdigit():
        return int(parts[1])
    return None


def next_release(m: Manifest) -> str:
    """The release the next new champion gets: one past the highest so far. Champions from before
    releases were numbered count as 0.1.0, the crate version they played under."""
    numbers = [n for v in m.versions if (n := release_number(v.release)) is not None]
    if any(v.status in ("champion", "retired") and v.release is None for v in m.versions):
        numbers.append(1)
    return f"0.{max(numbers, default=0) + 1}.0"


def promote(m: Manifest, id: str, *, bootstrap: bool = False, override: dict | None = None) -> None:
    """Make a version the champion. Needs an accepted gate, or `bootstrap` with no champion, or
    `override` (the owner's reason and the date) for a version whose gate rejected it."""
    version = m.get(id)
    if m.champion == id:
        return
    if bootstrap:
        if m.champion is not None:
            raise NotPromotable("bootstrap is only for the first version; a champion exists")
    elif override is not None:
        if version.status != "rejected":
            raise NotPromotable(f"{id} is {version.status}; --override is only for a version its gate rejected")
        version.override = override
    elif not version.gate or version.gate.get("decision") != "accept":
        raise NotPromotable(f"{id} has not passed the gate")
    if version.release is None:
        version.release = next_release(m)
    old = m.champion_version()
    if old is not None:
        old.status = "retired"
        version.parent = old.id
    version.status = "champion"
    m.champion = id


def reject(m: Manifest, id: str, gate: dict) -> None:
    """Record a failed gate. The version is kept for reference and never played."""
    version = m.get(id)
    if version.status != "candidate":
        return
    version.gate = gate
    version.status = "rejected"


def rollback(m: Manifest) -> Version:
    """Restore the champion's parent as champion."""
    current = m.champion_version()
    if current is None or current.parent is None:
        raise NotPromotable("there is no previous champion to roll back to")
    previous = m.get(current.parent)
    current.status = "retired"
    previous.status = "champion"
    m.champion = previous.id
    return previous
