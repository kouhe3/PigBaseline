# as-built SPEC — 1.0 原版物理（L0/L1）

> 基座：`b2b13bc0b`（PigBaseline）· 被测面：物理域 · oracle：`bp-1.0.0-pc`（Unity 3.5.6f2）
> 本文件只收 `docs/facts.md` 里 `已证` 的行；数字与判据一一回指 fact id。出现「应该/计划」即说明写错种类。

## 1. 定义域

| 项 | 值 |
|---|---|
| 被测程序集 | `oracle/bp-1.0.0-pc/BadPiggies_Data/Managed/Assembly-CSharp.dll`（471,552 字节，sha256 见 `docs/facts.md` F05 链路） |
| IL 基座 | `ilspycmd 10.1.1.8388 -il` 整库转储：121,197 行 / **2,142** 个 `Class::Method` 块（缓存 `probe/out/il/Assembly-CSharp-d37b9bf7.il`） |
| 数据基座 | `mainData`（TimeManager / PhysicsManager / BuildSettings / GameData）、`sharedassets0.assets`（33 个 `Part_*` prefab）、215 个 sharedassets/level 文件（Rope 扫描） |
| 引擎校准 | Unity 3.5.6f4 校准 player（`tools/unity/calibration`）：`v ← (v + g·dt)·(1 − drag·dt)`，drag 10 终速 −0.7848 m/s（F65）；游戏本体是 3.5.6f2，工具链是 f4 | 阻尼/终速应按离散式算 |
| 版本轴旁证 | `bp-1.1.0-pc`（3.5.6f4，281 文件）、`bp-1.2.0-pc`（3.5.6f4，360）、`bp-1.3.0-pc`（4.1.2f1，2,793 方法）、`bp-1.5.0-pc`（4.2.1f4，88）、`bp-1.5.1-pc`（4.2.1f4，3,219）；物理 IL diff 见 F58（1.5.0→1.5.1 零差异） |
| 不用作基座 | BPLE（2.3.6 的 mod 层，F73；F06 的 2.4.x 推断作废）；PigForge 参考工程（仅 L1 对照） |
| 等级口径 | F38：`L2` = 自有工具读取/解析游戏产物；`L3` = 运行游戏或安装器 |

## 2. 可复现现状

```bash
python tools/il/ilcode.py --selftest                    # SELFTEST OK（方法块切分 + 数值精确匹配）
uv run --no-project --with UnityPy python tools/assets/globals.py --check   # PASS globals
python tools/il/time_step.py --check --selftest         # PASS time step (2142 methods, no fixedDeltaTime write)
python tools/il/body_defaults.py --check --selftest     # PASS body defaults
python tools/il/forces.py --check --selftest            # PASS forces (17 cases)
uv run --no-project --with UnityPy python tools/il/rope_spring.py --check --selftest  # PASS rope/spring
python tools/il/lifecycle.py --check --selftest         # PASS lifecycle (6 bodies at StartContraption)
uv run --no-project --with UnityPy --with TypeTreeGeneratorAPI python tools/assets/parts.py --check  # PASS parts (33 prefabs)
uv run --no-project --with UnityPy python tools/assets/gamedata.py --check  # PASS gamedata (end 0x1d8)
python tools/oracle/verify.py --all                     # PASS 244 / 67 / 88 files
```

实测数字（全部来自 IL 指令或资源解析，非反编译 C# 文本）：

| 域 | 数字 | fact |
|---|---|---|
| Tick | `Fixed Timestep 0.019999999552965164`、`Maximum Allowed 0.05000000074505806`、`TimeScale 1.0` | F01 |
| 全局物理 | gravity y `−9.8100004196167`、bounce `2.0`、sleep `0.009999999776482582`、maxAngular `7.0`、minPenetration `0.0010000000474974513`、solver `6` | F02 |
| 时间写点 | 2,142 个方法中 `Time::set_fixedDeltaTime` **0** 命中；`Time::set_timeScale` 仅 `GameTime::Pause` 两处，常量 `0 / 1` | F07/F43 |
| 刚体默认值 | BasePart `0.2/0.05/56`；Balloon `2/0.5/48`；KingPig `0.5/1`；Pig `0.2/0.05/56` + 低速斜坡 `0.2+2.5×(1−|v|)`；Sandbag `1/10/56`；Tail `1/0.2/56`；Wings `1/0.2/56`；FanPropeller angularDrag `1` 或 `1000` | F03/F41 |
| prefab | 33 个 `Part_*`、24 个碰撞体（Box 21 / Sphere 2 / Capsule 1）、4 个 PhysicMaterial、**0/33** 自带 `Rigidbody`；预置车 123 个 `ContraptionDataset` 数据集 / 1,301 件（沙袋在 10 个数据集，Rope 0） | F18/F19/F20/F50/F55/F56 |
| 关节 | 强度 `2.37 / 2.37 / 10 / 15`；`breakForce = a + b`（IL `Contraption::AddFixedJointBetweenParts`） | F23/F26 |
| 施力件 | 功率因子 `min(ratio,10)^0.585`（ratio>1）/ `ratio^0.75`；Fan `pf^0.75`、`maxSpeed=pf·default`、`maxForce=force·pf`、`maxRot=1000·pf(+700)`；MotorWheel `maxSpeed=15·pf`、`t^0.4`、`√(1−v/vmax)`；Rocket 线性衰减；Bellows `1−u²`、`Lerp(1,0.3)`；TNT `^1.5`、`mass<0.4` 修正 | F27–F33 |
| 弹簧 | joint x/z/angular Locked、y Limited=1、limit 0、spring 30、bounciness 0、无 breakForce | F34 |
| 绳索 | 8 段、75°、间距 0.5、`nominal=0.5×(joints+1)`、阈值 `1.05×nominal`、力 `(1+total−nominal)×100×Δp`；1.0 内容里 Rope 组件 0、`Part_Rope*` 0 | F35/F36 |
| 气球 | prefab `m_force 11.5 / m_maximumSpeed 10`、numberOfBalloons 1/2/3；自身 `mass 0.1 / drag 2 / angularDrag 0.5 / constraints 48`、SphereCollider r 0.5；SpringJoint `spring 100 / damper 10 / maxDistance=Random(0.8,1.2)×d(+0.3)`、anchor `up×−0.5` | F44 |
| 沙袋 | `Drop` 一次性冲量：connectedBody `+5·up`、自身 `−4·up`；`mass 1.1 / drag 1 / angularDrag 10 / constraints 56`；Initialize 补 SphereCollider `r 0.13 / center (0,−0.1,0)` 与 SpringJoint `spring 100 / damper 10 / minDistance 0 / maxDistance 0.5·0.55·0.65 / anchor up×0.5` | F46 |
| 生命周期 | `BasePart::EnsureRigidbody` 4 个调用点（`Contraption::StartContraption` 6 处）；`Update` 以 `m_running` 为门；`StopContraption` 销毁全部部件并清 `m_running`；`AddComponent<Rigidbody>` 7 处、`AddComponent<*Collider>` 3 处 | F47/F49 |

## 3. 判据

每条 = `<command> → <期望输出>`；lane 名即台账的域。

| lane | 判据形态 | 规模 | fact |
|---|---|---|---|
| tick | `globals.py --check` → `PASS globals`；`time_step.py --check` → `PASS time step (2142 methods, no fixedDeltaTime write)` | 2 条 | F01/F02/F07 |
| body defaults | 8 类 × 3 setter 的立即数 == fixture；`Pig::FixedUpdate` 斜坡序列命中 | 24 个常量 + 1 条序列 | F03/F41 |
| prefab | `parts.py --check` → `PASS parts (33 prefabs)`；Balloon 5 个字段逐 prefab 相等；`counts.rigidbody_prefabs == 0` | 33 prefab / 3 Balloon | F18–F21/F44/F50 |
| joint | `forces.py --check` 的 `AddFixedJointBetweenParts` 序列（2×GetJointConnectionStrength → add → set_breakForce） | 1 个方法 | F26 |
| forces | `forces.py --check` → `PASS forces (17 cases)`；11 个方法序列 + 8 组常量 | 17 用例 | F27–F33 |
| spring | `rope_spring.py --check` → `PASS rope/spring`；9 个 setter 常量 == 期望，且 Spring 内无 `set_breakForce` | 2 个方法 | F34 |
| rope | 同上；3 个方法序列（Create/Start/FixedUpdate）+ 内容扫描 215 文件 0 命中 | 3 个方法 | F35/F36 |
| lifecycle | `lifecycle.py --check` → `PASS lifecycle (6 bodies at StartContraption)`；`EnsureRigidbody` 调用点 4 个、`AddComponent<Rigidbody>` 7 个、`AddComponent<*Collider>` 3 个，三项白名单逐项相等 | 2 个方法 + 全库调用点 | F47/F49 |
| versions | `body_defaults.py --oracle <id> --json` 与 1.0 fixture 逐类相等（1.1.0 / 1.2.0 / 1.3.0 / 1.5.0 / 1.5.1 全等）；`globals.py --oracle <id>` 的 9 个全局字段同样全等 | 8 类 × 5 版本 + 9 字段 | F09/F42/F51/F53 |
| 仪器自证 | 每个仪器 `--selftest` 含一条「改常量必红」负例（forces 改 0.585、rope 改 0.5/30、body 改 2.5、time_step 改 0.5、lifecycle 改 0.2） | 5 个仪器 | F39/F40/F43 |

## 4. 不可判项 + 回流条件

| 项 | 为什么现在不可判 | 回流条件 |
|---|---|---|
| Rope 运行时行为 | 1.0 内容里没有 Rope 实例或 prefab（F36），1.0 的 90 个有车关卡也 0 引用（F63）；1.1.0+ 的 sharedassets0 里有 `Rope` prefab（F54），但未观测其运行时创建 | 在 1.1.0 关卡里实机确认 Rope 被创建并录状态 |
| 出界/掉落清理 | 1.0 IL 无出界销毁路径（F48），且无运行时观测通道 | 用 F63 的 9 个沙袋关卡做运行时观测 |
| RESET 与质量守恒 | 需要运行时状态序列（日志/断点） | 接入真机日志或断点；L3 通道 |
| 任何「玩家可见」结论 | 无实机通道，最高只到 L2 | 需要 L4 观测 |
| 关节断裂语义 | —（F66 已测：breakForce 是冲量阈值，等效持续力 = breakForce/dt） | — |
| 弹簧几何 | 校准几何与原版 prefab 的 anchor 不同（F68），只有方向性 | 按 F34 重建锚点后重测 |
| 1.3+ 的 GameData（关节强度） | 1.3.0 起用 1.0 布局解析失败；Extreme 在 1.2.0 已从 15 改为 18，后续版本未知 | 按各版本 GUIStyle 布局重解 GameData |

## 5. 失效条件

以下任一漂移即作废本文件，按新基座另起一份（旧件置「过期」，不原地改数字）：

- `oracle/bp-1.0.0-pc` 任一副本文件哈希变化（`verify.py --all` 报 FAIL）——所有数字重测。
- `Assembly-CSharp.dll` 的 sha256 变化（IL 缓存键随之变化，方法计数与序列全部重验）。
- `ilspycmd` 版本变化：IL 文本格式与 `ldc.r4` 打印格式可能改变，需重跑全部 `--selftest`。
- `tools/fixtures/bp-1.0-*.json` 被改写（fixture 是判据的一半，改动即判据变更）。
- 台账中任一被本文件引用的 fact 行被置 `过期` / `已证伪`。