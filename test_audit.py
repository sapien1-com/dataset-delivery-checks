import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import duckdb

import audit
import fixtures


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.examples = audit.HERE / "examples"

    def test_all_checks(self):
        report = {
            k: audit.report(k, self.examples / file)
            for k, (_, file, _) in audit.CHECKS.items()
        }
        expected = json.loads(
            (audit.HERE / "findings.json").read_text(encoding="utf-8")
        )
        self.assertEqual(report, expected)
        self.assertEqual(report["service"]["text"], 2)
        self.assertEqual(report["service"]["audio"], 1)
        self.assertEqual(report["service"]["both"], 1)
        self.assertEqual(report["jsonl"]["duplicates"], 1)
        self.assertEqual(report["language"]["nfc_collisions"], 1)
        self.assertEqual(report["coverage"]["missing"], 1)
        self.assertEqual(report["coverage"]["repeated"], 1)
        self.assertEqual(report["scores"]["observed_accuracy"], 0.5)
        self.assertEqual(report["scores"]["scored"], 2)
        self.assertEqual(report["retrieval"]["review"], 1)
        self.assertEqual(report["prompts"]["review"], 1)
        self.assertEqual(report["split"]["shared_episodes"], 1)
        self.assertEqual(report["parquet"]["bad_scores"], 1)
        self.assertEqual(report["boxes"]["review"], 0)

    def test_regenerate(self):
        fixtures.generate(self.root)
        for k, (_, file, _) in audit.CHECKS.items():
            if k != "service":
                self.assertEqual(
                    audit.report(k, self.root / file),
                    audit.report(k, self.examples / file),
                )

    def test_every_call_must_qualify(self):
        path = self.root / "service.csv"
        with (self.examples / "service-cases.csv").open(
            newline="", encoding="utf-8"
        ) as f:
            original = list(csv.DictReader(f))
        for index, key, value, counts in [
            (1, "audio_review", "no", (2, 0)),
            (1, "outcome_review", "unknown", (1, 0)),
            (1, "outcome_ids", "OTHER", (1, 0)),
            (1, "source", "rewritten", (1, 0)),
            (2, "ticket_id", "T01", (2, 1)),
        ]:
            rows = [dict(row) for row in original]
            rows[index][key] = value
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            result = audit.service(path)
            self.assertEqual((result["text"], result["audio"]), counts)

    def test_audio_cutoff_duplicate_and_clock(self):
        fixtures.generate(self.root)
        manifest = self.root / "audio.csv"
        result = audit.audio(manifest)
        self.assertEqual(
            result,
            dict(clips=48, late=1, duration_mismatches=0, shared_pcm=0, review=1),
        )
        shutil.copyfile(self.root / "tone-00.wav", self.root / "tone-47.wav")
        self.assertEqual(audit.audio(manifest)["shared_pcm"], 1)
        manifest.write_text(manifest.read_text().replace(",100\n", ",99\n", 1))
        self.assertEqual(audit.audio(manifest)["duration_mismatches"], 1)

    def test_changed_boxes(self):
        shutil.copyfile(self.examples / "coco.json", self.root / "coco.json")
        labels = self.root / "7.txt"
        labels.write_text("0 0.20 0.25 0.20 0.30\n")
        self.assertEqual(audit.boxes(self.root / "coco.json")["missing"], 1)
        labels.write_text("1 0.20 0.25 0.20 0.30\n")
        self.assertEqual(audit.boxes(self.root / "coco.json")["extra"], 1)
        labels.write_text("1 1.0 0.20 0.60 0.20\n")
        with self.assertRaises(ValueError):
            audit.boxes(self.root / "coco.json")

    def test_model_labels(self):
        file = self.root / "order.csv"
        header = "position,model_label,expected_label\n"
        for rows, expected in [
            ("0,x,x\n1,y,y\n", 0),
            ("1,x,y\n0,y,x\n", 2),
        ]:
            file.write_text(header + rows)
            self.assertEqual(audit.model(file)["review"], expected)
        for values in ["0,x,x\n0,y,y\n", "0,x,x\n1,x,x\n", "0,x,y\n", "1,x,x\n"]:
            file.write_text(header + values)
            with self.assertRaises(ValueError):
                audit.model(file)

    def test_nonfinite_and_boolean_inputs(self):
        with self.assertRaises(ValueError):
            audit.strict_json('{"id":"A","score":1e999}')
        coco = json.loads((self.examples / "coco.json").read_text())
        coco["annotations"][0]["bbox"][0] = True
        bad = self.root / "coco.json"
        bad.write_text(json.dumps(coco))
        with self.assertRaises(ValueError):
            audit.boxes(bad)

    def test_guide_links(self):
        self.assertEqual(set(audit.CHECKS), set(audit.PLAYBOOKS))
        self.assertEqual(len(set(audit.PLAYBOOKS.values())), 8)

    def test_malformed_inputs(self):
        path = self.root / "bad"
        for malformed in [
            '{"id":"a","id":"b"}',
            '{"id":true}',
            '{"id":"two","x":NaN}',
            "",
        ]:
            path.write_text(malformed)
            with self.assertRaises(ValueError):
                audit.jsonl(path)
        with self.assertRaises(ValueError):
            audit.parquet(path)
        path.unlink()
        with duckdb.connect() as db:
            db.execute(
                "COPY (SELECT 1 AS case_id, 1::DOUBLE AS score) TO ? (FORMAT PARQUET)",
                [str(path)],
            )
        with self.assertRaises(ValueError):
            audit.parquet(path)


if __name__ == "__main__":
    unittest.main()
