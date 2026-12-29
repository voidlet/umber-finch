#!/usr/bin/env python3
"""Clean-room inner-VM disassembler for umber-finch.

Re-implemented from scratch; used the upstream UmberDecompiler scripts as
documentation for the bytecode encoding only.  This module decodes the inner
VM bytecode stored in the unpacked linear memory (masked byte stream).

Encoding summary (documented from the reference):
  * Each byte at absolute linear-memory address p is stored masked:
        plain(p) = mem[p] ^ (((p ^ 0xE3EAD169) * 0xBEADC899) >> 24 & 0xFF)
  * Instructions are variable length: 1 opcode byte plus nb operand bytes.
  * Operand bytes are likewise masked; each opcode applies its own XOR salt
    (and endianness) to recover the operand value.
  * Operand kinds: stack/consts, locals/globals, arithmetic/compare, string
    pool references, property access, closures/env, calls, jumps, returns.

CLI:
  clean_vm_disasm.py --mem mem.bin --meta funcs_meta.json --strings const_strings.json [--func N]

When --func is omitted, prints all functions from --meta (requires all three
files produced by clean_extract.py).
"""
import argparse
import json
import struct
import sys

MASK_CONST_A = 0xE3EAD169
MASK_CONST_MUL = 0xBEADC899

INVALID_OPCODES = {5, 13, 18, 24, 34, 35, 40, 43, 46, 47, 53, 67, 74, 82, 86, 88, 92}


def mask_byte(p: int) -> int:
    """Keystream byte for absolute linear-memory address p."""
    v = ((p ^ MASK_CONST_A) & 0xFFFFFFFF) * MASK_CONST_MUL & 0xFFFFFFFF
    return (v >> 24) & 0xFF


def u16le(b):
    return b[0] | (b[1] << 8)


def u16be(b):
    return (b[0] << 8) | b[1]


def s16(v):
    return v - 0x10000 if v >= 0x8000 else v


# ---------------------------------------------------------------------------
# Opcode table.  Each entry: opcode -> (mnemonic, operand_count, kind, fmt)
# kind is one of: next, jmp, jcc, call, ret, throw, trap
# fmt(operand_bytes) -> argument text (for non-special opcodes).
# ---------------------------------------------------------------------------

def _build_specs():
    specs = {}

    def add(opcodes, nb, mnem, kind="next", fmt=None):
        if isinstance(opcodes, int):
            opcodes = [opcodes]
        for op in opcodes:
            specs[op] = (mnem, nb, kind, fmt)

    add(sorted(INVALID_OPCODES), 0, "INVALID", "trap")

    # constants / stack pushes
    add(41, 0, "PUSH_UNDEF", "next", lambda b: "UNDEF")
    add([31, 38], 0, "PUSH_NULL", "next", lambda b: "NULL")
    add([14, 66], 0, "PUSH_FALSE", "next", lambda b: "FALSE")
    add(44, 0, "PUSH_TRUE", "next", lambda b: "TRUE")
    add(57, 2, "PUSH_I16", "next", lambda b: str(s16(u16be(b) ^ 5031)))
    add(84, 2, "PUSH_I16", "next", lambda b: str(s16(u16be(b) ^ 57732)))
    add(59, 8, "PUSH_F64", "next", None)  # special-cased

    # locals / globals / env
    add(54, 1, "GET_LOCAL", "next", lambda b: f"slot[{b[0] ^ 142}]")
    add(85, 1, "SET_LOCAL", "next", lambda b: f"slot[{b[0] ^ 114}]")
    add(11, 2, "GET_GLOBAL", "next", lambda b: f"g[{u16le(b) ^ 59691}]")
    add(93, 2, "SET_GLOBAL", "next", lambda b: f"g[{u16le(b) ^ 16548}]")

    # stack manipulation
    add(6, 0, "POP")
    add(64, 0, "DUP")
    add([39, 73], 0, "DUP2")
    add([42, 81], 0, "SWAP")

    # arithmetic / bitwise
    add(51, 0, "ADD")
    add(52, 0, "SUB")
    add([23, 70], 0, "MUL")
    add(61, 0, "DIV")
    add(32, 0, "MOD")
    add(0, 0, "BAND")
    add(80, 0, "BOR")
    add(65, 0, "BXOR")
    add(7, 0, "SHR")
    add(55, 0, "USHR")
    add(30, 0, "NEG")
    add(21, 0, "TO_NUM")

    # comparison / logic / conversions
    add(3, 0, "GT")
    add(76, 0, "LT")
    add(27, 0, "LE")
    add([56, 77], 0, "GE")
    add(16, 0, "EQ")
    add(49, 0, "NOT")
    add(89, 0, "IN")
    add(1, 0, "TO_ARRAY")
    add(9, 0, "TYPEOF")
    add(72, 0, "TO_STR")

    # strings / properties / indexing
    add([10, 12], 2, "PUSH_STR", "next", None)      # special
    add(60, 2, "GET_PROP", "next", None)             # special
    add(62, 2, "SET_PROP", "next", None)             # special
    add(2, 0, "INDEX_GET")
    add(4, 0, "INDEX_SET", "call")
    add(33, 0, "ARRAY_PUSH")
    add(50, 0, "ARRAY_SPREAD_PUSH", "call")
    add(15, 0, "SPREAD_OBJ", "call")

    # objects / closures / calls
    add(36, 1, "NEW_ARRAY_EMPTY", "next", lambda b: f"cap={b[0] ^ 118}")
    add(20, 1, "BUILD_ARRAY", "next", lambda b: f"n={b[0] ^ 215}")
    add(78, 1, "BUILD_ARRAY", "next", lambda b: f"n={b[0] ^ 127}")
    add(17, 1, "PUSH_FUNC", "next", lambda b: f"f{b[0] ^ 215}")
    add(69, 3, "MAKE_CLOSURE", "next", None)         # special
    add(22, 3, "ENV_ALLOC_22", "next",
        lambda b: f"{b[0] ^ 213}, {b[1] ^ 213}, {b[2] ^ 213}")
    add(91, 3, "ENV_ALLOC_91", "next",
        lambda b: f"{b[0] ^ 65}, {b[1] ^ 65}, {b[2] ^ 65}")
    add(37, 3, "UPVALUE_SET", "next",
        lambda b: f"{b[0] ^ 141}, {b[1] ^ 141}, {b[2] ^ 141}")
    add(48, 3, "UPVALUE_GET", "next",
        lambda b: f"{b[0] ^ 126}, {b[1] ^ 126}, {b[2] ^ 126}")
    add(8, 1, "CALL", "call", lambda b: f"argc={b[0] ^ 118}")
    add(25, 1, "CALL", "call", lambda b: f"argc={b[0] ^ 48}")
    add(28, 1, "NEW", "call", lambda b: f"argc={b[0] ^ 218}")
    add(87, 1, "NEW", "call", lambda b: f"argc={b[0] ^ 243}")
    add(45, 2, "CALL_BUILTIN", "call",
        lambda b: f"tab[{b[0] ^ 183}], argc={b[1] ^ 183}")
    add(90, 3, "CALL_METHOD", "call", None)          # special
    add(58, 0, "SET_INDEX_KEY")

    # control flow
    add(29, 2, "JMP", "jmp", None)                   # special
    add(19, 2, "JMP_IF_NOT_UNDEF", "jcc", None)      # special
    add(63, 2, "JMP_IF_TRUE", "jcc", None)           # special
    add(71, 2, "JMP_IF_FALSE", "jcc", None)          # special
    add(68, 2, "JMP_IF_NULLISH", "jcc", None)        # special
    add(79, 2, "SET_TRY", "try", None)               # special
    add(26, 4, "FOR_ITER", "jcc", None)              # special
    add([75, 83], 0, "RETURN", "ret")
    add(94, 0, "THROW", "throw")

    return specs


SPECS = _build_specs()


def decode_instruction(mem, pc: int, const_strings=None):
    """Decode one instruction at absolute linear-memory address pc.

    Returns a dict with keys: pc, op, mnem, nb, size, kind, b, text, and
    optionally target/strIdx/f64/targetFunc/rawOff etc.
    """
    op = mem[pc] ^ mask_byte(pc)
    spec = SPECS.get(op)
    if spec is None:
        return {
            "pc": pc, "op": op, "mnem": "INVALID_OR_DATA", "nb": 0, "size": 1,
            "kind": "trap", "b": [], "text": f"INVALID_{op}",
        }
    mnem, nb, kind, fmt = spec
    b = [mem[pc + 1 + k] ^ mask_byte(pc + 1 + k) for k in range(nb)]
    pc_base = pc + 1
    fall = pc + 1 + nb
    info = {
        "pc": pc, "op": op, "mnem": mnem, "nb": nb, "size": 1 + nb,
        "kind": kind, "b": b,
    }

    def str_at(idx):
        if const_strings is not None and 0 <= idx < len(const_strings):
            return const_strings[idx]
        return None

    if op == 10:
        idx = u16le(b) ^ 10614
        s = str_at(idx)
        info["strIdx"] = idx
        info["text"] = f"PUSH_STR str#{idx} {json.dumps(s) if s is not None else ''}"
    elif op == 12:
        idx = u16be(b) ^ 44729
        s = str_at(idx)
        info["strIdx"] = idx
        info["text"] = f"PUSH_STR str#{idx} {json.dumps(s) if s is not None else ''}"
    elif op == 60:
        idx = u16le(b) ^ 43261
        s = str_at(idx)
        info["strIdx"] = idx
        info["text"] = f"GET_PROP {json.dumps(s) if s is not None else idx} (str#{idx})"
    elif op == 62:
        idx = u16be(b) ^ 58296
        s = str_at(idx)
        info["strIdx"] = idx
        info["text"] = f"SET_PROP {json.dumps(s) if s is not None else idx} (str#{idx})"
    elif op == 59:
        raw = bytes(v ^ 213 for v in b)
        val = struct.unpack("<d", raw)[0]
        info["f64"] = val
        info["text"] = f"PUSH_F64 {val!r} (raw={raw.hex()})"
    elif op == 69:
        fidx = u16le(b[:2]) ^ 26
        slot = b[2] ^ 26
        info["targetFunc"] = fidx
        info["text"] = f"MAKE_CLOSURE f{fidx} (envSlot={slot})"
    elif op == 90:
        idx = u16be(b[:2]) ^ 19551
        s = str_at(idx)
        argc = b[2] ^ 95
        info["strIdx"] = idx
        info["text"] = f"CALL_METHOD {json.dumps(s) if s is not None else idx} (argc={argc}, str#{idx})"
    elif op == 29:
        off = s16(u16le(b) ^ 43295)
        tgt = pc_base + off
        info["target"] = tgt
        info["rawOff"] = off
        info["text"] = f"JMP -> {tgt:#x} (off={off})"
    elif op == 19:
        off = s16(u16le(b) ^ 57666)
        tgt = pc_base + off
        info["target"] = tgt
        info["rawOff"] = off
        info["fall"] = fall
        info["text"] = f"JMP_IF_NOT_UNDEF -> {tgt:#x}"
    elif op == 63:
        off = s16(u16le(b) ^ 53731)
        tgt = pc_base + off
        info["target"] = tgt
        info["rawOff"] = off
        info["fall"] = fall
        info["text"] = f"JMP_IF_TRUE -> {tgt:#x}"
    elif op == 71:
        off = s16(u16be(b) ^ 31514)
        tgt = pc_base + off
        info["target"] = tgt
        info["rawOff"] = off
        info["fall"] = fall
        info["text"] = f"JMP_IF_FALSE -> {tgt:#x}"
    elif op == 68:
        raw_u = u16be(b) ^ 24154
        tgt_u = pc_base + raw_u
        tgt_s = pc_base + s16(raw_u)
        info["target"] = tgt_s
        info["targetUnsigned"] = tgt_u
        info["rawOff"] = raw_u
        info["fall"] = fall
        info["text"] = f"JMP_IF_NULLISH -> {tgt_u:#x} (u={raw_u})"
    elif op == 79:
        raw_u = u16be(b) ^ 51561
        tgt = pc_base + raw_u if raw_u != 0 else 0
        info["target"] = tgt
        info["rawOff"] = raw_u
        info["text"] = f"SET_TRY handler={tgt:#x} (raw={raw_u})"
    elif op == 26:
        s0, s1 = b[0] ^ 14, b[1] ^ 14
        raw_j = u16be(b[2:4]) ^ 9230
        tgt_s = pc_base + 2 + s16(raw_j)
        tgt_u = pc_base + 2 + raw_j
        info["target"] = tgt_s
        info["targetUnsigned"] = tgt_u
        info["rawOff"] = raw_j
        info["fall"] = fall
        info["text"] = f"FOR_ITER slot[{s0}], idxSlot[{s1}] -> {tgt_s:#x} (rawj={raw_j})"
    else:
        arg = fmt(b) if fmt is not None else ""
        info["text"] = (mnem + (" " + arg if arg else "")).strip()
    return info


def _relabel(ins, target_index):
    """Return display text with branch target replaced by a label index."""
    mn = ins["mnem"]
    if mn == "JMP":
        return f"JMP -> L{target_index:04d}"
    if mn == "FOR_ITER":
        prefix = ins["text"].split("->")[0].strip()
        return f"{prefix} -> L{target_index:04d}"
    return f"{mn} -> L{target_index:04d}"


def disassemble_function(mem, meta_entry, strings):
    """Decode one function from funcs_meta entry; return (lines, stats)."""
    fi = meta_entry["f"]
    code_start = meta_entry["codeStart"]
    end = meta_entry["end"]
    hdr = meta_entry["hdr"]
    instrs = []
    targets = set()
    targets_u = set()
    invalid = 0
    max_str = 0
    pc = code_start
    while pc < end:
        ins = decode_instruction(mem, pc, strings)
        instrs.append(ins)
        if ins["kind"] in ("jmp", "jcc") and isinstance(ins.get("target"), int):
            targets.add(ins["target"])
        if ins["kind"] == "jcc" and isinstance(ins.get("targetUnsigned"), int):
            targets_u.add(ins["targetUnsigned"])
        if ins.get("strIdx") is not None and ins["strIdx"] > max_str:
            max_str = ins["strIdx"]
        if ins["mnem"] == "INVALID_OR_DATA":
            invalid += 1
        pc += ins["size"]
    misaligned = pc != end

    pc_to_idx = {ins["pc"]: k for k, ins in enumerate(instrs)}
    lines = [
        f"function f{fi}  ; code @0x{code_start:x}, {end - code_start} bytes, "
        f"{len(instrs)} instrs, header(numParams={hdr[0]}, numSlots={hdr[1]}, "
        f"reserve={hdr[2]}, flags={hdr[3]})"
    ]
    for k, ins in enumerate(instrs):
        lbl = f"L{k:04d}" if ins["pc"] in targets else ""
        txt = ins["text"]
        if ins["kind"] in ("jmp", "jcc") and ins.get("target") in pc_to_idx:
            txt = _relabel(ins, pc_to_idx[ins["target"]])
        if lbl:
            lines.append(f"{lbl:<7} {txt}")
        else:
            lines.append(f"        {txt}")
    lines.append("")
    stats = {
        "nInstrs": len(instrs),
        "invalid": invalid,
        "misaligned": misaligned,
        "endPc": pc,
        "maxStrIdx": max_str,
        "nTargets": len(targets),
        "unsignedOnlyTargets": sorted(t for t in targets_u if t not in targets),
    }
    return lines, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mem", required=True, help="mem.bin (unpacked linear memory)")
    ap.add_argument("--meta", required=True, help="funcs_meta.json from clean_extract.py")
    ap.add_argument("--strings", required=True, help="const_strings.json from clean_extract.py")
    ap.add_argument("--func", type=int, action="append", help="function index (repeatable); default all")
    args = ap.parse_args()

    mem = open(args.mem, "rb").read()
    meta = json.load(open(args.meta, "r", encoding="utf-8"))
    strings = json.load(open(args.strings, "r", encoding="utf-8"))
    if args.func is None:
        wanted = meta
    else:
        idx = {m["f"]: m for m in meta}
        wanted = [idx[f] for f in args.func if f in idx]
        missing = [f for f in args.func if f not in idx]
        if missing:
            sys.exit(f"function(s) not in meta: {missing}")
    for entry in wanted:
        lines, stats = disassemble_function(mem, entry, strings)
        sys.stdout.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
