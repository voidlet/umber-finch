// Unpack a decrypted WASM module with stub imports. Output: raw memory on
// stdout, UNPACK_INFO metadata on stderr. Use tools/unpack.sh for isolation.

import fs from 'node:fs';
import crypto from 'node:crypto';

function sha256Hex(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

function parseArgs(argv) {
  const out = { wasm: null, descriptor: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--descriptor') {
      out.descriptor = argv[++i];
    } else if (!out.wasm) {
      out.wasm = a;
    } else {
      throw new Error('unexpected argument: ' + a);
    }
  }
  if (!out.wasm) throw new Error('usage: clean_unpack.mjs <program.wasm> [--descriptor <descriptor.json>]');
  return out;
}

const args = parseArgs(process.argv.slice(2));
const wasmBytes = fs.readFileSync(args.wasm);

let names = {
  module: 'ok',
  hostAct: 'KS',
  hostGrew: 'Ef',
  hostRaise: 'el',
  unpack: 'xp',
  memory: 'Ay',
};
if (args.descriptor) {
  const d = JSON.parse(fs.readFileSync(args.descriptor, 'utf8'));
  if (d && typeof d === 'object' && d.n && typeof d.n === 'object') {
    for (const k of ['module', 'hostAct', 'hostGrew', 'hostRaise', 'unpack', 'memory']) {
      if (typeof d.n[k] === 'string' && d.n[k].length > 0) names[k] = d.n[k];
    }
  }
}

const mod = new WebAssembly.Module(wasmBytes);
const moduleImports = WebAssembly.Module.imports(mod).map(x => ({
  module: x.module, name: x.name, kind: x.kind,
}));
const moduleExports = WebAssembly.Module.exports(mod).map(x => ({
  name: x.name, kind: x.kind,
}));

// Refuse to instantiate if the module expects any import other than the three
// plain-function host hooks we implement ourselves.
const allowed = new Set([names.hostAct, names.hostGrew, names.hostRaise]);
for (const imp of moduleImports) {
  if (imp.module !== names.module || imp.kind !== 'function' || !allowed.has(imp.name)) {
    throw new Error('unexpected wasm import (refusing): ' + JSON.stringify(imp));
  }
}

let hostActCalls = 0;
let hostGrewCalls = 0;
let hostRaiseCalls = 0;
const importObject = Object.freeze({
  [names.module]: Object.freeze({
    [names.hostAct]: (..._a) => { hostActCalls++; return 0; },
    [names.hostGrew]: (..._a) => { hostGrewCalls++; },
    [names.hostRaise]: (..._a) => { hostRaiseCalls++; throw new Error('hostRaise called'); },
  }),
});

const instance = new WebAssembly.Instance(mod, importObject);
const ex = instance.exports;

let memExport = null;
if (ex[names.memory] instanceof WebAssembly.Memory) {
  memExport = ex[names.memory];
} else {
  for (const v of Object.values(ex)) {
    if (v instanceof WebAssembly.Memory) { memExport = v; break; }
  }
}
if (!memExport) throw new Error('linear memory export not found');
if (typeof ex[names.unpack] !== 'function') {
  throw new Error(`unpack export ${names.unpack} not found`);
}

let ret = 0;
let iters = 0;
while (!ret && iters < 64) {
  ret = ex[names.unpack]();
  iters++;
}
if (!ret) throw new Error('unpack did not finish within 64 iterations');

const memBuf = Buffer.from(new Uint8Array(memExport.buffer));
const info = {
  inputWasm: args.wasm.split(/[\\/]/).pop(),
  inputWasmSha256: sha256Hex(wasmBytes),
  wasmBytes: wasmBytes.length,
  descriptor: args.descriptor?.split(/[\\/]/).pop() ?? null,
  importModule: names.module,
  imports: moduleImports,
  exports: moduleExports,
  unpackExport: names.unpack,
  memoryExport: names.memory,
  unpackIterations: iters,
  unpackReturn: ret,
  hostActCallsDuringUnpack: hostActCalls,
  hostGrewCallsDuringUnpack: hostGrewCalls,
  hostRaiseCallsDuringUnpack: hostRaiseCalls,
  memoryByteLength: memBuf.length,
  memorySha256: sha256Hex(memBuf),
};
process.stderr.write('UNPACK_INFO ' + JSON.stringify(info) + '\n');
process.stdout.write(memBuf);
