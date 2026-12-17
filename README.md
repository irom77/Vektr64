# Vektr64

A chess engine written from scratch in Rust — alpha-beta search with an NNUE evaluation — that
plays rated games on Lichess as the BOT account [Vektr64](https://lichess.org/@/Vektr64), and is
meant to get measurably stronger over time on a minimal budget.

Vektr64 plays rated chess on Lichess from an Ubuntu box. On the same box, a background worker
has the engine play practice games against itself, some of them starting from positions where it
lost on Lichess, and uploads them to Hugging Face in batches called shards. Once 120 new shards
are ready, the box rents a GPU on RunPod for about three hours (around $1.60) to train a new
"brain" from that practice. The new brain then plays hundreds of games against the current one,
and only if it proves stronger does the bot switch to it, by itself. Each new champion also plays
800 games against weakened Stockfish at four fixed levels, as a measuring tape to track progress
over time. Then practice starts again with the new brain, and the whole cycle repeats about every
two days with no one touching it.

```mermaid
flowchart LR
    laptop["💻 Laptop<br/>write code, start runs by hand"]
    github[("GitHub<br/>source code")]
    box["🖥️ The box (home server)<br/>plays on Lichess · tests versions<br/>plays itself for training data"]
    hf[("🤗 Hugging Face<br/>training shards · networks<br/>match results · champion")]
    runpod["☁️ RunPod<br/>rented GPU trains<br/>a new network"]
    lichess["♟️ Lichess<br/>rated blitz games"]
    stockfish["Stockfish 19<br/>fixed-strength opponents"]

    laptop -- push --> github
    github -- code --> box
    github -- code --> runpod
    box <-- "moves" --> lichess
    box -- "self-play shards,<br/>game records" --> hf
    hf -- "shards" --> runpod
    runpod -- "new network" --> hf
    hf -- "candidate vs champion,<br/>new champion" --> box
    box -. "anchor games" .-> stockfish
    lichess -. "analysed positions<br/>(once, for the first shards)" .-> hf
```

[![When the next training round is expected](https://raw.githubusercontent.com/irom77/Vektr64/stats/next-round.svg)](docs/runbook.md#readme-chart-and-leaderboard)

[![Vektr64's blitz rating on Lichess](https://raw.githubusercontent.com/irom77/Vektr64/stats/rating.svg)](https://lichess.org/@/Vektr64)

Where it stands among bots: [bot leaderboard, top 10](https://github.com/irom77/Vektr64/blob/stats/LEADERBOARD.md) (updated daily).

How the loop works, in plain English: [docs/how-it-works.md](docs/how-it-works.md).

- **Design:** [docs/superpowers/specs/2026-11-27-vektr64-design.md](docs/superpowers/specs/2026-11-27-vektr64-design.md)
- **Stage 1 plan (the engine plays):** [docs/superpowers/plans/2026-11-27-stage1-engine-plays.md](docs/superpowers/plans/2026-11-27-stage1-engine-plays.md)
- **Stage 2 plan (measuring tools):** [docs/superpowers/plans/2026-11-27-stage2-measuring-tools.md](docs/superpowers/plans/2026-11-27-stage2-measuring-tools.md)
- **Stage 3 plan (the first network):** [docs/superpowers/plans/2026-11-28-stage3-first-network.md](docs/superpowers/plans/2026-11-28-stage3-first-network.md)
- **How it works (plain English):** [docs/how-it-works.md](docs/how-it-works.md)
- **Runbook:** [docs/runbook.md](docs/runbook.md)
- **Bench baselines:** [docs/bench.md](docs/bench.md)
- **The trainer compared with bullet (learning note):** [docs/trainer-vs-bullet.md](docs/trainer-vs-bullet.md)

## The engine

- **Search:** alpha-beta (negamax) with iterative deepening, principal variation search,
  aspiration windows, a transposition table, internal iterative reductions, reverse futility
  pruning, razoring, null-move pruning, singular extensions, futility pruning, late-move
  reductions, and a quiescence search over captures, queen promotions and check evasions.
  Captures that lose material by static exchange evaluation (SEE) are skipped in the quiescence
  search and tried after the quiet moves in the main search. Moves are otherwise ordered:
  transposition-table move, captures by most valuable victim / least valuable attacker, queen
  promotions, two killer moves per ply, then history and continuation-history tables (with a
  penalty for quiet moves that failed before a cutoff). Repetitions inside the search count as
  draws. Several threads can share one table, and the engine can ponder on the opponent's time
  (see [docs/how-it-works.md](docs/how-it-works.md#the-engine-itself)). Late-move pruning and
  ProbCut are written but switched off: neither passed its gate.
- **Evaluation (NNUE):** 768 inputs (piece type × colour × square) feed a 512-wide hidden layer
  for each side, the side to move's half first, with a squared clipped ReLU (SCReLU) and one
  output. The hidden layer is updated incrementally as moves are made, and the integer inference
  uses AVX2 when the CPU has it (the scalar path gives identical scores). The network is embedded
  in the binary at build time; the hidden width is read from `engine/nets/default.vknn`.
- **Training:** the first network learned from 30 million Stockfish-scored positions from the
  Lichess evaluation database; every network since is trained on the engine's own self-play
  games (75% search score, 25% game result) and only replaces the champion after winning a
  statistical match against it.
- **Time:** a share of the remaining clock plus half the increment per move, with a soft limit
  (no new iteration) and a hard limit (stop now).
- **Code:** search, evaluation, time management and the trainer are written for this project.
  Board representation and legal move generation come from the
  [cozy-chess](https://crates.io/crates/cozy-chess) crate, the engine's only dependency.

Search constants and technique switches live in `engine/params/search.txt`; see
[docs/how-it-works.md](docs/how-it-works.md#the-engine-itself) for a plain-English tour.

### How a move is chosen

The bridge ([lichess-bot](https://github.com/lichess-bot-devs/lichess-bot)) asks three sources
before the engine, in this order, and plays the first move it gets. The engine itself never
looks at the book or the tablebases; when it searches, the techniques below kick in at each
position of the tree, under the depth limits set in `engine/params/search.txt`.

```mermaid
flowchart TD
    ask(["Lichess: your move"])
    book{"Opening book<br/>first 10 moves, and the<br/>position is in the book?"}
    syz{"Local Syzygy tables<br/>5 pieces or fewer?"}
    online{"Lichess online tablebase<br/>7 pieces or fewer, and<br/>10 s or more on the clock?"}
    play(["Play the move"])

    ask --> book
    book -- yes --> play
    book -- no --> syz
    syz -- yes --> play
    syz -- no --> online
    online -- yes --> play
    online -- no --> id

    subgraph engine["Vektr64 search"]
        id["Iterative deepening: depth 1, 2, 3, … until the soft time limit<br/>from depth 4: aspiration window around the last score"]
        node["Every position in the tree<br/>repetition → draw · transposition table: stored score or best move<br/>in check → one ply deeper"]
        pre["Before trying moves, when not in check (NNUE eval)<br/>IIR: no table move, depth ≥ 4 → one ply shallower<br/>reverse futility: depth ≤ 7, eval far above beta → cut<br/>razoring: depth ≤ 3, eval far below alpha → quiescence check<br/>null move: depth ≥ 2, eval ≥ beta → pass, reduced search"]
        se["Singular extension: depth ≥ 8 and only the<br/>table move is good → it gets one ply more"]
        order["Move order: table move, winning and equal captures (SEE, MVV-LVA),<br/>queen promotions, killers, history + continuation history,<br/>losing captures last"]
        loop["For each move<br/>futility: depth ≤ 6, quiet move, eval far below alpha → skip<br/>LMR: depth ≥ 2, 4th move onward → reduced depth<br/>PVS: null window first, full window if it beats alpha"]
        cut["Beta cutoff: reward the move in the history tables,<br/>penalise quiet moves tried before it (history malus);<br/>store the result in the transposition table"]
        q["Depth 0: quiescence<br/>captures, queen promotions, check evasions;<br/>SEE-losing captures skipped"]

        id --> node --> pre --> se --> order --> loop --> cut
        loop -- "next position" --> node
        loop -- "depth runs out" --> q
    end

    id -- "best move of the last finished depth" --> play
```

The book is built from Lichess broadcast games by `vektr-ops book`; the Syzygy tables are
fetched by `deploy/fetch-syzygy.sh`. `vektr-ops play` switches either off when its files are
missing, and `vektr-ops status` shows what the box has.

## Layout

| Path | What |
|---|---|
| `engine/` | The engine (Rust). One binary, `vektr`: a UCI engine, plus `vektr bench` |
| `trainer/` | The network trainer (Python, PyTorch): data preparation, training, and the network file writer |
| `ops/` | `vektr-ops`, the Python CLI that runs and inspects the bot |
| `bot/` | The pinned [lichess-bot](https://github.com/lichess-bot-devs/lichess-bot) bridge and its settings |
| `deploy/` | systemd units, machine setup script, and `burst.sh` (what a rented training pod runs) |

## Running it

Set up a machine once (installs Rust and `uv` if missing, builds and tests the engine,
installs the service without starting it):

```bash
git clone --recurse-submodules https://github.com/irom77/Vektr64.git && cd Vektr64
./deploy/install-box.sh
```

Put the Lichess token (scope `bot:play`) in `.env`, which git ignores:

```bash
cp .env.example .env && chmod 600 .env   # then edit LICHESS_TOKEN=
```

Then:

```bash
uv run --project ops vektr-ops play --dry-run   # show the bridge settings for this machine
uv run --project ops vektr-ops play             # play in the foreground
sudo systemctl enable --now vektr64             # play as a service
uv run --project ops vektr-ops status           # service state, rating, deviation, game count
uv run --project ops vektr-ops opponents        # past opponents, record and bio; --groups per engine family
```

Measuring and changing the engine (needs `HF_TOKEN` in `.env`; see [docs/runbook.md](docs/runbook.md)):

```bash
uv run --project ops vektr-ops gate <git-ref>   # test a candidate against the champion
uv run --project ops vektr-ops anchors          # place the champion on the absolute scale
uv run --project ops vektr-ops rollback         # put the previous champion back
uv run --project ops vektr-ops reject <id>      # withdraw an open candidate
uv run --project ops vektr-ops page             # write the status page to site/
uv run --project ops vektr-ops sync             # play machine only: follow the champion
```

Training a network (needs `HF_TOKEN`, and `RUNPOD_API_KEY` for bursts, ideally with `HF_BURST_TOKEN`, a fine-grained token that is the only one sent to the pod; see the runbook):

```bash
uv run --project ops vektr-ops prep --positions 30000000     # prepare training shards in the data store
uv run --project ops vektr-ops train --run ID --minutes M    # train on this machine
uv run --project ops vektr-ops burst --minutes 45 --run ID   # train on a rented GPU that deletes itself
uv run --project ops vektr-ops burst --minutes 45 --cloud community   # cheaper, third-party hosts (default: secure)
uv run --project ops vektr-ops burst --list                  # pods this tool started
uv run --project ops vektr-ops burst --kill                  # delete them all
uv run --project ops vektr-ops burst --local --minutes M     # dry run of the burst script here, no RunPod
uv run --project ops vektr-ops install-net ID                # make a trained network the engine's default
```

Every command, what it can change and where it is explained:
[the runbook's command table](docs/runbook.md#all-commands).

Nothing is edited per machine. `vektr-ops play` builds the engine, sizes its hash table
from the memory available, and writes `bot/config.yml` from `bot/config.template.yml`.
The bridge runs from `bot/lichess-bot/.venv`, which the install script creates from the
bridge's `requirements.txt`.

## Tests

```bash
(cd engine && cargo test --release)
uv run --project trainer pytest trainer/tests
uv run --project ops pytest ops/tests
uv run --project ops pytest ops/tests -m slow   # the burst dry run (trains for a few seconds on CPU)
```

## License

The chess engine (`engine/`, including its network) is licensed under the GNU General Public
License, version 3: see `engine/LICENSE`. The rest of the project's own code is all rights
reserved, and the `bot/lichess-bot` submodule keeps its AGPL-3.0 licence. Details in `LICENSE`.
