"""Exercise both editions, optional assets and fail-closed menu builds."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retail", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((ROOT / "config/release-resources.json").read_text())
    with TemporaryDirectory() as folder:
        work = Path(folder).resolve()
        for name in (
            "config/release-resources.json",
            "tools/ips_patch.py",
            "tools/localized_ui.py",
            "tools/build_from_resources.py",
            "engine/menu_titles/build.py",
            "engine/menu_titles/windows.c",
            "engine/menu_titles/signatures.h",
        ):
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, work / name)
        for name in plan["files"]:
            if name.endswith((".ips", ".4bpp")):
                (work / "resource").mkdir(exist_ok=True)
                shutil.copyfile(ROOT / "resource" / name, work / "resource" / name)

        def run(edition, enabled=True, error=None, tools=True):
            cmd = [
                sys.executable,
                "-B",
                "tools/build_from_resources.py",
                "--retail",
                str(args.retail.resolve()),
                "--edition",
                edition,
            ]
            if not enabled:
                cmd.append("--no-menu-titles")
            env = os.environ.copy()
            env.pop("PYTHONPATH", None)
            env.pop("FFTA_DECOMP_ROOT", None)
            if not tools:
                env["PATH"] = str(work / "no-tools")
            result = subprocess.run(
                cmd, cwd=work, env=env, capture_output=True, text=True
            )
            variant = "raised" if enabled else "native"
            dest = work / "build" / f"FFTA-{plan['version']}-{edition}-{variant}.gba"
            if error:
                if (
                    result.returncode == 0
                    or error not in result.stderr
                    or dest.exists()
                ):
                    raise RuntimeError(f"Expected failure for {error}: {result.stderr}")
                return
            result.check_returncode()
            if (
                hashlib.sha256(dest.read_bytes()).hexdigest()
                != plan["editions"][edition][variant]
            ):
                raise ValueError(f"Unexpected {edition} {variant} output")
            dest.unlink()

        for edition in plan["editions"]:
            run(edition)
        for name in plan["menu"]:
            path = work / "resource" / name
            original = path.read_bytes()
            path.unlink()
            run("Clean", error="Missing " + str(path))
            run("Plus", enabled=False, tools=False)
            path.write_bytes(original[:-1])
            run("Clean", error="SHA-256 mismatch for " + name)
            path.write_bytes(original)
        run("Clean", tools=False, error="--no-menu-titles")
        for name in plan["menu"]:
            (work / "resource" / name).unlink()
        for edition in plan["editions"]:
            run(edition, enabled=False, tools=False)
        (work / "resource" / plan["translation"]).unlink()
        run("Clean", enabled=False, error="Missing ")
        print(
            "PASS: both editions, native and raised, missing or damaged resources, missing tools"
        )


if __name__ == "__main__":
    main()
