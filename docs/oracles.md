# Oracle 工作流

所有绿色版 oracle 放 `oracle/<id>/`，该目录 **gitignored、只读**。不安装、不写注册表、不碰存档；只解包。

| id | 版本 | 引擎 | 获取方式 |
|---|---|---|---|
| `bp-1.0.0-pc` | 1.0.0 | 3.5.6f2 | RAR → NSIS Setup.exe |
| `bp-1.1.0-pc` | 1.1.0 | 3.5.6f4 | RAR → Advanced Installer `/extract` |
| `bp-1.2.0-pc` | 1.2.0 | 3.5.6f4 | RAR → Advanced Installer `/extract` |
| `bp-1.3.0-pc` | 1.3.0 | 4.1.2f1 | Advanced Installer `/extract` |
| `bp-1.5.0-pc` | 1.5.0 | 4.2.1f4 | RAR → NSIS Setup.exe |
| `bp-1.5.1-pc` | 1.5.1 | 4.2.1f4 | RAR → NSIS Setup.exe |

## 获取

```bash
python tools/oracle/fetch.py --list
python tools/oracle/fetch.py --id bp-1.5.1-pc
python tools/oracle/fetch.py --id bp-1.3.0-pc --allow-exec
python tools/oracle/fetch.py --id bp-1.5.1-pc --dry-run
```

- `nsis-rar`：下载 RAR，7z 解 RAR，再 7z 解内层 `Setup.exe`，把游戏树复制到 `oracle/<id>/`。
- `advanced-installer`：运行安装器的 `/extract`（只解包、不安装），需要显式 `--allow-exec`。
- `rar-advanced-installer`：RAR 里是 Advanced Installer exe（1.1.0 / 1.2.0），解 RAR 后再 `/extract`；**解出的游戏树落在 exe 同级的随机子目录，不是 cwd**。
- 下载缓存在 `probe/downloads/<id>/`（gitignored）；archive 的 sha256 在 `tools/oracle/registry.json`。

## 验证

```bash
python tools/oracle/verify.py --all
python tools/oracle/verify.py --id bp-1.3.0-pc
python tools/oracle/verify.py --path bp-1.5.1-pc
python tools/oracle/verify.py --selftest --all
```

清单在 `docs/oracles/<id>.json`，记录每个文件的 size + sha256；`verify.py --all` 是门禁。

## 探针

```bash
uv run --no-project --with UnityPy python tools/assets/globals.py --oracle bp-1.3.0-pc --json
python tools/il/body_defaults.py --oracle bp-1.5.1-pc --json
```

## 新增 oracle

1. 在 `tools/oracle/registry.json` 加一条：id、版本、引擎、URL、archive sha256、`acquire`、`drop`。
2. `python tools/oracle/fetch.py --id <id>`（Advanced Installer 加 `--allow-exec`）。
3. `python tools/oracle/verify.py --write --id <id>` 生成清单。
4. 提交 registry + `docs/oracles/<id>.json`；`oracle/` 不入库。

