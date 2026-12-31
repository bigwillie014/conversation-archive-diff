import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class DiffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.earlier = json.loads((EXAMPLES / "earlier.json").read_text())
        self.later = json.loads((EXAMPLES / "later.json").read_text())

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "archive_diff.py"), *args],
                              cwd=self.work, capture_output=True, text=True, timeout=5)

    def write(self, name, doc):
        path = self.work / name
        path.write_text(json.dumps(doc), encoding="utf-8")
        return path

    def diff(self, earlier, later):
        paths = [self.write("a.json", earlier), self.write("b.json", later)]
        originals = [p.read_bytes() for p in paths]
        result = self.cli("--json", *paths)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([p.read_bytes() for p in paths], originals)
        return json.loads(result.stdout)

    def test_demo_explains_equal_counts_and_unchanged_reorder(self):
        report = self.diff(self.earlier, self.later)
        self.assertEqual(report["earlier"], {"conversations": 3, "messages": 6})
        self.assertEqual(report["later"], report["earlier"])
        records = {r["conversation"]: r for r in report["conversations"]}
        self.assertEqual(records["map-desk"]["messages_edited"], {"reply": ["text"]})
        self.assertEqual(records["print-room"]["status"], "unchanged")
        self.assertEqual(records["seed-library"]["messages_added"], ["second-note"])
        self.assertEqual(records["seed-library"]["messages_absent"], ["first-note"])
        self.assertEqual(records["seed-library"]["messages_edited"], {})

    def test_reordering_either_snapshot_keeps_entire_report_identical(self):
        expected = self.diff(self.earlier, self.later)
        for snapshot in (self.earlier, self.later):
            snapshot["conversations"].reverse()
            for conversation in snapshot["conversations"]:
                conversation["messages"].reverse()
        self.assertEqual(self.diff(self.earlier, self.later), expected)

    def test_same_message_id_in_another_conversation_is_independent(self):
        later = copy.deepcopy(self.earlier)
        later["conversations"][0]["messages"][0]["text"] += " Updated."
        changed = [r for r in self.diff(self.earlier, later)["conversations"] if r["status"] == "changed"]
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0]["conversation"], "map-desk")
        self.assertEqual(changed[0]["messages_edited"], {"question": ["text"]})

    def test_parent_role_and_title_changes_are_distinct(self):
        later = copy.deepcopy(self.earlier)
        later["conversations"][0]["title"] = "New private title"
        later["conversations"][0]["messages"][1].update(parent_id=None, role="user")
        first = self.diff(self.earlier, later)["conversations"][0]
        self.assertEqual(first["metadata"], ["title"])
        self.assertEqual(first["messages_edited"], {"reply": ["parent_id", "role"]})

    def test_conversation_ids_added_and_absent(self):
        later = copy.deepcopy(self.earlier)
        later["conversations"][0]["id"] = "map-counter"
        statuses = {r["conversation"]: r["status"] for r in self.diff(self.earlier, later)["conversations"]}
        self.assertEqual(statuses["map-desk"], "absent")
        self.assertEqual(statuses["map-counter"], "added")

    def test_outputs_omit_source_text_and_titles(self):
        paths = [self.write("a.json", self.earlier), self.write("b.json", self.later)]
        for options in ([], ["--json"]):
            result = self.cli(*options, *paths)
            self.assertEqual(result.returncode, 0)
            for snapshot in (self.earlier, self.later):
                for c in snapshot["conversations"]:
                    for private in [c["title"], *(m["text"] for m in c["messages"])]:
                        self.assertNotIn(private, result.stdout + result.stderr)

    def test_duplicate_or_malformed_inputs_do_not_produce_a_partial_report(self):
        dup_conversations = copy.deepcopy(self.earlier)
        dup_conversations["conversations"].append(dup_conversations["conversations"][0])
        dup_messages = copy.deepcopy(self.earlier)
        msgs = dup_messages["conversations"][0]["messages"]
        msgs.append(msgs[0])
        malformed = copy.deepcopy(self.earlier)
        del malformed["conversations"][0]["messages"][0]["text"]
        extra = copy.deepcopy(self.earlier)
        extra["conversations"][0]["unexpected"] = True
        old = self.write("old.json", self.earlier)
        for doc in (dup_conversations, dup_messages, malformed, extra):
            with self.subTest(document=doc):
                result = self.cli("--json", old, self.write("bad.json", doc))
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("later snapshot", result.stderr)

    def test_duplicate_json_keys_and_bad_id_fail_without_echoing_values(self):
        old = self.write("old.json", self.earlier)
        path = self.work / "bad.json"
        path.write_text('{"conversations":[],"conversations":[]}')
        self.assertIn("repeated JSON object key", self.cli(old, path).stderr)
        self.later["conversations"][0]["id"] = "do not print this value"
        result = self.cli(old, self.write("bad.json", self.later))
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("do not print this value", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_cli_check_and_usage_exit_codes(self):
        a = EXAMPLES / "earlier.json"
        self.assertEqual(self.cli().returncode, 0)
        self.assertEqual(self.cli("--check").returncode, 1)
        self.assertEqual(self.cli("--check", a, a).returncode, 0)
        self.assertEqual(self.cli(a).returncode, 2)
        self.assertEqual(self.cli(a, self.work / "missing.json").returncode, 2)
