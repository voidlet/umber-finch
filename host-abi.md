# Host ABI

The descriptor defines the memory locations, tags and import/export names used in 20.3155.1. See the [action index](host-actions.tsv).

## 2. descriptor.json — names and constants

`kind: "wasm"`, keys `c` (numeric constants) and `n` (export/import names).

### 2.1 `n` — wasm module/name map

| key | value | meaning |
|---|---|---|
| `module` | `ok` | import module name |
| `memory` | `Ay` | exported `WebAssembly.Memory` |
| `hostAct` | `KS` | import: host action dispatch `(i32 action, i32 raw1, i32 raw2) -> i32 status` |
| `hostGrew` | `Ef` | import: `() -> void`, called after `memory.grow` to refresh host views |
| `hostRaise` | `el` | import: `() -> void`, host throws `Error()` to unwind wasm |
| `receive` | `Le` | export: allocator `(i32 kind, i32 len) -> i32 ptr` |
| `enter` | `vl` | export: host→wasm entry trampoline `(i32 handle, i32 argc) -> i32 status` |
| `attempt` | `q` | export: reentry point called by host `X_TRY` `(i32 handle, i32 argc) -> void` |
| `unpack` | `xp` | export: `() -> i32 handle` (0 until unpacked) |

Import function indices in the wat: `0 = Ef`, `1 = el`, `2 = KS` (all before defined funcs;
defined functions start at index 3, so `func N` in `program.wat` is wasm index N).

Exports (original wat lines 13870-13874): `vl` = func 86, `Le` = func 125, `Ay` = memory 0,
`q` = func 4, `xp` = func 12.

### 2.2 `c` — ABI memory map

All are absolute i32 linear-memory offsets used with `i32.const` directly (no base added).
They lie in the zero-initialized low scratch region (first data segment starts at 2424).

| key | value | role |
|---|---|---|
| `OUT` | 288 (0x120) | result/error tagged-value slot (8 B); `S()` default write target; `k()` reads result here |
| `A` | 304 (0x130) | first operand tagged-value slot (8 B), read by host as `w(o)` |
| `C` | 672 (0x2A0) | third operand slot (8 B), only used by `X_SET` as value being assigned |
| `B` | 1096 (0x448) | second operand tagged-value slot (8 B), read by host as `w(s)` |
| `STAGE` | 1304 (0x518) | callback staging: `this` at +0, up to 8 args at +8..+71; `attempt` copies `argc*8` bytes from STAGE+8 to VM stack |

### 2.3 `c` — receive kinds (`Le` / `Le` argument 0)

| key | value | wasm behavior (func 125) |
|---|---|---|
| `BYTES` | 1 | `func142(len)`: allocate kind-1 bytes object, set object+32 = len; data ptr at object+28 |
| `ARRAY` | 4 | `func106(len)`: allocate kind-4 array object, set object+32 = len; elements ptr at object+28 |
| `TEXT` | 10 | `func138(len)`: allocate string object `16 + 2*len` bytes, set u32 charLength at +0; chars at +16; returns object address |

`receive` rejects `len >= 8388608` (2^23) by calling func 139 (host `X_FULL` memory error).
For kinds other than 10 it uses `kind == 1 ? func142 : func106`, then stores `len` at +32.

### 2.4 `c` — tagged value types (`T_*`)

64-bit tagged value stored in little-endian memory (low word first). Tag is the top 16 bits
(`value >> 48`):

| key | value | hex tag | payload |
|---|---|---|---|
| (number) | `< 65529` | high16 < 0xFFF9 | raw IEEE-754 f64 bits (host reads via Float64Array) |
| `T_UNDEFINED` | 65529 | 0xFFF9 | 0 (host `w()` returns undefined) |
| `T_NULL` | 65530 | 0xFFFA | 0 (host `w()` returns null) |
| `T_OBJECT` | 65531 | 0xFFFB | low32 = pointer to wasm object; host `w()` returns undefined (wasm interprets directly) |
| `T_LONG` | 65532 | 0xFFFC | low32 = host-ref index into host `d[]` (used for strings >2048 chars) |
| `T_HOST` | 65533 | 0xFFFD | low32 = host-ref index; bits 32..35 (high word & 15) = `H_*` subtype |
| `T_STRING` | 65534 | 0xFFFE | low32 = pointer to wasm string object (`+0 u32 char len`, `+4 u32 interned canonical ptr`, `+8 u32 host cache idx`, `+12 u32 FNV-1a hash\|1`, `+16 u16[] UTF-16LE chars`) |
| `T_BOOL` | 65535 | 0xFFFF | low32 = 0/1 |

Special encoded constants observed in the wat: `-1970324836974592 = 0xFFF9_0000_0000_0000`
(T_UNDEFINED), `-1688849860263936 = 0xFFFA_0000_0000_0000` (T_NULL),
`-281474976710656 = 0xFFFF_0000_0000_0000` (false), `-281474976710655 = 0xFFFF_0000_0000_0001`
(true). Wasm compares action results directly against the last two for booleans.

### 2.5 `c` — host value subtypes (`H_*`)

Encoded in bits 32..35 of a `T_HOST` value (`(value>>32)&15`). Host `E()` only ever
produces four of them:

| key | value | produced by host `E()` for |
|---|---|---|
| `H_ALL` | 1 | not produced by host E (defined only) |
| `H_FUNCTION` | 2 | `typeof === "function"` (including X_WRAP-created callables) |
| `H_BYTES` | 3 | `instanceof Uint8Array` (including X_COPY/X_BACK slices) |
| `H_OBJECT` | 4 | any other object (incl. Error wrappers) |
| `H_BIGINT` | 5 | not produced by host E (E converts BigInt to Number first) |
| `H_SYMBOL` | 6 | not produced by host E |
| `H_ARRAY` | 7 | `Array.isArray` (incl. X_ARRAY-created arrays) |
| `H_ZERO` | 8 | not produced by host E |

## 3. Import / export contract

### 3.1 Imports (host provides only these three plain JS functions)

`WebAssembly.instantiate(wasm, { ok: { KS, Ef, el } })` is called with an object made with
`Object.create(null)` (no prototype). No fs/net/process/env is in the import object.

1. `ok.KS` — `hostAct(actionId, raw1, raw2) -> i32` (wasm type `(i32,i32,i32)->i32`).
   - Reads two tagged operands from fixed memory: `w(A)` (A=304) and `w(B)` (B=1096).
   - Looks up handler `N.get(actionId)` where `N` maps `descriptor.c[action_name]` to handler.
   - Calls `handler(w(A), w(B), raw1, raw2)` inside `try/catch`.
   - Success: handler result (if any) written to `OUT` (288), returns 0.
   - Any thrown exception: `E(OUT, error)` (marshals error as host object), returns 1.
   - Wasm call sites: wrapper func 119, used by funcs 54, 86 (enter), 103, 139, 141.
2. `ok.Ef` — `hostGrew() -> void` (type `()->()`). Host callback `b()` re-creates
   `Uint32Array`, `Uint16Array`, `Uint8Array`, `Float64Array` over `exports.Ay.buffer`.
   Wasm calls it after `memory.grow` in func 100 (grow 16 pages loop for VM heap) and
   func 131 (general allocator growth path; 18 callers).
3. `ok.el` — `hostRaise() -> void` (type `()->()`). Host throws `new Error()` (message-less).
   Wasm calls it only via func 10: func 10 stores its i64 argument into wasm `global 3`,
   sets `global 14 = 0`, then `call 1` (hostRaise), then returns its argument (unreachable
   at runtime because host throws). Used to unwind from wasm when raising an error
   (`func54` after failed host action, `func68` dispatch error, `func103`, `func139`,
   `func141`).

### 3.2 Exports

| export | wasm func | signature | semantics |
|---|---|---|---|
| `Ay` | memory 0 | 31 pages initial, max 1024 | linear memory (views in host must be refreshed after grow via Ef) |
| `Le` | 125 | `(i32 kind, i32 len)->i32` | host-side allocator for wasm objects; kinds BYTES=1/ARRAY=4/TEXT=10; rejects len>=8 MiB via func139 |
| `vl` | 86 | `(i32 handle, i32 argc)->i32` | host entry trampoline: saves globals 1/2, calls host action X_TRY(59) with raw args `(0-handle, argc)`; on status!=0 calls func134 to restore stack pointers/global3 and writes `func18(global3)` to OUT; sets global1 saved; returns status |
| `q` | 4 | `(i32 handle, i32 argc)->void` | reentry point called by host X_TRY handler. If handle>0: computes `func68(handle, argc!=0)` and stores the i64 result at OUT (288). If handle<=0: copies `argc*8` bytes from STAGE+8 (1312) to global1 stack, bumps global1 by `argc*8`, builds `T_OBJECT` tagged value with pointer `-handle`, calls `func8(T_OBJECT, *(i64*)STAGE, stackPtr, argc)`, then `func18(result)` -> OUT |
| `xp` | 12 | `()->i32` | unpack: if `global5 == 165376` runs func107 and returns 0; else runs func121 and returns low32 of `func129(0,0)` (a kind-5 T_OBJECT function handle). Host calls in loop `while(!I) I=xp()` |

Static reading shows the actual execution path of `unpack`: first call performs func107
(initialization/unpack stage) and returns 0; subsequent call performs func121 (build
string/function tables) and returns handle to function object 0 via func129. (Inference
from func12 control flow; see `host_abi_wasm_funcs.wat`.)

### 3.3 Entry sequence (host side, `Xse`)

1. Decrypt container block candidate: `u32_be(L) | nonce[12] | ct | tag[16]`; plaintext
   `u32_be(descLen) | descriptor JSON | program.wasm`.
2. Parse descriptor, instantiate wasm with `{ok:{KS,Ef,el}}`.
3. `b()` to attach typed-array views; call `while(!I) I = exports.xp()`.
4. `return k(I, 0)` where `k(handle,argc)` calls `exports.vl(handle,argc)`, reads OUT and
   throws it if status != 0; result is the VM-produced JS entry function (returned as
   `T_HOST|H_FUNCTION`, created by X_WRAP). The caller (`tce`) invokes that JS function
   with 6 arguments: `(8-hex keys from grant, challenge, r0 byte, i bytes, cryptoCtx,
   probeCtx)`; the X_WRAP closure stages `this`+args at STAGE and re-enters wasm with
   `k(targetId, argc)`.

## 4. Value marshaling (host ↔ wasm)

Host reference state in `Xse`:
- `d`: array of host values; `d[0] = undefined` reserved; `x(v)=d.push(v)-1` allocates index.
- `m`: `Map` from JS value/string to host-ref index (object identity; strings by value).
- `f`, `p`: parallel arrays indexed by host-ref index holding the 32-bit low/high words of
  the wasm tagged representation to re-emit when that host value is passed back into wasm.
  - string: `f[n]=wasm string object addr`, `p[n]=T_STRING<<16`
  - other host value: `f[n]=n`, `p[n]=(T_HOST<<16)|H_subtype`

Encoding host JS -> wasm (`E(addr, value)`):
- `bigint` -> converted to Number first.
- `number` -> raw f64 bits into Float64Array at addr (NaN written as NaN).
- `boolean` -> `S(T_BOOL, +v)`; `null` -> `S(T_NULL, 0)`; `undefined` -> `S(T_UNDEFINED,0)`.
- `string` with `length > 2048` -> `S(T_LONG, x(str))` (host-ref index; no wasm copy).
- other `string` -> allocate wasm string via `T()`/`receive(TEXT,len)`, write UTF-16LE at
  obj+16, set obj+8 = host-ref index; emit `T_STRING` pointer.
- function/array/Uint8Array/other object -> emit `T_HOST|H_*` host-ref index.
- `S(tag, payload, addr=OUT)` writes `u32[addr/4]=payload`, `u32[addr/4+1]=tag<<16`.

Decoding wasm -> host (`w(addr)`):
- tag < 65529 -> `Float64Array[addr/8]`.
- T_STRING -> `C(ptr)`: uses/creates cached host string from `d[ptr[+8]]`; else copies
  `ptr[+0]*2` bytes from `ptr+16` as UTF-16LE into `d` and caches index at `ptr+8`.
  (Other string-object fields: `+4` interned canonical pointer set by f24; `+12` FNV-1a
  hash|1 from f5.)
- T_HOST/T_LONG -> `d[low32]`.
- T_BOOL -> `!!low32`; T_NULL -> null; T_UNDEFINED/T_OBJECT -> undefined.

Aggregates:
- `D(addr, count)` reads `count` tagged 8-byte slots into a JS array (used for call args).
- `O(array)` allocates wasm array via `receive(ARRAY, len)`, writes each element at
  `arrayObj+28 + i*8`, stores `T_OBJECT` into OUT. Used by X_KEYS/X_LIST and X_WRAP result.
- `X_BYTES(e)` allocates wasm bytes via `receive(BYTES,len)`, copies host bytes to
  `bytesObj+28`; X_BACK writes modified host Uint8Array back at raw offset (in/out args).
- `X_TEXT(e)` converts a T_LONG host string to T_STRING by allocating via `receive(TEXT)`
  and caching in `f[hostRefIdx]`; max 65536 chars (RangeError above).
- `X_WRAP` creates a host JS closure that stages `this` at STAGE(1304), up to 8 args at
  STAGE+8+i*8, then calls `k(target, min(argc,8))`; returned value is whatever enter()
  produces (thrown if status !=0). This is how wasm functions become callable from JS.

## 5. Host action table (`M` in worker-extract.txt)

`N = new Map(Object.entries(M).map(([name,fn]) => [descriptor.c[name], fn]))`, so wasm
sends numeric ids from descriptor.c. Detailed table: [host-actions.tsv](host-actions.tsv).

Implemented handlers (26): X_NULL(44), X_FULL(58), X_GET(56), X_GET_B(42), X_METHOD(47),
X_METHOD_B(64), X_SET(62), X_CALL(52), X_IN(41), X_GLOBAL(60), X_KEYS(38), X_STRING(49),
X_NUMBER(53), X_LOOSE(40), X_MOD(46), X_POW(43), X_LIST(51), X_TEXT(55), X_BYTES(39),
X_BACK(65), X_OBJECT(57), X_ARRAY(66), X_COPY(54), X_WRAP(48), X_TRY(59), X_BIND(50).

Undefined in descriptor but NOT in `M` (3): **X_NEW(45), X_DELETE(61), X_INSTANCE(63)**.
If wasm calls one of these, `N.get(id)` is `undefined`, the call throws TypeError inside
hostAct, is caught, error is marshaled to OUT, and hostAct returns 1; wasm then treats it
as a raise. Wasm code does contain call sites for all three (func34 -> 45, func124 -> 61,
func116 -> 63), so reachable operations on host-side objects for construct/delete/instanceof
fail with an error rather than being implemented.

Selected constraints worth noting:
- `mO` (property resolution used by X_GET/X_GET_B/X_METHOD/X_METHOD_B/X_GLOBAL):
  allow-list `{length,message,call}` returned directly; deny-list
  `{constructor,caller,callee,arguments}` throws TypeError; otherwise own property only,
  else undefined. This is a sandbox guard against prototype/property escape from VM code.
- `X_SET`: only accepts `(Error object, "message")`; value is `String(w(C))` from slot 672.
  Any other target/key throws TypeError. Note: used by wasm func94/func133 for property
  writes; most writes are handled wasm-side, host writes beyond Error.message are rejected.
  Function 94 materializes wasm kind3/4 objects via X_OBJECT(57)/
  X_ARRAY(66) and then calls f85 action 62 X_SET for every property (kind8 Error skips the
  loop). Because host X_SET rejects any non-Error target or key != "message", materializing
  a non-empty plain wasm object/array as a host argument fails with TypeError; only empty
  containers or Error.message pass. Latent semantic mismatch
  (reachable only when a non-empty wasm plain object/array is passed to a host action).
- `X_GLOBAL`: only `hO` globals: `String, Number, Math, Object (wrapper function),
  Reflect {}, Array, Promise, Uint8Array, queueMicrotask`. Missing name throws
  ReferenceError unless the second operand flag is truthy.
- `X_TEXT` limit 65536 chars; `X_WRAP` caps staged args at 8; `X_FULL` error carries
  `.code="memory"`; `vO(code)=Object.assign(Error(code),{code})`.
- `X_TRY` is how wasm re-enters itself through host: wasm `enter` (vl) calls hostAct(59,
  -handle, argc); host handler calls `exports.attempt(raw1, raw2)` (func 4). Exceptions
  unwinding via hostRaise are caught by the enclosing hostAct try/catch and converted to
  status 1; wasm restores globals via func134 and returns status to host `k()`, which reads
  OUT and throws if nonzero.

