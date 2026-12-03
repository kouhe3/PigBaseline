# 判据定义域 — 物理

只覆盖物理域；GUI、音频、渲染、广告、存档、商业化一律 out of scope，不建 cell。
`unmeasured` 只写回流条件，不占 fact。

| 域 | L0：提取的输入契约 | L1：候选引擎必须满足的不变量 | 状态 | fact |
|---|---|---|---|---|
| Tick / 积分 | 固定步长 50 Hz、solver 6、sleep 阈值 | 同输入可复现；步长缩放符合契约 | measured | F01/F02/F07 |
| 全局物理参数 | 重力、bounce 2、maxAngularVelocity 7、minPenetration 0.001 | 角速度模长 ≤ 7；bounce 阈值行为 | measured | F02 |
| 刚体默认值 | drag/angularDrag/constraints/插值/质量 | 阻尼衰减曲线、2.5D 冻结 | measured | F03 |
| 碰撞体 / 材质 | box、sphere-chain、capsule、physicMaterial | 接触法线、摩擦/弹性范围 | unmeasured；回流：`resources.assets` prefab 提取器可用 | — |
| 关节 | fixed/revolute/distance/spring、限位、breakForce | 断裂阈值、弹簧 sag、焊点柔性 | unmeasured；回流：prefab 与 IL 提取 | — |
| 施力件 | 动力轮、风扇/旋翼、火箭、风箱、气球、沙袋、TNT、绳索 | 终端速度、推力方向、冲量上限、延迟曲线 | unmeasured；回流：IL 公式 + 资产常量 | — |
| 生命周期 | 建造期无刚体、Start 装配、RESET、出界清理 | body 集合/质量在状态迁移前后守恒 | unmeasured；回流：Core 状态机提取 | — |

