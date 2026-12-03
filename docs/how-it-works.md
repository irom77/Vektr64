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
  once the game ends, its result. One shard holds 500,000 positions (about 34 MB) and takes the
  box roughly 20 minutes at low priority, so it never disturbs the rated games. After 120 shards
  (60 million positions) for the current champion, the box stops and a training round can begin.

A training round uses both kinds: the Lichess shards keep the network grounded in Stockfish's
judgement, and the newest self-play shards teach it about the positions it actually reaches.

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
