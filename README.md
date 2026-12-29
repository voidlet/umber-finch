# umber-finch

Reverse engineering notes for the encrypted device-check component shipped with Claude Desktop 20.3155.1 and 19.39161.4.

[Read the article](https://voidlet.github.io/umber-finch-report/)

## References

- [Field index](fields.tsv) and [outer field mapping](fields.md) — reconstructed names and meanings
- [VM layout](vm.md), [instruction set](opcodes.md), [function index](functions.tsv), [builtin table](builtins.tsv) and [outer WASM function map](wasm-functions.tsv)
- [Host ABI](host-abi.md), [host actions](host-actions.tsv) and [probe descriptors](descriptors.md)
- [Regular-expression engine and decoded patterns](regex.md)
- [Native and cryptographic observations](native-and-crypto.md)
- [Artifact fingerprints and validation results](evidence.md)

The [reproduction guide](reproduce.md) covers static disassembly and extraction from a locally supplied decrypted module. No captured keys, traffic, binaries, memory dumps, account data, complete decompiled application or native host implementation are distributed here.

## Credits

The original discovery and extraction are by [LiteLoaderCC](https://github.com/LiteLoaderCC/claude-risk-control-report/tree/384a163e). The symbol names and field analysis build on decompiler output from [66hh's UmberDecompiler](https://github.com/66hh/UmberDecompiler/tree/b3d906a2). This analysis was conducted primarily using AI agents under the direction of voidlet.

## Licensing

The [LICENSES](LICENSES/) directory preserves the notices supplied with the two upstream projects. Their terms apply to the respective upstream material, not automatically to all material in this repository. No new repository-wide license is declared. The original target program is not covered by the upstream projects' licenses.
