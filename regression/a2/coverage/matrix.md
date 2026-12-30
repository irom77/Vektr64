# A2.6B replay matrix

Scores in centipawns for Black. The two result columns show the last completed iteration at 5M and the depth-16 result. Hits count distinct targets with completed move searches through depth 16. Reference rows count actual substitutions by distinct path. See the [methods](README.md) for group definitions.

## Initial matrix

| Group | Policy | First depth | Hits | 5M | Depth | Matched | Nodes at 16 | First continuation after 16.Nf3 |
|---|---|---:|---:|---|---:|---|---:|---|
| B0 | observe | 16 | 8/8 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,677,508 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B1 | restore | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,678,924 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B1 | cutoffs | 16 | 1/1 | 13...Nxe5 +7 | 16 | 13...Nxe5 +7 | 4,339,980 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| B1 | d2 | 16 | 1/1 | 13...Nxe5 +7 | 16 | 13...Nxe5 +7 | 4,343,250 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| B1 | d4 | 16 | 1/1 | 13...Nxe5 +7 | 16 | 13...Nxe5 +7 | 4,352,560 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| B1 | d6 | 16 | 1/1 | 13...Nxe5 +7 | 16 | 13...Nxe5 +7 | 4,348,574 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| B1 | wide | 16 | 1/1 | 13...Nxe5 +7 | 16 | 13...Nxe5 +7 | 4,339,980 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| B2 | restore | 16 | 1/1 | 13...Nxe5 +28 | 16 | 13...Nxe5 +28 | 4,959,329 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B2 | cutoffs | 16 | 1/1 | 13...Nxe5 -10 | 16 | 13...Nxe5 -10 | 4,532,378 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B2 | d2 | 16 | 1/1 | 13...Nxe5 -11 | 16 | 13...Nxe5 -11 | 4,862,589 | Bf5 17. Qb2 h5 18. Nd4 Bg4 |
| B2 | d4 | 16 | 1/1 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,036,178 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B2 | d6 | 16 | 1/1 | 13...Nxe5 +28 | 16 | 13...Nxe5 +28 | 4,770,070 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B2 | wide | 16 | 1/1 | 13...Nxe5 -10 | 16 | 13...Nxe5 -10 | 4,532,444 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B3 | restore | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,677,508 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B3 | cutoffs | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,657,003 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B3 | d2 | 16 | 1/1 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,229,534 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B3 | d4 | 16 | 1/1 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,021,995 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B3 | d6 | 16 | 1/1 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 6,902,415 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B3 | wide | 16 | 1/1 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,082,720 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B4 | restore | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,677,508 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B4 | cutoffs | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,677,511 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B4 | d2 | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,677,511 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B4 | d4 | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,677,560 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B4 | d6 | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,653,629 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B4 | wide | 16 | 1/1 | 13...Nxe5 -16 | 16 | 13...Nxe5 -16 | 4,677,511 | Bf5 17. Qb2 Re4 18. h5 Rd8 |
| B5 | restore | 16 | 2/2 | 13...Nxe5 +28 | 16 | 13...Nxe5 +28 | 4,959,329 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B5 | cutoffs | 16 | 2/2 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,077,353 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B5 | d2 | 16 | 2/2 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,075,737 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B5 | d4 | 16 | 2/2 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,009,364 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B5 | d6 | 16 | 2/2 | 13...Nxe5 +28 | 16 | 13...Nxe5 +28 | 4,777,933 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B5 | wide | 16 | 2/2 | 13...Nxe5 +0 | 15 | 13...Nxe5 -3 | 5,222,023 | Bf5 |
| B6 | restore | 16 | 3/4 | 13...Nxe5 +28 | 16 | 13...Nxe5 +28 | 4,959,329 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B6 | cutoffs | 16 | 4/4 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,077,747 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B6 | d2 | 16 | 3/4 | 13...Nxe5 +0 | 15 | 13...Nxe5 +28 | 5,316,884 | Bg4 17. h5 Rd5 18. hxg6 hxg6 |
| B6 | d4 | 16 | 4/4 | 13...Nxe5 +0 | 15 | 13...Nxe5 +18 | 7,212,718 | Bf5 17. Qb2 Rd8 18. Kf2 Re8 |
| B6 | d6 | 16 | 3/4 | 13...Nxe5 +0 | 15 | 13...Nxe5 -34 | 8,211,512 | Bg4 17. Nxe5 Qxe5 18. Kf2 Bf5 |
| B6 | wide | 16 | 4/4 | 13...Nxe5 +0 | 15 | 13...Nxe5 -3 | 5,222,522 | Bf5 |
| B7 | restore | 16 | 8/8 | 13...Nxe5 +0 | 15 | 13...Nxe5 +12 | 5,063,342 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| B7 | cutoffs | 16 | 8/8 | 13...Nxe5 +0 | 15 | 13...Nxe5 -4 | 5,926,466 | Bf5 17. Qb2 h5 18. Nd4 Bg4 |
| B7 | d2 | 16 | 6/8 | 13...Nxe5 +0 | 15 | 13...Nxe5 +0 | 5,929,706 | Bg4 17. c4 Bc7 18. O-O-O Re3 |
| B7 | d4 | 16 | 6/8 | 13...Nxe5 +0 | 15 | 13...Nxe5 -20 | 7,457,450 | Bf5 17. Qb2 Re8 18. Nd4 Bg4 |
| B7 | d6 | 16 | 5/8 | 13...Nxe5 +0 | 15 | 13...Nxe5 -13 | 5,370,298 | Bf5 17. Qb2 h5 18. O-O-O Re3 |
| B7 | wide | 16 | 8/8 | 13...Nxe5 +0 | 15 | 13...Nxe5 -42 | 7,175,891 | Bf5 17. Qb2 Re3 18. Nd4 Bd7 |
| B6 | d6 | 1 | 2/4 | 13...Nxe5 +17 | 16 | 13...Nxe5 +17 | 3,827,132 | Bf5 17. Qb2 Rd8 18. Nd4 Bg4 |
| B7 | d6 | 1 | 4/8 | 13...Nxe5 +18 | 15 | 13...Nxe5 -20 | 5,650,470 | Bf5 17. Qc1 Re4 18. Nd4 Re8 |
| B8 | reference | 16 | 3/8 | 13...Nxe5 +0 | 15 | 13...Nxe5 -4 | 5,868,747 | Bf5 17. Qb2 h5 18. Nd4 Bg4 |
| B8 | reference | 1 | 3/8 | 13...Qe7 -36 | 15 | 13...Nxe5 -34 | 5,595,439 | Bf5 17. Qb2 Rd8 18. Kf2 Bb6+ |

## Expanded matrix and prefix controls

| Group | Policy | First depth | Hits | 5M | Depth | Matched | Nodes at 16 | First continuation after 16.Nf3 |
|---|---|---:|---:|---|---:|---|---:|---|
| B7 | restore | 16 | 13/13 | 13...Nxe5 +0 | 15 | 13...Nxe5 -42 | 7,137,945 | Bf5 17. Qb2 Re3 18. Nd4 Bd7 |
| B7 | cutoffs | 16 | 13/13 | 13...Nxe5 +0 | 15 | 13...Nxe5 -42 | 7,351,117 | Bf5 17. Qb2 Re3 18. Nd4 Bd7 |
| B7 | d2 | 16 | 11/13 | 13...Nxe5 +0 | 15 | 13...Nxe5 +12 | 10,170,097 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| B7 | d4 | 16 | 11/13 | 13...Nxe5 +0 | 15 | 13...Qe7 -27 | 9,837,842 | — |
| B7 | d6 | 16 | 11/13 | 13...Nxe5 +0 | 15 | 13...h6 -41 | 16,866,100 | — |
| B7 | wide | 16 | 13/13 | 13...Nxe5 +0 | 15 | 13...Nxe5 +12 | 5,006,885 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| B8 | reference | 16 | 6/13 | 13...Nxe5 +0 | 15 | 13...Nxe5 -24 | 7,145,856 | Bf5 17. Qb2 Bg4 18. h5 Rc8 |
| B8 | reference | 1 | 6/13 | 13...Nxe5 -22 | 15 | 13...Nxe5 -22 | 5,080,813 | Bf5 17. Qb2 Rc8 18. Nd4 Bb6 |
| Nf3 | reference | 1 | 1/1 | 13...h6 -38 | 15 | 13...Nxe5 -37 | 6,226,014 | — |
| Nf3 | reference | 16 | 1/1 | 13...Nxe5 +0 | 15 | 13...Nxe5 -50 | 8,834,157 | — |
| reply | reference | 1 | 1/1 | 13...h6 -60 | 15 | 13...h6 -64 | 5,478,710 | — |
| reply | reference | 16 | 1/1 | 13...Nxe5 +0 | 15 | 13...h6 -24 | 5,709,477 | — |

## Smaller sets and timing controls

| Group | Policy | First depth | Hits | 5M | Depth | Matched | Nodes at 16 | First continuation after 16.Nf3 |
|---|---|---:|---:|---|---:|---|---:|---|
| new | d4 | 16 | 5/5 | 13...Nxe5 +0 | 15 | 13...Nxe5 -17 | 8,647,016 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| new | d6 | 16 | 5/5 | 13...Nxe5 +0 | 15 | 13...Nxe5 -10 | 11,667,024 | Bg4 17. Nxe5 Qxe5 18. Kf2 Rd8 |
| primary + new | d4 | 16 | 8/9 | 13...Nxe5 +0 | 15 | 13...Nxe5 -42 | 10,543,171 | Bf5 17. Qb2 Re3 18. Nd4 Bd7 |
| primary + new | d6 | 16 | 8/9 | 13...Nxe5 +0 | 15 | 13...Qe7 -27 | 11,905,583 | — |
| extra + new | d4 | 16 | 8/9 | 13...Nxe5 +0 | 15 | 13...Nxe5 -31 | 11,693,781 | Bf5 17. Qb2 Re4 18. Nd4 Rxh4 |
| extra + new | d6 | 16 | 7/9 | 13...Nxe5 +0 | 15 | 13...Nxe5 -3 | 10,380,634 | Bf5 17. Qb2 Re4 18. Nd4 Bg4 |
| all | d4 | 1 | 9/13 | 13...Nxe5 -28 | 14 | 13...Nxe5 -28 | 11,639,851 | — |
| all | d6 | 1 | 8/13 | 13...Nxe5 +37 | 13 | 13...Nxe5 -21 | 9,260,828 | — |
