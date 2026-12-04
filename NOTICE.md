# 版权与来源声明

本仓库的材料分两类：本项目原创的代码与文字（MIT），以及从游戏 **Bad Piggies** 提取或反编译得到的材料（归 Rovio 所有，不随 MIT 授权）。

## 1. 原创代码与文档 —— MIT

覆盖 `LICENSE` 所述范围，包括：

- `tools/` 下解析器、仪器与 oracle 工作流的逻辑实现（原创部分）
- `docs/`、`tasks/`、`AGENTS.md` 的说明文字与结构

许可证正文见 [`LICENSE`](LICENSE)。

## 2. 来自游戏的代码与数据 —— © 2012 Rovio Entertainment Corporation，保留所有权利

下表内容由本人自有游戏副本提取、解析或反编译得到，**不在 MIT 授权范围内**，仅为研究、互操作与参数恢复目的引用，不构成对任何游戏资产的再分发许可：

| 路径 | 内容 |
|---|---|
| `tools/fixtures/*.json` | 从游戏资源提取的 prefab 常量、类名与字段名、PhysicMaterial 数值、TimeManager / PhysicsManager / GameData 数值 |
| `tools/il/forces.py`、`tools/il/rope_spring.py`、`tools/il/body_defaults.py` 的 `IL_CHECKS` / `SPRING_JOINT_SETTERS` / `RAMP_CHECKS` | 反汇编指令序列与操作数，含方法名、字段名与常量 |
| `tools/il/ilcode.py` | 解析 `ilspycmd -il` 转储所用的方法边界与指令语法（转储本身不入库） |
| `tools/assets/gamedata.py`、`tools/assets/parts.py` 的字段清单 | 游戏序列化布局中的字段名与顺序 |
| `docs/facts.md`、`docs/versions.md`、`docs/coverage-domain.md`、`docs/oracles/*.json` | 上述数值与标识符的重述；`docs/oracles/` 为游戏文件的元数据（路径、大小、哈希） |

说明：

- 仓库**不含**游戏可执行文件、资源包或存档。`oracle/` 与 `probe/` 均在 `.gitignore` 中，不入库。
- 反编译得到的 C# 源码片段曾用于断言，现已改为 IL 指令断言并删除；仓库不再保存成段的反编译源码。
- 上述材料如权利人认为超出合理引用范围，提出后即删除或替换为占位。

## 3. 商标

"Bad Piggies"、"Angry Birds" 及相关名称与标识为 Rovio Entertainment Corporation 的商标。本项目与其无隶属、赞助或背书关系。

## 4. 第三方工具

仓库不捆绑第三方代码。`tools/` 通过命令行调用 UnityPy、TypeTreeGeneratorAPI、ilspycmd、7-Zip，各自许可证适用；运行时安装的依赖不在本仓库内分发。
