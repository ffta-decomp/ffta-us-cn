# Recruit naming

Enable the plugin with `tools/build.py --enable-recruit-rename`. The stock US
build uses `--disable-cjk --disable-author --enable-recruit-rename` and needs
only the retail ROM input. The CN build uses the native keyboard when built
with `--disable-pinyin` and the pinyin keyboard when pinyin is enabled.

During regular post-mission recruitment, inspect the candidate's job,
equipment and stats, then choose Yes or No in the native offer. After Yes,
the native scene adds the recruit, then the editor opens with their original
name and portrait. Press START to confirm the draft or SELECT to keep the
original name. While a pinyin spelling is in progress, SELECT pages through
candidates and START waits for a candidate selection. After the keyboard
closes, the scene shows the joined notice. Choosing No skips naming.

After naming the clan in the opening story, the game offers to name each
ordinary starting companion in order. Named story characters retain
their original names. Press START and choose Yes to accept
the name, choose No to continue editing, or press SELECT to keep the original.
The queue reuses the native keyboard and graphics with its own name buffer,
confirmation, and cleanup. Use
`--disable-opening-roster-naming` to skip this queue and keep regular recruit
naming available.

## Memory

The plugin reserves 1,024 bytes of cold-cleared EWRAM at
`[0x0203F800, 0x0203FC00)` for name records, the lookup cache and session
bookkeeping. The builder reads the structure size from the ARM object and
reports actual use separately from the reservation.

The post-mission editor requests 108,692 bytes from the scene heap for its
session, graphics backup and private editor pool. It restores the scene
buffers and frees that allocation when the editor closes. If it cannot get
the workspace, recruitment proceeds with the original name.

Mission settlement creates a separate heap at `0x0200F390` and allocates
the native 0xC600-byte scene first. The ordinary menu heap handle lies inside
that scene. For this path the builder adds the compiled editor request to the
native 0xC640-byte heap and checks the end against the resident name block.
The editor verifies the settlement handle and first allocation before using
that heap. Closing the keyboard frees the workspace on the same heap.

The pub dispatch roster and contract text resolve the selected unit's alias
at display time. Matching mission tokens and generating recruits still use
the original name pool.

To replay the two pub screens and native mission settlement on the SC pinyin
build, supply the private regression fixtures and the interactive mGBA probe:

```sh
python3 tests/replay_recruit_settlement.py --probe /path/to/probe \
  --rom /path/to/candidate.gba --save herb-source.sav --state before-settlement.ss1 \
  --starter-state starter.ss1 --dispatch-save dispatch-renamed.sav --out /path/to/replay-output
```

The dispatch fixture transfers a starting companion and the alias accepted
in the opening into a battery save with an available dispatch contract. The
replay also types the name on the opening keyboard and verifies that the
the same unit attributes and custom name in both fixtures. Each alias must
match its unit’s original name and race. Add
`--check-standard-frames` when replaying the standard 1.0.2 presentation
profile to check the dispatch and archer join screenshots by hash. The
settlement fixture starts after the final KO. The replay sets the pending
mission ID and, for conditional offers, the RNG seed. Native code generates,
names and admits each recruit. The probe calls the game's File 1 save routine
and boots a fresh emulator from the resulting battery for every case.

The opening queue reuses the native keyboard and frees each set of editor
buffers before starting the next companion. Its own close path keeps the
generated roster's native name IDs so each confirmed alias stays bound to its
slot. The last editor frees the task.

The name-save extension builds its 4 KiB sector image on the IWRAM stack only
during a synchronous Flash write. It checks the live stack address before
reserving the sector. The build checks the compiler's static writer frame
against the guarded stack budget with a further 512 bytes for nested Flash calls.

Use a copy of your battery save. With this plugin, mGBA expands a 64 KiB
save to 128 KiB at boot under default settings. The first bank is preserved,
the added bank is erased, and existing 128 KiB saves retain both banks.
For VBA-M, expand a 64 KiB save before importing it. If your emulator
still selects 64 KiB, set its cartridge override to Flash 1 Mbit.

```sh
python3 engine/recruit_rename/migrate_save.py original.sav recruit.sav
```

Manual migration copies all 65,536 original bytes and appends an erased bank.
The game still writes and verifies progress in bank 0. If the startup probe
finds only fixed-capacity 64 KiB Flash, that configuration is unsupported.
The ROM retains game code `AFXE` and advertises `FLASH1M_V103`.
To roll back, use the original ROM and your 64 KiB backup. A copy of the
current save's first 65,536 bytes carries the current native progress and
restores recruits to their original names.

Both companion keyboards accept at most eight committed glyphs within the
native 87-pixel width. The ninth measurement cell is reserved. On confirmation
the plugin copies the committed cells and adds its own zero terminator. On
load, a malformed record falls back to the unit's original name individually.

All native calls to the save serializer pass through the same entry hook.
Regular saves, battle suspend and mission snapshots take aliases from the
active party, filtered by the submitted roster before native reference
encoding. The ending instead rereads and updates the selected file. It
carries that file’s verified companion page forward with the new sequence
and checksum, including legacy names and reserved bytes. Overwriting a file
from a party without aliases clears the destination’s names while carrying
its reserved bytes forward. A file without saved aliases receives an empty,
checksummed companion block, including on its first save.

Before the native writer publishes the slot header in bank 0, the plugin writes
and verifies the matching name block in bank 1. A failed name write returns
through the native save-error path. The primary location mirrors the native
header sector. If that location still holds the last committed name block, the
next block uses the second sector of the new slot allocation and carries an
alternate-location marker. The loader recognizes existing primary blocks and
checks both locations against the native save.

Each regular slot and the native battle suspend slot independently owns one
4,096-byte page in bank 1. Offsets 0x000–0xBFF are reserved for names. The
current header and 24 records occupy 592 bytes, leaving 2,480 bytes for name
extensions. Regular slots also reserve the full trailing 1,024 bytes. The
suspend slot uses the first 12 bytes of that tail for an optional pending
message owner (NMR1, one-based physical roster slot, original name ID, race
and checksum), leaving 1,012 bytes. When native sectors rotate, a verified
prior page for the same logical slot supplies its unowned bytes. A fresh
slot starts with erased bytes. Keep existing offsets stable when extending
the format.

For legacy suspend images that stored an alias buffer address as a battle
message argument, the loader recognizes exact alias record starts, recovers
the original name from the restored unit, then applies a validated alias if
available. New suspend saves store the native text reference in bank 0. A
suspend with only bank 0 can resume that message with the original name.
Name-table entries can be shared by multiple units; the message owner is
recorded only when the actual slot is known.
The native sequence and checksum identify the exact save, and a separate CRC
covers the name records.

## Roster and dispatch names

The plugin resolves a unit's display name from its physical slot in the
24-record roster. Each slot has one 24-byte alias record with the original
name ID, race, encoding and custom name. The renderer checks the original
name and race and uses the alias if it can display its encoding. Physical
slots distinguish recruits with identical original names and races.

When a unit leaves the clan, the native roster compactor at `0x080891BC`
moves later occupied records forward to fill gaps. The hook at `0x0808920A`
follows each native copy. It validates the source alias against its unit,
copies it to the destination, and clears the source. After compaction, the
wrapper clears the aliases of all empty roster slots and refreshes the name
cache. This covers departure of the last unit, which requires no copy.
Recruitment clears the destination alias before opening the editor. Keeping
the original name therefore leaves a reused slot's alias empty.

Dismissal updates the in-memory records immediately. The next successful
game save commits the remaining names in the existing bank-1 companion
format, so an intact 128 KiB save can be carried forward. A save overwritten
by an older build after the names disappeared needs a pre-dismissal backup
to recover those names.

The formation, deployment, battle and unit detail cards and the battle turn
order use the same resolved name. The joined notice uses the accepted draft.
Fixed-name units are outside the ordinary recruitment flow. The optional
opening naming flow uses its own editor sequence. Native unit identifiers,
protagonist naming and clan naming retain their original behavior.
Names using the shared Latin letters and digits display in both ROMs. Other
names remain in the save and display in the build whose font they use. The
other build displays the recruit's original name.

When adding a display hook, trace selector 0 of `ReadUnitField` to its consumer.
The turn order stores native unit pointers in `StoreBattleTurnOrderInContext`
and resolves their text in `ResolveSelectionRecordLabel`. Route the latter
through `RenderNameBridge`. Keep native name references in state records such
as `PackBattleUnitStateValues`. The battle message queue also needs native
references, since the shared text argument can persist in the save image.
The build checks the original call instruction and patch conflicts for each
entry in `UNIT_NAME_DISPLAY_CALLS`.

## Dismissal and slot-reuse regression

The standard CN 1.0.2 release was replayed in mGBA with a populated 128 KiB
save. The dismissal suite checks removal before named recruits, removal of
a named recruit in the middle or at the tail, and cancellation. It also
covers two recruits with the same original name and race. The suite compares
the surviving roster and alias records before dismissal, after the native
save, and after a fresh emulator process loads the save.

```sh
python3 tests/replay_recruit_dismissal.py --probe /path/to/probe \
  --rom /path/to/candidate.gba --save /path/to/fixture.sav \
  --boot-keys /path/to/formation.keys --out /path/to/replay-output
```

The slot-reuse replay continued from the dismissal save into another mission.
Enemy HP and the pending mission ID were set in the fixture for a quick
victory and a deterministic recruit offer. The game accepted the candidate
into the vacated slot through its normal recruitment UI. After an in-game
save and cold load, both existing aliases survived in the rename and
keep-original cases. The new unit displayed its chosen alias or its own
original name, respectively.

For testing, use a copy of a real late-game battery save with an empty roster
slot. The controlled mGBA fixture enters the existing recruit scene with a
native candidate produced at `0x080d241c`. It stages the scene's native buffer
and free-slot pointer, then uses Game Boy Advance buttons for naming,
recruitment, the System save menu and cold load.
