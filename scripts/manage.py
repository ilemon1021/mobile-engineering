"""Build, verify and install the mobile engineering bundle (Python 3.9+)."""
import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = {
    "mobile-engineering": ("scope",),
    "mobile-investigate": ("scope", "evidence"),
    "mobile-bug-fix": ("scope", "evidence", "verify"),
    "mobile-architect": ("scope", "evidence"),
    "mobile-code-review": ("scope", "evidence"),
    "mobile-swarm": ("scope", "evidence"),
    "mobile-performance": ("scope", "evidence", "verify"),
    "mobile-refactor": ("scope", "evidence", "verify"),
    "mobile-feature-delivery": (),
    "mobile-blast-radius": ("scope", "evidence"),
    "mobile-verify": ("scope", "verify"),
    "mobile-cross-platform": ("scope", "evidence"),
}


def digest(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"需要普通目录 {path}")
    hashes = {}
    for file in sorted(path.rglob("*")):
        if file.is_symlink():
            raise ValueError(f"发现符号链接 {file}")
        if file.name == ".DS_Store" or "__pycache__" in file.parts:
            continue
        if file.is_file():
            hashes[str(file.relative_to(path))] = hashlib.sha256(file.read_bytes()).hexdigest()
    return hashes


def check(root=ROOT):
    for name, principles in SKILLS.items():
        path = root / "skills" / name
        digest(path)
        body = (path / "SKILL.md").read_text()
        ui = (path / "agents/openai.yaml").read_text()
        version = {"mobile-feature-delivery": "1.9.0", "mobile-engineering": "1.0.0",
                   "mobile-architect": "0.2.0",
                   "mobile-bug-fix": "0.2.0"}.get(name, "0.1.0")
        if (f"name: {name}\n" not in body or f'version: "{version}"' not in body
                or "$" + name not in ui):
            raise ValueError(f"元数据不一致 {name}")
        if name == "mobile-feature-delivery":
            metadata = (path / "provenance/skill-metadata.yaml").read_text()
            header = body.partition("---")[2].partition("---")[0].splitlines()
            if (not metadata.strip() or not set(metadata.splitlines()) <= set(header)
                    or f'version: "{version}"' not in metadata or f"v{version}" not in ui
                    or f"闭环 v{version}" not in body):
                raise ValueError("需求交付版本记录不同步")
        if name == "mobile-feature-delivery" and "allow_implicit_invocation: false" not in ui:
            raise ValueError("原显式调用策略丢失")
        for key in principles:
            ref = path / "references" / (key + ".md")
            source = root / "principles" / ref.name
            if ref.read_bytes() != source.read_bytes():
                raise ValueError(f"共享原则不同步 {ref}")
        for link in re.findall(r"\]\(((?:references|scripts)/[^)#]+)", body):
            if not (path / link).is_file():
                raise ValueError(f"引用失效 {name}/{link}")
    guide = Path("references/design-review.md")
    architect = root / "skills/mobile-architect" / guide
    fallback = root / "skills/mobile-feature-delivery" / guide
    if not architect.read_bytes().strip() or architect.read_bytes() != fallback.read_bytes():
        raise ValueError("第 4 步随包设计指南与 mobile-architect 不一致")
    if not (root / "skills/mobile-engineering/scripts/route.py").is_file():
        raise ValueError("缺少路由脚本")


def install(target, apply=False, verify=False, root=ROOT):
    check(root)
    target = target.expanduser()
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise ValueError(f"目标必须是普通目录 {target}")
    missing = []
    conflicts = []
    for name in SKILLS:
        source, dest = root / "skills" / name, target / name
        if dest.is_symlink():
            raise ValueError(f"目标为符号链接 {dest}")
        if not dest.exists():
            missing.append(name)
        elif digest(source) != digest(dest):
            conflicts.append(name)
    if conflicts:
        raise ValueError("同名内容不同，未覆盖 " + ", ".join(conflicts))
    if verify and missing:
        raise ValueError("缺少 " + ", ".join(missing))
    if apply and missing:
        target.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target) as tmp:
            for name in missing:
                src, stage = root / "skills" / name, Path(tmp) / name
                shutil.copytree(src, stage, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
                if digest(src) != digest(stage):
                    raise ValueError(f"复制校验失败 {name}")
            for name in missing:
                dest = target / name
                if dest.exists() or dest.is_symlink():
                    raise ValueError(f"目标已改变 {dest}")
                (Path(tmp) / name).rename(dest)
        install(target, verify=True, root=root)
    return missing


def upgrade(target, root=ROOT):
    """Only replace the verified 1.7.1 tree. Keep the original outside discovery."""
    check(root)
    target = target.expanduser()
    name = "mobile-feature-delivery"
    old = target / name
    known = json.loads((root / "scripts/legacy-1.7.1.json").read_text())
    if target.is_symlink() or digest(old) != known:
        raise ValueError("仅支持未修改的 v1.7.1；其他版本请先核对差异")
    for other in SKILLS:
        path = target / other
        if other != name and (path.is_symlink() or
                              (path.exists() and digest(path) != digest(root / "skills" / other))):
            raise ValueError(f"其他同名版本冲突 {other}")
    # Stage on the same volume. Never delete the previous tree on a failed swap.
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "staged"
        install(stage, apply=True, root=root)
        backup = Path(tempfile.mkdtemp(prefix="mobile-backup-", dir=target.parent))
        saved = backup / name
        if digest(old) != known:
            raise ValueError("安装内容已变化，停止升级")
        old.rename(saved)
        moved = []
        try:
            for key in SKILLS:
                dest = target / key
                if dest.exists() or dest.is_symlink():
                    continue
                (stage / key).rename(dest)
                moved.append(key)
            install(target, verify=True, root=root)
        except BaseException:
            for key in reversed(moved):
                (target / key).rename(backup / ("failed-" + key))
            if not old.exists() and not old.is_symlink():
                saved.rename(old)
            raise
        return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "plan", "install", "verify", "upgrade-legacy"])
    parser.add_argument("--target", type=Path)
    args = parser.parse_args()
    if args.command == "check":
        check()
        print(f"{len(SKILLS)} skills OK")
        return
    if not args.target:
        parser.error("specify --target")
    if args.command == "upgrade-legacy":
        print("原版本备份", upgrade(args.target))
        return
    todo = install(args.target, apply=args.command == "install", verify=args.command == "verify")
    print(args.command, args.target, todo or "in sync")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
