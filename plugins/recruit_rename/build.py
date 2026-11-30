"""Compile and install the opt-in recruit editor for the pinned US image."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess

import plugin_memory as memory

PLUGIN = Path(__file__).resolve().parent
RETAIL_SHA = '43fc8204c6dceee58828aebc7af0c72eb807e99f35ad641c8bb0a4fa8b6edc19'
ORIGIN = 0xE02000
BRIDGE = 0x36D370
DISPATCH_TEXT_BRIDGE = 0x36D3D0
JOIN_NOTICE_BRIDGE = 0x36D3E8
COMPACT_ROSTER_BRIDGES = 0x36D3F0
COMMIT_BRIDGE = 0x36D3E0
OPENING_BRIDGE = 0x36D3D8
BASE = 0x08000000
STOCK_NAME_CALLBACK = 0x0812A085
CLAN_NAME_CALL = 0x12256E
CLAN_NAME_ENTRY = 0x12B230
OPENING_CLAN_COMMAND = 0x9A863E
NATIVE_NAME_POOL_OFFSET = 0x5680DC
NATIVE_NAME_POOL_COUNT = 725
FLASH_SIGNATURE_OFFSET = 0x36CE28
FLASH_PROBE_CALL = 0x141DAC
NATIVE_FLASH_ID_OFFSET = 0x1418C0
RECRUIT_DIALOG_CALL = 0x1181A
NATIVE_DIALOG_TEXT_OFFSET = 0x18028
NATIVE_UNIT_FIELD_TEXT_OFFSET = 0xC7EA4
DISPATCH_ROSTER_NAME_OFFSET = 0x5FDF8
ROSTER_NAME_TOKEN_OFFSET = 0x18E80
NATIVE_RECRUIT_COPY_OFFSET = 0x1443FC
NATIVE_ROSTER_COMPACT_OFFSET = 0x891BC
ROSTER_COMPACT_CALLS = (0x2418A, 0x70528, 0x7214E, 0x123636)
MENU_HEAP_ENTRY_OFFSET = 0x227E8
NATIVE_SAVE_OFFSET = 0x13B0D4
NATIVE_LOAD_OFFSET = 0x13B480
# The ending reads the selected file back into a temporary image. Mission snapshots
# also use this buffer, but are copied from the active party.
ENDING_FILE_WRITE = 0x12C450
LOAD_CALLS = (0x13AA28, 0x13AAC2)

# Retail callers that resolve unit field 0 for immediate name rendering.
UNIT_NAME_DISPLAY_CALLS = (
    ('turn-order-name', 0x2586A),             # ResolveSelectionRecordLabel, mode 2
    ('battle-card-name', 0x2C094),
    ('deployment-card-name', 0x2C9A4),
    ('party-card-name', 0x743F6),
    ('unit-detail-name', 0x7563C),
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(path):
    return dict(path=str(path.resolve()), sha256=sha(path.read_bytes()))


def thumb_call(offset, target):
    delta = (target & ~1) - (BASE + offset + 4)
    if not -0x400000 <= delta < 0x400000 or delta & 1:
        raise ValueError('Recruit hook target outside Thumb BL range')
    return struct.pack('<HH', 0xf000 | ((delta >> 12) & 0x7ff), 0xf800 | ((delta >> 1) & 0x7ff))


def encode_english(text):
    alphabet = {character: 0x80B0 + index for index, character in
                enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz')}
    alphabet.update({' ': 0x4073, '?': 0x80EA, '.': 0x80E4})
    return b''.join(alphabet[character].to_bytes(2, 'big') for character in text)


def recruit_joined_message(cjk):
    if cjk:
        charset = PLUGIN.parents[1] / 'config/charsets/us-cn-v1.1/unicode-to-tokens.json'
        tokens = json.loads(charset.read_text())
        text = b''.join(int(tokens[character][0], 16).to_bytes(2, 'big') for character in '加入了社团！')
        sources = [charset]
    else:
        text = encode_english(' joined the clan.')
        sources = []
    return text + b'\x40\x77\x40\x63\x00', sources


def prepare(reference, image, args, output, config):
    if sha(reference) != RETAIL_SHA or config['rom_base'] != BASE:
        raise ValueError('Recruit naming requires the pinned US image')
    output.mkdir(parents=True, exist_ok=False)
    opening_roster_naming = getattr(args, 'opening_roster_naming', True)
    callback = STOCK_NAME_CALLBACK
    if args.pinyin:
        pinyin_report = output.parent.parent / 'cn-module-stage/build-report.json'
        callback = int(json.loads(pinyin_report.read_text())['callback_entry'], 16)
    native_name_pointers = struct.unpack_from(f'<{NATIVE_NAME_POOL_COUNT}I', image, NATIVE_NAME_POOL_OFFSET)
    joined_message, message_sources = recruit_joined_message(args.cjk)
    header = output / 'build_bindings.h'
    header.write_text(
        f"#define STATE_ADDRESS {memory.menu_heap_end(recruit=True):#x}u\n"
        f"#define RESIDENT_END {memory.RECRUIT_RAM[1]:#x}u\n"
        f"#define FLASH_STACK_MIN {memory.FLASH_STACK_MIN:#x}u\n"
        f"#define ENDING_FILE_RETURN {BASE + ENDING_FILE_WRITE + 5:#x}u\n"
        f"#define NAME_CALLBACK {callback:#x}u\n"
        f"#define USE_PINYIN {int(args.pinyin)}\n"
        f"#define OPENING_ROSTER_NAMING {int(opening_roster_naming)}\n"
        f"#define NAME_ENCODING {'ENCODING_CN' if args.cjk else 'ENCODING_US'}\n"
        f"#define NAMES_FIRST {min(native_name_pointers):#x}u\n"
        f"#define NAMES_END {max(native_name_pointers) + 1:#x}u\n")
    with header.open('a') as bindings:
        tokens = ', '.join(f'{value:#04x}' for value in joined_message)
        bindings.write(f'static const u8 recruit_joined_suffix[] = {{{tokens}}};\n')
    source = PLUGIN / 'recruit.c'
    obj = output / 'recruit.o'
    subprocess.run([args.clang, '--target=arm-none-eabi', '-mcpu=arm7tdmi', '-mthumb',
        '-Os', '-std=c11', '-ffreestanding', '-fno-builtin', '-fno-unwind-tables',
        '-fno-asynchronous-unwind-tables', '-Wall', '-Wextra', '-Werror',
        '-fstack-usage', '-I', str(output), '-c', str(source), '-o', str(obj)], check=True)
    usage = output / 'memory-usage.bin'
    subprocess.run([args.tool_prefix + 'objcopy', '-O', 'binary', '-j', '.recruit_memory',
                    str(obj), str(usage)], check=True)
    start, resident, editor, page = struct.unpack('<4I', usage.read_bytes())
    stack_rows = [row.split('\t') for row in obj.with_suffix('.su').read_text().splitlines()]
    writers = [(int(size), kind) for site, size, kind in stack_rows if site.endswith(':write_sector')]
    if len(writers) != 1 or writers[0][1] != 'static':
        raise ValueError('Expected a single statically bounded Recruit Flash writer')
    writer_stack = writers[0][0]
    memory.check_recruit_memory(start, resident, editor, page, writer_stack)
    # Settlement constructs a dedicated heap and places its 0xc600-byte
    # scene in the first block. Leave room there for the optional keyboard.
    settlement_heap_base = 0x0200F390
    settlement_heap_bytes = 0xC640 + editor
    if settlement_heap_base + settlement_heap_bytes > start:
        raise ValueError('Settlement recruit heap overlaps resident names')
    bridge_source = PLUGIN / 'bridges.s'
    bridge_obj = output / 'bridges.o'
    subprocess.run([args.clang, '--target=arm-none-eabi', '-mcpu=arm7tdmi', '-mthumb',
                    '-c', str(bridge_source), '-o', str(bridge_obj)], check=True)
    prefix = args.tool_prefix
    script, elf = output / 'recruit.ld', output / 'recruit.elf'
    script.write_text(f'''
SECTIONS {{
    .bridge {BASE + BRIDGE:#x} : {{ *(.bridge) }}
    .dispatch_text_bridge {BASE + DISPATCH_TEXT_BRIDGE:#x} : {{ *(.dispatch_text_bridge) }}
    .commit_bridge {BASE + COMMIT_BRIDGE:#x} : {{ *(.commit_bridge) }}
    .join_notice_bridge {BASE + JOIN_NOTICE_BRIDGE:#x} : {{ *(.join_notice_bridge) }}
    .compact_roster_bridges {BASE + COMPACT_ROSTER_BRIDGES:#x} : {{ *(.compact_roster_bridges) }}
    .opening_bridge {BASE + OPENING_BRIDGE:#x} : {{ *(.opening_bridge) }}
    .text {BASE + ORIGIN:#x} : {{ *(.text*) *(.rodata*) *(.roster_compaction) }}
    .data : {{ *(.data*) }}
    .bss : {{ *(.bss*) *(COMMON) }}
    /DISCARD/ : {{ *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) *(.note*) *(.recruit_memory) }}
}}
ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == 0, "Unexpected static RAM")
ASSERT(SIZEOF(.text) <= 0x2000 && SIZEOF(.bridge) <= 52 &&
       SIZEOF(.dispatch_text_bridge) == 8 &&
       SIZEOF(.commit_bridge) == 8 && SIZEOF(.join_notice_bridge) == 8 &&
       SIZEOF(.compact_roster_bridges) == 16 && SIZEOF(.opening_bridge) <= 8, "Recruit ROM reservation")
''')
    subprocess.run([prefix + 'ld', '-T', str(script), str(obj), str(bridge_obj), '-o', str(elf)], check=True)
    symbols = {}
    for row in subprocess.check_output([prefix + 'nm', '-n', str(elf)], text=True).splitlines():
        parts = row.split()
        if len(parts) == 3:
            symbols[parts[2]] = int(parts[0], 16) | 1

    fragments = []
    def add(name, offset, data):
        old = reference[offset:offset+len(data)]
        if image[offset:offset+len(data)] != old:
            raise ValueError(f'Recruit hook conflicts at {offset:#x} ({name})')
        path = output / f'{name}.bin'
        path.write_bytes(data)
        fragments.append(dict(pin(path), kind='code', rom_offset=offset,
                              reference_sha256=sha(old)))

    sections = [('text', ORIGIN), ('bridge', BRIDGE), ('commit_bridge', COMMIT_BRIDGE),
                ('dispatch_text_bridge', DISPATCH_TEXT_BRIDGE), ('join_notice_bridge', JOIN_NOTICE_BRIDGE),
                ('compact_roster_bridges', COMPACT_ROSTER_BRIDGES)]
    if opening_roster_naming:
        sections.append(('opening_bridge', OPENING_BRIDGE))
    for section, offset in sections:
        path = output / f'{section}.object'
        subprocess.run([prefix + 'objcopy', '-O', 'binary', '-j', f'.{section}', str(elf), str(path)], check=True)
        blob = path.read_bytes()
        if not blob or reference[offset:offset+len(blob)] != b'\xff' * len(blob):
            raise ValueError(f'Recruit {section} needs an erased reservation')
        add(section, offset, blob)

    def jump(symbol):
        return struct.pack('<HHI', 0x4b00, 0x4718, symbols[symbol])

    def redirect(name, offset, symbol, original):
        if reference[offset:offset + 4] != thumb_call(offset, BASE + original):
            raise ValueError(f'Unexpected native call at {offset:#x} ({name})')
        add(name, offset, thumb_call(offset, symbols[symbol]))

    for offset in (0x70E10, 0x70F58):
        add(f'recruit-step-{offset:x}', offset, struct.pack('<I', symbols['RecruitStep']))
    if reference[0x30C30:0x30C3C] != struct.pack('<3I', settlement_heap_base, 0xC640, 0x0200F38C):
        raise ValueError('Unexpected settlement recruit heap initializer')
    add('settlement-recruit-heap', 0x30C34, struct.pack('<I', settlement_heap_bytes))
    add('flash-marker', FLASH_SIGNATURE_OFFSET, b'FLASH1M_V103' + bytes(4))
    redirect('flash-probe', FLASH_PROBE_CALL, 'IdentifyRecruitFlash', NATIVE_FLASH_ID_OFFSET)
    # The native success branch copies the roster record before this notice.
    redirect('recruit-joined-notice', 0x80876, 'ShowRecruitJoinedBridge', 0x1174C)
    redirect('recruit-dialog', RECRUIT_DIALOG_CALL, 'DialogBridge', NATIVE_DIALOG_TEXT_OFFSET)
    if opening_roster_naming:
        command = slice(OPENING_CLAN_COMMAND, OPENING_CLAN_COMMAND + 2)
        if reference[command] != b'\x18\x0b' or image[command] != reference[command]:
            raise ValueError('Unexpected opening clan name command')
        redirect('opening-clan-name', CLAN_NAME_CALL, 'ClanNameBridge', CLAN_NAME_ENTRY)
    for name, offset in UNIT_NAME_DISPLAY_CALLS:
        redirect(name, offset, 'RenderNameBridge', NATIVE_UNIT_FIELD_TEXT_OFFSET)
    # The pub's dispatch roster text callback loads unit->name directly.
    # Use the indexed load to make room for the shared field-0 renderer,
    # then branch to the same return path.
    dispatch = DISPATCH_ROSTER_NAME_OFFSET
    if reference[dispatch:dispatch + 12] != bytes.fromhex('20310918086800684fe00000'):
        raise ValueError('Unexpected native dispatch roster name reader')
    add('dispatch-roster-name', dispatch,
        struct.pack('<3H', 0x3120, 0x5808, 0x2100) +
        thumb_call(dispatch + 6, symbols['RenderNameBridge']) +
        struct.pack('<H', 0xE04E))
    # The dispatch confirmation uses a different path: a roster-name text
    # token. Keep the original ID lookup and resolve only the matched unit
    # when the token is rendered into the output buffer.
    token = ROSTER_NAME_TOKEN_OFFSET
    if reference[token:token + 8] != bytes.fromhex('1968301cfff7cefe'):
        raise ValueError('Unexpected native roster-name token writer')
    add('roster-name-token', token,
        struct.pack('<2H', 0x1C30, 0x1C19) +
        thumb_call(token + 4, symbols['DispatchNameTextBridge']))
    redirect('roster-compaction-copy', 0x8920A, 'MoveRosterRecordBridge', NATIVE_RECRUIT_COPY_OFFSET)
    for offset in ROSTER_COMPACT_CALLS:
        redirect(f'roster-compaction-{offset:x}', offset, 'CompactRosterBridge', NATIVE_ROSTER_COMPACT_OFFSET)
    for offset in (0x807D0, 0x8097E):
        redirect(f'recruit-accepted-{offset:x}', offset, 'AcceptBridge', NATIVE_RECRUIT_COPY_OFFSET)
    for offset, name in ((MENU_HEAP_ENTRY_OFFSET, 'MenuHeap'), (0x4CA00, 'MissionHeap'),
                         (0x13C064, 'SaveHeap')):
        if offset == MENU_HEAP_ENTRY_OFFSET and args.fastskip:
            continue  # Fastskip builds the same lower heap bound.
        add(name, offset, jump(name))
    if image[0x14A001] != 0:
        raise ValueError('Native empty text terminator changed')
    # Failure returns through the native scan/failure path with its success flag still zero.
    if image[0x13B41A:0x13B424] != bytes.fromhex('fff709fd0b98002823d0'):
        raise ValueError('Unexpected native save failure path')
    redirect('prepare-name-sector', 0x13B3BC, 'NameCommitBridge', 0x14224C)
    # Wrap the common serializer, including future callers and indirect calls.
    # OriginalSave replays these four PC-independent prologue instructions.
    if reference[NATIVE_SAVE_OFFSET:NATIVE_SAVE_OFFSET + 8] != bytes.fromhex('f0b557464e464546'):
        raise ValueError('Unexpected native save entry prologue')
    if image[ENDING_FILE_WRITE:ENDING_FILE_WRITE + 4] != thumb_call(ENDING_FILE_WRITE, BASE + NATIVE_SAVE_OFFSET):
        raise ValueError('Unexpected ending file transaction')
    add('recruit-save-entry', NATIVE_SAVE_OFFSET, jump('SaveFar'))
    for offset in LOAD_CALLS:
        redirect(f'recruit-load-{offset:x}', offset, 'LoadBridge', NATIVE_LOAD_OFFSET)

    manifest = output / 'extension.json'
    manifest.write_text(json.dumps(dict(schema='build-extension-v1', reference_sha256=RETAIL_SHA,
        sources=[pin(path) for path in (PLUGIN / 'build.py', PLUGIN / 'native.h',
                                        source, bridge_source, *message_sources, Path(memory.__file__), header)],
        fragments=fragments), indent=2) + '\n')
    return manifest, dict(id='recruit_rename', rom_origin=ORIGIN, bridge=BRIDGE,
                          language='cn' if args.cjk else 'us',
                          keyboard='pinyin' if args.pinyin else 'native',
                          flash_capacity=131072, extension_offset=65536,
                          ram_reservation=memory.RECRUIT_RAM, resident_bytes=resident,
                          editor_heap_request_bytes=editor, flash_page_bytes=page,
                          flash_writer_stack_bytes=writer_stack, menu_heap_end=start,
                          startup_flash_probe=FLASH_PROBE_CALL,
                          opening_roster_naming=opening_roster_naming,
                          symbols={name: hex(address) for name, address in symbols.items()})
