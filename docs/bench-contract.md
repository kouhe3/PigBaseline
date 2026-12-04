# Bench Contract（草案）

> 状态：草案，未定稿；不替代 `docs/SPEC-*.md`。
> 目标：把「同一输入 → 同一可观测结果」固化成可比较的 canonical document，供 oracle 与候选实现（MOD 分支 / .NET10+ECS 重写）对拍。实现细节（IL、类名、内部顺序）不进契约。

## 1. 三方模型

| 角色 | 职责 |
|---|---|
| 契约 | 本文件的 schema + 判定规则 |
| 参考实现 | oracle：对 case 产出 canonical document |
| 候选实现 | 任意实现：产出同一 schema，不要求同引擎 |
| comparator | 按字段类别判 same/different，输出首个差异路径 |

bench 的输入是「case + 两份 canonical document」，输出是契约级判定；关卡数、prefab 数只作语料元数据。

## 2. Case

```json
{
  "case_id": "bp-1.1.0-pc/dataset/Flying_Plane_TNT",
  "input": { "kind": "dataset", "id": "Flying_Plane_TNT", "sha256": "<asset hash>" },
  "runtime": { "fixed_step": 0.02, "gravity": [0, -9.81, 0], "solver_iterations": 6, "seed": 12345 },
  "mode": "load",
  "ticks": 0,
  "script": []
}
```

| mode | 观测面 |
|---|---|
| `load` | 构造完成瞬间（不跑物理） |
| `settle` | 固定 tick 数、无输入；比最终状态 |
| `drive` | 脚本化输入（油门/转向/时间），按 tick 对齐 |

第一批 case 用 `load`：只验「关卡/数据集 → 物理世界」是否一致，不掺求解器差异。
`input.kind`：`level` = 1.1 BuildSettings 索引；`dataset` = `Resources/MenuContraptions` 的资源名（如 `Driving_2xEEngine_Umbrella`）。数据集 case 不加载关卡。
构造期会消耗 `UnityEngine.Random` 的实现（如 Balloon 的位置与弹簧长度）必须在 case 里固定 `seed`，否则 load-state 不可复现。
`drive` 的输入用固定步施加的冲量（`impulse=<step>,<body>,<fx>,<fy>,<fz>`）；游戏内动力件的开关走 `Update`/`Time.deltaTime`/`Time.fixedTime`，帧时序会影响结果。

动力件开关要当跨运行判据，必须同时钉住三件事（F84）：`fps=50`（`Time.captureFramerate`，每帧 delta 固定 0.02，与真实帧率无关）、`isolate=1`（销毁场上其他 `Contraption` 及其零件——数据集 case 的菜单预览车会留在原点与目标车同场）、`wait=<frame>`（固定构建帧）。缺任一条，同构建重跑都会在 150 步内分叉；三条齐全时 `targetFrameRate` 200 与 120 的结果逐位一致。

## 3. Canonical document

```json
{
  "meta": { "case_id": "...", "engine": "3.5.6f4", "source": "oracle|rewrite", "input_sha256": "..." },
  "globals": {},
  "bodies": [],
  "colliders": [],
  "materials": {},
  "joints": [],
  "contraption": {},
  "events": [],
  "trace": []
}
```

### 3.1 globals

| 字段 | 来源 |
|---|---|
| `fixed_step` / `max_allowed_timestep` / `time_scale` | TimeManager |
| `gravity` / `solver_iterations` / `sleep_velocity` / `sleep_angular_velocity` / `max_angular_velocity` / `min_penetration` / `bounce_threshold` | PhysicsManager |

### 3.2 body

| 字段 | 说明 |
|---|---|
| `id` | 稳定 id（part 路径或 dataset unit index），禁止运行时分配顺序 |
| `part_type` | `PartType` 枚举名 |
| `mass` / `drag` / `angular_drag` / `constraints` | 运行期最终值（setter 之后） |
| `kinematic` / `interpolation` / `layer` / `enabled` | |
| `transform` | `pos` / `rot` / `scale` |

### 3.3 collider

`id`、`body`、`shape{type, size|radius|height, center}`、`material`、`trigger`、`enabled`。

### 3.4 material

`name`、`dynamic_friction`、`static_friction`、`bounciness`、`friction_combine`、`bounce_combine`。

### 3.5 joint

`id`、`type`、`body_a`、`body_b`、`anchor`、`axis`、`secondary_axis`、`limits{min, max, spring, damper}`、`break_force`、`break_torque`、`enable_collision`、`connected_mass_scale`。

### 3.6 contraption

`parts[]`、`connections[]`（`weld|hinge|spring|rope` + 两端 id）、`controls`（engine power / motor thrust 等输入量）、`ropes[]`（段数、锚点）。

### 3.7 events / trace

- `events[]`：`{tick, kind: joint_break|part_detach|contraption_start|contraption_stop, payload}`。
- `trace[]`：`{tick, time, bodies: [{id, pos, rot, lin_vel, ang_vel}]}`，仅 `settle`/`drive` 模式产出。

`settle`/`drive` 另写 `trace.json`：`samples[]` 每项 `t`（相对 dump 时刻的 fixed 时间）与 `bodies[]{id, alive, pos, rot, vel, ang}`；用 `tools/bench/compare_trace.py` 按 fixed 步对齐、D 类容差比较（覆盖率 <98% 记 `UNMEASURED`）。

## 4. 排序与 id

- 所有数组按 `id` 排序后比较；id 用路径或输入索引，不用运行时分配顺序。
- 同一 id 出现两次即 FAIL（id 不可复现）。

## 5. 容差类别

| 类 | 对象 | 判定 |
|---|---|---|
| `E` exact | 整数、枚举、布尔、计数、id | 完全相等 |
| `C` constant float | prefab/常量拷贝值（mass、drag、breakForce、spring…） | `%.9g` 后相等，否则 `1e-6` |
| `T` transform | pos/rot/scale | `1e-4 m` / `1e-5 rad` |
| `D` derived | 求解器产出的运行期浮点 | 按 case 容差；默认 ≤2% 相对，校准场景用 F65–F68 的实测噪声 |
| `S` sequence | 事件顺序与 tick | 顺序相等，tick 容差 ±1 |

非有限浮点（`Infinity` / `NaN`，例如无上限的 `breakTorque`）在 canonical document 中写 `null`；两侧同为 `null` 视为相等，一侧为 `null` 一侧为数则判 FAIL。

## 6. 判定

- **PASS**：`E`/`C`/`T` 全等，`D` 在容差内，`S` 一致。
- **FAIL**：任一 `E`/`C`/`T` 不等，或 `S` 不一致。
- **UNMEASURED**：任一侧缺字段（不是 pass）。
- 报告输出 JSON pointer 路径与期望/实际值；最多列前 N 个差异。

## 7. 不在契约内

渲染、UI 文本/本地化、音频、成就/Game Center、存档、IAP。它们最多进 corpus metadata，不参与判定。

## 8. 语料

- 首批：oracle `bp-1.1.0-pc` 的沙袋关卡与对应数据集（1.1 的 `level → *_contraption` 映射尚待提取）。
- 每个 case 记录输入 hash；覆盖声明是 provenance，不是 verdict。
- 1.0 的 9 个沙袋关卡清单（F63）只作 1.0 语料，索引不能跨版本复用。

## 9. 与现有仪器的关系

| 仪器 | 新定位 |
|---|---|
| `globals` / `parts` / `gamedata` | 契约提取（L0 输入），值进 schema |
| `datasets` / `level_datasets` / `levels` | 语料索引与覆盖，不参与 verdict |
| `time_step` / `body_defaults` / `lifecycle` / `forces` / `rope_spring` | 契约提取与版本轴取证；不进 bench 裁决 |
| PigProbe（运行时） | oracle-side canonical dumper（待扩到 joint/collider/material） |
| 校准 harness | solver 语义基准，给 `D` 类容差定标 |

## 10. 候选接入

候选实现（BPLE、重写、任意分支）对同一 case 只需产出：

- `canonical.json`：本文件 §3 的 schema，`python tools/bench/validate.py <doc>` 必须 VALID；
- 可选 `trace.json`：`settle` / `drive` 的样本（§3.7）。

候选不需要是 Unity，也不需要与 oracle 同引擎；bench 用 `compare.py` / `compare_trace.py` 对照 oracle 的同一 case。

## 11. 未定项

- 重写侧的 body id 对齐规则（路径 vs 输入索引）。
- 跨物理引擎时 `settle`/`drive` 的容差如何按 case 定标。
- joint 创建顺序是否影响求解器结果（影响 `S` 类）。
- 是否需要把 layer collision matrix 纳入 globals。

## 12. 实现缺口（oracle-side dumper）

当前 PigProbe 只 dump `parts` 与 Rigidbody（mass/drag/y/vy/vx）。要满足 schema，还需：

| 缺口 | 来源 |
|---|---|
| joint 图（weld/hinge/spring/rope、anchor/axis/limits/breakForce） | 运行期遍历 `Contraption` 的关节对象；prefab 常量交叉核对 `bp-*-parts.json` |
| collider（shape/size/center/material/trigger） | 运行期 `Collider` 组件 + PhysicMaterial |
| material 数值 | `parts.py` 已提取，可直接并入 canonical doc |
| 稳定 id | part 路径或 dataset unit index；不能依赖运行时分配顺序 |
| globals | `globals.py` 已提取（TimeManager/PhysicsManager） |
| layer / collision matrix | 运行期 `LayerMask` 与 Physics 设置，待确认是否进契约 |