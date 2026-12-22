# Scope and ownership

This is the standalone `ffta-us-cn` project. Own Chinese resources, optional
resource-loading extensions, pinyin naming, build profiles and packaging.
Keep source and documentation in English, except the root README: `README.md`
defaults to Simplified Chinese and `README.en.md` provides English.

## Rebuild a published edition

This revision builds 1.0.8fix9-menu with the shop, pub and day heading fixes.
For an exact 1.0.8fix9 rebuild use commit 36b9c03 in a separate checkout.
Both revisions use the same archive. Do not mix their code and manifests.

Run from the repository root with Python 3.10+. No vendor checkout,
installed fonts, private project or earlier translated ROM is needed.
The default 10px menu compiles engine/menu_titles/windows.c with clang
(ARM target), ld.lld, arm-none-eabi-objcopy and arm-none-eabi-nm.
Only explicit --no-menu-titles builds require Python alone. Do not silently
disable the menu, substitute old IPS files or use --development-menu for
a release. A missing or invalid resource must stop the requested build.

1. Use the unmodified US retail dump explicitly supplied by the user.
   It is the only ROM input. A translated or previously patched ROM cannot
   substitute for it. The retail digest is pinned in the manifest. Never search for
   ROMs. Keep inputs, outputs and saves local. Never print binary contents.
2. Prefer the user's already downloaded archive or unpacked resource directory.
   If neither is available, fetch [resource.zip](https://github.com/ffta-decomp/ffta-us-cn/releases/download/v1.0.8fix9-resources/resource.zip).
   Use the matching release tag from config/release-resources.json.
3. For a ZIP, set PACK to its path. Verify before extracting. The archive
   already contains resource/. Extract into the repository root once.
   Do not extract into resource/resource/ or create a version directory.
   If resource/ exists, reuse matching files or use a fresh checkout. Never
   overwrite a different release or a user's edits.

```sh
python3 - "$PACK" <<'PYTHON'
import hashlib, json, sys
from pathlib import Path
expected = json.loads(Path("config/release-resources.json").read_text())["archive"]
if hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest() != expected:
    raise SystemExit("Release archive SHA-256 mismatch")
PYTHON
```

Only after a successful check, run `python3 -m zipfile -e "$PACK" .`.
Confirm resource/translation.ips exists. The default build also requires
resource/menu-10px.4bpp and resource/menu-laws.ips. For already unpacked resources the
builder checks each requested layer directly.

4. Set ROM to the supplied dump path. Run the requested command(s).

```sh
python3 tools/build_from_resources.py --retail "$ROM" --edition Clean
python3 tools/build_from_resources.py --retail "$ROM" --edition Plus
```

Both use 10px headings by default. Add --no-menu-titles for native height
or --ips for a standalone patch. Individual resource layers are not standalone.
Use --output DIR for a fresh directory if an output already exists.

5. Report each output path and SHA-256. Compare ROMs with the edition's
   raised or native digest in config/release-resources.json. On mismatch,
   stop and report the failing input. Never change the pinned hashes to pass.
   Clean uses 64 KiB saves and Plus uses 128 KiB. A matched build does not
   establish emulator, hardware or save compatibility.

## Vendor is immutable

**Never modify code or files under `vendor/`.** Do not patch dependencies,
rewrite their build scripts, add local fixes, or hide changes in vendor trees.
Dependency checkouts are ignored and fetched from public Git revisions; never
commit their contents. Verify dependency hashes with `python3 tools/verify_vendor.py`.
Dependency updates select an explicitly reviewed upstream revision and update
the lock; they must not carry unpublished local patches.

Plugin projects use the separately managed `vendor/plugins/` namespace. The
owner authorizes importing only files explicitly exported by a project's
`plugins.json`, from a pinned Git commit. Local plugin sources stay in
`plugins/` and are read directly. Create external snapshots
with `tools/plugin_projects.py sync`; never edit snapshots in place. Existing
engine/compiler dependencies and `config/dependencies.lock.json` remain immutable.

If decomp needs a build option, extension point or generic loader interface,
implement and test it in a separate checkout/branch and submit a PR to the
official upstream repository. Pin the published revision when available.
Never edit another worker's checkout or active processes.

## Analyze decomp first

For every game behavior, bug, resource change or optimization, start with the
matching US decomp source before proposing or implementing a fix. Trace the
native callers, state transitions and data flow. For shared resources, identify
who allocates, writes, references and releases them, including on cancellation
and re-entry. Record the relevant functions and evidence in the work report.

Prefer the native entry points and resource lifetime. Before adding a runtime
scan, delayed redraw, fixed address or separate allocator, explain why the
native path cannot handle the change and measure the cost and conflict risk.
If the source is missing or incomplete, document the gap and check the retail
disassembly and runtime traces. Verify the result in the emulator.

This is a development rule. Rebuilding a published edition from its documented
inputs must not require a decomp checkout.

## Build extensions

CN-specific C/ASM belongs in this project's `engine/`; resource rules and build
profiles belong in `config/` and `tools/`. Use the upstream build extension API
to select replacements/hooks at build time. Never install CN source in vendor.
Reuse existing decompiled C entry points and actual native token semantics.
Distinguish resource replacement, required CN loading behavior, compatibility
code retained solely for reference reproduction, and new pinyin UI behavior.
None of these changes earns new decomp matching credit.

The project entry point defaults to CN, pinyin and the serial counter timeout
fix enabled. `--disable-pinyin --disable-link-fix` selects exact-reference CN;
`--disable-cjk` disables all three by default. The link fix can be explicitly
enabled for English. Reject contradictory pinyin options. Keep the English
baseline available. Distinguish direct serial-function tests from real linked
multiplayer acceptance; never claim the threshold change implements GP support.

## Resources and validation

Keep ROMs, extracted game text, fonts, glyph maps, private packs, saves, captures
and built patches outside Git and source archives. Never auto-discover them.
Only independently licensed dependencies and their notices may be vendored.
Private local profiles remain ignored. Never upload a ROM or resource pack.

Pin complete input hashes, native glyph codes, pointers and dependency sources.
Validate token round trips, pointer bounds, deterministic builds, feature-off
paths and actual emulator rendering separately. Emulator success does not
establish physical hardware or flash-save/reload behavior.

Package source and pinned dependencies reproducibly with provenance and license
notices. Stage explicit paths and commit unsigned. Publishing is permitted only
within the user's requested repository and upstream PR scope.
