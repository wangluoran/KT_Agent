# 物理实验台：71 个 PhET 物理实验的中文浏览器实现

本目录是 KT-Agent「物理实验台」的新实验实现，目标是把原仓库里只存在于 Java / Flash / Flex 的 71 个物理实验，改写成**纯本地、无插件、可触摸操作**的中文网页实验。

运行时不联网、不加载 CDN、不依赖 Java/Flash/Ruffle，所有页面由 KT-Agent 现有的静态路由直接提供。

## 目录结构

```
public/physics-lab/
├── _shared/
│   ├── core.js       统一运行器：挂载、固定步长积分、画布/DPR、控件、读数、曲线、工具、保存、自检
│   ├── core.css      实验台样式（桌面 + 触屏）
│   └── physics.js    物理常量与通用算法（snell、rk4、planckLambda、hydrogenE…）
├── exp/
│   ├── optics.js       光学 5
│   ├── mechanics1.js   力学 12
│   ├── mechanics2.js   力学 11
│   ├── waves.js        波与声 4
│   ├── thermo.js       热学 6
│   ├── em.js           电与磁 20
│   ├── quantum.js      近代物理 13
│   └── index.js        汇总为 registry（id → 实验对象）
├── <id>/index.html   71 个入口页（构建生成，内容相同，仅标题与默认 id 不同）
├── registry.json     注册表：标题、分类、任务、参数、来源、五项验收状态
└── package.json      仅为让 Node 以 ESM 读取 exp/*.js
```

## 实验对象契约

每个实验是一个声明式对象，运行器负责其余一切：

```js
{
  id, title, en, category, topics, source: { platform, path },
  task,                       // 中文操作任务
  params: [{ key, label, min, max, step, value, unit, digits, kind }],
  tools: ['ruler' | 'protractor' | 'timer'],
  plot: { series: [{ key, label, color }] },     // 时间序列曲线
  relation: { xLabel, yLabel, series(state) },   // 静态关系曲线（如折射角-入射角）
  create(state) -> model,
  draw(g, model, state, info)
}
```

`model` 需要实现：

| 方法 | 作用 |
|---|---|
| `step(dt, state)` | 推进物理状态，`dt` 固定为 1/120 s |
| `readout()` | 返回 `[{label, value, unit, digits}]`，读数必须来自仿真状态 |
| `getState()` / `setState(s)` | 状态保存与恢复 |
| `reset()` | 重置 |
| `sample()` | 可选，供曲线采样 |
| `setParam(k, v, state)` | 可选，参数变化时的专用处理（如重新初始化） |
| `hitTest` / `onPointerDown/Move/Up` | 可选，拖拽交互（运行器会传入画布宽高） |

## 通用能力（由运行器统一提供）

- 开始 / 暂停、重置、0.5×–2× 速度、保存状态 / 恢复状态（`localStorage`，按实验 ID 隔离）、导出 CSV。
- 尺子、量角器、秒表（按实验声明启用），测量值直接读画布坐标，不做二次换算。
- 画布按设备像素比渲染，舞台固定 16:10 并随窗口自适应（不再随窗口高度无限拉高）；曲线区在画布下方独立成条，不覆盖实验场景。
- 控件与布局在窄屏自动单列，指针事件同时支持鼠标与触屏。
- 挂载后会先推进一个极小步（0.5 ms），保证首帧绘制时模型已写出派生字段，避免"打开就是空白"。
- 自检：`?selftest=1` 同步跑 120 帧，检查读数数量与有限性、画布非空、控件齐全，把结果写到 `<html data-selftest="pass">`。
- 首帧检查：`?drawtest=1` 不推物理直接绘制一次并渲染读数，用于捕获"首帧 undefined"类错误。
- 拖拽检查：`?dragtest=1` 模拟按下—移动—松开并推进 120 帧，检查模型状态仍为有限值，用于捕获拖拽后目标飞出画面等问题。

## 本轮可用性修复

真机验收暴露出的问题不是物理模型错误，而是渲染与交互的共性缺陷，已统一修正：

| 现象 | 根因 | 修复 |
|---|---|---|
| 打开页面整页空白、右侧无读数（如“行走的人”） | 首帧 `acc < DT` 不推进物理，`draw` 读到只在 `step` 里赋值的字段（如 `m.x`），抛错中断整页渲染 | 挂载后先跑一个 0.5 ms 的极小步；`draw`/`readout` 各自 try/catch，单帧异常不再拖垮整页 |
| 场景被压在底部、画布上方大片空白、右下角被曲线区遮挡 | 画布高度随窗口高度无限拉伸（曾达 930×820），原设计为 900×560；曲线区固定叠在画布右下 | 舞台固定 16:10 并按可用高度反算宽度；曲线区移到画布下方独立条带，不再覆盖场景 |
| 迷宫拖拽“一拖就消失” | 位置用归一化坐标（0–1），速度却按 px/s 累加，单步位移可达 5 个画面宽度，碰撞回弹把球推出画布 | 速度改为归一化单位并限速，加速度按 900 px 折算；球到指针附近自动卸力 |
| 抛体等场景内容过小、显得空 | 世界坐标固定映射到 160 m × 70 m，初始参数下轨迹只占画布一角 | 按当前初速度/角度/重力反算理想射程与最大高度，等比自适应缩放（抛体已改，其余按各自世界尺度绘制） |
| “电路中的信号”没有开关、一打开就已充满、看不到充电过程 | 模型初始 `closed = true`；默认 τ = 60 Ω × 1000 μF = 0.06 s，0.3 s 内结束；灯泡亮度用未初始化电流 | 新增开关（默认断开，闭合才开始并清空曲线）；默认改为 200 Ω / 2000 μF（τ = 0.4 s）；灯泡随电流发光、导线圆点示意电流方向；读数改 mA/mW 并区分“充电中/已充满/开关断开” |
| “电路搭建实验室”“欧姆定律”切到并联后电路画错、读数对不上 | 并联仍按单回路画（三/两个电阻并排在同一根导线上、电源被导线短接）；混联时 R₂/R₃ 电流误用 V/R，KCL 把三条支路电流全加起来 | 并联改为“电源 + 上下汇流排 + 竖直支路”的标准接法，带节点圆点与支路电流箭头；串联回路在电源处断开，不再被导线短接；混联按阻值反比分流 I₂ = I·R₃/(R₂+R₃)，KCL 校验收为 I₁ = I₂+I₃；三种拓扑都标注各支路电流与等效电阻 |

## 构建与验收

```bash
node scripts/build_physics_lab.mjs        # 生成 71 个入口页 + registry.json
node scripts/verify_physics_lab.mjs       # 数值验收（物理锚点断言）
node scripts/serve_physics_lab.mjs        # 本地静态服务 :8899（仅验收用）
node scripts/browser_test_physics_lab.mjs # headless Chrome 逐页跑 120 帧
node scripts/source_inventory.mjs         # 盘点 PhET 源码目录与关键文件
node scripts/apply_verification.mjs       # 合并验收状态，生成验收矩阵
```

`verify_physics_lab.mjs` 的锚点不是“跑通即可”，而是用解析解对照仿真读数，例如：

- 折射：`n₁sin i = n₂sin r`
- 单摆：`T = 2π√(L/g)`；弹簧：`T = 2π√(m/k)`
- 碰撞：`p = m₁v₁ + m₂v₂`；斜面：`a = g(sinθ − μcosθ)`
- 电路：`I = ε/(R+r)`、`Q = CV`、`KCL`
- 气体：`pV = NkT`；物态：`v_rms = √(3RT/M)`
- 光电：`E_k = hc/λ − W`；氢原子：`1/λ = R(1/n₂² − 1/n₁²)`
- 黑体：`λ_max·T = 2.898×10⁻³ m·K`；隧穿：`T ≈ 16E(V₀−E)/V₀²·e^(−2κa)`

## 接入点

| 位置 | 改动 |
|---|---|
| `kt/physics_lab.py` | 新增：读取 `registry.json`，只暴露浏览器验收通过的实验 |
| `kt/web/server.py` | `/api/experiments` 合并这 71 个实验，并返回 `physics_lab` 统计 |
| `kt/phet_simulations.py` | `clean_simulation_block` 接受 `/physics-lab/` 的实验 ID |
| `public/lab.js` | `openExperiment` 允许 `/physics-lab/` 前缀 |

课件里的 simulation block 使用同样的 `sim_id / title / task / src` 结构，`src` 形如 `/physics-lab/ohms-law/index.html`。

## 增加一个新实验

1. 在 `exp/<分类>.js` 里新增实验对象，补 `create/step/readout/draw`。
2. 加进该文件末尾的默认导出数组。
3. 运行 `node scripts/build_physics_lab.mjs` 生成页面与注册表，刷新实验台即可看到。

## 边界说明

- 这是**按原源码物理模型重写**的实现，不是原 Java/Flash 代码的转译执行；美术资源未复制，界面按实验台风格重绘。
- 源码盘点给出每个实验对应的原目录与关键文件；模型假设与简化写在 `docs/physics-lab-experiments.md` 的逐实验条目里。
- 少数实验（如束缚态）使用无限深阱近似统计束缚态数量，界面上已注明“近似”，不作为精确求解器。
