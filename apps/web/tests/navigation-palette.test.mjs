import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const css = readFileSync(new URL('../src/ui/tokens.css', import.meta.url), 'utf8');
const colors = new Map();
for (const [, role, fixed, light, dark] of css.matchAll(
  /--ux-([\w-]+):\s*(?:(#[\da-f]{6})|light-dark\((#[\da-f]{6}),\s*(#[\da-f]{6})\));/gi
)) {
  assert.ok(!colors.has(role), 'Duplicate palette role ' + role);
  colors.set(role, { light: fixed ?? light, dark: fixed ?? dark });
}

function luminance(hex) {
  const [red, green, blue] = hex.slice(1).match(/../g).map(channel => {
    const value = Number.parseInt(channel, 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

for (const theme of ['light', 'dark']) {
  test(theme + ' navigation labels and keyboard ring contrast', () => {
    for (const background of ['nav-background', 'nav-selection']) {
      const bg = luminance(colors.get(background)[theme]);
      for (const foreground of ['nav-ink', 'nav-muted', 'nav-accent']) {
        const fg = luminance(colors.get(foreground)[theme]);
        const ratio = (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05);
        assert.ok(ratio >= 4.5, foreground + ' on ' + background + ' measured ' + ratio);
      }
    }
  });
}
