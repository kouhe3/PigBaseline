# 1.X 版本矩阵（稀疏）

规则：缺格写 `unmeasured`，不用相邻版本插值；Windows PC 是主基准，其他平台只作旁证。
`来源` 记录 RePack / Crack，不把第三方打包当作官方镜像。

| 版本 | 平台 | 引擎 | 产物 | 本地状态 | 来源 | 物理轴可用 |
|---|---|---|---|---|---|---|
| 1.0.0 | Windows | 3.5.6f2 | 站内 RePack RAR；副本 `oracle/bp-1.0.0-pc` | manifest 244 文件 PASS；globals + body 已测 | RePack by KloneB@DGuY | 是（主基准） |
| 1.1.0 | Windows | 3.5.6f4 | RAR → Advanced Installer `/extract` | `oracle/bp-1.1.0-pc`；manifest 281 文件 PASS；globals + body 已测 | 4pda 集合（含 Crack 目录，已 drop） | 是 |
| 1.2.0 | Windows | 3.5.6f4 | RAR → Advanced Installer `/extract` | `oracle/bp-1.2.0-pc`；manifest 360 文件 PASS；globals + body 已测 | 4pda 集合（含 Crack 目录，已 drop） | 是 |
| 1.3.0 | Windows | 4.1.2f1 | installer（Advanced Installer）+ zip | 副本 `oracle/bp-1.3.0-pc`；globals + body 已测 | 第三方 zip + 官方 installer | 是 |
| 1.5.0 | Windows | 4.2.1f4 | RAR → NSIS Setup.exe | `oracle/bp-1.5.0-pc`；manifest 88 文件 PASS；globals + body 已测 | RePack by KloneB@DGuY | 是（27 场景，关卡在 AssetBundles） |
| 1.5.1 | Windows | 4.2.1f4 | RAR；Setup 已解包 | 副本 `oracle/bp-1.5.1-pc`；globals + body 已测 | RePack by KloneB@DGuY | 是 |
| 1.0.0 / 1.1.0 / 1.2.0 / 1.4.0 | Android | 未测 | APK（站内） | 未下载 | 4pda 集合 | 未测 |
| 1.3.0 | Android | 4.1.2f1 | APK（已下载） | globals + body 已测 | 4pda 集合 | 旁证 |
| 1.5.0 / 1.5.2 / 1.5.3 | Android | 未测 | APK（站内） | 未下载 | 4pda 集合 | 仅旁证 |
| iOS / iPad / WP8 | 其他 | 未测 | 目录（站内） | 未盘点 | 4pda 集合 | 未测 |

已知事实：1.0 是 Mono + Unity 3.5.6f2；1.1.0/1.2.0 是 Mono + 3.5.6f4；1.3.0 Windows/Android 都是 Mono + 4.1.2f1；1.5.0/1.5.1 Windows 是 Mono + 4.2.1f4；2.4.3314 是 IL2CPP + Unity 2020.3.39f1。2.X 不进入本轮 1.X 轴。
所有 Windows 副本都在 gitignored 的 `oracle/<id>/`；获取与校验见 `docs/oracles.md`。

PC 的 IL 轴：`globals`/`body_defaults`/`parts`/`gamedata`/`datasets` 与 `method_diff` 之外，`time_step`/`lifecycle`/`forces`/`rope_spring` 也已支持 `--oracle <id>`。六版本的通过/漂移见 F69–F72（`time_step` 六版本全过；`lifecycle` 1.3+ 新增入口；`forces` 1.5 仅受体形式变化；`rope_spring` 仅 1.0 锁通过）。

运行时基准（L3）用 **1.1.0（3.5.6f4）**：与本机 3.5.6f4 校准器同版，且 f2→f4 的同数据 A/B 未见可测物理差异（F75/F76）。1.0.0 继续作静态/数据提取的默认 oracle。Windows PC 止于 1.5.1；2.x 为 IL2CPP，不进入 IL 轴（F77）。

