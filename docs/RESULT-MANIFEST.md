# Result manifest — paper claim → result file

Every quantitative statement in `paper/MANUSCRIPT.md` resolves to a file in this table.
If a number is not in a listed file, it does not belong in the paper.

Machine-checked by `analysis/check_manifest.py`. Derived quantities are computed by
`analysis/derive_fields.py` and stored in `results/derived_fields.json`; every derived
row below names its formula, its input fields and its value.

## Figures — PDF numbering and page numbers are authoritative

The final PDFs are `paper/latex/main.pdf` (16 pp., single-column proof) and
`paper/latex/main2col.pdf` (15 pp., two-column submission version). The two page
columns below were parsed from the `\newlabel{fig:...}` lines in
`paper/latex/main.aux` and `paper/latex/main2col.aux`, then re-extracted page by
page with `pdftotext` on 2026-11-29. The LaTeX labels predate the renumbering and
are **not** the PDF numbers. Figures 1–3 land on the same page in both builds;
Figures 4–6 shift under the two-column float placement, so the page to use for
the submission is the `main2col.pdf` column, not the proof column.

| PDF figure | File | LaTeX label | Single-column proof page (main.pdf) | Two-column submission page (main2col.pdf) | Caption anchor |
|---|---|---|---|---|---|
| Fig. 1 | `results/figures/fig0_system_model.pdf` | fig:system | 4 | 4 | System model |
| Fig. 2 | `results/figures/fig5_real_density.pdf` | fig:4 | 8 | 8 | Workload measured on the nuScenes metadata |
| Fig. 3 | `results/figures/fig6_binding_frontier.pdf` | fig:5 | 9 | 9 | Measured receiver service time |
| Fig. 4 | `results/figures/fig1_link_util.pdf` | fig:1 | 11 | 10 | Link capacity and receiver capacity on the same axis |
| Fig. 5 | `results/figures/fig2_binding_frontier.pdf` | fig:2 | 11 | 10 | Receiver load against objects per camera |
| Fig. 6 | `results/figures/fig4_truncation.pdf` | fig:3 | 13 | 13 | Receiver utilisation |

Supplementary Fig. S1 is `results/figures/fig3_phase_effect.pdf`; it is not in
either PDF (main.pdf or main2col.pdf).

## Figure production

| File | Panels | Produced by |
|---|---|---|
| `results/figures/fig0_system_model.pdf` | system model | `results/figures/fig0_system_model.py` |
| `results/figures/fig5_real_density.pdf` | (a) empirical distribution, (b) assumed-cost sweep | `analysis/figures.py::fig5_real_density` |
| `results/figures/fig6_binding_frontier.pdf` | (a) measured S(n), (b) cameras sustainable | `analysis/fig6_binding_frontier.py` |
| `results/figures/fig1_link_util.pdf` | link and receiver capacity on one axis | `analysis/figures.py::fig1_link_util` |
| `results/figures/fig2_binding_frontier.pdf` | receiver load, three implementations | `analysis/figures.py::fig2_frontier` |
| `results/figures/fig4_truncation.pdf` | (a) utilisation, (b) p99 latency | `analysis/figures.py::fig4_truncation` |
| `results/figures/fig3_phase_effect.pdf` | supplementary phase effect | `analysis/figures.py::fig3_phase_effect` |

## Tables

| Paper | Content | Source |
|---|---|---|
| Table 2.1 | related-work comparison | `paper/02-related-work.md`, citations in `results/crossref_check.json` |
| Table 3.2 | reference implementations | `paper/03-methods.md`; code in `analysis/microbench_receiver_v2.py` |
| Table 3.3 | measurement protocol | `results/arm_host.txt`, `results/microbench_v2.json::info` |
| Table 4.1 | service curve, three implementations | `results/microbench_v2.json::agg` |
| Table 4.2 | receiver thresholds by camera count and implementation | baseline json_greedy: `results/derived_fields.json::receiver_thresholds.by_cameras` (raw fields `results/capacity_map.json::workloads.*.receiver.32.saturation_n`); bin_greedy 8/12 cam: `results/derived_fields.json::receiver_thresholds.by_variant_at_8cam` and `results/derived_fields.json::receiver_thresholds.by_variant_at_12cam`, inverted from `results/service_model.json::bracket.curves.bin_greedy` |
| Table 4.3 | bytes on the wire and link load (LaTeX Table VII) | `results/wire_bytes.json`; cell map below |
| Table 4.4 | receiver load and link load by workload (LaTeX Table VIII) | R-row receiver loads: `results/joint_per_variant.json::variants.*.joint_mean`, `results/joint_per_variant.json::variants.*.joint_p99`, `results/joint_per_variant.json::variants.*.joint_max`; W2–W4 receiver loads: `results/capacity_map.json::bracket.loads.*.*.receiver_load`; W2–W4 link loads: `results/capacity_map.json::workloads.*.link_util.32.100BASE-T1` and `results/capacity_map.json::workloads.*.link_util.192.100BASE-T1`; R-row link loads: `results/derived_fields.json::table_4_4_joint_link_pct`, computed from the joint sums `results/nuscenes_joint.json::joint_sum.mean`, `results/nuscenes_joint.json::joint_sum.p99`, `results/nuscenes_joint.json::joint_sum.max` |

### Table 4.3 cell map (every cell)

| Row | mean keyframe (n = 6.2) | single-camera p99 proxy (n = 30) | W4 (12 cam, n = 300) |
|---|---|---|---|
| JSON, ~241 B | `results/wire_bytes.json::observed_density_link_load_pct_6cam.0.u_link_json_env_6cam` | `results/wire_bytes.json::observed_density_link_load_pct_6cam.1.u_link_json_env_6cam` | `results/wire_bytes.json::w4_link_load_pct_12cam.json_env` |
| binary, 54 B | `results/wire_bytes.json::observed_density_link_load_pct_6cam.0.u_link_bin_env_6cam` | `results/wire_bytes.json::observed_density_link_load_pct_6cam.1.u_link_bin_env_6cam` | `results/wire_bytes.json::w4_link_load_pct_12cam.bin_env_54B` |
| model r = 32 B | `results/wire_bytes.json::observed_density_link_load_pct_6cam.0.u_link_r32_6cam` | `results/wire_bytes.json::observed_density_link_load_pct_6cam.1.u_link_r32_6cam` | `results/wire_bytes.json::w4_link_load_pct_12cam.r32` |
| model r = 192 B | `results/wire_bytes.json::observed_density_link_load_pct_6cam.0.u_link_r192_6cam` | `results/wire_bytes.json::observed_density_link_load_pct_6cam.1.u_link_r192_6cam` | `results/wire_bytes.json::w4_link_load_pct_12cam.r192` |

### Table 4.4 field map

The two joint link columns in the R-mean, R-p99 and R-max rows are **not** the
`capacity_map.json` single-camera proxy rows at n = 30/77. They use the joint object
sum per keyframe (37.2, 117, 179 across six cameras), stored in
`results/nuscenes_joint.json::joint_sum` and materialised as
`results/derived_fields.json::table_4_4_joint_link_pct`.

| Workload | Receiver loads | Link, 32 B | Link, 192 B |
|---|---|---|---|
| R-mean (joint) | `results/joint_per_variant.json::variants.*.joint_mean` | `results/derived_fields.json::table_4_4_joint_link_pct.value.R-mean.32` | `results/derived_fields.json::table_4_4_joint_link_pct.value.R-mean.192` |
| R-p99 (joint) | `results/joint_per_variant.json::variants.*.joint_p99` | `results/derived_fields.json::table_4_4_joint_link_pct.value.R-p99.32` | `results/derived_fields.json::table_4_4_joint_link_pct.value.R-p99.192` |
| R-max (joint) | `results/joint_per_variant.json::variants.*.joint_max` | `results/derived_fields.json::table_4_4_joint_link_pct.value.R-max.32` | `results/derived_fields.json::table_4_4_joint_link_pct.value.R-max.192` |
| W2 | `results/capacity_map.json::bracket.loads.*.W2 5x100 @30Hz.receiver_load` | `results/capacity_map.json::workloads.W2 5x100 @30Hz.link_util.32.100BASE-T1` | `results/capacity_map.json::workloads.W2 5x100 @30Hz.link_util.192.100BASE-T1` |
| W3 | `results/capacity_map.json::bracket.loads.*.W3 8x200 @30Hz.receiver_load` | `results/capacity_map.json::workloads.W3 8x200 @30Hz.link_util.32.100BASE-T1` | `results/capacity_map.json::workloads.W3 8x200 @30Hz.link_util.192.100BASE-T1` |
| W4 | `results/capacity_map.json::bracket.loads.*.W4 12x300 @30Hz.receiver_load` | `results/capacity_map.json::workloads.W4 12x300 @30Hz.link_util.32.100BASE-T1` | `results/capacity_map.json::workloads.W4 12x300 @30Hz.link_util.192.100BASE-T1` |

Within each receiver-load cell the three columns are bin_grid / bin_greedy / json_greedy; the
`*` resolves one value per variant. The link columns are the 100BASE-T1 utilisation fractions.

## Numbers

| Claim | File | Field |
|---|---|---|
| per-camera object count: mean 6.20, p99 30, max 77 | `results/nuscenes_trace.json` | `overall.mean`, `overall.p99`, `overall.max` |
| 204,894 camera frames, 34,149 keyframes, 850 scenes | `results/nuscenes_joint.json` | `keyframes_used`（204,894 = `keyframes_used` × 6）, `scenes` |
| joint sum per keyframe: mean 37.2, p99 117, max 179 | `results/nuscenes_joint.json` | `joint_sum` |
| joint receiver load, three implementations, 95% CI (zero frames charged measured S(0)) | `results/joint_per_variant.json` | `variants.*.joint_mean`, `variants.*.joint_mean_ci`, `variants.*.s0_us` |
| uniform-proxy ratio (+0.53 to +1.81%) | `results/joint_per_variant.json` | `implementation_mean_range`, `variants.*.ratio_mean_over_uniform` |
| wire bytes: JSON 225 B/object, binary 38 B | `results/wire_bytes.json` | `per_n` |
| link load at measured lengths | `results/wire_bytes.json` | `w4_link_load_pct_12cam.json_noenv` (216.38) / `w4_link_load_pct_12cam.bin_noenv_38B` (36.48) / `w4_link_load_pct_12cam.bin_env_54B` (51.84) |
| empty-frame cost 2.70 / 2.10 µs | `results/microbench_empty_pilot.json` | `summary.*.median_of_sessions` |
| cross-session spread ≤3.6%, one 38.9% outlier | `results/microbench_v2.json` | `agg.*.spread_pct` |
| ARM64 replication, rank order 8/8, 0.82–1.73× | `results/arm_vs_amd64.json` | `order_preserved_at_n`, `ratio_min`, `ratio_max`（per-row detail in `rows`, verdicts in `criteria`） |
| truncation boundary: q=173/174/175 × 20 seeds | `results/seed_sweep.json` | `rows` |
| event simulation deadline statistics | `results/gateway_sim.json` | `runs` |
| projection multiplicity audit | `results/projection_multiplicity_audit.json` | `views_hist` |
| 8-gram overlap with the JoI paper = 0 | `results/selfoverlap_joi.json` | `shared` |
| citation metadata for the 12 DOI-registered entries | `results/crossref_check.json` | 12 top-level DOI keys, one per DOI cited in `paper/02-related-work.md`; regenerated by `analysis/crossref_verify.py` |

## Additional field-level mappings

| Claim | File | Field |
|---|---|---|
| 204,894 camera frames | `results/nuscenes_joint.json` | `keyframes_used` × 6 |
| 1,271,046 in-image projections | `results/nuscenes_counts.npz` | `counts`（binary npz array；sum over 204,894 camera-frames = 1,271,046） |
| 37,257 empty camera frames (18.18%) | `results/joint_per_variant.json` | `variants.*.zero_frames`（37,257 ÷ 204,894 = 18.18%） |
| link caps 1,302 / 651 / 300 / 150 objects per camera | `results/derived_fields.json` | `link_caps.objects_per_camera` |
| margin 129.6–318.4× at the mean density | `results/derived_fields.json` | `margin_at_mean` |
| 2.44–4.29× implementation envelope | `results/derived_fields.json` | `implementation_envelope_at_measured_n` |
| 38.9% cross-session outlier | `results/microbench_v2.json` | `agg.bin_greedy|1.spread_pct` |
| threshold 262.4 / 174.2 / 199.8 / 297.6 | `results/derived_fields.json` | `receiver_thresholds.by_cameras` (262.4 / 174.2 / 297.6), `receiver_thresholds.by_variant_at_12cam` (199.8) |
| Table 4.4 joint link load 1.5 / 6.5 / 2.3 / 9.9% | `results/derived_fields.json` | `table_4_4_joint_link_pct`（joint sums 117 / 179, not the n = 30 / 77 proxy） |

## Derived quantities (provenance: `derived`)

Every row marked `derived` must carry `formula`, `inputs` and `value`; the `stored field`
column points at the same object in `results/derived_fields.json`. The checker resolves all
three columns and compares the quoted value with the stored value.

| Derived quantity | provenance | formula | inputs | value | stored field |
|---|---|---|---|---|---|
| Link capacity in objects per camera, 3/6/12 cameras × 32/192 B records | derived | R_link / (N_cam * f * (r + h)) | `results/wire_bytes.json::link`, `results/wire_bytes.json::envelope_bytes` | 6 cam: 1,302 (32 B) / 300 (192 B); 12 cam: 651 (32 B) / 150 (192 B); 3 cam: 2,604 (32 B) / 601 (192 B) | `results/derived_fields.json::link_caps.objects_per_camera` |
| Baseline receiver threshold by camera count | derived | saturation_n = S_baseline^-1(1 / (N_cam * f)) | `results/capacity_map.json::workloads.W2 5x100 @30Hz.receiver.32.saturation_n`, `results/capacity_map.json::workloads.R-p99  6x30 @30Hz.receiver.32.saturation_n`, `results/capacity_map.json::workloads.W3 8x200 @30Hz.receiver.32.saturation_n`, `results/capacity_map.json::workloads.W4 12x300 @30Hz.receiver.32.saturation_n` | 5 cam 297.6; 6 cam 262.4; 8 cam 218.2; 12 cam 174.2 (baseline json_greedy, independent of record length) | `results/derived_fields.json::receiver_thresholds.by_cameras` |
| bin_greedy receiver threshold at 8 cameras | derived | invert piecewise curve at 1/(8 * f) | `results/service_model.json::bracket.curves.bin_greedy.n`, `results/service_model.json::bracket.curves.bin_greedy.us` | bin_greedy 250.2 | `results/derived_fields.json::receiver_thresholds.by_variant_at_8cam` |
| Receiver threshold at 12 cameras, json_greedy and bin_greedy | derived | json_greedy: baseline inversion at 1/(12 * f); bin_greedy: invert piecewise curve at 1/(12 * f) | `results/capacity_map.json::workloads.W4 12x300 @30Hz.receiver.32.saturation_n`, `results/service_model.json::bracket.curves.bin_greedy.n`, `results/service_model.json::bracket.curves.bin_greedy.us` | json_greedy 174.2 (174.157); bin_greedy 199.8 (199.776); max abs(delta) vs Table 4.2 = 0.043 | `results/derived_fields.json::receiver_thresholds.by_variant_at_12cam` |
| Crossover record length at 12 cameras | derived | r* = R_link / (N_cam * f * n*) - h | `results/derived_fields.json::receiver_thresholds.by_variant_at_12cam.value`, `results/wire_bytes.json::link`, `results/wire_bytes.json::envelope_bytes` | json_greedy 163.44 B; bin_greedy 140.43 B | `results/derived_fields.json::crossover_record_bytes` |
| Implementation mean range | derived | min/max over variants of joint_mean | `results/joint_per_variant.json::variants.*.joint_mean` | 0.3141%-0.7715% (ratio 2.46x); p99 max 2.307%; max 3.703% | `results/derived_fields.json::implementation_mean_range` |
| Margin at the mean density | derived | margin_x = 100 / joint_mean_pct | `results/joint_per_variant.json::variants.*.joint_mean` | 129.6x-318.4x (json_greedy 129.6x; bin_greedy 318.4x) | `results/derived_fields.json::margin_at_mean` |
| Implementation envelope at the eight measured sizes | derived | max_variant(median_us) / min_variant(median_us) | `results/microbench_v2.json::agg.*.median_us` | 2.44x-4.29x over the eight measured sizes (minimum at n=64, maximum at n=300) | `results/derived_fields.json::implementation_envelope_at_measured_n` |
| Table 4.4 joint link load, 32 B and 192 B | derived | u_link_pct = 100 * f * joint_sum * (r + h) / R_link | `results/nuscenes_joint.json::joint_sum.mean`, `results/nuscenes_joint.json::joint_sum.p99`, `results/nuscenes_joint.json::joint_sum.max`, `results/wire_bytes.json::link`, `results/wire_bytes.json::envelope_bytes` | R-mean (37.2): 0.5% / 2.1%; R-p99 (117): 1.5% / 6.5%; R-max (179): 2.3% / 9.9% (32 B / 192 B) | `results/derived_fields.json::table_4_4_joint_link_pct` |
