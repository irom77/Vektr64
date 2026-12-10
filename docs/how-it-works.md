# How Vektr64 works

This page explains the diagram at the top of the [README](../README.md) in plain terms. For the
commands behind each step, see the [runbook](runbook.md); for the full design, the
[design document](superpowers/specs/2026-11-27-vektr64-design.md).

## The idea in one paragraph

Vektr64 is a chess program that plays rated games on Lichess around the clock. Behind the scenes
it improves itself in a loop: it plays games against itself to produce study material, a rented
graphics card trains a new "brain" (a neural network) on that material, and the new version must
then beat the current one in a long, fair match before it is allowed to play on Lichess. Every
step costs little or nothing, and the only paid step, the rented graphics card, has a monthly
spending cap.

## The engine itself

Vektr64 is a chess engine written from scratch in Rust — alpha-beta search with an NNUE
evaluation. It has two halves that work together on every move.

**The search looks ahead.** From the current position it tries its moves, the opponent's
replies, its answers to those, and so on, building a tree of possible futures. *Alpha-beta*
is the trick that keeps this tree small: as soon as one line is shown to be worse than an
option already found, the rest of that line is skipped, because a sensible opponent would never
allow it. The engine searches one move deeper at a time (*iterative deepening*) until its time
for the move is used up, so it always has an answer ready. Several well-known shortcuts make it
look further in the same time:

- *Move ordering:* the most promising moves are tried first (the best move from a previous
  search, then good captures, then moves that worked well elsewhere), which lets alpha-beta skip
  more.
- *Transposition table:* a memory of positions already searched, since the same position is
  often reached by different move orders.
- *Null move* and *late-move reductions:* lines that look hopeless or unlikely are searched less
  deeply first, and only searched properly if they turn out interesting.
- *Quiescence search:* at the end of a line the engine keeps following captures until the
  position is quiet, so it never stops counting in the middle of an exchange.

**The evaluation judges a position.** At the end of each line the engine needs a score: how good
is this position for the side to move? Vektr64 uses a small neural network for this, an *NNUE*
(“efficiently updatable neural network”). It sees where every piece stands (768 inputs: 6 piece
types × 2 colours × 64 squares), passes that through a layer of 512 numbers for each side and
combines them into one score. The trick in the name is that after a move only the few pieces that
moved change, so the engine updates those 512 numbers instead of recomputing everything, which
makes the network fast enough to call millions of times per move. The network file is built into
the engine, and replacing it with a better-trained one is how Vektr64 gets stronger (the loop
below).

**Threads and pondering.** The engine can search with several threads (the `Threads` option):
they all explore the same position and share one transposition table, so what one finds helps the
others, and the first thread's answer is the one played. It can also *ponder*: while the
opponent is thinking, it guesses their reply (the second move of its own best line) and searches
the position after it, without using its own clock. If the opponent plays that move (a
*ponder hit*) the clock starts at that moment with the work already done; if not, the search is
dropped and a new one starts. The number of threads the bot uses is `VEKTR_BOT_THREADS` in the box's `.env` (see the
runbook). The `bench` command and self-play stay single-threaded so their
results do not change.

**What is its own and what is borrowed.** The search, the network and its training, the time
management and all the tooling around them are written for this project. The rules of chess
themselves, the board and generating the legal moves, come from a small Rust library,
cozy-chess. Search settings, such as how much to reduce late moves, are in
`engine/params/search.txt`, and each technique can be switched off there for testing.
How the network trainer compares with bullet, the trainer many strong engines use, is explained in
[trainer-vs-bullet.md](trainer-vs-bullet.md).

## The places involved

| Place | What happens there |
|---|---|
| **The box** | A small always-on Ubuntu computer at home. It runs the bot on Lichess, plays test matches and self-play games in the background, and starts training rounds by itself. |
| **The laptop** | Where code is written and where the owner starts things by hand when needed. |
| **GitHub** | Holds the source code. Every version that is tested must be on GitHub, so every machine builds exactly the same engine. |
| **Hugging Face** | A free file store with two private repositories: `vektr64-data` for training material and game records, and `vektr64-nets` for trained networks, match results and the *manifest*, the one file that says which version is the champion. |
| **RunPod** | Rents a graphics card (GPU) by the hour. A pod is started for one training run and deletes itself when it is done. |
| **Lichess** | Where the bot plays rated blitz against other bots, which gives the public rating. |

## The loop, step by step

1. **The champion plays on Lichess.** The *champion* is the version the manifest names. Every ten
   minutes the box checks the manifest, builds the champion if it changed, makes sure it starts
   and is not noticeably slower, and switches to it before the next game.
2. **The box plays against itself.** When the box has no test match to play, it plays fast games
   of the champion against itself and saves the positions as *shards* (see below). Games the bot
   lost on Lichess are used as starting points, so it practises where it went wrong.
3. **A training round.** Once 120 new shards exist, the box rents a GPU on RunPod. The pod
   downloads the code from GitHub and the shards from Hugging Face, trains a new network for
   180 minutes, uploads it to Hugging Face and deletes itself.
4. **The gate.** The new network becomes a *candidate* and plays a long match against the
   champion (next section). Only a candidate that is clearly stronger becomes the new champion.
5. **Back to step 1.** The box picks up the new champion within ten minutes, and the self-play
   count starts again for the new network.

The owner can also run any step by hand from the laptop: train a network, try a change to the
search, or put the previous champion back.

## How a new version is tested

There are two kinds of test, and they answer different questions.

**The gate: "is the new version better than the current one?"** The candidate plays the
champion in batches of 100 games, at a fast time control (8 seconds per game plus 0.08 seconds
per move), from a set of varied opening positions so the games do not repeat. After each batch a
statistical test (SPRT) decides whether there is enough evidence yet. The match ends when the
candidate is shown to be better by about 5 rating points or more (*accept*), or shown not to be
(*reject*). A clear improvement is decided in a few hundred games; a close one can take tens of
thousands. The laptop and the box can play the same match at once, and their results are added
together. An accepted candidate becomes the champion automatically.

**The anchors: "how strong is it on a fixed scale?"** The gate only compares two versions of
Vektr64 with each other. To see progress over many versions, each new champion also plays 200
games against each of four fixed opponents: Stockfish 19, the strongest public chess engine,
deliberately limited to strength settings of 2100, 2400, 2700 and 3000. From the results, one
number, the *anchor rating*, is worked out that best explains them all. The scale is our own:
it is not the Lichess rating and not a human rating, but it moves only when Vektr64 gets
stronger or weaker, so it shows the trend. The history is in [bench.md](bench.md).

## What the shards are and how they are built

A *shard* is one file of chess positions for training. Each position is stored with two
answers the network learns from: a score saying how good the position is for the side to move,
and the final result of the game it came from (win, draw or loss). Training shows the network
millions of such positions until its own judgement matches those answers as closely as possible.

There are two kinds of shards in the `vektr64-data` repository on Hugging Face:

- **Lichess shards (made once).** Lichess publishes a free database of positions analysed by
  Stockfish. The `prep` command downloads it (about 4 GB, streamed), keeps quiet positions (no
  capture in progress, so the score is stable), turns each into the network's input format with
  its Stockfish score, and uploads the result in shards. These 30 million positions taught the
  first network the basics.
- **Self-play shards (made all the time).** The box plays the champion against itself at about
  5,000 searched positions per move. Each quiet position is saved with Vektr64's own score and,
  once the game ends, its result. One shard holds 500,000 positions (34 MB, about 4 MB compressed) and takes the
  box roughly 20 minutes at low priority, so it never disturbs the rated games. After 120 shards
  (60 million positions) for the current champion, the box stops and a training round can begin.

A training round uses both kinds: the Lichess shards keep the network grounded in Stockfish's
judgement, and the newest self-play shards teach it about the positions it actually reaches.
With the 30 Lichess shards and the newest 120 self-play shards, that makes 90 million positions.

### The files themselves

Both kinds hold the same four fields per position; only the container differs.

| Field | Type | Meaning |
|---|---|---|
| `features` | 32 × u16 | One number per piece on the board, `colour × 384 + piece × 64 + square` (colour 0 white, 1 black; piece 0–5 pawn, knight, bishop, rook, queen, king; square a1 = 0 … h8 = 63), always from White's side, in ascending order, padded with 768 ("no piece") up to 32 |
| `score` | i16 | The search's score in centipawns for the side to move, clipped to ±3000 |
| `stm` | u8 | Side to move: 0 white, 1 black |
| `result` | u8 | The game's result for the side to move: 0 loss, 1 draw, 2 win; 255 means unknown |

- **Lichess shards:** `bootstrap/lichess-eval-YYYYMMDD/shard-NNNNN.npz`, NumPy's compressed
  `.npz` with one array per field, 1,000,000 positions each. The date is when Lichess last updated the
  database. The score is Stockfish's; forced mates and positions whose best move is a capture are
  left out. The database has no game results, so `result` is always 255 and training uses the
  score alone for them.
- **Self-play shards:** `selfplay/<UTC time>-<network hash>-<host>-<random>.vkd.gz`, for example
  `selfplay/20261205T210711Z-c9ee099b76bb0f48-irom-SEi-80e8.vkd.gz`. The engine's `datagen` writes
  raw 68-byte records, little-endian, with no header (the four fields above, in that order), and
  the box gzips the file before uploading it. 500,000 records make 34,000,000 bytes, about 4 MB
  once compressed. The name sorts by time and says which network played the games, which is how the
  box counts "120 shards for the current champion".

How the self-play games are played (`engine/src/datagen.rs`): each game starts from the normal
position plus 8 or 9 random moves (an opening scored above ±600 at the first search is thrown
away), or, in 10% of games, from a position of a game the bot lost on Lichess plus 2 random moves
(the `experience/*.fens` files, one per lost game). Every move is searched to 5,000 nodes. A
position is saved only when it is quiet: not in check, the best move is not a capture or a
promotion, and the score is not a forced mate. A game ends at checkmate, a draw, 400 plies (a
draw), or when five searches in a row agree one side is ahead by 2000 or more (a win for that
side).

Reading one in Python: `np.frombuffer(gzip.open(path).read(), dtype=[("features", "<u2", (32,)),
("score", "<i2"), ("stm", "u1"), ("result", "u1")])`, or `read_records` in
`trainer/src/vektr_trainer/records.py`.

The same repository also holds the gate's games and results (`gate/`), the anchor matches
(`anchor/`), the bot's Lichess games (`games/`) and the lost-game positions (`experience/`).

## Money and safety

- Only training costs money. A 180-minute round costs about $1 to $1.50, and at most $2.00.
- The box never spends past the monthly cap set in its private settings file (currently $10).
- Every pod deletes itself when done or after a hard time limit, and the box deletes it as well if
  it overstays.
- Passwords and keys live only in a private settings file on each machine, never in the code.

## Where to look

- `vektr-ops status` on the box: the champion, its anchor rating, self-play progress, spending.
- The status page on the box (port 8064): the Lichess rating over time and every gate decision.
- The bot's Lichess profile: [lichess.org/@/Vektr64](https://lichess.org/@/Vektr64).
