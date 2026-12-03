# 1.X 版本矩阵（稀疏）

规则：缺格写 `unmeasured`，不用相邻版本插值；Windows PC 是主基准，其他平台只作旁证。
`来源` 记录 RePack / Crack，不把第三方打包当作官方镜像。

| 版本 | 平台 | 引擎 | 产物 | 本地状态 | 来源 | 物理轴可用 |
|---|---|---|---|---|---|---|
| 1.0.0 | Windows | 3.5.6f2 | 站内 RePack RAR；副本 `oracle/bp-1.0-pc` | manifest 244 文件 PASS；globals + body 已测 | RePack by KloneB@DGuY | 是（主基准） |
| 1.1.0 | Windows | 未测 | RAR（站内） | 未下载 | 未知 | 未测 |
| 1.2.0 | Windows | 未测 | RAR（站内） | 未下载 | 未知 | 未测 |
| 1.3.0 | Windows | 4.1.2f1 | installer（Advanced Installer）+ zip | `/extract` 已解出完整树（`9D1A059`）；globals + body 已测 | 第三方 zip + 官方 installer | 是 |
| 1.5.0 | Windows | 未测 | RAR（站内） | 未下载 | RePack by KloneB@DGuY | 未测 |
| 1.5.1 | Windows | 4.2.1f4 | RAR；Setup 已解包 | globals + body 已测 | RePack by KloneB@DGuY | 是 |
| 1.0.0 / 1.1.0 / 1.2.0 / 1.4.0 | Android | 未测 | APK（站内） | 未下载 | 4pda 集合 | 未测 |
| 1.3.0 | Android | 4.1.2f1 | APK（已下载） | globals + body 已测 | 4pda 集合 | 旁证 |
| 1.5.0 / 1.5.2 / 1.5.3 | Android | 未测 | APK（站内） | 未下载 | 4pda 集合 | 仅旁证 |
| iOS / iPad / WP8 | 其他 | 未测 | 目录（站内） | 未盘点 | 4pda 集合 | 未测 |

已知事实：1.0 是 Mono + Unity 3.5.6f2；1.3.0 Windows/Android 都是 Mono + 4.1.2f1；1.5.1 Windows 是 Mono + 4.2.1f4；2.4.3314 是 IL2CPP + Unity 2020.3.39f1。2.X 不进入本轮 1.X 轴。
1.3.0 的 Windows 文件由 Advanced Installer `/extract` 解出，不是安装到系统；解出副本在 `C:\tmp\bp_versions\9D1A059`。

