"""Build a reproducible, locally verified release without uploading anything."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

from manage import ROOT, SKILLS, check, digest

VERSION = "1.1.0"


def payload(root):
    check(root)
    names = ["README.md"]
    for folder in ["scripts", "principles", "tests"] + ["skills/" + n for n in SKILLS]:
        for name in digest(root / folder):
            relative = folder + "/" + name
            if Path(name).suffix not in {".py", ".json", ".md", ".yaml"}:
                raise ValueError("未识别的发布文件 " + relative)
            names.append(relative)
    files = {n: (root / n).read_bytes() for n in sorted(names)}
    versions = {}
    for name in SKILLS:
        body = files[f"skills/{name}/SKILL.md"].decode()
        versions[name] = re.search(r'(?m)^  version: "([0-9.]+)"$', body).group(1)
    manifest = {"version": VERSION, "skills": versions,
                "sha256": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}
    files["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    return files


def build(output, root=ROOT):
    files = payload(root)
    output.mkdir(parents=True, exist_ok=True)
    name = "mobile-engineering-" + VERSION + ".zip"
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        archive = Path(tmp) / name
        with zipfile.ZipFile(archive, "w") as z:
            for path, data in files.items():
                z.writestr(zipfile.ZipInfo(path), data, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(archive) as z:
            if z.namelist() != list(files) or any(z.read(p) != data for p, data in files.items()):
                raise ValueError("压缩内容与源文件不一致")
            z.extractall(Path(tmp) / "unpacked")
        unpacked = Path(tmp) / "unpacked"
        subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                       cwd=unpacked, check=True)
        sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksum = Path(tmp) / (name + ".sha256")
        checksum.write_text(sha + "  " + name + "\n")
        for src in (archive, checksum):
            dest = output / src.name
            if dest.is_symlink() or (dest.exists() and dest.read_bytes() != src.read_bytes()):
                raise ValueError(f"同版本文件不同，请选择空目录或升版 {dest}")
        for src in (archive, checksum):
            if not (output / src.name).exists():
                src.rename(output / src.name)
        return output / name, sha


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    print(*build(args.output))
