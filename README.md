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

- Mean receiver load at the mean keyframe: 0.33 to 0.81 percent of one core,
  depending on implementation. Worst keyframe in the dataset: 3.70 percent.
- One core at 30 Hz supports 262 objects per camera at six cameras, for the JSON
  implementation.
- At twelve cameras and 300 objects per camera the three implementations use
  56.6, 199.4 and 242.7 percent of one core: two exceed one core, one does not.
- The three implementations keep the same rank order on both hosts. Every
  ARM/AMD64 ratio falls between 0.82 and 1.73.

## Running the code

Python 3.12 with NumPy. No other dependency.

```bash
python analysis/microbench_receiver_v2.py --json results/microbench_v2.json --cool 15
python analysis/nuscenes_trace.py       # needs the nuScenes metadata JSON files
python analysis/nuscenes_joint.py
python analysis/capacity_map.py
python analysis/gateway_sim.py
python analysis/wire_bytes.py
python analysis/seed_sweep.py
python analysis/figures.py
```

The nuScenes metadata is not included here. It is distributed by Motional under the
nuScenes terms of use at https://www.nuscenes.org.

`docs/RESULT-MANIFEST.md` maps each figure, table and number to the file that
produced it.

## Limits

The receiver measurements are three interpreted Python implementations on two
server-class CPUs. They are not an embedded target, not a compiled receiver, and
not a bound on any other implementation. The workload is projected annotations at
2 Hz keyframes, with a 30 Hz frame rate assumed rather than measured. No vehicle,
camera hardware or production tracker was used.

## License

Code is MIT licensed. Third-party data and models keep their own licences.
