"""Instala el kit en un HOME falso y comprueba que claude-to-kiro funciona sin el clon."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent


class InstallSkills(unittest.TestCase):
    def test_installed_claude_to_kiro_runs_standalone(self):
        with tempfile.TemporaryDirectory() as d:
            home, proj = Path(d, "home"), Path(d, "proj")
            home.mkdir()
            (proj / ".claude" / "skills" / "demo").mkdir(parents=True)
            (proj / ".claude" / "skills" / "demo" / "SKILL.md").write_text("---\nname: demo\ndescription: d\n---\nx\n", encoding="utf-8")
            env = dict(os.environ, USERPROFILE=str(home), HOME=str(home))
            r = subprocess.run([sys.executable, str(KIT / "install.py"), "--apply"], env=env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            skill = home / ".kiro" / "skills" / "claude-to-kiro"
            md = (skill / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(skill.as_posix() + "/scripts/migrate_claude.py", md)  # {{SKILL_DIR}} sustituido
            self.assertNotIn("{{SKILL_DIR}}", md)
            script = skill / "scripts" / "migrate_claude.py"
            self.assertTrue(script.exists())
            r = subprocess.run([sys.executable, str(script), str(proj), "--apply", "--no-memory"], env=env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((proj / ".kiro" / "skills" / "demo" / "SKILL.md").exists())

    def test_uninstall_removes_both_skills(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d, "home")
            home.mkdir()
            env = dict(os.environ, USERPROFILE=str(home), HOME=str(home))
            for args in (["--apply"], ["--uninstall", "--apply"]):
                subprocess.run([sys.executable, str(KIT / "install.py"), *args], env=env, capture_output=True, text=True, encoding="utf-8")
            self.assertFalse((home / ".kiro" / "skills" / "claude-to-kiro").exists())
            self.assertFalse((home / ".kiro" / "skills" / "skill-manager").exists())


if __name__ == "__main__":
    unittest.main()
