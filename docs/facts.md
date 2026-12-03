# Facts — PigBaseline

等级：`L1` 猜测 / `L2` 静态证据（记录、文档）/ `L3` 可重放实测 / `L4` 实机观察。
状态：`待证` / `已证（机制）` / `已证（行为）` / `已证（现象）` / `已证伪` / `过期` / `快照`。
一行一 claim；`已证` 必须带限定词。

| id | claim | 等级 | 出处 | 状态 | 影响 |
|---|---|---|---|---|---|
| F01 | 1.0 PC 的 TimeManager `Fixed Timestep = 0.019999999552965164`（50 Hz），`Maximum Allowed Timestep = 0.05000000074505806`，`m_TimeScale = 1.0` | L3 | `uv run --no-project --with UnityPy python tools/assets/globals.py --check`；`mainData` TimeManager | 已证（机制） | 所有每 tick 力/阻尼换算 |
| F02 | 1.0 PC 的 PhysicsManager：重力 y = `-9.8100004196167`，`m_BounceThreshold = 2.0`，`m_SleepVelocity = 0.009999999776482582`，`m_SleepAngularVelocity = 0.009999999776482582`，`m_MaxAngularVelocity = 7.0`，`m_MinPenetrationForPenalty = 0.0010000000474974513`，`m_SolverIterationCount = 6` | L3 | 同上，`mainData` PhysicsManager | 已证（机制） | L0/L1 物理契约 |
| F03 | 1.0 PC 的刚体默认值：BasePart `drag 0.2 / angularDrag 0.05 / constraints 56`；Balloon `2 / 0.5 / 48`；KingPig `0.5 / 1`（继承 constraints）；Pig `0.2 / 0.05 / 56`，低速时 drag 与 angularDrag 都走 `0.2+2.5×(1−|v|)` 斜坡；Sandbag `1 / 10 / 56`；Tail `1 / 0.2 / 56`；Wings `1 / 0.2 / 56`；FanPropeller 仅覆写 angularDrag `1` 或 `1000` | L3 | `python tools/il/body_defaults.py --check`；IL 反编译 `BasePart.cs:593-598`、`Balloon.cs:94-97`、`KingPig.cs:78-79`、`Pig.cs:186-190`、`Sandbag.cs:85-88`、`Tail.cs:53-56`、`Wings.cs:80-83`、`FanPropeller.cs:140,146` | 已证（机制） | 刚体默认值域 |
| F04 | 1.0 PC 的 BuildSettings 共 108 个场景，其中 95 个 `Scenes/Levels/`：目录分组 Episode_1 36（含 Sandbox 5）、Episode_2 36、Episode_1_2_Cave 18、Episode_1_2_Sandbox 5；名字分组 `Level_*` 52、`test*` 43 | L3 | `globals.py` 的 `scenes` 字段；`mainData` BuildSettings | 已证（机制） | 版本/内容边界 |
| F04b | `Level_*` 与 `test*` 哪些进入战役关卡列表尚未测 | L1 | 待读 `Episode1LevelSelection` / 关卡选择数据 | 待证 | 战役关卡数 |
| F05 | Oracle 身份：1.0 PC RePack（KloneB@DGuY），Unity `3.5.6f2`；244 个文件的哈希见 `docs/oracles/bp-1.0.0-pc.json`，当前副本在 `oracle/bp-1.0.0-pc` | L3 | `python tools/oracle/verify.py --all` | 已证（机制） | 基准冻结 |
| F06 | BPLE 不是基准：BPLE 684 类，2.4.3314 元数据覆盖其中 489 类；1.0 仅 257 类。BPLE 是 2.4.x 后期版本加 mod 层 | L2 | 会话内类集对比（`Assembly-CSharp` 目录 vs `global-metadata.dat`） | 已证（现象） | 排除 BPLE 出基准链 |
| F07 | 1.0 运行期不改固定步长：全代码无 `fixedDeltaTime =` 赋值；`GameTime.cs:43,47` 只把 `Time.timeScale` 在 0/1 间切换 | L3 | `grep -rn "fixedDeltaTime\\s*="`、`grep -rn "Time.timeScale"`（`probe/out/il`） | 已证（机制） | F01 的 50 Hz 在运行时成立 |
| F08 | 1.5.1 Windows：Unity `4.2.1f4`；固定步长 `0.02`、Maximum Allowed `0.05`、solver `6`、maxAngular `7`、gravity `−9.81`、bounce `2`、sleep `0.01` 与 1.0 相同 | L3 | `globals.py --oracle bp-1.5.1-pc --json` | 已证（机制） | 版本轴物理 delta |
| F09 | 1.3.0 的 8 类刚体默认值与 1.0 相同；Windows 原版 DLL（616,448 字节）、Crack DLL（614,912 字节）、Android APK DLL 三份给出同一组值 | L3 | `body_defaults.py --oracle bp-1.3.0-pc --json`；Crack/Android DLL 各跑一次 | 已证（机制） | 版本轴物理 delta |
| F10 | 1.5.1 的 BuildSettings 只有 27 个场景、0 个 `Scenes/Levels/`；关卡已改由 AssetBundles 承载 | L3 | `globals.py --oracle bp-1.5.1-pc` 的 `scenes` 字段 | 已证（机制） | 关卡存储迁移 |
| F11 | Android 1.3.0：Unity `4.1.2f1`；TimeManager/PhysicsManager 的 9 个字段与 1.0 相同；BuildSettings 20 个场景、0 个关卡场景 | L3 | `globals.py --main-data <Android 1.3 mainData> --json`（Android APK 提取；未入 oracle） | 已证（机制） | 跨平台旁证 |
| F12 | 跨 1.0 Windows、1.3.0 Windows/Android、1.5.1 Windows，`Fixed Timestep`、`Maximum Allowed Timestep`、`TimeScale`、gravity、bounce、sleep 速度、maxAngular、minPenetration、solver 迭代数全部未变 | L3 | F01/F02/F08/F11/F14 的并集 | 已证（机制） | 物理全局参数冻结 |
| F13 | 1.3/1.5.1 的 `EnsureRigidbody` 用局部变量接收 Rigidbody（`val` / `m_rigidBody`），不是 `base.rigidbody`；探针必须匹配任意接收者 | L3 | `probe/out/il13/BasePart.cs:674-683`、`probe/out/il151/BasePart.cs:786-795` | 已证（机制） | 仪器表达力 |
| F14 | 1.3.0 Windows（Advanced Installer `/extract` 解出）：Unity `4.1.2f1`；TimeManager/PhysicsManager 与 1.0 相同；BuildSettings 20 个场景、0 个关卡场景 | L3 | `globals.py --oracle bp-1.3.0-pc --json` | 已证（机制） | 版本轴物理 delta |
| F15 | 1.3.0 安装器是 Advanced Installer；`BP_1.3.0.exe /extract` 无需安装即可释放完整文件到工作目录下的随机子目录（本次 `9D1A059`） | L3 | `Start-Process -ArgumentList /extract`；解出树含 `BadPiggies_Data/mainData` | 已证（机制） | 版本获取 |
| F16 | 1.0 oracle 从站内 RePack RAR 恢复到 `oracle/bp-1.0.0-pc`；244 个文件与旧 manifest 逐项一致 | L3 | `7z x` NSIS `Setup.exe` → `oracle/bp-1.0.0-pc`；`python tools/oracle/verify.py --all` | 已证（机制） | oracle 搬迁无漂移 |
| F17 | 所有绿色版 oracle 统一放在 gitignored 的 `oracle/<id>/`；registry 记录 URL/archive sha256/获取方式，`docs/oracles/<id>.json` 记录逐文件哈希，`verify.py --all` 是门禁 | L3 | `tools/oracle/registry.json`、`docs/oracles/`、`python tools/oracle/verify.py --all` | 已证（机制） | oracle 工作流 |
| F18 | 1.0 的 Part prefab 在 `sharedassets0.assets`：33 个 `Part_*`、254 个 MonoScript；`TypeTreeGenerator` 可从 Managed DLL 生成脚本树并解析 Part 字段 | L3 | `uv run --no-project --with UnityPy --with TypeTreeGeneratorAPI python tools/assets/parts.py --check` | 已证（机制） | 资产提取 |
| F19 | 33 个 Part prefab 的脚本类分布：Balloon 3、Bellows 1、CartWheel 3、Engine 3、FanPropeller 3、Frame 2、KingPig 1、MotorWheel 1、Pig 1、PoweredUmbrella 1、Rocket 4、Sandbag 3、Spring 1、TNT 1、Tail 2、Umbrella 1、Wings 2；碰撞体 24 个（Box 21 / Sphere 2 / Capsule 1） | L3 | `tools/fixtures/bp-1.0-parts.json` | 已证（机制） | 碰撞体域 |
| F20 | 1.0 的 4 个 PhysicMaterial：`Contraption_PhysMat` dyn .7 / static .5 / bounce 0 / combine (0,0)；`Contraption_WheelFriction_PhysMat` .025 / 0 / 0 / (2,2)；`Contraption_WoodenWheelFriction_PhysMat` .05 / 0 / 0 / (2,2)；`Pig_PhysMat` .3 / .1 / .5 / (0,3) | L3 | `tools/assets/parts.py --json` | 已证（机制） | 材质域 |
| F21 | Part 字段可解析：Engine `m_enginePower 150 / m_mass 1`；Fan `m_powerConsumption 30 / m_mass 0.5`；MotorWheel `100 / 1`；TNT mass 1；Frame mass 1；Pig mass 1；Sandbag mass 1.1；Spring mass 0.3；关节枚举逐件可取 | L3 | `tools/fixtures/bp-1.0-parts.json` | 已证（机制） | 施力件/关节 |
| F22 | 用 `TypeTreeGenerator` 生成的树读 GameData（path_id 2507）在 `m_buttonStyle` 处失败：`EOFError read_str out of bounds` | L3 | `GameData` + 生成的树 | 已证（现象） | GameData 阻塞 |
| F23 | 1.0 GameData 的关节强度：Weak `2.369999885559082`、Normal `2.369999885559082`、High `10.0`、Extreme `15.0`；没有 HighlyExtreme；`m_ghostFeatureEnabled = false` | L3 | `uv run --no-project --with UnityPy python tools/assets/gamedata.py --check` | 已证（机制） | 关节断裂阈值 |
| F24 | 1.0 的 `GUIStyle` 序列化布局与现代生成树不同：没有 `m_RichText`，额外有 `m_ClipOffset`，字段顺序也不同；必须用 1.0 自己的布局解析 | L3 | `probe/out/il100` 的 `UnityEngine.GUIStyle` 字段 + raw 偏移 | 已证（机制） | GameData 解析 |
| F25 | `tools/assets/gamedata.py` 按 1.0 布局解析 raw：结束偏移 `0x1d8`，12 个引用与 GameData 的 particles/font 等一致 | L3 | `tools/assets/gamedata.py --check` | 已证（机制） | 仪器 |
| F26 | 1.0 的关节断力 = 两端各自的 `GetJointConnectionStrength` 之和（`breakForce = a + b`，随后写入 FixedJoint.breakForce） | L3 | `probe/out/il100/Contraption.cs:1097-1100` | 已证（机制） | 关节判据 |
| F27 | 1.0 的引擎功率因子：`ratio = enginePower / (Σ consumption − 0.9×离地动力轮消耗)`；`ratio > 1` 时 `min(ratio,10)^0.585`，否则 `ratio^0.75` | L3 | `probe/out/il100/Contraption.cs:278-306`；`tools/il/forces.py --check` | 已证（机制） | 动力系统 L0 |
| F28 | 1.0 的 Fan/Propeller：`pf>1` 时先 `pf^0.75`；`maxSpeed = pf×m_defaultSpeed`，`maxForce = m_force×pf`，`maxRotation = 1000×pf (+700)`；超过 maxSpeed 后力按 `F/(1+v−vmax)` 衰减 | L3 | `probe/out/il100/FanPropeller.cs:93-100,160-198`；`forces.py --check` | 已证（机制） | 风扇/旋翼 |
| F29 | 1.0 的 MotorWheel：`maxForce = m_force×pf`，`maxSpeed = 15×pf`；推力斜坡 `t^0.4`；接地时 `F = thrust×maxForce×sqrt(1−v/vmax)`，方向为 `Cross(normal, +z)` | L3 | `probe/out/il100/MotorWheel.cs:84-86,157-180`；`forces.py --check` | 已证（机制） | 动力轮 |
| F30 | 1.0 的 Rocket：`t=Time.time−start`；`t<ignition` 不出力；boost 期间因子 1；结束段线性衰减 `1−(t−ignition−duration)/end`；`F = factor×m_boostForce`，再按速度限幅 | L3 | `probe/out/il100/Rocket.cs:159-221,224-236`；`forces.py --check` | 已证（机制） | 火箭 |
| F31 | 1.0 的 Bellows：前 0.5 s `u=1−t/0.5`，`factor=1−u²`，`F=factor×m_boostForce`；周期 1.1 s；压缩比例 `Lerp(1,0.3)` | L3 | `probe/out/il100/Bellows.cs:57-77,95-113`；`forces.py --check` | 已证（机制） | 风箱 |
| F32 | 1.0 的 TNT：相对速度 > `m_triggerSpeed` 触发；半径 `m_explosionRadius`；每目标 `forceFactor=1/子碰撞体数`，`impulse=forceFactor×m_explosionImpulse/max(d,1)^1.5`；质量 <0.4 时再乘 `mass/0.4` | L3 | `probe/out/il100/TNT.cs:50-116`；`forces.py --check` | 已证（机制） | TNT |
| F33 | 施力公式仪器锁定：6 个源码文件的关键表达式 + 8 组 prefab 常量 + 17 个数值用例；数值仅为公式回归，不是原版运行时观测 | L3 | `python tools/il/forces.py --check` / `--selftest` | 已证（机制） | 施力件 L0 |
| F34 | 1.0 Spring：part mass 0.3；endpoint mass 1.0 / drag 0 / angularDrag 0.05 / constraints 56 / BoxCollider 0.7×0.2×1.0、center (0,−0.4,0)、Contraption_PhysMat；ConfigurableJoint x/z/angular Locked、y Limited、limit 0、spring 30、bounciness 0；**没有 breakForce** | L3 | `probe/out/il100/Spring.cs:35-70`；`tools/il/rope_spring.py --check` | 已证（机制） | 弹簧 L0 |
| F35 | 1.0 Rope 代码：8 段、±75°、间距 0.5、hinge 轴 forward、根 body kinematic；`nominal = 0.5×(joints+1)`，总长 > `1.05×nominal` 时两端加 `(1+total−nominal)×100×Δp` | L3 | `probe/out/il100/Rope.cs:8-90`；`rope_spring.py --check` | 已证（机制） | 绳索 L0 |
| F36 | 1.0 构建内容里没有 Rope 实例或 `Part_Rope*` prefab：扫描 215 个 sharedassets/level 文件，Rope 组件 0、Part_Rope 0；`PartType.Rope = 30` 只是未使用的枚举 | L3 | `tools/il/rope_spring.py` 的 `files_scanned/rope_components/part_rope` | 已证（现象） | 绳索内容边界 |
| F37 | rope_spring 仪器：Rope/Spring 源码断言 + Spring prefab/endpoint 常量 + Rope 内容扫描；Rope 的运行时行为记 `unmeasured` | L3 | `python tools/il/rope_spring.py --check` / `--selftest` | 已证（机制） | 仪器 |

