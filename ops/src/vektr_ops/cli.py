"""`vektr-ops`: run and inspect the Vektr64 bot."""

import datetime
import json
import os
import subprocess
import time
import urllib.request
import zlib
from pathlib import Path

import psutil
import typer
import yaml
import zstandard

from vektr_ops import builds
from vektr_ops import gate as gate_mod
from vektr_ops import burst as burst_mod
from vektr_ops import manifest, rounds, selfplay, spend
from vektr_ops.selfplay import PER_NET
from vektr_ops.book import book_path
from vektr_ops.botconfig import SYZYGY_FILES, bot_threads, load_env, render, syzygy_count
from vektr_ops.sizing import hash_mb
from vektr_ops.store import Store, StoreUnavailable, open_store
from vektr_ops.sync import engine_dir

ACCOUNT = "Vektr64"
SERVICE = "vektr64"

# Tracebacks never show local variables: they would print tokens held in them.
app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_show_locals=False)


def repo_root() -> Path:
    """The repository root: the parent of `ops/`."""
    return Path(__file__).resolve().parents[3]


def build_engine(root: Path) -> None:
    """Compile the engine in release mode; exits with cargo's output on failure."""
    result = subprocess.run(
        ["cargo", "build", "--release"], cwd=root / "engine", capture_output=True, text=True
    )
    if result.returncode != 0:
        typer.echo(result.stdout + result.stderr, err=True)
        raise typer.Exit(result.returncode)


def resolve_commit(root: Path, ref: str) -> str:
    """The full commit id a git ref names; exits if git does not know it."""
    done = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        typer.echo(f"error: {ref!r} is not a commit in this repository")
        raise typer.Exit(2)
    return done.stdout.strip()


def is_pushed(root: Path, commit: str) -> bool:
    """True when some branch on `origin` contains the commit, so other machines can build it."""
    done = subprocess.run(
        ["git", "branch", "-r", "--contains", commit], cwd=root, capture_output=True, text=True
    )
    return done.returncode == 0 and bool(done.stdout.strip())


def the_store(root: Path) -> Store:
    """The configured store; exits with an explanation when there is none."""
    try:
        return open_store(load_env(root))
    except StoreUnavailable as error:
        typer.echo(f"error: {error}")
        raise typer.Exit(2)


def utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def progress_line(v: dict) -> str:
    if "llr" not in v:
        return f"{v.get('decision', '?')} ({v.get('reason', '')})"
    return f"games={v['games']} llr={v['llr']:+.2f} elo={v['elo']:+.1f} ±{v['margin']:.1f}"


def shards_used(store: Store) -> str:
    """The newest self-play shard a finished round already trained on, for the champion's network."""
    champion = manifest.load(store).champion_version()
    return rounds.used_up_to(rounds.load_rounds(store, skip_broken=True), champion.net if champion else None)


@app.command()
def gate(
    ref: str = typer.Argument(None, help="Git ref of the candidate engine."),
    work: bool = typer.Option(False, "--work", help="Run as a worker on every open test."),
    max_batches: int = typer.Option(0, "--max-batches", help="Stop after this many batches."),
    anyway: bool = typer.Option(False, "--anyway", help="Start even while an automatic round is open."),
    no_regression: bool = typer.Option(
        False,
        "--no-regression",
        help="Accept a change that is not worse (bounds -3, +1), for a change that only helps outside "
        "the 1-thread gate, such as more threads.",
    ),
    hash_mb: int = typer.Option(
        0,
        "--hash",
        help="Both engines' table size in MiB for this test (default 16), e.g. small enough to fill "
        "in the gate's short games the way the bot's table fills on Lichess.",
    ),
) -> None:
    """Test a candidate engine against the champion until the result is decided."""
    root = repo_root()
    store = the_store(root)
    if work:
        gate_mod.work(
            store,
            root,
            datagen=lambda: selfplay.step(
                store, root, load_env(root), commit=resolve_commit(root, "HEAD"), after=shards_used(store)
            ),
        )
        return
    if ref is None:
        typer.echo("error: give a git ref to test, or --work")
        raise typer.Exit(2)
    commit = resolve_commit(root, ref)
    if not is_pushed(root, commit):
        typer.echo(f"error: {commit[:12]} is not on origin; push it first so every machine can build it")
        raise typer.Exit(2)
    m0 = manifest.load(store)
    if m0.champion is None:
        typer.echo("error: there is no champion yet; run `vektr-ops promote <ref> --bootstrap`")
        raise typer.Exit(2)
    champion = m0.get(m0.champion)
    try:
        open_round = rounds.newest_open(rounds.load_rounds(store))
    except Exception:  # a fault reading rounds is treated as no open round
        open_round = None
    if open_round is not None and not anyway:
        typer.echo(
            f"an automatic round ({open_round['id']}, {open_round['status']}) is open; "
            "wait for it to end, or pass --anyway"
        )
        raise typer.Exit(2)
    if open_round is not None:
        typer.echo(
            f"note: automatic round {open_round['id']} is open; "
            "its candidate was built on the champion's engine at that time"
        )
    paired = False
    if champion.net_source == "store":
        try:
            paired = not builds.changes_net(root, commit)
        except RuntimeError as error:
            typer.echo(f"error: cannot tell whether {commit[:12]} changes the network\n{str(error)[-500:]}")
            raise typer.Exit(2)
    net, net_source = (champion.net, "store") if paired else (builds.net_hash(root, commit), None)
    if paired:
        probe = manifest.Version(
            id=manifest.version_id(commit, net, "store"), engine_commit=commit, net=net, created=utc_now(), net_source="store"
        )
    if paired or net is not None:
        try:
            binary = builds.build_version(store, root, probe) if paired else builds.ensure_build(root, commit)
        except builds.BuildFailed as error:
            typer.echo(f"error: {commit[:12]} does not build\n{str(error)[-500:]}")
            raise typer.Exit(2)
        if not builds.netcheck(binary):
            typer.echo("error: engine and trainer disagree on the network")
            raise typer.Exit(2)
    asked = list(gate_mod.NO_REGRESSION) if no_regression else None
    asked_hash = hash_mb or None
    candidate = manifest.update(
        store, lambda m: manifest.add_candidate(m, commit, utc_now(), net, net_source, asked, asked_hash)
    )
    if paired:
        typer.echo(f"testing with the champion's network {net}")
    if candidate.status == "champion":
        typer.echo(f"{candidate.id} is already the champion")
        return
    if candidate.status != "candidate":
        reason = (candidate.gate or {}).get("reason", "")
        typer.echo(f"{candidate.id} is already {candidate.status} ({reason})")
        return
    if candidate.bounds != asked:
        elo0, elo1 = gate_mod.bounds_of(candidate)
        typer.echo(
            f"error: {candidate.id} is already being tested with bounds {elo0:g}, {elo1:+g}; "
            "reject it first to change them"
        )
        raise typer.Exit(2)
    if candidate.hash_mb != asked_hash:
        typer.echo(
            f"error: {candidate.id} is already being tested with a {candidate.hash_mb or 'default'} MiB table; "
            "reject it first to change it"
        )
        raise typer.Exit(2)
    note = f" (no-regression, bounds {asked[0]:g}, {asked[1]:+g})" if asked else ""
    if asked_hash:
        note += f" ({asked_hash} MiB table)"
    typer.echo(f"testing {candidate.id} against champion {manifest.load(store).champion}{note}")
    played = 0
    while True:
        v = gate_mod.step(store, root, candidate)
        played += 1
        typer.echo(progress_line(v))
        if v["decision"] != "continue":
            typer.echo(f"decision: {v['decision']} ({v.get('reason', '')})")
            return
        if max_batches and played >= max_batches:
            typer.echo("stopped: batch limit reached, test still open")
            return


@app.command()
def tune(
    name: str = typer.Argument(..., help="Name of this tuning run; its state is kept under state/tune/."),
    ref: str = typer.Option("HEAD", "--ref", help="Git ref of the engine to tune."),
    games: int = typer.Option(10000, "--games", help="Games to play in all."),
    pairs: int = typer.Option(8, "--pairs", help="Opening pairs per iteration."),
    only: str = typer.Option(None, "--only", help="Comma-separated parameters to tune."),
    write: bool = typer.Option(False, "--write", help="Write the tuned values to engine/params/search.txt."),
    full_tc: bool = typer.Option(
        False, "--full-tc", help="Play at the gate's time control instead of half of it (for the tm_* values)."
    ),
) -> None:
    """Propose search parameters by self-play (SPSA); commits nothing and starts no gate."""
    from vektr_ops import match, tools, tune as tune_mod

    root = repo_root()
    if match.bot_here():
        typer.echo("error: this machine plays rated games; tune on another machine")
        raise typer.Exit(2)
    if pairs < 1:
        typer.echo("error: --pairs must be at least 1")
        raise typer.Exit(2)
    if games < 2 * pairs:
        typer.echo(f"error: --games must be at least 2 * --pairs ({2 * pairs}); one iteration plays two games per pair")
        raise typer.Exit(2)
    commit = resolve_commit(root, ref)
    names = [n for n in only.split(",") if n] if only else None
    iterations = games // (2 * pairs)
    params_file = root / "engine" / "params" / "search.txt"
    path = root / "state" / "tune" / f"{name}.json"
    if path.exists():
        state = json.loads(path.read_text())
        for flag, saved, given in (
            ("--ref", state["ref"], commit),
            ("--games", state["games_total"], games),
            ("--pairs", state["pairs"], pairs),
            ("--only", state["only"], names),
            ("--full-tc", state.get("full_tc", False), full_tc),
        ):
            if saved != given:
                typer.echo(f"error: {name} was started with {flag} {saved}, not {given}")
                raise typer.Exit(2)
    else:
        try:
            params = tune_mod.read_params(committed_params(root, commit))
            chosen = tune_mod.tunable(params, names)
        except (OSError, ValueError) as error:
            typer.echo(f"error: {error}")
            raise typer.Exit(2)
        if names is None:
            left = [f"{p.name} ({switch} is 0)" for p, switch in tune_mod.switched_off(params)]
            if left:
                typer.echo(f"left out, technique is off: {', '.join(left)}; name them with --only to tune them")
        state = tune_mod.new_state(chosen, iterations, zlib.crc32(name.encode()))
        state.update(name=name, ref=commit, only=names, games_total=games, pairs=pairs, full_tc=full_tc)
    resumed = path.exists()
    if resumed and write:
        _tune_report(state, params_file, write)
        return
    if resumed:
        typer.echo(f"resuming from {state['k']}/{state['iterations']}")
    if state["k"] < state["iterations"]:
        try:
            binary = builds.ensure_build(root, commit)
        except builds.BuildFailed as error:
            typer.echo(f"error: {commit[:12]} does not build\n{str(error)[-500:]}")
            raise typer.Exit(2)
        here_nps = builds.bench_nps(binary)
        box_nps = here_nps
        try:
            champion = manifest.load(open_store(load_env(root))).champion_version()
            box_nps = (champion.box_nps if champion else None) or here_nps
        except Exception:  # without a store the box's speed is unknown: assume this machine's
            typer.echo("note: could not read the box's speed from the store; using this machine's")
        base, inc = match.scaled_tc(box_nps, here_nps).split("+")
        share = 1 if full_tc else 2
        tc = f"{float(base) / share:.2f}+{float(inc) / share:.3f}"
        jobs = match.concurrency(*gate_mod.machine(), False)
        fastchess = tools.ensure(tools.FASTCHESS, root / "tools")
        book = tools.ensure(tools.BOOK, root / "tools")

        def play(plus: dict, minus: dict, seed: int) -> tuple[int, int, int]:
            options = {**gate_mod.ENGINE_OPTIONS}
            a = match.Engine("plus", binary, {**options, **{k: str(v) for k, v in plus.items()}})
            b = match.Engine("minus", binary, {**options, **{k: str(v) for k, v in minus.items()}})
            result, _ = match.run_batch(
                fastchess, a, b, tc=tc, book=book, pairs=pairs, jobs=jobs, seed=seed % 2**31,
                workdir=root / "state" / "tune" / f"{name}-work", low_priority=False,
                swap=seed % 2 == 1,  # fastchess handicaps the engine it lists first
            )
            if result.games == 0:
                return 0, 0, 0
            return result.wins, result.draws, result.losses

        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            while state["k"] < state["iterations"]:
                state = tune_mod.step(state, play)
                part = path.with_name(path.name + ".part")
                part.write_text(json.dumps(state))
                part.replace(path)
                if state["k"] % 25 == 0:
                    values = " ".join(f"{k}={v}" for k, v in tune_mod.rounded(state).items())
                    typer.echo(f"{state['k']}/{state['iterations']} games={state['games']} theta: {values}")
        except (match.Interrupted, KeyboardInterrupt):
            typer.echo(f"interrupted at {state['k']}/{state['iterations']}; the unfinished batch is dropped")
            raise typer.Exit(130)
        except tune_mod.TuneFailed as error:
            typer.echo(f"error: {error}")
            raise typer.Exit(1)
    _tune_report(state, params_file, write)


def committed_params(root: Path, commit: str) -> str:
    """The text of engine/params/search.txt as the commit has it."""
    done = subprocess.run(
        ["git", "show", f"{commit}:engine/params/search.txt"], cwd=root, capture_output=True, text=True
    )
    if done.returncode != 0:
        raise ValueError(f"{commit[:12]} has no engine/params/search.txt")
    return done.stdout


def _tune_report(state: dict, params_file: Path, write: bool) -> None:
    """Print the start and tuned values; with `write`, put the tuned ones in the params file."""
    from vektr_ops import tune as tune_mod

    if write:
        try:
            working = {p.name: p for p in tune_mod.read_params(params_file.read_text())}
        except (OSError, ValueError) as error:
            typer.echo(f"error: cannot read {params_file}: {error}")
            raise typer.Exit(2)
        differing = []
        for param in state["start"]:
            now = working.get(param)
            saved = (state["lo"][param], state["hi"][param])
            if now is None:
                differing.append(f"{param}: not in {params_file.name} any more")
            elif (now.lo, now.hi) != saved:
                differing.append(f"{param}: range is {now.lo} {now.hi} in {params_file.name}, {saved[0]} {saved[1]} in the saved run")
        if differing:
            typer.echo(f"error: {params_file} no longer matches the run; not writing:\n" + "\n".join(differing))
            raise typer.Exit(2)
    tuned = tune_mod.rounded(state)
    if write and state["k"] < state["iterations"]:
        typer.echo(f"note: this run is unfinished ({state['k']}/{state['iterations']} iterations); these are intermediate values")
    typer.echo(f"{'name':<20}{'start':>8}{'tuned':>8}")
    for param, start in state["start"].items():
        typer.echo(f"{param:<20}{start:>8}{tuned[param]:>8}")
    if write:
        params_file.write_text(tune_mod.write_params(params_file.read_text(), tuned))
        typer.echo(f"wrote {params_file}")


@app.command()
def datagen(
    shards: int = typer.Option(1, "--shards", help="How many shards to generate and upload."),
    threads: int = typer.Option(None, "--threads", help="Engine threads; default fits this machine."),
) -> None:
    """Play self-play games with the champion's network and upload them as training data."""
    from vektr_ops.match import bot_here, concurrency

    root = repo_root()
    store = the_store(root)
    if threads is None:
        threads = concurrency(*gate_mod.machine(), bot_here(), bot_threads(load_env(root)))
    if threads < 1:
        typer.echo("error: this machine must not play right now")
        raise typer.Exit(1)
    commit = resolve_commit(root, "HEAD")
    for _ in range(shards):
        started = time.monotonic()
        try:
            path = selfplay.generate(store, root, commit=commit, threads=threads)
        except (selfplay.DatagenFailed, StoreUnavailable) as error:
            typer.echo(f"error: {error}")
            raise typer.Exit(1)
        rate = selfplay.SHARD_POSITIONS / (time.monotonic() - started)
        typer.echo(f"{path}  {rate:,.0f} positions/s")


@app.command()
def anchors(
    id: str = typer.Argument(None, help="Version id; the champion when omitted."),
) -> None:
    """Measure a version against fixed-strength opponents to place it on the rating scale."""
    from vektr_ops.anchors import anchor_step

    root = repo_root()
    store = the_store(root)
    m = manifest.load(store)
    try:
        version = m.get(id) if id else m.champion_version()
    except KeyError:
        typer.echo(f"error: no version {id!r} in the manifest")
        raise typer.Exit(2)
    if version is None:
        typer.echo("error: there is no champion yet; run `vektr-ops promote <ref> --bootstrap`")
        raise typer.Exit(2)
    while (current := anchor_step(store, root, version)) is not None:
        elo = "?" if current["elo"] is None else f"{current['elo']:.0f}"
        typer.echo(f"games={current['games']} rating={elo} ±{current['margin']:.0f}")
    done = manifest.load(store).get(version.id).anchor
    typer.echo(f"anchor rating of {version.id}: {done['elo']:.0f} ±{done['margin']:.0f}")


@app.command()
def lc0(
    lc0_path: Path = typer.Option(None, "--lc0", help="Lc0 binary; `lc0` on PATH when omitted."),
    net: Path = typer.Option(None, help="Lc0 network; the only one next to the binary when omitted."),
    games: int = typer.Option(100, min=2, help="Games to play, in pairs with colours swapped."),
    tc: str = typer.Option("10+0.1", help="Time control, seconds+increment, as fastchess takes it."),
    threads: int = typer.Option(1, min=1, help="Lc0 threads per game."),
) -> None:
    """Play the engine in this checkout against Lc0 here and print the result; writes no store."""
    from vektr_ops import lc0 as lc0_mod
    from vektr_ops import tools
    from vektr_ops.match import Interrupted, bot_here, run_batch

    root = repo_root()
    try:
        binary = lc0_mod.find_lc0(lc0_path)
        network = lc0_mod.find_net(net, binary)
    except lc0_mod.Lc0Missing as error:
        typer.echo(f"error: {error}")
        raise typer.Exit(2)
    build_engine(root)
    ours, theirs = lc0_mod.engines(root / "engine/target/release/vektr", binary, network, threads)
    cores, available_mb = gate_mod.machine()
    with_bot = bot_here()
    jobs = lc0_mod.jobs(cores, available_mb, with_bot, threads)
    workdir = root / "state" / "lc0" / time.strftime("%Y%m%d-%H%M%S")
    typer.echo(f"{games} games at {tc}, {jobs} at a time, Lc0 net {network.name}; games in {workdir}")
    try:
        result, _ = run_batch(
            tools.ensure(tools.FASTCHESS, root / "tools"),
            ours,
            theirs,
            tc=tc,
            book=tools.ensure(tools.BOOK, root / "tools"),
            pairs=(games + 1) // 2,
            jobs=jobs,
            seed=zlib.crc32(workdir.name.encode()),
            workdir=workdir,
            low_priority=with_bot,
        )
    except Interrupted as stopped:
        typer.echo("interrupted; the games so far:")
        result = stopped.result
    typer.echo(lc0_mod.summarize(result).line())


@app.command()
def promote(
    ref: str = typer.Argument(..., help="Version id, or a git ref with --bootstrap."),
    bootstrap: bool = typer.Option(False, "--bootstrap", help="Register the first champion."),
    override: str | None = typer.Option(
        None, "--override", help="Promote a version its gate rejected; the reason is kept in the manifest."
    ),
) -> None:
    """Make a version the champion. Needs a passed gate, except for the very first version or with --override."""
    if override is not None and not override.strip():
        typer.echo("error: --override needs a reason")
        raise typer.Exit(2)
    if override is not None and bootstrap:
        typer.echo("error: --override and --bootstrap cannot be used together")
        raise typer.Exit(2)
    root = repo_root()
    store = the_store(root)
    commit = resolve_commit(root, ref) if bootstrap else None

    def change(m) -> str:
        if bootstrap:
            version = manifest.add_candidate(m, commit, utc_now())
            manifest.promote(m, version.id, bootstrap=True)
        elif override is not None:
            manifest.promote(m, ref, override={"reason": override.strip(), "date": utc_now()})
        else:
            manifest.promote(m, ref)
        return m.champion

    try:
        champion = manifest.update(store, change)
    except KeyError:
        typer.echo(f"error: no version {ref!r} in the manifest")
        raise typer.Exit(2)
    except manifest.NotPromotable as error:
        typer.echo(f"error: {error}")
        raise typer.Exit(2)
    typer.echo(f"champion: {champion}")


@app.command()
def reject(id: str = typer.Argument(..., help="Version id of an open candidate.")) -> None:
    """Withdraw a candidate: its test stops on every machine and it is never played."""
    store = the_store(repo_root())

    def change(m) -> None:
        if m.get(id).status != "candidate":
            raise manifest.NotPromotable(f"{id} is {m.get(id).status}, not an open candidate")
        record = {"decision": "reject", "reason": "withdrawn", "games": 0, "finished": utc_now()}
        manifest.reject(m, id, record)

    try:
        manifest.update(store, change)
    except KeyError:
        typer.echo(f"error: no version {id!r} in the manifest")
        raise typer.Exit(2)
    except manifest.NotPromotable as error:
        typer.echo(f"error: {error}")
        raise typer.Exit(2)
    typer.echo(f"rejected: {id}")


@app.command()
def rollback() -> None:
    """Restore the previous champion. The box switches back at its next sync."""
    store = the_store(repo_root())
    try:
        restored = manifest.update(store, manifest.rollback)
    except manifest.NotPromotable as error:
        typer.echo(f"error: {error}")
        raise typer.Exit(2)
    typer.echo(f"champion: {restored.id}")


@app.command()
def prep(
    positions: int = typer.Option(30_000_000, "--positions", help="Positions to prepare, in whole shards."),
) -> None:
    """Turn the Lichess evaluation database into training shards in the data store."""
    from vektr_ops import data

    root = repo_root()
    store = the_store(root)
    try:
        uploaded = data.run_prep(store, root, positions=positions)
    except (ValueError, subprocess.CalledProcessError) as error:
        typer.echo(f"error: {error}")
        raise typer.Exit(2)
    typer.echo(f"shards uploaded: {uploaded}")


@app.command()
def train(
    run: str = typer.Option(..., "--run", help="Run id; an existing run resumes from its checkpoint."),
    minutes: float = typer.Option(..., "--minutes", help="Training time budget in minutes."),
    shards: int = typer.Option(None, "--shards", help="Use only the first N shards."),
    selfplay: int = typer.Option(PER_NET, "--selfplay", help="Also train on the newest N self-play shards (0 = none)."),
    hidden: int = typer.Option(None, "--hidden", help="Hidden width of the network (default 128)."),
) -> None:
    """Train a network on the prepared shards; checkpoints and results go to the store."""
    from vektr_ops import training

    if hidden is not None and not training.valid_hidden(hidden):
        typer.echo(f"error: {training.HIDDEN_ERROR}")
        raise typer.Exit(2)
    root = repo_root()
    store = the_store(root)
    try:
        record = training.run_training(
            store, root, run, minutes=minutes, shards=shards, selfplay=selfplay, hidden=hidden, env=load_env(root)
        )
    except (RuntimeError, ValueError, OSError, StoreUnavailable) as error:
        typer.echo(f"error: {error}")
        raise typer.Exit(1)
    typer.echo(f"net: {record['net']} val_loss={record.get('val_loss')} stored as runs/{run}/")


def runpod_api():
    """The RunPod client module; tests replace this with a fake."""
    from vektr_ops import runpod

    return runpod


@app.command()
def burst(
    minutes: float = typer.Option(None, "--minutes", help="Training time budget in minutes."),
    run: str = typer.Option(None, "--run", help="Run id; an existing run resumes from its checkpoint."),
    max_rate: float = typer.Option(None, "--max-rate", help="Highest acceptable price, USD per hour."),
    yes: bool = typer.Option(False, "--yes", help="Do not ask before the pod starts working."),
    list_pods: bool = typer.Option(False, "--list", help="List the pods this tool started."),
    kill: bool = typer.Option(False, "--kill", help="Delete every pod this tool started."),
    local: bool = typer.Option(False, "--local", help="Run the burst script on this machine; no RunPod."),
    cloud: str = typer.Option("secure", "--cloud", help="RunPod cloud: secure (default) or community."),
    hidden: int = typer.Option(None, "--hidden", help="Hidden width of the network (default 128)."),
    wait: float = typer.Option(0, "--wait", help="Minutes to keep trying, every 5, while no GPU is free."),
) -> None:
    """Rent a GPU pod that trains a network, uploads it and always deletes itself."""
    from vektr_ops import burst as burst_mod
    from vektr_ops import training

    if hidden is not None and not training.valid_hidden(hidden):
        typer.echo(f"error: {training.HIDDEN_ERROR}")
        raise typer.Exit(2)

    root = repo_root()
    env = load_env(root)
    if local:
        if minutes is None:
            typer.echo("error: give --minutes")
            raise typer.Exit(2)
        run = run or "local-" + utc_now().replace(":", "").replace("-", "")
        done = subprocess.run(
            ["bash", str(root / "deploy" / "burst.sh")],
            cwd=root,
            env={
                **env, "VEKTR_LOCAL": "1", "VEKTR_RUN": run, "VEKTR_MINUTES": str(minutes),
                **({"VEKTR_HIDDEN": str(hidden)} if hidden is not None else {}),
            },
        )
        raise typer.Exit(done.returncode)

    key = env.get("RUNPOD_API_KEY", "")
    if not key:
        typer.echo(
            "error: RUNPOD_API_KEY is not set. Create a key at https://www.runpod.io/console/user/settings "
            "(API Keys, pods read and write) and put it in .env"
        )
        raise typer.Exit(2)
    api = runpod_api()
    if list_pods or kill:
        pods = [p for p in api.list_pods(key) if str(p.get("name", "")).startswith(burst_mod.NAME_PREFIX)]
        if list_pods:
            for p in pods:
                typer.echo(f"{p['id']}  {p.get('name')}  {p.get('status')}  ${p.get('cost')}/h")
            if not pods:
                typer.echo("no pods")
        else:
            killed, failed = burst_mod.kill_all(key, api=api)
            typer.echo(f"deleted: {', '.join(killed)}" if killed else "no pods")
            if failed:
                typer.echo(f"error: could not delete: {', '.join(failed)}; check the RunPod console", err=True)
                raise typer.Exit(1)
        return

    if minutes is None:
        typer.echo("error: give --minutes (or --list, --kill, --local)")
        raise typer.Exit(2)
    cloud = cloud.upper()
    if cloud not in ("SECURE", "COMMUNITY"):
        typer.echo("error: --cloud must be secure or community")
        raise typer.Exit(2)
    burst_token = env.get("HF_BURST_TOKEN", "")
    token = burst_token or env.get("HF_TOKEN", "")
    if not token:
        typer.echo("error: HF_TOKEN is not set; the pod needs it to read the data and store the network")
        raise typer.Exit(2)
    commit = resolve_commit(root, "HEAD")
    if not is_pushed(root, commit):
        typer.echo(f"error: {commit[:12]} is not on origin; push it first so the pod can fetch it")
        raise typer.Exit(2)
    run = run or "burst-" + utc_now().replace(":", "").replace("-", "")
    rate_cap = burst_mod.MAX_RATE if max_rate is None else max_rate
    hard_s = burst_mod.hard_limit(minutes)
    if not burst_token:
        typer.echo(
            "note: the pod gets your full HF_TOKEN; set HF_BURST_TOKEN to a fine-grained token "
            "limited to the two vektr64-* repos"
        )
    bodies = [burst_mod.pod_body(run, commit, minutes, token, gpu, cloud, hidden) for gpu in burst_mod.GPUS]
    now = utc_now()
    try:
        ledger = open_store(env)
        entry = spend.open_entry(ledger, run, now, rate_cap * hard_s / 3600)
    except Exception:
        typer.echo("error: could not record the spend; not starting a pod")
        raise typer.Exit(1)

    def settle(**fields) -> None:
        """Close the ledger entry and say what the burst cost; a failure here only warns."""
        try:
            cost = spend.close_entry(ledger, entry, ended=utc_now(), **fields)
            total = spend.month_total(ledger, spend.month_of(now))
        except Exception as error:
            typer.echo(f"WARNING: could not close the spend entry {entry} ({error}); it counts at its reserve", err=True)
            return
        typer.echo(f"spent: ${cost:.2f} (this month: ${total:.2f})")

    try:
        result = burst_mod.run_pod(
            key,
            bodies,
            hard_s,
            max_rate=rate_cap,
            api=api,
            finished=_run_state(root, run),
            confirm=None if yes else (lambda pod, rate: typer.confirm("continue?", default=False)),
            say=lambda text, err=False: typer.echo(text, err=err),
            wait_s=wait * 60,
        )
    except burst_mod.BurstFailed as error:
        if error.pod_may_exist:
            typer.echo(f"error: {error}")
            typer.echo(f"the spend entry stays at its reserve ({entry}) because a pod may still be running")
            raise typer.Exit(1)
        settle(pod="", gpu="", rate=0.0, seconds=0)
        typer.echo(f"error: {error}")
        raise typer.Exit(1)
    settle(pod=result["pod"], gpu=result["gpu"], rate=result["rate"], seconds=result["seconds"])
    if result["outcome"] == "cancelled":
        raise typer.Exit(1)
    try:
        finished = the_store(root).read_bytes("nets", f"runs/{run}/net.vknn") is not None
    except typer.Exit:
        finished = False
    if not finished:
        _show_burst_log(root, run)
        typer.echo(f"error: the pod is gone but run {run} has no network in the store; start again with --run {run}")
        raise typer.Exit(1)
    typer.echo(f"network ready: vektr-ops install-net {run}")


def _run_state(root: Path, run: str):
    """A check for `watch`: has the run's record or its failure log changed in the store since now?"""
    from vektr_ops import burst as burst_mod

    try:
        store = the_store(root)
    except typer.Exit:
        return None
    return burst_mod.run_state(store, run)


def _show_burst_log(root: Path, run: str) -> None:
    """Print the failed pod's own output (`runs/<run>/burst.log`) when it left one in the store."""
    from vektr_ops import burst as burst_mod

    try:
        env = load_env(root)
        raw = open_store(env).read_bytes("nets", f"runs/{run}/burst.log")
    except Exception:
        return
    if raw:
        typer.echo(f"--- runs/{run}/burst.log ---")
        typer.echo(burst_mod.redact(raw.decode(errors="replace"), env).rstrip())
        typer.echo("--- end of burst.log ---")


@app.command("burst-log")
def burst_log(
    file: Path = typer.Argument(..., help="The text to upload: the tail of a pod's output."),
    run: str = typer.Option(..., "--run", help="Run id; the text goes to nets:runs/<run>/burst.log."),
) -> None:
    """Upload a failed burst's output to the store, with every token value replaced by ***."""
    from vektr_ops import burst as burst_mod

    root = repo_root()
    env = load_env(root)
    try:
        text = burst_mod.redact(file.read_text(errors="replace"), env)
        open_store(env).write_bytes("nets", f"runs/{run}/burst.log", text.encode(), overwrite=True)
    except (OSError, StoreUnavailable) as error:
        typer.echo(f"error: {error}")
        raise typer.Exit(1)


def engine_check(root: Path) -> list[str]:
    """Build the engine and run its network check; returns the failure lines, empty when it passes."""
    try:
        build_engine(root)
    except typer.Exit:
        return ["engine build failed"]
    done = subprocess.run(
        [str(root / "engine" / "target" / "release" / "vektr"), "netcheck"],
        capture_output=True, text=True,
    )
    if done.returncode == 0:
        return []
    return (done.stdout + done.stderr).strip().splitlines() or [f"netcheck exited {done.returncode}"]


@app.command()
def book(
    months: int = typer.Option(12, help="How many complete months of broadcasts to use."),
    min_elo: int = typer.Option(2400, help="Both players must be rated at least this."),
    plies: int = typer.Option(20, help="Half-moves of each game that go into the book."),
    min_games: int = typer.Option(5, help="A move needs this many games to enter the book."),
) -> None:
    """Build the bot's opening book from Lichess broadcast games."""
    from vektr_ops import book as book_mod

    root = repo_root()
    names = book_mod.month_names(datetime.date.today(), months)
    paths = book_mod.download_months(names, root / "state" / "book")
    for stale in book_mod.remove_stale_months(names, root / "state" / "book"):
        typer.echo(f"deleted {stale.name} (outside the last {months} months)")
    counts: book_mod.Counts = {}
    games = 0
    for path in paths:
        month: book_mod.Counts = {}
        try:
            with book_mod.open_month(path) as pgn:
                kept = book_mod.tally(pgn, month, min_elo=min_elo, plies=plies)
        except (zstandard.ZstdError, OSError) as error:
            path.unlink(missing_ok=True)
            typer.echo(f"warning: {path.name} unreadable ({error}); deleted, it is downloaded again next run")
            continue
        games += kept
        for move, (score, n) in month.items():
            slot = counts.setdefault(move, [0, 0])
            slot[0] += score
            slot[1] += n
    rows = book_mod.entries(counts, min_games)
    if not rows:
        typer.echo("error: no book entries; the existing book is unchanged", err=True)
        raise typer.Exit(1)
    book_mod.write_book(book_mod.book_path(root / "bot"), rows)
    positions = len({key for key, _, _ in rows})
    typer.echo(f"games: {games}, positions: {positions}, entries: {len(rows)}; wrote bot/book/vektr.bin")


@app.command("install-net")
def install_net(run: str = typer.Argument(..., help="Run id whose network becomes the default.")) -> None:
    """Install a trained network into the engine, build it and check it against the reference."""
    from vektr_ops import training

    root = repo_root()
    store = the_store(root)
    try:
        net = training.install_net(store, root, run, check=engine_check)
    except KeyError as error:
        typer.echo(f"error: {error.args[0]}")
        raise typer.Exit(2)
    except training.NetCheckFailed as error:
        typer.echo(f"error: network {run} failed the check; the engine's network is unchanged\n{error}", err=True)
        raise typer.Exit(1)
    typer.echo(f"installed {net}")


@app.command()
def sync() -> None:
    """On the play machine: follow the manifest's champion and send game records to the store."""
    from vektr_ops import sync as sync_mod
    from vektr_ops.match import bot_here

    root = repo_root()
    store = the_store(root)
    try:
        typer.echo(sync_mod.sync(store, root, record_speed=bot_here()))
    except Exception as error:
        typer.echo(f"sync failed: {type(error).__name__}: {error}")
        refresh_page(root)
        raise typer.Exit(1)
    try:
        try:
            typer.echo(f"game records uploaded: {sync_mod.upload_games(store, root)}")
        except StoreUnavailable as error:
            typer.echo(f"game records not uploaded: {error}")
        try:
            from vektr_ops import experience

            typer.echo(f"lost games added: {experience.upload_experience(store, root)}")
        except Exception as error:  # a fault in this extra step never fails the sync
            typer.echo(f"lost games not added: {type(error).__name__}: {error}")
    finally:
        refresh_page(root)


@app.command("round")
def round_command(
    dry_run: bool = typer.Option(False, "--dry-run", help="Say what a step would do; write and start nothing."),
) -> None:
    """Advance the training round by one step, or start one when due. Run by a timer."""
    import fcntl

    env: dict = {}
    try:
        root = repo_root()
        env = load_env(root)
        store = the_store(root)
        if dry_run:  # reads only, so it takes no lock and works while a step runs
            found = rounds.load_rounds(store)
            current = rounds.newest_open(found)
            if current:
                typer.echo(f"round {current['id']}: {current['status']}")
                return
            reason = rounds.why_not(store, root, manifest.load(store), found, env, utc_now())
            typer.echo("would start a round" if reason is None else f"no round: {reason}")
            return
        lock_path = root / "state" / "round.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_path, "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                typer.echo("another round step is running")
                return
            typer.echo(rounds.step(store, root, env, utc_now()))
    except typer.Exit:
        raise
    except Exception as error:
        typer.echo(f"round failed: {type(error).__name__}: {burst_mod.redact(str(error), env)}")
        raise typer.Exit(1)


def refresh_page(root: Path) -> None:
    """Regenerate the page after a sync; a page problem never fails the sync."""
    try:
        write_page(root, root / "site")
    except Exception as error:  # the page is a convenience, the sync is not
        typer.echo(f"page not updated: {type(error).__name__}: {error}")


@app.command()
def play(
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the bridge config and exit."),
) -> None:
    """Build the engine and play on Lichess through the lichess-bot bridge."""
    root = repo_root()
    env = load_env(root)
    token = env.get("LICHESS_TOKEN", "")
    if not token:
        typer.echo("error: LICHESS_TOKEN is not set (put it in .env or the environment)")
        raise typer.Exit(2)

    directory = engine_dir(root)
    if directory == root / "engine" / "target" / "release":
        build_engine(root)

    template = yaml.safe_load((root / "bot" / "config.template.yml").read_text())
    available_mb = psutil.virtual_memory().available // 2**20
    threads = bot_threads(env)
    cores = gate_mod.machine()[0]
    if threads > cores:
        typer.echo(
            f"warning: VEKTR_BOT_THREADS={threads} is above this machine's {cores} cores; using {cores}"
        )
        threads = cores
    config = render(
        template,
        engine_dir=str(directory),
        engine_name="vektr",
        hash_mb=hash_mb(available_mb),
        threads=threads,
        bot_dir=root / "bot",
    )
    text = yaml.safe_dump(config, sort_keys=False)
    config_path = root / "bot" / "config.yml"
    config_path.write_text(text)
    config_path.chmod(0o600)

    if dry_run:
        typer.echo(text)
        return

    bridge = root / "bot" / "lichess-bot"
    python = bridge / ".venv" / "bin" / "python"
    if not python.exists():
        typer.echo(f"error: {python} is missing; run deploy/install-box.sh first")
        raise typer.Exit(1)
    os.chdir(bridge)
    os.execve(
        python,
        [str(python), "lichess-bot.py", "--config", "../config.yml"],
        {**env, "LICHESS_BOT_TOKEN": token},
    )


def selfplay_line(store: Store, champion) -> None:
    """The self-play progress line; left out when there is no champion or the store fails."""
    if champion is None:
        return
    net = champion.net or "none"
    try:
        try:
            after = shards_used(store)
        except StoreUnavailable:
            raise
        except Exception:  # a broken round file: show the plain count
            after = ""
        shards = len([p for p in selfplay.shards_for(store, net) if p > after])
        lost = sum(path.endswith(".fens") for path in store.list("data", "experience/"))
    except StoreUnavailable:
        return
    typer.echo(f"self-play: {shards} of {PER_NET} shards for network {net}, lost games: {lost}")


def round_lines(store: Store, env: dict) -> None:
    """The spend and round lines; left out when the store fails, one line when they cannot be built."""
    try:
        total = spend.month_total(store, spend.month_of(utc_now()))
        found = rounds.load_rounds(store)
        cap = spend.parse_cap(env.get("VEKTR_MONTHLY_CAP_USD"))
        lines = [
            f"spend this month: ${total:.2f} " + (f"of ${cap:.2f}" if cap else "(no cap set)"),
            f"round: {rounds.describe(found[-1])}" if found else "round: none yet",
        ]
    except StoreUnavailable:
        return
    except Exception as error:  # a broken file must not break `status`
        typer.echo(f"rounds: unavailable ({type(error).__name__})")
        return
    if env.get("VEKTR_AUTO_ROUNDS") != "1":
        lines.append("automatic rounds: off")
    elif cap is None:
        lines.append("automatic rounds: off (no monthly cap is set)")
    else:
        lines.append("automatic rounds: on")
    for line in lines:
        typer.echo(line)


def gate_lines(store: Store, m: manifest.Manifest) -> None:
    """One progress line per open test: games, Elo and the log-likelihood ratio against its bounds."""
    from vektr_ops.stats import bounds

    champion = m.champion_version()
    if champion is None:
        return
    reject_at, accept_at = bounds()
    for candidate in m.candidates():
        try:
            v = gate_mod.verdict(
                *gate_mod.pooled(store, gate_mod.test_id(champion.id, candidate.id)), gate_mod.bounds_of(candidate)
            )
        except StoreUnavailable:
            return
        except Exception as error:  # a broken batch file must not break `status`
            typer.echo(f"gate: {candidate.id} unavailable ({type(error).__name__})")
            continue
        elo = f"{v['elo']:+.1f} ±{v['margin']:.1f} Elo, " if v["games"] else ""
        marker = " no-regression" if candidate.bounds is not None else ""
        typer.echo(
            f"gate: {candidate.id}{marker} {v['games']} games, {elo}LLR {v['llr']:+.2f} "
            f"(accept at {accept_at:+.2f}, reject at {reject_at:+.2f})"
        )


def store_lines(root: Path) -> None:
    """Status lines that come from the store and from this machine's sync state."""
    from vektr_ops.sync import current_id

    store = None
    note = root / "state" / "sync-error"
    try:
        store = open_store(load_env(root))
        m = manifest.load(store)
    except StoreUnavailable as error:
        configured = "HF_TOKEN or VEKTR_STORE" not in str(error)
        typer.echo("store: unreachable" if configured else "store: not configured")
    else:
        champion = m.champion_version()
        overridden = f" (promoted over a rejected gate: {champion.override['reason']})" if champion and champion.override else ""
        typer.echo(f"champion: {champion.id if champion else 'none'}{overridden}")
        typer.echo(f"playing: {current_id(root) or 'working-tree build'}")
        if champion and champion.anchor and champion.anchor.get("elo") is not None:
            a = champion.anchor
            typer.echo(f"anchor rating: {a['elo']:.0f} ±{a['margin']:.0f}")
        else:
            typer.echo("anchor rating: not measured yet")
        gated = [v for v in m.versions if v.gate]
        if gated:
            last = gated[-1]
            typer.echo(f"last gate: {last.id} {last.gate.get('decision')} ({last.gate.get('games')} games)")
        else:
            typer.echo("last gate: none")
        open_tests = len(m.candidates())
        if open_tests:
            typer.echo(f"open tests: {open_tests}")
            gate_lines(store, m)
        selfplay_line(store, champion)
        round_lines(store, load_env(root))
    if note.is_file():
        typer.echo(f"sync error: {note.read_text().strip()}")


def read_token(env: dict) -> str | None:
    """The Lichess token for reading public data: the read-only one if set, else the bot's."""
    return env.get("LICHESS_READ_TOKEN") or env.get("LICHESS_TOKEN") or None


def write_page(root: Path, out: Path) -> Path:
    """Generate the status page into `out/index.html`."""
    from vektr_ops import page as page_mod

    try:
        store = open_store(load_env(root))
    except StoreUnavailable:
        store = None
    out.mkdir(parents=True, exist_ok=True)
    target = out / "index.html"
    temp = out / "index.html.part"
    temp.write_text(page_mod.render(page_mod.collect(store, root, token=read_token(load_env(root)))))
    temp.replace(target)
    return target


@app.command()
def page(
    out: Path = typer.Option(None, "--out", help="Directory to write; default is site/."),
) -> None:
    """Generate the static status page."""
    root = repo_root()
    typer.echo(write_page(root, out or root / "site"))


@app.command()
def opponents(
    groups: bool = typer.Option(
        False, "--groups", help="Total the results per engine family (opponent_groups.yaml) instead."
    ),
    members: bool = typer.Option(False, "--members", help="With --groups: list who is in each family."),
    max_games: int = typer.Option(0, "--max", help="Only the newest N games; 0 means all."),
    csv_out: Path = typer.Option(None, "--csv", help="Also write every opponent, with its family, to this CSV."),
    account: str = typer.Option(ACCOUNT, "--account", help="The Lichess account whose games to read."),
) -> None:
    """List past opponents with Vektr64's record and their Lichess bio, or totals per engine family."""
    import csv

    from vektr_ops import opponents as opp

    token = read_token(load_env(repo_root()))
    try:
        games = opp.fetch_games(account, token, max_games)
        records = opp.tally(games, account)
        found = opp.describe(records, opp.fetch_users(records, token))
    except (OSError, ValueError) as e:
        typer.echo(f"error: could not read from Lichess: {e}")
        raise typer.Exit(1)
    family = opp.load_groups(opp.GROUPS_FILE.read_text())
    played = sum(o.record.games for o in found)
    typer.echo(f"{played} games against {len(found)} opponents", err=True)

    if groups:
        typer.echo(opp.groups_table(opp.by_group(found, family), members))
    else:
        typer.echo(opp.opponents_table(found))
    if csv_out:
        with open(csv_out, "w", newline="") as f:
            csv.writer(f).writerows(opp.csv_rows(found, family))
        typer.echo(f"wrote {csv_out}", err=True)


@app.command("readme-stats")
def readme_stats(
    out: Path = typer.Option(
        ..., "--out", help="Directory to write rating.svg, next-round.svg and LEADERBOARD.md into."
    ),
) -> None:
    """Render the README rating chart, the next-training badge and the bot leaderboard."""
    from datetime import datetime, timezone

    from vektr_ops import page as page_mod
    from vektr_ops import readme

    today = datetime.now(timezone.utc).date().isoformat()
    env = load_env(repo_root())
    token = read_token(env)
    history: list[tuple[str, int]] = []
    try:
        for perf in page_mod.fetch_json(page_mod.LICHESS + "/rating-history", token):
            if perf.get("name", "").lower() == "blitz":
                history = [(f"{y:04d}-{m + 1:02d}-{d:02d}", r) for y, m, d, r in perf["points"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        history = []
    if len(history) < 2:
        typer.echo("error: could not read the rating history")
        raise typer.Exit(1)

    try:
        rows = readme.parse_board(readme.fetch_text(readme.BOARD_URL))
    except Exception:  # an unreachable or changed board only leaves the leaderboard out
        rows = []

    try:  # without the store the chart is still drawn, only without the training runs
        store = open_store(env)
        trainings = readme.training_dates(store)
    except StoreUnavailable as error:
        store, trainings = None, []
        typer.echo(f"no training runs on the chart: {error}")
    try:  # without the store the badge is not redrawn
        next_round = readme.next_round(store, datetime.now(timezone.utc)) if store is not None else None
    except Exception as error:  # a store that fails here, or a round file that does not parse
        next_round = None
        typer.echo(f"no next-training badge: {error}")

    out.mkdir(parents=True, exist_ok=True)
    mine = readme.find(rows, readme.ACCOUNT) if rows else None
    svg = readme.rating_svg(history, mine, len(rows), board_read=bool(rows), trainings=trainings)
    (out / "rating.svg").write_text(svg)
    typer.echo(f"wrote {out / 'rating.svg'}")
    badge = out / "next-round.svg"
    if next_round is not None:
        badge.write_text(readme.next_round_svg(next_round))
        typer.echo(f"wrote {badge}")
    elif badge.exists():
        typer.echo(f"kept {badge} (the store could not be read)")
    board = out / "LEADERBOARD.md"
    if rows:
        board.write_text(readme.leaderboard_md(rows, readme.ACCOUNT, today))
        typer.echo(f"wrote {board}")
    elif board.exists():
        typer.echo(f"kept {board} (the board could not be read)")
    else:
        board.write_text(readme.unavailable_md(today))
        typer.echo(f"wrote {board} (the board could not be read)")


def book_line(bot_dir: Path) -> str:
    """The opening book, the Syzygy files and the online tablebase, as the box has them now."""
    book = book_path(bot_dir)
    entries = f"{book.stat().st_size // 16} entries" if book.is_file() else "none"
    try:
        template = yaml.safe_load((bot_dir / "config.template.yml").read_text())
        online = bool(template["engine"]["online_moves"]["online_egtb"]["enabled"])
    except (OSError, yaml.YAMLError, KeyError, TypeError):
        online = False
    return (
        f"book: {entries}, syzygy: {syzygy_count(bot_dir)} of {SYZYGY_FILES} files, "
        f"online tablebase: {'on' if online else 'off'}"
    )


@app.command()
def status() -> None:
    """Show whether the service is running and how the account stands on Lichess."""
    try:
        active = subprocess.run(
            ["systemctl", "is-active", SERVICE], capture_output=True, text=True
        ).stdout.strip()
    except FileNotFoundError:
        active = "unknown (no systemctl)"
    typer.echo(f"service: {active or 'unknown'}")
    threads = min(bot_threads(load_env(repo_root())), gate_mod.machine()[0])  # as `play` does
    typer.echo(f"bot threads: {threads}, ponder {'on' if threads > 1 else 'off'}")
    typer.echo(book_line(repo_root() / "bot"))
    store_lines(repo_root())

    try:
        request = urllib.request.Request(
            f"https://lichess.org/api/user/{ACCOUNT}", headers={"Accept": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            user = json.load(response)
    except (OSError, ValueError):
        typer.echo("lichess: unreachable")
        return

    blitz = user.get("perfs", {}).get("blitz", {})
    rated = user.get("count", {}).get("rated", 0)
    typer.echo(f"title: {user.get('title', 'none')}")
    typer.echo(
        f"blitz: {blitz.get('rating', '?')} "
        f"(deviation {blitz.get('rd', '?')}, {blitz.get('games', 0)} games"
        f"{', provisional' if blitz.get('prov') else ''})"
    )
    typer.echo(f"rated games: {rated}")
    typer.echo(f"in a game now: {'yes' if user.get('playing') else 'no'}")


@app.command()
def regression(
    binary: Path = typer.Argument(..., exists=True, dir_okay=False),
    nodes: int = typer.Option(250_000, min=1),
    compare: Path | None = typer.Option(None, exists=True, dir_okay=False),
    stockfish: Path | None = typer.Option(None, exists=True, dir_okay=False),
    json_output: bool = typer.Option(False, "--json"),
    verify: bool = typer.Option(False, help="Repeat all Stockfish reference searches first."),
    development: bool = typer.Option(False, help="Run only the 30 development positions."),
):
    """Run the offline 50-position pilot. Compare with a saved --json report."""
    import chess.engine
    from vektr_ops import regression as pilot
    from vektr_ops.tools import STOCKFISH

    path = stockfish or repo_root() / "tools" / STOCKFISH.member
    try:
        if compare and json_output:
            raise ValueError("Use --compare or --json separately")
        cases = pilot.load_cases()
        if development:
            cases = [c for c in cases if c["split"] == "development"]
        baseline = json.loads(compare.read_text()) if compare else None
        with chess.engine.SimpleEngine.popen_uci(str(path.resolve()), timeout=120) as referee:
            if referee.id["name"] != "Stockfish 19":
                raise ValueError("The pilot needs Stockfish 19")
            pilot.configure(referee)
            if verify:
                for case in cases:
                    if pilot.reference(referee, case) != case["scores"]:
                        raise ValueError(f"Reference mismatch for {case['game']}")
            report = pilot.run(cases, binary, referee, nodes)
        lines = list(pilot.summary(cases, report, baseline))
        typer.echo(json.dumps(report, indent=2) if json_output else "\n".join(lines))
    except (OSError, ValueError, KeyError, chess.engine.EngineError, TimeoutError) as error:
        typer.echo(f"regression failed: {error}", err=True)
        raise typer.Exit(1) from error


@app.command()
def compensation(
    binary: Path | None = typer.Argument(None, exists=True, dir_okay=False),
    net: Path | None = typer.Option(None, exists=True, dir_okay=False),
    jobs: int = typer.Option(1, min=1, max=16),
    report: Path | None = typer.Option(None, exists=True, dir_okay=False),
    compare: Path | None = typer.Option(None, exists=True, dir_okay=False),
    verify: bool = typer.Option(False, help="Repeat the Stockfish 19 reference searches."),
    stockfish: Path | None = typer.Option(None, exists=True, dir_okay=False),
    json_output: bool = typer.Option(False, "--json"),
):
    """Show the saved compensation pilot, or measure a local diagnostic BINARY."""
    import chess.engine
    from vektr_ops import compensation as experiment
    from vektr_ops.tools import STOCKFISH

    try:
        if (report and binary) or (net and not binary) or (json_output and compare):
            raise ValueError("Use BINARY [--net FILE] or --report FILE, and --compare or --json")
        if stockfish and not verify:
            raise ValueError("--stockfish requires --verify")
        cases = experiment.load()
        if verify:
            path = stockfish or repo_root() / "tools" / STOCKFISH.member
            experiment.verify(cases, path, jobs)
        if binary:
            data = experiment.run(cases, binary, net, jobs)
        else:
            data = json.loads((report or experiment.DATA.parent / "champion.json").read_text())
        previous = json.loads(compare.read_text()) if compare else None
        lines = list(experiment.summary(cases, data, previous))
        typer.echo(json.dumps(data, indent=1) if json_output else "\n".join(lines))
    except (OSError, ValueError, KeyError, TypeError, chess.engine.EngineError,
            TimeoutError, subprocess.TimeoutExpired) as error:
        typer.echo(f"compensation failed: {error}", err=True)
        raise typer.Exit(1) from error


@app.command()
def endpoints(
    directory: Path | None = typer.Argument(None, help="Saved pilot directory or new build destination."),
    build: Path | None = typer.Option(None, exists=True, file_okay=False, help="Archive of PGN batches."),
    binary: Path | None = typer.Option(None, exists=True, dir_okay=False, help="Replay engine traces."),
    net: Path | None = typer.Option(None, exists=True, dir_okay=False),
    verify: bool = typer.Option(False, help="Repeat all Stockfish labels."),
    stockfish: Path | None = typer.Option(None, exists=True, dir_okay=False),
    jobs: int = typer.Option(1, min=1, max=16),
    batches: int = typer.Option(40, min=1),
):
    """Report Experiment A1. Optionally replay, verify or build a fresh 1,000-position pilot."""
    import chess.engine
    from vektr_ops import endpoints as study
    from vektr_ops.tools import STOCKFISH

    try:
        if bool(binary) != bool(net):
            raise ValueError("Supply --binary and --net together")
        if stockfish and not (build or verify):
            raise ValueError("--stockfish requires --build or --verify")
        engine = stockfish or repo_root() / "tools" / STOCKFISH.member
        if build:
            if not binary or not directory or directory.exists():
                raise ValueError("--build needs a new destination directory, --binary and --net")
            if not engine.is_file():
                raise ValueError(f"Missing Stockfish at {engine}")
            counts, options = study.extract(build, binary, net, jobs, batches)
            rows = study.select(options, engine, jobs)
            study.check_references(rows, engine, jobs, verify=False)
            paths = sorted(build.glob("*/games.pgn"), reverse=True)[:batches]
            study.save(directory, rows, counts, binary, net, engine, paths)
        else:
            directory = directory or study.DIRECTORY
            sample = directory / study.SAMPLE.name
            manifest = json.loads((directory / "manifest.json").read_text())
            if study.digest(sample) != manifest["sample_sha256"]:
                raise ValueError("Sample checksum mismatch")
            counts = manifest["screening"]
            rows = study.load(sample)
            if binary:
                if study.digest(net) != manifest["network_sha256"]:
                    raise ValueError("Network checksum mismatch")
                study.verify_traces(rows, binary, net)
        if verify:
            study.check_references(rows, engine, jobs, verify=True)
        typer.echo(f"Screened {counts['eligible']} eligible positions from {counts['games']} games")
        typer.echo("\n".join(study.summary(rows)))
    except (OSError, ValueError, KeyError, TypeError, chess.engine.EngineError,
            TimeoutError, subprocess.SubprocessError) as error:
        typer.echo(f"endpoints failed: {error}", err=True)
        raise typer.Exit(1) from error


@app.command()
def collection(
    directory: Path | None = typer.Argument(None, help="Intermediate dataset or resumable build directory."),
    inventory: Path | None = typer.Option(None, exists=True, file_okay=False, help="Count local PGN batches only."),
    build: Path | None = typer.Option(None, exists=True, file_okay=False, help="Collect from a PGN archive."),
    binary: Path | None = typer.Option(None, exists=True, dir_okay=False),
    net: Path | None = typer.Option(None, exists=True, dir_okay=False),
    stockfish: Path | None = typer.Option(None, exists=True, dir_okay=False),
    jobs: int = typer.Option(1, min=1, max=16),
):
    """Audit the 10,000 A1 training examples or build them offline."""
    import sqlite3
    import chess.engine
    from vektr_ops import collection as study
    from vektr_ops.tools import STOCKFISH

    try:
        if inventory:
            if directory or build or binary or net or stockfish:
                raise ValueError("Use --inventory alone")
            files = study.inventory(inventory)
            for status in ("available", "pilot", "duplicate"):
                games = [f["games"] for f in files.values() if f["status"] == status]
                typer.echo(f"{status}: {len(games)} batches, {sum(games)} game headers")
            return
        if bool(binary) != bool(net):
            raise ValueError("Supply --binary and --net together")
        if build:
            if not directory or not binary:
                raise ValueError("--build requires a destination, --binary and --net")
            engine = stockfish or repo_root() / "tools" / STOCKFISH.member
            rows = study.build(directory, build, binary, net, engine, jobs)
        else:
            if stockfish:
                raise ValueError("--stockfish requires --build")
            rows = study.load(directory or study.DIRECTORY)
            if binary:
                study.ep.verify_traces(rows, binary, net)
        typer.echo("\n".join(study.ep.summary(rows)))
        typer.echo(f"Verified at higher budgets: {sum('verification' in r for r in rows)}")
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, chess.engine.EngineError,
            TimeoutError, subprocess.SubprocessError) as error:
        typer.echo(f"collection failed: {error}", err=True)
        raise typer.Exit(1) from error


@app.command()
def corpus(
    directory: Path | None = typer.Argument(None, help="A1.4 dataset or resumable build directory."),
    build: Path | None = typer.Option(None, exists=True, file_okay=False, help="Collect from a PGN archive."),
    binary: Path | None = typer.Option(None, exists=True, dir_okay=False),
    net: Path | None = typer.Option(None, exists=True, dir_okay=False),
    stockfish: Path | None = typer.Option(None, exists=True, dir_okay=False),
    jobs: int = typer.Option(1, min=1, max=16),
):
    """Audit A1.4 training, validation and test data or build them offline."""
    import sqlite3
    import chess.engine
    from vektr_ops import corpus as study
    from vektr_ops.tools import STOCKFISH

    try:
        if bool(binary) != bool(net):
            raise ValueError("Supply --binary and --net together")
        if build:
            if not directory or not binary:
                raise ValueError("--build requires a destination, --binary and --net")
            engine = stockfish or repo_root() / "tools" / STOCKFISH.member
            chosen = study.build(directory, build, binary, net, engine, jobs)
        else:
            if stockfish:
                raise ValueError("--stockfish requires --build")
            chosen = study.load(directory or study.DIRECTORY, binary, net)
        for name, rows in chosen.items():
            typer.echo(f"{name}: {len(rows)} positions, {sum('verification' in r for r in rows)} deep checks")
        typer.echo("\n".join(study.ep.summary(chosen["train"])))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, chess.engine.EngineError,
            TimeoutError, subprocess.SubprocessError) as error:
        typer.echo(f"corpus failed: {error}", err=True)
        raise typer.Exit(1) from error
