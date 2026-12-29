# Artifact fingerprints

The files below are identified for comparison; the binaries, disassembly, descriptor and memory images themselves are not included.

| artifact | size | sha256 |
|---|---:|---|
| 20.3155.1 `umber-finch.bin` | 255,597 | `9f95cf5235891c154b92b2ab55afce0bc15e7ec924621aa1d5cce6fa2f3a3a08` |
| 20.3155.1 `program.wasm` | 61,712 | `1efe5bdff8112c22eb6af7cbac356b2c5585b07c06afbed8757a876b9c7ae896` |
| 20.3155.1 `program.wat` | 582,554 | `ad27510d223c4e11f69b46cccd3ae5d85d5ae5010039443d6d01a48f99f8a7e7` |
| 20.3155.1 `descriptor.json` (pretty-printed) | 1,200 | `e4fd4661e4a2241767f32e4212c0229d31b16d5fe7aaf0898693732d365a1892` |
| 20.3155.1 decrypted descriptor (raw, in container) | 814 | `382ddf097937deeb97b53c0b6e95d3b89ae5b074ae52e35845d3b0ad389dd554` |
| 20.3155.1 unpacked memory image | 2,031,616 | `42ec9cdd6ab4ec668bcd954682f0eddc66bac7e249f07d06b03ee5f8a4f8df33` |
| 19.39161.4 `umber-finch.bin` | 191,337 | `141b6234bb2e3268fba32ae5892e7c3b7ad53dddcb2d2e624c09720002818429` |
| 19.39161.4 `program.wasm` | 61,447 | `d74a24a070e603ddfb32c0dc20789f7737dc9a6799eb7be7812a790699c82ca8` |
| 19.39161.4 unpacked memory image | 2,031,616 | `47ac8678af8bd1b19c065d7b8b35917a05eb69362d669725872f69af68d158b5` |
| 20.3155.1 native binding | 15,432,016 | `91020b9faaa9cb1244d7825223e7e3b2ed80ea683a4cd9bb198908277522b262` |
| Embedded KEM module | 41,057 | `669123395e482493d3a0580afe20e984fe68b56943bfb0199470229b632c020c` |

The original extraction is documented in [LiteLoaderCC's repository](https://github.com/LiteLoaderCC/claude-risk-control-report/tree/384a163e). Two rows in the upstream checksum manifest were stale: `20.3155.1/asks.txt` and `20.3155.1/worker-extract.txt`. Neither is distributed here or used as an Appendix A fingerprint.

## Static extraction results

| Version | Strings | Functions | Instructions | Unpacked bytes |
|---|---:|---:|---:|---:|
| 20.3155.1 | 1,398 | 680 | 14,122 | 2,031,616 |
| 19.39161.4 | 1,392 | 680 | 14,092 | 2,031,616 |

The release tools were run against both versions: the unpacked images matched the listed SHA-256 digests and both decoded without invalid opcodes or misaligned function records. The closure planner resolved all 856 upvalue references in each version. The 20.3155.1 image has 679 closure creation sites rooted at f0. The [dispatcher validation data](opcode_verification.json) records the checks against the original WAT handlers. A complete decode is a structural check, not a proof that every reconstructed high-level expression is correct.

## Decompiled listing provenance

The reconstructed function and field names derive from generated JavaScript output of [UmberDecompiler](https://github.com/66hh/UmberDecompiler/tree/b3d906a2) and the subsequent bytecode analysis. The upstream listing SHA-256 is `fee16fd6ea0f1afb8e484085be37b03b45ec3523a8200b723d7024807aaafe8e`. The complete reconstructed program is not distributed here.

The [field index](fields.tsv) includes the 185 identifiers used in the synthetic fixture, including one assignment not reliably represented as an emitted accessor by the decompilation. For exact semantics, the bytecode and dispatcher remain authoritative.
