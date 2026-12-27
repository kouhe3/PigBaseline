# Face Spaghetti 落点

本仓库的 face-spaghetti 配置。`SKILL.md` §9 读它；手改优先于重跑 setup。

## 落点

| 项 | 路径 / 命令 | 覆盖开关 |
|---|---|---|
| 台账 | `docs/facts.md` | `FACTS_FILE` |
| 计划 | `tasks/plan.md`（`tasks/todo.md` 未建） | `PLAN_GLOBS` |
| 判据定义域表 | `docs/coverage-domain.md` | — |
| 版本矩阵 | `docs/versions.md` | — |
| 一次性探测目录 | `probe/`（gitignored） | — |
| 仪器目录 | `tools/` | — |
| 只读 oracle | `oracle/<id>/`（gitignored；id 与配方见 `tools/oracle/registry.json`；工作流见 `docs/oracles.md`） | `BP_ROOT` / `BP_MAIN_DATA` / `BP_ASSEMBLY` |
| backlog 发布 | `docs/agents/issue-tracker.md`（未装；暂用 `tasks/plan.md`） | — |
| 配套文件 | `docs/agents/issue-tracker.md` / `triage-labels.md` / `domain.md`（mattpocock 侧，未装） | — |
| 门禁 | `uv run --no-project --with UnityPy python tools/assets/globals.py --check`；`python tools/oracle/verify.py --all`；`python tools/il/body_defaults.py --check`；`uv run --no-project --with UnityPy --with TypeTreeGeneratorAPI python tools/assets/parts.py --check`；`uv run --no-project --with UnityPy python tools/assets/gamedata.py --check`；`uv run --no-project --with UnityPy --with TypeTreeGeneratorAPI python tools/assets/gamedata.py --oracle bp-1.3.0-pc --fixture tools/fixtures/bp-1.3-gamedata.json --check`；`uv run --no-project --with UnityPy python tools/assets/datasets.py`；`python tools/assets/level_datasets.py --check`；`python tools/il/time_step.py --check`；`python tools/il/lifecycle.py --check`；`python tools/il/forces.py --check`；`python tools/il/forces.py --oracle bp-1.1.0-pc --check`；`uv run --no-project --with UnityPy python tools/il/rope_spring.py --check`；`python tools/game/power_check.py --selftest`；`python tools/game/force_check.py --selftest`；`python tools/game/spring_check.py --selftest`；`python tools/game/rope_check.py --selftest`；`bash ~/.omp/agent/skills/face-spaghetti/scripts/append-only-check.sh --worktree` | — |
| 一键门禁 | `python tools/suite.py`（static 25 条 + game 14 条）；`--only static` 不启动游戏，`--case <name>` 单跑，`--write` 重录 `tools/fixtures/suite-expectations.json` | — |

配套分工见 skill 的 `references/pairing.md`；本文件只记落点。

## 本机事实

| 项 | 值 |
|---|---|
| Python | `python`（3.14） |
| uv | `uv`（0.13.10） |
| ilspycmd | `ilspycmd`（10.1.1.8388） |
| 7-Zip | `7z`（PATH） |
| Git Bash | `bash`（Git for Windows） |
| 参考工程 | 本地 PigForge 参考工程（不在本仓库；仅作 L2 对照，不是 oracle） |

## 共享资源

| 资源 | 隔离方式 | 恢复命令 |
|---|---|---|
| 游戏 oracle `oracle/<id>/` | 只读；任何仪器不得写入；gitignored | 用 `python tools/oracle/verify.py --all` 校验 |
| 游戏存档 `%USERPROFILE%\AppData\LocalLow\Rovio\Bad Piggies` | 运行游戏前备份；探测优先不启动游戏 | 备份目录原地还原 |

