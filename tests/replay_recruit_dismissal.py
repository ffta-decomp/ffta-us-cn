"""Replay formation dismissal and cold-load the surviving recruits' aliases."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import subprocess

from replay_recruit_save_slots import companion_page

FIRST_UNIT = 0x02000080
ALIASES = 0x0203F810
ROM_NAME_RENDERER = 0x0836D370
UNIT_BYTES = 264
ALIAS_BYTES = 24
UNIT_COUNT = 24


def input_keys(key, delay):
    return [f"run 3 {key:x}", f"run {delay} 0"]


def select_unit(index):
    return input_keys(0x80, 26) * (index // 4) + input_keys(0x10, 26) * (index % 4)


def run(args, folder, source, commands, phase):
    battery = folder / (phase + ".sav")
    battery.write_bytes(source)
    keys = "\n".join([*commands, "quit", ""])
    (folder / (phase + ".keys")).write_text(keys)
    completed = subprocess.run([args.probe, args.rom, battery], input=keys,
                               text=True, check=True, capture_output=True, timeout=60)
    (folder / (phase + ".log")).write_text(completed.stdout + completed.stderr)
    return completed.stdout


def fields(folder, tag):
    return [f"dump {FIRST_UNIT:x} {UNIT_BYTES * UNIT_COUNT:x} {folder}/{tag}.roster",
            f"dump {ALIASES:x} {ALIAS_BYTES * UNIT_COUNT:x} {folder}/{tag}.aliases"]


def expect_removed(roster, index):
    return roster[:index] + roster[index + 1:] + [bytes(len(roster[index]))]


def blocks(path, size):
    raw = path.read_bytes()
    assert len(raw) == size * UNIT_COUNT, path
    return [raw[at:at + size] for at in range(0, len(raw), size)]


def case(args, boot, source, name, index, cancel):
    folder = args.out / name
    folder.mkdir(parents=True, exist_ok=False)
    formation = [*boot, *fields(folder, "before"), *select_unit(index),
                 *input_keys(1, 45), "run 30 0", *input_keys(0x80, 30) * 3,
                 *input_keys(1, 70), f"shot {folder}/offer.ppm"]
    leave = [*input_keys(0x20, 20)] if not cancel else []
    leave += [*input_keys(1, 85), *input_keys(1, 100) * 2, *fields(folder, "after")]
    save = [*input_keys(2, 65) * 2, *input_keys(8, 55),
            *input_keys(0x80, 16) * 2, *input_keys(1, 65),
            *input_keys(1, 95) * 2, *input_keys(0x20, 18),
            "watch 0813b0d4", *input_keys(1, 180),
            f"save {folder}/committed.sav"]
    log = run(args, folder, source, formation + leave + ([] if cancel else save), "formation")
    original_units = blocks(folder / "before.roster", UNIT_BYTES)
    original_aliases = blocks(folder / "before.aliases", ALIAS_BYTES)
    assert {i for i, row in enumerate(original_aliases) if row[4]} >= {13, 14}
    assert original_units[index][4] == 1
    if cancel:
        assert blocks(folder / "after.roster", UNIT_BYTES) == original_units
        assert blocks(folder / "after.aliases", ALIAS_BYTES) == original_aliases
        return
    after_units = blocks(folder / "after.roster", UNIT_BYTES)
    after_aliases = blocks(folder / "after.aliases", ALIAS_BYTES)
    # Native dismissal can unequip the departing unit. Compare all retained
    # roster identities and every byte of the companion name records.
    assert [row[:8] for row in after_units] == [row[:8] for row in expect_removed(original_units, index)]
    assert after_aliases == expect_removed(original_aliases, index)
    assert "0813b0d4 lr=0813997f" in log, "native world save did not run"
    committed = (folder / "committed.sav").read_bytes()
    page = companion_page(committed, 0)
    assert len(committed) == 131072 and committed[page + 16:page + 592] == b"".join(after_aliases)
    survivor = next(i for i, row in enumerate(after_aliases) if row[4])
    unit = FIRST_UNIT + UNIT_BYTES * survivor
    name_pointer = ALIASES + ALIAS_BYTES * survivor + 4
    cold_log = run(args, folder, committed, [*boot, *fields(folder, "cold"),
                   *select_unit(survivor), f"shot {folder}/cold.ppm",
                   f"call {ROM_NAME_RENDERER:08x} {unit:08x} 0"], "cold")
    assert f"result={name_pointer:08x}" in cold_log
    assert blocks(folder / "cold.aliases", ALIAS_BYTES) == after_aliases


def main():
    parser = ArgumentParser(description=__doc__)
    for field in ("probe", "rom", "save", "boot-keys", "out"):
        parser.add_argument("--" + field, type=lambda path: Path(path).resolve(), required=True)
    args = parser.parse_args()
    boot = [line for line in args.boot_keys.read_text().splitlines() if line.startswith("run ")]
    source = args.save.read_bytes()
    cases = {"earlier-unnamed": (7, False), "named-middle": (13, False),
             "named-tail": (14, False), "cancel": (7, True)}
    for name, (index, cancel) in cases.items():
        case(args, boot, source, name, index, cancel)
        print("PASS", name, flush=True)
    report = {"rom_sha256": sha256(args.rom.read_bytes()).hexdigest(),
              "input_sav_sha256": sha256(source).hexdigest(), "cases": list(cases)}
    (args.out / "result.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
