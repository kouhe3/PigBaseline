# Plan — PigBaseline

gate: passed | mode=改造后做 | oracle=BadPiggies.exe 1.0 @ `C:\Games\Bad Piggies` (sha256 e6784e87…) | criteria=`uv run --no-project --with UnityPy python tools/assets/globals.py --check` + `python tools/assets/manifest.py --check` + `python tools/il/body_defaults.py --check` | round=1 | status=running | date=2026-12-03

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
- [ ] 门禁三条全绿
- [ ] 版本轴：1.3.0 / 1.5.1 的 F08 / F09 预注册 claim

