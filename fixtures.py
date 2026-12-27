"""Generate the numeric fixtures. The eight fictional service rows are supplied separately."""

import csv
import json
import struct
import wave
from pathlib import Path
import duckdb

HERE = Path(__file__).resolve().parent / "examples"


def generate(folder):
    folder.mkdir(exist_ok=True)
    examples = {
        "rows.jsonl": [{"id": k} for k in ("a", "b", "a")],
        "language.jsonl": [
            {"id": "é", "locale": "fr"},
            {"id": "e\u0301", "locale": "fr"},
            {"id": "é", "locale": "de"},
        ],
        "prompts.jsonl": [
            {"id": "E1", "split": "example", "prompt": "4 + 5"},
            {"id": "T1", "split": "test", "prompt": "4 + 5"},
            {"id": "T2", "split": "test", "prompt": "4 + 6"},
        ],
    }
    for name, rows in examples.items():
        (folder / name).write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
        )
    text = {
        "label-order.csv": 'position,model_label,expected_label\n0,contradiction,entailment\n1,neutral,neutral\n2,entailment,contradiction\n',
        "ranking.csv": "query_id,document_id,judgment\n1,A,1\n1,B,unknown\n2,B,0\n",
        "scores.csv": "case_id,correct\na,1\nb,0\nc,missing\n",
        "runs.csv": "case_id,set\na,expected\nb,expected\na,observed\na,observed\n",
        "episodes.csv": "batch,episode_index,split\nA,1,train\nA,1,test\nB,1,test\n",
        "7.txt": "0 0.20 0.25 0.20 0.30\n1 0.80 0.50 0.40 0.80\n",
    }
    for name, body in text.items():
        (folder / name).write_text(body, encoding="utf-8")
    coco = {
        "categories": [{"id": 42, "name": "one"}, {"id": 91, "name": "two"}],
        "images": [{"id": 7, "width": 100, "height": 200}],
        "annotations": [
            {"id": 1, "image_id": 7, "category_id": 42, "bbox": [10, 20, 20, 60]},
            {"id": 2, "image_id": 7, "category_id": 91, "bbox": [60, 20, 40, 160]},
        ],
    }
    (folder / "coco.json").write_text(
        json.dumps(coco, indent=2) + "\n", encoding="utf-8"
    )
    with duckdb.connect(":memory:", config={"threads": 1}) as db:
        db.execute(
            """COPY (SELECT * FROM
            (VALUES ('a', 1.0::DOUBLE), ('b', 0.1::DOUBLE), ('c', NULL))
            t(case_id,score)) TO ? (FORMAT PARQUET)""",
            [str(folder / "scores.parquet")],
        )
    # 48 distinct deterministic test signals, 100 ms of PCM at 8 kHz each.
    with (folder / "audio.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            ["clip", "split", "recorded_ms", "available_ms", "opened_ms", "duration_ms"]
        )
        for i in range(48):
            name = f"tone-{i:02}.wav"
            with wave.open(str(folder / name), "wb") as audio:
                audio.setparams((1, 2, 8000, 800, "NONE", "PCM"))
                pcm = [((j * (13 + i)) % 1024 - 512) * 8 for j in range(800)]
                audio.writeframes(struct.pack("<800h", *pcm))
            start = 1000 * (1 + i)
            writer.writerow(
                [
                    name,
                    "train" if i < 36 else "test",
                    start,
                    start + (900 if i == 47 else 200),
                    start + 500,
                    100,
                ]
            )


if __name__ == "__main__":
    generate(HERE)
