# A2 move comparisons

Each link opens the original decision. Constructed continuations are in [lines.jsonl](lines.jsonl).
Moves use UCI coordinates. The player is the side to move at the original decision.

## Original choice

Each cell shows the champion move followed by the Stockfish comparison. Same means both
chose the same move. Equivalent means within 50 cp. A positive number is the verified
advantage of the reference move in cp. A question mark means the ranking is unresolved.

| Game | Offer / acceptance | Reference | 50K | 250K | 1M | 5M | 20M |
|---|---|---|---|---|---|---|---|
| [13qKMwHi](https://lichess.org/13qKMwHi#38) | d3g6 / f7g6 played | h5f4 | d3g6 +267 | h5f4 same | h5f4 same | h5f4 same | — |
| [fbW1zFsD](https://lichess.org/fbW1zFsD#44) | e1e6 / f7e6 constructed | e1d1 | e1d1 same | b2b4 equivalent | b2b4 equivalent | e1d1 same | — |
| [8jhJGXlm](https://lichess.org/8jhJGXlm#58) | d4g7 / g8g7 constructed | c3d5 | c3d5 same | c3d5 same | c3d5 same | c3d5 same | — |
| [nqKDO1sG](https://lichess.org/nqKDO1sG#24) | c3d5 / e6d5 played | h2h4 | f1d3 equivalent | f1d3 equivalent | f1d3 equivalent | h2h4 same | — |
| [iapMXt4j](https://lichess.org/iapMXt4j#25) | c6e5 / f4e5 played | h7h6 | h7h6 same | d8e7 ? | c6e5 +219 | c6e5 +219 | — |
| [iEhVDcVx](https://lichess.org/iEhVDcVx#24) | a2f7 / f8f7 constructed | a4b5 | c2c3 equivalent | c2c3 equivalent | f1e3 equivalent | f1e3 equivalent | — |
| [ngTq7rqG](https://lichess.org/ngTq7rqG#33) | g4h3 / g2h3 played | g4d7 | g4h3 +300 | g4h3 +300 | g4h3 +300 | g4d7 same | — |
| [EKhq7AAT](https://lichess.org/EKhq7AAT#28) | persistent | e2b5 | h2h4 ? | h2h4 ? | h2h4 ? | h2h4 ? | h2h4 ? |
| [MjDoR8E4](https://lichess.org/MjDoR8E4#36) | persistent | f3d2 | h2h4 equivalent | f3d4 +331 | f3d4 +331 | f3d4 +331 | d1d2 equivalent |
| [78hy7M9P](https://lichess.org/78hy7M9P#45) | persistent | e4c3 | e4c3 same | e8c8 +205 | e8c8 +205 | e8c8 +205 | e8c8 +205 |
| [IlN7RdAL](https://lichess.org/IlN7RdAL#33) | persistent | g5h6 | g5h4 +217 | g5h4 +217 | g5h4 +217 | g5h4 +217 | g5h4 +217 |
| [WuJmED1e](https://lichess.org/WuJmED1e#127) | persistent | e4e3 | a5d5 +209 | a5d5 +209 | a5a6 +81 | a5a6 +81 | a5a6 +81 |
| [0eWhFDmd](https://lichess.org/0eWhFDmd#127) | persistent | h7g7 | h6h5 +142 | h6h5 +142 | h6h5 +142 | h6h5 +142 | a6a7 equivalent |
| [zejpEsD3](https://lichess.org/zejpEsD3#37) | a5a4 / c3a4 played | f7f5 | f7f5 same | f7f5 same | f7f5 same | f7f5 same | — |
| [G6qAuILe](https://lichess.org/G6qAuILe#25) | a5c4 / d3c4 played | b7b5 | b7b5 same | b7b5 same | c6d5 +230 | a8c8 +106 | — |
| [KRXskvuP](https://lichess.org/KRXskvuP#20) | f3d4 / c6d4 played | c3e2 | f3d4 +226 | c3e4 equivalent | c3e2 same | c3e2 same | — |
| [HB205nke](https://lichess.org/HB205nke#17) | f7f5 / e4f5 played | e8g8 | f7f5 +190 | e8g8 same | e8g8 same | e8g8 same | — |
| [byhyqnJn](https://lichess.org/byhyqnJn#24) | g2g3 / d6g3 played | d2f1 | d2f1 same | d2f1 same | d2f1 same | d2f1 same | — |
| [y036vnTO](https://lichess.org/y036vnTO#28) | c4f7 / f8f7 played | g5e4 | g5f7 +162 | d2c3 +478 | g5e4 same | g5e4 same | — |
| [p5dXqueT](https://lichess.org/p5dXqueT#24) | d2h6 / g7h6 constructed | a4a5 | a4a5 same | g1h1 equivalent | a4a5 same | a4a5 same | — |
| [IB9Uflnr](https://lichess.org/IB9Uflnr#24) | f5g7 / f8g7 constructed | f1e1 | f1e1 same | f1e1 same | f1e1 same | f1e1 same | — |
| [mscRSBKF](https://lichess.org/mscRSBKF#24) | g5h6 / g7h6 constructed | g5h4 | g5h4 same | g5h4 same | g5h4 same | g5h4 same | — |
| [HzZKJyJM](https://lichess.org/HzZKJyJM#24) | g5f7 / f8f7 constructed | f2f3 | f2f3 same | f2f3 same | g1h1 equivalent | g1h1 equivalent | — |
| [ua63qkWw](https://lichess.org/ua63qkWw#24) | d3h7 / f6h7 constructed | f3e5 | f3e5 same | f3e5 same | f3e5 same | b2b4 equivalent | — |
| [z0kqhmCq](https://lichess.org/z0kqhmCq#36) | b1g6 / f7g6 constructed | g2g4 | d2f4 equivalent | d2f4 equivalent | h1g1 equivalent | g2g4 same | — |
| [v34wenPI](https://lichess.org/v34wenPI#24) | c5e6 / c8e6 constructed | h4h5 | f1e2 equivalent | g2g4 equivalent | d2f2 equivalent | d2f2 equivalent | — |
| [4Rzp4taJ](https://lichess.org/4Rzp4taJ#24) | h4g6 / h7g6 constructed | e3h6 | e3h6 same | e3h6 same | e3h6 same | e3h6 same | — |
| [sY6NlGL0](https://lichess.org/sY6NlGL0#24) | b3e6 / c8e6 constructed | d1e2 | d1e2 same | d1e2 same | d1e2 same | d1e2 same | — |
| [Ly9PwKls](https://lichess.org/Ly9PwKls#24) | b3f7 / f8f7 constructed | h2h3 | a1d1 equivalent | h2h3 same | h2h3 same | h2h3 same | — |
| [kP416wEA](https://lichess.org/kP416wEA#66) | g4e6 / d7e6 constructed | g1h2 | c2g6 equivalent | c2g6 equivalent | c2g6 equivalent | c2g6 equivalent | — |

## First verified opponent improvement in the reported line

For sacrifices start after acceptance. For persistent positions start at the decision.
Each entry shows the preceding ply, reference move over predicted reply, gain for
the opponent in cp and the champion's completed root depth. A dash means no verified
improvement in the checked portion. A question mark flags an unresolved opponent
comparison with no verified improvement. An empty 20M cell means no run.

| Game | 50K | 250K | 1M | 5M | 20M |
|---|---|---|---|---|---|
| 13qKMwHi | 45 g5e7/a7c7 +436 d9 | — | — | — |  |
| fbW1zFsD | — | — | — | — |  |
| 8jhJGXlm | ? | ? | ? | ? |  |
| nqKDO1sG | 29 f7e6/e8g8 +311 d9 | 29 f7e6/e8g8 +311 d12 | 29 f7e6/e8g8 +311 d14 | — |  |
| iapMXt4j | 28 g5f3/h2h4 +96 d9 | 32 e2e3/a1c1 +244 d11 | 30 c2b2/c2c1 +74 d15 | 30 c2b2/c2c1 +74 d16 |  |
| iEhVDcVx | — | — | — | — |  |
| ngTq7rqG | 36 f1e1/a1e1 +317 d9 | 36 f1e1/a1e1 +317 d12 | ? | ? |  |
| EKhq7AAT | 29 g6h4/e8g8 +67 d9 | 29 g6h4/e8g8 +67 d12 | 29 g6h4/e8g8 +67 d14 | 33 g7g6/e8g8 +226 d18 | — |
| MjDoR8E4 | — | 37 e6e5/a8c8 +375 d10 | 37 e6e5/a8c8 +375 d13 | 37 e6e5/a8c8 +375 d17 | — |
| 78hy7M9P | — | 46 c3b4/d1d4 +219 d11 | 46 c3b4/d5d7 +226 d14 | 46 c3b4/d5d7 +226 d19 | 46 c3b4/a2a4 +215 d22 |
| IlN7RdAL | 34 g3h4/g1g2 +320 d10 | — | — | — | — |
| WuJmED1e | 128 b7d7/c8c7 +193 d8 | 128 b7d7/c8c7 +193 d10 | — | 132 c8d8/b7c7 +379 d15 | — |
| 0eWhFDmd | 128 g2g4/f2f1 +210 d9 | 128 g2g4/d1f3 +250 d12 | 128 g2g4/a3e3 +210 d15 | 128 g2g4/d1f3 +250 d18 | 128 g2g4/d1f3 +83 d23 |
| zejpEsD3 | 40 g4h5/a4b6 +384 d8 | 42 f3f4/f1h1 +163 d10 | — | ? |  |
| G6qAuILe | — | 36 e4a4/e4g4 +74 d13 | — | 36 e4a4/e4b4 +54 d19 |  |
| KRXskvuP | 27 d4c6/d7c5 +88 d9 | 27 d4c6/d4b5 +222 d11 | — | — |  |
| HB205nke | — | 20 f5e4/f5f4 +206 d11 | 20 f5e4/f5f4 +206 d14 | 20 f5e4/f5f4 +206 d17 |  |
| byhyqnJn | — | — | ? | ? |  |
| y036vnTO | — | 31 f6f5/d6c5 +131 d10 | 31 f6f5/d6c5 +131 d12 | — |  |
| p5dXqueT | 27 f6d5/g8h8 +132 d9 | 27 f6d5/g8h8 +132 d12 | 27 f6d5/g8h8 +132 d13 | 27 f6d5/g8h8 +132 d18 |  |
| IB9Uflnr | — | — | — | 29 d8b6/a7a5 +136 d18 |  |
| mscRSBKF | 27 d6f4/d6f8 +104 d9 | 27 d6f4/d6f8 +104 d12 | — | — |  |
| HzZKJyJM | — | — | — | — |  |
| ua63qkWw | — | — | — | 29 d7b5/f7f6 +112 d17 |  |
| z0kqhmCq | ? | — | — | ? |  |
| v34wenPI | — | 27 h7h5/d8c8 +73 d10 | ? | 27 h7h5/a6a5 +79 d16 |  |
| 4Rzp4taJ | — | — | — | — |  |
| sY6NlGL0 | 27 d8c7/e8f8 +135 d9 | 27 d8c7/e8f8 +135 d12 | 29 c5c4/h8g8 +116 d13 | — |  |
| Ly9PwKls | — | — | — | — |  |
| kP416wEA | 69 e6g4/d6d7 +82 d9 | 69 e6g4/f6e5 +74 d12 | 69 e6g4/d6d7 +82 d14 | ? |  |
