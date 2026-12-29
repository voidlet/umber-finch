# Inner VM format

Offsets are in WebAssembly linear memory, unless noted. The main analysis covers 20.3155.1. See [reproduction](reproduce.md), [instruction table](opcodes.md), and the [function index](functions.tsv) (the bytes column includes the four-byte header).

## 1. Linear memory layout after unpack

| region | range (offsets) | notes |
|---|---|---|
| low scratch / runtime | `0x00000`.. | descriptor constants: `OUT=288`, `A=304`, `C=672`, `B=1096`, `STAGE=1304` |
| string pool bytes | `13976`..`46871` | salted UTF-16 code-unit streams, contiguous |
| function records | `46871`..`84704` | 680 records (4-byte header + bytecode), contiguous |
| pointer table | `157008`..`165324` | 1398 u32 LE string pointers + 681 u32 LE function pointers |
| VM global slot array | `415640`..`418328` | i64 tagged values g[0..335]; GET_GLOBAL (op11) loads / SET_GLOBAL (op93) stores `415640 + 8*idx` (verified in func 68 handlers) |
| rest of memory | up to `2031616` | zero-filled at unpack time; runtime arena grows from globals |

Pointer table formula:
- string `i` (`0 <= i < 1398`): byte range `[u32(157008 + 4*i), u32(157008 + 4*(i+1)))`
- function `f` (`0 <= f < 680`): record range
  `[u32(157008 + 4*(1398+f)), u32(157008 + 4*(1398+f+1)))`
Both string bytes and function record bytes are salted with the same position-dependent mask:
```
D(p) = mem[p] ^ ( (u32((p ^ 0xE3EAD169) * 0xBEADC899) >> 24) & 0xFF )
```
The constants `0xE3EAD169`/`0xBEADC899` appear literally in `func 68`'s opcode fetch
(`i32.const -471150231` / `i32.const -1095907175`) and in `func 8`'s header decode.

Stats from the snapshot: 1398 strings (1 empty, 49 contain non-ASCII, longest = 348 code
units); 11 of 1398 strings are never referenced by any instruction (indices 0,1,2,3,5,9,12,
14,16,17,19 = JS type/primitive names). Max string index referenced = 1397.
String decoding: read decoded bytes; plain byte `c` is one UTF-16 code unit, `0xFF` followed
by two decoded bytes is a little-endian 16-bit code unit (`b1 | b2<<8`). Result is stored
as a Python str (JSON-escaped in `const_strings.json`).

## 2. Function records and 4-byte header

Every function record starts with 4 decoded bytes. Frame setup in `program.wat` func 8
(inner-VM call) reads them at `p = table[1398 + f]` and interprets:

| byte | name | meaning (verified from func 8 WAT) | observed range |
|---|---|---|---|
| 0 | `numParams` | parameter slots: `min(numParams, argc)` arguments are copied from the call's argument vector into frame slots 4..; remaining slots get UNDEF | 0..7 (324 funcs with 0, 269 with 1) |
| 1 | `numSlots` | total initialized slots: loop fills slots `4..4+numSlots-1` (args or UNDEF) | 0..23 |
| 2 | `reserve` | extra operand-stack slots; frame byte size = `32 + 8*(numSlots + reserve)` | 1..148 (max at f72) |
| 3 | `flags` | bitfield: b0=1 dedicated frame allocation (never set in this build, 0/680); b1=2 rest-parameter function (`flags&2`, 8 funcs: 19,30,34,82,93,94,95,161; matches JS `rest` params, e.g. f19 `call(a0, rest)`); b2=4 alternate dispatch entry via WAT func 141 (`flags&4`, 7 funcs: 1,4,13,65,93,100,175) - **exactly** the 7 functions that contain `SET_TRY` (verified set equality) | 0,2,4,6 |

Frame slot layout (from func 8 + `GET_LOCAL`/`SET_LOCAL` handler op54/op85, which index
`ctx + slot*8`):
- `slot[0]` = raw environment pointer (written by func 8 from the closure object at `+32`)
- `slot[1]` = receiver / `this` (func 8 stores call argument 1 at frame+8)
- `slot[2]`, `slot[3]` = reserved (env/slot header area)
- `slot[4..4+numSlots-1]` = parameters and locals (verified: 0 of 680 functions reference a
  local slot above `4+numSlots-1`; max local index seen = 26)
- operand stack grows above the frame slots inside the same frame allocation.

Function creation / closure tree:
- 679 `MAKE_CLOSURE fChild envSlot=S` instructions in the bytecode, each creating exactly one
  of functions 1..679; rooted at f0, all 680 functions are reachable through the resulting
  closure tree (verified programmatically; no unreached functions).
- `PUSH_FUNC f` resolves a WASM elem-table native builtin slot (0..46); 28 PUSH_FUNC sites,
  25 distinct target slots in this build. Names are listed in [builtins.tsv](builtins.tsv).
- `ENV_ALLOC_22`/`ENV_ALLOC_91 dst, parentSlot, count` allocates an environment block
  (`parent = ctx[parentSlot]`, cells `1..count-1 = UNDEF`) and stores the raw pointer in
  `ctx[dst]`; `UPVALUE_GET/SET b0,depth,cell` walk the parent chain from `ctx[b0]` and
  read/write `cell`. This is the explicit representation of lexical closures.

## 3. Bytecode encoding, dispatcher and operand salting

- Dispatcher = `program.wat` func 68. It decodes the opcode byte with the mask above and
  dispatches through a 96-entry `br_table`. Indices 0..94 are opcodes; entry 95 is the default
  label `@5` (`unreachable`), shared by 17 invalid slots
  `{5,13,18,24,34,35,40,43,46,47,53,67,74,82,86,88,92}` -> 78 valid opcodes.
- Each opcode's handler is a block in the nested block ladder `@3..@83`; the `br_table` entry
  for an opcode is the handler's label. Every operand salt constant appears verbatim
  in the matching handler. See [opcodes.md](opcodes.md).
- Operand encoding: each operand byte is position-decoded with `D(p)`; multi-byte operands
  are then assembled (LE or BE per opcode table) and XORed as a whole with the opcode's salt
  (1-byte operands: byte ^ salt). Exceptions: `PUSH_F64` (8 bytes, each ^ 213, LE IEEE754
  double); `FOR_ITER` = two 1-byte slots (`^14`) + one BE u16 offset (`^9230`).
- Branch target bases (pc = opcode address, verified from handler WAT and by full disassembly):
  - `JMP` (29), `JMP_IF_TRUE` (63), `JMP_IF_FALSE` (71): `target = pc+1 + s16(off)` (handler
    sign-extends with `shl 16; shr_s 16`)
  - `JMP_IF_NOT_UNDEF` (19), `JMP_IF_NULLISH` (68): `target = pc+1 + u16(off)` (unsigned in WAT)
  - `SET_TRY` (79): `handler = pc+1 + u16(off)`, `0` clears (ctx+20)
  - `FOR_ITER` (26): `target = pc+3 + u16(off)`
- Handler checks ([opcode_verification.json](opcode_verification.json)):
  all 78 valid opcodes have every SPEC salt constant present in their func 68 handler; 77/78
  handlers have exactly `nb` `i32.load8_u` operand fetches (PUSH_F64 loops 8 bytes, 1 site);
  the br_table invalid-slot set equals the SPEC `INVALID_OPS` set.
- Validation of the whole decode over 680 functions / 14,122 instructions (35,113 bytecode
  bytes): 0 misaligned functions, 0 `INVALID` opcodes, 0 branch/exception targets landing off
  an instruction boundary, max string index 1397 (in range). 77 of 78 valid encodings occur (66 distinct mnemonics; 12 mnemonics have two encodings);
  the only unused encoding is opcode 38 (second PUSH_NULL encoding).
- Instruction histogram top: PUSH_STR 1601, GET_GLOBAL 1336, CALL 1286, GET_LOCAL 1202,
  PUSH_I16 1160, RETURN 687, UPVALUE_GET 682, MAKE_CLOSURE 679, CALL_METHOD 481, ADD 394,
  BUILD_ARRAY 372, SET_GLOBAL 338, INDEX_GET 308, SET_PROP 286, POP 282, SET_INDEX_KEY 277,
  SET_LOCAL 274, GET_PROP 248, DUP 201, JMP 182, UPVALUE_SET 174, JMP_IF_FALSE 170,
  PUSH_TRUE 163, TO_STR 152, PUSH_FALSE 151.
- Most frequent method names in CALL_METHOD: `map` (84), `split` (43), `filter` (38),
  `subarray` (29), `slice` (28), `join` (25), `toLowerCase` (19), `replace` (19), `test` (19),
  `from` (19), `push` (18), `includes` (12), `floor` (10), `exec` (9), `indexOf` (8),
  `flatMap` (8), `round` (8), `reduce` (7), `keys` (6), `find` (6).

### 3.1 Exception handling (verified structure)

- `SET_TRY handler` (op79) with non-zero offset sets `ctx+20 = pc+1 + u16(off)`; `SET_TRY 0`
  clears it. At the end of every try body the bytecode emits `SET_TRY 0; JMP end`; the
  handler target starts with `SET_TRY 0`, then either `SET_LOCAL slot[k]` (bind the thrown
  value to the catch variable) or `POP` (drop it), then the catch body, then `PUSH_UNDEF;
  RETURN` (or falls through into the continuation at `end`).
- 7 non-zero `SET_TRY` sites exist (one per function), in 7 functions: f1 (pc 0xbbc4 -> handler 0xbc31),
  f4 (0xbcb2 -> 0xbcc6), f13 (0xbf27 -> 0xbf39), f65 (0xc627 -> 0xc63f),
  f93 (0xe94f -> 0xe998), f100 (0xf2a4 -> 0xf2f3), f175 (0x107be -> 0x107f3).
  There are 14 zero `SET_TRY` sites (2 per function): one clearing at try exit before `JMP end`,
  one clearing at handler entry.
- Those 7 functions are **exactly** the functions with header `flags & 4` and exactly the 7
  functions whose own body contains a top-level `try { ... } catch (...) { ... }` block. WAT func 8 enters `flags&4` functions through
  func 141 (`runFrameWithExceptionLoop`, ctx+20/ctx+16 handler fields) instead of func 68.
- `THROW` (op94) pops the value and calls WAT func 10 (raise path); 12 THROW sites occur in
  12 functions (f70, f114, f115, f190, f195, f265, f420, f426, f474, f475, f483, f577),
  most without a local SET_TRY handler - exceptions propagate to the caller's handler.

### 3.2 Builtin table usage

- `CALL_BUILTIN tab[K]` occurs with 22 distinct slots: 0,9,11,12,16,17,21,22,23,25,26,27,28,
  31,33,34,35,36,37,39,40,44 (45 functions contain at least one CALL_BUILTIN).
- `PUSH_FUNC fK` references 25 distinct slots (28 sites): 1..10,12,13,15,18,20,24,27,29,30,
  35,38,41,43,44,46; it builds a kind-5 function object for WASM elem-table slot K with
  header `+36 = 1`.
- Union = 42 of 47 slots; unreferenced slots are 14,19,32,42,45.


## 4. Value representation

All VM values are 8-byte little-endian words; the tag is the top 16 bits (`value >> 48`).
Low 32 bits carry the payload; bits 32..47 are zero except for `T_HOST` subtype.

| unsigned pattern | tag (dec / hex) | payload | notes |
|---|---|---|---|
| `< 0xFFF9000000000000` | — | raw IEEE-754 f64 bits | checked with unsigned `i64.lt_u` against `-1970324836974592` (f7/f32/f75) |
| 0xFFF9 | 65529 `T_UNDEFINED` | 0 | `i64.const -1970324836974592` |
| 0xFFFA | 65530 `T_NULL` | 0 | `i64.const -1688849860263936` |
| 0xFFFB | 65531 `T_OBJECT` | low32 = linear-memory offset of object header | host `w()` returns undefined; wasm uses pointer |
| 0xFFFC | 65532 `T_LONG` | low32 = host-ref table index (long host string) | materialized by f82 (host action 55 X_TEXT) |
| 0xFFFD | 65533 `T_HOST` | low32 = host-ref index; bits 32..35 = `H_*` subtype | host E() creates: 2 H_FUNCTION, 3 H_BYTES, 4 H_OBJECT, 7 H_ARRAY; descriptor also defines 1 H_ALL, 5 H_BIGINT, 6 H_SYMBOL, 8 H_ZERO |
| 0xFFFE | 65534 `T_STRING` | low32 = pointer to raw UTF-16 buffer (16-byte header) | |
| 0xFFFF | 65535 `T_BOOL` | 0 / 1 | `true=0xFFFF000000000001` (-281474976710655), `false=0xFFFF000000000000` |

Key conversion helpers:
- f7 `toNumberF64`: raw f64 if `value < 0xFFF9...` unsigned; T_OBJECT → f96 ToString then
  recurse; T_STRING numeric parse (digit loop, only integer decimal strings; requires
  < 2^53), non-numeric T_STRING / T_LONG / T_HOST → host action 53 X_NUMBER; T_BOOL true→1,
  false→0; T_NULL→0; T_UNDEFINED→NaN (`0x7FF8000000000000`).
- f53 `toI32TruncSat`: f7 then `trunc_sat_f64_s` when `abs < 9e18`; if
  `9e18 <= abs < 1e308`, reduce via host action 46 X_MOD with (value, 2^32) and
  truncate; NaN / infinite / `abs >= 1e308` return 0.
- f32 `toBoolean`: number != 0 && !NaN; string length != 0; T_HOST false for subtypes 8
  (H_ZERO) and 1 (H_ALL), true otherwise; bool; null/undefined false; objects true.
- f75 `valueEqOp`: both numbers → f64.eq; identical i64 bits → true; both string/long →
  f19 length+char compare; else false.
- f96 `toStringValue`: numbers integral & |x|<9.1e15 → f46 decimal; other numbers → host
  action 53 X_NUMBER (f110) -> string; string/long passthrough; arrays/bytes → join via f23
  with ","; objects → const string str#19 `"[object Object]"`; T_NULL → str#0 `"null"`,
  T_UNDEFINED → str#3 `"undefined"`, true/false → str#17/str#14.
- f18 `toHostValue`: converts wasm value for host actions into
  T_HOST; strings/objects cached at object `+20` (kind 5/6/8 are host-bound via host
  action 48 X_WRAP + 50 X_BIND); strings with `+8==0` are scanned for code unit 0xFDD7
  (64983) and aborted via f139 if found (unexplained sentinel).

## 5. Object layout

All objects allocated by f33 are at least 48 bytes; fields are i32 unless noted.

Common header:
```
+0   i32  kind / class id
+4   i32  [[Prototype]] pointer (default written by f33 from prototype table 1160+kind*4;
           0 = none; overridden by f34 from constructor.prototype for `new`)
+8   i32  own-property vector pointer (16-byte entries: key i64 (T_STRING/key value), value i64)
+12  i32  own-property count
+16  i32  own-property capacity
+20  i32  cached host counterpart handle (f18; for kind 5/6/8 this is the host wrapper id)
+24  i32  host callable/global handle ("buffer window" set by f62; if nonzero, property
           get/call falls back to host object handle)
+28..  kind-specific payload
```
Fields +8, +12 and +16 are common to objects (f81/f118/f88).

Kinds (class ids; names reconstructed from `rt_registerTypeProto` and `rt_allocTypedObject` usage in [UmberDecompiler](https://github.com/66hh/UmberDecompiler/tree/b3d906a2) output):

| kind | type | layout / evidence |
|---:|---|---|
| 1 | `Uint8Array` / bytes | +28 data ptr (raw bytes), +32 byte length; f142 alloc, f13 copy-slice, f20 shared subarray, f50 set, f48 element get, f133 element set; host X_BYTES(39)/X_COPY(54) in f94/f18 |
| 2 | `Map` | hash table: +28 entry array ptr (24-byte entries: key i64, value i64, next i32), +32 used count, +36 bucket array ptr, +40 live size, +44 bucket count; f22/f93/f99/f49/f90/f140/f64/f105; `size` property +40 (f60) |
| 3 | plain object / instance | +8/+12/+16 property vector; created by f34 `new`, opcode 36 `NEW_ARRAY_EMPTY` (preallocated capacity), and function.prototype creation in f60 |
| 4 | `Array` | +28 elements ptr (8-byte tagged slots), +32 length, +36 capacity; f106 alloc, f79 append, f13 slice, f48/f133 indexed access, f94 spread, `length` property +32 (f60) |
| 5 | `Function`/closure | +28 func index (inner-VM fN) **or** elem-table index if +36==1; +32 closure env raw pointer (0 if none); +36 builtin flag (1 = call_indirect table builtin); f129 alloc; f34 construct; f60 `prototype`; f8 call |
| 6 | promise record | no special wasm fields beyond header; +16 checked as boolean flag by f73 (`rt_objFlag16Set`); kind 6 converted via VM global slot 0 in f94/f18 |
| 7 | regex object | ordinary properties (`steps` u16 blob, `global`); +16 flag also read by f73; f135/f74 engine |
| 8 | `Error`/`TypeError` instance | kind overwritten from 5→8 by f65 `rt_setObjKind8`; f18 treats like callable host wrapper; f94 skips conversion loop for kind 8 |
| 9 | `Set` | same layout/ops as Map |
| 10 | `String` wrapper class | never allocated by wasm; only used as prototype-table index for primitive string property lookups (f63) |

Raw text buffer (`T_STRING` points here; f138 allocates `16 + 2*len` bytes):
```
+0   u32  length in UTF-16 code units
+4   u32  interned canonical buffer pointer (written by f24; 0 until interned)
+8   u32  host-string cache index (wrapper T writes h[t/4+2] at creation; f18 skips
          0xFDD7 scan when nonzero)
+12  u32  cached FNV-1a hash | 1 (f5; 0 = uncomputed)
+16  u16[length]  UTF-16LE code units
```
Field `+4` is the interned string pointer — f24 (`internString`, L2132-2235) stores the canonical interned
string pointer there and every intern returns `load[ptr+4]`; field `+8` is the host string
cache index set by the host wrapper (worker-extract line 45: `h[t/4+2]=x(e)`), not merely
"zero".

Closure environment blocks (`ENV_ALLOC_22`/`ENV_ALLOC_91`, f68 handlers op22/op91):
`alloc(count*8)`; cell 0 = parent env pointer, cells 1..count-1 = `T_UNDEFINED`; raw pointer
stored untagged into the frame slot. f71 walks `env = load[env+0]` `depth` times; f24/f71
also used for upvalue get/set (op48/op37) with f6 write barrier.

## 6. Call stack, frames, and execution protocol

VM operand/frame stack: `g1` starts at 214880 grows upward, guard at 280416 (f8 computes
`frame + frameSize > 280416` only for stack-allocated frames). Host-call argument arena:
`g2` starts 418352 grows upward, guard 434736 (f103). Heap starts at `g0=444984`.

### 6.1 Frame layout (created by f8 `callValue`)

Function metadata record for inner-VM function fN is at pointer-table slot
`157008 + 4*(1398+N)` (4-byte header at record start, then bytecode). Header bytes
(after position-salted unmask):
`byte0 = numParams`, `byte1 = numSlots` (params + locals slots), `byte2 = reserve`
(extra operand-stack slots), `byte3 = flags`:
- bit0 (1): heap-allocated frame via f131 instead of g1 stack (not observed set in 20.3155.1).
- bit1 (2): rest/varargs function — extra args from `numParams..argc-1` packed into an
  array via f106/f79 and stored into the next slot (8 inner functions have it).
- bit2 (4): run frame through f141 `runFrameWithExceptionLoop` instead of directly f68
  (7 inner functions: f1, f4, f13, f65, f93, f100, f175).
- Verified flag distribution across all 680 inner functions (identical 20.3155.1 and
  19.39161.4): flags byte values {0: 666, 2: 7, 4: 6, 6: 1}; bit0 never set; bit1 set
  in 8 functions (7 rest-only + 1 rest+try); bit2 set in 7 functions (6 try-only +
  1 rest+try).

Frame size = `32 + 8*(numSlots + reserve)`. Frame header occupies slots 0..3:
```
frame+0   i64 slot0  raw closure env pointer (zero-extended from callee+32)
frame+8   i64 slot1  `this` receiver
frame+16  i32        current pc / "live frame" field (set to metaPtr+4 when frame created;
                     cleared on f68 entry; also read via f73 rt_objFlag16Set when passed a
                     frame pointer; not used for saving between recursive wasm calls; local
                     wasm state holds pc/sp)
frame+20  i32        try/catch resume pc (written by SET_TRY op79; read+cleared by f68 on resume)
frame+24  i32        initial operand-stack pointer = frame+32+8*numSlots (normal f68 entry)
frame+28  i32        identical copy of frame+24, written only at frame creation; used by f68
                     exception-resume mode: sp=load[frame+28]+8, pending exception (global3) is
                     stored at sp-8 = initial stack base, so a catch handler starts with the
                     thrown value on a fresh operand stack
frame+32  i64 slot4+ parameters then locals (numSlots slots; args copied for slots < numParams,
                     remaining fixed slots = T_UNDEFINED)
above     operand stack grows upward from frame+32+8*numSlots; dispatcher keeps live sp in
          wasm local3 and pc in wasm local2
```
GET_LOCAL (opcode 54) / SET_LOCAL (85) index `frame + decoded_slot*8` (so slot 0=env,
slot 1=this, slot 2/3 reserved, slot 4+ = params/locals). UPVALUE_GET/SET use slot0 base and
walk parent env blocks.

### 6.2 Calling conventions

f8 `callValue(callee i64, this i64, argvPtr i32, argc i32) -> i64`:
1. If `callee` is **not** `T_OBJECT` kind 5 (i.e., not a wasm closure): 
   - host action **X_CALL (52)** via f95(52, callee, this', argv, argc), where `this'` is
     `this` unless `this` is T_OBJECT with header `+24 == 0`, in which case the special
     `T_OBJECT` payload 0 value `0xFFFB000000000000` is passed (host treats as undefined).
2. If kind 5 and header `+36 != 0` (native builtin): `call_indirect (type 2)` with
   `table[callee+28](this, argv, argc)` — the elem-table builtin receives `this` in local0
   and the argument vector pointer/argc in local1/local2.
3. If kind 5 and `+36 == 0` (inner-VM closure):
   - funcIdx = `callee+28`; meta = `ptrTable[1398+funcIdx]`; decode header bytes with mask
     `D(p)` (same position-salted formula, constants 0xE3EAD169/0xBEADC899).
   - frame allocation, header stores (env=callee+32, this, pc=meta+4, sp fields), arg copy
     loop, optional varargs array, flags handling:
     - bit0 set: heap frame + trampoline through function object at memory `[1280]`
       (`rt_setVmGlobalSlot(1, ...)`): stores frame pointer on stack as f64 bits, calls f8
       with callee=`mem[1280]`, this=UNDEF, argv=&framePtr, argc=1; restores g1.
     - else: g1 = frame+frameSize; result = flags&4 ? f141(frame,0) : f68(frame,0);
       restores g1.

CALL opcode operand layouts (from handlers):
- op8 CALL (argc): stack `[..., this, fn, arg0..arg_{n-1}]` → pops fn+this+args, pushes result.
- op25 CALL (argc): stack `[..., fn, arg0..arg_{n-1}]` (this = undefined) → result.
- op28 NEW (argc): stack `[..., ctor, args...]` → f34 `constructValue`.
- op87 NEW (argc): alternate encoding of NEW.
- op45 CALL_BUILTIN (slot, argc): stack args only, this = T_UNDEFINED; `call_indirect(table[slot])`.
- op90 CALL_METHOD (str#idx, argc): stack `[..., receiver, args...]`; f51 resolves method by
  name (f57/f63/f88/prototype/host X_METHOD 47 or 64 via f95), calls it.

### 6.3 Exception / return protocol

- RETURN (op75/op83): pops TOS and returns it as i64 from f68.
- THROW (op94): pops TOS and calls f10(value) → sets global3, calls import `el` (hostRaise),
  which throws a JS Error; the wasm unwinds to the enclosing host action call (`KS`),
  where the host catches it, stores error object in OUT and returns status 1.
- SET_TRY (op79): decodes unsigned u16 offset; stores `frame+20 = (pc+1+off)` (or 0 if
  raw==0) as resume handler target.
- f141 `runFrameWithExceptionLoop(frame, firstFlag)`:
  loop condition is `firstFlag == 0 ? true : frame+20 != 0`. First iteration
  (`firstFlag==0`) always runs: calls host action X_TRY(59) via f119(59, frame, 0) — host
  X_TRY invokes `exports.q(frame, 0)` = f4 → f68(frame, resume=0). If host status==0:
  return OUT (normal result). If status!=0: restore g1/g2 saved before loop via f134 (g3
  becomes the caught error from OUT) and set firstFlag=1. Next iteration runs only if
  `frame+20 != 0` (an active SET_TRY handler target): calls X_TRY(59, frame, 1) → f4 →
  f68(frame, resume=1), which sets pc=frame+20, clears frame+20, sets sp=frame+28+8 and
  writes global3 at sp-8 (pending exception on top of reset stack) and executes the
  catch/handler body. If no handler target remains (`frame+20==0`), loop exits, clears
  frame+16, and rethrows via f10(global3). This matches the 7 functions with header
  flags&4 and the seven nonzero SET_TRY sites.
- Export entry chain: host calls `vl(handle, argc)` (f86) → host action X_TRY(59) →
  `q(-handle, argc)` (f4, handle<=0 path) → f8(callee=T_OBJECT(-handle), this=STAGE[0],
  argv=stack copy of STAGE+8, argc) → f68/f141. Conversely wasm→host→wasm reentry uses
  the same X_TRY callback (f4 handle>0 path → f68(handle, argc!=0); used by f141 and by
  host X_WRAP closures that re-enter via `k(target, argc)` → export vl).
- Heap-frame / step trampoline detail: f8 flags bit0 path stores the frame pointer as
  f64 bits (`f64.convert_i32_s`) and calls the function in global slot 1 (`mem[1280]`)
  with argv=[framePtr]. Inner function f93 (slot-1 wrapper) passes that value to
  `rt_vmStepInternal` (f38, builtin slot 1), which recovers the i32 frame pointer via
  f53, pushes global3 onto the frame stack at `frame+24`, optionally advances `frame+24`,
  and calls f141(frame, flag). f93 then calls `rt_objFlag16Set` (f73) on the same value;
  f73 converts its argument with f53 and returns `mem[addr+16] != 0`, i.e. it reads the
  frame's code-pointer/live flag. (Bit0 is never set in this build's 680 functions; the path is dormant.)

