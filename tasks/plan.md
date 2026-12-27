# Plan — PigBaseline

gate: passed | mode=改造后做 | oracle=`oracle/bp-1.0.0-pc` (BadPiggies.exe sha256 e6784e87…) | criteria=`python tools/suite.py --only static` | round=18 | status=done | date=2026-12-27

## 范围

- 只做 L0（输入契约）+ L1（不变量）；不做 L2 轨迹。
- 版本轴只推进 1.X；Windows PC 为主基准，其他平台仅旁证。
- 不重构、不加功能、不迁移引擎；BPLE 与 2.X 内容不进基准链。
- GUI / 音频 / 渲染 / 存档 / 商业化不测量。

## Round 1

- [x] setup face-spaghetti 落点
- [x] 探针：`mainData` 全局物理设置
- [x] 探针：1.0 刚体默认值（IL）
- [x] 冻结 oracle manifest
- [x] 门禁三条全绿（含各自 selftest；append-only 检查 rc=0）
- [x] 版本轴：1.3.0 / 1.5.1 的 F08 / F09 预注册 claim

## Round 1 结果

- 固定步长 **0.02 s（50 Hz）**，solver **6**，`m_MaxAngularVelocity` **7**，gravity **−9.81**。
- 刚体默认值已从 IL 提取并冻结：BasePart `0.2 / 0.05 / 56`，Pig 低速 ramp，Balloon `2 / 0.5 / 48` 等。
- 1.0 有 108 个构建场景，其中 95 个关卡场景（52 个 `Level_*`、43 个 `test*`、5 个 Sandbox）。
- 下一轮：跑 1.3.0 / 1.5.1 的 globals 与 body defaults（F08/F09），再进碰撞体与材质。

## Round 2

- [x] 1.5.1 Windows：globals + body defaults
- [x] 1.3.0：Windows Crack DLL + Android APK 的 body defaults
- [x] 1.3.0 globals：用 Android 1.3 APK 旁证（Windows installer payload 未解包）
- [x] 修仪器：刚体接收者从 `rigidbody` 放宽到任意局部变量

结果：1.0 / 1.3 / 1.5.1 的 TimeManager 与 PhysicsManager 九个字段全同；8 类刚体默认值全同。引擎从 3.5.6f2 → 4.1.2f1（Android 1.3）→ 4.2.1f4（Windows 1.5.1）；关卡存储从 BuildSettings（1.0，95 个关卡场景）迁到 AssetBundles（1.3/1.5.1，BuildSettings 0 个关卡场景）。

未测：1.1.0 / 1.2.0 / 1.5.0。

## Round 3

- [x] 用 Advanced Installer `/extract` 解出 1.3.0 Windows 完整树（`9D1A059`）
- [x] 1.3.0 Windows globals + body defaults

结果：1.3.0 Windows 与 Android 同为 Unity `4.1.2f1`；TimeManager/PhysicsManager 与 1.0 相同；8 类刚体默认值相同；BuildSettings 20 个场景、0 个关卡场景。1.3 起关卡已进 AssetBundles。

## Round 4

- [x] 1.0 oracle 从站内 RePack RAR 恢复到 `oracle/bp-1.0.0-pc`（gitignored）
- [x] 244 文件与旧 manifest 逐项一致
- [x] 三个仪器的默认路径切到新 oracle

## Round 5

- [x] 统一 oracle 布局：`oracle/bp-1.0.0-pc`、`oracle/bp-1.3.0-pc`、`oracle/bp-1.5.1-pc`
- [x] 新增 `tools/oracle/`：registry、fetch、verify
- [x] 清单迁到 `docs/oracles/<id>.json`
- [x] 探针支持 `--oracle <id>`

## Round 6

- [x] `resources.assets` / `sharedassets0.assets` 可读性探针
- [x] MonoScript 映射与 `TypeTreeGenerator` 生成脚本树
- [x] GameData 阻塞点定位：`m_buttonStyle`（GUIStyle）

## Round 7

- [x] `tools/assets/parts.py`：33 个 Part prefab、24 个碰撞体、4 个 PhysicMaterial
- [x] fixture `tools/fixtures/bp-1.0-parts.json` + `--check` / `--selftest`
- [x] GameData 的四个关节强度浮点（F23）
- [ ] IL 施力公式（Engine/Fan/MotorWheel/Rocket/Bellows/TNT）

## Round 8

- [x] 用 1.0 的真实 `GUIStyle` 布局写 curated GameData parser
- [x] 取出关节强度 2.37 / 2.37 / 10 / 15
- [x] 固化 `tools/assets/gamedata.py` + fixture

## Round 9

- [x] 提取 Engine/Fan/MotorWheel/Rocket/Bellows/TNT 的 IL 公式与常量
- [x] `tools/il/forces.py`：6 个源码断言 + 8 组常量 + 17 个数值用例
- [x] `docs/coverage-domain.md` 的施力件升为 measured（公式 + 常量）

## Round 10

- [x] Spring：part/endpoint 常量、ConfigurableJoint 配置、无 breakForce
- [x] Rope：8 段/75°/0.5/100/1.05 公式
- [x] Rope 内容扫描：1.0 的 215 个资产/关卡文件里没有实例或 prefab
- [x] `tools/il/rope_spring.py` + fixture

## Round 11

- [x] 预注册：动力件驱动能否当跨运行判据。判据 = 同构建两次 150 步 trace 在 `compare_trace.py` 下 PASS；负例 = 去掉帧钉后必须 FAIL
- [x] `PigProbe` 加时间策略：`fps=` → `Time.captureFramerate` + `targetFrameRate` + `vSyncCount=0`（3.5.6 的 `UnityEngine.dll` 里有这三个 API）
- [x] `isolate=`：销毁场上其他 `Contraption` 的零件（菜单预览车是残留污染源）；`wait=` 固定开始帧
- [x] `tools/game/build_probe.py`：用 3.5.6 的 gmcs 重建 `PigProbe.dll`（可重跑）
- [x] 正负对照：三件套齐全 PASS（0 diff / 0 missing），跨 `targetFrameRate` 200/120 逐位一致；去 `fps` FAIL（5712 diffs）
- [x] `power_check.py` + `INIT` 钩子：把动力件的 `m_maximumForce`/`m_maximumSpeed` 对到 IL 公式与真实组件功率；两个数据集 PASS

结果：F84 / F85。动力件开关可以进 drive 层；施力件的数值面从 L2 升到 L3，逐步施力律仍 unmeasured。

## Round 12

- [x] 一键测试 `tools/suite.py`：static 19 条（门禁 + append-only）+ game 5 条（2 个 load、drive 正例、drive 负例、施力链）
- [x] 期望值外置：`tools/fixtures/suite-expectations.json` 由 `--write` 从探针运行录制（lvl60 9/9/9、ds-driving 20/30/21），`--check` 逐项比对
- [x] 负例按预期被拒：`drive-unpinned` 期望 FAIL，若变 PASS 整轮失败
- [x] 报告 `--json` + 退出码：0 全过、1 有 FAIL、3 有 SKIP（缺游戏/缺 Git Bash）

结果：跑一条命令就能覆盖静态仪器与 1.1 运行时 case；耗时 static ~13 s、game ~2.7 min。

## Round 13

- [x] 预注册：MotorWheel 的逐步施力律能否在运行时对拍；判据 = `|F| = thrust·maxF·sqrt(1−v·right/maxV)` 与游戏交给 PhysX 的力在 1e-4 内一致；负例 = 改坏 IL 常量后必须 FAIL
- [x] `pigpatch` 加 call-site 钩：在 `Rigidbody::AddForceAtPosition` 的实参处插入 `stloc/ldloc` 序列，取到力向量（新增 `PigProbe.Force`）
- [x] `tools/game/force_check.py`：复算公式 + ramp（`timer` 步进、`thrust=timer^0.4`），带 `--mutant` 与 `--selftest`
- [x] `pigpatch mutate`：`thrust-exponent`（0.4→0.45）与 `speed-exponent`（0.5→0.6）两个真实 IL 变异
- [x] suite 增加 `force-law`（必须 PASS）与 `mutant-detected`（两个变异都必须被判 FAIL，跑完按 sha256 还原）

结果：F86 / F87。MotorWheel 的逐步施力律闭合；负例从"关环境"升级为"改实现"。


## Round 14

- [x] 预注册：四类动力件的逐步律都能对拍；负例仍用真实 IL 变异
- [x] call-site 钩扩到 `Bellows`/`Rocket`/`FanPropeller`（Fan 取最后一个 `AddForceAtPosition`，跳过 rotor 回推分支）
- [x] `Force` 日志补 `since`/`fdir`/`m_boostForce`/`m_ignitionTime`/`m_boostDuration`/`m_boostEndDuration`/`m_forceDirection`
- [x] 输入原语 `touch=<idx|all>`：Bellows/Rocket 只有 `OnTouch` 才点火，`ActivateAllPoweredParts` 不够
- [x] `force_check.py` 按类分支、支持多日志；语料 C6（Rocket/MotorWheel）、`Level_05`（Bellows）、plane（Fan）
- [x] 发现并修正 F88：`rocket_factor` 的 clamp 原版没有
- [x] `pigpatch mutate` 加 `bellows-window`（0.5→0.45），三个变异全部被判 FAIL

结果：F88 / F89，施力件只剩 Fan 的 Left/rotor 分支未测。

## Round 15

- [x] 预注册：RESET 与质量守恒能当判据；负例沿用真实 IL 变异模式
- [x] `reload=<step>`：调 `GameManager.ReloadCurrentLevel`，重建后 `StartContraption` 再触发 → 第二次 dump（`canonical2.json`）
- [x] `stop=<step>`：`StopContraption` + 质量日志；`Object.Destroy` 延迟一帧，补测放在下一固定步
- [x] suite `lifecycle`：reset 用 `compare.py`（PASS）+ stop 的残留/mass 断言，期望值进 `suite-expectations.json`
- [x] 记录：reload 后 trace 的 contraption 绑定不稳定（parts=7/9 两套），等价判定只用 canonical

结果：F90。生命周期从 partial 升到 measured（出界清理仍是 0 命中）。

## Round 16

- [x] 金样本：lvl60 与 ds-driving 的完整 canonical 入 `tools/fixtures/`，suite 用 `compare.py` 逐项比（C/T 类）
- [x] load 层负例：`pigpatch mutate body-drag`（`BasePart::EnsureRigidbody` 的 0.2→0.25），金样本比较必须 FAIL 并按 hash 还原
- [x] `--write` 同时记录计数与金样本；`load-mutant` 用例进套件

结果：F91。契约回归从"只比条数"升级为"比完整文档 + 有必须失败的负例"。

## Round 17

- [x] 预注册 F103：TNT 爆炸的 `Rigidbody::AddForce` 实参与 1.1.0 公式（含 mass<0.1 分支、factor=1/子碰撞体数）
- [x] `PigProbe.TntForce` 钩 + `pigpatch` 的 `FactorForceHooks`（把 `AddExplosionForce` 的 `ldarg.2` forceFactor 一起传入）
- [x] `force_check.py` TNT 分支：`fv = factor·m_explosionImpulse/max(d,1)^1.5·k(mass)·normalize(delta)`、`Vector3.Normalize` 的 1e-5 零阈值、`--require-class` 与 TNT selftest 行
- [x] `forces.tnt_impulse` 加 1.1.0 的 `mass≤0.1 → ×mass` 分支（播放器相等时 `<` 为真，F103）
- [x] suite `force-law` 加 `tnt` 段（`Flying_Propeller_Balloons_TNT --touch 9`）；`mutant-detected` 加 `tnt-exponent`（`Mathf.Pow` 1.5→1.25）

结果：F103。TNT 的逐步施加律闭合：`force-law` 九段 116,964 行 PASS，六个 IL 变异（含 `tnt-exponent`）全部 DETECTED。

## Round 18

- [x] 预注册 F104：1.1.0 的 Umbrella / PoweredUmbrella `FixedUpdate` 四个 `AddForce*` 调用点在运行时按 IL 公式复算（开伞阻力 `sign·k·|v_rel·dir|²`、±60 clamp；`m_enabled` 时 `m_maximumForce·up` / `−0.2·m_maximumForce·up`），负例 = 真实 IL 变异必须 DETECTED
- [x] `PigProbe`：`ForceSite`/`ForceSiteAt`（4 个调用点带 site）+ `WindInput`（入口 WindVelocity 快照）+ `touch2=`（第二次 OnTouch）；`pigpatch` 的 `SiteForceHooks`/`WindSnapshotHooks` 按签名弹栈取参（不依赖 op_Multiply）
- [x] `forces.py`：新增 9 个 IL 方法序列（Umbrella/PoweredUmbrella `FixedUpdate`+`InitializeEngine`、Tail/Wings `FixedUpdate`+`Start` 曲线、WindArea）+ 2 个 OPTIONAL_CHECKS（TNTBox::AddExplosionForce、Frame::FixedUpdate）+ 7 个数值用例；`force_check.py` 新分支与 selftest（Tail/Wings 容差 5e-3/1e-2）
- [x] suite `force-law` 加 `umbrella`（`Driving_2xEEngine_Umbrella --touch 13 --touch2 30,13`）与 `wings`（`Flying_Wings_TNT`）两段；`mutant-detected` 加 `umbrella-drag`/`wings-lift-curve`/`tail-angle-offset`；static 加 `il-forces-1.1`
- [x] 预注册 F105：Tail / Wings 升力（`v_rel = v − WindVelocity`、攻角符号、`ResponseCurve.Get`、`liftConstant·|v_rel|²·coef·Cross(forward, v̂)`、100 clamp）运行时逐行 PASS
- [x] 预注册 F106：TNTBox 爆炸律 IL 锁 + checker 分支（运行时未触发 → unmeasured + 回流条件：能撞到 TNTBox 的关卡/摆位路径）
- [x] 预注册 F107：WindArea / Frame 施力律 IL 锁（运行时 unmeasured：探针 `--indices` 不走 `SetGameState(Running)`、WindArea 不在出生车触发区；Frame 需 Water trigger）
- [x] 预注册 F108：JetEngine / Effector 在 1.1.0/1.2.0/1.3.0/1.5.1 关卡场景 0 实例 → `unmeasured` + 回流条件

结果：F104–F108。Umbrella/PoweredUmbrella（site 0/1/2/3 全分支）与 Tail/Wings 升力在 1.1.0 运行时闭合：`force-law` 十一段 189,812 行 PASS，`mutant-detected` 九个真实 IL 变异全 DETECTED；TNTBox/WindArea/Frame 运行时与 JetEngine/Effector 记为 unmeasured 并带回流条件。
