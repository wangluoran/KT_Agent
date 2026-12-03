# 许可与署名（NOTICE）

## PhET Interactive Simulations

本目录的 71 个实验是依据 PhET Interactive Simulations（University of Colorado Boulder）公开源码中的物理模型，用 JavaScript/Canvas 重新实现的中文浏览器版本。

- 原项目：https://phet.colorado.edu/
- 源码授权：Creative Commons Attribution 4.0 International（CC BY 4.0）
- 许可全文：https://creativecommons.org/licenses/by/4.0/

依据 CC BY 4.0，本实现保留以下署名与来源说明：

- 物理模型、实验场景与教学设计的原始出处：PhET Interactive Simulations, University of Colorado Boulder。
- 每个实验的原始源码路径记录在 `registry.json` 的 `source.path` 字段，以及 `docs/physics-lab-experiments.md` 的逐实验表中。
- 未使用 PhET 的商标、Logo 或美术资源；界面为本项目按实验台风格重绘。若后续引入原美术资源，需逐资源核对许可并在本文件登记。

## 代码许可

本目录新增代码（`_shared/`、`exp/`、各入口页、构建与验收脚本）随 KT-Agent 项目使用，遵循项目根目录的许可约定。

## 第三方依赖

- 运行时：无。不加载任何 CDN、字体或第三方 JS 库，断网可用。
- 构建与验收脚本：仅使用 Node.js 内置模块（`node:fs`、`node:http`、`node:path`、`node:child_process`）。
- 浏览器验收：使用本机已安装的 Chrome 或 Edge 的 headless 模式，不分发浏览器。

## 原源码的保留

`_phet_pkg/PhET-source/` 是交接包内附带的 PhET 原源码，仅用于模型对照与源码盘点，不参与运行时加载；其许可声明随源码原样保留，未做删改。
