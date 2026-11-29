# Result manifest — paper claim → result file

Every quantitative statement in `paper/MANUSCRIPT.md` resolves to a file in this table.
If a number is not in a listed file, it does not belong in the paper.

## Figures

| Paper | File | Panels | Produced by |
|---|---|---|---|
| Fig. 1 | `results/figures/fig1_link_util.pdf` | — | `analysis/figures.py::fig1_link_util` |
| Fig. 2 | `results/figures/fig2_binding_frontier.pdf` | — | `analysis/figures.py::fig2_frontier` |
| Fig. 3 | `results/figures/fig4_truncation.pdf` | — | `analysis/figures.py::fig4_truncation` |
| Fig. 4 | `results/figures/fig5_real_density.pdf` | (a) empirical distribution, (b) assumed-cost sweep | `analysis/figures.py::fig5_real_density` |
| Fig. 5 | `results/figures/fig6_binding_frontier.pdf` | (a) measured $S(n)$, (b) cameras sustainable | `analysis/fig6_binding_frontier.py` |
| Fig. S1 | `results/figures/fig3_phase_effect.pdf` | — | `analysis/figures.py::fig3_phase_effect` |

The manuscript's Fig. 3 is `fig4_truncation` and its Fig. S1 is `fig3_phase_effect`; the file names
predate the renumbering and are kept so that the figures remain reproducible.

## Tables

| Paper | Content | Source |
|---|---|---|
| Table 2.1 | related-work comparison | `paper/02-related-work.md`, citations in `results/crossref_check.json` |
| Table 3.2 | reference implementations | `paper/03-methods.md`; code in `analysis/microbench_receiver_v2.py` |
| Table 3.3 | measurement protocol | `results/arm_host.txt`, `results/microbench_v2.json` (`info`) |
| Table 4.1 | service curve, three implementations | `results/microbench_v2.json` (`agg`) |
| Table 4.2 | thresholds by camera count | `results/capacity_map.json` (`saturation_n`) |
| Table 4.3 | receiver and link load by workload | `results/capacity_map.json` (`workloads`) |
| Table 4.4 | bytes on the wire | `results/wire_bytes.json` |

## Numbers

| Claim | File | Field |
|---|---|---|
| per-camera object count: mean 6.20, p99 30, max 77 | `results/nuscenes_trace.json` | `channels.*` |
| 204,894 camera frames, 34,149 keyframes, 850 scenes | `results/nuscenes_joint.json` | `keyframes_used`, `scenes` |
| joint sum per keyframe: mean 37.2, p99 117, max 179 | `results/nuscenes_joint.json` | `joint_sum` |
| joint receiver load, three implementations, 95% CI (zero frames charged measured S(0)) | `results/joint_per_variant.json` | `variants.*.joint_mean`, `.s0_us` |
| uniform-proxy ratio (+7.8 to +11.5%) | `results/joint_per_variant.json` | `variants.*.ratio_mean_over_uniform` |
| wire bytes: JSON 225 B/object, binary 38 B | `results/wire_bytes.json` | `per_n` |
| link load at measured lengths | `results/wire_bytes.json` | `w4_link_load_pct_12cam.json_actual` (216.38) / `.bin_actual_38B` (36.48) / `.bin_with_16B_envelope_54B` (51.84) |
| empty-frame cost 2.70 / 2.10 µs | `results/microbench_empty_pilot.json` | `variants.*` |
| cross-session spread ≤3.6%, one 38.9% outlier | `results/microbench_v2.json` | `agg.*.spread_pct` |
| ARM64 replication, rank order 8/8, 0.82–1.73× | `results/arm_vs_amd64.json` | `rows`, `criteria` |
| truncation boundary: q=173/174/175 × 20 seeds | `results/seed_sweep.json` | `rows` |
| event simulation deadline statistics | `results/gateway_sim.json` | `runs` |
| projection multiplicity audit | `results/projection_multiplicity_audit.json` | `views_per_annotation` |
| 8-gram overlap with the JoI paper = 0 | `results/selfoverlap_joi.json` | `shared_8grams` |
| citation metadata | `results/crossref_check.json` | per DOI |

## Additional field-level mappings (added 2026-11-29, closes the manifest gap)

| Claim | File | Field |
|---|---|---|
| 204,894 camera frames | `results/nuscenes_joint.json` | `keyframes_used` × 6 |
| 1,271,046 in-image projections | `results/nuscenes_trace.json` | `totals.projections` |
| 37,257 empty camera frames (18.18%) | `results/nuscenes_joint.npz` | `counts == 0`, over 204,894 |
| link caps 1,302 / 651 / 300 / 150 | `results/capacity_map.json` | `link_caps` |
| margin 130–320× at the mean density | derived: 100 / `joint_per_variant.json` `variants.*.joint_mean` | arithmetic, not stored |
| 2.44–4.29× implementation envelope | `results/microbench_v2.json` | `agg.*.median_us` ratio, computed in `analysis/arm_vs_amd64.py` |
| 38.9% cross-session outlier | `results/microbench_v2.json` | `agg.bin_greedy|1.spread_pct` |
| threshold 262.4 / 174.2 / 199.8 / 297.6 | `results/capacity_map.json` | `workloads.*.saturation_n` |
