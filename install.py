#!/usr/bin/env python3
"""Install the vendored Ponytail skill without overwriting user content."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import errno
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import tempfile
from typing import Iterable, TextIO

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "skills" / "ponytail" / "SKILL.md"
PROVENANCE_FILE = ROOT / "PROVENANCE.json"
RECEIPT_NAME = ".lean-agent-skill.json"
REQUIRED_PROVENANCE = {
    "name": "ponytail",
    "upstream": "https://github.com/DietrichGebert/ponytail",
    "release": "v4.9.0",
    "commit": "0a4dd63ad4541f4f655c4108a295916f3c1d8fda",
    "path": "skills/ponytail/SKILL.md",
    "sha256": "1316a2f3f95741d2300b116fe0c2d81ce4a9568656ed0a62643f54aaf09957f2",
    "license": "MIT",
}


class InstallError(Exception):
    """A safe, user-facing installation failure."""


def emit(message: str, *, stream: TextIO | None = None) -> None:
    """Write status text without crashing on a limited console encoding."""
    output = sys.stdout if stream is None else stream
    encoding = getattr(output, "encoding", None)
    if encoding:
        try:
            message.encode(encoding)
        except UnicodeEncodeError:
            message = message.encode(encoding, errors="backslashreplace").decode(
                encoding
            )
    print(message, file=output)


@dataclass(frozen=True)
class Target:
    anchor: Path
    skill: Path
    directory_mode: int

    @property
    def receipt(self) -> Path:
        return self.skill.parent / RECEIPT_NAME


def load_distribution() -> tuple[bytes, bytes]:
    try:
        provenance = json.loads(PROVENANCE_FILE.read_text(encoding="utf-8"))
        source = SOURCE.read_bytes()
    except (OSError, json.JSONDecodeError) as exc:
        raise InstallError(f"invalid distribution: {exc}") from exc
    for key, expected in REQUIRED_PROVENANCE.items():
        if provenance.get(key) != expected:
            raise InstallError(f"invalid provenance field {key!r}")
    actual_hash = hashlib.sha256(source).hexdigest()
    if actual_hash != REQUIRED_PROVENANCE["sha256"]:
        raise InstallError(
            f"invalid distribution: SKILL.md hash {actual_hash} does not match provenance"
        )
    receipt = {
        "distribution": "https://github.com/R1ck29/lean-agent-skill",
        "managed_file": "SKILL.md",
        "skill": REQUIRED_PROVENANCE["name"],
        "source_commit": REQUIRED_PROVENANCE["commit"],
        "sha256": REQUIRED_PROVENANCE["sha256"],
        "version": 1,
    }
    return source, (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()


def existing_skill_roots(harness: Path) -> Iterable[Path]:
    yield harness / "skills"
    yield harness / ".claude" / "skills"
    yield harness / ".agents" / "skills"
    for relative in ("adapters/claude/skills", "adapters/codex/skills"):
        candidate = harness / relative
        if candidate.exists() or candidate.is_symlink():
            yield candidate


def build_targets(global_install: bool, harness_arg: str | None) -> list[Target]:
    targets: list[Target] = []
    if global_install:
        home = Path.home()
        if not home.is_dir():
            raise InstallError(f"home directory does not exist: {home}")
        home = home.resolve()
        for root in (home / ".claude" / "skills", home / ".agents" / "skills"):
            targets.append(Target(home, root / "ponytail" / "SKILL.md", 0o700))
    if harness_arg:
        harness_input = Path(harness_arg).expanduser()
        if harness_input.is_symlink():
            raise InstallError(f"harness path is a symlink: {harness_input}")
        if not harness_input.is_dir():
            raise InstallError(f"harness directory does not exist: {harness_input}")
        harness = harness_input.resolve()
        if harness == Path(harness.anchor) or harness == Path.home().resolve():
            raise InstallError(f"refusing unsafe harness root: {harness}")
        if not (harness / "skills").is_dir() or (harness / "skills").is_symlink():
            raise InstallError(
                f"not a recognized harness (missing a real skills directory): {harness}"
            )
        targets.extend(
            Target(harness, root / "ponytail" / "SKILL.md", 0o755)
            for root in existing_skill_roots(harness)
        )
    return targets


def validate_path(target: Target, path: Path) -> None:
    try:
        relative = path.relative_to(target.anchor)
    except ValueError as exc:
        raise InstallError(f"target escapes its root: {path}") from exc
    current = target.anchor
    if current.is_symlink():
        raise InstallError(f"symlink is not allowed in target path: {current}")
    validate_anchor_ancestors(current)
    validate_directory_security(current)
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise InstallError(f"symlink is not allowed in target path: {current}")
        if current.exists() and current != path and not current.is_dir():
            raise InstallError(f"non-directory component in target path: {current}")
        if current.exists() and current != path:
            validate_directory_security(current)


def validate_anchor_ancestors(anchor: Path) -> None:
    if os.name != "posix":
        return
    current = anchor.parent
    while True:
        try:
            metadata = os.stat(current, follow_symlinks=False)
        except OSError as exc:
            raise InstallError(
                f"cannot inspect target ancestor {current}: {exc}"
            ) from exc
        if not stat.S_ISDIR(metadata.st_mode):
            raise InstallError(f"target ancestor is not a directory: {current}")
        shared_writable = stat.S_IMODE(metadata.st_mode) & (stat.S_IWGRP | stat.S_IWOTH)
        sticky = stat.S_IMODE(metadata.st_mode) & stat.S_ISVTX
        if shared_writable and not sticky:
            raise InstallError(f"shared-writable target ancestor: {current}")
        if current.parent == current:
            break
        current = current.parent


def validate_directory_security(path: Path) -> None:
    if os.name != "posix":
        return
    try:
        metadata = os.stat(path, follow_symlinks=False)
    except OSError as exc:
        raise InstallError(f"cannot inspect target directory {path}: {exc}") from exc
    if not stat.S_ISDIR(metadata.st_mode):
        raise InstallError(f"target path component is not a directory: {path}")
    if metadata.st_uid != os.getuid():
        raise InstallError(f"target directory is not owned by the current user: {path}")
    if stat.S_IMODE(metadata.st_mode) & (stat.S_IWGRP | stat.S_IWOTH):
        raise InstallError(f"shared-writable target directory: {path}")


def fsync_directory(path: Path) -> None:
    if os.name != "posix" or not hasattr(os, "O_DIRECTORY"):
        return
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            os.fsync(descriptor)
        except OSError as exc:
            if exc.errno not in {errno.EINVAL, errno.ENOTSUP}:
                raise
    finally:
        os.close(descriptor)


def inspect_file(path: Path, expected: bytes, *, missing_ok: bool) -> str:
    if path.is_symlink():
        raise InstallError(f"symlink is not allowed: {path}")
    if not path.exists():
        return "missing" if missing_ok else "absent"
    if not path.is_file():
        raise InstallError(f"special file is not allowed: {path}")
    try:
        actual = path.read_bytes()
    except OSError as exc:
        raise InstallError(f"cannot read {path}: {exc}") from exc
    return "exact" if actual == expected else "mismatch"


def preflight_install(targets: list[Target], source: bytes, receipt: bytes) -> None:
    collisions: list[str] = []
    for target in targets:
        validate_path(target, target.skill)
        validate_path(target, target.receipt)
        for path, expected in ((target.skill, source), (target.receipt, receipt)):
            if inspect_file(path, expected, missing_ok=True) == "mismatch":
                collisions.append(str(path))
    if collisions:
        raise InstallError("collision; refusing to overwrite: " + ", ".join(collisions))


def create_parent(target: Target, path: Path, created_dirs: list[Path]) -> None:
    validate_path(target, path)
    missing: list[Path] = []
    current = path.parent
    while current != target.anchor and not current.exists():
        missing.append(current)
        current = current.parent
    if current != target.anchor and not current.is_dir():
        raise InstallError(f"invalid target parent: {current}")
    for directory in reversed(missing):
        try:
            directory.mkdir(mode=target.directory_mode)
            created_dirs.append(directory)
            fsync_directory(directory.parent)
        except FileExistsError:
            pass
        validate_path(target, directory)


def atomic_create(
    target: Target,
    path: Path,
    content: bytes,
    created_files: list[tuple[Path, int, int]],
) -> str:
    validate_path(target, path)
    state = inspect_file(path, content, missing_ok=True)
    if state == "exact":
        return "unchanged"
    if state == "mismatch":
        raise InstallError(f"collision; refusing to overwrite: {path}")

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".lean-agent-skill-", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    removed_temporary = False
    try:
        with os.fdopen(descriptor, "wb") as handle:
            written = handle.write(content)
            if written != len(content):
                raise OSError(f"short write: {written} of {len(content)} bytes")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o644)
        validate_path(target, path)
        state = inspect_file(path, content, missing_ok=True)
        if state == "exact":
            return "unchanged"
        if state == "mismatch":
            raise InstallError(f"collision; refusing to overwrite: {path}")
        staged = os.stat(temporary, follow_symlinks=False)
        try:
            os.link(temporary, path, follow_symlinks=False)
        except FileExistsError:
            state = inspect_file(path, content, missing_ok=True)
            if state == "exact":
                return "unchanged"
            raise InstallError(f"collision; refusing to overwrite: {path}")
        created_files.append((path, staged.st_dev, staged.st_ino))
        installed = os.stat(path, follow_symlinks=False)
        if (installed.st_dev, installed.st_ino) != (staged.st_dev, staged.st_ino):
            raise InstallError(f"could not verify atomically installed file: {path}")
        return "created"
    finally:
        try:
            temporary.unlink()
            removed_temporary = True
        except FileNotFoundError:
            pass
        if removed_temporary:
            fsync_directory(path.parent)


def install(targets: list[Target], source: bytes, receipt: bytes) -> None:
    preflight_install(targets, source, receipt)
    created_files: list[tuple[Path, int, int]] = []
    created_dirs: list[Path] = []
    results: list[tuple[Path, str]] = []
    try:
        for target in targets:
            for path, content in ((target.skill, source), (target.receipt, receipt)):
                create_parent(target, path, created_dirs)
                state = atomic_create(target, path, content, created_files)
                results.append((path, state))
    except (OSError, InstallError) as exc:
        for path, device, inode in reversed(created_files):
            try:
                current = os.stat(path, follow_symlinks=False)
                if (current.st_dev, current.st_ino) == (device, inode):
                    path.unlink()
                    fsync_directory(path.parent)
            except OSError:
                pass
        for directory in reversed(created_dirs):
            try:
                directory.rmdir()
                fsync_directory(directory.parent)
            except OSError:
                pass
        raise InstallError(f"installation rolled back: {exc}") from exc
    for path, state in results:
        emit(f"{state}: {path}")


def check(targets: list[Target], source: bytes, receipt: bytes) -> bool:
    valid = True
    for target in targets:
        validate_path(target, target.skill)
        validate_path(target, target.receipt)
        for path, expected in ((target.skill, source), (target.receipt, receipt)):
            state = inspect_file(path, expected, missing_ok=True)
            if state == "exact":
                emit(f"verified: {path}")
            else:
                emit(f"{state}: {path}", stream=sys.stderr)
                valid = False
    return valid


def preflight_uninstall(targets: list[Target], source: bytes, receipt: bytes) -> None:
    unsafe: list[str] = []
    for target in targets:
        validate_path(target, target.skill)
        validate_path(target, target.receipt)
        skill_state = inspect_file(target.skill, source, missing_ok=False)
        receipt_state = inspect_file(target.receipt, receipt, missing_ok=False)
        if skill_state == receipt_state == "absent":
            continue
        if skill_state != "exact" or receipt_state != "exact":
            unsafe.append(str(target.skill.parent))
    if unsafe:
        raise InstallError(
            "modified or unowned installation; refusing to uninstall: "
            + ", ".join(unsafe)
        )


def uninstall(targets: list[Target], source: bytes, receipt: bytes) -> None:
    preflight_uninstall(targets, source, receipt)
    staged: list[tuple[Path, Path]] = []
    token = secrets.token_hex(8)
    try:
        for target in targets:
            if inspect_file(target.skill, source, missing_ok=False) == "absent":
                continue
            for path, expected in ((target.skill, source), (target.receipt, receipt)):
                validate_path(target, path)
                if inspect_file(path, expected, missing_ok=False) != "exact":
                    raise InstallError(f"managed file changed during uninstall: {path}")
                quarantine = path.with_name(f".{path.name}.remove-{token}")
                if quarantine.exists() or quarantine.is_symlink():
                    raise InstallError(
                        f"uninstall quarantine already exists: {quarantine}"
                    )
                os.replace(path, quarantine)
                staged.append((path, quarantine))
        for parent in {original.parent for original, _ in staged}:
            fsync_directory(parent)
    except (OSError, InstallError) as exc:
        restore_errors: list[str] = []
        for original, quarantine in reversed(staged):
            try:
                if not original.exists() and quarantine.exists():
                    os.replace(quarantine, original)
                    fsync_directory(original.parent)
            except OSError as restore_error:
                restore_errors.append(f"{original}: {restore_error}")
        detail = f"uninstall rolled back: {exc}"
        if restore_errors:
            detail += "; manual recovery needed for " + ", ".join(restore_errors)
        raise InstallError(detail) from exc

    cleanup_errors: list[str] = []
    for original, quarantine in staged:
        try:
            quarantine.unlink()
        except OSError as exc:
            cleanup_errors.append(f"{quarantine}: {exc}")
        emit(f"removed: {original}")
    for parent in {original.parent for original, _ in staged}:
        try:
            fsync_directory(parent)
        except OSError as exc:
            cleanup_errors.append(f"{parent}: {exc}")
    for target in targets:
        if not target.skill.exists() and not target.receipt.exists():
            try:
                target.skill.parent.rmdir()
            except OSError:
                pass
        if all(original.parent != target.skill.parent for original, _ in staged):
            emit(f"absent: {target.skill}")
    if cleanup_errors:
        raise InstallError(
            "uninstalled, but quarantine cleanup failed: " + ", ".join(cleanup_errors)
        )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Safely install, check, or uninstall the unchanged Ponytail skill."
    )
    parser.add_argument("action", choices=("install", "check", "uninstall"))
    parser.add_argument(
        "--global",
        dest="global_install",
        action="store_true",
        help="target user skills",
    )
    parser.add_argument(
        "--harness", metavar="PATH", help="target an agent harness repo"
    )
    args = parser.parse_args(argv)
    if not args.global_install and not args.harness:
        parser.error("at least one of --global or --harness is required")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        source, receipt = load_distribution()
        targets = build_targets(args.global_install, args.harness)
        if args.action == "install":
            install(targets, source, receipt)
            return 0
        if args.action == "check":
            return 0 if check(targets, source, receipt) else 1
        uninstall(targets, source, receipt)
        return 0
    except InstallError as exc:
        emit(f"error: {exc}", stream=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
