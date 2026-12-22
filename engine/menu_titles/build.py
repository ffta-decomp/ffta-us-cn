"""Link the public Thumb window writers against pre-rendered 4bpp headings."""

from pathlib import Path
import struct
import subprocess
import tempfile

here = Path(__file__).resolve().parent
ROM_BASE = 0x08000000
MENU_START = 0xA40000
MENU_END = 0xA43000
LCD_START = 0xA45FE0


def label_table(pixels):
    """Bind packed tiles to native descriptor IDs without rendering any fonts."""
    declarations = []
    names = ["0"] * 48
    lengths = [0] * 48
    offset = 0
    for index in (*range(3, 9), 10, 11, *range(13, 28), 31, 32, 33, 34, 44, 45, 46, 47):
        tiles = {31: 8, 32: 8, 44: 8, 45: 8, 46: 2, 47: 1}.get(index, 6)
        size = tiles * 32
        if offset + size > len(pixels):
            raise ValueError("Truncated 10px heading tiles")
        lengths[index] = size // 4
        # The published page slope repeats the second tile of the end pair.
        if index == 47 and pixels[offset:offset + size] == pixels[offset - size:offset]:
            names[index] = "art_46 + 8"
            offset += size
            continue
        names[index] = f"art_{index}"
        words = struct.unpack_from(f"<{lengths[index]}I", pixels, offset)
        declarations.append(
            "static const unsigned "
            + names[index]
            + "[]={"
            + ",".join(map(hex, words))
            + "};"
        )
        offset += size
    if offset != len(pixels):
        raise ValueError("Unexpected trailing heading data")
    for index in (28, 29):
        names[index], lengths[index] = names[5], lengths[5]
    declarations.append(
        "static const unsigned *const labels[]={" + ",".join(names) + "};"
    )
    declarations.append(
        "static const unsigned char words_used[]={" + ",".join(map(str, lengths)) + "};"
    )
    return "\n".join(declarations)


def branch(site, dest):
    delta = dest - site - 4
    if delta & 1 or not -(1 << 22) <= delta < 1 << 22:
        raise ValueError(f"Unreachable Thumb target at {site:#x}")
    return struct.pack(
        "<HH", 0xF000 | ((delta >> 12) & 2047), 0xF800 | ((delta >> 1) & 2047)
    )


def install_titles(b, pixels):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "labels.h").write_text(label_table(pixels))
        subprocess.run(
            [
                "clang",
                "-target",
                "arm-none-eabi",
                "-mcpu=arm7tdmi",
                "-mthumb",
                "-Oz",
                "-ffreestanding",
                "-fno-builtin",
                "-I.",
                "-c",
                here / "windows.c",
                "-o",
                "windows.o",
            ],
            cwd=d,
            check=True,
        )
        origin = ROM_BASE + MENU_START
        (d / "layout.ld").write_text(
            "SECTIONS { . = "
            + hex(origin)
            + "; .text : { *(.text*) } .rodata : { *(.rodata*) } /DISCARD/ : { *(.ARM.exidx*) } }"
        )
        subprocess.run(
            [
                "ld.lld",
                "-T",
                "layout.ld",
                "-e",
                "descriptors",
                "windows.o",
                "-o",
                "windows.elf",
            ],
            cwd=d,
            check=True,
        )
        subprocess.run(
            [
                "arm-none-eabi-objcopy",
                "-O",
                "binary",
                "-j",
                ".text",
                "-j",
                ".rodata",
                "windows.elf",
                "windows.bin",
            ],
            cwd=d,
            check=True,
        )
        code = (d / "windows.bin").read_bytes()
        table = subprocess.check_output(
            ["arm-none-eabi-nm", "windows.elf"], cwd=d, text=True
        )
        symbols = {
            name: int(addr, 16) | 1
            for addr, kind, name in (
                s.split() for s in table.splitlines() if len(s.split()) == 3
            )
            if kind == "T"
        }
    base = MENU_START
    if (
        not code
        or not base + len(code) <= MENU_END <= LCD_START
        or b[base : base + len(code)] != b"\xff" * len(code)
    ):
        raise ValueError("Invalid or occupied menu ROM range")

    # Validate every displaced instruction before writing any replacement.
    def replace(site, original, data):
        if b[site : site + len(original)] != original:
            raise ValueError(f"Unexpected native window code at {site:#x}")
        writes.append((site, data))

    def veneer(name):
        return bytes.fromhex("004b1847") + struct.pack("<I", symbols[name])

    writes = [(base, code)]
    replace(0x16E88, bytes.fromhex("f0b54f464646c0b4"), veneer("descriptors"))
    replace(0x70120, bytes.fromhex("30b5041c151c0904"), veneer("shop_values"))
    for name, stub, target, sites in [
        ("paint", 0x16E90, 0x8AC34, [0x8B30E, 0x8B31C, 0x8B33A, 0x8B34E, 0x8B35C]),
        ("animate", 0x16E98, 0x8ADD4, [0x8B26A, 0x8B390, 0x8B49E]),
        ("close_layer", 0x16EA0, 0x8AAF0, [0x8B342, 0x8B356, 0x8B36C, 0x8B480]),
    ]:
        displaced = bytes.fromhex("051c0904090c89461206120e90460027a98aa12040010840")
        offset = stub - 0x16E90
        replace(stub, displaced[offset : offset + 8], veneer(name))
        for site in sites:
            replace(site, branch(site, target), branch(site, stub))
    for site, data in writes:
        b[site : site + len(data)] = data
