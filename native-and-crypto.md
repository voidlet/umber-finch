# Native and cryptographic observations

These references identify code locations in the 20.3155.1 artifacts. The [article](https://voidlet.github.io/umber-finch-report/) describes the data flows in context. All names not exported by the original modules are reconstructed.

## Report formation

| Layer | Location | Observation |
|---|---|---|
| Inner bytecode | f96 | Report entry closure; six arguments |
| Inner bytecode | f100 | Field iteration, body serialization and report assembly |
| Inner bytecode | f94 | Keyed hash; the bytecode includes the inner XOR key prefix omitted by the initial JavaScript decompilation |
| Outer WASM | f115 | SHA-256 compression |
| Outer WASM | data segment 2424 | Masked SHA-256 constants and IV |
| Electron worker | cryptoCtx | P-256 agreement, AES-CTR pad, randomness and HPKE wrapping |
| Electron worker | report wrapper | P-256 envelope passes through without added encapsulation; alternate KEM path inserts encapsulation and ciphertext |

The synthetic 185-ID report fixture produced an 8,291-byte envelope; the decoded body held 19 values and 117 errored IDs, with 49 identifiers omitted. These are fixture results, not a count of fields actually transmitted by every installation. The P-256 construction was checked against the extracted program. The alternate HPKE/KEM path was identified statically; its end-to-end behavior remains untested.

## Windows native binding

Virtual addresses below are mapped at the image's preferred base, 0x180000000.

| Location | Role |
|---|---|
| 0x180b479c0 | 1,285 sorted, 16-byte allowlist entries |
| 0x1805bc060 | umberFinchNow; input message origin categorization |
| 0x1805bc3c0 | umberFinchStep N-API export |
| 0x1802095f0 | Outer asynchronous task poll |
| 0x180688060 | Inner task poll thunk |
| 0x18060ef40 | Task closure |
| 0x180628dc0 | CNG key opening helper |
| 0x1804fdb90 | Data-length dispatcher for TPM commands |
| 0x1804cfb60 | NV certificate read helper |
| 0x1804ff6a0 | TCG event-log filter |
| 0x18084a0b0 | Seven-field proof serializer |

The TPM path opens a named key through the Microsoft Platform Crypto Provider. The four observed input sizes select a capability/public-key read (0 bytes), attestation-key and session setup (258 bytes), proof assembly (40 bytes), or handle cleanup (8 bytes).

The proof contains the persistent key public area, two certification results, PCR quote, EK certificate, EK chain and filtered TCG log. Its exact runtime content depends on hardware responses; the structure was recovered from the native binary rather than exercised on a real device.

The native allowlist has 1,285 entries; 283 candidate descriptors matched. The remaining 1,002 preimages are unknown. The three inner signature tables contain 146 tool rows, 27 port rows and 10 macOS daemon rows; the recovered counts are 87, 27 and 9 respectively. These counts do not imply the entire collector policy is understood.
