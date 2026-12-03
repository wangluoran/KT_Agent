# physics-kit 1.1.0 — 初中物理语义图元与场景库

一个纯前端、零第三方依赖的 SVG 物理示意图库。**场景 JSON 只描述实体、参数和语义关系，不在节点上写 `x / y` 像素坐标**；布局器负责计算节点位置、锚点、连接器、部分力学几何约束并输出 SVG。

## 快速开始

1. 解压项目。
2. 直接用浏览器打开 `preview.html`，不需要启动服务器、安装 Node 包或联网。
3. 按“力学与运动 / 电与磁 / 光、热与声 / 实验操作 / 能量与工程实践”分组切换场景。
4. 可在右侧修改 JSON，点击“渲染 JSON”；用“导出 SVG”下载矢量图，或用“导出场景 JSON”导出语义场景。

运行自动验证（可选，需要本机 Node.js）：

```bash
node validate.js
```

## 项目结构

```text
physics-kit/
  manifest.json           # 组件参数、锚点、层级及场景索引
  physics-kit.js          # 原生 JS：图元绘制、锚点、语义布局与 SVG 渲染
  preview.html            # 本地预览、类别筛选、JSON 编辑和 SVG/JSON 导出
  components/*.svg        # 85 个图元的参考 SVG
  scenes/*.json           # 128 个语义场景（每个场景一个文件）
  scenes/index.json       # 场景目录、分类、说明和 SVG 文件索引
  rendered-scenes/*.svg   # 对应 128 个场景的预渲染 SVG，可直接嵌入题目/讲义
  validate.js             # 零第三方依赖的自动检查
```

## 覆盖规模

- **85 个可参数化 SVG 图元**，每个图元都通过组件渲染器返回 `svg`、`anchors` 和可用范围信息。
- **128 个语义场景 JSON**，按五个知识板块分类，覆盖杠杆与人体杠杆、滑轮组和起重机械、连通器与压强、惯性、浮沉条件、简单机械、家庭电路、继电器、电机与电磁感应、光学器具、热学、声学、常见测量仪器、探究实验、能源转化和工程实践等。
- **128 个对应预渲染 SVG**，可用于静态展示或检查。
- 预览页直接引用内嵌场景对象，因此以 `file://` 方式打开不会因为浏览器禁止本地 `fetch()` 而缺少场景。磁盘中的场景 JSON 同步提供给外部程序或 LLM 调用。

## API

### 渲染单个图元

```js
const pulley = PhysicsKit.renderComponent('pulley', {
  x: 240,
  y: 120,
  radius: 48,
  fixed: true
});

console.log(pulley.svg);
console.log(pulley.anchors.center); // [240, 120]
console.log(pulley.anchors.left);   // [192, 120]
```

`x/y` 在单个图元 API 中是渲染器输入；**它们不应该出现在语义场景的 `nodes[]` 条目里**。

### 渲染语义场景

```js
const scene = {
  id: 'example-lever',
  title: '杠杆与力臂',
  category: '力学与运动',
  canvas: { width: 1000, height: 600 },
  nodes: [
    { id: 'bar', type: 'lever', length: 420, angle: 0 },
    {
      id: 'O', type: 'pivot',
      placement: {
        relativeTo: 'bar', relation: 'below',
        gap: 0, align: 'axis', anchor: 'apex'
      }
    }
  ],
  leverDiagrams: [{
    lever: 'bar', pivot: 'O', showArms: true,
    forces: [
      { at: 'bar.leftEnd', vector: [0, -68], label: 'F₁' },
      { at: 'bar.rightEnd', vector: [0, 62], label: 'F₂' }
    ]
  }]
};

const result = PhysicsKit.renderScene(scene, { strict: true });
document.body.innerHTML = result.svg;
console.log(result.layout.rendered.bar.anchors.leftEnd);
```

浏览器侧在加载 `physics-kit.js` 后使用全局 `PhysicsKit`。Node.js 中可 `require('./physics-kit.js')`。常用接口：

- `PhysicsKit.renderComponent(type, params)`：绘制单个图元，返回 `{ svg, anchors, bounds }`。
- `PhysicsKit.renderScene(scene, { strict: true })`：绘制整张语义场景，返回 `{ svg, layout }`。
- `PhysicsKit.validateScene(scene)`：检查未知图元、重复 ID、缺失引用，以及场景节点上是否直接写入 `x / y`。
- `PhysicsKit.gallerySvg(type)`：生成组件库卡片预览。
- `PhysicsKit.exportSceneSvg(scene)`：导出渲染结果。

## 场景布局契约

### 节点定位

场景节点可以用以下语义关系描述布局：

```json
{
  "id": "A",
  "type": "block",
  "mass": 4,
  "hangingFrom": {
    "node": "P",
    "anchor": "right",
    "drop": 150,
    "attachAnchor": "top"
  }
}
```

支持的主要关系包括：

- `placement.region`：使用 `center / top / bottom / left / right / upper-left / upper-right / lower-left / lower-right` 等语义区域。
- `placement.relativeTo + relation`：使用 `leftOf / rightOf / above / below` 相对另一个节点布局；`gap` 表示相对留白，不是节点绝对坐标。
- `attach`：将组件锚点贴合到支撑物的指定位置。
- `hangingFrom`：将物体的指定锚点垂直悬挂在另一组件的锚点下方。
- `restingOn`：将物块放到斜面表面，并随斜面角度旋转。
- `circuits + connections`：用电路成员角色进行布局，再生成导线。
- `optics`：使用薄透镜关系计算基本成像位置，并生成示意光线。
- `leverDiagrams`：基于杠杆支点和力的作用线计算力臂虚线。

### 锚点

每个组件由自己的渲染器计算锚点。场景连接器可引用 `P.left`、`A.top`、`bar.leftEnd`、`O.apex`、`E.terminal1` 等格式，不需要调用方猜图元的几何中心或边界。

公共锚点通常包括 `center / left / right / top / bottom`。特定组件还提供 `axle / mount / leftTangent / rightTangent / leftEnd / rightEnd / terminal1 / terminal2 / opticalCenter / liquidSurface` 等语义锚点。完整列表以 `manifest.json` 为准。

### 绳路与切点

滑轮绳路由滑轮中心、半径、包绕方向和端点锚点计算。垂直绳段接到圆周左右切点，绕轮部分使用 SVG 圆弧，而不是用几段折线模拟圆周。`rendered-scenes/` 中包含当前场景的预渲染结果。

### 杠杆力臂

对于每个 `{ at, vector }` 力，布局器将支点投影到该力的无限作用线上，得到最近点，并绘制支点到作用线的虚线垂线；力箭头本身从杠杆对应锚点出发。因此改变杠杆长度、角度、支点或力的方向后，锚点和力臂会重新计算。

### 参数与图元 SVG

`manifest.json` 维护每个图元的参数范围、默认尺寸、锚点、层级和绘制函数名。修改尺寸等参数后会重新绘制 SVG 并重新返回锚点。`components/*.svg` 是方便查看或复用的参考图，不是渲染器的唯一数据源；实际参数化图形由 `physics-kit.js` 生成。

## 重要边界

本项目定位是**初中物理教学示意图组件库与语义布局器**，不是 CAD 或完整物理仿真引擎。具体说明：

1. 85 个图元和 128 个场景已经能够覆盖较多常见题型与生活情境，但部分复杂生活场景（如船闸、塔吊、继电器报警）目前仍是教学示意，不能当成精确工程图。
2. 滑轮路由、杠杆力臂、斜面贴合和薄透镜成像提供了基础几何计算；复杂多滑轮拓扑、任意多段绳索受约束求解、全局无碰撞排版和所有标签的自动避让仍需继续扩展。
3. 电路组件与导线负责示意布局，不会执行完整的基尔霍夫定律求解，也不会自动判断所有错接、短路或量程错误。此类诊断应作为额外的规则层添加。
4. 生活场景中的质量、受力箭头与水位等参数用于教学表达；除明确实现的几何规则外，其他数值不代表经过数值求解的真实物理量。
5. `rendered-scenes/*.svg` 是预渲染快照。编辑场景 JSON 后应通过 `physics-kit.js` 重新渲染，而不是期待快照自动更新。

## 扩展约定

增加新图元时：

1. 在 `EXTRA_DEFS` / `MANIFEST.components` 增加组件契约和锚点。
2. 在 `drawExtraComponent`（或独立绘制函数）实现 SVG 与组件自有锚点。
3. 生成 `components/<id>.svg` 参考图。
4. 编写不含节点绝对坐标的 `scenes/<scene-id>.json`，必要时添加可复用布局规则。
5. 更新 `manifest.json`、`scenes/index.json`、对应 `rendered-scenes/<scene-id>.svg` 并执行 `node validate.js`。

## 文件说明

- `manifest.json`：图元契约和场景索引。
- `scenes/index.json`：全部场景按类别排列的目录，可供 LLM 或前端菜单使用。
- `validate.js`：检查所有图元可渲染、参考 SVG 存在、所有场景语义校验通过、场景节点不含像素坐标，以及若干关键几何约束。
