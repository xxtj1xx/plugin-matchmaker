"""Offline 1.3 regression tests with isolated state and catalog files."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import library
import matchmaker
import store


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cache = self.root / "catalog.json"
        self.saved = self.root / "state" / "favorites.json"

    def refresh(self, **versions):
        payload = {"plugins": [dict(id=k, name=k, version=v) for k, v in versions.items()]}
        return store.refresh(self.cache, lambda *a, **kw: io.BytesIO(json.dumps(payload).encode()))

    def test_numeric_versions(self):
        self.assertTrue(library.newer("v1.10.2", "1.9.9"))
        self.assertTrue(library.newer("2", "1.10.2"))
        for remote in ("1.3.0+local", "1.3", "1.2", "2.0-rc1", "latest", ""):
            self.assertFalse(library.newer(remote, "1.3.0"))
        self.assertFalse(library.newer("1.2.3", ""))

    def test_manifest_precedence_and_damage(self):
        for folder, version in [("system", "1.0"), ("user", "1.2")]:
            path = self.root / folder / "demo/manifest.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(id="demo", version=version)))
        for name, body in [("bad", "{"), ("invalid", '{"id":"../bad"}'), ("oversize", " " * 66000)]:
            path = self.root / "user" / name / "manifest.json"
            path.parent.mkdir()
            path.write_text(body)
        self.assertEqual(library.installed([self.root/"system", self.root/"user"]), {"demo": "1.2"})

    def test_nested_builtin_and_hidden_user_copy(self):
        path = self.root / "shell/plugins/group/clock/clock.manifest.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(id="omarchy.clock", version="1")))
        hidden = self.root / ".config/omarchy/plugins/.backup/manifest.json"
        hidden.parent.mkdir(parents=True)
        hidden.write_text(json.dumps(dict(id="demo", version="3")))
        with patch.dict("os.environ", OMARCHY_PATH=str(self.root), HOME=str(self.root)):
            self.assertEqual(library.installed(), {"omarchy.clock": "1"})

    def test_favorites_survive_reopen(self):
        for key in ("demo.b", "demo.a", "demo.b"):
            library.set_favorite(key, True, self.saved)
        self.assertEqual(library.favorites(self.saved), ["demo.a", "demo.b"])
        self.assertEqual(self.saved.stat().st_mode & 0o777, 0o600)
        self.assertEqual(library.set_favorite("demo.a", False, self.saved), ["demo.b"])
        with self.assertRaises(ValueError):
            library.set_favorite("../bad", True, self.saved)

    def test_save_command_and_errors(self):
        with patch.object(library, "SAVED", self.saved), patch.object(matchmaker, "emit") as emit:
            self.assertEqual(matchmaker.main(["save","demo"]), 0)
            emit.assert_called_with({"favorites": ["demo"]})
            self.assertEqual(matchmaker.main(["forget","demo"]), 0)
            emit.assert_called_with({"favorites": []})
            self.assertEqual(matchmaker.main(["save","../"]), 1)

    def test_changes_are_between_successful_snapshots(self):
        self.assertNotIn("changes", self.refresh(a="1", b="2"))
        self.refresh(a="2", b="2", c="1")
        expected = {"a": "updated", "c": "new"}
        with self.assertRaises(ValueError):
            self.refresh()
        self.assertEqual(store.load(self.cache)["changes"], expected)
        self.assertEqual(self.refresh(a="2", b="2", c="1")["changes"], {})

    def test_local_versions_stay_out_of_cache(self):
        data = self.refresh(a="1.2", b="1.1")
        rows = [{"id":"a"}, {"id":"b"}]
        library.enrich(rows, data, {"a":"1.0.3"})
        self.assertTrue(rows[0]["upgrade"])
        self.assertFalse(rows[1]["installed"])
        self.assertNotIn("1.0.3", self.cache.read_text())

    def test_old_cache_and_malformed_changes(self):
        self.refresh(a="2")
        data = store.load(self.cache)
        data["changes"] = {"a":"unexpected", "missing":"new"}
        store.save(self.cache, data)
        self.assertEqual(store.load(self.cache)["changes"], {})
