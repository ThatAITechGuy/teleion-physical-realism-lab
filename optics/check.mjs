// Compare the optics helpers with textbook values.
import assert from 'node:assert/strict';
import * as glass from './optical_thickness_math.mjs';
import * as styles from './four_styles_math.mjs';
assert.ok(Math.abs(glass.criticalAngleDeg(1.5) - 41.81) < 0.05, 'critical angle for n = 1.5');
assert.ok(Math.abs(glass.criticalAngleDeg(2.417) - 24.44) < 0.1, 'critical angle for diamond');
assert.ok(styles.focalToVerticalFovDeg(35) > styles.focalToVerticalFovDeg(85), 'longer lens, narrower view');
for (const x of [0, 0.5, 1, 4, 50]) assert.ok(styles.softKneeHighlight(x) <= 1, 'highlights never clip');
console.log('optics ok');
