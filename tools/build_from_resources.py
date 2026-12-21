"""Rebuild a published FFTA US CN edition from local release resources."""
import argparse
import hashlib
import json
from pathlib import Path

from ips_patch import apply_patch, encode_patch

ROOT = Path(__file__).resolve().parents[1]
RESOURCE = ROOT / "resource"
PLAN = json.loads((ROOT / "config/release-resources.json").read_text())


def check(data, digest, label):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {label}")
    return data


def load_layers(edition, menu):
    names = edition["layers"] + ([edition["menu"]] if menu else [])
    for name in names:
        path = RESOURCE / name
        if not path.is_file():
            raise ValueError(
                f"Missing {path}. Download resource.zip from "
                f"https://github.com/ffta-decomp/ffta-us-cn/releases/tag/{PLAN['tag']} "
                "and extract it at the repository root (resource/, no version subdirectory)."
            )
        yield check(path.read_bytes(), PLAN["files"][name], name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retail", required=True, type=Path)
    parser.add_argument("--edition", choices=sorted(PLAN["editions"]), required=True)
    parser.add_argument("--menu-titles", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--ips", action="store_true", help="Write a standalone IPS instead of a ROM")
    parser.add_argument("--output", type=Path, default=ROOT / "build", help="Output directory")
    args = parser.parse_args()
    edition = PLAN["editions"][args.edition]
    try:
        layers = list(load_layers(edition, args.menu_titles))
        retail = check(args.retail.read_bytes(), PLAN["retail"], "US retail ROM")
        result = retail
        for layer in layers:
            result = apply_patch(result, layer)
        variant = "raised" if args.menu_titles else "native"
        check(result, edition[variant], "output ROM")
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
