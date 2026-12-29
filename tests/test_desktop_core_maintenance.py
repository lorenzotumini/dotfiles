"""Regression checks for migrations and the review-only update boundary."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dot_config/quickshell/omarchy-core"))
SPEC = importlib.util.spec_from_file_location("maintenance", ROOT / "dot_config/quickshell/omarchy-core/maintenance.py")
maintenance = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(maintenance)


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = {
            "version": 1, "bar": {"position": "bottom", "centerAnchor": "old.clock",
            "layout": {"left": [{"id": "custom.command", "type": "command", "exec": "echo hi"}],
                       "center": [{"id": "old.clock", "format": "HH:mm"},
                                  {"id": "omarchy.indicators", "items": ["Dnd"]}], "right": []}},
            "disabledPlugins": ["old.clock"], "plugins": [], "userSetting": {"keep": True}}
        self.migrations = [{"version": 1, "operations": []}, {"version": 2, "operations": [
            {"op": "rename-plugin", "from": "old.clock", "to": "new.clock"},
            {"op": "add-widget", "section": "right", "widget": {"id": "extra.widget"}},
            {"op": "add-indicator", "item": "Dictation"},
            {"op": "remove-indicator", "item": "Dnd"},
            {"op": "disable-plugin", "id": "omarchy.dock"}]}]

    def test_baseline_does_not_reintroduce_removed_widgets(self):
        self.assertEqual(maintenance.migrate_config(self.config, self.migrations[:1], 0), self.config)

    def test_migrations_preserve_choices_and_are_retry_safe(self):
        result = maintenance.migrate_config(self.config, self.migrations, 0)
        self.assertEqual(result["bar"]["position"], "bottom")
        self.assertEqual(result["bar"]["layout"]["center"][0], {"id": "new.clock", "format": "HH:mm"})
        self.assertEqual(result["bar"]["layout"]["center"][1]["items"], ["Dictation"])
        self.assertEqual(result["bar"]["centerAnchor"], "new.clock")
        self.assertEqual(result["disabledPlugins"], ["new.clock", "omarchy.dock"])
        self.assertEqual(result["userSetting"], self.config["userSetting"])
        self.assertEqual(result, maintenance.migrate_config(result, self.migrations, 0))
        self.assertEqual(result, maintenance.migrate_config(result, self.migrations, 2))
        self.assertEqual(self.config["bar"]["layout"]["center"][0]["id"], "old.clock")

    def test_v46_bar_sections_are_accepted(self):
        config = {
            "version": 1,
            "bar": {
                "position": "top",
                "layout": {
                    "left": [],
                    "centerBegin": [{"id": "omarchy.indicators"}],
                    "center": [{"id": "omarchy.clock"}],
                    "centerEnd": [{"id": "omarchy.weather"}],
                    "right": [],
                    "tray": [{"id": "omarchy.agents"}],
                },
            },
            "plugins": [],
        }
        self.assertEqual(len(maintenance.layout_entries(config)), 4)

    def test_all_indicator_setting_is_preserved(self):
        self.config["bar"]["layout"]["center"][1]["items"] = []
        result = maintenance.migrate_config(self.config, self.migrations, 0)
        self.assertEqual(result["bar"]["layout"]["center"][1]["items"], [])

    def test_invalid_layout_or_newer_ledger_refused(self):
        for config, version in (({"version": 2}, 0), (self.config, 3)):
            with self.assertRaises(ValueError):
                maintenance.migrate_config(config, self.migrations, version)

    def test_disk_migration_backup_and_dry_run(self):
        core = self.root / "core"
        core.mkdir()
        (core / "layout-migrations.json").write_text(json.dumps(self.migrations))
        config = self.root / "shell.json"
        original = json.dumps(self.config)
        config.write_text(original)
        ctx = types.SimpleNamespace(source=None, core=core, config=config, state=self.root / "state")
        with contextlib.redirect_stdout(io.StringIO()):
            maintenance.migrate(ctx, dry_run=True)
            self.assertFalse(ctx.state.exists())
            self.assertEqual(config.read_text(), original)
            maintenance.migrate(ctx)
            self.assertEqual(next((ctx.state / "layout-backups").glob("*.json")).read_text(), original)
            modified = config.stat().st_mtime_ns
            maintenance.migrate(ctx)
            self.assertEqual(config.stat().st_mtime_ns, modified)

    def test_broken_qml_import_blocks_preflight(self):
        plugin = self.root / "plugin"
        plugin.mkdir()
        (plugin / "Broken.qml").write_text('import "missing/Helpers" as Helpers\n')
        ctx = maintenance.Context(ROOT)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertFalse(maintenance.check(ctx, plugin_override=plugin))
        self.assertIn("missing QML import", output.getvalue())

    def test_plugin_non_manifest_json_and_test_fixtures_are_ignored(self):
        plugin = self.root / "plugin"
        (plugin / "i18n").mkdir(parents=True)
        (plugin / "tests/qml").mkdir(parents=True)
        (plugin / "manifest.json").write_text(json.dumps({"id": "test.widget", "entryPoints": {"barWidget": "Panel.qml"}}))
        (plugin / "Panel.qml").write_text("import QtQuick\nItem {}\n")
        # Like Superwhisper's i18n/translation-manifest.json where "id" is Indonesian locale metadata
        (plugin / "i18n/translation-manifest.json").write_text(json.dumps({"id": {"lang": "Indonesian"}}))
        (plugin / "tests/qml/shell.qml").write_text('import "Model.js" as Model\nItem {}\n')
        ctx = maintenance.Context(ROOT)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertTrue(maintenance.check(ctx, plugin_override=plugin))

    def test_vendor_encoding_preserves_executable_content_and_links(self):
        original, encoded, decoded = [self.root / p for p in ("original", "encoded", "decoded")]
        original.mkdir()
        (original / "script").write_text("#!/bin/bash\necho hello\n")
        (original / "script").chmod(0o755)
        (original / "link").symlink_to("script")
        (original / "directory").mkdir()
        (original / "directory/file").write_text("content")
        (original / "directory-link").symlink_to("directory")
        maintenance.copy_vendor(original, encoded, encode=True)
        self.assertTrue((encoded / "executable_script").exists())
        self.assertEqual((encoded / "symlink_link").read_text(), "script\n")
        maintenance.copy_vendor(encoded, decoded, decode=True)
        self.assertEqual(maintenance.inventory(original), maintenance.inventory(decoded))

    def test_stage_refuses_existing_output_before_fetch(self):
        with patch.object(maintenance, "fetch_checkout") as fetch:
            with self.assertRaises(FileExistsError):
                maintenance.stage(maintenance.Context(ROOT), "v4.0.4", self.root)
            fetch.assert_not_called()

    def test_qtquick_color_collision_detection(self):
        consumer = '\nimport qs.Commons\nItem { property color foreground: Color.bar.text }\n'
        for qt_import in ('import QtQuick', 'import QtQuick 6.12', 'import QtQuick 6.13 // newer'):
            self.assertTrue(maintenance.color_import_collision(qt_import + consumer))
        for qt_import in ('import QtQuick 6.11', 'import QtQuick 2.15', 'import QtQuick as Quick'):
            self.assertFalse(maintenance.color_import_collision(qt_import + consumer))
        self.assertFalse(maintenance.color_import_collision('import QtQuick' + consumer.replace('Color.', 'Theme.Color.')))

    def test_vendor_patch_replays_on_pristine_shell(self):
        ctx = maintenance.Context(ROOT)
        if not ctx.vendor_patches():
            # No vendor patches recorded: verify the pinned shell has no Qt 6.12 color collisions.
            for path in (ctx.vendor / "shell").rglob("*.qml"):
                self.assertFalse(maintenance.color_import_collision(path.read_text()), f"collision in {path}")
            return
        candidate = self.root / 'vendor'
        candidate.mkdir()
        maintenance.copy_vendor(ctx.vendor / 'shell', candidate / 'shell', decode=True)
        expected = maintenance.inventory(candidate)
        for delta in reversed(ctx.vendor_patches()):
            maintenance.run('git', 'apply', '--reverse', str(delta), cwd=candidate)
        maintenance.apply_patches(candidate, ctx.vendor_patches())
        self.assertEqual(expected, maintenance.inventory(candidate))

    def test_patch_replay_detects_conflicts_and_preserves_installed_files(self):
        repo = self.root / "plugin"
        repo.mkdir()
        maintenance.run("git", "init", "-q", str(repo))
        (repo / "Widget.qml").write_text("one\ntwo\n")
        maintenance.run("git", "add", ".", cwd=repo)
        maintenance.run("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "core.hooksPath=/dev/null", "commit", "-qm", "fixture", cwd=repo)
        commit = maintenance.run("git", "rev-parse", "HEAD", cwd=repo)
        delta = self.root / "widget.patch"
        delta.write_text("--- a/Widget.qml\n+++ b/Widget.qml\n@@ -1,2 +1,2 @@\n one\n-two\n+three\n")
        pin = {"name": "plugin", "commit": commit, "patches": [delta]}
        ctx = types.SimpleNamespace(plugins=self.root)
        (repo / "Widget.qml").write_text("one\nthree\n")
        before = maintenance.inventory(repo)
        self.assertIn("matches recorded patches", maintenance.patch_status(ctx, pin))
        self.assertEqual(before, maintenance.inventory(repo))
        (repo / "Widget.qml").write_text("one\nextra edit\n")
        self.assertIn("unrecorded differences", maintenance.patch_status(ctx, pin))
        delta.write_text(delta.read_text().replace("-two", "-does not exist"))
        self.assertIn("patches conflict", maintenance.patch_status(ctx, pin))


if __name__ == "__main__":
    unittest.main()
