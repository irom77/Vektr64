# A2.5 paired measurements

[Method and decision](assessment.md)

## Decisions before the offer

Each cell runs from champion to selective. Loss uses independently forced 2M scores. Δ is selective minus champion with a paired 95% bootstrap interval. Negative favors selective. Severe means loss above 150 cp. Counts of offers refer to the actual move, regardless of other equally good moves. The loss columns omit pairs with a mate score.

| Group | Nodes | Games / cp pairs | Mean loss | Δ loss | Severe | Offers | New severe games |
|---|---:|---:|---:|---|---:|---:|---|
| unsound | 50,000 | 24 / 24 | 46.3 → 40.6 | -5.7 [-24.0, +6.9] | 5 → 4 | 4 → 3 | — |
| unsound | 250,000 | 24 / 24 | 39.0 → 46.3 | +7.3 [-1.7, +22.2] | 2 → 3 | 1 → 2 | iapMXt4j |
| unsound | 1,000,000 | 24 / 24 | 33.3 → 27.3 | -6.0 [-29.1, +10.8] | 3 → 2 | 2 → 2 | — |
| unsound | 5,000,000 | 24 / 24 | 16.3 → 30.5 | +14.2 [-1.3, +40.4] | 1 → 3 | 1 → 2 | G6qAuILe, ngTq7rqG |
| played | 50,000 | 10 / 10 | 105.4 → 86.2 | -19.2 [-57.6, +0.0] | 5 → 4 | 4 → 3 | — |
| played | 250,000 | 10 / 10 | 81.1 → 97.5 | +16.4 [+0.0, +49.2] | 2 → 3 | 1 → 2 | iapMXt4j |
| played | 1,000,000 | 10 / 10 | 72.0 → 58.4 | -13.6 [-69.0, +28.2] | 3 → 2 | 2 → 2 | — |
| played | 5,000,000 | 10 / 10 | 31.9 → 65.9 | +34.0 [+0.0, +87.2] | 1 → 3 | 1 → 2 | G6qAuILe, ngTq7rqG |
| constructed | 50,000 | 14 / 14 | 4.1 → 8.1 | +3.9 [+0.0, +11.8] | 0 → 0 | 0 → 0 | — |
| constructed | 250,000 | 14 / 14 | 8.9 → 9.7 | +0.8 [-4.4, +6.6] | 0 → 0 | 0 → 0 | — |
| constructed | 1,000,000 | 14 / 14 | 5.7 → 5.1 | -0.6 [-1.7, +0.0] | 0 → 0 | 0 → 0 | — |
| constructed | 5,000,000 | 14 / 14 | 5.1 → 5.3 | +0.1 [-6.9, +7.3] | 0 → 0 | 0 → 0 | — |
| sound | 50,000 | 20 / 20 | 23.9 → 22.4 | -1.6 [-6.0, +2.3] | 1 → 1 | 9 → 10 | — |
| sound | 250,000 | 20 / 20 | 4.8 → 36.0 | +31.2 [+2.5, +82.8] | 0 → 1 | 13 → 9 | wm6UUcJJ |
| sound | 1,000,000 | 20 / 20 | 0.8 → 4.2 | +3.4 [-0.5, +8.9] | 0 → 0 | 15 → 14 | — |
| sound | 5,000,000 | 20 / 20 | 10.2 → 4.2 | -6.0 [-24.6, +5.2] | 1 → 0 | 16 → 15 | — |
| persistent | 50,000 | 6 / 6 | 102.8 → 173.0 | +70.2 [+0.0, +210.5] | 2 → 3 | — | 78hy7M9P |
| persistent | 250,000 | 6 / 6 | 191.7 → 139.8 | -51.8 [-155.5, +0.0] | 4 → 3 | — | — |
| persistent | 1,000,000 | 6 / 6 | 170.3 → 160.3 | -10.0 [-95.0, +64.0] | 3 → 3 | — | WuJmED1e |
| persistent | 5,000,000 | 6 / 6 | 170.3 → 119.3 | -51.0 [-123.3, +1.0] | 3 → 2 | — | — |
| extra | 250,000 | 48 / 46 | 30.7 → 21.3 | -9.4 [-29.8, +4.4] | 1 → 0 | 38 → 37 | — |
| extra | 1,000,000 | 48 / 46 | 19.8 → 23.6 | +3.9 [+0.0, +10.7] | 0 → 0 | 37 → 38 | — |
| stress | 250,000 | 11 / 11 | 5.2 → 5.5 | +0.4 [-5.7, +7.9] | 0 → 0 | 0 → 0 | — |
| stress | 1,000,000 | 11 / 11 | 2.6 → 24.8 | +22.2 [-2.2, +67.6] | 0 → 1 | 0 → 0 | g3KDGGwq |

## Evaluation against the frozen position reference

For offers this board follows acceptance. Signed differences use the side to move. Severe pessimism means more than 150 cp below the reference. New counts include only crossings into severe pessimism.

| Group | Nodes | Signed cp | MAE | Δ MAE | Severe pessimism | New |
|---|---:|---:|---:|---|---:|---:|
| unsound | 50,000 | +182.0 → +184.4 | 182.0 → 184.4 | +2.4 [-5.2, +10.7] | 0 → 0 | 0 |
| unsound | 250,000 | +167.9 → +168.8 | 169.2 → 170.1 | +0.9 [-8.5, +9.5] | 0 → 0 | 0 |
| unsound | 1,000,000 | +146.2 → +151.8 | 151.2 → 152.0 | +0.8 [-8.4, +10.3] | 0 → 0 | 0 |
| unsound | 5,000,000 | +123.1 → +124.1 | 127.0 → 133.0 | +6.0 [-3.7, +15.0] | 0 → 0 | 0 |
| played | 50,000 | +220.4 → +231.0 | 220.4 → 231.0 | +10.6 [-3.5, +25.7] | 0 → 0 | 0 |
| played | 250,000 | +204.6 → +201.6 | 204.6 → 201.6 | -3.0 [-19.0, +10.6] | 0 → 0 | 0 |
| played | 1,000,000 | +181.9 → +176.4 | 189.5 → 176.4 | -13.1 [-25.8, -2.2] | 0 → 0 | 0 |
| played | 5,000,000 | +145.7 → +140.4 | 145.7 → 140.4 | -5.3 [-22.2, +8.8] | 0 → 0 | 0 |
| constructed | 50,000 | +154.6 → +151.1 | 154.6 → 151.1 | -3.5 [-11.4, +4.0] | 0 → 0 | 0 |
| constructed | 250,000 | +141.7 → +145.4 | 143.9 → 147.6 | +3.7 [-6.6, +14.4] | 0 → 0 | 0 |
| constructed | 1,000,000 | +120.6 → +134.1 | 123.9 → 134.6 | +10.6 [+0.6, +23.2] | 0 → 0 | 0 |
| constructed | 5,000,000 | +106.9 → +112.4 | 113.6 → 127.7 | +14.1 [+5.4, +24.3] | 0 → 0 | 0 |
| sound | 50,000 | -0.4 → +9.2 | 40.2 → 40.5 | +0.3 [-14.1, +16.4] | 0 → 0 | 0 |
| sound | 250,000 | +5.2 → +8.2 | 34.8 → 29.2 | -5.5 [-13.4, +2.5] | 0 → 0 | 0 |
| sound | 1,000,000 | +6.0 → +3.8 | 28.6 → 25.6 | -3.0 [-8.8, +2.5] | 0 → 0 | 0 |
| sound | 5,000,000 | +7.2 → +1.6 | 20.1 → 21.8 | +1.6 [-3.8, +8.2] | 0 → 0 | 0 |
| attack | 50,000 | +16.1 → +17.8 | 47.2 → 50.9 | +3.7 [-1.7, +8.9] | 0 → 0 | 0 |
| attack | 250,000 | +20.6 → +16.9 | 43.8 → 40.4 | -3.4 [-13.8, +6.5] | 0 → 0 | 0 |
| attack | 1,000,000 | +13.0 → +11.8 | 31.3 → 34.6 | +3.3 [-19.8, +21.1] | 0 → 0 | 0 |
| attack | 5,000,000 | +3.1 → +10.7 | 21.0 → 28.5 | +7.5 [-1.7, +16.9] | 0 → 0 | 0 |
| material | 50,000 | -93.6 → -87.2 | 110.4 → 110.0 | -0.3 [-11.1, +10.3] | 4 → 4 | 0 |
| material | 250,000 | -74.2 → -77.5 | 92.5 → 94.2 | +1.6 [-10.2, +12.8] | 2 → 4 | 2 |
| material | 1,000,000 | -78.5 → -89.7 | 95.5 → 105.5 | +10.0 [+0.3, +21.1] | 2 → 3 | 1 |
| material | 5,000,000 | -83.9 → -86.2 | 94.9 → 98.7 | +3.8 [-3.0, +10.7] | 4 → 3 | 0 |
| balanced | 50,000 | +20.1 → +21.9 | 69.1 → 65.5 | -3.7 [-13.7, +5.3] | 0 → 0 | 0 |
| balanced | 250,000 | +20.9 → +21.8 | 65.8 → 69.5 | +3.7 [-4.9, +13.2] | 0 → 0 | 0 |
| balanced | 1,000,000 | +17.5 → +16.3 | 67.6 → 62.9 | -4.7 [-12.5, +1.5] | 0 → 0 | 0 |
| balanced | 5,000,000 | +0.7 → +1.1 | 46.8 → 46.9 | +0.1 [-4.1, +5.7] | 0 → 0 | 0 |
| persistent | 50,000 | -15.8 → -9.8 | 72.8 → 58.2 | -14.7 [-25.7, -5.0] | 0 → 0 | 0 |
| persistent | 250,000 | -33.8 → -28.8 | 69.2 → 66.8 | -2.3 [-17.2, +14.3] | 1 → 1 | 0 |
| persistent | 1,000,000 | -40.7 → -42.3 | 53.3 → 70.7 | +17.3 [+10.5, +21.5] | 1 → 1 | 0 |
| persistent | 5,000,000 | -44.3 → -47.2 | 71.3 → 80.2 | +8.8 [-6.2, +20.7] | 1 → 1 | 0 |

## Fixed-node search cost

All 144 roots at each budget, including 44 separate pre-offer decisions. Total and quiescence nodes include interrupted iterations.

| Budget | Total per arm | Quiescence % | Mean depth | Shallower / deeper | Median restorations |
|---:|---:|---:|---:|---:|---:|
| 50,000 | 7,372,800 | 49.63 → 50.94 | 9.39 → 8.82 | 80 / 5 | 666.5 |
| 250,000 | 36,274,176 | 47.23 → 48.18 | 12.35 → 11.53 | 89 / 8 | 1,854.5 |
| 1,000,000 | 144,211,968 | 45.26 → 46.00 | 15.39 → 14.51 | 94 / 12 | 3,878.0 |
| 5,000,000 | 720,175,104 | 43.26 → 43.65 | 19.56 → 18.50 | 103 / 8 | 8,321.0 |

## Fixed time

Two alternating passes per game, one thread, 100 ms hard limit. Each offer uses the decision board. Quiescence and total nodes include the interrupted iteration. Throughput uses the elapsed search time.

| Metric | Champion | Selective |
|---|---:|---:|
| Total nodes | 56,492,032.00 | 56,584,192.00 |
| Quiescence % | 46.43 | 47.55 |
| Nodes/s | 2,812,444.81 | 2,817,348.98 |
| Mean depth | 12.86 | 12.02 |
| Median depth | 12.00 | 11.00 |
| Mean ms | 100.43 | 100.42 |

Median paired throughput change +0.11%. Selective finished shallower in 132 of 200 pairs.

## Persistent failures and changed decisions

All six persistent cases at every budget and each changed pre-offer move. Moves use UCI. Scores are from the player making the decision. Nodes count through the last completed iteration. A dash in the loss column marks a mate comparison.

| Game | Group | Nodes | Offer | Root move | Engine cp | SF loss | Depth | Completed nodes |
|---|---|---:|---|---|---:|---:|---:|---:|
| 0eWhFDmd | persistent | 50,000 | — | h6h5 → h6h5 | -22 → -33 | 142 → 142 | 9 → 9 | 35,551 → 44,367 |
| 0eWhFDmd | persistent | 250,000 | — | h6h5 → h6h5 | -52 → -57 | 142 → 142 | 12 → 12 | 169,188 → 214,206 |
| 0eWhFDmd | persistent | 1,000,000 | — | h6h5 → h6h5 | -75 → -52 | 142 → 142 | 15 → 14 | 996,795 → 421,548 |
| 0eWhFDmd | persistent | 5,000,000 | — | h6h5 → a6a7 | -66 → -48 | 142 → 50 | 18 → 17 | 2,779,830 → 2,401,849 |
| 5AsVRPon | extra | 1,000,000 | e3e4 | e3e2 → e3e4 | -162 → -114 | 0 → 138 | 16 → 15 | 960,106 → 829,977 |
| 5D5cdFmS | sound | 50,000 | f4e2 | f4e2 → a7a8 | -24 → -50 | 0 → 23 | 11 → 9 | 48,003 → 46,089 |
| 6Z7aC8j6 | sound | 50,000 | d3e5 | f4e3 → d3e5 | 49 → 2 | 34 → 0 | 9 → 8 | 30,590 → 24,889 |
| 6Z7aC8j6 | sound | 250,000 | d3e5 | f4d2 → f4e3 | 0 → 49 | 20 → 34 | 12 → 9 | 249,607 → 113,953 |
| 6Z7aC8j6 | sound | 1,000,000 | d3e5 | f4e5 → d3e5 | -7 → -3 | 0 → 0 | 13 → 12 | 632,681 → 746,842 |
| 78hy7M9P | persistent | 50,000 | — | e4c3 → e4f2 | -128 → -90 | 0 → 421 | 8 → 8 | 26,161 → 40,897 |
| 78hy7M9P | persistent | 250,000 | — | e8c8 → e8c8 | -144 → -124 | 205 → 205 | 11 → 10 | 140,636 → 211,171 |
| 78hy7M9P | persistent | 1,000,000 | — | e8c8 → h7h6 | -125 → -144 | 205 → 208 | 14 → 13 | 608,851 → 961,148 |
| 78hy7M9P | persistent | 5,000,000 | — | e8c8 → h7h6 | -121 → -141 | 205 → 208 | 19 → 15 | 4,371,736 → 3,725,693 |
| 7TO7GGvE | sound | 50,000 | e2b5 | e2d1 → e2g4 | -19 → -23 | 39 → 30 | 9 → 8 | 48,219 → 47,935 |
| 7TO7GGvE | sound | 1,000,000 | e2b5 | e2d3 → e2b5 | -46 → -29 | 4 → 0 | 14 → 13 | 771,104 → 871,476 |
| 9JAzHxtd | sound | 1,000,000 | e5f3 | e5d7 → d4f3 | 0 → 0 | 0 → 0 | 16 → 17 | 920,911 → 843,165 |
| CA4Gb3lY | sound | 5,000,000 | g4f6 | g4h6 → g4f6 | -60 → 0 | 164 → 0 | 16 → 15 | 4,043,396 → 2,566,783 |
| Co9lEJy1 | extra | 250,000 | f4d6 | g2g3 → f4d6 | 108 → 256 | 0 → 70 | 10 → 9 | 178,998 → 104,486 |
| EKhq7AAT | persistent | 50,000 | — | h2h4 → h2h4 | 18 → 18 | 46 → 46 | 9 → 8 | 31,740 → 24,073 |
| EKhq7AAT | persistent | 250,000 | — | h2h4 → h2h4 | 31 → 37 | 46 → 46 | 12 → 11 | 247,131 → 240,046 |
| EKhq7AAT | persistent | 1,000,000 | — | h2h4 → h2h4 | -14 → 35 | 46 → 46 | 14 → 14 | 941,489 → 677,770 |
| EKhq7AAT | persistent | 5,000,000 | — | h2h4 → h2h4 | 40 → 54 | 46 → 46 | 18 → 16 | 4,470,450 → 3,089,686 |
| G6qAuILe | unsound | 1,000,000 | a5c4 | c6d5 → b7b5 | -76 → -89 | 230 → 0 | 13 → 12 | 604,943 → 348,451 |
| G6qAuILe | unsound | 5,000,000 | a5c4 | a8c8 → a7a6 | -92 → -80 | 106 → 180 | 17 → 15 | 3,678,785 → 3,311,434 |
| HzZKJyJM | unsound | 250,000 | g5f7 | f2f3 → a4a5 | 51 → 38 | 0 → 30 | 11 → 10 | 148,275 → 136,912 |
| HzZKJyJM | unsound | 5,000,000 | g5f7 | g1h1 → f2f3 | 71 → 62 | 32 → 0 | 18 → 16 | 3,227,074 → 3,496,543 |
| IlN7RdAL | persistent | 50,000 | — | g5h4 → g5h4 | 55 → 42 | 217 → 217 | 10 → 9 | 46,992 → 49,633 |
| IlN7RdAL | persistent | 250,000 | — | g5h4 → g5h4 | 7 → 42 | 217 → 217 | 12 → 9 | 247,733 → 49,633 |
| IlN7RdAL | persistent | 1,000,000 | — | g5h4 → g5e7 | 0 → -44 | 217 → 26 | 13 → 11 | 436,495 → 382,810 |
| IlN7RdAL | persistent | 5,000,000 | — | g5h4 → g5h6 | 0 → -50 | 217 → 0 | 19 → 16 | 4,643,633 → 3,591,659 |
| J6cZHFBL | extra | 250,000 | f3f7 | h1g1 → f3f7 | -45 → -60 | 460 → 100 | 10 → 9 | 177,434 → 222,671 |
| JTnica1c | stress | 250,000 | d4e6 | d4b5 → c1g5 | 39 → 32 | 0 → 0 | 11 → 11 | 197,464 → 220,372 |
| JTnica1c | stress | 1,000,000 | d4e6 | d4c6 → c1g5 | 35 → 36 | 0 → 0 | 13 → 13 | 630,317 → 487,719 |
| KRXskvuP | unsound | 50,000 | f3d4 | f3d4 → c3e4 | 12 → 67 | 199 → 7 | 9 → 7 | 48,821 → 24,309 |
| Ly9PwKls | unsound | 50,000 | b3f7 | a1d1 → h2h3 | 54 → 61 | 0 → 0 | 8 → 7 | 35,625 → 39,218 |
| MjDoR8E4 | persistent | 50,000 | — | h2h4 → h2h4 | 30 → 28 | 3 → 3 | 7 → 7 | 18,653 → 51,109 |
| MjDoR8E4 | persistent | 250,000 | — | f3d4 → f3e1 | 30 → 2 | 331 → 20 | 10 → 9 | 163,407 → 225,461 |
| MjDoR8E4 | persistent | 1,000,000 | — | f3d4 → f3d4 | 23 → 24 | 331 → 331 | 13 → 11 | 585,534 → 760,800 |
| MjDoR8E4 | persistent | 5,000,000 | — | f3d4 → f3d4 | 17 → 15 | 331 → 331 | 17 → 16 | 3,537,312 → 4,475,706 |
| NjtexrNm | extra | 250,000 | d4c6 | c2c4 → f1e1 | 632 → 615 | 4 → 0 | 11 → 11 | 203,678 → 141,196 |
| OGPi7VVE | extra | 250,000 | e5c4 | c3b2 → b4b5 | 26 → -12 | 21 → 32 | 13 → 11 | 207,124 → 141,094 |
| Oqb34e8D | extra | 1,000,000 | c2a3 | c3e5 → c2a3 | -529 → -531 | 2 → 4 | 14 → 14 | 681,024 → 845,496 |
| WuJmED1e | persistent | 50,000 | — | a5d5 → a5d5 | -176 → -152 | 209 → 209 | 8 → 8 | 47,294 → 42,261 |
| WuJmED1e | persistent | 250,000 | — | a5d5 → a5d5 | -203 → -201 | 209 → 209 | 10 → 11 | 218,195 → 248,502 |
| WuJmED1e | persistent | 1,000,000 | — | a5a6 → a5d5 | -181 → -201 | 81 → 209 | 13 → 12 | 770,238 → 310,116 |
| WuJmED1e | persistent | 5,000,000 | — | a5a6 → a5a6 | -264 → -241 | 81 → 81 | 15 → 15 | 4,871,550 → 4,228,638 |
| YInPkxxg | sound | 250,000 | d7e5 | d7e5 → d7f8 | 3 → -3 | 0 → 37 | 11 → 9 | 227,787 → 97,126 |
| aiobFrcf | sound | 250,000 | b3d4 | e2f1 → h2h4 | 40 → 34 | 2 → 0 | 11 → 10 | 219,692 → 133,159 |
| aiobFrcf | sound | 1,000,000 | b3d4 | e2f1 → h2h3 | 26 → 27 | 2 → 0 | 14 → 13 | 673,702 → 894,781 |
| bLGCWBGN | sound | 1,000,000 | b3d4 | b3d4 → f4h2 | 25 → 0 | 0 → 0 | 14 → 13 | 848,062 → 777,432 |
| bW9FMht4 | sound | 1,000,000 | g7e6 | g7e6 → g7f5 | 35 → -1 | 0 → 35 | 15 → 13 | 976,590 → 960,718 |
| bW9FMht4 | sound | 5,000,000 | g7e6 | g7e6 → g7f5 | 51 → -1 | 0 → 35 | 19 → 17 | 4,037,177 → 4,874,835 |
| fbW1zFsD | unsound | 250,000 | e1e6 | b2b4 → g1h2 | 34 → 37 | 0 → 2 | 12 → 10 | 223,932 → 143,463 |
| fbW1zFsD | unsound | 5,000,000 | e1e6 | e1d1 → b2b4 | 15 → 28 | 0 → 0 | 20 → 19 | 4,649,634 → 4,492,457 |
| fhdm6B2M | stress | 250,000 | f5g7 | f5h4 → f5d4 | 51 → 0 | 17 → 0 | 11 → 12 | 154,661 → 162,901 |
| fhdm6B2M | stress | 1,000,000 | f5g7 | f5h4 → c2d3 | 70 → 24 | 17 → 29 | 14 → 13 | 830,721 → 498,236 |
| g3KDGGwq | stress | 250,000 | e5f7 | e3f2 → e3f3 | -105 → -76 | 0 → 33 | 11 → 10 | 210,663 → 214,321 |
| g3KDGGwq | stress | 1,000,000 | e5f7 | e3d3 → c1d2 | -96 → -98 | 0 → 244 | 13 → 12 | 822,022 → 770,664 |
| iExdi8cB | sound | 250,000 | b2g7 | b2g7 → d2c4 | 23 → 44 | 0 → 38 | 12 → 11 | 249,144 → 165,261 |
| iExdi8cB | sound | 1,000,000 | b2g7 | b2g7 → d2c4 | 19 → 25 | 0 → 38 | 14 → 14 | 646,379 → 925,121 |
| iapMXt4j | unsound | 250,000 | c6e5 | d8e7 → c6e5 | -1 → 0 | 49 → 213 | 10 → 10 | 167,283 → 178,504 |
| nD1b8Mmh | extra | 250,000 | c6b5 | c6b5 → d2f2 | 653 → 615 | 0 → 38 | 13 → 12 | 224,844 → 176,490 |
| nD1b8Mmh | extra | 1,000,000 | c6b5 | c6b5 → d2f2 | 696 → 678 | 0 → 38 | 16 → 17 | 754,215 → 870,739 |
| ngTq7rqG | unsound | 5,000,000 | g4h3 | g4d7 → g4h3 | -148 → -77 | 0 → 266 | 17 → 15 | 4,259,622 → 1,852,564 |
| p5dXqueT | unsound | 50,000 | d2h6 | a4a5 → c3d5 | 71 → 84 | 0 → 55 | 8 → 7 | 35,015 → 27,087 |
| p5dXqueT | unsound | 1,000,000 | d2h6 | a4a5 → b2b3 | 87 → 76 | 0 → 0 | 13 → 12 | 719,736 → 743,230 |
| qdamKQJQ | extra | 250,000 | g4h2 | g4h2 → e4e3 | 260 → 256 | 0 → 57 | 12 → 11 | 249,871 → 139,962 |
| t0VKoFOv | sound | 50,000 | c6d5 | c6e8 → c6d5 | -95 → -69 | 11 → 0 | 10 → 9 | 34,931 → 48,391 |
| t0VKoFOv | sound | 5,000,000 | c6d5 | c6d5 → c6d7 | -97 → -58 | 0 → 10 | 19 → 19 | 4,148,233 → 4,406,938 |
| v34wenPI | unsound | 250,000 | c5e6 | g2g4 → f1e2 | 2 → -3 | 43 → 22 | 11 → 10 | 140,725 → 108,278 |
| v34wenPI | unsound | 1,000,000 | c5e6 | d2f2 → h4h5 | 18 → 19 | 0 → 0 | 13 → 12 | 945,826 → 702,927 |
| v34wenPI | unsound | 5,000,000 | c5e6 | d2f2 → h4h5 | 22 → 19 | 0 → 0 | 18 → 17 | 4,432,260 → 4,637,201 |
| wiRsAUt6 | extra | 250,000 | f3e5 | d2g5 → f3g5 | 77 → 3 | 134 → 19 | 11 → 10 | 232,048 → 216,724 |
| wm6UUcJJ | sound | 250,000 | d6h2 | d6h2 → f6e7 | -55 → -20 | 0 → 492 | 12 → 12 | 190,099 → 171,518 |
| xjh10CV6 | extra | 250,000 | d1d5 | d1d5 → e2g4 | -84 → -89 | 130 → 0 | 12 → 10 | 196,356 → 123,567 |
| y036vnTO | unsound | 1,000,000 | c4f7 | g5e4 → a1d1 | 31 → 38 | 0 → 94 | 13 → 12 | 880,072 → 599,047 |
| z0kqhmCq | unsound | 1,000,000 | b1g6 | h1g1 → d2f4 | 83 → 90 | 34 → 26 | 13 → 14 | 873,976 → 855,941 |
| z0kqhmCq | unsound | 5,000,000 | b1g6 | g2g4 → h1g1 | 119 → 71 | 0 → 34 | 16 → 16 | 3,909,441 → 4,204,146 |
| zcUoo4z8 | stress | 250,000 | d4e6 | a2a4 → c4e2 | 21 → 29 | 12 → 0 | 11 → 10 | 160,819 → 133,622 |
| zcUoo4z8 | stress | 1,000,000 | d4e6 | a2a4 → c4e2 | 25 → 34 | 12 → 0 | 13 → 12 | 954,314 → 577,622 |
| zqHmpoYG | sound | 250,000 | d3h7 | d3h7 → e5e3 | 0 → -83 | 0 → 45 | 12 → 11 | 215,217 → 222,059 |

## Changed moves in the 50 control positions

Every changed choice, with both moves forced at 2M nodes. Unchanged moves have zero paired difference. Mate comparisons are separate.

| Group | Game | Nodes | Move | Loss cp | New severe |
|---|---|---:|---|---:|---|
| material | 3sNZKvkQ | 50,000 | b8g8 → b8a8 | 0 → 0 | — |
| material | wAkJFWVz | 50,000 | h6g7 → b1b5 | 0 → 0 | — |
| material | wAkJFWVz | 250,000 | h6g7 → b1b5 | 0 → 0 | — |
| material | LtG7TYlF | 50,000 | c3e4 → c3b5 | 95 → 106 | — |
| material | LtG7TYlF | 250,000 | f8b4 → c3b5 | 0 → 106 | — |
| material | LtG7TYlF | 1,000,000 | c3b5 → f8b4 | 106 → 0 | — |
| balanced | s3g0XrJv | 50,000 | d8d1 → b6b5 | 0 → 33 | — |
| attack | EJgkic8p | 50,000 | f2e2 → f2e1 | 0 → 0 | — |
| attack | q1tsUvpn | 1,000,000 | d2e3 → b1d1 | 219 → 0 | — |
| material | 6rnpssJn | 50,000 | a3f8 → a3c1 | 0 → 0 | — |
| material | 6rnpssJn | 250,000 | a3c1 → a3e7 | 0 → 2 | — |
| material | wODXW7dZ | 50,000 | b5b3 → g2h1 | 0 → 6 | — |
| balanced | AyA3REJv | 50,000 | g2f2 → g2f3 | 0 → 0 | — |
| balanced | bX6JYZXJ | 250,000 | c8c5 → h7h5 | 0 → 3 | — |
| balanced | bX6JYZXJ | 1,000,000 | d6d5 → c8c5 | 0 → 0 | — |
| attack | PL3mPCVx | 50,000 | b7a8 → h3f5 | 48 → 16 | — |
| attack | PL3mPCVx | 1,000,000 | h3f5 → b7a8 | 16 → 48 | — |
| attack | PL3mPCVx | 5,000,000 | f8e8 → h3f5 | 16 → 16 | — |
| attack | EJNA8pm5 | 50,000 | d7c5 → c8b7 | 0 → 71 | — |
| material | KO99tAKh | 50,000 | g5f6 → h3g2 | 0 → 26 | — |
| material | LzNsGHwC | 50,000 | b8b4 → e6g6 | 84 → 141 | — |
| balanced | cTO8Y6hB | 250,000 | f1f3 → f4g6 | 0 → 0 | — |
| balanced | fCbeKp7Y | 50,000 | e8d8 → f7f5 | 0 → 14 | — |
| balanced | fCbeKp7Y | 5,000,000 | f7f5 → e8d8 | 14 → 0 | — |
| attack | U9aPNw64 | 250,000 | f8h7 → b7b6 | 0 → 21 | — |
| attack | mhkWGiGq | 50,000 | e3e1 → e3f2 | 11 → 0 | — |
| attack | mhkWGiGq | 250,000 | e3d2 → e3f2 | 22 → 0 | — |
| attack | mhkWGiGq | 1,000,000 | e3d2 → e3f4 | 22 → 21 | — |
| attack | mhkWGiGq | 5,000,000 | e3e1 → e3f4 | 11 → 21 | — |
| material | ei66kF85 | 5,000,000 | b8a7 → b8c7 | 0 → 0 | — |
| material | MzyZNk1r | 50,000 | d6a6 → f5h4 | 97 → 180 | yes |
| balanced | joAjF6ae | 50,000 | b7b6 → g8f7 | 0 → 4 | — |
| balanced | joAjF6ae | 250,000 | b7b6 → g7g5 | 0 → 0 | — |
| balanced | joAjF6ae | 1,000,000 | b7b6 → h7h5 | 0 → 0 | — |
| balanced | v2i7SWWt | 50,000 | c7d6 → d7c5 | 4 → 0 | — |
| balanced | v2i7SWWt | 250,000 | h7h6 → d7c5 | 0 → 0 | — |
| balanced | v2i7SWWt | 1,000,000 | h7h6 → d7c5 | 0 → 0 | — |
| attack | hy9lULgi | 5,000,000 | h3h5 → h3h6 | 0 → 0 | — |

## What the isolated replays established

Each row is one A2.3 verified path. Divergence is the first differing ply from the branch root, starting at one, champion / Stockfish. The defense can occur later. The gap favors the verified defense in the A2.2 forced comparison. Each intervention starts at the recorded visit, independently. Scores, moves and cumulative nodes compare the branch at matched depth. A local recovery means the reply beat the previous alpha. A root change is credited only at the original decision. Other changes cannot establish the mechanism.

| Game | Branch | Budget | Divergence | Defense / gap | Intervention | Root move | Engine cp | Δ nodes | Evidence |
|---|---|---:|---|---|---|---|---:|---:|---|
| 13qKMwHi | accepted | 50,000 | 5 c6c5/c6g6 | Be7 +436 | lmr 1→4 | c2g6 → c2g6 | -150 → -150 | +0 | still failed low |
| 13qKMwHi | accepted | 50,000 | 5 c6c5/c6g6 | Be7 +436 | rfp | c2g6 → c2g6 | -150 → -150 | +108 | still failed low |
| 13qKMwHi | decision | 50,000 | 1 d3g6/h5f4 | Qd7 +154 | lmr 3→5 | d3g6 → h5f4 | -56 → -83 | +19,499 | root changed |
| fbW1zFsD | offered | 250,000 | 1 a8a1/f7e6 | fxe6 +66 | — | a8a1 → a8a1 | 348 → 348 | +0 | full depth, unresolved |
| fbW1zFsD | offered | 1,000,000 | 1 a8a1/f7e6 | fxe6 +66 | — | a8a1 → a8a1 | 376 → 376 | +0 | full depth, unresolved |
| nqKDO1sG | accepted | 50,000 | 4 e8g8/f7e6 | fxe6 +311 | tt | d4d5 → d4d5 | 50 → 50 | +2 | still failed low |
| nqKDO1sG | accepted | 250,000 | 4 e8g8/f7e6 | fxe6 +311 | — | d4d5 → d4d5 | -35 → -35 | +0 | full depth, unresolved |
| nqKDO1sG | accepted | 1,000,000 | 4 e8g8/f7e6 | fxe6 +311 | — | d4d5 → d4d5 | -31 → -31 | +0 | full depth, unresolved |
| nqKDO1sG | offered | 50,000 | 5 e8g8/f7e6 | fxe6 +311 | tt | e6d5 → e6d5 | 41 → 41 | +4 | still failed low |
| nqKDO1sG | offered | 250,000 | 5 e8g8/f7e6 | fxe6 +311 | tt | e6d5 → e6d5 | 43 → 43 | +89 | still failed low |
| nqKDO1sG | offered | 1,000,000 | 7 d8b6/a7c7 | Rc7 +276 | lmr 8→10 | e6d5 → e6d5 | 98 → 98 | +0 | still failed low |
| nqKDO1sG | offered | 1,000,000 | 7 d8b6/a7c7 | Rc7 +276 | tt | e6d5 → e6d5 | 98 → 98 | +176 | still failed low |
| iapMXt4j | accepted | 50,000 | 2 h2h4/g5f3 | Nf3 +96 | tt | e8e5 → e8e5 | 1 → 1 | +2 | still failed low |
| iapMXt4j | accepted | 250,000 | 5 e5d5/e5e6 | e3 +244 | — | e8e5 → e8e5 | 35 → 35 | +0 | full depth, unresolved |
| iapMXt4j | accepted | 1,000,000 | 4 c2c1/c2b2 | Qb2 +74 | — | e8e5 → e8e5 | 65 → 65 | +0 | full depth, unresolved |
| iapMXt4j | accepted | 5,000,000 | 4 c2c1/c2b2 | Qb2 +74 | lmr 12→13 | e8e5 → e8e5 | 61 → 10 | -345,439 | still failed low |
| iapMXt4j | offered | 50,000 | 3 h2h4/g5f3 | Nf3 +96 | tt | f4e5 → f4e5 | -15 → -15 | +4,430 | still failed low |
| iapMXt4j | offered | 250,000 | 3 h2h4/g5f3 | Nf3 +96 | tt | f4e5 → f4e5 | -52 → -25 | +38,572 | local recovery |
| iapMXt4j | offered | 1,000,000 | 5 c2c1/c2b2 | Qb2 +74 | tt | f4e5 → f4e5 | -73 → -73 | +89 | still failed low |
| iapMXt4j | offered | 5,000,000 | 3 h2h4/g5f3 | Nf3 +96 | — | f4e5 → f4e5 | 0 → 0 | +0 | full depth, unresolved |
| iapMXt4j | decision | 5,000,000 | 1 c6e5/h7h6 | Nf3 +96 | lmr 11→13 | c6e5 → c6e5 | -16 → -16 | +0 | still failed low |
| iapMXt4j | decision | 5,000,000 | 1 c6e5/h7h6 | Nf3 +96 | tt | c6e5 → c6e5 | -16 → -16 | -78 | still failed low |
| ngTq7rqG | accepted | 50,000 | 2 a1e1/f1e1 | Rfe1 +317 | lmr 5→7 | f6d5 → f6d5 | -124 → -124 | +271 | still failed low |
| ngTq7rqG | accepted | 50,000 | 2 a1e1/f1e1 | Rfe1 +317 | tt | f6d5 → f6d5 | -124 → -124 | +2 | still failed low |
| ngTq7rqG | accepted | 250,000 | 2 a1e1/f1e1 | Rfe1 +317 | lmr 8→10 | f6d5 → f6d5 | -116 → -116 | +4,951 | still failed low |
| ngTq7rqG | offered | 50,000 | 9 d4f5/e4f3 | Qf3 +390 | lmr 1→2 | g2h3 → g2h3 | 71 → 71 | +5 | still failed low |
| ngTq7rqG | offered | 50,000 | 9 d4f5/e4f3 | Qf3 +390 | rfp | g2h3 → g2h3 | 71 → 71 | +3 | still failed low |
| EKhq7AAT | decision | 50,000 | 1 h2h4/e2b5 | Nxh4 +67 | tt | h2h4 → h2h4 | 18 → 18 | +44 | still failed low |
| EKhq7AAT | decision | 250,000 | 1 h2h4/e2b5 | Nxh4 +67 | — | h2h4 → h2h4 | 31 → 31 | +0 | full depth, unresolved |
| EKhq7AAT | decision | 1,000,000 | 1 h2h4/e2b5 | Nxh4 +67 | — | h2h4 → h2h4 | -14 → -14 | +0 | full depth, unresolved |
| EKhq7AAT | decision | 5,000,000 | 1 h2h4/e2b5 | g6 +226 | lmr 8→12 | h2h4 → h2h4 | 40 → 40 | +3,311 | still failed low |
| MjDoR8E4 | decision | 250,000 | 1 f3d4/f3d2 | e5 +375 | lmr 4→8 | f3d4 → f3d4 | 30 → 30 | +2,977 | still failed low |
| MjDoR8E4 | decision | 250,000 | 1 f3d4/f3d2 | e5 +375 | tt | f3d4 → f3d4 | 30 → 30 | +81 | still failed low |
| MjDoR8E4 | decision | 1,000,000 | 1 f3d4/f3d2 | e5 +375 | lmr 10→11 | f3d4 → f3d4 | 23 → 23 | +14,876 | still failed low |
| MjDoR8E4 | decision | 5,000,000 | 1 f3d4/f3d2 | e5 +375 | lmr 13→15 | f3d4 → f3d4 | 17 → 17 | +243,863 | still failed low |
| 78hy7M9P | decision | 250,000 | 1 e8c8/e4c3 | Bb4 +219 | lmr 6→9 | e8c8 → e8c8 | -144 → -144 | +41 | still failed low |
| 78hy7M9P | decision | 1,000,000 | 1 e8c8/e4c3 | Bb4 +226 | lmr 8→12 | e8c8 → e8c8 | -125 → -125 | +481 | still failed low |
| 78hy7M9P | decision | 5,000,000 | 1 e8c8/e4c3 | Bb4 +226 | lmr 13→17 | e8c8 → e8c8 | -121 → -121 | +1,066 | still failed low |
| 78hy7M9P | decision | 20,000,000 | 1 e8c8/e4c3 | Bb4 +215 | lmr 16→20 | e8c8 → e8c8 | -146 → -146 | -546,021 | still failed low |
| IlN7RdAL | decision | 50,000 | 1 g5h4/g5h6 | gxh4 +320 | — | g5h4 → g5h4 | 55 → 55 | +0 | full depth, unresolved |
| WuJmED1e | decision | 50,000 | 1 a5d5/e4e3 | Rd7 +193 | lmr 3→6 | a5d5 → a5d5 | -176 → -176 | +288 | still failed low |
| WuJmED1e | decision | 50,000 | 1 a5d5/e4e3 | Rd7 +193 | tt | a5d5 → a5d5 | -176 → -176 | +3 | still failed low |
| WuJmED1e | decision | 250,000 | 1 a5d5/e4e3 | Rd7 +193 | lmr 6→8 | a5d5 → a5d5 | -203 → -203 | +116 | still failed low |
| WuJmED1e | decision | 250,000 | 1 a5d5/e4e3 | Rd7 +193 | tt | a5d5 → a5d5 | -203 → -203 | +7 | still failed low |
| WuJmED1e | decision | 5,000,000 | 1 a5a6/e4e3 | Kd8 +379 | — | a5a6 → a5a6 | -264 → -264 | +0 | full depth, unresolved |
| 0eWhFDmd | decision | 50,000 | 1 h6h5/h7g7 | g4 +210 | lmr 4→7 | h6h5 → h6h5 | -22 → -22 | +101 | still failed low |
| 0eWhFDmd | decision | 250,000 | 1 h6h5/h7g7 | g4 +250 | — | h6h5 → h6h5 | -52 → -52 | +0 | full depth, unresolved |
| 0eWhFDmd | decision | 1,000,000 | 1 h6h5/h7g7 | g4 +210 | — | h6h5 → h6h5 | -75 → -75 | +0 | full depth, unresolved |
| 0eWhFDmd | decision | 5,000,000 | 1 h6h5/h7g7 | g4 +250 | tt | h6h5 → h6h5 | -66 → -66 | +73 | still failed low |
| 0eWhFDmd | decision | 20,000,000 | 1 a6a7/h7g7 | g4 +83 | — | a6a7 → a6a7 | -51 → -51 | +0 | full depth, unresolved |
| zejpEsD3 | accepted | 50,000 | 2 a4b6/g4h5 | Bxh5 +384 | tt | f7f5 → f7f5 | 128 → 128 | +1 | still failed low |
| zejpEsD3 | accepted | 250,000 | 4 f1h1/f3f4 | f4 +163 | lmr 5→7 | f7f5 → f7f5 | 105 → 86 | +16,967 | local recovery |
| zejpEsD3 | accepted | 250,000 | 4 f1h1/f3f4 | f4 +163 | tt | f7f5 → f7f5 | 105 → 105 | +2 | still failed low |
| zejpEsD3 | best_reply | 5,000,000 | 4 h1g1/h1e1 | e4 +65 | lmr 9→12 | a4b3 → a4b3 | -42 → -42 | +24,560 | still failed low |
| G6qAuILe | accepted | 250,000 | 10 e4g4/e4a4 | Qa4 +74 | lmr 4→5 | c6d5 → c6d5 | -91 → -91 | +0 | still failed low |
| G6qAuILe | accepted | 250,000 | 10 e4g4/e4a4 | Qa4 +74 | tt | c6d5 → c6d5 | -91 → -91 | +1 | still failed low |
| G6qAuILe | accepted | 5,000,000 | 10 e4b4/e4a4 | Qa4 +54 | tt | c6d5 → c6d5 | -123 → -123 | +28,753 | still failed low |
| G6qAuILe | offered | 1,000,000 | 3 c4b4/c4c2 | Qc2 +62 | lmr 8→12 | d3c4 → d3c4 | 137 → 137 | +0 | still failed low |
| G6qAuILe | offered | 1,000,000 | 3 c4b4/c4c2 | Qc2 +62 | tt | d3c4 → d3c4 | 137 → 137 | +32 | still failed low |
| KRXskvuP | accepted | 50,000 | 6 d7c5/d4c6 | Nc6 +88 | — | d1g4 → d1g4 | -72 → -72 | +0 | full depth, unresolved |
| KRXskvuP | accepted | 250,000 | 6 d4b5/d4c6 | Nc6 +222 | — | d1g4 → d1g4 | -31 → -31 | +0 | full depth, unresolved |
| KRXskvuP | decision | 50,000 | 1 f3d4/c3e2 | g6 +365 | lmr 2→5 | f3d4 → c3e4 | 12 → -43 | +1,278 | root changed |
| KRXskvuP | decision | 50,000 | 1 f3d4/c3e2 | g6 +365 | tt | f3d4 → f3d4 | 12 → 12 | -2 | still failed low |
| HB205nke | accepted | 250,000 | 1 d7d6/b4a5 | Qe4 +206 | — | d7d6 → d7d6 | -138 → -138 | +0 | full depth, unresolved |
| HB205nke | accepted | 1,000,000 | 1 d7d6/b4a5 | Qe4 +206 | lmr 10→12 | d7d6 → d7d6 | -162 → -162 | +28,072 | still failed low |
| HB205nke | accepted | 1,000,000 | 1 d7d6/b4a5 | Qe4 +206 | tt | d7d6 → d7d6 | -162 → -162 | +2,450 | still failed low |
| HB205nke | accepted | 5,000,000 | 1 d7d6/b4a5 | Qe4 +206 | — | d7d6 → d7d6 | -164 → -164 | +0 | full depth, unresolved |
| HB205nke | decision | 50,000 | 1 f7f5/e8g8 | d4 +94 | lmr 2→3 | f7f5 → f7f5 | -148 → -148 | +44 | still failed low |
| HB205nke | decision | 50,000 | 1 f7f5/e8g8 | d4 +94 | tt | f7f5 → f7f5 | -148 → -148 | +1 | still failed low |
| y036vnTO | accepted | 250,000 | 2 d6c5/f6f5 | Qf5 +131 | lmr 6→8 | d2c3 → d2c3 | -241 → -241 | +0 | still failed low |
| y036vnTO | accepted | 250,000 | 2 d6c5/f6f5 | Qf5 +131 | tt | d2c3 → d2c3 | -241 → -241 | +2 | still failed low |
| y036vnTO | accepted | 1,000,000 | 2 d6c5/f6f5 | Qf5 +131 | lmr 8→10 | d2c3 → d2c3 | -270 → -310 | +136,755 | local recovery |
| y036vnTO | accepted | 1,000,000 | 2 d6c5/f6f5 | Qf5 +131 | tt | d2c3 → d2c3 | -270 → -310 | +137,189 | local recovery |
| p5dXqueT | accepted | 50,000 | 1 c3d5/f3f4 | Nxd5 +132 | — | c3d5 → c3d5 | -189 → -189 | +0 | full depth, unresolved |
| p5dXqueT | accepted | 250,000 | 1 c3d5/f3f4 | Nxd5 +132 | — | c3d5 → c3d5 | -202 → -202 | +0 | full depth, unresolved |
| p5dXqueT | accepted | 1,000,000 | 1 c3d5/f3f4 | Nxd5 +132 | tt | c3d5 → c3d5 | -209 → -209 | +112 | still failed low |
| p5dXqueT | accepted | 5,000,000 | 1 c3d5/f3f4 | Nxd5 +132 | — | c3d5 → c3d5 | -184 → -184 | +0 | full depth, unresolved |
| IB9Uflnr | accepted | 5,000,000 | 1 c1d2/a2a3 | Qb6 +136 | lmr 11→15 | c1d2 → c1d2 | -237 → -237 | +753,572 | still failed low |
| mscRSBKF | accepted | 50,000 | 2 d6f8/d6f4 | Bf4 +104 | lmr 4→7 | e1e3 → e1e3 | -181 → -181 | +98 | still failed low |
| mscRSBKF | accepted | 50,000 | 2 d6f8/d6f4 | Bf4 +104 | tt | e1e3 → e1e3 | -181 → -181 | +2 | still failed low |
| mscRSBKF | accepted | 250,000 | 2 d6f8/d6f4 | Bf4 +104 | lmr 7→10 | e1e3 → e1e3 | -190 → -265 | +138,571 | local recovery |
| mscRSBKF | offered | 50,000 | 3 d6f8/d6f4 | Bf4 +104 | lmr 4→7 | g7h6 → g7h6 | 194 → 194 | +69 | still failed low |
| mscRSBKF | offered | 1,000,000 | 5 c7d6/g8g7 | Kg7 +77 | lmr 9→11 | g7h6 → g7h6 | 283 → 290 | +437,760 | local recovery |
| mscRSBKF | offered | 1,000,000 | 5 c7d6/g8g7 | Kg7 +77 | null | g7h6 → g7h6 | 283 → 283 | +32,143 | still failed low |
| mscRSBKF | offered | 1,000,000 | 5 c7d6/g8g7 | Kg7 +77 | iir | g7h6 → g7h6 | 283 → 283 | +48,094 | still failed low |
| ua63qkWw | accepted | 5,000,000 | 2 c6e7/f7f6 | Bb5 +112 | lmr 9→13 | f1e1 → f1e1 | -276 → -276 | +8,788 | still failed low |
| ua63qkWw | accepted | 5,000,000 | 2 c6e7/f7f6 | Bb5 +112 | tt | f1e1 → f1e1 | -276 → -276 | +515 | still failed low |
| z0kqhmCq | decision | 5,000,000 | 2 d7c5/f8h8 | Rh8 +151 | lmr 13→14 | g2g4 → g2g4 | 119 → 119 | +95,946 | still failed low |
| z0kqhmCq | decision | 5,000,000 | 2 d7c5/f8h8 | Rh8 +151 | tt | g2g4 → g2g4 | 119 → 119 | +312 | still failed low |
| v34wenPI | accepted | 250,000 | 1 f1e2/h4h5 | h5 +73 | lmr 6→8 | f1e2 → f1e2 | -435 → -435 | +175 | still failed low |
| v34wenPI | accepted | 5,000,000 | 1 f1e2/h4h5 | h5 +79 | lmr 11→14 | f1e2 → f1e2 | -409 → -409 | +11,409 | still failed low |
| sY6NlGL0 | accepted | 50,000 | 2 e8f8/d8c7 | Qc7 +135 | lmr 5→7 | e1g1 → e1g1 | -331 → -331 | +8,671 | still failed low |
| sY6NlGL0 | accepted | 250,000 | 2 e8f8/d8c7 | Qc7 +135 | lmr 8→10 | e1g1 → e1g1 | -354 → -354 | -1,128 | still failed low |
| sY6NlGL0 | accepted | 1,000,000 | 3 d1e1/d1d2 | c4 +116 | lmr 6→9 | e1g1 → e1g1 | -362 → -362 | -1,395 | still failed low |
| sY6NlGL0 | accepted | 1,000,000 | 3 d1e1/d1d2 | c4 +116 | tt | e1g1 → e1g1 | -362 → -362 | +352 | still failed low |
| sY6NlGL0 | offered | 50,000 | 3 e8f8/d8c7 | Qc7 +135 | lmr 5→8 | c8e6 → c8e6 | 332 → 332 | +17,563 | still failed low |
| sY6NlGL0 | offered | 50,000 | 3 e8f8/d8c7 | Qc7 +135 | tt | c8e6 → c8e6 | 332 → 332 | +99 | still failed low |
| sY6NlGL0 | offered | 250,000 | 3 e8f8/d8c7 | Qc7 +135 | lmr 6→10 | c8e6 → c8e6 | 354 → 354 | +2,170 | still failed low |
| sY6NlGL0 | offered | 250,000 | 3 e8f8/d8c7 | Qc7 +135 | tt | c8e6 → c8e6 | 354 → 354 | +61 | still failed low |
| kP416wEA | accepted | 50,000 | 1 h4h5/g1h2 | Qg4 +82 | lmr 4→7 | h4h5 → h4h5 | -419 → -419 | -74 | still failed low |
| kP416wEA | accepted | 50,000 | 1 h4h5/g1h2 | Qg4 +82 | iir | h4h5 → h4h5 | -419 → -419 | +4 | still failed low |
| kP416wEA | accepted | 250,000 | 1 h4h5/g1h2 | Qg4 +74 | lmr 6→10 | h4h5 → h4h5 | -385 → -385 | +394 | still failed low |
| kP416wEA | accepted | 250,000 | 1 h4h5/g1h2 | Qg4 +74 | null | h4h5 → h4h5 | -385 → -385 | +15 | still failed low |
| kP416wEA | accepted | 1,000,000 | 1 h4h5/g1h2 | Qg4 +82 | lmr 9→12 | h4h5 → h4h5 | -436 → -436 | +4 | still failed low |
| kP416wEA | accepted | 1,000,000 | 1 h4h5/g1h2 | Qg4 +82 | null | h4h5 → h4h5 | -436 → -436 | -2,725 | still failed low |
