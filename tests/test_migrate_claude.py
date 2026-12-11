"""Tests de migrate_claude.py. Ejecutar: python -m unittest discover -s tests -v"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))
import migrate_claude as mc  # noqa: E402


def run(*args):
    return subprocess.run([sys.executable, str(KIT / "migrate_claude.py"), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


def make_project(root):
    (root / ".claude" / "skills" / "demo").mkdir(parents=True)
    (root / ".claude" / "skills" / "demo" / "SKILL.md").write_text("---\nname: demo\ndescription: d\n---\nhi\n", encoding="utf-8")
    (root / ".claude" / "agents").mkdir()
    (root / ".claude" / "agents" / "rev.md").write_text(
        "---\nname: rev\ndescription: Revisa\ntools: Read, Grep, Bash, Task\nmodel: sonnet\n---\nCuerpo\n", encoding="utf-8")
    (root / ".claude" / "settings.json").write_text(json.dumps({"permissions": {
        "allow": ["Bash(npm run test:*)", "Read(./docs/**)"], "deny": ["Bash(git push --force:*)"],
        "ask": ["Bash(pip install:*)"]}}), encoding="utf-8")
    (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"fs": {"command": "npx", "args": ["srv"]}}}), encoding="utf-8")
    (root / "CLAUDE.md").write_text("# Reglas\n- Hola\n", encoding="utf-8")


class PureFunctions(unittest.TestCase):
    def test_rule_to_pattern(self):
        self.assertEqual(mc.rule_to_pattern("Bash(git push:*)"), ("shell", "git push *"))
        self.assertEqual(mc.rule_to_pattern("Bash(ls)"), ("shell", "ls"))
        self.assertEqual(mc.rule_to_pattern("Bash"), ("shell", "*"))
        self.assertEqual(mc.rule_to_pattern("Read(./x)")[0], None)

    def test_convert_agent_tools(self):
        out, note = mc.convert_agent("---\nname: a\ndescription: d\ntools: Read, Edit, Bash, Task\n---\nB\n", "a")
        self.assertIn('tools: ["read", "write", "shell"]', out)
        self.assertIn("Task", note)

    def test_convert_agent_without_tools_gets_defaults(self):
        out, _ = mc.convert_agent("---\nname: a\ndescription: d\n---\nB\n", "a")
        self.assertIn('"read", "write", "shell"', out)

    def test_agent_without_frontmatter_is_rejected(self):
        self.assertIsNone(mc.convert_agent("solo texto", "a")[0])


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        make_project(self.root)

    def tearDown(self):
        self._tmp.cleanup()

    def test_dry_run_writes_nothing(self):
        r = run(self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.root / ".kiro").exists())
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_apply_creates_expected_files(self):
        self.assertEqual(run(self.root, "--apply").returncode, 0)
        k = self.root / ".kiro"
        self.assertTrue((k / "skills" / "demo" / "SKILL.md").exists())
        self.assertIn('"read"', (k / "agents" / "rev.md").read_text(encoding="utf-8"))
        self.assertIn("fs", json.loads((k / "settings" / "mcp.json").read_text(encoding="utf-8"))["mcpServers"])
        self.assertIn("git push --force *", (k / "kcc" / "permissions.from-claude.yaml").read_text(encoding="utf-8"))
        self.assertTrue((self.root / "AGENTS.md").exists())
        self.assertTrue((k / "kcc" / "migracion.md").exists())

    def test_never_overwrites_and_is_idempotent(self):
        run(self.root, "--apply")
        skill = self.root / ".kiro" / "skills" / "demo" / "SKILL.md"
        skill.write_text("MODIFICADO", encoding="utf-8")
        r = run(self.root, "--apply")
        self.assertEqual(skill.read_text(encoding="utf-8"), "MODIFICADO")
        self.assertIn("revisa cual conservar", r.stdout)

    def test_path_hint_only_when_claude_md_mentions_claude_dir(self):
        self.assertNotIn("menciona rutas", run(self.root).stdout)
        (self.root / "CLAUDE.md").write_text("usa los skills de .claude/skills\n", encoding="utf-8")
        self.assertIn("menciona rutas", run(self.root).stdout)

    def test_existing_agents_md_is_kept(self):
        (self.root / "AGENTS.md").write_text("MIO", encoding="utf-8")
        run(self.root, "--apply")
        self.assertEqual((self.root / "AGENTS.md").read_text(encoding="utf-8"), "MIO")

    def test_existing_mcp_servers_are_preserved(self):
        mcp = self.root / ".kiro" / "settings" / "mcp.json"
        mcp.parent.mkdir(parents=True)
        mcp.write_text(json.dumps({"mcpServers": {"otro": {"command": "x"}}}), encoding="utf-8")
        run(self.root, "--apply")
        servers = json.loads(mcp.read_text(encoding="utf-8"))["mcpServers"]
        self.assertEqual(set(servers), {"otro", "fs"})

    def test_undo_restores_original_state(self):
        mcp = self.root / ".kiro" / "settings" / "mcp.json"
        mcp.parent.mkdir(parents=True)
        mcp.write_text(json.dumps({"mcpServers": {"otro": {"command": "x"}}}), encoding="utf-8")
        run(self.root, "--apply")
        self.assertEqual(run(self.root, "--undo", "--apply").returncode, 0)
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertFalse((self.root / ".kiro" / "skills" / "demo").exists())
        self.assertEqual(set(json.loads(mcp.read_text(encoding="utf-8"))["mcpServers"]), {"otro"})
        self.assertTrue((self.root / ".claude" / "skills" / "demo" / "SKILL.md").exists())  # origen intacto

    def test_undo_without_manifest_fails(self):
        self.assertNotEqual(run(self.root, "--undo", "--apply").returncode, 0)

    def test_not_a_claude_project(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertNotEqual(run(d).returncode, 0)


if __name__ == "__main__":
    unittest.main()
