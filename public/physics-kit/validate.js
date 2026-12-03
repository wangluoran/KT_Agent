#!/usr/bin/env node
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const PhysicsKit = require('./physics-kit.js');
const root = __dirname;
let checks = 0;
function check(condition, message) { assert.ok(condition, message); checks++; }

const sceneFiles = fs.readdirSync(path.join(root, 'scenes')).filter(n => n.endsWith('.json') && n !== 'index.json');
const componentFiles = fs.readdirSync(path.join(root, 'components')).filter(n => n.endsWith('.svg'));
const renderedFiles = fs.readdirSync(path.join(root, 'rendered-scenes')).filter(n => n.endsWith('.svg'));
check(PhysicsKit.components.length >= 80, 'at least 80 reusable components');
check(PhysicsKit.manifest.components.length === PhysicsKit.components.length, 'manifest component count matches renderer');
check(componentFiles.length === PhysicsKit.components.length, 'every component has a reference SVG');
check(sceneFiles.length >= 100, 'expanded scene catalogue has at least 100 individual scene JSON files');
check(renderedFiles.length === sceneFiles.length, 'every semantic scene has a pre-rendered SVG');
check(PhysicsKit.manifest.sceneCount === Object.keys(PhysicsKit.scenes).length, 'manifest scene count matches built-in scene catalogue');

for (const type of PhysicsKit.components) {
  const rendered = PhysicsKit.renderComponent(type, { x: 90, y: 55 });
  check(typeof rendered.svg === 'string' && /^<(?:g|path|line|circle|rect|polygon|text)/.test(rendered.svg), `${type}: has SVG output`);
  check(rendered.anchors && typeof rendered.anchors === 'object' && Object.keys(rendered.anchors).length > 0, `${type}: has anchors`);
  check(fs.existsSync(path.join(root, 'components', type + '.svg')), `${type}: has component reference SVG`);
  check(!/NaN|undefined/.test(rendered.svg), `${type}: rendered SVG has no NaN / undefined`);
  check(PhysicsKit.manifest.components.some(c => c.id === type && Array.isArray(c.anchors) && c.params), `${type}: manifest contract exists`);
}

const categorySet = new Set();
for (const file of sceneFiles) {
  const scene = JSON.parse(fs.readFileSync(path.join(root, 'scenes', file), 'utf8'));
  const errors = PhysicsKit.validateScene(scene);
  check(errors.length === 0, `${file}: semantic scene validation: ${errors.join('; ')}`);
  check(!(scene.nodes || []).some(node => Object.hasOwn(node, 'x') || Object.hasOwn(node, 'y')), `${file}: no node-level x/y pixel coordinates`);
  check(Boolean(scene.category), `${file}: has category metadata`);
  categorySet.add(scene.category);
  const result = PhysicsKit.renderScene(scene, { strict: true });
  check(result.svg.startsWith('<svg ') && result.svg.includes('</svg>'), `${file}: valid SVG wrapper`);
  check(!/NaN|undefined/.test(result.svg), `${file}: no NaN/undefined in SVG`);
  check(fs.existsSync(path.join(root, 'rendered-scenes', scene.id + '.svg')), `${file}: matching rendered SVG exists`);
  for (const node of scene.nodes) {
    const rendered = result.layout.rendered[node.id];
    check(Boolean(rendered), `${file}: node ${node.id} rendered`);
    check(Boolean(rendered.anchors.center || rendered.anchors.base || rendered.anchors.start), `${file}: node ${node.id} exposes a useful anchor`);
  }
}
check(categorySet.size >= 5, 'scenes span all five knowledge-board categories');

const pulleyA = PhysicsKit.renderComponent('pulley', { x: 100, y: 100, radius: 30 });
const pulleyB = PhysicsKit.renderComponent('pulley', { x: 100, y: 100, radius: 50 });
check(pulleyA.anchors.left[0] === 70 && pulleyB.anchors.left[0] === 50, 'pulley left anchor follows radius parameter');
check(pulleyA.anchors.mount[1] !== pulleyB.anchors.mount[1], 'pulley mount anchor follows radius parameter');

const fixed = PhysicsKit.renderScene(PhysicsKit.scenes['fixed-pulley'], { strict: true });
const fixedPulley = fixed.layout.rendered.P;
check(fixed.layout.rendered.A.anchors.top[0] === fixedPulley.anchors.left[0], 'left hanging block aligns with pulley left tangent');
check(fixed.layout.rendered.B.anchors.top[0] === fixedPulley.anchors.right[0], 'right hanging block aligns with pulley right tangent');
check(fixed.svg.includes(' A 42 42 0 0 1 '), 'fixed-pulley rope path contains computed circular arc');

const lever = PhysicsKit.renderScene(PhysicsKit.scenes['lever-principle'], { strict: true });
check(lever.svg.includes('stroke-dasharray="5 5"'), 'lever diagram computes dotted moment arms');
const leverData = PhysicsKit.scenes['lever-principle'];
check(Array.isArray(leverData.leverDiagrams) && leverData.leverDiagrams[0].forces.length >= 2, 'lever scene declares force lines semantically');
const floating = PhysicsKit.scenes['floating-object'];
const sinking = PhysicsKit.scenes['sinking-object'];
check(floating.forces[0].length === floating.forces[1].length, 'floating body force arrows are balanced');
check(sinking.forces[0].length > sinking.forces[1].length, 'sinking body gravity arrow exceeds buoyancy arrow');
const parallel = PhysicsKit.renderScene(PhysicsKit.scenes['parallel-circuit'], { strict: true });
check((parallel.svg.match(/class="wire-route"/g) || []).length >= 4, 'parallel circuit renders branch wires');

const index = JSON.parse(fs.readFileSync(path.join(root, 'scenes', 'index.json'), 'utf8'));
check(index.sceneCount === sceneFiles.length, 'scene index count matches scene JSON files');
check(index.scenes.every(s => fs.existsSync(path.join(root, s.svg))), 'scene index SVG links all resolve');

console.log(`physics-kit validation passed: ${checks} checks, ${PhysicsKit.components.length} components, ${sceneFiles.length} semantic scenes, ${renderedFiles.length} rendered SVG scenes.`);
