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
| 门禁 | `uv run --no-project --with UnityPy python tools/assets/globals.py --check`；`python tools/oracle/verify.py --all`；`python tools/il/body_defaults.py --check`；`uv run --no-project --with UnityPy --with TypeTreeGeneratorAPI python tools/assets/parts.py --check`；`uv run --no-project --with UnityPy python tools/assets/gamedata.py --check`；`python tools/il/forces.py --check`；`uv run --no-project --with UnityPy python tools/il/rope_spring.py --check`；`bash C:\Users\K\.omp\agent\skills\face-spaghetti\scripts\append-only-check.sh --worktree` | — |

配套分工见 skill 的 `references/pairing.md`；本文件只记落点。

## 本机事实

| 项 | 值 |
|---|---|
| Python | `C:\Users\K\AppData\Local\Programs\Python\Python314\python.exe` |
| uv | `C:\Users\K\AppData\Local\Microsoft\WinGet\Links\uv.exe`（0.13.10） |
| ilspycmd | `C:\Users\K\.dotnet\tools\ilspycmd.exe`（10.1.1.8388） |
| 7-Zip | `C:\Program Files\7-Zip-Zstandard\7z.exe` |
| Git Bash | `C:\Program Files\Git\bin\bash.exe` |
| 参考工程 | `C:\tmp\BAD_PIGGIES\PigForge`（旧实现，仅作 L2 对照，不是 oracle） |

## 共享资源

| 资源 | 隔离方式 | 恢复命令 |
|---|---|---|
| 游戏 oracle `oracle/<id>/` | 只读；任何仪器不得写入；gitignored | 用 `python tools/oracle/verify.py --all` 校验 |
| 游戏存档 `%USERPROFILE%\AppData\LocalLow\Rovio\Bad Piggies` | 运行游戏前备份；探测优先不启动游戏 | 备份目录原地还原 |

