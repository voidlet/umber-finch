# Native probe descriptors

The program constructs strings which the host interprets as probe descriptors. The type meanings below follow the call sites and the way results are consumed; some remain uncertain. Line references identify the upstream decompiled listing from [UmberDecompiler](https://github.com/66hh/UmberDecompiler/tree/b3d906a2).

## Type letters observed

| letter | meaning (evidence-based / inferred) | confidence | examples (line) |
|---|---|---|---|
| `a` | file age/stat probe: descriptor returns the path's age in seconds as text/bytes when the file exists (missing → maybe() undefined). The accessor's `hours(desc, arg)` wrapper computes `floor(Number(text)/3600)`; existence checks use truthiness. Descriptor may carry a path (`a\|<path>`) or just `a\|` with the path passed as the accessor arg (`hours(g_100, "~")`). | likely | `a\|` (2492), `a\|/etc/machine-id` (2557), `a\|/private/var/db/.AppleSetupDone` (2659), `a\|/Library/Preferences/OpenDirectory/...` (2639) |
| `A` | Windows API call variant with feature tag: `A\|basic\|ntdll\|NtQueryInformationProcess\|g,60,b0,65536,0` (returns process info bytes) | likely | 2498 (`g_105`) |
| `b` | bare host probe `"b"`; consumed as u64 bytes via `bytes(desc, "~")` and divided by 1e9 (looks like boot/uptime time value) | speculative | 2502 (`g_102`) |
| `c` | CPUID leaf query `c\|<leaf>`; result is a 13-dword array (used words [0], [11] etc.) | likely | 2499–2504 (`g_106`,`g_107`) |
| `C` | canonicalize/resolve path (symlink target), e.g. `/sys/dev/block/<dev>` → block device | likely | 2549–2555 (`g_122`,`g_123`) |
| `d` | disk/device attribute lookup. `d\|<volume>\|<kind> Characteristics\|<prop>` (macOS diskutil-ish) and `d\|2954240` (Windows disk blob, property read at offsets) | likely | 2578, 2791 (`g_280`) |
| `D` | list directory `/Library/LaunchDaemons` | likely | 2828 (`g_308`) |
| `e` | exists test / exported-symbol presence. `e\|/path` (Linux container files), `e\|CoreGraphics/...\|key` (macOS symbol), `e\|ntdll\|wine_get_version` (DLL export) | likely | 2547, 2560, 2611, 2790 (`g_279`) |
| `E` | environment variables list (`E\|VAR1,VAR2,...`), returned as `NAME=value` lines | confirmed | 2497 (`g_104`) |
| `f` | libc/FFI call: `f\|lib\|function\|argSig\|retVal\|outSize` (lib may be omitted → `""` = libc). `f\|time\|0\|0`, `f\|csr_get_active_config\|b0\|4`, `f\|iphlpapi\|GetIpForwardTable\|b8,b0,0\|65536\|65528` | confirmed | 2620, 2644, 2649, 2660, 2661, 2674, 2694, 2829 |
| `g` | Windows DLL call with buffer+free callback: `g\|dll\|function\|args\|freeFn\|outSize\|flags`; e.g. `g\|wtsapi32\|WTSQuerySessionInformationW\|0,4294967295,25,b0,b8\|WTSFreeMemory\|20\|0`, CFPreferences variant `g\|CFPreferencesCopyAppValue\|key\|kCFPreferencesAnyApplication` | confirmed | 2605, 2778, 2785–2788 |
| `h` | FFI helper call with output size: `h\|lib\|function\|argSig\|size` (lib optional; macOS `proc_pidpath`, `csops`; Windows `kernel32\|IsWow64Process2`, `CheckRemoteDebuggerPresent`) | likely | 2623, 2645, 2763, 2789 |
| `i` | IOKit registry property: `i\|<ServiceClass>\|<property>` (IOPlatformExpertDevice, AppleSmartBattery, IOHIDSystem) | confirmed | 2572, 2575, 2618 |
| `I` | bare host probe `"I"`; consumed as a newline-separated interface/IP table (line 1539 parses with `parseIpAddrTable`) | speculative | 2496 (`g_103`) |
| `j` | bare host probe `"j"`; read as u64 LE (line 1916) → 8-byte counter/id | speculative | 2494 (`g_101`) |
| `J` | IOKit class enumeration with property list: `J\|<IORegistryClass>\|<prop1>,<prop2>,...` (IOPCIDevice, AGXAccelerator) | likely | 2616, 2617 |
| `k` | bare host probe `"k"` (Windows slice, used as bytes) | unknown | 2683 |
| `K` | hosts-file / hostname-list check: `K\|<pattern>\|<domain1,domain2,...>` (built by `g_305` for hosts files from `g_304` categories) | likely | 2824 (`g_305`) |
| `l` | plist key read: `l\|<plistPath>\|<key>` (macOS FindMyMac, launchd disabled, loginwindow); bare `"l"` also occurs (line 2779) | likely | 2631, 2633, 2663, 2779 |
| `L` | list directory / sysfs dir (`L\|/sys`, `L\|/proc/driver/nvidia/gpus`) | likely | 2550, 2565 |
| `m` | bare display-adapter record list (32-byte records; line 1412/1208) | likely | 1412/1208 |
| `M` | module list: `M\|_dyld_get_image_name` (macOS), `M` (modules for pid arg) | likely | 2540–2542 |
| `n` | process executable path/name from pid (line 1158 `g_283` takes pid); `n\|Security/SecTrustSettingsCopyCertificates\|` (trust settings) | likely | 2642, 2794 |
| `o` | IODeviceTree property: `o\|IODeviceTree:/chosen\|<prop>` | likely | 2581 |
| `O` | `/proc/net/<proto>` listening-port table: `O\|/proc/net/tcp\|:0000 0a` (state 0A = LISTEN) | likely | 2831 |
| `p` | Windows PCP (ProductOptions) registry value: `p\|PCP_SRKPUB`, `p\|PCP_PLATFORM_TYPE`, `p\|PCP_EKPUB` | likely | 2780, 2797, 2798 |
| `P` | process list descriptor | likely | 2827 (`g_307`) |
| `q` | ObjC call: `q\|<Class\|module/Class>\|<selector...>\|<arg>` (LAContext canEvaluatePolicy, DeviceCheck isSupported) | likely | 2628, 2629 |
| `r` | read file → text: `r\|<path>` (supports `{}` placeholder filled by accessor arg) | confirmed | 2544, 2627, 2675 |
| `R` | read sysfs file (also existence test when called as `maybe`) | likely | 2549, 2564 |
| `s` | sysctl read `s\|<name>` (macOS); bare `"s"` returns a byte blob (volume id, line 1204 `g_281`) | likely | 2569, 2793 |
| `t` | Windows COM/Win32 setup API call: `t\|cfgmgr32\|CM_Get_Device_Interface_ListW\|<GUID>\|...` | likely | 2723 |
| `u` | macOS NSURL resource value: `u\|<volumePath>\|<NSURLVolume...Key>` | likely | 2630 (`g_175`) |
| `U` | Windows registry key value enumeration: `U\|<regPath>\|<valueName>` (e.g. `Control Panel\International\User Profile\|Languages`) | likely | 2774 (`g_264`) |
| `v` | Windows registry read variant; `V\|...\|DriverVersion` line 2769 for direct value read, bare `"v"` at 2655/2680 | speculative | 2769, 2655, 2680 |
| `w` | WinRT API query: `w\|Windows.System.Profile.SystemIdentification` | likely | 2799 (`g_287`) |
| `x` | extended attribute presence: `x\|com.apple.quarantine` | likely | 2664 (`g_199`) |
| `y` | macOS security assessment API with out-param: `y\|SecAssessmentControl\|g,b0,0\|ui-status` | likely | 2662 (`g_197`) |
| `z` | timezone source parser: `z\|<path to tz file>` (`/etc/localtime`) | likely | 2559, 2624 |

Bare single-letter descriptors created via `Array.from([ "j", "b", "I" ].map(g_72))` (lines 2493-2496) and
`["C|/dev", "d"]` (2553), `["s","u","n","m"]` (2792), etc. are opaque host probes; names in
`symbol_registry` for them are speculative where no consumer is obvious.

## Literal descriptor call sites (all `g_72(...)` literal strings, 68 calls)

| line | descriptor |
|---|---|
| 2492 | `a\|` |
| 2497 | `E\|XDG_SESSION_ID,XDG_SESSION_TYPE,XDG_CURRENT_DESKTOP,USER,USERNAME,LANG,LC_ALL,LC_TIME,LC_MESSAGES` |
| 2498 | `A\|basic\|ntdll\|NtQueryInformationProcess\|g,60,b0,65536,0` |
| 2499–2504 | `c\|1`, `c\|1073741824`, `c\|1073741825`, `c\|1073741827`, then `c\|2147483650..2147483652` (brand string leaves 0x80000002..4) |
| 2549–2555 | `R\|/sys`, `L\|/sys`, `C\|/sys`, `C\|/dev`, `d` |
| 2557 | `a\|/etc/machine-id` |
| 2559 | `z\|/etc/localtime` |
| 2564 | `R\|/proc/driver/nvidia/gpus`, `L\|/proc/driver/nvidia/gpus` |
| 2569 | `s\|<sysctl>` (factory) |
| 2572 | `i\|IOPlatformExpertDevice\|<prop>` (factory) |
| 2575 | `i\|AppleSmartBattery\|<prop>` (factory) |
| 2578 | `d\|/System/Volumes/Data\|<kind> Characteristics\|<prop>` (factory) |
| 2581 | `o\|IODeviceTree:/chosen\|<prop>` (factory) |
| 2605 | `g\|CFPreferencesCopyAppValue\|<key>\|kCFPreferencesAnyApplication` (factory) |
| 2611 | `e\|CoreGraphics/CGSessionCopyCurrentDictionary\|<key>` (factory) |
| 2616 | `J\|IOPCIDevice\|class-code,vendor-id,device-id` |
| 2617 | `J\|AGXAccelerator\|vendor-id` |
| 2618 | `i\|IOHIDSystem\|HIDIdleTime` |
| 2620 | `f\|time\|0\|0`, `f\|getuid\|\|0` |
| 2623 | `h\|proc_pidpath\|g,b0,4096\|4096` |
| 2624 | `z\|/etc/localtime`, `r\|/etc/resolv.conf` |
| 2627 | `r\|/System/Library/CoreServices/SystemVersion.plist` |
| 2628 | `q\|LocalAuthentication/LAContext\|new\|canEvaluatePolicy:error:\|1` |
| 2629 | `q\|DeviceCheck/DCDevice\|currentDevice\|isSupported\|` |
| 2630 | `u\|/System/Volumes/Data\|NSURLVolumeIsEncryptedKey` |
| 2631 | `l\|/Library/Preferences/com.apple.FindMyMac.plist\|FMMEnabled` |
| 2633 | `l\|/private/var/db/com.apple.xpc.launchd/disabled.plist\|<label>` |
| 2637 | `a\|/private/var/db/ConfigurationProfiles/Settings/.cloudConfig` |
| 2639 | `a\|/Library/Preferences/OpenDirectory/Configurations/Active Directory` |
| 2642 | `n\|Security/SecTrustSettingsCopyCertificates\|` |
| 2644 | `f\|ApplicationServices/AXIsProcessTrusted\|\|0` |
| 2645 | `h\|csops\|g,0,b0,4\|4` (also `csops\|g,14,b0,64\|64`) |
| 2649 | `f\|VideoToolbox/VTIsHardwareDecodeSupported\|` |
| 2655 | `v\|/System/Volumes/Data` (line 2630 area) |
| 2659 | `a\|/private/var/db/.AppleSetupDone` |
| 2660 | `f\|csr_get_active_config\|b0\|4` |
| 2661 | `f\|mbr_uid_to_uuid\|g,b0\|16` |
| 2662 | `y\|SecAssessmentControl\|g,b0,0\|ui-status` |
| 2663 | `l\|/Library/Preferences/com.apple.loginwindow.plist\|autoLoginUser` |
| 2664 | `x\|com.apple.quarantine` |
| 2674 | `f\|iphlpapi\|GetIpForwardTable\|b8,b0,0\|65536\|65528` |
| 2675 | `r\|/proc/net/route` |
| 2680 | `v\|...` (Windows volume/device source, slice-10) |
| 2683 | `k\|...` (Windows probe, slice-10) |
| 2694 | `f\|...` (Windows API helper, slice-10) |
| 2723 | `t\|cfgmgr32\|CM_Get_Device_Interface_ListW\|x541e6372a478d011bcf700aa00b7b32a\|2703424\|2703428\|` |
| 2763 | `h\|kernel32\|IsWow64Process2\|g,b0,b4\|8` |
| 2769 | `V\|<CurrentControlSet\Control>\Video\|DriverVersion` |
| 2774 | `U\|Control Panel\International\User Profile\|Languages` |
| 2778 | `g\|wtsapi32\|WTSQuerySessionInformationW\|0,4294967295,25,b0,b8\|WTSFreeMemory\|20\|0` |
| 2779 | `l\|...` (Windows, slice-10) |
| 2780 | `p\|PCP_SRKPUB` |
| 2785 | `g\|netapi32\|NetGetJoinInformation\|0,b0,b8\|NetApiBufferFree\|0\|0` |
| 2786 | `g\|netapi32\|NetGetAadJoinInformation\|0,b0\|NetFreeAadJoinInformation\|4\|0` |
| 2787 | `g\|wtsapi32\|WTSQuerySessionInformationW\|0,4294967295,16,b0,b8\|WTSFreeMemory\|2\|0` |
| 2788 | `g\|iphlpapi\|GetIfTable2\|b0\|FreeMibTable\|8\|1352` |
| 2789 | `h\|kernel32\|CheckRemoteDebuggerPresent\|g,b0\|4` |
| 2790 | `e\|ntdll\|wine_get_version` |
| 2791 | `d\|2954240` |
| 2797 | `p\|PCP_PLATFORM_TYPE` |
| 2798 | `p\|PCP_EKPUB` |
| 2799 | `w\|Windows.System.Profile.SystemIdentification` |
| 2824 | `K\|<hosts-file-path>\|<domain1,domain2,...>` (built by `g_305`, `g_304` categories) |
| 2827 | `P` |
| 2828 | `D\|/Library/LaunchDaemons` |
| 2829 | `f\|iphlpapi\|GetExtendedTcpTable\|b8,b0,0,2,0,0\|16392\|16384` |
| 2831 | `O\|/proc/net/<tcp\|tcp6>\|:0000 0a` |

## How descriptors flow

```
g_72("...") -> DESCRIPTOR_STRINGS (g_71) + returns the string
             -> stored in g_N descriptor vars (g_100..g_310) or descriptor factories (g_118..g_175, g_211..g_220, g_305)
             -> passed to the probe accessor methods created in the platform collector slices
                (ctx.ask / accessor.maybe/bytes/hours/env), keyed by descriptor string
             -> host runtime executes the probe (FFI, file read, sysctl, registry, IOKit/ObjC, CPUID, env)
```

