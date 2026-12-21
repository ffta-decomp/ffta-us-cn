# Native 10px menu headings

The release builder verifies the base edition before installing the menu.
The descriptor and shop writers are replaced at build time. Buffered windows
prepare source rows for the native transfer and then restore the template.
There is no frame callback. Both editions share the same 4bpp headings and
law graphics. This path does not change the 12px body font or reserve save RAM.

Run from the repository root with the matching unpacked release assets.
Tested with Apple Clang 21.0.0, LLD 23.1.6 and GNU Arm binutils 2.47.
Use clang with ARM support, ld.lld, arm-none-eabi-objcopy and arm-none-eabi-nm
on PATH. A different compiler may generate a different binary. Release mode
requires the exact final digest. Use --development-menu only for intentional
local changes. It still verifies the retail image, resources, base edition,
hook preimages and free ROM span, but labels output as development and skips
the final release digest. Never distribute it as the original release.

With --no-menu-titles the builder omits both menu assets and the toolchain.
The common translation, edition runtime, glyph and shared UI files remain
mandatory. An enabled build fails when either menu input is unavailable.

Run the isolated build checks with the original, unmodified US dump:

```sh
python3 tests/check_release_resources.py --retail /path/to/ffta-us.gba
```
