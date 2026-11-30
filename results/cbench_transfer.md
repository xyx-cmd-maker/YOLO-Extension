## 1. Compiled arm vs the two Python arms (us, median of 3 sessions)


**N2**

| n | Python json | Python bin | C bin | bin->C speedup | Python bracket json/bin | compiled bracket json/C |
|---|---|---|---|---|---|---|
| 1 | 12.7 | 8.8 | 0.040 | 218.97x | 1.45x | 317.00x |
| 4 | 25.2 | 12.6 | 0.140 | 89.86x | 2.00x | 179.86x |
| 8 | 43.6 | 18.1 | 0.500 | 36.12x | 2.41x | 87.16x |
| 16 | 80.5 | 31.0 | 2.120 | 14.61x | 2.60x | 37.98x |
| 32 | 180.0 | 77.1 | 11.839 | 6.51x | 2.33x | 15.20x |
| 64 | 574.7 | 336.7 | 148.387 | 2.27x | 1.71x | 3.87x |
| 128 | 1881.4 | 1450.6 | 740.504 | 1.96x | 1.30x | 2.54x |
| 300 | 9528.3 | 8528.9 | 4981.668 | 1.71x | 1.12x | 1.91x |

**A78AE**

| n | Python json | Python bin | C bin | bin->C speedup | Python bracket json/bin | compiled bracket json/C |
|---|---|---|---|---|---|---|
| 1 | 28.2 | 18.5 | 0.050 | 370.00x | 1.53x | 564.50x |
| 4 | 48.6 | 27.1 | 0.175 | 155.14x | 1.79x | 277.86x |
| 8 | 76.6 | 37.1 | 0.700 | 52.96x | 2.07x | 109.46x |
| 16 | 134.0 | 58.6 | 3.075 | 19.05x | 2.29x | 43.58x |
| 32 | 300.5 | 145.8 | 33.375 | 4.37x | 2.06x | 9.00x |
| 64 | 803.6 | 517.1 | 241.976 | 2.14x | 1.55x | 3.32x |
| 128 | 2669.8 | 2069.5 | 1180.415 | 1.75x | 1.29x | 2.26x |
| 300 | 14015.7 | 12603.1 | 7824.780 | 1.61x | 1.11x | 1.79x |

## 2. Direction of the change

| host | n | Python bracket | compiled bracket | change |
|---|---|---|---|---|
| N2 | 1 | 1.45x | 317.00x | 219.0x wider |
| N2 | 4 | 2.00x | 179.86x | 89.9x wider |
| N2 | 8 | 2.41x | 87.16x | 36.1x wider |
| N2 | 16 | 2.60x | 37.98x | 14.6x wider |
| N2 | 32 | 2.33x | 15.20x | 6.5x wider |
| N2 | 64 | 1.71x | 3.87x | 2.3x wider |
| N2 | 128 | 1.30x | 2.54x | 2.0x wider |
| N2 | 300 | 1.12x | 1.91x | 1.7x wider |
| A78AE | 1 | 1.53x | 564.50x | 370.0x wider |
| A78AE | 4 | 1.79x | 277.86x | 155.1x wider |
| A78AE | 8 | 2.07x | 109.46x | 53.0x wider |
| A78AE | 16 | 2.29x | 43.58x | 19.1x wider |
| A78AE | 32 | 2.06x | 9.00x | 4.4x wider |
| A78AE | 64 | 1.55x | 3.32x | 2.1x wider |
| A78AE | 128 | 1.29x | 2.26x | 1.8x wider |
| A78AE | 300 | 1.11x | 1.79x | 1.6x wider |

- N2: the bracket widens at **every** measured size, by 1.7x to 219x. It never narrows.
- A78AE: the bracket widens at **every** measured size, by 1.6x to 370x. It never narrows.

## 3. Table 4.2 re-derived with the compiled receiver (objects per camera, 30 Hz, C=1)

| cameras | host | json (Python) | bin (Python) | bin (compiled) |
|---|---|---|---|---|
| 5 | N2 | 235.6 | 254.7 | **>300** |
| 5 | A78AE | 188.6 | 203.1 | **270.0** |
| 6 | N2 | 210.6 | 227.7 | **>300** |
| 6 | A78AE | 171.7 | 184.9 | **241.3** |
| 8 | N2 | 179.4 | 194.0 | **266.9** |
| 8 | A78AE | 150.7 | 162.2 | **205.3** |
| 12 | N2 | 148.2 | 160.2 | **210.6** |
| 12 | A78AE | 129.6 | 139.6 | **169.4** |

## 4. Measurement resolution (why n <= 8 is not a usable ratio)

| host | clock_gettime pair, min | mean | C arm at n=1 | C arm at n=8 | C arm at n=16 |
|---|---|---|---|---|---|
| N2 | 19.0 ns | 39.6 ns | 40 ns | 500 ns | 2120 ns |
| A78AE | 25.0 ns | 46.2 ns | 50 ns | 700 ns | 3075 ns |

The timed region is enclosed by one `clock_gettime(CLOCK_MONOTONIC)` pair, so at n = 1 the compiled arm is measured at 40-50 ns against a 19-25 ns timer floor: the ratio there measures the clock, not the receiver. Ratios are reported for n >= 16, where the timed region is 50-70x the floor; n = 8 (13-18x) is indicative only, and n <= 4 is not resolvable.

## 5. The sentence this licenses


- At n = 16 -- close to the 90th percentile of the observed per-camera count (15), so a size that actually occurs -- the compiled arm is 14.6x faster than the Python binary arm on N2 and 19.1x on A78AE.
- At n = 300 the gap is only 1.71x (N2) and 1.61x (A78AE), because at that size the Python arm's cost is spent inside NumPy rather than in the interpreter.
- Compiling the binary arm **widens** the implementation spread at every measured size: by 14.6x at n = 16 and 1.7x at n = 300 on N2. The interpreter compresses the bracket; it does not create it.
- Capacity effect: with a compiled receiver the six-camera 30 Hz threshold becomes >300 objects per camera on N2 (not reached within the measured range) and 241.3 on A78AE, against 227.7 / 184.9 for the Python binary arm and 210.6 / 171.7 for the Python json arm.
- Cross-host: a compiled receiver on the **automotive core** (241.3) exceeds a Python json receiver on the **3.0 GHz server core** (210.6) at the same 30 Hz. The implementation axis and the hardware axis are of comparable size, which is the reason the paper reports every capacity result per variant.

Note: the widening factor in section 2 is identically the speedup of the compiled arm, because (json/C) / (json/bin) = bin/C. It is one finding, not two.

**What this does not license.** Only the binary arm was compiled. A general JSON parser in C would also be cheaper, so nothing here bounds the spread between two *compiled* receivers. The defensible statement is narrower and still decisive: the objection that the measured bracket is a CPython constant factor is refuted, because replacing one arm with an equivalent compiled implementation widens the spread rather than collapsing it. The paper must therefore keep saying that 2.44-4.29x is the spread observed for these three implementations, and must not present it as an upper bound on the implementation axis.

Note on the N2 reference: the compiled arm ran on the second instance, so its Python columns come from `results/arm_rerun_microbench_v2.json`. Pairing against the run-1 file instead moves the six-camera json threshold from 210.6 to 213.9 (the 1.5% instance-to-instance difference of §L.9), and leaves every qualitative statement above unchanged.
