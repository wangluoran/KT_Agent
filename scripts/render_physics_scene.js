'use strict';

const fs = require('fs');
const path = require('path');

const kitPath = process.argv[2];
const scenePath = process.argv[3];
if (!kitPath || !scenePath) {
  console.error('usage: node render_physics_scene.js <physics-kit.js> <scene.json>');
  process.exit(2);
}

const PK = require(path.resolve(kitPath));
let scene;
try {
  scene = JSON.parse(fs.readFileSync(scenePath, 'utf8'));
} catch (e) {
  console.error(JSON.stringify({ ok: false, error: 'scene json parse failed: ' + e.message }));
  process.exit(2);
}

const errors = PK.validateScene(scene);
if (errors.length) {
  console.error(JSON.stringify({ ok: false, errors }));
  process.exit(3);
}

try {
  const result = PK.renderScene(scene, { strict: true });
  if (!result || !result.svg || !String(result.svg).trim().startsWith('<svg')) {
    throw new Error('renderer returned no svg');
  }
  process.stdout.write(result.svg);
} catch (e) {
  console.error(JSON.stringify({ ok: false, error: String(e && e.message || e) }));
  process.exit(4);
}
