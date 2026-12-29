# Device-check fields

The [field index](fields.tsv) contains the 185 inner identifiers used in the synthetic fixture, with names reconstructed from [UmberDecompiler](https://github.com/66hh/UmberDecompiler/tree/b3d906a2) output and bytecode analysis. Names are interpretations, not original vendor symbols. An identifier appearing in the listing does not establish that it is emitted on every platform or in every report. The outer Electron wrapper has a separate named-field namespace. The tables below describe its 20.3155.1 layout.

## 1. Request routing summary

Server initial response `v` is an array of field names. Wrapper only runs
getters that exist; unknown names are silently ignored (not in `errors`).
Exception: if `response.g` (grant) is absent, `d223` is filtered out before
collection.

- **host facts** (`x` facts object in final sync `a:2` field `r`): all
  collected getter fields **not** in the 10-name `given` whitelist.
- **worker given** (worker `params.app.given`): collected whitelist fields
  `d10,d25,d28,d31,d130,d222,d223,d224,d225,d226` plus injected metadata
  (`d129`, `d176`, `d177`, `k`, `a`, `b`, `c`, `g`, `x`, `notice`).
- **separate final fields**: `d39` hardware proof goes as top-level
  `k:[proof]`, not inside facts/given.

Whitelist check: `wrapper.js` `var x=["d10","d25","d28","d31","d130",
"d222","d223","d224","d225","d226"]` at off:3388.

## 2. Outer getter fields (34)

Sanitizer `h(v)`: collapse whitespace, trim, then only accept
`^[\w .()+,:/#-]{1,64}$`; non-matching returns `undefined`.
`collectOuterFields` schedules all requested getters with `setImmediate`
between starts, then races `Promise.all` against an 8000 ms timeout
(`t.QNn` timeout race; fallback `undefined`). Timed-out/rejected getters
are omitted and listed in `errors`. A getter may still complete after the
8 s race but its result is already omitted.

| id | routing | getter (evidence-backed) | notes / bounds |
|---|---|---|---|
| d1 | facts | `/^[\d.]+/.exec(process.getSystemVersion())?.[0]` | OS version prefix |
| d2 | facts | `[t.vun(), t.yun()].filter(Boolean).join("+")` | Windows BuildLabEx + UBR; macOS ProductBuildVersion; fallback "unknown" |
| d3 | facts | `process.arch` | |
| d4 | facts | `app.runningUnderARM64Translation ?? false` | |
| d5 | facts | ARM64 translation ? `h(cpus[0].model.split(" @")[0])` : undefined | sanitized CPU model |
| d6 | facts | `cpus().length > 32 ? undefined : cpus().length` | |
| d7 | facts | `Math.round(totalmem()/2**20)` | MB |
| d8 | facts | GPU `gpuDevice.slice(0,4).map({vendorId,deviceId} hex)` | skipped (undefined) if `t.i4t()` GPU-accel-disabled |
| d9 | facts | GPU active (or first) `driverVersion` via `h()` | skipped if GPU accel disabled |
| d10 | **given** | `t.a4t` | true if GPU accel disabled/software/basic vendor (main chunk `$4r`) |
| d11 | facts | up to 8 displays: `"WxH:round(Hz):min(round(scale*100),200):i\|e"`, `.sort()` | |
| d12 | facts | primary display colorDepth | |
| d13 | facts | `Math.floor(os.uptime()/60)` | minutes |
| d18 | facts | `h(app.getSystemLocale())` | |
| d19 | facts | `app.getLocaleCountryCode()` | |
| d20 | facts | `app.getPreferredSystemLanguages().filter(h).slice(0,4)` | sanitized strings |
| d21 | facts | `h(Intl.DateTimeFormat().resolvedOptions().timeZone)` | |
| d22 | facts | `powerMonitor.isOnBatteryPower()` | |
| d23 | facts | `[60,600,3600].find(b => t.shn() < b) ?? 86400` | `t.shn` system idle seconds from powerMonitor.getSystemIdleTime cache |
| d24 | facts | `t.chn()` | screen locked bool (main chunk `x_`) |
| d25 | **given** | `[t.Nan().allowDevTools, any webContents.isDevToolsOpened(), inspector.url()].map(x=>+!!x).join("")` | 3-bit string (allowDevTools, devtools open, inspector url) |
| d28 | **given** | non-default userData check: `t.ELn()!==undefined \|\| dirname(userData)!=appData && !knownPaths.some(===userData)`; `ELn()` reads global `localPairingDisabledReason` (string only), which 20.3155.1 `index.pre.js` initializes via `Ke(Ute())` with `Ute()` returning null, so ELn() is undefined unless set elsewhere -> effectively the dirname/known-path test | boolean; see index.pre.js |
| d29 | facts | `t.PLn()` -> `"msix"` or `"squirrel"` | install channel |
| d31 | **given** | keychain backend `t.Jpn()`: destructures `{available,backend}` but `Jpn()` in this build returns only `{available}` -> `"os"` if available else `"none"` | backend branch unreachable |
| d40 | facts | `t.IMn()?.isWindowsTokenElevated()` | native; undefined if native absent |
| d130 | **given** | `t.Wsn()` = `R5n` TLS known-root anomaly flag | set true when certificate error for anthropic/claude host has `isIssuedByKnownRoot=false`; undefined/false otherwise |
| d59 | facts | `Math.round(statfs(homedir).blocks * bsize / 1e9)` | GB |
| d222 | **given** | `process.argv.includes("--startup")` | |
| d224 | **given** | `app.getVersion()` | |
| d225 | **given** | `Math.floor((Date.now()-Date.parse(t.rRn().commitTimestamp))/36e5)` | hours since build commit timestamp (2026-12-24T17:32:24Z) |
| d226 | **given** | `t.jvn("__claudeMainBundleStartMs")` | global start ms |
| d45 | facts | BIOS `SystemProductName` via native `readRegistryValues(HKLM\HARDWARE\DESCRIPTION\System\BIOS)` then `h()` | undefined if native missing |
| d46 | facts | BIOS `SystemManufacturer` same path | |
| d68 | facts | `t.IMn()?.cuIsRemoteSession()` | native |

## 3. Special wrapper-collected fields

| id | condition | value sent | evidence |
|---|---|---|---|
| d176 | only if response.g present and `v` includes d176 | string `"kdown,mdown,mmove,mwheel"` of 4 counts over 5000 ms from `t.tjn?.webContents` `"input-event"` (`rawKeyDown/keyDown→0, mouseDown→1, mouseMove→2, mouseWheel→3`) | wrapper `A()` off:4701 |
| d177 | same condition, `v` includes d177 | string `"other,hardware,injected"` counts? 3 buckets initialized `[0,0,0]`; incremented on mouseDown at index `t.IMn()?.umberFinchNow() ?? 0`. Native `umberFinchNow` (`va:0x1805bc060`) maps `GetCurrentInputMessageSource` originId 1→1 (hardware/UIAccess), 2→2 (injected SendInput), else 0. | native decomp/disasm excerpt function at VA 0x1805bc060 |
| d129 | only if `response.g` and `v` includes d129 | given `d129`: status code (0 no safeStorage, 1 new random, 2 existing decrypted, 3 existing undecryptable→new); given `k`: the 32-hex plaintext token whenever `E()` returned one (status 1 new, 2 existing-decrypted, or 3 replacement); undefined only for status 0 | electron-store `umber-finch-3.json` key `a` holds base64 safeStorage ciphertext of the hex token; persist callback exists only for newly generated status 1/3 and is invoked only after final POST `.ok` and worker result |
| d39 | only if `u` array includes 1 and `v` includes d39 | final top-level `k: [proofKey]`; not in facts/given. proofKey `{n:"d39", s:2, p:base64(SPKI), g:base64(signature)}` or `{n:"d39", s:2, e:code}` | tags `umber-finch-p384` (SHA-384) then fallback `umber-finch` (SHA-256); codes 1 timeout, 2 hardware unavailable/`-4`/`noSEP`, 3 native absent, 4 `-25308`. Native: CNG TPM-backed ECDSA key selected by tag suffix `-p384`; `hardwareKeySign(tag,digest)` passes the digest Buffer directly to `NCryptSignHash` (pPaddingInfo=NULL, NCRYPT_SILENT_FLAG=0x40), no re-hash; returns raw ECDSA signature `2*digestLen` bytes (96 P-384, 64 P-256), base64 `g`; `p` is SPKI DER base64 from NCryptExportKey |

Fixed tags `umber-finch-p384`/`umber-finch` reuse one persisted CNG TPM-backed key
per Windows user across accounts/orgs; `p` (SPKI) is sent in every proof.

Events are only counted; no key names, characters, coordinates, or timestamps
are stored. Listener removed after 5 s.

## 4. Metadata injected into worker `app.given`

Built in `ie` and worker `tce` (worker adds versions/notice/ask):

| key | value |
|---|---|
| `a` | `electron.app.getPath("userData")` |
| `b` | `response.g && await electron.session.defaultSession.resolveProxy(t.qRn())` (proxy result string for base URL; only grant path) |
| `c` | `t.TLn() !== undefined` (boolean: globalThis.ignoredUserDataDirEnv is a string; set by `index.pre.js` `Je(process.env)` from `CLAUDE_USER_DATA_DIR` when present, then env var deleted) |
| `g` | `t.i4t()` (boolean GPU acceleration disabled) |
| `k` | d129 plaintext 32-hex token when `E()` returned one (status 1 new, 2 existing, 3 replacement); omitted for status 0 |
| `x` | only on challenge step calls: `parts.join(" ").match(/.{1,2000}/g)` — array of <=2000-char strings from previous native step parts (worker re-run) |
| `notice` | fixed 422-character anti-fraud warning string (wrapper `D`, worker `yO`) |
| `versions` | worker adds `process.versions` |
| `system` | 4 (`R`) at `app.system` level |
| `pid` | `process.pid` at `app.pid` level |

## 5. Local persistence (electron-store, mode 0600, in app userData)

| file | contents | lifecycle |
|---|---|---|
| `umber-finch.json` | `{ [hex sha256(accountUuid)]: epochMs }` | launch de-dupe only for action `launch`; 24 h window; pruned on each write; written for launch/sign_in, not grant |
| `umber-finch-3.json` | `{ a: base64(safeStorage.encryptString(16-byte-random-hex)) }` | read at d129; write only after successful final POST `.ok` + report present |
| `umber-finch-2.json` | — (store opened at module load; result discarded) | never read anywhere in app build JS |

Note `safeStorage` availability (`Jpn`) requires
`safeStorage.isEncryptionAvailable()` and selected backend !== `"basic_text"`
(and not `globalThis.__claudePickedKeyring === true`).

## 6. Cross-layer field mapping

The reconstructed `collectCommonAppChecks` function consumes these values:

| host key | inner report field id | inner use (interpretation) |
|---|---|---|
| `given.a` | `02f7efb5` | `hours(g_100, given.a)` — age in hours of userData directory path |
| `given.b` | `cc47b9ac` | `classifyAddressKind(given.b)` — proxy resolution string classification |
| `given.c` | `0ffc4a72` | adds `"claude_user_data_dir"` to env-key scan when truthy (host sets boolean: globalThis.ignoredUserDataDirEnv present) |
| `given.k` | `5237b699` | `hashIdentifier("kept_id", given.k ?? "")` — hashed d129 token (present for status 1/2/3) |
| `given.d129` | `1e336a91` | `["none","new","opens","fails"][given.d129]` (matches status 0/1/2/3) |
| `given.d130` | `8fea3b41` | passthrough TLS anomaly flag |
| `given.d10` | `8a2bba4f` | passthrough GPU-disabled flag |
| `given.d25` | `0bdefda7` | if truthy, digits `"1"` map to `["developer_mode","devtools_open","inspector"]` (3-bit string) |
| `given.d28` | `a1ed83e5` | passthrough userData path anomaly |
| `given.d31` | `85c2b3a4` | passthrough keychain backend |
| `given.d176` | `fc9abe1d` | `parseNumberList(given.d176)` (4 input counts) |
| `given.d177` | `5c7fe50c` | `parseNumberList(given.d177)` (3 mouseDown origin counts) |
| `given.d222` | `d5ed5809` | passthrough startup flag |
| `given.d223` | `8683b9d0` | `given.d223 && VmArray.from(given.d223)` — expects an array; Windows wrapper has NO d223 getter, so absent; secondhand LiteLoaderCC docs say macOS supplies DeviceCheck token via swift_addon.node as given with grant (Windows lacks collector) |
| `given.d224` | `b8e471cf` | passthrough app version |
| `given.d225` | `13b1c991` | passthrough hours since build commit |
| `given.d226` | `6b215adc` | passthrough main bundle start ms |

`given.x` has a special path in `runPlatformCollectors` (g_332): if
`probeCtx.given.x` is truthy, the VM skips all platform collectors and calls
`assembleReportEnvelope({x:()=>VmArray.from(x)}, ["x"], ..., 4096)` — the
multi-step challenge worker re-invocation uses this to put
`x = parts.join(" ").match(/.{1,2000}/g)` into the envelope instead of
running system probes.

Note: `given.a` path age field `02f7efb5` vs `"~"` home age `2c12cf90`; host
sends `a = app.getPath("userData")`.
