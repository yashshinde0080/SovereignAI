import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { transpileModule } from 'typescript';

// The pre-paint theme boot script must be valid standalone browser JS: Next.js
// replaces 'use client' exports with server stubs at prerender time, so calling
// fn.toString() on imported functions used to emit throw statements and break
// theme restore on every static page.
const here = dirname(fileURLToPath(import.meta.url));
const layout = readFileSync(join(here, '../app/layout.tsx'), 'utf8');
const m = layout.match(/const THEME_BOOT = ([\s\S]*?);\n\nexport default/);
assert.ok(m, 'THEME_BOOT not found in app/layout.tsx');

test('pre-paint theme boot script compiles as standalone browser JS', () => {
  const src = new Function('transpileModule', 'readFileSync', 'join', 'process',
    `return (${m![1]}\n)`)(transpileModule, readFileSync, join, process);
  assert.equal(typeof src, 'string');
  assert.ok(src.includes('function bootTheme'));
  assert.ok(src.includes('sovereign.theme'));
  assert.ok(src.includes('sovereignRuntime'));
  assert.ok(!/\bimport\b|\bexport\b|process\.env/.test(src), 'boot script has browser-invalid syntax');
  new Function(src);
});
