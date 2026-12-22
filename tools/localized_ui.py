"""Restore the localized atlases when native windows reopen."""

from struct import pack_into, unpack_from

WORLD = 0xA55E00
PROMPTS = 0xA54000
ROM = 0x08000000


def install_reloads(image):
    """Use the existing CpuSet destination and count at each secondary load."""
    def word(at):
        return unpack_from("<I", image, at)[0]

    if word(0x314A0) != ROM + WORLD or image[0x313F0:0x313F4] != bytes.fromhex("82f316ff"):
        raise ValueError("Unexpected world map atlas loader")
    if word(WORLD) != 4000 or word(PROMPTS) != 2176:
        raise ValueError("Unexpected localized atlas length")

    # The first load already uses unpacked, length-prefixed graphics. These
    # three paths originally decoded US graphics into the shared buffer.
    # Reuse their source literal and skip the decoder and slice arithmetic.
    writes = []
    for site, literal, reg, old, atlas, offset, length, code in (
        (0x312F4, 0x31314, 4, 0x083AD5F8, WORLD, 0, 0xC60, "0749201cd4f7a0f8"),
        (0x57C02, 0x57C68, 0, 0x083AD5F8, WORLD, 0x860, 0x280, "1949201cadf719fc862109016018"),
        (0x137FA8, 0x13800C, 4, 0x083B53A4, PROMPTS, 0, 0x880, "1849201ccdf646fa"),
    ):
        original = bytes.fromhex(code)
        resume = site + len(original)
        if (offset + length > word(atlas) or word(literal) != old
                or image[site:resume] != original):
            raise ValueError(f"Unexpected UI reload at {site:#x}")
        ldr = 0x4800 | (reg << 8) | ((literal - ((site + 4) & ~3)) // 4)
        skip = 0xE000 | ((resume - site - 6) // 2)
        writes.append((site, ldr, skip, literal, ROM + atlas + 4 + offset))

    result = bytearray(image)
    for site, ldr, skip, literal, pointer in writes:
        pack_into("<HH", result, site, ldr, skip)
        pack_into("<I", result, literal, pointer)
    return bytes(result)
