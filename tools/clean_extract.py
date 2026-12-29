#!/usr/bin/env python3
"""Clean-room static string-pool / function-boundary extractor.

Reads only the unpacked linear memory (mem.bin; never executes wasm or inner
bytecode).  Re-implemented from scratch for umber-finch using the
UmberDecompiler pipeline scripts as documentation of the memory layout:

  * pointer table at linear-memory offset 157008 (u32le entries):
      entries 0 .. 1397                    -> 1398 string byte ranges
      entries 1398 .. 1398+680             -> 680 function code ranges
  * each byte is masked by the position-dependent keystream
    (see clean_vm_disasm.mask_byte); string data uses 0xFF as an escape
    prefix followed by a little-endian u16 character code.
  * each function range starts with a 4-byte decoded header
    [numParams, numSlots, reserve, flags]; code follows immediately.

Outputs in --out:
  const_strings.json  (list of 1398 strings)
  const_strings.txt   (human-readable index + JSON-escaped string)
  funcs_meta.json     (per-function ranges + headers)
  all_functions.asm   (linear disassembly, 680 functions)
  extraction_summary.json
"""
import argparse
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clean_vm_disasm import decode_instruction, disassemble_function, mask_byte  # noqa: E402

DEFAULT_PTR_TABLE = 157008
DEFAULT_STRING_COUNT = 1398
DEFAULT_FUNC_COUNT = 680


def decode_string(mem, start, end):
    p = start
    chars = []
    while p < end:
        if p >= len(mem):
            raise ValueError(f"string range {start:#x}..{end:#x} exceeds memory")
        b = mem[p] ^ mask_byte(p)
        p += 1
        if b == 255:
            if p + 1 >= len(mem):
                raise ValueError(f"truncated 0xFF escape in string at {start:#x}")
            c0 = mem[p] ^ mask_byte(p)
            c1 = mem[p + 1] ^ mask_byte(p + 1)
            p += 2
            chars.append((c0 | (c1 << 8)) & 0xFFFF)
        else:
            chars.append(b)
    return "".join(chr(c) for c in chars)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mem", required=True, help="mem.bin from clean_unpack / sandbox run")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--ptr-table", type=int, default=DEFAULT_PTR_TABLE)
    ap.add_argument("--string-count", type=int, default=DEFAULT_STRING_COUNT)
    ap.add_argument("--func-count", type=int, default=DEFAULT_FUNC_COUNT)
    args = ap.parse_args()

    mem = open(args.mem, "rb").read()
    os.makedirs(args.out, exist_ok=True)

    def u32(off):
        return struct.unpack_from("<I", mem, off)[0]

    ptrs = [u32(args.ptr_table + i * 4)
            for i in range(args.string_count + args.func_count + 1)]

    strings = []
    string_decode_errors = []
    for idx in range(args.string_count):
        start, end = ptrs[idx], ptrs[idx + 1]
        if start > end or end > len(mem):
            string_decode_errors.append({"index": idx, "start": start, "end": end})
            strings.append("")
            continue
        try:
            strings.append(decode_string(mem, start, end))
        except Exception as e:
            string_decode_errors.append({"index": idx, "error": str(e)})
            strings.append("")

    with open(os.path.join(args.out, "const_strings.json"), "w", encoding="utf-8") as f:
        json.dump(strings, f, ensure_ascii=True, indent=1)
        f.write("\n")
    with open(os.path.join(args.out, "const_strings.txt"), "w", encoding="utf-8", newline="\n") as f:
        for i, s in enumerate(strings):
            f.write(f"{i:4d} {json.dumps(s)}\n")

    funcs_meta = []
    asm_lines = []
    total_instrs = 0
    misaligned = []
    invalid_count = 0
    max_str_idx = 0
    unsigned_only_targets = []
    function_errors = []

    for fi in range(args.func_count):
        start = ptrs[args.string_count + fi]
        end = ptrs[args.string_count + fi + 1]
        if start < 0 or end < start or end > len(mem) or start + 4 > end:
            function_errors.append({"f": fi, "start": start, "end": end})
            continue
        hdr = [mem[start + k] ^ mask_byte(start + k) for k in range(4)]
        code_start = start + 4
        entry = {
            "f": fi, "start": start, "end": end,
            "codeStart": code_start, "hdr": hdr,
        }
        lines, stats = disassemble_function(mem, entry, strings)
        entry["nInstrs"] = stats["nInstrs"]
        funcs_meta.append(entry)
        if stats["misaligned"]:
            misaligned.append((fi, stats["endPc"], end))
        if stats["unsignedOnlyTargets"]:
            unsigned_only_targets.append({"f": fi, "targets": stats["unsignedOnlyTargets"]})
        invalid_count += stats["invalid"]
        total_instrs += stats["nInstrs"]
        if stats["maxStrIdx"] > max_str_idx:
            max_str_idx = stats["maxStrIdx"]
        asm_lines.extend(lines)

    with open(os.path.join(args.out, "funcs_meta.json"), "w", encoding="utf-8") as f:
        json.dump(funcs_meta, f, indent=1)
        f.write("\n")
    with open(os.path.join(args.out, "all_functions.asm"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(asm_lines))

    summary = {
        "memPath": args.mem,
        "memBytes": len(mem),
        "memSha256": hashlib.sha256(mem).hexdigest(),
        "ptrTable": args.ptr_table,
        "stringCount": args.string_count,
        "funcCount": args.func_count,
        "stringsDecoded": len(strings),
        "stringDecodeErrors": string_decode_errors[:10],
        "stringDecodeErrorCount": len(string_decode_errors),
        "totalStringChars": sum(len(s) for s in strings),
        "functionsDecoded": len(funcs_meta),
        "functionErrors": function_errors[:10],
        "totalInstructions": total_instrs,
        "maxStrIdx": max_str_idx,
        "misalignedFunctions": misaligned[:10],
        "misalignedCount": len(misaligned),
        "invalidOpcodes": invalid_count,
        "unsignedOnlyTargetFunctions": len(unsigned_only_targets),
        "unsignedOnlyTargetsSample": unsigned_only_targets[:5],
    }
    with open(os.path.join(args.out, "extraction_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
        f.write("\n")

    print(json.dumps(summary, indent=2))
    if misaligned or invalid_count or string_decode_errors or function_errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
