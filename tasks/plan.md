# Plan — PigBaseline

gate: passed | mode=改造后做 | oracle=`oracle/bp-1.0.0-pc` (BadPiggies.exe sha256 e6784e87…) | criteria=`uv run --no-project --with UnityPy python tools/assets/globals.py --check` + `python tools/oracle/verify.py --all` + `python tools/il/body_defaults.py --check` + `uv run --no-project --with UnityPy --with TypeTreeGeneratorAPI python tools/assets/parts.py --check` + `uv run --no-project --with UnityPy python tools/assets/gamedata.py --check` + `python tools/il/forces.py --check` + `uv run --no-project --with UnityPy python tools/il/rope_spring.py --check` + `python tools/game/power_check.py --selftest` | round=11 | status=done | date=2026-12-04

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

