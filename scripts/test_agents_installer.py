"""Isolated lifecycle tests; run with python -B scripts/test_agents_installer.py."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import agents_installer as installer

INFRASTRUCTURE_ROLES = ("network-diagnostics", "windows-engineer", "linux-engineer")


def snapshot(root):
    return {path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
            for path in root.rglob("*")}


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="AI agents ")
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / "\u041f\u0440\u043e\u0444\u0438\u043b\u044c Codex"
        self.source = base / "package"
        for name in (".codex/agents", "scripts"):
            shutil.copytree(installer.SOURCE / name, self.source / name,
                            ignore=shutil.ignore_patterns("__pycache__"))
        for name in installer.DOCUMENTS:
            target = self.source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(installer.SOURCE / name, target)
        source_patch = patch.object(installer, "SOURCE", self.source)
        source_patch.start()
        self.addCleanup(source_patch.stop)
        output = contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def invoke(self, operation, preview=False):
        installer.run(self.root, operation, preview)

    def cli(self, *args, expected=0):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8",
             str(self.source / "scripts/agents_installer.py"), *args],
            env={**os.environ, "CODEX_HOME": str(self.root)}, capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout

    def test_python_cli_full_lifecycle(self):
        self.root.mkdir()
        (self.root / "AGENTS.md").write_bytes("# Пользователь\r\n".encode("utf-8"))
        (self.root / "config.toml").write_bytes(b"[agents]\nenabled = true\n")
        initial = snapshot(self.root)
        self.assertIn("--dry-run", self.cli("--help"))
        self.cli("status", "--dry-run", expected=2)
        self.assertIn("not installed", self.cli("status"))
        self.assertIn("Agent files in plan: 14", self.cli("install", "--dry-run"))
        self.assertEqual(snapshot(self.root), initial)
        self.cli("install")
        installed = snapshot(self.root)
        self.assertIn("installed (14 agents", self.cli("status"))
        self.assertIn("PASS", self.cli("test"))
        self.assertEqual(snapshot(self.root), installed)

        updated_rules = b"# Updated project rules\n"
        (self.source / "rules/general.md").write_bytes(updated_rules)
        self.cli("status", expected=1)
        self.assertIn("Update: ai-agents/rules/general.md", self.cli("update", "--dry-run"))
        self.assertEqual(snapshot(self.root), installed)
        self.cli("update")
        updated = snapshot(self.root)
        self.assertEqual(updated["ai-agents/rules/general.md"], updated_rules)
        self.assertEqual(updated["config.toml"], initial["config.toml"])
        self.assertIn("Restore/remove: AGENTS.md", self.cli("uninstall", "--dry-run"))
        self.assertEqual(snapshot(self.root), updated)
        self.cli("uninstall")
        self.assertEqual(snapshot(self.root), initial)

    def powershell(self, script, *args):
        shell = os.environ.get("AI_AGENTS_TEST_POWERSHELL", "powershell.exe")
        return subprocess.run(
            [shell, "-NoProfile", "-File", str(self.source / "scripts" / (script + "-Agents.ps1")), *args],
            env={**os.environ, "CODEX_HOME": str(self.root)}, capture_output=True, text=True,
        )

    def assert_script(self, script, *args):
        result = self.powershell(script, *args)
        if result.returncode and (
            "PSSecurityException" in result.stderr or "not digitally signed" in result.stderr
        ):
            self.skipTest("ExecutionPolicy requires a signature for the PowerShell scripts")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_core_clean_repeat_preview_test_and_remove(self):
        self.invoke("install", preview=True)
        self.assertFalse(self.root.exists())
        self.invoke("install")
        state = snapshot(self.root)
        self.assertEqual(len(list((self.root / "agents").glob("*.toml"))), 14)
        for operation, preview in (("install", False), ("test", False),
                                   ("update", True), ("uninstall", True)):
            self.invoke(operation, preview)
            self.assertEqual(state, snapshot(self.root))
        self.invoke("uninstall")
        self.assertFalse(self.root.exists())

    def test_powershell_entrypoints_clean_repeat_whatif_and_remove(self):
        self.assert_script("Install", "-WhatIf")
        self.assertFalse(self.root.exists())
        self.assert_script("Install")
        state = snapshot(self.root)
        self.assertEqual(len(list((self.root / "agents").glob("*.toml"))), 14)
        self.assert_script("Install")
        self.assert_script("Test")
        self.assert_script("Update", "-WhatIf")
        self.assert_script("Uninstall", "-WhatIf")
        self.assertEqual(state, snapshot(self.root))
        self.assert_script("Uninstall")
        self.assertFalse(self.root.exists())

    def test_update_new_role_and_restore_user_files(self):
        self.root.mkdir()
        (self.root / "agents").mkdir()
        (self.root / "agents/custom.toml").write_bytes(
            b'name = "custom"\ndescription = "user"\ndeveloper_instructions = "user"\n'
        )
        original = "\ufeff# \u0420\u0443\u0441\u0441\u043a\u0438\u0439\r\n".encode("utf-8")
        (self.root / "AGENTS.md").write_bytes(original)
        (self.root / "config.toml").write_bytes(b"[agents]\nenabled = true\n")
        initial = snapshot(self.root)
        self.invoke("install")
        self.assertTrue((self.root / "AGENTS.md").read_bytes().startswith(original))
        new_agent = self.source / ".codex/agents/new_role.toml"
        new_agent.write_bytes(b'name = "new_role"\ndescription = "New"\ndeveloper_instructions = """\nAct.\n"""\n')
        (self.source / "rules/general.md").write_bytes(b"# Updated\n")
        self.invoke("update")
        self.invoke("test")
        self.assertTrue((self.root / "agents/new_role.toml").is_file())
        self.assertEqual((self.root / "ai-agents/rules/general.md").read_bytes(), b"# Updated\n")
        self.invoke("uninstall")
        self.assertEqual(snapshot(self.root), initial)

    def test_update_expands_existing_team_without_replacing_agents(self):
        desired = installer.source_files(None)
        added = {f"agents/{role}.toml" for role in INFRASTRUCTURE_ROLES}
        legacy = {name: data for name, data in desired.items() if name not in added}
        self.root.mkdir()
        (self.root / "config.toml").write_bytes(b"[agents]\nenabled = true\n")
        (self.root / "agents").mkdir()
        (self.root / "agents/custom.toml").write_bytes(
            b'name = "custom"\ndescription = "user"\ndeveloper_instructions = "user"\n'
        )
        initial = snapshot(self.root)
        with patch.object(installer, "source_files", return_value=legacy):
            self.invoke("install")
        old = snapshot(self.root)
        self.assertIn("Agent files in plan: 3", self.cli("update", "--dry-run"))
        self.assertEqual(snapshot(self.root), old)
        self.cli("update")
        self.cli("test")
        current = snapshot(self.root)
        names = {path for path in current if path.startswith("agents/")}
        self.assertEqual(names - set(old), added)
        for path in names & set(old):
            self.assertEqual(current[path], old[path])
        self.assertEqual(current["config.toml"], initial["config.toml"])
        self.cli("uninstall")
        self.assertEqual(snapshot(self.root), initial)

    def test_modified_file_blocks_update_test_and_uninstall(self):
        self.invoke("install")
        (self.root / "AGENTS.md").write_bytes(b"# User edited the combined file\n")
        state = snapshot(self.root)
        for operation in ("update", "test", "uninstall"):
            with self.subTest(operation=operation):
                with self.assertRaisesRegex(ValueError, "Managed file missing or modified"):
                    self.invoke(operation)
                self.assertEqual(snapshot(self.root), state)

    def test_override_blocks_install_and_is_preserved(self):
        self.root.mkdir()
        (self.root / "AGENTS.override.md").write_bytes(b"# Override\n")
        initial = snapshot(self.root)
        with self.assertRaisesRegex(ValueError, "takes precedence"):
            self.invoke("install")
        self.assertEqual(snapshot(self.root), initial)

    def test_duplicate_agent_name_blocks_install(self):
        self.root.mkdir()
        (self.root / "agents").mkdir()
        (self.root / "agents/renamed.toml").write_bytes(
            b'name = "backend_developer"\ndescription = "user"\ndeveloper_instructions = "user"\n'
        )
        initial = snapshot(self.root)
        with self.assertRaisesRegex(ValueError, "Unmanaged agent collision"):
            self.invoke("install")
        self.assertEqual(snapshot(self.root), initial)

    def test_invalid_source_toml_blocks_install(self):
        (self.source / ".codex/agents/backend_developer.toml").write_bytes(b"bad = [\n")
        with self.assertRaisesRegex(ValueError, "Invalid UTF-8 TOML"):
            self.invoke("install")
        self.assertFalse(self.root.exists())

    def test_install_failure_rolls_back_after_writes(self):
        self.root.mkdir()
        (self.root / "AGENTS.md").write_bytes(b"# Original\n")
        initial = snapshot(self.root)
        replace = installer.replace

        def fail(path, data):
            if path.name == "manifest.json":
                raise OSError("injected late failure")
            replace(path, data)

        with patch.object(installer, "replace", fail):
            with self.assertRaisesRegex(OSError, "injected late failure"):
                self.invoke("install")
        self.assertEqual(snapshot(self.root), initial)

    def test_update_failure_rolls_back_after_writes(self):
        self.invoke("install")
        initial = snapshot(self.root)
        (self.source / "rules/general.md").write_bytes(b"# Updated\n")
        replace = installer.replace

        def fail(path, data):
            if path.name == "manifest.json":
                raise OSError("injected update failure")
            replace(path, data)

        with patch.object(installer, "replace", fail):
            with self.assertRaisesRegex(OSError, "injected update failure"):
                self.invoke("update")
        self.assertEqual(snapshot(self.root), initial)

    def test_manifest_cannot_target_unmanaged_path(self):
        self.invoke("install")
        path = self.root / installer.STATE
        manifest = installer.json.loads(path.read_bytes())
        manifest["files"]["../config.toml"] = "0" * 64
        path.write_bytes(installer.json_bytes(manifest))
        initial = snapshot(self.root)
        with self.assertRaisesRegex(ValueError, "Invalid managed path"):
            self.invoke("uninstall")
        self.assertEqual(snapshot(self.root), initial)

    @unittest.skipUnless(os.name == "nt", "Windows junction test")
    def test_junction_outside_managed_area_blocks_install(self):
        self.root.mkdir()
        unrelated = self.root.parent / "unrelated"
        unrelated.mkdir()
        (unrelated / "sentinel.txt").write_bytes(b"untouched")
        junction = self.root / "agents"
        subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(junction), str(unrelated)],
                       check=True, capture_output=True)
        try:
            with self.assertRaisesRegex(ValueError, "Reparse point"):
                self.invoke("install")
            self.assertEqual(snapshot(unrelated), {"sentinel.txt": b"untouched"})
        finally:
            junction.rmdir()


if __name__ == "__main__":
    unittest.main(verbosity=2)
