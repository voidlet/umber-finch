# Reproduce the static analysis

The tools in this repository work with an already-decrypted WebAssembly module and its descriptor, or with an unpacked memory image. The source artifacts are identified by hash in [evidence.md](evidence.md); the initial extraction was documented by [LiteLoaderCC](https://github.com/LiteLoaderCC/claude-risk-control-report/tree/384a163e). Obtain authorized local copies separately. No server request, grant or native addon is needed for this part of the analysis.

## Requirements

- Python 3.10 or later (standard library only).
- For unpacking: Linux with user/network namespaces enabled, Node.js 24 or later, and the usual shell utilities (`realpath`, `unshare`, `timeout`).
- Use an isolated analysis machine. The unpack harness permits only the descriptor's three stub imports; it does not supply a machine-probing interface or invoke the collector entry point.

All paths below are relative to the repository root. Put the module and descriptor in `inputs/20.3155.1/`. The wrapper runs with a time limit in an isolated network namespace, and fails if the required isolation is unavailable. If you already have the unpacked image, place it at `work/20.3155.1/mem.bin` instead and skip the unpack command.

```bash
bash tools/unpack.sh inputs/20.3155.1/program.wasm \
  inputs/20.3155.1/descriptor.json work/20.3155.1/mem.bin

python3 tools/clean_extract.py \
  --mem work/20.3155.1/mem.bin --out work/20.3155.1
```

The resulting memory image should be 2,031,616 bytes; the extractor finds 1,398 strings and 680 functions. Check the hashes:

```bash
sha256sum inputs/20.3155.1/program.wasm work/20.3155.1/mem.bin
```

Expected module and memory digests are listed in [evidence.md](evidence.md).

## Inspect a function or resolve closures

```bash
python3 tools/clean_vm_disasm.py \
  --mem work/20.3155.1/mem.bin \
  --meta work/20.3155.1/funcs_meta.json \
  --strings work/20.3155.1/const_strings.json --func 0

python3 tools/clean_closure_env.py \
  --mem work/20.3155.1/mem.bin \
  --meta work/20.3155.1/funcs_meta.json \
  --strings work/20.3155.1/const_strings.json \
  --out work/20.3155.1/closures
```

The extractor also writes the full disassembly and an extraction summary. Function offsets and headers can be compared with [functions.tsv](functions.tsv), and the instruction encodings with [opcodes.md](opcodes.md).

## Older build

Put the older module and descriptor in `inputs/19.39161.4/`. The unpack process is the same; the pointer table and string count differ.

```bash
bash tools/unpack.sh inputs/19.39161.4/program.wasm \
  inputs/19.39161.4/descriptor.json work/19.39161.4/mem.bin

python3 tools/clean_extract.py \
  --mem work/19.39161.4/mem.bin --out work/19.39161.4 \
  --ptr-table 156048 --string-count 1392 --func-count 680
```

This reproduces the bytecode extraction, not the live device-check protocol, native queries, server decisions or TPM responses.
