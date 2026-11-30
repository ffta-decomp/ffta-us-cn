"""Replay pub dispatch and native mission recruitment on the SC pinyin test ROM."""
import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
from pathlib import Path

INPUTS = Path(__file__).with_name("recruit_inputs")
# Native mission IDs, expected race, and optional RNG seed for conditional offers.
MISSIONS = {
    120: (3, None), 123: (1, None), 124: (2, None), 125: (3, None),
    126: (4, None), 127: (5, None), 28: (1, 8), 29: (5, 1),
    30: (2, 1), 31: (3, 1), 32: (4, 1),
}
ALIAS_TEXT = bytes.fromhex("8570822c")
DISPATCH_SHOTS = {
    "member": "ce0332b5e71064c973767c11f74148ae5ab887d7ffb1bb44126654df313f56ae",
    "contract": "3ec7eed9148de1b405f97fadcd41e3386a55c4cdb9cc2c99e2e9aec53d06051f",
}
ARCHER_JOINED = {
    False: "8416a27574f1033680390895e7eeab516d9271963df1ea2f5917b50e3055382b",
    True: "45f010f1ff06898182bace6b17cc61b8438840b9a4463f8428f507515c4f0760",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replay(args, work, battery, commands, stage):
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(battery, work / "scratch.sav")
    script = "\n".join([*commands, "quit", ""])
    (work / f"{stage}.keys").write_text(script)
    with (work / f"{stage}.log").open("w") as log:
        subprocess.run([args.probe, args.rom, "scratch.sav"], cwd=work, input=script,
                       text=True, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    return (work / f"{stage}.log").read_text()


def keys(name):
    return [line + ".ppm" if line.startswith("shot ") else line
            for line in (INPUTS / name).read_text().splitlines()]


def check(value, reason):
    if not value:
        raise ValueError(reason)


def companion_identity(folder, name_pool):
    unit = (folder / "companion.bin").read_bytes()
    alias = (folder / "companion-alias.bin").read_bytes()
    canonical, = struct.unpack_from("<I", unit)
    name_id, = struct.unpack_from("<H", alias)
    check(1 <= name_id <= len(name_pool) and name_pool[name_id - 1] == canonical,
          f"{folder.name} alias original name")
    check(unit[4] == 1 and alias[2] == unit[6], f"{folder.name} alias unit identity")
    check(alias[4:] == bytes.fromhex("80b0") + bytes(18), f"{folder.name} alias is not A")
    return unit, alias


def recruit(args, mission, race, seed, keep, boot):
    work = args.out / f"{mission}-{'keep' if keep else 'rename'}"
    commands = [f"poke16 02002c30 {mission:x}", "run 5 1", "run 17 0"]
    if seed is not None:
        commands.append(f"poke32 030034b0 {seed:x}")
    commands += ["watch 080488e8", "watch 080c9eb6", "watch 080d29c2", "run 12 0",
                 "clear", "run 221 0", "dump 02002fc4 8 candidate.bin", "shot editor.ppm",
                 "watch 080807d0", "watch 08007170"]
    commands += ["shot native-attributes.ppm", "run 2 1", "run 55 0",
                 "shot offer-confirmation.ppm", "dump 02000de8 8 vacant.bin",
                 "run 2 1", "run 100 0", "shot keyboard-after-yes.ppm",
                 "dump 02000de8 8 joined-before-naming.bin",
                 "dump 0203f948 18 alias-before-naming.bin"]
    if keep:
        commands += ["run 2 4", "run 100 0"]
    else:
        commands += keys("name-zhaoyun.keys")
    commands += ["shot k-joined.ppm"]
    commands += ["clear", "dump 02000de8 8 accepted.bin", "dump 0203f948 18 alias.bin",
                 "call 0813b0d4 0 02000000", "save written.sav"]
    work.mkdir(parents=True, exist_ok=True)
    # The probe tokenizes filenames on whitespace. Use a local fixture name.
    shutil.copyfile(args.state, work / "fixture.ss1")
    log = replay(args, work, args.save, ["loadstate fixture.ss1", *commands], "settlement")
    check("call 0813b0d4 result=00000001 pc=08010000" in log, "native File 1 write")
    if args.check_standard_frames and mission == 123:
        check(digest(work / "k-joined.ppm") == ARCHER_JOINED[keep], "archer join notice")
    check(re.search(fr"080488e8 lr=\w+ args={mission:08x} 02002fc4", log), "mission entry")
    check(re.search(r"080c9eb6 .*r6=02002fc4", log), "native name initialization")
    check(re.search(r"080d29c2 lr=\w+ args=00000001", log), "missing offer")
    check(re.search(r"080807d0 lr=\w+ args=02000de8 02002fc4 00000108", log), "roster copy")
    check(re.search(r"08007170 lr=\w+ args=0200f390 0201b9b0", log), "editor heap release")
    unit = (work / "candidate.bin").read_bytes()
    alias = (work / "alias.bin").read_bytes()
    native = int.from_bytes(unit[:4], "little")
    check(unit[4] == 1 and unit[6] == race and 0x08000000 <= native < 0x0A000000,
          f"invalid recruit {unit.hex()}")
    check((work / "vacant.bin").read_bytes() == bytes(8), "unconfirmed candidate reached the roster")
    check((work / "joined-before-naming.bin").read_bytes() == unit, "keyboard opened before the roster copy")
    check((work / "alias-before-naming.bin").read_bytes() == bytes(24), "alias set before naming")
    check(unit == (work / "accepted.bin").read_bytes(), "roster identity")
    if keep:
        check(alias == bytes(24), "SELECT must keep the native name")
    else:
        check(alias[2:4] == bytes([race, 0]) and alias[4:] == ALIAS_TEXT + bytes(16),
              f"incorrect alias {alias.hex()}")
    cold = replay(args, work, work / "written.sav", [*boot, "dump 02000de8 8 loaded.bin",
                  "dump 0203f948 18 loaded-alias.bin", "call 0836d370 02000de8 0"], "cold")
    check((work / "loaded.bin").read_bytes() == unit, "cold roster identity")
    check((work / "loaded-alias.bin").read_bytes() == alias, "cold alias")
    pointer = native if keep else 0x0203F94C
    check(f"call 0836d370 result={pointer:08x} pc=08010000" in cold, "cold display name")
    return dict(mission=mission, race=race, keep=keep, seed=seed, canonical=hex(native),
                alias=alias.hex(), cold_display=hex(pointer), battery_sha256=digest(work / "written.sav"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("probe", "rom", "save", "state", "starter-state", "dispatch-save", "out"):
        parser.add_argument("--" + option, type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--check-standard-frames", action="store_true",
                        help="Compare screenshots against the 1.0.2 standard edition")
    args = parser.parse_args()
    dispatch = keys("pub-dispatch.keys")
    boot = dispatch[:dispatch.index("run 218 0") + 1]
    starter = args.out / "starter"
    starter.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.starter_state, starter / "starter.ss1")
    identity = ["dump 02000290 8 companion.bin", "dump 0203f840 18 companion-alias.bin"]
    replay(args, starter, args.dispatch_save, ["loadstate starter.ss1", "dump 0203f840 18 before.bin",
           *keys("starting-companion.keys"), *identity], "opening")
    check((starter / "before.bin").read_bytes() == bytes(24), "starter already named")
    folder = args.out / "dispatch"
    dispatch_log = replay(args, folder, args.dispatch_save,
                          ["watch 0805fe02", "watch 08018c24", *dispatch, *identity], "dispatch")
    name_pool = struct.unpack_from("<725I", args.rom.read_bytes(), 0x5680DC)
    created = companion_identity(starter, name_pool)
    dispatched = companion_identity(folder, name_pool)
    check(created[0][4:] == dispatched[0][4:] and created[1][2:] == dispatched[1][2:],
          "dispatch companion attributes or displayed name changed")
    if args.check_standard_frames:
        check(created == dispatched, "standard dispatch fixture used a different companion")
    check(re.search(r"0805fe02 .*args=0203f844 ", dispatch_log), "dispatch roster did not resolve A")
    check(re.search(r"08018c24 .*args=[0-9a-f]{8} 0203f844 ", dispatch_log),
          "dispatch contract did not append A")
    dispatch_frames = {shot: digest(folder / (shot + ".ppm")) for shot in DISPATCH_SHOTS}
    if args.check_standard_frames:
        check(dispatch_frames == DISPATCH_SHOTS, "dispatch screenshot mismatch")
    receipt = {k: digest(getattr(args, k)) for k in ("rom", "state", "starter_state", "save", "dispatch_save")}
    receipt.update(dispatch=dispatch_frames, recruitment=[])
    for mission, (race, seed) in MISSIONS.items():
        for keep in ([False, True] if mission == 123 else [False]):
            receipt["recruitment"].append(recruit(args, mission, race, seed, keep, boot))
            print(f"PASS mission {mission}, race {race}, keep={keep}", flush=True)
    (args.out / "result.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
