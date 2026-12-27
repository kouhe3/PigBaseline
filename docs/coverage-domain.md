# 判据定义域 — 物理

只覆盖物理域；GUI、音频、渲染、广告、存档、商业化一律 out of scope，不建 cell。
`unmeasured` 只写回流条件，不占 fact。等级口径见 `docs/facts.md` F38。

| 域 | L0：提取的输入契约 | L1：候选引擎必须满足的不变量 | 状态 | fact |
|---|---|---|---|---|
| Tick / 积分 | 固定步长 50 Hz、solver 6、sleep 阈值 | 同输入可复现；步长缩放符合契约 | measured（F01/F02/F07，均为 L2） | F01/F02/F07 |
| 全局物理参数 | 重力、bounce 2、maxAngularVelocity 7、minPenetration 0.001 | 角速度模长 ≤ 7；bounce 阈值行为 | measured（L2 数据） | F02 |
| 刚体默认值 | drag/angularDrag/constraints/插值/质量 | 阻尼衰减曲线、2.5D 冻结 | measured（8 类 IL setter 常量 + Pig 斜坡） | F03/F41 |
| 碰撞体 / 材质 | 33 个 Part prefab 的 24 个 collider、4 个（1.1.0 起 5 个）PhysicMaterial | 接触法线、摩擦/弹性范围 | measured（prefab + 六版本材质值一致） | F18/F19/F20/F60 |
| 关节 | prefab 枚举 + GameData 强度（1.0/1.1.0 = 2.37/2.37/10/15；1.2.0 起 Extreme 18；1.3+ = 18/30 已解）；breakForce = 两端之和 | 断裂阈值、弹簧 sag、焊点柔性 | measured（1.0–1.5.1）；断裂语义已测（F66，冲量阈值）；弹簧运行时常量与端点静载已测（F92/F93） | F21/F23/F26/F59/F66/F92/F93/F96 |
| 施力件 | Engine 150 / Fan 30 / MotorWheel 100；Fan 7/3、Plane 37/16、Rotor 120/7；MotorWheel 50；Rocket 35/50；Bellows 30；TNT 25/8/4；Balloon 11.5/10 + spring 100/10；Sandbag drop 5/−4 冲量；Umbrella 阻力 1/0.5·v²（±60）+ m_force×0.25；PoweredUmbrella m_force×pf；Tail/Wings liftConstant 0.2/1 与 0.8/1.5 + ResponseCurve（10/13 点）；WindArea m_windPowerFactor；Frame 入水 460·dt | 终端速度、推力方向、冲量上限、延迟曲线、升力/阻力曲线 | measured（IL 公式断言 + prefab 常量 + 1.1 运行时：`m_maximumForce`/`m_maximumSpeed` 与公式一致，F85；MotorWheel/Bellows/Rocket/Fan（含 `Direction.Left` raycast 系数与 rotor 方向融合）的逐步施力律在 `AddForce` 实参处对拍，F86/F89/F94；Balloon 升力与 Sandbag `Drop` 冲量同样在 `AddForce` 实参处对拍，F100；TNT 爆炸冲量在 `AddForce` 实参处对拍（F103：forceFactor=1/子碰撞体数、mass≤0.1→×mass、0.1<mass<0.4→×mass/0.4、\|delta\|≤1e-5 归零）；Umbrella/PoweredUmbrella 4 调用点与 Tail/Wings 升力在 `AddForce*` 实参处对拍（F104/F105）；TNTBox/WindArea/Frame 仅 IL 锁、运行时 unmeasured（F106/F107）；JetEngine/Effector 1.X 无内容实例（F108）） | F21/F27-F33/F44-F46/F85/F86/F89/F94/F100/F103/F104/F105/F106/F107/F108 |
| 弹簧 | Spring part mass 0.3；endpoint 1.0；y 限位 spring 30 / limit 0 / bounce 0；x/z/angular Locked | 拉伸/压缩的回复力、连接点几何 | measured（prefab + IL joint 断言 + 1.1 运行时：关节常量逐位一致、无接触数据集响应收敛、端点静载 0.07717 m@6 solver；无 breakForce） | F34/F92/F93 |
| 绳索 | 8 段 / 75° / 0.5 间距 / 100 力系数 / 1.05 阈值；1.0/1.1.0 内容无实例，1.2.0+ 有 5 个含 Rope 的数据集 | 段间约束、总长超限后的两端力 | measured（IL 公式 + 1.2.0 运行时：链接力 / stretch / 端点拉力 / 段间阻尼 / 两条切断阈值） | F35/F36/F37/F54/F95/F98 |
| 生命周期 | 刚体装配仅 4 个入口（StartContraption 6 处）；Update 以 `m_running` 为门；StopContraption 销毁全部部件 | body 集合/质量在状态迁移前后守恒 | measured（装配 F47；停止后 parts/mass 归零、停止前质量等于 canonical ∑mass；RESET（关卡重载）产出与首次构建完全一致的 canonical，F90）；出界清理仍 0 命中（F48） | F47/F48/F90 |