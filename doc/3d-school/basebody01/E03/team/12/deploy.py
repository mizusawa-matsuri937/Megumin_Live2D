"""Install only the E03 viewer shell. Content is supplied separately via art/data.js."""
from pathlib import Path
import argparse
import hashlib
import json

HERE = Path(__file__).resolve().parent
TARGET = HERE.parents[1]
FILES = ("index.html", "art/review.css", "art/gallery.js", "art/review.js", "art/viewer-emblem.svg")


def deploy(check=False):
    if TARGET.name != "E03" or HERE.relative_to(TARGET).as_posix() != "team/12":
        raise RuntimeError("This installer must be located in E03/team/12.")
    checksums = {}
    for name in FILES:
        source = HERE / name
        destination = TARGET / name
        if not destination.resolve().is_relative_to(TARGET) or destination.is_symlink():
            raise ValueError(f"Unsafe destination {name}")
        body = source.read_bytes()
        if not check and (not destination.exists() or destination.read_bytes() != body):
            destination.parent.mkdir(exist_ok=True)
            temporary = destination.with_suffix(destination.suffix + ".e03tmp")
            if temporary.is_symlink() or temporary.exists():
                raise RuntimeError(f"Check existing staging file before retrying: {temporary}")
            temporary.write_bytes(body)
            temporary.replace(destination)
        if not destination.is_file() or destination.read_bytes() != body:
            raise ValueError(f"Missing or outdated viewer file: {name}")
        checksums[name] = hashlib.sha256(body).hexdigest()
    return checksums


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="E03 离线验收页，仅部署页面框架及查看器代码")
    ap.add_argument("--check", action="store_true", help="仅验证已部署文件")
    print(json.dumps(deploy(ap.parse_args().check), indent=2))
