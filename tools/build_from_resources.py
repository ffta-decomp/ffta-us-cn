"""Rebuild a published FFTA US CN edition from local release resources."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from ips_patch import apply_patch, encode_patch
from localized_ui import install_reloads

ROOT = Path(__file__).resolve().parents[1]
RESOURCE = ROOT / "resource"
PLAN = json.loads((ROOT / "config/release-resources.json").read_text())


def check(data, digest, label):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {label}")
    return data


def load(name):
    path = RESOURCE / name
    if not path.is_file():
        raise ValueError(
            f"Missing {path}. Download resource.zip from "
            f"https://github.com/ffta-decomp/ffta-us-cn/releases/tag/{PLAN['tag']} "
            "and extract it at the repository root"
        )
    return check(path.read_bytes(), PLAN["files"][name], name)


def with_titles(image):
    sys.path.insert(0, str(ROOT))
    from engine.menu_titles.build import install_titles

    try:
        art, laws = (load(name) for name in PLAN["menu"])
        result = bytearray(apply_patch(image, laws))
        install_titles(result, art)
        return bytes(result)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(
            f"10px menu build failed: {exc}. Restore the matching resources and "
            "ARM tools or explicitly pass --no-menu-titles."
        ) from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retail", required=True, type=Path)
    parser.add_argument("--edition", choices=sorted(PLAN["editions"]), required=True)
    parser.add_argument(
        "--menu-titles", action=argparse.BooleanOptionalAction, default=True
    )
    parser.add_argument(
        "--ips", action="store_true", help="Write a standalone IPS instead of a ROM"
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "build", help="Output directory"
    )
    parser.add_argument(
        "--development-menu",
        action="store_true",
        help="Allow a locally modified menu binary after verifying all inputs",
    )
    args = parser.parse_args()
    if args.development_menu and not args.menu_titles:
        parser.error("--development-menu requires enabled menu titles")
    edition = PLAN["editions"][args.edition]
    try:
        layers = [load(PLAN["translation"]), *(load(n) for n in edition["layers"])]
        retail = check(args.retail.read_bytes(), PLAN["retail"], "US retail ROM")
        result = retail
        for layer in layers:
            result = apply_patch(result, layer)
        result = install_reloads(result)
        stamp = edition["build_id"].encode("ascii") + b"\0"
        if len(stamp) > 32 or result[-32:] != b"\xff" * 32:
            raise ValueError("Invalid or occupied build identifier field")
        result = result[:-32] + stamp.ljust(32, b"\xff")
        check(result, edition["native"], "base edition")
        if args.menu_titles:
            result = with_titles(result)
            if not args.development_menu:
                check(result, edition["raised"], "compiled menu ROM")
        variant = "raised" if args.menu_titles else "native"
        if args.development_menu:
            variant = "development"
            print(
                "Custom menu build. Release ROM digest not enforced.", file=sys.stderr
            )
        data = encode_patch(retail, result) if args.ips else result
        if args.ips and apply_patch(retail, data) != result:
            raise ValueError("IPS round trip failed")
        suffix = "ips" if args.ips else "gba"
        dest = args.output / f"FFTA-{PLAN['version']}-{args.edition}-{variant}.{suffix}"
        args.output.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(data)
        print(dest, hashlib.sha256(data).hexdigest())
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
