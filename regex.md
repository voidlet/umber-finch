# Serialized regular expressions

The 147 call sites contain 143 distinct programs. The regex renderings are best-effort translations of the NFA; line numbers refer to the upstream decompiled listing. The global column denotes the second argument of the regex constructor.

## 1. Where the engine lives

| WAT func | WAT lines | Type | Role |
|---|---|---|---|
| func 135 | 13371–13531 | `(i64 i32 i32)->i64` | `rt_regexMatch` wrapper: argument/string coercion, search loop, capture result assembly. **elem table slot 25** (see elem line 13875; table index 25 = func 135). |
| func 74 | 8219–8754 | `(i32 i32 i32 i32 i32)->i32` | Backtracking NFA interpreter for one anchored match attempt at a given text position. Recurses on 0x07 lookahead. |
| func 91 | 9565–9672 | `(i32 i32 i32)->i32` | First-character prefilter using the header bitmap / non-ASCII flag. |
| func 102 | 10842–10955 | `(i32 i32 i32)->i32` | Character-class membership test. |
| func 139 | 13746–13756 | `()->i64` | Backtrack-stack overflow guard: calls host action 58 (`X_FULL` in descriptor; worker-extract maps it to `throw Error("memory")`) then `hostRaise`. |
| func 106/79/128/57/81 | — | — | Array alloc/push, substring string alloc, interned-property string lookup, property set — used by func 135 to build `[full, g1…gN]` and `.index`. |

The two `call_indirect (type 2)` sites in `program.wat` are func 68 line 5834
(the inner-VM instruction handler that invokes a builtin slot) and func 8 line
703 (builtin function-object helper). `UmberDecompiler/builtin_names.json`
(reference read-only) names slot 25 `rt_regexMatch`; table slot 25 is func 135
in both 20.3155.1 and 19.39161.4 (elem section byte-identical), and
func 135's behavior matches the `rt_regexMatch(steps, text, index[,
true])` call sites (3 vs 4 arguments selects boolean vs match-array result).

Inner-VM call sites:
only three `CALL_BUILTIN tab[25]` sites exist in the inner bytecode, matching
the wrappers exactly:
- f12 (`matchRegexAll`), line 761/773: argc=4 (`rt_regexMatch(steps, text, idx, true)`),
- f45 (type-7 prototype `test`), line 1306/1311: argc=3 (`...index, 0`) then `NOT; NOT`,
- f46 (type-7 prototype `exec`), line 1316/1322: argc=4 (`...index, 0, true`).
No other inner-VM function calls builtin slot 25.

### Calling convention observed for func 135

- `param0` (i64): unused (callee/receiver slot).
- `param1` (i32): pointer to an argv array of tagged 64-bit values
  (`argv[0]=steps`, `argv[1]=text`, `argv[2]=index`, optional `argv[3]=true`).
- `param2` (i32): argc. `argc < 4` returns boolean `true` (`T_BOOL` payload 1 =
  `0xffff000000000001`) on match; `argc >= 4` returns a match array. On no
  match both modes return `T_NULL` (`0xfffa000000000000`). The 4th argument's
  value is not read; only the count matters.
- String objects (created by export `Le`/func 125 for type 10): `i32 [obj+0]` =
  UTF-16 length, `u16 [obj+16 + 2*i]` = code unit i. Value tag `T_STRING` is
  `0xfffe` in bits 48..63, pointer in the low 32 bits. `func 82` unwraps the
  pointer (rejecting `T_LONG`), `func 96` coerces the second argument to a
  string/tagged value.

## 2. Serialized program format (verified on all 147 blobs)

### 2.1 Header (19 code units, each 0..255; program always begins at unit 19)

| unit | meaning |
|---|---|
| 0 | capture-group count **N** (used slots are 0..2N-1; distribution: 0→92 blobs, 1→47, 2→7, 5→1) |
| 1 | ignore-case flag (folds ASCII A–Z of the **text** to a–z before comparisons; 0 in all 147 blobs) |
| 2..17 | 128-bit little-endian bitmap of possible first ASCII characters for matches starting at pos>0: bit for char c is `(header[2+(c>>3)] >> (c&7)) & 1` |
| 18 | non-ASCII first-character allowed flag (set in 5 blobs, e.g. `\s`/`[^a-z0-9]`-class first tokens) |

Verification (`tools/regex_model.py`, output
`static_verification.txt`): 147/147 blobs agree with:
- `header[0]` == number of capture slots derived from reachable 0x04 operands
  (all slot sets contiguous 0..2N-1);
- `header[2..17]` == ASCII first-char set computed from the program for
  positions >0 (leading `^`-anchored paths excluded because func 135 always
  tries pos 0 directly; negated first classes conservatively set all 128 bits
  plus non-ASCII);
- `header[18]` == whether a class/range can yield a >127 first char (or the
  first token is a negated class).

### 2.2 Instruction set (dispatch in func 74 lines 8303–8705)

`func 74` loads `op = codes[pc]` (u16), `operand = codes[pc+1]`, and dispatches
through 11 nested blocks with `br_table 0..10` (labels @15..@5). Branch depths
0–9 handle opcodes 0x00–0x09; the default arm (opcodes ≥10, including shifted
literals ≥0x28) is the literal-character handler.

| opcode | size (units) | operands | semantics (verified against WAT + dynamic tests) |
|---|---|---|---|
| 0x00 | 2 | raw char | literal exact char `c == operand` (used for `\n` where `char+8` would collide with opcodes; 3 uses = leading newline). Advances pos+1, pc+2. |
| 0x01 | 3+2k | neg, k, (lo,hi)×k | character class; range endpoints inclusive raw UTF-16 values, tested by func 102; returns `not neg` on hit else `neg`. Caller only calls func 102 when text char ≥0 (so negated class never matches end-of-string). pos+1. |
| 0x02 | 3 | t1, t2 | split: push backtrack entry `(t2, pos)`, continue at t1 (try t1 first; greedy/ordered choice). |
| 0x03 | 2 | t | jump to t. |
| 0x04 | 2 | slot | save `slots[slot]` on backtrack stack (as `-1-slot`), then `slots[slot]=pos`; pc+2. Even slot = 2g group g start, odd = 2g+1 group g end. Restored when backtracking pops the save entry. |
| 0x05 | 2 | 0/1 | anchor: operand 0 → success iff `pos==0` (`^`); operand 1 → `pos==len` (`$`). No line/multiline semantics. |
| 0x06 | 2 | 0/1 | ASCII word-boundary assertion: `(prev_is_word != cur_is_word) == operand`, word chars `[A-Za-z0-9_]`, string edges non-word (operand 1 = `\b`, 0 = `\B`). **Not used in the 147 blobs**, exercised by synthetic test. |
| 0x07 | 3+subprog | neg, after | lookahead assertion: recursively call func 74 at pc+3 with same pos and same backtrack-stack pointer/capture slots; success iff `((result < 0) == neg)` (neg=0 positive, neg=1 negative); then pc=after. The subprogram ends in 0x08 accept. Used once (line 2407 blob). |
| 0x08 | 1 | — | accept: return current pos as match end. |
| 0x09 | 3 + inline | first(+8), alt | first-char dispatch: if `text_char + 8 == first` then push `(alt,pos)` and continue at pc+3; otherwise set pc=alt and skip chained 0x09 entries whose first mismatches. This is an optimization only (no char consumed). |
| 0x0a..0x27 | — | — | not valid as an executed opcode; would fall into the literal arm. None present at reachable pcs. |
| ≥0x28 | 1 | — | inline literal char = `opcode - 8`; success iff `text_char + 8 == opcode`; pos+1, pc+1. |

Reachable opcode histogram over all 147 blobs:
`LIT_SHIFTED 1773, CLASS 223, JMP 175, ANCHOR 174, SET_SLOT 132,
DISPATCH_ALT 118, SPLIT 74, ACCEPT 148 (147 + 1 lookahead subprogram),
LIT_RAW 3, LOOKAHEAD 1`; no 0x06 and no 0x0a..0x27.

## 3. Execution engine semantics

### 3.1 func 135 search loop

1. Coerce argv[0] (steps) and argv[1] (text) to string object pointers
   (func 82/96), argv[2] to int index (func 53).
2. `ncap = steps[0]`; clear capture slot buffer at fixed linear-memory address
   `352` for `8*ncap` bytes (all 0xFF = -1). Backtrack stack lives at fixed base
   `284528`; stack guard threshold `415592` (both hardcoded in this build;
   `(415592-284528)/8 = 16383` entries). Overflow calls func 139 (host action 58,
   `X_FULL`).
3. For `pos` from start index through `len(text)` **inclusive**:
   - if `func 91(steps, text, pos)` says try (prefilter below),
   - reset capture slots to -1,
   - `end = func 74(steps, 19, text, pos, 284528)` — match anchored at `pos`,
   - if `end >= 0`: build result and return.
4. Return `T_NULL`.

`func 91` prefilter: returns 1 if `pos==0` or `pos==len`; otherwise folds the
text char for A–Z if `header[1]`; if char >127 returns `header[18] != 0`; else
tests the header bitmap bit. (pos 0 is always tried, so anchored patterns work
even with an empty bitmap.)

### 3.2 func 74 matcher

- Loop at current `(pc,pos)`; computes text char (or -1 at/after end; case
  folds A–Z if `steps[1]!=0` for all comparisons/class tests/dispatch).
- Each instruction sets a success flag. On success continue loop; on failure
  pop backtrack stack entries until an alternative entry is found:
  - alternative entry `(pc>=0, pos)`: resume at that pc and pos;
  - capture-save entry `(-1-slot, old)`: restore `slots[slot]=old` and keep
    popping.
  - If stack reaches the invocation's base pointer: return -1.
- `0x08` returns current `pos` immediately.
- `0x07` lookahead calls func 74 recursively with the same backtrack stack
  pointer and capture slots (capture effects of a positive lookahead persist;
  callee returns on accept without popping its own stack entries, caller's
  stack pointer is unchanged). This matches the WAT exactly.
- `0x09` dispatch consumes nothing; the normal literal instruction after
  pc+3 (or in the alt branch) consumes the character.
- Greedy ordering comes from `0x02` always trying t1 first and only using the
  pushed t2 on backtrack. `0x05` anchors are absolute string start/end only
  (patterns needing line starts are written with a leading literal `\n` and
  callers prepend `"\n"`).

### 3.3 Result construction (func 135 after match)

- `full = func 128(text, matchStart, matchEnd)` (substring alloc).
- `array = func 106(ncap+1)`; push full match; then for each group g=0..ncap-1:
  if `slots[2g+1] < 0` push `undefined` (`T_UNDEFINED`), else push
  `func 128(text, slots[2g], slots[2g+1])`.
- Store property key = interned string id 11 (`"index"`, confirmed by reading
  the property table in the dynamic harness) with value = match start position
  (raw IEEE-754 double).
- Return array tagged `T_OBJECT` (`0xfffb<<48 | ptr`) when `argc>=4`, else
  `true`.

The 4-argument `exec()` and 3-argument `test()` wrappers in
[UmberDecompiler](https://github.com/66hh/UmberDecompiler/tree/b3d906a2) output (type-7 prototype; `test()` applies `!!`) are consistent
with this.


## Decoded patterns

| line | slice | global | decoded pattern |
|---|---|---|---|
| 754 | 03 | false | `^..02` |
| 755 | 03 | false | `^..12........06` |
| 760 | 03 | false | `(?:BuildVersion<.key><string>&#124;BuildVersion<.key>\s*\s<string>)[0-9A-Z_a-z][0-9A-Z_a-z]*` |
| 801 | 03 | true | `_` |
| 804 | 03 | false | `rg=[a-z][a-z]` |
| 805 | 03 | false | `_[A-Z][A-Z]$` |
| 807 | 03 | false | `rg=[a-z][a-z]` |
| 819 | 03 | false | `(?:^/Applications/&#124;^(?:/Users/[^\/]&#124;/Users/[^\/][^\/][^\/]*)/Applications/)` |
| 953 | 03 | false | `(?::\d$&#124;:\d\d*\d$)` |
| 953 | 03 | true | `(?:^\[&#124;\]$)` |
| 957 | 03 | false | `^(?:(?:localhost$&#124;127.)&#124;::1$)` |
| 960 | 03 | false | `(?::&#124;^[0-9\.][0-9\.]*$)` |
| 963 | 03 | false | `^f[cde]` |
| 1082 | 04 | false | `ven_[0-9A-Z_a-z][0-9A-Z_a-z][0-9A-Z_a-z][0-9A-Z_a-z]&dev_[0-9A-Z_a-z][0-9A-Z_a-z][0-9A-Z_a-z][0-9A-Z_a-z]` |
| 1122 | 04 | false | `(?:(?:(?:(?:^\d&#124;^\d\d\d*).\d&#124;(?:^\d&#124;^\d\d\d*).\d\d\d*).\d&#124;(?:(?:^\d&#124;^\d\d\d*).\d&#124;(?:^\d&#124;^\d\d\d*).\d\d\d*).\d\d\d*).\d&#124;(?:(?:(?:^\d&#124;^\d\d\d*).\d&#124;(?:^\d&#124;^\d\d\d*).\d\d\d*).\d&#124;(?:(?:…` |
| 1202 | 04 | false | `^[0_ ][0_ ]*(?:(?:.)?(?:.)?$&#124;(?:.)?(?:.&#124;..)$)` |
| 1252 | 05 | false | `VendorID:'[^']*` |
| 1254 | 05 | false | `Firmware:.*` |
| 1307 | 05 | false | `^\{` |
| 1309 | 05 | false | `^S-1-(?:5-21&#124;12-1)-` |
| 1345 | 05 | false | `^Source OS` |
| 1401 | 05 | false | `(?:^0&#124;^000*)` |
| 1401 | 05 | false | `(?::0&#124;:000*)` |
| 1712 | 06 | true | `(?:\s&#124;\s\s*\s)` |
| 1745 | 06 | true | `:` |
| 1864 | 07 | false | `(?:^[-\/]&#124;^[-\/][-\/]*[-\/])` |
| 1956 | 07 | true | `[^a-z0-9]` |
| 1976 | 07 | true | `[\xae!]` |
| 1976 | 07 | true | `(?:\s&#124;\s\s*\s)` |
| 1977 | 07 | false | `(?:^[A-Za-z0-9 \._\(\)\+,:\/#-]&#124;^[A-Za-z0-9 \._\(\)\+,:\/#-][A-Za-z0-9 \._\(\)\+,:\/#-]*[A-Za-z0-9 \._\(\)\+,:\/#-])$` |
| 2028 | 07 | false | `(?:^GMT$&#124;^Etc.GMT$)` |
| 2105 | 08 | false | `/dev/(?:[^ ]&#124;[^ ][^ ][^ ]*) / ` |
| 2157 | 08 | false | `^0200` |
| 2185 | 08 | false | `(?:^0x&#124;^0x00*)` |
| 2191 | 08 | false | `(?:^\d&#124;^\d\d*\d)` |
| 2193 | 08 | true | `_` |
| 2196 | 08 | false | `_[A-Z][A-Z]$` |
| 2205 | 08 | false | `(?:(?:Uid:\d&#124;Uid:\s*\s\d)&#124;(?:Uid:\d&#124;Uid:\s*\s\d)\d*\d)` |
| 2207 | 08 | false | `^[0-9\.][0-9\.]*` |
| 2209 | 08 | false | `(?:MemTotal:(?:\d&#124;\d\d\d*)&#124;MemTotal: * (?:\d&#124;\d\d\d*))` |
| 2211 | 08 | false | `(?:(?:PPid:\d&#124;PPid:\s*\s\d)&#124;(?:PPid:\d&#124;PPid:\s*\s\d)\d*\d)` |
| 2213 | 08 | false | `TracerPid:\s*(?:\d&#124;\d\d\d*)` |
| 2271 | 08 | false | `(?:-DP&#124;-(?:(?:HDMI&#124;DVI)&#124;VGA))` |
| 2277 | 08 | false | `-` |
| 2284 | 08 | false | `GPU-[0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0-9a-f-][0…` |
| 2300 | 08 | false | `REMOTE=\d` |
| 2308 | 08 | false | `(?:microcode: 0x(?:[0-9a-f]&#124;[0-9a-f][0-9a-f][0-9a-f]*)&#124;microcode\s*\s: 0x(?:[0-9a-f]&#124;[0-9a-f][0-9a-f][0-9a-f]*))` |
| 2314 | 08 | false | `(?:(?:VERSION_ID=&#124;VERSION_ID=")[^"\n]&#124;(?:VERSION_ID=&#124;VERSION_ID=")[^"\n][^"\n][^"\n]*)` |
| 2316 | 08 | false | `(?:ID=&#124;ID=")(?:[^"\n]&#124;[^"\n][^"\n][^"\n]*)` |
| 2332 | 08 | false | `(?:\[[a-z]\]&#124;\[[a-z][a-z]*[a-z]\])` |
| 2339 | 08 | false | `(?:^$&#124;^[ !#-\[\]-~]*[ !#-\[\]-~]$)` |
| 2407 | 09 | false | `(?:^0&#124;^000*)(?=.)` |
| 2410 | 09 | true | `(?:(?:\s$&#124;^(?:\s&#124;\s\s*\s))&#124;\s\s\s*$)` |
| 2442 | 09 | false | `^[A-Z0-9_](?:(?:[A-Z0-9_]&#124;[A-Z0-9_][A-Z0-9_])&#124;[A-Z0-9_][A-Z0-9_][A-Z0-9_])$` |
| 2445 | 09 | false | `(?:o.e.m&#124;(?:(?:(?:(?:default&#124;serial)&#124;none)&#124;(?:unknown&#124;not ))&#124;n/a))` |
| 2459 | 09 | false | `^administrator$` |
| 2459 | 09 | false | `^admin$` |
| 2459 | 09 | false | `(?:^user$&#124;^user\d*\d$)` |
| 2459 | 09 | false | `^root$` |
| 2459 | 09 | false | `^ubuntu$` |
| 2459 | 09 | false | `^ec2-user$` |
| 2459 | 09 | false | `^vagrant$` |
| 2459 | 09 | false | `(?:^runner$&#124;^runneradmin$)` |
| 2459 | 09 | false | `^wdagutilityaccount$` |
| 2459 | 09 | false | `^container(?:user&#124;administrator)$` |
| 2460 | 09 | false | `^desktop-[a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9]$` |
| 2460 | 09 | false | `^laptop-[a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9]$` |
| 2460 | 09 | false | `^win-[a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9]$` |
| 2460 | 09 | false | `(?:(?:^ec2amaz-&#124;(?:(?:(?:^ip-\d&#124;^ip-\d\d\d*)-\d&#124;(?:^ip-\d&#124;^ip-\d\d\d*)-\d\d\d*)-\d&#124;(?:(?:^ip-\d&#124;^ip-\d\d\d*)-\d&#124;(?:^ip-\d&#124;^ip-\d\d\d*)-\d\d\d*)-\d\d\d*)-\d)&#124;(?:(?:(?:^ip-\d&#124;^ip-\d\d\d*)-\d&#…` |
| 2460 | 09 | false | `(?:^instance-\d&#124;(?:.c.[^\.]&#124;.c.[^\.][^\.]*[^\.]).internal$)` |
| 2460 | 09 | false | `.internal.cloudapp.net$` |
| 2460 | 09 | false | `^[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]$` |
| 2460 | 09 | false | `^localhost` |
| 2460 | 09 | false | `(?:(?:(?:(?:(?:^macbook&#124;^imac)&#124;^mac)&#124;(?:(?:(?:(?:(?:(?:^macbook&#124;^imac)&#124;^mac)&#124;(?:(?:^macbook&#124;^imac)&#124;^mac)-)pro&#124;(?:(?:(?:^macbook&#124;^imac)&#124;^mac)&#124;(?:(?:^macbook&#124;^imac)&#124;^mac)-)…` |
| 2461 | 09 | false | `^.[2367abef]` |
| 2462 | 09 | false | `^00(?:(?:(?:0569&#124;0c29)&#124;1c14)&#124;5056)` |
| 2462 | 09 | false | `^080027` |
| 2462 | 09 | false | `^525400` |
| 2462 | 09 | false | `^00155d` |
| 2462 | 09 | false | `^00163e` |
| 2462 | 09 | false | `^001c42` |
| 2462 | 09 | false | `^0242` |
| 2462 | 09 | false | `^4201` |
| 2462 | 09 | false | `(?:^(?:(?:000d3a&#124;002248)&#124;6045bd)&#124;^7c1e52)` |
| 2463 | 09 | false | `(?:(?:(?:(?:(?:(?:(?:(?:(?:^utun&#124;^tun)&#124;^tap)&#124;^wg)&#124;^ppp)&#124;^ipsec)&#124;^tailscale)&#124;^nordlynx)&#124;vpn)&#124;wireguard)` |
| 2463 | 09 | false | `(?:(?:(?:(?:(?:(?:^bridge&#124;^br-)&#124;^virbr)&#124;^docker)&#124;^veth)&#124;^vmnet)&#124;^vboxnet)` |
| 2463 | 09 | false | `^wl` |
| 2463 | 09 | false | `(?:^ww&#124;^pdp_ip)` |
| 2463 | 09 | false | `(?:^en\d$&#124;^en\d\d*\d$)` |
| 2463 | 09 | false | `(?:^en&#124;^eth)` |
| 2464 | 09 | false | `^10.` |
| 2464 | 09 | false | `(?:^172.(?:2\d&#124;3[01]).&#124;^172.1[6-9].)` |
| 2464 | 09 | false | `^192.168.` |
| 2464 | 09 | false | `(?:(?:(?:^100.6[4-9]&#124;^100.[7-9]\d)&#124;^100.1[01]\d)&#124;^100.12[0-7]).` |
| 2464 | 09 | false | `^169.254.` |
| 2464 | 09 | false | `^` |
| 2465 | 09 | false | `(?:(?:(?:(?:^169.254.169.123&#124;^169.254.169.25[013])&#124;^fd00:ec2:)&#124;amazon)&#124;aws.com)` |
| 2465 | 09 | false | `(?:(?:^168.63.129.16&#124;.core.windows.net)&#124;azure)` |
| 2465 | 09 | false | `(?:(?:^169.254.169.254&#124;metadata.google)&#124;googlecloud)` |
| 2465 | 09 | false | `(?:aliyun&#124;^100.100.2.13[68])` |
| 2465 | 09 | false | `(?:tencentyun&#124;^183.60.8[23].)` |
| 2469 | 09 | false | `(?:^(?:10.0.2.3$&#124;10.211.55.1$)&#124;^192.168.(?:64&#124;122).1$)` |
| 2470 | 09 | false | `^100.100.100.100$` |
| 2471 | 09 | false | `^198.1[89].` |
| 2472 | 09 | false | `(?:^2001:4860:4860:&#124;^8.8.(?:8.8&#124;4.4)$)` |
| 2473 | 09 | false | `(?:^2606:4700:4700:&#124;^1.[01].[01].[1-3]$)` |
| 2474 | 09 | false | `(?:^::1$&#124;^127.)` |
| 2475 | 09 | false | `(?:(?:(?:^10.&#124;^192.168.)&#124;(?:(?:^172.1[6-9]&#124;^172.2\d)&#124;^172.3[01]).)&#124;^f[cde])` |
| 2477 | 09 | false | `^$` |
| 2477 | 09 | false | `(?:^(?:(?:(?:explorer&#124;gnome-shell)&#124;plasmashell)&#124;xfce4-panel)&#124;^cinnamon)$` |
| 2477 | 09 | false | `(?:(?:(?:(?:(?:(?:^launchd&#124;^systemd)&#124;^svchost)&#124;^sihost)&#124;^update)&#124;^claude)&#124;^runtimebroker)$` |
| 2477 | 09 | false | `(?:(?:(?:(?:(?:(?:^cmd&#124;^powershell)&#124;^pwsh)&#124;^windowsterminal)&#124;^conhost)&#124;^tmux)&#124;(?:^&#124;(?:(?:(?:^ba&#124;^z)&#124;^fi)&#124;^da))sh)$` |
| 2477 | 09 | false | `(?:(?:(?:(?:(?:(?:(?:(?:(?:(?:^python&#124;^pythonw)$&#124;^py$)&#124;^node$)&#124;^bun$)&#124;^deno$)&#124;(?:^java&#124;^javaw)$)&#124;^[wc]script$)&#124;^ruby$)&#124;^perl$)&#124;^xvfb-run$)` |
| 2477 | 09 | false | `(?:(?:(?:(?:(?:(?:(?:(?:^services$&#124;^taskeng$)&#124;^taskhostw$)&#124;^cron$)&#124;^supervisord$)&#124;^tini$)&#124;^dumb-init$)&#124;^docker-init$)&#124;^sshd$)` |
| 2478 | 09 | false | `^no-sandbox$` |
| 2478 | 09 | false | `^disable-gpu$` |
| 2478 | 09 | false | `^user-data-dir` |
| 2478 | 09 | false | `^proxy-server` |
| 2478 | 09 | false | `^use-mock-keychain$` |
| 2478 | 09 | false | `^password-store=basic$` |
| 2478 | 09 | false | `^headless` |
| 2478 | 09 | false | `^enable-automation$` |
| 2479 | 09 | false | `^ci$` |
| 2479 | 09 | false | `^ssh_(?:connection&#124;tty)$` |
| 2479 | 09 | false | `^(?:node_extra_ca_certs&#124;ssl_cert_file)$` |
| 2479 | 09 | false | `(?:^all_proxy$&#124;^https_proxy$)` |
| 2479 | 09 | false | `^ld_preload$` |
| 2479 | 09 | false | `^dyld_insert_libraries$` |
| 2479 | 09 | false | `^node_options$` |
| 2479 | 09 | false | `^claude_user_data_dir$` |
| 2479 | 09 | false | `^container$` |
| 2479 | 09 | false | `^wsl_distro_name$` |
| 2490 | 09 | true | `(?:(?:^-&#124;.exe$)&#124;(?:[0-9\.]&#124;[0-9\.][0-9\.][0-9\.]*)$)` |
| 2524 | 09 | false | `^nameserver(?:\s[0-9a-f\.:]&#124;\s\s*\s[0-9a-f\.:])[0-9a-f\.:]*` |
| 2670 | 10 | false | `(?:(?:(?:(?:(?:(?:^00005e&#124;(?:^00000c07ac&#124;^00000c9ff))&#124;^00090f09)&#124;^525[45])&#124;^001c420000)&#124;^4201)&#124;^(?:123456789abc&#124;[ef]effffffffff))` |
| 2811 | 10 | false | `^time.windows.com` |
| 2812 | 10 | false | `(?:^time.nist.gov&#124;^time[^ ]*[^ ].nist.gov)` |
| 2813 | 10 | false | `pool.ntp.org` |
| 2815 | 10 | false | `^testsigning` |
| 2815 | 10 | false | `(?:^debug&#124;^bootdebug)` |
| 2815 | 10 | false | `^(?:disable_integrity&#124;nointegrity)` |
| 2815 | 10 | false | `^safeboot` |
| 2815 | 10 | false | `^hypervisorlaunchtype=auto` |
| 2815 | 10 | false | `^minint` |
| 2815 | 10 | false | `^redirect` |
| 2815 | 10 | false | `^flightsigning` |
| 2815 | 10 | false | `^disableelam` |
