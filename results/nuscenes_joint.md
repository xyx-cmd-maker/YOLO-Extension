### 真·六相机联合分布（每条 keyframe 一行）

- keyframes: 34149（六相机齐全 34149），scenes: 850
- 单相机均值: 6.203
- 矩阵来源: results/nuscenes_joint.npz (--from-npz)

| 量 | mean | median | p90 | p99 | p99.9 | max |
|---|---:|---:|---:|---:|---:|---:|
| 联合 sum（六相机同帧对象总数） | 37.22 | 32.0 | 70.0 | 117.0 | 147.0 | 179 |

接收端占用（receiver load）不在此表：它由 `analysis/joint_per_variant.py` 按实现逐条写入
`results/joint_per_variant.md`，并回填本 JSON 的 `receiver_load_pct`。
