from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any
import unittest
from unittest import mock
import zipfile

import install as installer_module

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "install.py"
SOURCE = ROOT / "skills" / "ponytail" / "SKILL.md"
EXPECTED_SHA256 = "603a9e72dd4a8056f8df4ffc4704f06318e1e9b5ce9340af7e0be4ea9332e114"


class InstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(prefix="lean skill 日本語 ")
        self.base = Path(self.temp_dir.name)
        self.home = self.base / "Home with spaces"
        self.home.mkdir()
        self.env = os.environ.copy()
        self.env.pop("NODE_OPTIONS", None)
        self.env["HOME"] = str(self.home)
        self.env["USERPROFILE"] = str(self.home)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def run_cli(
        self, *args: str, installer: Path = INSTALLER, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(installer), *args],
            cwd=installer.parent,
            env=env or self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def global_skill_paths(self) -> tuple[Path, Path]:
        return (
            self.home / ".claude" / "skills" / "ponytail" / "SKILL.md",
            self.home / ".agents" / "skills" / "ponytail" / "SKILL.md",
        )

    def assert_exact_skill(self, path: Path) -> None:
        self.assertEqual(path.read_bytes(), SOURCE.read_bytes())
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), EXPECTED_SHA256)
        receipt = json.loads((path.parent / ".lean-agent-skill.json").read_text())
        self.assertEqual(receipt["sha256"], EXPECTED_SHA256)

    def test_provenance_matches_vendored_bytes(self) -> None:
        provenance = json.loads((ROOT / "PROVENANCE.json").read_text())
        self.assertEqual(provenance["sha256"], EXPECTED_SHA256)
        self.assertEqual(
            provenance["upstream_sha256"],
            "1316a2f3f95741d2300b116fe0c2d81ce4a9568656ed0a62643f54aaf09957f2",
        )
        self.assertEqual(
            provenance["commit"], "0a4dd63ad4541f4f655c4108a295916f3c1d8fda"
        )
        self.assertEqual(provenance["path"], "skills/ponytail/SKILL.md")
        self.assertEqual(provenance["license"], "MIT")
        self.assertEqual(
            hashlib.sha256(SOURCE.read_bytes()).hexdigest(), EXPECTED_SHA256
        )

    def test_global_install_check_and_idempotency(self) -> None:
        first = self.run_cli("install", "--global")
        self.assertEqual(first.returncode, 0, first.stderr)
        for path in self.global_skill_paths():
            self.assert_exact_skill(path)
        mtimes = [path.stat().st_mtime_ns for path in self.global_skill_paths()]

        second = self.run_cli("install", "--global")
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(
            mtimes, [path.stat().st_mtime_ns for path in self.global_skill_paths()]
        )
        self.assertIn("unchanged", second.stdout)

        checked = self.run_cli("check", "--global")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertIn("verified", checked.stdout)

    def test_unicode_paths_survive_a_limited_console_encoding(self) -> None:
        limited_env = self.env.copy()
        limited_env["PYTHONIOENCODING"] = "ascii:strict"

        installed = self.run_cli("install", "--global", env=limited_env)
        checked = self.run_cli("check", "--global", env=limited_env)
        removed = self.run_cli("uninstall", "--global", env=limited_env)

        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertIn(r"\u65e5\u672c\u8a9e", installed.stdout)
        self.assertNotIn("UnicodeEncodeError", installed.stderr)

    def test_global_collision_is_atomic(self) -> None:
        claude, codex = self.global_skill_paths()
        codex.parent.mkdir(parents=True)
        codex.write_text("existing custom skill\n")

        result = self.run_cli("install", "--global")

        self.assertEqual(result.returncode, 2)
        self.assertIn("collision", result.stderr.lower())
        self.assertFalse(claude.exists())
        self.assertEqual(codex.read_text(), "existing custom skill\n")

    def test_write_failure_rolls_back_partial_temp_and_directories(self) -> None:
        anchor = self.home.resolve()
        claude = anchor / ".claude" / "skills" / "ponytail" / "SKILL.md"
        target = installer_module.Target(anchor, claude, 0o700)
        source, receipt = installer_module.load_distribution()

        with mock.patch.object(
            installer_module.os, "fsync", side_effect=OSError("injected failure")
        ):
            with self.assertRaises(installer_module.InstallError):
                installer_module.install([target], source, receipt)

        self.assertFalse(claude.exists())
        self.assertFalse(claude.parent.exists())
        self.assertEqual(list(self.home.rglob(".lean-agent-skill-*.tmp")), [])

    def test_file_appearing_after_preflight_causes_atomic_rollback(self) -> None:
        anchor = self.home.resolve()
        claude = anchor / ".claude" / "skills" / "ponytail" / "SKILL.md"
        codex = anchor / ".agents" / "skills" / "ponytail" / "SKILL.md"
        targets = [
            installer_module.Target(anchor, claude, 0o700),
            installer_module.Target(anchor, codex, 0o700),
        ]
        source, receipt = installer_module.load_distribution()
        original_preflight = installer_module.preflight_install

        def preflight_then_race(*args: object) -> None:
            original_preflight(*args)  # type: ignore[arg-type]
            codex.parent.mkdir(parents=True)
            codex.write_text("racing custom skill\n")

        with mock.patch.object(
            installer_module, "preflight_install", side_effect=preflight_then_race
        ):
            with self.assertRaises(installer_module.InstallError):
                installer_module.install(targets, source, receipt)

        self.assertFalse(claude.exists())
        self.assertEqual(codex.read_text(), "racing custom skill\n")

    def test_partial_exact_install_repairs_only_missing_copy(self) -> None:
        claude, codex = self.global_skill_paths()
        claude.parent.mkdir(parents=True)
        claude.write_bytes(SOURCE.read_bytes())
        self.assertFalse((claude.parent / ".lean-agent-skill.json").exists())

        result = self.run_cli("install", "--global")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_exact_skill(claude)
        self.assert_exact_skill(codex)

    def test_check_detects_missing_and_modified_copy(self) -> None:
        self.assertEqual(self.run_cli("check", "--global").returncode, 1)
        self.assertEqual(self.run_cli("install", "--global").returncode, 0)
        _, codex = self.global_skill_paths()
        codex.write_text("modified\n")

        result = self.run_cli("check", "--global")

        self.assertEqual(result.returncode, 1)
        self.assertIn("mismatch", result.stderr.lower())

    def test_uninstall_removes_only_exact_managed_files(self) -> None:
        unrelated = self.home / ".claude" / "skills" / "other" / "SKILL.md"
        unrelated.parent.mkdir(parents=True)
        unrelated.write_text("keep me\n")
        self.assertEqual(self.run_cli("install", "--global").returncode, 0)

        result = self.run_cli("uninstall", "--global")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(unrelated.exists())
        for path in self.global_skill_paths():
            self.assertFalse(path.exists())
            self.assertFalse((path.parent / ".lean-agent-skill.json").exists())

    def test_uninstall_refuses_all_changes_if_one_copy_was_modified(self) -> None:
        self.assertEqual(self.run_cli("install", "--global").returncode, 0)
        claude, codex = self.global_skill_paths()
        codex.write_text("modified\n")

        result = self.run_cli("uninstall", "--global")

        self.assertEqual(result.returncode, 2)
        self.assertTrue(claude.exists())
        self.assertEqual(codex.read_text(), "modified\n")

    def test_uninstall_stage_failure_restores_original_files(self) -> None:
        anchor = self.home.resolve()
        claude = anchor / ".claude" / "skills" / "ponytail" / "SKILL.md"
        target = installer_module.Target(anchor, claude, 0o700)
        source, receipt = installer_module.load_distribution()
        with mock.patch("builtins.print"):
            installer_module.install([target], source, receipt)
        real_replace = os.replace
        calls = 0

        def fail_second_replace(source_path: Any, destination_path: Any) -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("injected rename failure")
            real_replace(source_path, destination_path)

        with mock.patch.object(
            installer_module.os, "replace", side_effect=fail_second_replace
        ):
            with self.assertRaises(installer_module.InstallError):
                installer_module.uninstall([target], source, receipt)

        self.assert_exact_skill(claude)
        self.assertEqual(list(claude.parent.glob("*.remove-*")), [])

    def test_harness_installs_canonical_and_existing_adapters(self) -> None:
        harness = self.base / "Harness with spaces_日本語"
        for relative in (
            "skills",
            ".claude/skills",
            ".agents/skills",
            "adapters/claude/skills",
            "adapters/codex/skills",
        ):
            (harness / relative).mkdir(parents=True)

        result = self.run_cli("install", "--harness", str(harness))

        self.assertEqual(result.returncode, 0, result.stderr)
        for relative in (
            "skills/ponytail/SKILL.md",
            ".claude/skills/ponytail/SKILL.md",
            ".agents/skills/ponytail/SKILL.md",
            "adapters/claude/skills/ponytail/SKILL.md",
            "adapters/codex/skills/ponytail/SKILL.md",
        ):
            self.assert_exact_skill(harness / relative)
        self.assertEqual(self.run_cli("check", "--harness", str(harness)).returncode, 0)
        self.assertEqual(
            self.run_cli("uninstall", "--harness", str(harness)).returncode, 0
        )

    def test_harness_collision_is_atomic(self) -> None:
        harness = self.base / "harness"
        (harness / "skills").mkdir(parents=True)
        (harness / ".claude" / "skills").mkdir(parents=True)
        conflict = harness / ".claude" / "skills" / "ponytail" / "SKILL.md"
        conflict.parent.mkdir()
        conflict.write_text("custom\n")

        result = self.run_cli("install", "--harness", str(harness))

        self.assertEqual(result.returncode, 2)
        self.assertFalse((harness / "skills" / "ponytail" / "SKILL.md").exists())
        self.assertEqual(conflict.read_text(), "custom\n")

    def test_unrecognized_harness_is_refused(self) -> None:
        not_a_harness = self.base / "ordinary directory"
        not_a_harness.mkdir()

        result = self.run_cli("install", "--harness", str(not_a_harness))

        self.assertEqual(result.returncode, 2)
        self.assertIn("not a recognized harness", result.stderr)
        self.assertEqual(list(not_a_harness.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "POSIX ownership and mode check")
    def test_shared_writable_harness_is_refused(self) -> None:
        harness = self.base / "shared harness"
        (harness / "skills").mkdir(parents=True)
        harness.chmod(0o775)

        result = self.run_cli("install", "--harness", str(harness))

        self.assertEqual(result.returncode, 2)
        self.assertIn("shared-writable", result.stderr)
        self.assertFalse((harness / "skills" / "ponytail").exists())

    @unittest.skipIf(os.name == "nt", "POSIX ownership and mode check")
    def test_harness_below_shared_writable_ancestor_is_refused(self) -> None:
        shared_parent = self.base / "shared parent"
        harness = shared_parent / "secure harness"
        (harness / "skills").mkdir(parents=True)
        shared_parent.chmod(0o775)
        harness.chmod(0o755)

        result = self.run_cli("install", "--harness", str(harness))

        self.assertEqual(result.returncode, 2)
        self.assertIn("shared-writable target ancestor", result.stderr)
        self.assertFalse((harness / "skills" / "ponytail").exists())

    @unittest.skipIf(os.name == "nt", "POSIX mode check")
    def test_created_global_directories_are_private_with_permissive_umask(self) -> None:
        old_umask = os.umask(0)
        try:
            result = self.run_cli("install", "--global")
        finally:
            os.umask(old_umask)

        self.assertEqual(result.returncode, 0, result.stderr)
        for path in self.global_skill_paths():
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)

    @unittest.skipIf(os.name == "nt", "symlink creation is not portable on Windows")
    def test_symlink_destination_is_refused(self) -> None:
        outside = self.base / "outside"
        outside.mkdir()
        claude_skills = self.home / ".claude" / "skills"
        claude_skills.parent.mkdir(parents=True)
        claude_skills.symlink_to(outside, target_is_directory=True)

        result = self.run_cli("install", "--global")

        self.assertEqual(result.returncode, 2)
        self.assertIn("symlink", result.stderr.lower())
        self.assertEqual(list(outside.iterdir()), [])

    def test_zip_extracted_package_is_self_contained(self) -> None:
        archive = self.base / "lean-agent-skill.zip"
        extracted = self.base / "Extracted package"
        with zipfile.ZipFile(archive, "w") as bundle:
            for path in ROOT.rglob("*"):
                if path.is_file() and not any(
                    part in {".git", "__pycache__"} for part in path.parts
                ):
                    bundle.write(
                        path, Path("lean-agent-skill") / path.relative_to(ROOT)
                    )
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(extracted)
        copied_installer = extracted / "lean-agent-skill" / "install.py"
        copied_env = self.env.copy()
        zip_home = self.base / "ZIP Home"
        zip_home.mkdir()
        copied_env["HOME"] = str(zip_home)

        installed = self.run_cli(
            "install", "--global", installer=copied_installer, env=copied_env
        )
        checked = self.run_cli(
            "check", "--global", installer=copied_installer, env=copied_env
        )
        removed = self.run_cli(
            "uninstall", "--global", installer=copied_installer, env=copied_env
        )

        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(removed.returncode, 0, removed.stderr)

    def test_tampered_zip_skill_is_rejected_before_install(self) -> None:
        copied = self.base / "tampered package"
        copied.mkdir()
        for relative in ("install.py", "PROVENANCE.json", "skills/ponytail/SKILL.md"):
            destination = copied / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes((ROOT / relative).read_bytes())
        (copied / "skills" / "ponytail" / "SKILL.md").write_text("tampered\n")

        result = self.run_cli("install", "--global", installer=copied / "install.py")

        self.assertEqual(result.returncode, 2)
        self.assertIn("hash", result.stderr)
        self.assertFalse(any(path.exists() for path in self.global_skill_paths()))


if __name__ == "__main__":
    unittest.main()
