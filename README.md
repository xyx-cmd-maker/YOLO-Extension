# YOLO-Extension

Measurement code and result files for a study of object-list gateway capacity in
multi-camera automotive perception.

Two budgets bind at the same time: the bytes the in-vehicle link can carry and the
time the receiving process can spend per frame. Either one can bind first. The code
here measures the second budget on real implementations, derives the first from a
stated link model, and inverts both into camera count, object density or a required
per-object cost.

## Contents

```
analysis/    measurement and analysis scripts
results/     JSON, Markdown and figure files produced by those scripts
docs/        result manifest (which file backs which number)
```

## What was measured

Receiver cost for three implementations, over 1 to 300 objects per message:

| | objects per message |
|---|---:|
| message sizes | 1, 4, 8, 16, 32, 64, 128, 300 |
| repetitions | 800 per point, 50 warm-up, median of 3 sessions |
| implementations | JSON with greedy association; fixed 38-byte binary with greedy association; binary with a 5 m spatial hash |
| hosts | AMD64 (24 logical cores) and ARM64 (Neoverse-N2, 4 vCPU) |

Workload, from the nuScenes v1.0-trainval metadata: 34,149 keyframes, six cameras,
204,894 camera frames, 850 scenes. Object counts come from projecting annotated 3D
box centres into each camera image plane. This is a geometric proxy for detector
output, not detector output.

## Results at a glance

- Mean receiver load at the mean keyframe: 0.31 to 0.77 percent of one core,
  depending on implementation. Worst keyframe in the dataset: 3.70 percent.
- One core at 30 Hz supports 262 objects per camera at six cameras, for the JSON
  implementation.
- At twelve cameras and 300 objects per camera the three implementations use
  56.6, 199.4 and 242.7 percent of one core: two exceed one core, one does not.
- The three implementations keep the same rank order on both hosts. Every
  ARM/AMD64 ratio falls between 0.82 and 1.73.

## Running the code

Python 3.12 or newer with NumPy; `figures.py` and `fig6_binding_frontier.py`
also need Matplotlib. The receiver measurements in `results/` were recorded on
Python 3.12.15 / NumPy 2.5.2 (see `results/service_model.json`, `host`).

Run from the repository root, in this order:

```bash
python analysis/microbench_receiver_v2.py --json results/microbench_v2.json --cool 15
python analysis/fit_service_model.py     # microbench_v2.json -> service_model.json
python analysis/nuscenes_trace.py        # needs the nuScenes metadata JSON files
python analysis/nuscenes_joint.py        # workload fields only
python analysis/joint_per_variant.py     # sole producer of receiver_load_pct
python analysis/capacity_map.py
python analysis/gateway_sim.py
python analysis/wire_bytes.py
python analysis/seed_sweep.py
python analysis/figures.py
python analysis/fig6_binding_frontier.py
```

`nuscenes_joint.py` produces only the six-camera workload fields and writes
`receiver_load_pct: null`; `joint_per_variant.py` owns that field. It charges
the measured empty-message cost S(0) per zero-object frame and is the only
producer of the receiver-load numbers in `results/joint_per_variant.json` and
`results/nuscenes_joint.json`. The `fit_service_model.py` step matters for the
same class of reason: `microbench_receiver_v2.py` writes `microbench_v2.json`,
and `fit_service_model.py` is the only producer of `service_model.json`, which
the downstream scripts read. Re-running the benchmark on another host therefore
requires re-running `fit_service_model.py` before `capacity_map.py`,
`gateway_sim.py` or the figures.

The nuScenes metadata is not included here. It is distributed by Motional under the
nuScenes terms of use at https://www.nuscenes.org.

`docs/RESULT-MANIFEST.md` maps each figure, table and number to the file that
produced it. `python analysis/check_manifest.py` verifies that mapping;
`python analysis/crossref_verify.py` re-fetches the DOI metadata (network
required); `python analysis/split_sections.py --check` verifies the per-section
copies of the manuscript. The LaTeX build (`analysis/build_latex.py`) is outside
this list.

Re-running the list in order rebuilds the analysis chain — receiver model,
workload, receiver load, capacity map, event simulation, truncation and seed
sweeps, and figures — from these inputs. It does not reproduce the receiver
timings bit-for-bit on a different host, and it does not regenerate the pinned
inputs `microbench_empty_pilot.json` (empty-message pilot) or
`arm_microbench_v2.json` (ARM64 host).

## Limits

The receiver measurements are three interpreted Python implementations on two
server-class CPUs. They are not an embedded target, not a compiled receiver, and
not a bound on any other implementation. The workload is projected annotations at
2 Hz keyframes, with a 30 Hz frame rate assumed rather than measured. No vehicle,
camera hardware or production tracker was used.

## License

Code is MIT licensed. Third-party data and models keep their own licences.
