import shutil
import subprocess
from pathlib import Path

import pytest

from vektr_ops import builds

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.slow
@pytest.mark.parametrize("hidden", [256, 512])
def test_the_engine_builds_and_agrees_with_the_trainer_at_a_wider_network(tmp_path, hidden):
    if shutil.which("cargo") is None or shutil.which("uv") is None:
        pytest.skip("needs cargo and uv")
    net_dir = tmp_path / "net"
    subprocess.run(
        ["uv", "run", "--project", str(REPO / "trainer"), "python", "-m", "vektr_trainer.vknn",
         "random", "--seed", "9", "--hidden", str(hidden), "--out", str(net_dir)],
        check=True, capture_output=True, text=True,
    )
    net = (net_dir / "default.vknn").read_bytes()
    check = (net_dir / "default.check").read_bytes()
    assert builds.net_hidden(net) == hidden
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO, check=True, capture_output=True, text=True
    ).stdout.strip()

    scratch = tmp_path / "scratch"
    scratch.mkdir()
    builds.compile_into(REPO, commit, scratch, overlay=(net, check))

    engine = scratch / "engine"
    binary = engine / "target" / "release" / "vektr"
    assert builds.netcheck(binary), f"the width-{hidden} build disagrees with its check file"
    bench = subprocess.run([str(binary), "bench", "6"], capture_output=True, text=True, timeout=600)
    assert bench.returncode == 0, bench.stdout + bench.stderr
    nodes, nps = builds.parse_bench(bench.stdout)
    print(f"width {hidden}: {nodes} nodes {nps} nps")

    # simd equals scalar, the saturated network and bad bytes, all at this width. The material
    # test is left out: it expects a trained network, and a random one does not know material.
    tests = subprocess.run(
        ["cargo", "test", "--release", "--test", "nnue", "--", "--skip", "the_embedded_network_knows_material"],
        cwd=engine, capture_output=True, text=True, timeout=900,
    )
    assert tests.returncode == 0, tests.stdout[-3000:] + tests.stderr[-3000:]
    assert "a_saturated_network_scores_as_the_reference_does ... ok" in tests.stdout
