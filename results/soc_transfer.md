## 1. Measured S(n) per host (us, median of 3 sessions)

| n | AMD64 json / bin / grid | N2 json / bin / grid | A78AE json / bin / grid | A78AE/AMD64 json |
|---|---|---|---|---|
| 1 | 14.8 / 9.5 / 4.8 | 12.5 / 8.7 / 4.5 | 28.2 / 18.5 / 6.7 | 1.91x |
| 4 | 30.3 / 13.9 / 11.9 | 25.0 / 12.4 / 11.0 | 48.6 / 27.1 / 16.7 | 1.60x |
| 8 | 52.7 / 19.8 / 22.3 | 43.4 / 18.0 / 21.0 | 76.6 / 37.1 / 31.6 | 1.45x |
| 16 | 97.7 / 34.0 / 42.3 | 80.3 / 30.9 / 39.7 | 134.0 / 58.6 / 61.9 | 1.37x |
| 32 | 208.9 / 81.1 / 88.9 | 179.1 / 76.4 / 83.3 | 300.5 / 145.8 / 132.6 | 1.44x |
| 64 | 483.2 / 230.1 / 197.9 | 542.6 / 325.8 / 182.3 | 803.6 / 517.1 / 291.6 | 1.66x |
| 128 | 1324.2 / 800.4 / 478.3 | 1816.9 / 1387.3 / 434.4 | 2669.8 / 2069.5 / 707.2 | 2.02x |
| 300 | 6740.8 / 5538.9 / 1572.8 | 9301.0 / 8321.2 / 1411.9 | 14015.7 / 12603.1 / 2293.3 | 2.08x |

- json_greedy A78AE/AMD64 ratio: 1.37x to 2.08x
- bin_greedy  A78AE/AMD64 ratio: 1.72x to 2.59x
- bin_grid    A78AE/AMD64 ratio: 1.40x to 1.49x

## 2. Table 4.2 re-derived: receiver object-count threshold (objects per camera, 30 Hz, C=1)

| cameras | implementation | AMD64 | N2 | A78AE | A78AE / AMD64 |
|---|---|---|---|---|---|
| 5 | json | 297.6 | 239.5 | 188.6 | 0.63x |
| 5 | bin | >300 | 259.0 | 203.1 | n/a |
| 5 | grid | >300 | >300 | >300 | n/a |
| 6 | json | 262.4 | 213.9 | 171.7 | 0.65x |
| 6 | bin | >300 | 231.4 | 184.9 | n/a |
| 6 | grid | >300 | >300 | >300 | n/a |
| 8 | json | 218.3 | 182.0 | 150.7 | 0.69x |
| 8 | bin | 250.2 | 196.9 | 162.2 | 0.65x |
| 8 | grid | >300 | >300 | >300 | n/a |
| 12 | json | 174.2 | 150.1 | 129.6 | 0.74x |
| 12 | bin | 199.8 | 162.5 | 139.6 | 0.70x |
| 12 | grid | >300 | >300 | >300 | n/a |

## 3. Joint receiver load at the observed workload (34,149 keyframes x 6 cameras, 30 Hz, C=1)

| implementation | AMD64 mean [95% CI] | N2 mean | A78AE mean [95% CI] | AMD64 p99 / max | A78AE p99 / max |
|---|---|---|---|---|---|
| json | 0.7715% [0.7439, 0.7980] | 0.6452% | 1.1499% [1.1100, 1.1867] | 2.307% / 3.703% | 3.392% / 5.659% |
| bin | 0.3141% [0.3033, 0.3247] | 0.2905% | 0.5825% [0.5642, 0.6004] | 0.917% / 1.565% | 1.759% / 3.355% |
| grid | 0.3231% [0.3109, 0.3352] | 0.3025% | 0.4695% [0.4505, 0.4878] | 0.973% / 1.551% | 1.433% / 2.295% |

## 4. Synthetic envelope: average receiver load (C=1) and verdict per host

| workload | cameras x objects @ Hz | AMD64 | N2 | A78AE | verdict flips? |
|---|---|---|---|---|---|
| W2 | 5 x 100 @ 30 | 14.3% | 18.9% | 27.8% | no |
| W2 | 5 x 100 @ 30 | 8.3% | 13.8% | 20.9% | no |
| W2 | 5 x 100 @ 30 | 5.3% | 4.9% | 7.9% | no |
| W3 | 8 x 200 @ 30 | 86.2% | 118.8% | 178.1% | YES |
| W3 | 8 x 200 @ 30 | 66.8% | 103.0% | 155.5% | YES |
| W3 | 8 x 200 @ 30 | 22.5% | 20.2% | 32.9% | no |
| W4 | 12 x 300 @ 30 | 242.7% | 334.8% | 504.6% | no |
| W4 | 12 x 300 @ 30 | 199.4% | 299.6% | 453.7% | no |
| W4 | 12 x 300 @ 30 | 56.6% | 50.8% | 82.6% | no |

- cells whose over/under-capacity verdict differs between hosts: 2 -> ['W3|json_greedy', 'W3|bin_greedy']

## 5. Implementation spread (most / least expensive at the same n) and its envelope

| n | AMD64 | N2 | A78AE |
|---|---|---|---|
| 1 | 3.08x | 2.79x | 4.20x |
| 4 | 2.55x | 2.27x | 2.92x |
| 8 | 2.66x | 2.41x | 2.42x |
| 16 | 2.87x | 2.59x | 2.29x |
| 32 | 2.58x | 2.34x | 2.27x |
| 64 | 2.44x | 2.98x | 2.76x |
| 128 | 2.77x | 4.18x | 3.78x |
| 300 | 4.29x | 6.59x | 6.11x |

- AMD64  envelope 2.44x to 4.29x
- N2     envelope 2.27x to 6.59x
- A78AE  envelope 2.27x to 6.11x

### Rank-order preservation against AMD64

- n=  1: cheapest = bin_grid / bin_grid / bin_grid   json most expensive on all hosts: True
- n=  4: cheapest = bin_grid / bin_grid / bin_grid   json most expensive on all hosts: True
- n=  8: cheapest = bin_greedy / bin_greedy / bin_grid   json most expensive on all hosts: True
- n= 16: cheapest = bin_greedy / bin_greedy / bin_greedy   json most expensive on all hosts: True
- n= 32: cheapest = bin_greedy / bin_greedy / bin_grid   json most expensive on all hosts: True
- n= 64: cheapest = bin_grid / bin_grid / bin_grid   json most expensive on all hosts: True
- n=128: cheapest = bin_grid / bin_grid / bin_grid   json most expensive on all hosts: True
- n=300: cheapest = bin_grid / bin_grid / bin_grid   json most expensive on all hosts: True

## 6. Record-length crossover (12 cameras, 30 Hz): r* = R_link/(N f n_thr) - 16

| implementation | host | n_thr(12 cam) | r* (B) |
|---|---|---|---|
| json | AMD64 | 174.2 | 163.4 |
| json | N2 | 150.1 | 192.2 |
| json | A78AE | 129.6 | 225.1 |
| bin | AMD64 | 199.8 | 140.4 |
| bin | N2 | 162.5 | 176.3 |
| bin | A78AE | 139.6 | 207.9 |
- AMD64  spread between the two implementations: 23.0 B
- N2     spread between the two implementations: 15.9 B
- A78AE  spread between the two implementations: 17.1 B

## 7. Cross-instance reproducibility of the Neoverse-N2 measurement

| n | json run1 -> run2 | bin run1 -> run2 | grid run1 -> run2 | max dev |
|---|---|---|---|---|
| 1 | 12.5 -> 12.7 (+1.6%) | 8.7 -> 8.8 (+0.4%) | 4.5 -> 4.5 (+0.4%) | 1.6% |
| 4 | 25.0 -> 25.2 (+0.6%) | 12.4 -> 12.6 (+1.3%) | 11.0 -> 11.2 (+2.0%) | 2.0% |
| 8 | 43.4 -> 43.6 (+0.4%) | 18.0 -> 18.1 (+0.2%) | 21.0 -> 21.5 (+2.4%) | 2.4% |
| 16 | 80.3 -> 80.5 (+0.3%) | 30.9 -> 31.0 (+0.2%) | 39.7 -> 39.7 (+0.2%) | 0.3% |
| 32 | 179.1 -> 180.0 (+0.5%) | 76.4 -> 77.1 (+0.9%) | 83.3 -> 83.5 (+0.2%) | 0.9% |
| 64 | 542.6 -> 574.7 (+5.9%) | 325.8 -> 336.7 (+3.3%) | 182.3 -> 183.8 (+0.9%) | 5.9% |
| 128 | 1816.9 -> 1881.4 (+3.5%) | 1387.3 -> 1450.6 (+4.6%) | 434.4 -> 440.1 (+1.3%) | 4.6% |
| 300 | 9301.0 -> 9528.3 (+2.4%) | 8321.2 -> 8528.9 (+2.5%) | 1411.9 -> 1445.8 (+2.4%) | 2.5% |

- largest deviation between the two independent instances of the same instance class: **5.9%**; median 1.1%
