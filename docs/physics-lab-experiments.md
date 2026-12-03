# 71 个实验：源码、模型与验收对照

生成时间：2026-12-02T05:56:47.841Z

说明：`源码` 列为交接包内 PhET 原项目路径；`关键源文件` 为原实现中的主要类/脚本（用于逐条对照算法），不代表本实现复制了这些代码。本实现是按其物理模型用 JavaScript 重写。

## 1. 光的折射（`bending-light`）

- 分类：光学　源码：Java `simulations-java/simulations/bending-light`（138 个文件）
- 关键源文件：`src/edu/colorado/phet/bendinglight/BendingLightApplication.java`、`src/edu/colorado/phet/bendinglight/BendingLightSimSharing.java`、`src/edu/colorado/phet/bendinglight/BendingLightStrings.java`、`src/edu/colorado/phet/bendinglight/model/BendingLightModel.java`、`src/edu/colorado/phet/bendinglight/model/DispersionFunction.java`、`src/edu/colorado/phet/bendinglight/model/IntensityMeter.java`、`src/edu/colorado/phet/bendinglight/model/Laser.java`、`src/edu/colorado/phet/bendinglight/model/LightRay.java`
- 物理模型/公式：斯涅尔定律 n₁sin i = n₂sin r；临界角 sin θc = n₂/n₁；菲涅耳反射率取 s/p 平均
- 数值方法：解析计算 + 逐帧重绘；角度由指针拖动
- 主要假设/简化：均匀各向同性介质、界面无限大、单色光
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/bending-light/index.html`

## 2. 光镊（`optical-tweezers`）

- 分类：光学　源码：Java `simulations-java/simulations/optical-tweezers`（200 个文件）
- 关键源文件：`src/edu/colorado/phet/opticaltweezers/MolecularMotorsApplication.java`、`src/edu/colorado/phet/opticaltweezers/OpticalTweezersApplication.java`、`src/edu/colorado/phet/opticaltweezers/OTAbstractApplication.java`、`src/edu/colorado/phet/opticaltweezers/OTConstants.java`、`src/edu/colorado/phet/opticaltweezers/OTResources.java`、`src/edu/colorado/phet/opticaltweezers/StretchingDNAApplication.java`、`src/edu/colorado/phet/opticaltweezers/charts/PositionHistogramPanel.java`、`src/edu/colorado/phet/opticaltweezers/charts/PositionHistogramPlot.java`
- 物理模型/公式：过阻尼朗之万方程 γẋ = −kx + √(2γkT)ξ，OU 精确解 x(t+dt)=x·e^(−k/γ·dt)+σ√(1−e^(−2k/γ·dt))·N(0,1)，σ=√(kT/k)
- 数值方法：OU 精确解（无条件稳定）
- 主要假设/简化：小球远小于波长、瑞利区、忽略流体惯性
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/optical-tweezers/index.html`

## 3. 几何光学（`geometric-optics`）

- 分类：光学　源码：Flash `simulations-flash/simulations/geometric-optics`（63 个文件）
- 关键源文件：`src/Image.as`、`src/Internationalizer.as`、`src/Lens.as`、`src/LightSource.as`、`src/ObjectOfLens.as`、`data/geometric-optics/localization/geometric-optics-strings_ar.xml`、`data/geometric-optics/localization/geometric-optics-strings_be.xml`、`data/geometric-optics/localization/geometric-optics-strings_bg.xml`
- 物理模型/公式：薄透镜 1/f = 1/u + 1/v，放大率 m = −v/u
- 数值方法：解析
- 主要假设/简化：近轴光线、薄透镜
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/geometric-optics/index.html`

## 4. 激光（`lasers`）

- 分类：光学　源码：Java `simulations-java/simulations/lasers`（184 个文件）
- 关键源文件：`src/edu/colorado/phet/lasers/LasersApplication.java`、`src/edu/colorado/phet/lasers/LasersConfig.java`、`src/edu/colorado/phet/lasers/LasersResources.java`、`src/edu/colorado/phet/lasers/OptionsDialog.java`、`src/edu/colorado/phet/lasers/ShowActualButton.java`、`src/edu/colorado/phet/lasers/controller/BeamControl.java`、`src/edu/colorado/phet/lasers/controller/HighLevelEmissionControlPanel.java`、`src/edu/colorado/phet/lasers/controller/Kaboom.java`
- 物理模型/公式：三能级归一化速率方程：dn₂/dt = W(n₁−n₂) − n₂/τ，dn₁/dt = −W(n₁−n₂) + n₂/τ + γn₂，dq/dt = βn₂/τ + γn₂q − q/τ_c
- 数值方法：显式欧拉，dt=1/120 s，变量归一化到 O(1)
- 主要假设/简化：均匀展宽、单模、忽略空间烧孔；阈值 W_th=1/τ
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/lasers/index.html`

## 5. 色觉与光的颜色（`color-vision`）

- 分类：光学　源码：Java `simulations-java/simulations/color-vision`（109 个文件）
- 关键源文件：`src/edu/colorado/phet/colorvision/ColorVisionApplication.java`、`src/edu/colorado/phet/colorvision/ColorVisionConstants.java`、`src/edu/colorado/phet/colorvision/ColorVisionResources.java`、`src/edu/colorado/phet/colorvision/ColorVisionStrings.java`、`src/edu/colorado/phet/colorvision/RgbBulbsModule.java`、`src/edu/colorado/phet/colorvision/SingleBulbModule.java`、`src/edu/colorado/phet/colorvision/control/ColorIntensitySlider.java`、`src/edu/colorado/phet/colorvision/control/RgbBulbsControlPanel.java`
- 物理模型/公式：S/M/L 三种视锥响应曲线加权求和 → RGB；亮度 Y = 0.2126R+0.7152G+0.0722B
- 数值方法：解析（高斯型响应）
- 主要假设/简化：标准观察者近似、sRGB
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/color-vision/index.html`

## 6. 一维力与运动（`forces-1d`）

- 分类：力学　源码：Java `simulations-java/simulations/forces-1d`（198 个文件）
- 关键源文件：`src/edu/colorado/phet/forces1d/BarrierCheckBox.java`、`src/edu/colorado/phet/forces1d/CrashAudioPlayer.java`、`src/edu/colorado/phet/forces1d/FBDButton.java`、`src/edu/colorado/phet/forces1d/Force1DResources.java`、`src/edu/colorado/phet/forces1d/Force1DUtil.java`、`src/edu/colorado/phet/forces1d/Forces1DApplication.java`、`src/edu/colorado/phet/forces1d/Forces1DControlPanel.java`、`src/edu/colorado/phet/forces1d/Forces1DModule.java`
- 物理模型/公式：ΣF = F_app − f，f = μN·sign(v)，静摩擦取 |f| ≤ μ_s N；a = ΣF/m，v、x 依次积分
- 数值方法：半隐式欧拉，dt=1/120 s
- 主要假设/简化：地面水平、干摩擦库仑模型
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/forces-1d/index.html`

## 7. 二维运动（`motion-2d`）

- 分类：力学　源码：Java `simulations-java/simulations/motion-2d`（68 个文件）
- 关键源文件：`src/edu/colorado/phet/motion2d/Motion2DApplication.java`、`src/edu/colorado/phet/motion2d/Motion2DArrow.java`、`src/edu/colorado/phet/motion2d/Motion2DControlFrame.java`、`src/edu/colorado/phet/motion2d/Motion2DModel.java`、`src/edu/colorado/phet/motion2d/Motion2DPanel.java`、`src/edu/colorado/phet/motion2d/Motion2DResources.java`、`src/edu/colorado/phet/motion2d/Motion2DSimulationPanel.java`、`src/edu/colorado/phet/motion2d/MotionPanel.java`
- 物理模型/公式：x(t+dt)=x+v dt+½a dt²，v(t+dt)=v+a dt
- 数值方法：半隐式欧拉
- 主要假设/简化：匀加速、忽略阻力
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/motion-2d/index.html`

## 8. 力与运动：基础（`forces-and-motion-basics`）

- 分类：力学　源码：Java `simulations-java/simulations/forces-and-motion-basics`（157 个文件）
- 关键源文件：`src/edu/colorado/phet/forcesandmotionbasics/ForcesAndMotionBasicsApplication.java`、`src/edu/colorado/phet/forcesandmotionbasics/ForcesAndMotionBasicsResources.java`、`src/edu/colorado/phet/forcesandmotionbasics/ForcesAndMotionBasicsSimSharing.java`、`src/edu/colorado/phet/forcesandmotionbasics/common/AbstractForcesAndMotionBasicsCanvas.java`、`src/edu/colorado/phet/forcesandmotionbasics/common/ForceArrowNode.java`、`src/edu/colorado/phet/forcesandmotionbasics/common/TextLocation.java`、`src/edu/colorado/phet/forcesandmotionbasics/motion/AccelerometerNode.java`、`src/edu/colorado/phet/forcesandmotionbasics/motion/AppliedForceSliderControl.java`
- 物理模型/公式：ΣF = F_L − F_R − f，a = ΣF/m
- 数值方法：半隐式欧拉
- 主要假设/简化：一维平动、刚体不转动
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/forces-and-motion-basics/index.html`

## 9. 功与能（`work-energy`）

- 分类：力学　源码：Java `simulations-java/simulations/work-energy`（36 个文件）
- 关键源文件：`src/edu/colorado/phet/workenergy/WorkEnergyApplication.java`、`src/edu/colorado/phet/workenergy/WorkEnergyResources.java`、`src/edu/colorado/phet/workenergy/controlpanel/WorkEnergyControlPanel.java`、`src/edu/colorado/phet/workenergy/model/DoubleProperty.java`、`src/edu/colorado/phet/workenergy/model/MutableList.java`、`src/edu/colorado/phet/workenergy/model/MutableVector2D.java`、`src/edu/colorado/phet/workenergy/model/Snapshot.java`、`src/edu/colorado/phet/workenergy/model/WorkEnergyModel.java`
- 物理模型/公式：W = ∫F·ds，Q = ∫μmg cosθ·|ds|，功能关系 W − Q = ΔKE + ΔPE
- 数值方法：8 子步半隐式积分；热量由能量差回算保证 W−Q=ΔE
- 主要假设/简化：恒力沿斜面、顶端为等速折返挡板
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/work-energy/index.html`

## 10. 单摆实验室（`pendulum-lab`）

- 分类：力学　源码：Flash `simulations-flash/simulations/pendulum-lab`（71 个文件）
- 关键源文件：`src/ControlPanel.as`、`src/EnergyGraph.as`、`src/Internationalizer.as`、`src/Pendulum.as`、`src/PendulumLabAccessibility.as`、`src/PendulumTabEntry.as`、`src/Protractor.as`、`src/Util.as`
- 物理模型/公式：θ̈ = −(g/L)sinθ − bθ̇；小角 T = 2π√(L/g)；周期用过零点计时
- 数值方法：半隐式欧拉，dt=1/120 s
- 主要假设/简化：刚性无质量摆杆、阻尼与角速度成正比
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/pendulum-lab/index.html`

## 11. 密度与浮力（`density-and-buoyancy`）

- 分类：力学　源码：Flex `simulations-flex/simulations/density-and-buoyancy`（165 个文件）
- 关键源文件：`data/density-and-buoyancy/localization/density-and-buoyancy-strings_af.xml`、`data/density-and-buoyancy/localization/density-and-buoyancy-strings_ar_SA.xml`、`data/density-and-buoyancy/localization/density-and-buoyancy-strings_ar.xml`、`data/density-and-buoyancy/localization/density-and-buoyancy-strings_bg.xml`、`data/density-and-buoyancy/localization/density-and-buoyancy-strings_bs.xml`、`data/density-and-buoyancy/localization/density-and-buoyancy-strings_ca.xml`、`data/density-and-buoyancy/localization/density-and-buoyancy-strings_cs.xml`、`data/density-and-buoyancy/localization/density-and-buoyancy-strings_da.xml`
- 物理模型/公式：F_b = ρ_液 g V_排，G = ρ_物 g V；漂浮时 V_排/V = ρ_物/ρ_液
- 数值方法：半隐式欧拉 + 线性阻尼，初始置于平衡位置
- 主要假设/简化：立方体、液面恒定、忽略表面张力
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/density-and-buoyancy/index.html`

## 12. 平衡与力矩（`balance-and-torque`）

- 分类：力学　源码：Java `simulations-java/simulations/balance-and-torque`（219 个文件）
- 关键源文件：`src/edu/colorado/phet/balanceandtorque/BalanceAndTorqueResources.java`、`src/edu/colorado/phet/balanceandtorque/BalanceAndTorqueSimSharing.java`、`src/edu/colorado/phet/balanceandtorque/BalancingActApplication.java`、`src/edu/colorado/phet/balanceandtorque/balancelab/BalanceLabModule.java`、`src/edu/colorado/phet/balanceandtorque/common/BalanceAndTorqueSharedConstants.java`、`src/edu/colorado/phet/balanceandtorque/game/BalanceGameModule.java`、`src/edu/colorado/phet/balanceandtorque/intro/IntroModule.java`、`src/edu/colorado/phet/balanceandtorque/test/TestImageMassNodes.java`
- 物理模型/公式：τ = m g d，Στ = 0 判平衡
- 数值方法：解析
- 主要假设/简化：轻质横杆、支点无摩擦
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/balance-and-torque/index.html`

## 13. 引力与轨道（`gravity-and-orbits`）

- 分类：力学　源码：Java `simulations-java/simulations/gravity-and-orbits`（110 个文件）
- 关键源文件：`src/edu/colorado/phet/gravityandorbits/GAOSimSharing.java`、`src/edu/colorado/phet/gravityandorbits/GAOStrings.java`、`src/edu/colorado/phet/gravityandorbits/GravityAndOrbitsApplication.java`、`src/edu/colorado/phet/gravityandorbits/controlpanel/BodyMassControl.java`、`src/edu/colorado/phet/gravityandorbits/controlpanel/GAOCheckBox.java`、`src/edu/colorado/phet/gravityandorbits/controlpanel/GAORadioButton.java`、`src/edu/colorado/phet/gravityandorbits/controlpanel/GravityAndOrbitsControlPanel.java`、`src/edu/colorado/phet/gravityandorbits/model/Body.java`
- 物理模型/公式：a = −GM r̂/r²，比能量 ε = v²/2 − GM/r，a = −GM/(2ε)
- 数值方法：辛欧拉（先更新 v 再更新 x），子步长 h=dt/60
- 主要假设/简化：质点、二体问题、忽略其他天体
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/gravity-and-orbits/index.html`

## 14. 引力定律实验室（`force-law-lab`）

- 分类：力学　源码：Java `simulations-java/simulations/force-law-lab`（90 个文件）
- 关键源文件：`scala-src/edu/colorado/phet/forcelawlab/ForceLawLabDefaults.scala`、`scala-src/edu/colorado/phet/forcelawlab/ForceLawLabResources.scala`、`scala-src/edu/colorado/phet/forcelawlab/ForceLawsModule.scala`、`scala-src/edu/colorado/phet/forcelawlab/GravityForceLabApplication.scala`、`scala-src/edu/colorado/phet/forcelawlab/model/ForceLawLabModel.scala`、`scala-src/edu/colorado/phet/forcelawlab/model/Mass.scala`、`scala-src/edu/colorado/phet/forcelawlab/view/CharacterNode.scala`、`scala-src/edu/colorado/phet/forcelawlab/view/DefaultCanvas.scala`
- 物理模型/公式：F = G m₁m₂/r²，G = 6.674×10⁻¹¹
- 数值方法：解析
- 主要假设/简化：质点、两球静止
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/force-law-lab/index.html`

## 15. 我的太阳系（`my-solar-system`）

- 分类：力学　源码：Flash `simulations-flash/simulations/my-solar-system`（61 个文件）
- 关键源文件：`src/Body.as`、`src/BodyClip.as`、`src/ControlPanelView.as`、`src/InitialView.as`、`src/Internationalizer.as`、`src/Model.as`、`src/Observable.as`、`src/TrajectoryView.as`
- 物理模型/公式：a = −GM r̂/r²，开普勒第三定律 T² = 4π²a³/GM
- 数值方法：辛欧拉，40 子步，1 AU 约 20 s 一圈
- 主要假设/简化：恒星固定、行星质量可忽略
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/my-solar-system/index.html`

## 16. 抛体运动（`projectile-motion`）

- 分类：力学　源码：Flash `simulations-flash/simulations/projectile-motion`（58 个文件）
- 关键源文件：`src/Internationalizer.as`、`src/ProjectileMotionAccessibility.as`、`data/projectile-motion/localization/projectile-motion-strings_ar_SA.xml`、`data/projectile-motion/localization/projectile-motion-strings_ar.xml`、`data/projectile-motion/localization/projectile-motion-strings_be.xml`、`data/projectile-motion/localization/projectile-motion-strings_bn.xml`、`data/projectile-motion/localization/projectile-motion-strings_bs.xml`、`data/projectile-motion/localization/projectile-motion-strings_cs.xml`
- 物理模型/公式：x = v₀cosθ·t，y = v₀sinθ·t − ½gt²；含阻力时 a = −kv|v|
- 数值方法：半隐式欧拉
- 主要假设/简化：重力均匀、阻力与速度平方成正比（可关闭）
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/projectile-motion/index.html`

## 17. 斜面实验（`the-ramp`）

- 分类：力学　源码：Java `simulations-java/simulations/the-ramp`（264 个文件）
- 关键源文件：`src/edu/colorado/phet/theramp/AdvancedRampControlPanel.java`、`src/edu/colorado/phet/theramp/AudioEnabledController.java`、`src/edu/colorado/phet/theramp/CollisionHandler.java`、`src/edu/colorado/phet/theramp/ObjectComboBox.java`、`src/edu/colorado/phet/theramp/ObjectSelectionPanel.java`、`src/edu/colorado/phet/theramp/PositionController.java`、`src/edu/colorado/phet/theramp/RampAngleController.java`、`src/edu/colorado/phet/theramp/RampControlPanel.java`
- 物理模型/公式：a = g(sinθ − μcosθ)，v² = 2as
- 数值方法：半隐式欧拉
- 主要假设/简化：斜面刚性、摩擦因数恒定
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/the-ramp/index.html`

## 18. 月球着陆器（`lunar-lander`）

- 分类：力学　源码：Flash `simulations-flash/simulations/lunar-lander`（54 个文件）
- 关键源文件：`src/Constants.as`、`src/ControlButton.as`、`src/Internationalizer.as`、`src/Lander.as`、`src/LanderModel.as`、`src/ScoreKeeper.as`、`src/SoundMaker.as`、`src/Util.as`
- 物理模型/公式：a = g_月 − T/m（燃料按流量消耗），v、h 积分
- 数值方法：半隐式欧拉
- 主要假设/简化：月球重力 1.62 m/s²、忽略姿态
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/lunar-lander/index.html`

## 19. 流体压强与流动（`fluid-pressure-and-flow`）

- 分类：力学　源码：Java `simulations-java/simulations/fluid-pressure-and-flow`（183 个文件）
- 关键源文件：`src/edu/colorado/phet/fluidpressureandflow/FluidPressureAndFlowApplication.java`、`src/edu/colorado/phet/fluidpressureandflow/FluidPressureAndFlowResources.java`、`src/edu/colorado/phet/fluidpressureandflow/FPAFSimSharing.java`、`src/edu/colorado/phet/underpressure/UnderPressureApplication.java`、`src/edu/colorado/phet/fluidpressureandflow/common/FluidPressureAndFlowModule.java`、`src/edu/colorado/phet/fluidpressureandflow/flow/FluidFlowModule.java`、`src/edu/colorado/phet/fluidpressureandflow/pressure/FluidPressureModule.java`、`src/edu/colorado/phet/fluidpressureandflow/watertower/WaterTowerModule.java`
- 物理模型/公式：p = ρgh，v = √(2gh)，Q = Av，射程 x = v√(2h/g)
- 数值方法：解析
- 主要假设/简化：理想不可压流体、托里拆利近似
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/fluid-pressure-and-flow/index.html`

## 20. 瓢虫的二维运动（`ladybug-motion-2d`）

- 分类：力学　源码：Java `simulations-java/simulations/ladybug-motion-2d`（83 个文件）
- 关键源文件：`scala-src/edu/colorado/phet/ladybugmotion2d/AphidMazeApplication.scala`、`scala-src/edu/colorado/phet/ladybugmotion2d/DevLauncher.scala`、`scala-src/edu/colorado/phet/ladybugmotion2d/LadybugColorSet.scala`、`scala-src/edu/colorado/phet/ladybugmotion2d/LadybugDefaults.scala`、`scala-src/edu/colorado/phet/ladybugmotion2d/LadybugModule.scala`、`scala-src/edu/colorado/phet/ladybugmotion2d/LadybugMotion2DApplication.scala`、`scala-src/edu/colorado/phet/ladybugmotion2d/LadybugMotion2DResources.scala`、`src/edu/colorado/phet/ladybugmotion2d/Motion2DModel.java`
- 物理模型/公式：v = ωr，a_c = ω²r = v²/r，a_t = αr
- 数值方法：解析（给定 ω、α）
- 主要假设/简化：圆周运动、半径不变
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/ladybug-motion-2d/index.html`

## 21. 矢量合成（`vector-addition`）

- 分类：力学　源码：Flash `simulations-flash/simulations/vector-addition`（55 个文件）
- 关键源文件：`src/Internationalizer.as`、`data/vector-addition/localization/vector-addition-strings_ar_SA.xml`、`data/vector-addition/localization/vector-addition-strings_ar.xml`、`data/vector-addition/localization/vector-addition-strings_bn.xml`、`data/vector-addition/localization/vector-addition-strings_bs.xml`、`data/vector-addition/localization/vector-addition-strings_ca.xml`、`data/vector-addition/localization/vector-addition-strings_cs.xml`、`data/vector-addition/localization/vector-addition-strings_da.xml`
- 物理模型/公式：A+B 分量相加，|R| = √(Rx²+Ry²)，方向 atan2(Ry,Rx)
- 数值方法：解析
- 主要假设/简化：平面矢量
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/vector-addition/index.html`

## 22. 碰撞实验室（`collision-lab`）

- 分类：力学　源码：Flash `simulations-flash/simulations/collision-lab`（81 个文件）
- 关键源文件：`data/collision-lab/localization/collision-lab-strings_ar.xml`、`data/collision-lab/localization/collision-lab-strings_be.xml`、`data/collision-lab/localization/collision-lab-strings_bs.xml`、`data/collision-lab/localization/collision-lab-strings_cs.xml`、`data/collision-lab/localization/collision-lab-strings_cy.xml`、`data/collision-lab/localization/collision-lab-strings_da.xml`、`data/collision-lab/localization/collision-lab-strings_de.xml`、`data/collision-lab/localization/collision-lab-strings_el.xml`
- 物理模型/公式：动量守恒 p = m₁u₁+m₂u₂；恢复系数 e = −(v₂−v₁)/(u₂−u₁)；一维碰撞解
- 数值方法：事件检测 + 解析碰撞；帧内半隐式欧拉
- 主要假设/简化：球在直线上、碰撞瞬时、无转动
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/collision-lab/index.html`

## 23. 空气中的碰撞（`collision-lab-air`）

- 分类：力学　源码：Flash `simulations-flash/simulations/collision-lab-air`（72 个文件）
- 关键源文件：`data/collision-lab/localization/collision-lab-strings_cy.xml`、`data/collision-lab/localization/collision-lab-strings_da.xml`、`data/collision-lab/localization/collision-lab-strings_de.xml`、`data/collision-lab/localization/collision-lab-strings_el.xml`、`data/collision-lab/localization/collision-lab-strings_en.xml`、`data/collision-lab/localization/collision-lab-strings_es.xml`、`data/collision-lab/localization/collision-lab-strings_et.xml`、`data/collision-lab/localization/collision-lab-strings_eu.xml`
- 物理模型/公式：同上，另加阻力 a = −k v
- 数值方法：事件检测 + 解析碰撞
- 主要假设/简化：阻力与速度成正比、碰撞瞬时
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/collision-lab-air/index.html`

## 24. 行走的人（`moving-man`）

- 分类：力学　源码：Java `simulations-java/simulations/moving-man`（95 个文件）
- 关键源文件：`src/edu/colorado/phet/movingman/CrashSound.java`、`src/edu/colorado/phet/movingman/ExpressionDialog.java`、`src/edu/colorado/phet/movingman/LinearTransform.java`、`src/edu/colorado/phet/movingman/MovingManApplet.java`、`src/edu/colorado/phet/movingman/MovingManApplication.java`、`src/edu/colorado/phet/movingman/MovingManColorScheme.java`、`src/edu/colorado/phet/movingman/MovingManModule.java`、`src/edu/colorado/phet/movingman/MovingManResources.java`
- 物理模型/公式：x = x₀+v₀t+½at²，v = v₀+at
- 数值方法：解析/半隐式欧拉
- 主要假设/简化：一维匀加速
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/moving-man/index.html`

## 25. 质量与弹簧实验室（`mass-spring-lab`）

- 分类：力学　源码：Flash `simulations-flash/simulations/mass-spring-lab`（62 个文件）
- 关键源文件：`src/Internationalizer.as`、`data/mass-spring-lab/localization/mass-spring-lab-strings_ar_SA.xml`、`data/mass-spring-lab/localization/mass-spring-lab-strings_ar.xml`、`data/mass-spring-lab/localization/mass-spring-lab-strings_be.xml`、`data/mass-spring-lab/localization/mass-spring-lab-strings_bs.xml`、`data/mass-spring-lab/localization/mass-spring-lab-strings_cs.xml`、`data/mass-spring-lab/localization/mass-spring-lab-strings_da.xml`、`data/mass-spring-lab/localization/mass-spring-lab-strings_de.xml`
- 物理模型/公式：mÿ = −ky − cẏ，T = 2π√(m/k)
- 数值方法：半隐式欧拉
- 主要假设/简化：线性弹簧、阻尼与速度成正比
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/mass-spring-lab/index.html`

## 26. 转动（`rotation`）

- 分类：力学　源码：Java `simulations-java/simulations/rotation`（197 个文件）
- 关键源文件：`src/edu/colorado/phet/rotation/AbstractIntroSimulationPanel.java`、`src/edu/colorado/phet/rotation/AbstractRotationModule.java`、`src/edu/colorado/phet/rotation/LadybugRevolutionApplication.java`、`src/edu/colorado/phet/rotation/MyRepaintManager.java`、`src/edu/colorado/phet/rotation/RotationDefaults.java`、`src/edu/colorado/phet/rotation/RotationIntroControlPanel.java`、`src/edu/colorado/phet/rotation/RotationIntroModule.java`、`src/edu/colorado/phet/rotation/RotationIntroSimulationPanel.java`
- 物理模型/公式：τ = Iα，I = ½mr²（圆盘），L = Iω，E = ½Iω²
- 数值方法：半隐式欧拉
- 主要假设/简化：刚体绕固定轴、转动惯量恒定
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/rotation/index.html`

## 27. 运动与受力（`motion-series`）

- 分类：力学　源码：Java `simulations-java/simulations/motion-series`（219 个文件）
- 关键源文件：`scala-src/edu/colorado/phet/motionseries/MotionSeriesDefaults.scala`、`scala-src/edu/colorado/phet/motionseries/MotionSeriesModule.scala`、`scala-src/edu/colorado/phet/motionseries/MotionSeriesResources.scala`、`scala-src/edu/colorado/phet/motionseries/MotionSeriesSimSharing.scala`、`scala-src/edu/colorado/phet/motionseries/charts/MotionSeriesControlChart.scala`、`scala-src/edu/colorado/phet/motionseries/charts/SeriesSelectionControl.scala`、`scala-src/edu/colorado/phet/motionseries/controls/AudioEnabledCheckBox.scala`、`scala-src/edu/colorado/phet/motionseries/controls/MotionSeriesControlPanel.scala`
- 物理模型/公式：F → a=F/m → v=∫a dt → x=∫v dt，p=mv，E_k=½mv²
- 数值方法：半隐式欧拉
- 主要假设/简化：一维、质量恒定
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/motion-series/index.html`

## 28. 迷宫中的运动（`maze-game`）

- 分类：力学　源码：Java `simulations-java/simulations/maze-game`（64 个文件）
- 关键源文件：`src/edu/colorado/phet/mazegame/ArrowA.java`、`src/edu/colorado/phet/mazegame/BarrierList.java`、`src/edu/colorado/phet/mazegame/ClockPanel.java`、`src/edu/colorado/phet/mazegame/ControlBoxPanel.java`、`src/edu/colorado/phet/mazegame/MazeGameApplication.java`、`src/edu/colorado/phet/mazegame/MazeGameResources.java`、`src/edu/colorado/phet/mazegame/MazeGameSimulationPanel.java`、`src/edu/colorado/phet/mazegame/Particle.java`
- 物理模型/公式：a = a_ctrl − k v，位置由速度积分；与墙体碰撞按轴分离处理
- 数值方法：半隐式欧拉 + AABB 碰撞
- 主要假设/简化：俯视二维、无重力
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/maze-game/index.html`

## 29. 傅里叶合成波（`fourier`）

- 分类：波与声　源码：Java `simulations-java/simulations/fourier`（140 个文件）
- 关键源文件：`src/edu/colorado/phet/fourier/FourierApplication.java`、`src/edu/colorado/phet/fourier/FourierConstants.java`、`src/edu/colorado/phet/fourier/FourierResources.java`、`src/edu/colorado/phet/fourier/MathStrings.java`、`src/edu/colorado/phet/fourier/charts/AbstractPointPlot.java`、`src/edu/colorado/phet/fourier/charts/AbstractWavePacketWidthPlot.java`、`src/edu/colorado/phet/fourier/charts/ClosedPathPlot.java`、`src/edu/colorado/phet/fourier/charts/FlattenedChart.java`
- 物理模型/公式：方波/锯齿的傅里叶级数 Σ aₙsin(nωt+φₙ)，RMS 由采样计算
- 数值方法：解析叠加
- 主要假设/简化：有限谐波数、理想周期信号
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/fourier/index.html`

## 30. 声音实验（`sound`）

- 分类：波与声　源码：Java `simulations-java/simulations/sound`（179 个文件）
- 关键源文件：`src/javasound/MyOscillatorPlayer.java`、`src/javasound/Oscillator.java`、`src/javasound/OscillatorPlayer.java`、`src/javasound/SrrOscillatorPlayer.java`、`src/jass/contact/ARContactForce.java`、`src/jass/contact/BangForce.java`、`src/jass/contact/ContactForce.java`、`src/jass/contact/ContactForce2.java`
- 物理模型/公式：拍频 f_beat = |f₁−f₂|，拍周期 1/f_beat，λ = c/f
- 数值方法：解析 + 波形叠加
- 主要假设/简化：同振幅、同位置、线性叠加
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/sound/index.html`

## 31. 波的干涉（`wave-interference`）

- 分类：波与声　源码：Java `simulations-java/simulations/wave-interference`（302 个文件）
- 关键源文件：`src/edu/colorado/phet/waveinterference/AbstractVectorViewGraphic.java`、`src/edu/colorado/phet/waveinterference/AddWallPotentialButton.java`、`src/edu/colorado/phet/waveinterference/BarrierSideView.java`、`src/edu/colorado/phet/waveinterference/BFieldGraphic.java`、`src/edu/colorado/phet/waveinterference/ClearWaveControl.java`、`src/edu/colorado/phet/waveinterference/ColorizeCheckBoxMenuItem.java`、`src/edu/colorado/phet/waveinterference/DarkWave.java`、`src/edu/colorado/phet/waveinterference/EBFieldGraphic.java`
- 物理模型/公式：双缝波程差 Δr = d sinθ，相位差 Δφ = 2πΔr/λ；合振幅 2A|cos(Δφ/2)|
- 数值方法：解析（逐点求和）
- 主要假设/简化：相干单色波、远场近似
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/wave-interference/index.html`

## 32. 绳上的波（`wave-on-a-string`）

- 分类：波与声　源码：Flash `simulations-flash/simulations/wave-on-a-string`（57 个文件）
- 关键源文件：`src/Internationalizer.as`、`data/wave-on-a-string/localization/wave-on-a-string-strings_ar_SA.xml`、`data/wave-on-a-string/localization/wave-on-a-string-strings_ar.xml`、`data/wave-on-a-string/localization/wave-on-a-string-strings_be.xml`、`data/wave-on-a-string/localization/wave-on-a-string-strings_bs.xml`、`data/wave-on-a-string/localization/wave-on-a-string-strings_cs.xml`、`data/wave-on-a-string/localization/wave-on-a-string-strings_da.xml`、`data/wave-on-a-string/localization/wave-on-a-string-strings_de.xml`
- 物理模型/公式：v = √(T/μ)，λ = v/f，驻波 fₙ = nv/2L
- 数值方法：解析 + 波形动画
- 主要假设/简化：理想柔性弦、两端固定
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/wave-on-a-string/index.html`

## 33. 微波与物质（`microwaves`）

- 分类：热学　源码：Java `simulations-java/simulations/microwaves`（119 个文件）
- 关键源文件：`src/edu/colorado/phet/microwaves/CoffeeModule.java`、`src/edu/colorado/phet/microwaves/ManyMoleculesModule.java`、`src/edu/colorado/phet/microwaves/MicrowaveModule.java`、`src/edu/colorado/phet/microwaves/MicrowavesApplication.java`、`src/edu/colorado/phet/microwaves/MicrowavesConfig.java`、`src/edu/colorado/phet/microwaves/MicrowavesResources.java`、`src/edu/colorado/phet/microwaves/OneMoleculeModule.java`、`src/edu/colorado/phet/microwaves/SingleLineOfMoleculesModule2.java`
- 物理模型/公式：Q = mcΔT，P_abs = ηP，ΔT/Δt = ηP/(mc)
- 数值方法：解析 + 欧拉升温
- 主要假设/简化：水比热 4186 J/(kg·K)、忽略散热
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/microwaves/index.html`

## 34. 摩擦生热（`friction`）

- 分类：热学　源码：Flash `simulations-flash/simulations/friction`（57 个文件）
- 关键源文件：`src/Internationalizer.as`、`data/friction/localization/friction-strings_ar_SA.xml`、`data/friction/localization/friction-strings_ar.xml`、`data/friction/localization/friction-strings_be.xml`、`data/friction/localization/friction-strings_bs.xml`、`data/friction/localization/friction-strings_cs.xml`、`data/friction/localization/friction-strings_da.xml`、`data/friction/localization/friction-strings_de.xml`
- 物理模型/公式：f = μmg，a = −μg，s = v₀²/(2μg)，Q = f·s
- 数值方法：半隐式欧拉
- 主要假设/简化：干摩擦、水平面
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/friction/index.html`

## 35. 温室效应（`greenhouse`）

- 分类：热学　源码：Java `simulations-java/simulations/greenhouse`（145 个文件）
- 关键源文件：`src/edu/colorado/phet/greenhouse/BaseGreenhouseModule.java`、`src/edu/colorado/phet/greenhouse/ClockDelaySlider.java`、`src/edu/colorado/phet/greenhouse/GlassPaneControlPanel.java`、`src/edu/colorado/phet/greenhouse/GlassPaneModule.java`、`src/edu/colorado/phet/greenhouse/GreenhouseApplication.java`、`src/edu/colorado/phet/greenhouse/GreenhouseConfig.java`、`src/edu/colorado/phet/greenhouse/GreenhouseControlPanel.java`、`src/edu/colorado/phet/greenhouse/GreenhouseDefaults.java`
- 物理模型/公式：吸收 S(1−α)/4，发射 εσT⁴，平衡时二者相等；温室气体提高有效发射率的光学厚度
- 数值方法：迭代求平衡温度 + 一阶弛豫
- 主要假设/简化：单层大气模型、忽略环流
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/greenhouse/index.html`

## 36. 物质状态（`states-of-matter`）

- 分类：热学　源码：Java `simulations-java/simulations/states-of-matter`（177 个文件）
- 关键源文件：`src/edu/colorado/phet/statesofmatter/AtomicInteractionsApplication.java`、`src/edu/colorado/phet/statesofmatter/StatesOfMatterApplication.java`、`src/edu/colorado/phet/statesofmatter/StatesOfMatterBasicsApplication.java`、`src/edu/colorado/phet/statesofmatter/StatesOfMatterConstants.java`、`src/edu/colorado/phet/statesofmatter/StatesOfMatterGlobalState.java`、`src/edu/colorado/phet/statesofmatter/StatesOfMatterResources.java`、`src/edu/colorado/phet/statesofmatter/StatesOfMatterSimSharing.java`、`src/edu/colorado/phet/statesofmatter/StatesOfMatterStrings.java`
- 物理模型/公式：相态由 T 与熔点/沸点判定；v_rms = √(3RT/M)，平均动能 3kT/2
- 数值方法：解析
- 主要假设/简化：常压相变点、理想气体近似
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/states-of-matter/index.html`

## 37. 理想气体（`ideal-gas`）

- 分类：热学　源码：Java `simulations-java/simulations/ideal-gas`（429 个文件）
- 关键源文件：`src/edu/colorado/phet/idealgas/BalloonsAndBuoyancyApplication.java`、`src/edu/colorado/phet/idealgas/GasPropertiesApplication.java`、`src/edu/colorado/phet/idealgas/IdealGasConfig.java`、`src/edu/colorado/phet/idealgas/IdealGasLookAndFeel.java`、`src/edu/colorado/phet/idealgas/IdealGasResources.java`、`src/edu/colorado/phet/idealgas/ReversibleReactionsApplication.java`、`src/edu/colorado/phet/idealgas/collision/CollidableBody.java`、`src/edu/colorado/phet/idealgas/collision/Collision.java`
- 物理模型/公式：p = NkT/V；每个显示粒子代表 10²¹ 个分子；v_rms = √(3kT/m)
- 数值方法：压强一阶弛豫 + 粒子弹性碰壁
- 主要假设/简化：理想气体、忽略分子间作用
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/ideal-gas/index.html`

## 38. 能量的形式与转化（`energy-forms-and-changes`）

- 分类：热学　源码：Java `simulations-java/simulations/energy-forms-and-changes`（266 个文件）
- 关键源文件：`src/edu/colorado/phet/energyformsandchanges/EnergyFormsAndChangesApplication.java`、`src/edu/colorado/phet/energyformsandchanges/EnergyFormsAndChangesResources.java`、`src/edu/colorado/phet/energyformsandchanges/EnergyFormsAndChangesSimSharing.java`、`src/edu/colorado/phet/energyformsandchanges/common/EFACConstants.java`、`src/edu/colorado/phet/energyformsandchanges/energysystems/EnergySystemsModule.java`、`src/edu/colorado/phet/energyformsandchanges/intro/EFACIntroModule.java`、`src/edu/colorado/phet/energyformsandchanges/test/TestEnergyChunkDistribution.java`、`src/edu/colorado/phet/energyformsandchanges/common/model/Beaker.java`
- 物理模型/公式：P_有用 = ηP_in，P_损失 = (1−η)P_in，累计能量积分
- 数值方法：解析积分
- 主要假设/简化：稳态功率、忽略瞬态
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/energy-forms-and-changes/index.html`

## 39. 人体静电（`travoltage`）

- 分类：电与磁　源码：Java `simulations-java/simulations/travoltage`（151 个文件）
- 关键源文件：`src/edu/colorado/phet/travoltage/ArmNode.java`、`src/edu/colorado/phet/travoltage/DefaultLocationMap.java`、`src/edu/colorado/phet/travoltage/DoorknobNode.java`、`src/edu/colorado/phet/travoltage/ElectronSetNode.java`、`src/edu/colorado/phet/travoltage/HighlightNode.java`、`src/edu/colorado/phet/travoltage/JadeElectron.java`、`src/edu/colorado/phet/travoltage/JadeElectronNode.java`、`src/edu/colorado/phet/travoltage/JadeElectronSet.java`
- 物理模型/公式：Q 随摩擦累积、按湿度泄漏；V = Q/C，放电能量 ½CV²
- 数值方法：一阶累积/泄漏
- 主要假设/简化：人体电容恒定、放电阈值 3 kV
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/travoltage/index.html`

## 40. 半导体（`semiconductor`）

- 分类：电与磁　源码：Java `simulations-java/simulations/semiconductor`（203 个文件）
- 关键源文件：`src/edu/colorado/phet/semiconductor/SemiconductorApplication.java`、`src/edu/colorado/phet/semiconductor/SemiconductorResources.java`、`src/edu/colorado/phet/semiconductor/common/BorderGraphic.java`、`src/edu/colorado/phet/semiconductor/common/ClipGraphic.java`、`src/edu/colorado/phet/semiconductor/common/EnergySpaceRegion.java`、`src/edu/colorado/phet/semiconductor/common/ModelLocation.java`、`src/edu/colorado/phet/semiconductor/common/Particle.java`、`src/edu/colorado/phet/semiconductor/common/ParticleGraphic.java`
- 物理模型/公式：n_i ∝ T^(3/2)e^(−Eg/2kT)；PN 结 I = I₀(e^(qV/kT)−1)
- 数值方法：解析（Shockley 方程）
- 主要假设/简化：理想 diode、忽略串联电阻
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/semiconductor/index.html`

## 41. 导电性（`conductivity`）

- 分类：电与磁　源码：Java `simulations-java/simulations/conductivity`（118 个文件）
- 关键源文件：`src/edu/colorado/phet/conductivity/ConductivityApplication.java`、`src/edu/colorado/phet/conductivity/ConductivityResources.java`、`src/edu/colorado/phet/conductivity/Flashlight.java`、`src/edu/colorado/phet/conductivity/FlashlightGraphic.java`、`src/edu/colorado/phet/conductivity/Photon.java`、`src/edu/colorado/phet/conductivity/PhotonArrowGraphic.java`、`src/edu/colorado/phet/conductivity/common/ArrowShape.java`、`src/edu/colorado/phet/conductivity/common/ClipGraphic.java`
- 物理模型/公式：ρ(T) = ρ₀[1+α(T−T₀)]（金属）；半导体取指数型；R = ρL/A
- 数值方法：解析
- 主要假设/简化：均匀材料、忽略尺寸效应
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/conductivity/index.html`

## 42. 导线电阻（`resistance-in-a-wire`）

- 分类：电与磁　源码：Flash `simulations-flash/simulations/resistance-in-a-wire`（56 个文件）
- 关键源文件：`src/Internationalizer.as`、`data/resistance-in-a-wire/localization/resistance-in-a-wire-strings_am.xml`、`data/resistance-in-a-wire/localization/resistance-in-a-wire-strings_ar_SA.xml`、`data/resistance-in-a-wire/localization/resistance-in-a-wire-strings_ar.xml`、`data/resistance-in-a-wire/localization/resistance-in-a-wire-strings_az.xml`、`data/resistance-in-a-wire/localization/resistance-in-a-wire-strings_be.xml`、`data/resistance-in-a-wire/localization/resistance-in-a-wire-strings_bg.xml`、`data/resistance-in-a-wire/localization/resistance-in-a-wire-strings_bs.xml`
- 物理模型/公式：R = ρL/A，A = πd²/4
- 数值方法：解析
- 主要假设/简化：均匀截面、温度恒定
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/resistance-in-a-wire/index.html`

## 43. 无线电波（`radio-waves`）

- 分类：电与磁　源码：Java `simulations-java/simulations/radio-waves`（138 个文件）
- 关键源文件：`src/edu/colorado/phet/radiowaves/EmfConfig.java`、`src/edu/colorado/phet/radiowaves/EmfModule.java`、`src/edu/colorado/phet/radiowaves/RadioWavesApplication.java`、`src/edu/colorado/phet/radiowaves/RadioWavesConstants.java`、`src/edu/colorado/phet/radiowaves/RadioWavesResources.java`、`src/edu/colorado/phet/radiowaves/command/AddEmfModelElementCmd.java`、`src/edu/colorado/phet/radiowaves/command/AddTransmittingElectronCmd.java`、`src/edu/colorado/phet/radiowaves/command/DynamicFieldIsEnabledCmd.java`
- 物理模型/公式：f₀ = 1/(2π√(LC))，λ = c/f₀；失谐度 = |f₀−f_台|/f_台
- 数值方法：解析
- 主要假设/简化：理想 LC、忽略辐射阻尼
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/radio-waves/index.html`

## 44. 欧姆定律（`ohms-law`）

- 分类：电与磁　源码：Flash `simulations-flash/simulations/ohms-law`（61 个文件）
- 关键源文件：`src/Internationalizer.as`、`data/ohms-law/localization/ohms-law-strings_ar_SA.xml`、`data/ohms-law/localization/ohms-law-strings_ar.xml`、`data/ohms-law/localization/ohms-law-strings_be.xml`、`data/ohms-law/localization/ohms-law-strings_bg.xml`、`data/ohms-law/localization/ohms-law-strings_bs.xml`、`data/ohms-law/localization/ohms-law-strings_cs.xml`、`data/ohms-law/localization/ohms-law-strings_da.xml`
- 物理模型/公式：串联 R = R₁+R₂，并联 1/R = 1/R₁+1/R₂；I = V/R，分压/分流
- 数值方法：解析
- 主要假设/简化：理想导线与电源、忽略温度效应
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/ohms-law/index.html`

## 45. 气球与静电（`balloons`）

- 分类：电与磁　源码：Java `simulations-java/simulations/balloons`（113 个文件）
- 关键源文件：`src/edu/colorado/phet/balloons/BalloonDragger.java`、`src/edu/colorado/phet/balloons/BalloonDragListener.java`、`src/edu/colorado/phet/balloons/BalloonForces.java`、`src/edu/colorado/phet/balloons/BalloonHelpPainter.java`、`src/edu/colorado/phet/balloons/BalloonImage.java`、`src/edu/colorado/phet/balloons/BalloonPainter.java`、`src/edu/colorado/phet/balloons/BalloonsApplication.java`、`src/edu/colorado/phet/balloons/BalloonsResources.java`
- 物理模型/公式：F = k q₁q₂/d²，k = 8.99×10⁹；感应电荷使气球被墙面吸引
- 数值方法：解析
- 主要假设/简化：点电荷近似、悬挂平衡
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/balloons/index.html`

## 46. 法拉第定律（`faradays-law`）

- 分类：电与磁　源码：Flash `simulations-flash/simulations/faradays-law`（57 个文件）
- 关键源文件：`src/Internationalizer.as`、`data/faradays-law/localization/faradays-law-strings_ar_SA.xml`、`data/faradays-law/localization/faradays-law-strings_ar.xml`、`data/faradays-law/localization/faradays-law-strings_be.xml`、`data/faradays-law/localization/faradays-law-strings_bg.xml`、`data/faradays-law/localization/faradays-law-strings_bs.xml`、`data/faradays-law/localization/faradays-law-strings_ca.xml`、`data/faradays-law/localization/faradays-law-strings_cs.xml`
- 物理模型/公式：ε = −N dΦ/dt，Φ = B·A·e^(−(x/w)²)
- 数值方法：半隐式欧拉 + 数值微分
- 主要假设/简化：线圈面积恒定、磁场高斯型分布
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/faradays-law/index.html`

## 47. 法拉第电磁实验室（`faraday`）

- 分类：电与磁　源码：Java `simulations-java/simulations/faraday`（219 个文件）
- 关键源文件：`src/edu/colorado/phet/faraday/FaradayApplication.java`、`src/edu/colorado/phet/faraday/FaradayConstants.java`、`src/edu/colorado/phet/faraday/FaradayResources.java`、`src/edu/colorado/phet/faraday/FaradaySimSharing.java`、`src/edu/colorado/phet/faraday/FaradayStrings.java`、`src/edu/colorado/phet/faraday/GeneratorApplication.java`、`src/edu/colorado/phet/faraday/MagnetAndCompassApplication.java`、`src/edu/colorado/phet/faraday/MagnetsAndElectromagnetsApplication.java`
- 物理模型/公式：ε = NBAω sin(ωt)，ε_rms = ε₀/√2
- 数值方法：解析（正弦）
- 主要假设/简化：匀强磁场、匀速转动
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/faraday/index.html`

## 48. 电场中的电荷（`efield`）

- 分类：电与磁　源码：Java `simulations-java/simulations/efield`（120 个文件）
- 关键源文件：`src/edu/colorado/phet/efield/EFieldApplication.java`、`src/edu/colorado/phet/efield/EFieldResources.java`、`src/edu/colorado/phet/efield/EFieldSimulationPanel.java`、`src/edu/colorado/phet/efield/core/ParticleContainer.java`、`src/edu/colorado/phet/efield/core/ParticleFactory.java`、`src/edu/colorado/phet/efield/core/ParticleList.java`、`src/edu/colorado/phet/efield/core/RandomSystemFactory.java`、`src/edu/colorado/phet/efield/core/SystemFactory.java`
- 物理模型/公式：E = kΣqᵢr̂ᵢ/rᵢ²，V = kΣqᵢ/rᵢ
- 数值方法：解析叠加
- 主要假设/简化：点电荷、静电场
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/efield/index.html`

## 49. 电场曲棍球（`electric-hockey`）

- 分类：电与磁　源码：Java `simulations-java/simulations/electric-hockey`（79 个文件）
- 关键源文件：`src/edu/colorado/phet/electrichockey/BarrierList.java`、`src/edu/colorado/phet/electrichockey/Charge.java`、`src/edu/colorado/phet/electrichockey/ControlPanel.java`、`src/edu/colorado/phet/electrichockey/ElectricHockeyApplication.java`、`src/edu/colorado/phet/electrichockey/ElectricHockeyArrow.java`、`src/edu/colorado/phet/electrichockey/ElectricHockeySimulationPanel.java`、`src/edu/colorado/phet/electrichockey/ElectricHockeyStrings.java`、`src/edu/colorado/phet/electrichockey/FieldGrid.java`
- 物理模型/公式：F = kqQ/r²，冰球在电场中运动并与墙壁弹性碰撞
- 数值方法：半隐式欧拉 + 碰撞反射
- 主要假设/简化：点电荷、忽略磁场与摩擦
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/electric-hockey/index.html`

## 50. 电容器实验室（`capacitor-lab`）

- 分类：电与磁　源码：Java `simulations-java/simulations/capacitor-lab`（194 个文件）
- 关键源文件：`src/edu/colorado/phet/capacitorlab/CapacitorLabApplication.java`、`src/edu/colorado/phet/capacitorlab/CLConstants.java`、`src/edu/colorado/phet/capacitorlab/CLGlobalProperties.java`、`src/edu/colorado/phet/capacitorlab/CLImages.java`、`src/edu/colorado/phet/capacitorlab/CLPaints.java`、`src/edu/colorado/phet/capacitorlab/CLSimSharing.java`、`src/edu/colorado/phet/capacitorlab/CLStrings.java`、`src/edu/colorado/phet/capacitorlab/control/BatteryConnectionButtonNode.java`
- 物理模型/公式：C = ε₀ε_r A/d，Q = CV，U = ½CV²，E = V/d
- 数值方法：解析
- 主要假设/简化：平行板、边缘效应忽略
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/capacitor-lab/index.html`

## 51. 电池与电阻电路（`battery-resistor-circuit`）

- 分类：电与磁　源码：Java `simulations-java/simulations/battery-resistor-circuit`（177 个文件）
- 关键源文件：`src/edu/colorado/phet/batteryresistorcircuit/AngelPaint.java`、`src/edu/colorado/phet/batteryresistorcircuit/AverageCurrent.java`、`src/edu/colorado/phet/batteryresistorcircuit/BatteryResistorCircuitApplication.java`、`src/edu/colorado/phet/batteryresistorcircuit/BatteryResistorCircuitResources.java`、`src/edu/colorado/phet/batteryresistorcircuit/BatteryResistorCircuitSimulationPanel.java`、`src/edu/colorado/phet/batteryresistorcircuit/BatteryResistorCircuitStrings.java`、`src/edu/colorado/phet/batteryresistorcircuit/Electron.java`、`src/edu/colorado/phet/batteryresistorcircuit/Resistance.java`
- 物理模型/公式：I = ε/(R+r)，U = ε−Ir，P = I²R
- 数值方法：解析
- 主要假设/简化：理想电池 + 恒定内阻
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/battery-resistor-circuit/index.html`

## 52. 电池电压（`battery-voltage`）

- 分类：电与磁　源码：Java `simulations-java/simulations/battery-voltage`（156 个文件）
- 关键源文件：`src/edu/colorado/phet/batteryvoltage/Action.java`、`src/edu/colorado/phet/batteryvoltage/Battery.java`、`src/edu/colorado/phet/batteryvoltage/BatteryImagePainter.java`、`src/edu/colorado/phet/batteryvoltage/BatteryVoltageApplication.java`、`src/edu/colorado/phet/batteryvoltage/BatteryVoltageResources.java`、`src/edu/colorado/phet/batteryvoltage/BatteryVoltageSimulationPanel.java`、`src/edu/colorado/phet/batteryvoltage/GaugeUpdate.java`、`src/edu/colorado/phet/batteryvoltage/GuiToPaint.java`
- 物理模型/公式：U = ε−Ir，短路电流 ε/r，最大输出功率条件 R = r
- 数值方法：解析
- 主要假设/简化：同上
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/battery-voltage/index.html`

## 53. 电荷与电场（`charges-and-fields-scala`）

- 分类：电与磁　源码：Java `simulations-java/simulations/charges-and-fields-scala`（5 个文件）
- 关键源文件：`scala-src/edu/colorado/phet/chargesandfields/ChargesAndFieldsApplication.scala`
- 物理模型/公式：E = kΣqᵢr̂ᵢ/rᵢ²，V = kΣqᵢ/rᵢ
- 数值方法：解析叠加
- 主要假设/简化：点电荷、二维平面
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/charges-and-fields-scala/index.html`

## 54. 电荷与电场（Flash 版）（`charges-and-fields`）

- 分类：电与磁　源码：Flash `simulations-flash/simulations/charges-and-fields`（72 个文件）
- 关键源文件：`src/Charge.as`、`src/ChargeGroup.as`、`src/ControlButton.as`、`src/GUI.as`、`src/Internationalizer.as`、`src/Observable.as`、`src/Observer.as`、`src/ObserverClip.as`
- 物理模型/公式：同上
- 数值方法：解析叠加
- 主要假设/简化：同上
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/charges-and-fields/index.html`

## 55. 电路中的信号（`signal-circuit`）

- 分类：电与磁　源码：Java `simulations-java/simulations/signal-circuit`（119 个文件）
- 关键源文件：`src/edu/colorado/phet/signalcircuit/AngleListener.java`、`src/edu/colorado/phet/signalcircuit/Arrow.java`、`src/edu/colorado/phet/signalcircuit/BatteryForce.java`、`src/edu/colorado/phet/signalcircuit/Chandelier.java`、`src/edu/colorado/phet/signalcircuit/ClosedPropagator.java`、`src/edu/colorado/phet/signalcircuit/ElectronPainter.java`、`src/edu/colorado/phet/signalcircuit/Friction.java`、`src/edu/colorado/phet/signalcircuit/InsidePropagator.java`
- 物理模型/公式：U_C = ε(1−e^(−t/RC))，I = (ε/R)e^(−t/RC)，τ = RC
- 数值方法：解析（RC 充电）
- 主要假设/简化：理想电容与电阻
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/signal-circuit/index.html`

## 56. 电路搭建实验室（`circuit-construction-kit`）

- 分类：电与磁　源码：Java `simulations-java/simulations/circuit-construction-kit`（317 个文件）
- 关键源文件：`src/edu/colorado/phet/circuitconstructionkit/CCKDeveloperDialog.java`、`src/edu/colorado/phet/circuitconstructionkit/CCKModule.java`、`src/edu/colorado/phet/circuitconstructionkit/CCKParameters.java`、`src/edu/colorado/phet/circuitconstructionkit/CCKResources.java`、`src/edu/colorado/phet/circuitconstructionkit/CCKSimSharing.java`、`src/edu/colorado/phet/circuitconstructionkit/CCKStrings.java`、`src/edu/colorado/phet/circuitconstructionkit/CCKViewState.java`、`src/edu/colorado/phet/circuitconstructionkit/CircuitConstructionKitACApplication.java`
- 物理模型/公式：串并联等效电阻 + KCL/KVL 求解各支路电流
- 数值方法：解析（线性电路）
- 主要假设/简化：理想元件、稳态
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/circuit-construction-kit/index.html`

## 57. 磁体内部（`inside-magnets`）

- 分类：电与磁　源码：Java `simulations-java/simulations/inside-magnets`（30 个文件）
- 关键源文件：`src/edu/colorado/phet/insidemagnets/Cell.java`、`src/edu/colorado/phet/insidemagnets/InsideMagnetsApplication.java`、`src/edu/colorado/phet/insidemagnets/InsideMagnetsCanvas.java`、`src/edu/colorado/phet/insidemagnets/InsideMagnetsControlPanel.java`、`src/edu/colorado/phet/insidemagnets/InsideMagnetsModel.java`、`src/edu/colorado/phet/insidemagnets/InsideMagnetsModule.java`、`src/edu/colorado/phet/insidemagnets/Lattice.java`、`src/edu/colorado/phet/insidemagnets/LatticeView.java`
- 物理模型/公式：条形磁铁内外磁场方向；B 随距离衰减
- 数值方法：解析（偶极近似）
- 主要假设/简化：静态磁场、探针无扰动
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/inside-magnets/index.html`

## 58. 辐射电荷（`radiating-charge`）

- 分类：电与磁　源码：Flex `simulations-flex/simulations/radiating-charge`（47 个文件）
- 关键源文件：`data/radiating-charge/localization/radiating-charge-strings_bs.xml`、`data/radiating-charge/localization/radiating-charge-strings_cs.xml`、`data/radiating-charge/localization/radiating-charge-strings_da.xml`、`data/radiating-charge/localization/radiating-charge-strings_de.xml`、`data/radiating-charge/localization/radiating-charge-strings_el.xml`、`data/radiating-charge/localization/radiating-charge-strings_en.xml`、`data/radiating-charge/localization/radiating-charge-strings_es_PE.xml`、`data/radiating-charge/localization/radiating-charge-strings_es.xml`
- 物理模型/公式：拉莫尔公式 P = q²a²/(6πε₀c³)，a = Aω²
- 数值方法：解析
- 主要假设/简化：非相对论、偶极近似
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/radiating-charge/index.html`

## 59. 光学量子控制（`optical-quantum-control`）

- 分类：近代物理　源码：Java `simulations-java/simulations/optical-quantum-control`（107 个文件）
- 关键源文件：`src/edu/colorado/phet/opticalquantumcontrol/OpticalQuantumControlApplication.java`、`src/edu/colorado/phet/opticalquantumcontrol/OQCConstants.java`、`src/edu/colorado/phet/opticalquantumcontrol/OQCResources.java`、`src/edu/colorado/phet/opticalquantumcontrol/charts/FlattenedChart.java`、`src/edu/colorado/phet/opticalquantumcontrol/charts/FourierSumPlot.java`、`src/edu/colorado/phet/opticalquantumcontrol/charts/PulseChart.java`、`src/edu/colorado/phet/opticalquantumcontrol/debug/BoundsDebugger.java`、`src/edu/colorado/phet/opticalquantumcontrol/enums/AbstractEnum.java`
- 物理模型/公式：二能级拉比振荡 P_e = (Ω²/Ω′²)sin²(Ω′t/2)，Ω′ = √(Ω²+Δ²)
- 数值方法：解析
- 主要假设/简化：旋转波近似、无退相干
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/optical-quantum-control/index.html`

## 60. 光电效应（`photoelectric`）

- 分类：近代物理　源码：Java `simulations-java/simulations/photoelectric`（117 个文件）
- 关键源文件：`src/edu/colorado/phet/photoelectric/PhotoelectricApplication.java`、`src/edu/colorado/phet/photoelectric/PhotoelectricConfig.java`、`src/edu/colorado/phet/photoelectric/PhotoelectricResources.java`、`src/edu/colorado/phet/photoelectric/controller/BeamControl.java`、`src/edu/colorado/phet/photoelectric/controller/BeamControlModeAction.java`、`src/edu/colorado/phet/photoelectric/controller/IntensityReadout.java`、`src/edu/colorado/phet/photoelectric/controller/PhotoelectricControlPanel.java`、`src/edu/colorado/phet/photoelectric/controller/SpectrumSliderWithReadout.java`
- 物理模型/公式：E_k,max = hc/λ − W，U_s = E_k/e，λ₀ = hc/W
- 数值方法：解析
- 主要假设/简化：单光子吸收、逸出功恒定
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/photoelectric/index.html`

## 61. 分子与光（`molecules-and-light`）

- 分类：近代物理　源码：Java `simulations-java/simulations/molecules-and-light`（62 个文件）
- 关键源文件：`src/edu/colorado/phet/moleculesandlight/MoleculesAndLightApplication.java`、`src/edu/colorado/phet/moleculesandlight/MoleculesAndLightConfig.java`、`src/edu/colorado/phet/moleculesandlight/MoleculesAndLightModule.java`、`src/edu/colorado/phet/moleculesandlight/MoleculesAndLightResources.java`、`src/edu/colorado/phet/moleculesandlight/view/MoleculesAndLightCanvas.java`、`src/edu/colorado/phet/moleculesandlight/view/MoleculesAndLightControlPanel.java`、`src/edu/colorado/phet/moleculesandlight/view/QuadEmissionFrequencyControlPanel.java`、`src/edu/colorado/phet/moleculesandlight/view/SpectrumWindow.java`
- 物理模型/公式：红外吸收带按分子振动模式匹配；吸收率随光强线性
- 数值方法：解析（谱带查表）
- 主要假设/简化：忽略压力展宽与多普勒展宽
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/molecules-and-light/index.html`

## 62. 卢瑟福散射（`rutherford-scattering`）

- 分类：近代物理　源码：Java `simulations-java/simulations/rutherford-scattering`（107 个文件）
- 关键源文件：`src/edu/colorado/phet/rutherfordscattering/RSConstants.java`、`src/edu/colorado/phet/rutherfordscattering/RSResources.java`、`src/edu/colorado/phet/rutherfordscattering/RutherfordScatteringApplication.java`、`src/edu/colorado/phet/rutherfordscattering/control/PlumPuddingAtomControlPanel.java`、`src/edu/colorado/phet/rutherfordscattering/control/RSAbstractControlPanel.java`、`src/edu/colorado/phet/rutherfordscattering/control/RutherfordAtomControlPanel.java`、`src/edu/colorado/phet/rutherfordscattering/event/GunFiredEvent.java`、`src/edu/colorado/phet/rutherfordscattering/event/GunFiredListener.java`
- 物理模型/公式：库仑散射 tan(θ/2) = q₁q₂/(2Eb)，r_min = C(1+1/sin(θ/2))
- 数值方法：速度 Verlet，12 子步，无量纲化 C=q₁q₂/(2E)
- 主要假设/简化：点核、忽略电子屏蔽与核力
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/rutherford-scattering/index.html`

## 63. 斯特恩—盖拉赫实验（`stern-gerlach`）

- 分类：近代物理　源码：Flash `simulations-flash/simulations/stern-gerlach`（47 个文件）
- 关键源文件：`src/Internationalizer.as`、`src/SGBox.as`、`src/SGSystem.as`、`src/SoundMaker.as`、`src/SpinParticle.as`、`src/Util.as`、`src/ViewCalculator.as`、`data/stern-gerlach/localization/stern-gerlach-strings_be.xml`
- 物理模型/公式：Δz = ½a(L/v)²，a = μ_B ∂B/∂z / m_Ag；自旋投影只有 ±½
- 数值方法：解析
- 主要假设/简化：银原子、磁场线性梯度、小偏转
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/stern-gerlach/index.html`

## 64. 核物理（`nuclear-physics`）

- 分类：近代物理　源码：Java `simulations-java/simulations/nuclear-physics`（314 个文件）
- 关键源文件：`src/edu/colorado/phet/nuclearphysics/AlphaDecayApplication.java`、`src/edu/colorado/phet/nuclearphysics/BetaDecayApplication.java`、`src/edu/colorado/phet/nuclearphysics/NuclearFissionApplication.java`、`src/edu/colorado/phet/nuclearphysics/NuclearPhysicsConstants.java`、`src/edu/colorado/phet/nuclearphysics/NuclearPhysicsResources.java`、`src/edu/colorado/phet/nuclearphysics/NuclearPhysicsStrings.java`、`src/edu/colorado/phet/nuclearphysics/RadioactiveDatingGameApplication.java`、`src/edu/colorado/phet/nuclearphysics/common/Cleanupable.java`
- 物理模型/公式：N = N₀e^(−λt)，T½ = ln2/λ，A = λN
- 数值方法：解析
- 主要假设/简化：单一衰变模式、核数统计近似
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/nuclear-physics/index.html`

## 65. 核磁共振成像（`mri`）

- 分类：近代物理　源码：Java `simulations-java/simulations/mri`（183 个文件）
- 关键源文件：`src/edu/colorado/phet/mri/MriApplication.java`、`src/edu/colorado/phet/mri/MriConfig.java`、`src/edu/colorado/phet/mri/MriResources.java`、`src/edu/colorado/phet/mri/controller/AbstractMriModule.java`、`src/edu/colorado/phet/mri/controller/DetectorControl.java`、`src/edu/colorado/phet/mri/controller/EmRepSelector.java`、`src/edu/colorado/phet/mri/controller/FadingMagnetControl.java`、`src/edu/colorado/phet/mri/controller/GradientMagnetControl.java`
- 物理模型/公式：f₀ = (γ/2π)B₀ = 42.58 MHz/T；信号 ∝ (1−e^(−TE/T₁))e^(−TE/T₂)
- 数值方法：解析（自旋回波）
- 主要假设/简化：质子成像、单组织体素
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/mri/index.html`

## 66. 气体放电灯（`discharge-lamps`）

- 分类：近代物理　源码：Java `simulations-java/simulations/discharge-lamps`（166 个文件）
- 关键源文件：`src/edu/colorado/phet/dischargelamps/DischargeLampModule.java`、`src/edu/colorado/phet/dischargelamps/DischargeLampsApplication.java`、`src/edu/colorado/phet/dischargelamps/DischargeLampsConfig.java`、`src/edu/colorado/phet/dischargelamps/DischargeLampsResources.java`、`src/edu/colorado/phet/dischargelamps/MultipleAtomModule.java`、`src/edu/colorado/phet/dischargelamps/ShowActualButton.java`、`src/edu/colorado/phet/dischargelamps/SingleAtomModule.java`、`src/edu/colorado/phet/dischargelamps/control/AtomTypeChooser.java`
- 物理模型/公式：电子碰撞激发 → 自发辐射，谱线由能级差决定
- 数值方法：解析（谱线查表）
- 主要假设/简化：低压气体、忽略自吸收
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/discharge-lamps/index.html`

## 67. 氢原子模型（`hydrogen-atom`）

- 分类：近代物理　源码：Java `simulations-java/simulations/hydrogen-atom`（210 个文件）
- 关键源文件：`src/edu/colorado/phet/hydrogenatom/HAConstants.java`、`src/edu/colorado/phet/hydrogenatom/HADefaults.java`、`src/edu/colorado/phet/hydrogenatom/HAResources.java`、`src/edu/colorado/phet/hydrogenatom/HASimSharing.java`、`src/edu/colorado/phet/hydrogenatom/HydrogenAtomApplication.java`、`src/edu/colorado/phet/hydrogenatom/control/AtomicModelSelector.java`、`src/edu/colorado/phet/hydrogenatom/control/CloseButtonNode.java`、`src/edu/colorado/phet/hydrogenatom/control/DeBroglieViewControl.java`
- 物理模型/公式：Eₙ = −13.6/n² eV；1/λ = R(1/n₁²−1/n₂²)
- 数值方法：解析
- 主要假设/简化：玻尔模型、无限核质量近似
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/hydrogen-atom/index.html`

## 68. 量子束缚态（`bound-states`）

- 分类：近代物理　源码：Java `simulations-java/simulations/bound-states`（210 个文件）
- 关键源文件：`src/edu/colorado/phet/boundstates/BandStructureApplication.java`、`src/edu/colorado/phet/boundstates/BoundStatesApplication.java`、`src/edu/colorado/phet/boundstates/BSAbstractApplication.java`、`src/edu/colorado/phet/boundstates/BSConstants.java`、`src/edu/colorado/phet/boundstates/BSResources.java`、`src/edu/colorado/phet/boundstates/CovalentBondsApplication.java`、`src/edu/colorado/phet/boundstates/color/BSBlackColorScheme.java`、`src/edu/colorado/phet/boundstates/color/BSColorScheme.java`
- 物理模型/公式：Eₙ = n²π²ħ²/(2mL²)（无限深阱），只统计 Eₙ < V₀ 的态
- 数值方法：解析（近似）
- 主要假设/简化：无限深阱近似有限深阱，界面已注明
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/bound-states/index.html`

## 69. 量子波干涉（`quantum-wave-interference`）

- 分类：近代物理　源码：Java `simulations-java/simulations/quantum-wave-interference`（357 个文件）
- 关键源文件：`src/edu/colorado/phet/quantumwaveinterference/DavissonGermerApplication.java`、`src/edu/colorado/phet/quantumwaveinterference/QuantumWaveInterferenceApplication.java`、`src/edu/colorado/phet/quantumwaveinterference/QWIConstants.java`、`src/edu/colorado/phet/quantumwaveinterference/QWIFrameSetup.java`、`src/edu/colorado/phet/quantumwaveinterference/QWILookAndFeel.java`、`src/edu/colorado/phet/quantumwaveinterference/QWIModule.java`、`src/edu/colorado/phet/quantumwaveinterference/QWIOptionsMenu.java`、`src/edu/colorado/phet/quantumwaveinterference/QWIPhetLookAndFeel.java`
- 物理模型/公式：λ = h/p ≈ 1.226/√V nm，条纹间距 Δy = λL/d
- 数值方法：解析
- 主要假设/简化：非相对论电子、单缝衍射忽略
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/quantum-wave-interference/index.html`

## 70. 量子隧穿（`quantum-tunneling`）

- 分类：近代物理　源码：Java `simulations-java/simulations/quantum-tunneling`（141 个文件）
- 关键源文件：`src/edu/colorado/phet/quantumtunneling/QTConstants.java`、`src/edu/colorado/phet/quantumtunneling/QTResources.java`、`src/edu/colorado/phet/quantumtunneling/QuantumTunnelingApplication.java`、`src/edu/colorado/phet/quantumtunneling/color/BlackColorScheme.java`、`src/edu/colorado/phet/quantumtunneling/color/ColorSchemeDialog.java`、`src/edu/colorado/phet/quantumtunneling/color/QTColorScheme.java`、`src/edu/colorado/phet/quantumtunneling/color/QTColorSchemeMenu.java`、`src/edu/colorado/phet/quantumtunneling/color/WhiteColorScheme.java`
- 物理模型/公式：κ = √(2m(V₀−E))/ħ，T ≈ 16E(V₀−E)/V₀²·e^(−2κa)
- 数值方法：解析（WKB 近似）
- 主要假设/简化：矩形势垒、单粒子、忽略多次反射
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/quantum-tunneling/index.html`

## 71. 黑体辐射光谱（`blackbody-spectrum`）

- 分类：近代物理　源码：Flash `simulations-flash/simulations/blackbody-spectrum`（49 个文件）
- 关键源文件：`src/ControlButton.as`、`src/Internationalizer.as`、`data/blackbody-spectrum/localization/blackbody-spectrum-strings_af.xml`、`data/blackbody-spectrum/localization/blackbody-spectrum-strings_ar.xml`、`data/blackbody-spectrum/localization/blackbody-spectrum-strings_be.xml`、`data/blackbody-spectrum/localization/blackbody-spectrum-strings_bs.xml`、`data/blackbody-spectrum/localization/blackbody-spectrum-strings_cs.xml`、`data/blackbody-spectrum/localization/blackbody-spectrum-strings_da.xml`
- 物理模型/公式：普朗克定律 B_λ = 2hc²/λ⁵·1/(e^(hc/λkT)−1)，λ_maxT = 2.898×10⁻³，M = σT⁴
- 数值方法：解析
- 主要假设/简化：理想黑体、热平衡
- 验收：源码盘点 ✓　模型迁移 ✓　交互 ✓　数值 ✓　浏览器 ✓
- 入口：`/physics-lab/blackbody-spectrum/index.html`
