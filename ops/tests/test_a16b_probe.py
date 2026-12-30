import hashlib
import io
import subprocess
import zipfile
import pytest

from vektr_ops import a16b_probe as probe, spend
from vektr_ops.store import LocalStore, write_json, read_json


def test_package_allowlist_and_watchdog():
    request = probe.bodies("bench", "url", "digest", "private", ["NVIDIA A40"])[0]
    script = request["cmd"][-1]
    subprocess.run(["bash", "-n", "-c", script], check=True)
    assert "private" not in script and "sleep 1800" in script
    assert request["cloud"] == "SECURE"
    assert script.index("trap 'bye'") < script.index("urlopen")
    compile(probe.BOOT, "<probe>", "exec")
    with pytest.raises(ValueError):
        probe.bodies("bench", "url", "digest", "token", ["unknown"])


def test_rental_budget_and_cleanup(tmp_path):
    store = LocalStore(tmp_path)
    path = "experiments/a16b/probe/"

    class Provider:
        count = 0

        def create_pod(self, key, body):
            assert spend.month_total(store, probe.now()[:7]) == 1
            self.count += 1
            return {"id": "one", "cost": .59}

        def get_pod(self, key, pod):
            if self.count == 1:
                assert read_json(store, "nets", path+"authorized.json")["sha"] == hashlib.sha256(b"data").hexdigest()
                write_json(store, "nets", path+"status.json", {"ok": True})
                self.count += 1
                return {"status": "TERMINATED"}
            self.count += 1
            return None

    api = Provider()
    def rent(cap, approval):
        return probe.rent(store, "key", "token", "probe", "url", b"data", cap, approval, probe.GPUS, api=api)

    for cap, approval in [(10, None), (.9, 1), (100, 1)]:
        with pytest.raises(ValueError):
            rent(cap, approval)
    assert api.count == 0 and not store.list("nets", "")
    assert rent(10, 1)["status"]["ok"]
    assert api.count == 3 and spend.month_total(store, probe.now()[:7]) <= .01
    with pytest.raises(FileExistsError):
        rent(10, 1)



def test_bundle_is_deterministic_and_omits_test_labels_and_secrets(tmp_path, monkeypatch):
    monkeypatch.setattr(probe.a16b, "converted_files", lambda folder: None)
    from pathlib import Path
    def fake_read(path):
        return str(path.relative_to(tmp_path)).encode()
    monkeypatch.setattr(Path, "read_bytes", fake_read)
    first = probe.bundle(tmp_path)
    assert first == probe.bundle(tmp_path)
    with zipfile.ZipFile(io.BytesIO(first)) as archive:
        paths = archive.namelist()
        assert "trainer/src/vektr_trainer/benchmark.py" in paths
        assert "state/a15/endpoints/validation/positions.npz" in paths
        assert all("test" not in name and ".env" not in name and "checkpoint.pt" not in name
                   for name in paths)


@pytest.mark.parametrize("winner", [None, "B3"])
def test_batch_publishes_only_completed_arms(tmp_path, monkeypatch, winner):
    import json
    monkeypatch.setattr(probe.a16b, "arm_archive", lambda folder: folder.name.encode())
    published = {}
    class Runner:
        @staticmethod
        def run(root, converted, out, phase, winner, on_arm):
            assert phase == ("confirm" if winner else "screen")
            for name in probe.a16b.plan(phase, winner)["arms"]:
                targeted = 100000 if name in ("B8", "B9-targeted") else 0
                folder = out / name
                folder.mkdir()
                (folder / "run.json").write_text(json.dumps(dict(
                    steps=2500, base_samples=10000000-targeted, endpoint_samples=targeted)))
                on_arm(folder)

    hashes = probe.run_batch(Runner, tmp_path, published.__setitem__, winner)
    assert len(hashes) == 5
    assert hashes == {k: hashlib.sha256(v).hexdigest() for k, v in published.items()}


def test_confirmation_rejects_missing_endpoints_before_upload(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(probe.a16b, "arm_archive", lambda folder: folder.name.encode())
    published = {}

    class Runner:
        @staticmethod
        def run(root, converted, out, phase, winner, on_arm):
            for name in ("B6", "B7", "B8"):
                folder = out / name
                folder.mkdir()
                (folder / "run.json").write_text(json.dumps(dict(
                    steps=2500, base_samples=10_000_000, endpoint_samples=0)))
                on_arm(folder)

    with pytest.raises(ValueError, match="incomplete B8"):
        probe.run_batch(Runner, tmp_path, published.__setitem__, "B3")
    assert list(published) == ["B6", "B7"]


def test_qat_budget_and_watchdog(tmp_path, monkeypatch):
    from vektr_ops import burst
    store = LocalStore(tmp_path)

    def launch(key, requests, limit, *, max_rate, confirm, **kwargs):
        assert limit == 1200 and max_rate * (limit + 600) / 3600 <= .30
        assert all("sleep 1200" in body["cmd"][-1] for body in requests)
        assert not confirm("test", .61)
        assert confirm("test", .59)
        path = probe.a16b.prefix("qat")
        assert read_json(store, "nets", path + "authorized.json")["qat"]
        write_json(store, "nets", path+"status.json", {"ok": True})
        return dict(pod="test", gpu="A40", rate=.59)

    monkeypatch.setattr(burst, "run_pod", launch)
    monkeypatch.setattr(probe.time, "sleep", lambda _: None)

    class Provider:
        @staticmethod
        def get_pod(key, pod):
            return None

    def rent(amount):
        return probe.rent(store, "key", "token", "qat", "url", b"x", 10, amount,
                          probe.GPUS, qat=True, api=Provider)

    with pytest.raises(ValueError):
        rent(1)
    assert rent(.30)["status"]["ok"]
