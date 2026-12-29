# Inner VM instruction set

20.3155.1, dispatcher function 68. The table records the 95 numbered slots and 78 valid encodings; names and stack effects are reconstructed. See [VM format](vm.md) and [artifact fingerprints](evidence.md).

## Dispatch summary

- Opcode fetch: `op = mem[pc] ^ ((((pc ^ 0xE3EAD169) * 0xBEADC899) & 0xFFFFFFFF) >> 24)`.
- `br_table` has 96 entries: indices 0..94 are opcodes; entry 95 is the default label (`@5`,
  `unreachable`) also used by the 17 invalid opcode slots
  `5,13,18,24,34,35,40,43,46,47,53,67,74,82,86,88,92`.
- 78 slots are valid opcodes covering 66 distinct mnemonics (12 mnemonics have two
  opcode encodings: CALL, PUSH_STR, PUSH_FALSE, BUILD_ARRAY, MUL, NEW, PUSH_NULL, DUP2,
  SWAP, GE, PUSH_I16, RETURN). At opcode level 77 of 78 encodings occur in the 14,122
  decoded instructions; only opcode 38 (second PUSH_NULL encoding) is never used.
- Operand bytes: each byte is decoded with the same byte mask at its own address, then each
  operand (1, 2 or 4 bytes, assembled LE/BE as noted) is XORed with the per-opcode salt.
  For the 4-byte `FOR_ITER` operand: bytes 0 and 1 are two 1-byte slots, bytes 2-3 are one
  BE u16 jump offset. `PUSH_F64` XORs each of its 8 bytes with 213 then reads LE double.
- `pc` in all target formulas is the address of the opcode byte.

## Opcode table

`@N` = block label of the handler in func 68 (the br_table target). All salts below were
found verbatim inside the handler body in program.wat.

| op | hex | mnemonic | operand bytes | operand fields (decode) | jump formula | @ | uses (20.3155.1) | semantics (inferred from handler WAT + reference pipeline) | stack (inferred) |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0x00 | BAND | 0 | - | - | @39 | 14 | bitwise AND | 2 -> 1 |
| 1 | 0x01 | TO_ARRAY | 0 | - | - | @51 | 41 | spread iterable/string (code-point aware) into a VM array | 1 -> 1 |
| 2 | 0x02 | INDEX_GET | 0 | - | - | @45 | 308 | obj[key] read (f137) | 2 -> 1 |
| 3 | 0x03 | GT | 0 | - | - | @44 | 8 | numeric/string compare > (cmp == 1) | 2 -> 1 |
| 4 | 0x04 | INDEX_SET | 0 | - | - | @24 | 25 | obj[key] = val (f133); may invoke VM setters; leaves val | 3 -> 1 |
| 5 | 0x05 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 6 | 0x06 | POP | 0 | - | - | @34 | 282 | discard top of operand stack | 1 -> 0 |
| 7 | 0x07 | SHR | 0 | - | - | @75 | 4 | signed >> | 2 -> 1 |
| 8 | 0x08 | CALL | 1 | 1B/LE xor 0x76 | - | @7 | 4 | call stack layout [this, fn, args...] (op8) / [fn, args...] (op25) | argc+2 or argc+1 -> 1 |
| 9 | 0x09 | TYPEOF | 0 | - | - | @52 | 5 | typeof -> string (func 44) | 1 -> 1 |
| 10 | 0x0a | PUSH_STR | 2 | 2B/LE xor 0x2976 | - | @23 | 454 | push interned string str#idx from pool | 0 -> 1 |
| 11 | 0x0b | GET_GLOBAL | 2 | 2B/LE xor 0xe92b | - | @69 | 1336 | push VM global slot g[idx] (global table base 415640 per reference pipeline) | 0 -> 1 |
| 12 | 0x0c | PUSH_STR | 2 | 2B/BE xor 0xaeb9 | - | @18 | 1147 | push interned string str#idx from pool | 0 -> 1 |
| 13 | 0x0d | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 14 | 0x0e | PUSH_FALSE | 0 | - | - | @46 | 27 | push false | 0 -> 1 |
| 15 | 0x0f | SPREAD_OBJ | 0 | - | - | @57 | 15 | copy enumerable own props source->target (f108) | 2 -> 1 |
| 16 | 0x10 | EQ | 0 | - | - | @25 | 114 | checked value equality / string equality (f75 loose_eq) | 2 -> 1 |
| 17 | 0x11 | PUSH_FUNC | 1 | 1B/LE xor 0xd7 | - | @8 | 28 | push closure object for WASM elem-table builtin #f (flag +36 = 1) | 0 -> 1 |
| 18 | 0x12 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 19 | 0x13 | JMP_IF_NOT_UNDEF | 2 | 2B/LE xor 0xe142 | target = pc+1 + u16 | @58 | 13 | pop T0; jump if T0 !== undefined (strict UNDEF tag compare) | 1 -> 0 |
| 20 | 0x14 | BUILD_ARRAY | 1 | 1B/LE xor 0xd7 | - | @9 | 331 | pop n values, push VM array | n -> 1 |
| 21 | 0x15 | TO_NUM | 0 | - | - | @77 | 19 | convert to f64 (to_f64) | 1 -> 1 |
| 22 | 0x16 | ENV_ALLOC_22 | 3 | 1B/LE xor 0xd5; 1B/LE xor 0xd5; 1B/LE xor 0xd5 | - | @82 | 34 | alloc env block: parent=ctx[parentSlot], cells 1..count-1=UNDEF, store raw ptr in ctx[dst] | 0 -> 0 |
| 23 | 0x17 | MUL | 0 | - | - | @61 | 24 | multiply | 2 -> 1 |
| 24 | 0x18 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 25 | 0x19 | CALL | 1 | 1B/LE xor 0x30 | - | @32 | 1282 | call stack layout [this, fn, args...] (op8) / [fn, args...] (op25) | argc+2 or argc+1 -> 1 |
| 26 | 0x1a | FOR_ITER | 4 | 1B/LE xor 0xe; 1B/LE xor 0xe; 2B/BE xor 0x240e | target = pc+3 + u16 | @31 | 13 | load arr=ctx[s0], idx=ctx[s1]; if idx < arr.length: push arr[idx], idx++ ; else jump to target | 0 -> 1 (fallthrough) / 0 (jump) |
| 27 | 0x1b | LE | 0 | - | - | @10 | 6 | compare <= | 2 -> 1 |
| 28 | 0x1c | NEW | 1 | 1B/LE xor 0xda | - | @67 | 9 | construct with argc args | argc+1 -> 1 |
| 29 | 0x1d | JMP | 2 | 2B/LE xor 0xa91f | target = pc+1 + s16 | @70 | 182 | unconditional jump | 0 -> 0 |
| 30 | 0x1e | NEG | 0 | - | - | @49 | 4 | f64 negate | 1 -> 1 |
| 31 | 0x1f | PUSH_NULL | 0 | - | - | @74 | 2 | push null | 0 -> 1 |
| 32 | 0x20 | MOD | 0 | - | - | @26 | 2 | remainder | 2 -> 1 |
| 33 | 0x21 | ARRAY_PUSH | 0 | - | - | @40 | 14 | append single value to array (f79); leaves array | 2 -> 1 |
| 34 | 0x22 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 35 | 0x23 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 36 | 0x24 | NEW_ARRAY_EMPTY | 1 | 1B/LE xor 0x76 | - | @80 | 89 | push new empty VM array with capacity hint | 0 -> 1 |
| 37 | 0x25 | UPVALUE_SET | 3 | 1B/LE xor 0x8d; 1B/LE xor 0x8d; 1B/LE xor 0x8d | - | @54 | 174 | walk parent chain from ctx[b0] depth b1, write cell b2 = pop T0 | 1 -> 0 |
| 38 | 0x26 | PUSH_NULL | 0 | - | - | @62 | 0 | push null | 0 -> 1 |
| 39 | 0x27 | DUP2 | 0 | - | - | @68 | 1 | duplicate top two stack slots | 2 -> 4 |
| 40 | 0x28 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 41 | 0x29 | PUSH_UNDEF | 0 | - | - | @50 | 62 | push undefined | 0 -> 1 |
| 42 | 0x2a | SWAP | 0 | - | - | @83 | 3 | swap top two stack slots | 2 -> 2 |
| 43 | 0x2b | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 44 | 0x2c | PUSH_TRUE | 0 | - | - | @41 | 163 | push true | 0 -> 1 |
| 45 | 0x2d | CALL_BUILTIN | 2 | 1B/LE xor 0xb7; 1B/LE xor 0xb7 | - | @73 | 69 | call WASM native builtin elem-table #tab (see builtin_names.json) | argc -> 1 |
| 46 | 0x2e | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 47 | 0x2f | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 48 | 0x30 | UPVALUE_GET | 3 | 1B/LE xor 0x7e; 1B/LE xor 0x7e; 1B/LE xor 0x7e | - | @27 | 682 | walk parent chain from ctx[b0] depth b1, push cell b2 | 0 -> 1 |
| 49 | 0x31 | NOT | 0 | - | - | @22 | 72 | logical not | 1 -> 1 |
| 50 | 0x32 | ARRAY_SPREAD_PUSH | 0 | - | - | @16 | 13 | append all iterable elements to array (f136); leaves array | 2 -> 1 |
| 51 | 0x33 | ADD | 0 | - | - | @56 | 394 | numeric add or string concatenation | 2 -> 1 |
| 52 | 0x34 | SUB | 0 | - | - | @35 | 35 | subtract | 2 -> 1 |
| 53 | 0x35 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 54 | 0x36 | GET_LOCAL | 1 | 1B/LE xor 0x8e | - | @19 | 1202 | push frame slot[idx] (slot[0]=env ptr, slot[1]=this, slot[2..3]=reserved, slot[4..]=params/locals) | 0 -> 1 |
| 55 | 0x37 | USHR | 0 | - | - | @53 | 5 | unsigned >>> | 2 -> 1 |
| 56 | 0x38 | GE | 0 | - | - | @17 | 4 | compare >= (unsigned cmp < 2) | 2 -> 1 |
| 57 | 0x39 | PUSH_I16 | 2 | 2B/BE xor 0x13a7 | - | @81 | 340 | push signed 16-bit integer immediate | 0 -> 1 |
| 58 | 0x3a | SET_INDEX_KEY | 0 | - | - | @20 | 277 | obj[key]=val where key is on stack (set_prop(T2,str(T1),T0)); leaves obj | 3 -> 1 |
| 59 | 0x3b | PUSH_F64 | 8 | 8B/f64 salt=213 | - | @29 | 47 | push IEEE754 double immediate (8 operand bytes) | 0 -> 1 |
| 60 | 0x3c | GET_PROP | 2 | 2B/LE xor 0xa8fd | - | @21 | 248 | obj[str#idx] read | 1 -> 1 |
| 61 | 0x3d | DIV | 0 | - | - | @48 | 23 | divide | 2 -> 1 |
| 62 | 0x3e | SET_PROP | 2 | 2B/BE xor 0xe3b8 | - | @64 | 286 | obj[str#idx]=val; leaves obj | 2 -> 1 |
| 63 | 0x3f | JMP_IF_TRUE | 2 | 2B/LE xor 0xd1e3 | target = pc+1 + s16 | @6 | 28 | pop T0; jump if truthy (func 32 truthiness) | 1 -> 0 |
| 64 | 0x40 | DUP | 0 | - | - | @37 | 201 | duplicate top stack slot | 1 -> 2 |
| 65 | 0x41 | BXOR | 0 | - | - | @13 | 3 | bitwise XOR | 2 -> 1 |
| 66 | 0x42 | PUSH_FALSE | 0 | - | - | @42 | 124 | push false | 0 -> 1 |
| 67 | 0x43 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 68 | 0x44 | JMP_IF_NULLISH | 2 | 2B/BE xor 0x5e5a | target = pc+1 + u16 | @47 | 71 | pop T0; jump if T0 is UNDEF or NULL (== null) | 1 -> 0 |
| 69 | 0x45 | MAKE_CLOSURE | 3 | 2B/LE xor 0x1a; 1B/LE xor 0x1a | - | @55 | 679 | push closure for fChild capturing env ctx[envSlot] (call 129) | 0 -> 1 |
| 70 | 0x46 | MUL | 0 | - | - | @72 | 7 | multiply | 2 -> 1 |
| 71 | 0x47 | JMP_IF_FALSE | 2 | 2B/BE xor 0x7b1a | target = pc+1 + s16 | @12 | 170 | pop T0; jump if falsy (func 32 truthiness) | 1 -> 0 |
| 72 | 0x48 | TO_STR | 0 | - | - | @66 | 152 | JS ToString (func 96) | 1 -> 1 |
| 73 | 0x49 | DUP2 | 0 | - | - | @79 | 1 | duplicate top two stack slots | 2 -> 4 |
| 74 | 0x4a | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 75 | 0x4b | RETURN | 0 | - | - | @71 | 345 | return top of stack to caller | 1 -> 0 |
| 76 | 0x4c | LT | 0 | - | - | @38 | 29 | compare < (cmp == -1) | 2 -> 1 |
| 77 | 0x4d | GE | 0 | - | - | @76 | 2 | compare >= (unsigned cmp < 2) | 2 -> 1 |
| 78 | 0x4e | BUILD_ARRAY | 1 | 1B/LE xor 0x7f | - | @60 | 41 | pop n values, push VM array | n -> 1 |
| 79 | 0x4f | SET_TRY | 2 | 2B/BE xor 0xc969 | handler = pc+1 + u16 (0 => clear) | @11 | 21 | set exception handler ctx+20 = pc+1+raw (0 clears) | 0 -> 0 |
| 80 | 0x50 | BOR | 0 | - | - | @36 | 2 | bitwise OR | 2 -> 1 |
| 81 | 0x51 | SWAP | 0 | - | - | @59 | 1 | swap top two stack slots | 2 -> 2 |
| 82 | 0x52 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 83 | 0x53 | RETURN | 0 | - | - | @63 | 342 | return top of stack to caller | 1 -> 0 |
| 84 | 0x54 | PUSH_I16 | 2 | 2B/BE xor 0xe184 | - | @65 | 820 | push signed 16-bit integer immediate | 0 -> 1 |
| 85 | 0x55 | SET_LOCAL | 1 | 1B/LE xor 0x72 | - | @14 | 274 |  |  |
| 86 | 0x56 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 87 | 0x57 | NEW | 1 | 1B/LE xor 0xf3 | - | @15 | 8 | construct with argc args | argc+1 -> 1 |
| 88 | 0x58 | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 89 | 0x59 | IN | 0 | - | - | @43 | 1 | "key in obj" operator (f31) | 2 -> 1 |
| 90 | 0x5a | CALL_METHOD | 3 | 2B/BE xor 0x4c5f; 1B/LE xor 0x5f | - | @33 | 481 | method call obj[str#idx](args...) | argc+2 -> 1 |
| 91 | 0x5b | ENV_ALLOC_91 | 3 | 1B/LE xor 0x41; 1B/LE xor 0x41; 1B/LE xor 0x41 | - | @78 | 33 | alloc env block (alt encoding, same effect as op22) | 0 -> 0 |
| 92 | 0x5c | INVALID | 0 | - | - | @5 | 0 | unreachable trap handler | - |
| 93 | 0x5d | SET_GLOBAL | 2 | 2B/LE xor 0x40a4 | - | @30 | 338 | pop T0 into VM global slot g[idx] | 1 -> 0 |
| 94 | 0x5e | THROW | 0 | - | - | @28 | 12 | throw top of stack (via func 10) | 1 -> 0 |

## Decoding details

All 14,122 decoded instructions fit their function boundaries, and branch and exception targets land on instruction starts. The handler bodies contain the operand salts recorded here.

The conditional opcodes 19 and 68, FOR_ITER and SET_TRY use unsigned offsets. JMP, JMP_IF_TRUE and JMP_IF_FALSE use signed offsets. Jump bases are relative to the opcode address, as specified in the table.
