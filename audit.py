"""Read local delivery metadata and report aggregate checks in JSON."""

import argparse
import csv
import hashlib
import json
import math
import re
import unicodedata
import wave
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = "https://sapien1.com"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def table(path, *columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        header = reader.fieldnames or []
        require(len(set(header)) == len(header), "Duplicate CSV columns")
        require(set(columns) <= set(header), "Missing CSV columns")
        rows = list(reader)
    require(
        rows and all(None not in r and None not in r.values() for r in rows),
        "Empty or malformed CSV",
    )
    require(
        all(r[k].strip() and r[k] == r[k].strip() for r in rows for k in columns),
        "Blank value or stray whitespace",
    )
    return rows


def unique_object(pairs):
    require(len(dict(pairs)) == len(pairs), "Duplicate JSON object keys")
    return dict(pairs)


def strict_json(text):
    def reject(_):
        raise ValueError("Non-finite JSON number")

    def finite(value):
        result = float(value)
        require(math.isfinite(result), "Non-finite JSON number")
        return result

    return json.loads(text, object_pairs_hook=unique_object, parse_constant=reject, parse_float=finite)


def records(path, *columns):
    rows = []
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            obj = strict_json(line)
            require(
                isinstance(obj, dict)
                and all(
                    isinstance(obj.get(k), str)
                    and obj[k].strip()
                    and obj[k] == obj[k].strip()
                    for k in columns
                ),
                "Expected a JSON object with non-empty string fields",
            )
            rows.append(obj)
    require(rows, "Empty input")
    return rows


def service(path):
    """Group all calls before checking origin, outcome and review permissions."""
    columns = (
        "fictional_client",
        "ticket_id",
        "record_id",
        "source",
        "matched_outcomes",
        "text_review",
        "audio_review",
        "outcome_review",
    )
    rows = table(path, *columns)
    ids = set()
    groups = defaultdict(list)
    for r in rows:
        record = r["fictional_client"], r["record_id"]
        require(record not in ids, "Repeated record_id for one client")
        ids.add(record)
        require(r["source"] in {"original", "synthetic", "rewritten"}, "Unknown source")
        require(
            all(r[k] in {"yes", "no", "unknown"} for k in columns[-3:]),
            "Invalid review flag",
        )
        outcomes = r["outcome_ids"].split("|") if r["outcome_ids"] else []
        require(
            len(outcomes) == int(r["matched_outcomes"]) == len(set(outcomes))
            and all(v and v == v.strip() for v in outcomes),
            "Outcome count mismatch",
        )
        groups[r["fictional_client"], r["ticket_id"]].append(r)
    originals = [
        g for g in groups.values() if all(r["source"] == "original" for r in g)
    ]
    linked = [
        g
        for g in originals
        if all(int(r["matched_outcomes"]) == 1 for r in g)
        and len({r["outcome_ids"] for r in g}) == 1
    ]

    def allowed(g, medium):
        return all(r[f"{medium}_review"] == r["outcome_review"] == "yes" for r in g)

    text = sum(allowed(g, "text") for g in linked)
    audio = sum(allowed(g, "audio") for g in linked)
    both = sum(allowed(g, "text") and allowed(g, "audio") for g in linked)
    return dict(
        rows=len(rows),
        tickets=len(groups),
        original=len(originals),
        one_outcome=len(linked),
        text=text,
        audio=audio,
        both=both,
        review=len(groups) - (text + audio - both),
    )


def jsonl(path):
    rows = records(path, "id")
    keys = {r["id"] for r in rows}
    return dict(
        rows=len(rows), duplicates=len(rows) - len(keys), review=len(rows) - len(keys)
    )


def language(path):
    rows = records(path, "locale", "id")
    raw = {(r["locale"], r["id"]) for r in rows}
    normalized = {(locale, unicodedata.normalize("NFC", key)) for locale, key in raw}
    return dict(
        rows=len(rows),
        repeated=len(rows) - len(raw),
        nfc_collisions=len(raw) - len(normalized),
        review=len(rows) - len(normalized),
    )


def model(path):
    rows = table(path, "position", "model_label", "expected_label")
    positions = {r["position"] for r in rows}
    require(positions == {str(i) for i in range(len(rows))}, "Expected positions 0 through n-1")
    model_labels = {r["model_label"] for r in rows}
    expected_labels = {r["expected_label"] for r in rows}
    require(
        len(model_labels) == len(rows) and model_labels == expected_labels,
        "Expected the same unique label set",
    )
    errors = sum(r["model_label"] != r["expected_label"] for r in rows)
    return dict(positions=len(rows), mismatches=errors, review=errors)


def split(path):
    rows = table(path, "batch", "episode_index", "split")
    require({r["split"] for r in rows} == {"train", "test"}, "Expected train and test")
    train = {(r["batch"], r["episode_index"]) for r in rows if r["split"] == "train"}
    test = [(r["batch"], r["episode_index"]) for r in rows if r["split"] == "test"]
    return dict(
        test_rows=len(test),
        shared_episodes=len(train & set(test)),
        review=sum(key in train for key in test),
    )


def coverage(path):
    rows = table(path, "case_id", "set")
    require({r["set"] for r in rows} == {"expected", "observed"}, "Expected both sets")
    expected = [r["case_id"] for r in rows if r["set"] == "expected"]
    observed = [r["case_id"] for r in rows if r["set"] == "observed"]
    require(len(set(expected)) == len(expected), "Repeated expected ID")
    missing = len(set(expected) - set(observed))
    extra = len(set(observed) - set(expected))
    repeated = len(observed) - len(set(observed))
    return dict(
        missing=missing,
        extra=extra,
        repeated=repeated,
        review=missing + extra + repeated,
    )


def prompts(path):
    rows = records(path, "id", "split", "prompt")
    require(
        {r["split"] for r in rows} == {"example", "test"}, "Expected example and test"
    )
    examples = {r["prompt"] for r in rows if r["split"] == "example"}
    tests = [r["prompt"] for r in rows if r["split"] == "test"]
    return dict(tests=len(tests), review=sum(t in examples for t in tests))


def scores(path):
    rows = table(path, "case_id", "correct")
    require(len({r["case_id"] for r in rows}) == len(rows), "Duplicate case ID")
    counts = Counter(r["correct"] for r in rows)
    require(set(counts) <= {"0", "1", "missing"}, "Expected 0, 1 or missing")
    denominator = counts["1"] + counts["0"]
    return dict(
        rows=len(rows),
        correct=counts["1"],
        scored=denominator,
        observed_accuracy=counts["1"] / denominator if denominator else None,
        review=counts["missing"],
    )


def retrieval(path):
    rows = table(path, "query_id", "document_id", "judgment")
    seen = set()
    unjudged = 0
    for r in rows:
        key = r["query_id"], r["document_id"]
        require(key not in seen, "Duplicate query and document pair")
        seen.add(key)
        require(r["judgment"] in {"0", "1", "unknown"}, "Bad judgment label")
        unjudged += r["judgment"] == "unknown"
    return dict(pairs=len(rows), review=unjudged)


def parquet(path):
    """Check an exact two-column contract. No remote URIs or glob expansion."""
    import duckdb

    try:
        return _check_parquet(path, duckdb)
    except duckdb.Error as exc:
        raise ValueError("Cannot read Parquet input") from exc


def _check_parquet(path, duckdb):
    resolved = path.resolve(strict=True)
    require(
        resolved.is_file() and not any(c in str(resolved) for c in "*?[]"),
        "Expected a single local Parquet file",
    )
    with duckdb.connect(
        ":memory:",
        config={
            "threads": 1,
            "memory_limit": "128MB",
            "autoinstall_known_extensions": False,
            "autoload_known_extensions": False,
        },
    ) as db:
        schema = db.execute(
            "DESCRIBE SELECT * FROM read_parquet(?)", [str(resolved)]
        ).fetchall()
        require(
            [col[:2] for col in schema]
            == [("case_id", "VARCHAR"), ("score", "DOUBLE")],
            "Expected case_id VARCHAR, score DOUBLE in that order",
        )
        n, missing, repeats, invalid = db.execute(
            """
            SELECT count(*), count(*) FILTER (WHERE case_id IS NULL OR trim(case_id)=''),
                   count(case_id) - count(DISTINCT case_id),
                   count(*) FILTER (WHERE score IS NULL OR NOT isfinite(score) OR score NOT BETWEEN 0 AND 1)
            FROM read_parquet(?)
        """,
            [str(resolved)],
        ).fetchone()
    require(n, "Empty Parquet file")
    return dict(
        rows=n,
        missing_ids=missing,
        repeated_ids=repeats,
        bad_scores=invalid,
        review=missing + repeats + invalid,
    )


def sibling(directory, filename):
    root = directory.resolve()
    candidate = (root / filename).resolve(strict=True)
    require(candidate.parent == root and candidate.is_file(), "Expected a sibling file")
    return candidate


def boxes(path):
    """Compare a COCO detection export to YOLO text files keyed by image ID."""
    coco = strict_json(path.read_text(encoding="utf-8"))
    categories = [c["id"] for c in coco["categories"]]
    images = {im["id"]: im for im in coco["images"]}
    require(
        categories and len(set(categories)) == len(categories), "Invalid category map"
    )
    require(images and len(images) == len(coco["images"]), "Invalid image map")
    require(
        all(type(k) is int for k in list(images) + categories), "Expected integer IDs"
    )
    require(
        all(
            type(im[k]) is int and im[k] > 0
            for im in images.values()
            for k in ("width", "height")
        ),
        "Invalid image dimensions",
    )
    expected = defaultdict(Counter)
    ids = set()
    for ann in coco["annotations"]:
        require(
            all(type(ann[k]) is int for k in ("id", "image_id", "category_id"))
            and all(type(v) in {int, float} for v in ann["bbox"]),
            "Expected integer annotation identifiers and numeric coordinates",
        )
        source = ann["image_id"]
        require(
            ann["id"] not in ids and source in images,
            "Duplicate or dangling annotation",
        )
        ids.add(ann["id"])
        w, h = images[source]["width"], images[source]["height"]
        x, y, bw, bh = ann["bbox"]
        require(0 <= x < x + bw <= w and 0 <= y < y + bh <= h, "Bad COCO pixel box")
        cls = categories.index(ann["category_id"])
        values = ((x + bw / 2) / w, (y + bh / 2) / h, bw / w, bh / h)
        expected[source][(cls, *(round(n, 6) for n in values))] += 1
    missing = extra = 0
    for image_id in images:
        actual = Counter()
        label = sibling(path.parent, f"{image_id}.txt")
        for row in label.read_text(encoding="utf-8").splitlines():
            cls, cx, cy, bw, bh = row.split()
            coords = list(map(float, (cx, cy, bw, bh)))
            require(
                0 <= int(cls) < len(categories)
                and all(math.isfinite(v) and 0 <= v <= 1 for v in coords)
                and min(coords[2:]) > 0
                and all(
                    width / 2 - 1e-6 <= center <= 1 - width / 2 + 1e-6
                    for center, width in zip(coords[:2], coords[2:], strict=True)
                ),
                "Bad YOLO coordinates",
            )
            actual[(int(cls), *(round(n, 6) for n in coords))] += 1
        missing += (expected[image_id] - actual).total()
        extra += (actual - expected[image_id]).total()
    return dict(
        images=len(images),
        boxes=len(ids),
        missing=missing,
        extra=extra,
        review=missing + extra,
    )


def audio(path):
    rows = table(
        path, "clip", "split", "recorded_ms", "available_ms", "opened_ms", "duration_ms"
    )
    require({r["split"] for r in rows} == {"train", "test"}, "Expected train and test")
    require(len({r["clip"] for r in rows}) == len(rows), "Duplicate clip name")
    previous = {"train": set(), "test": set()}
    late = misaligned = 0
    for row in rows:
        name = row["clip"]
        require(re.fullmatch(r"[\w-]+\.wav", name), "Expected a WAV filename")
        with wave.open(str(sibling(path.parent, name)), "rb") as wav:
            require(
                wav.getnchannels() == 1
                and wav.getsampwidth() == 2
                and wav.getframerate() > 0
                and wav.getnframes() > 0,
                "Expected mono PCM16",
            )
            n = wav.getnframes()
            samples = wav.readframes(n)
            require(len(samples) == 2 * n, "Truncated PCM")
            rate = wav.getframerate()
        previous[row["split"]].add((rate, hashlib.sha256(samples).digest()))
        start, uploaded, cutoff, duration = (
            int(row[k])
            for k in ("recorded_ms", "available_ms", "opened_ms", "duration_ms")
        )
        require(
            duration > 0 and (uploaded - start) * rate >= 1000 * n,
            "Clip available before recording ended",
        )
        late += uploaded > cutoff
        misaligned += duration * rate != 1000 * n
    shared = len(previous["train"] & previous["test"])
    return dict(
        clips=len(rows),
        late=late,
        duration_mismatches=misaligned,
        shared_pcm=shared,
        review=late + misaligned + shared,
    )


CHECKS = {
    "model": (model, "label-order.csv", "/research/zero-shot-nli-label-order"),
    "service": (
        service,
        "service-cases.csv",
        "/zh-Hans/learn/prepare-a-data-sample",
    ),
    "jsonl": (jsonl, "rows.jsonl", "/research/duplicate-json-keys"),
    "language": (language, "language.jsonl", "/research/check-unicode-case-ids"),
    "split": (split, "episodes.csv", "/research/check-grouped-evaluation-splits"),
    "coverage": (coverage, "runs.csv", "/research/check-evaluation-case-ids"),
    "prompts": (prompts, "prompts.jsonl", "/research/check-few-shot-prompt-overlap"),
    "scores": (scores, "scores.csv", "/research/a-scored-test-with-no-score"),
    "retrieval": (
        retrieval,
        "ranking.csv",
        "/research/prioritize-missing-search-judgments",
    ),
    "parquet": (
        parquet,
        "scores.parquet",
        "/research/check-parquet-evaluation-deliveries",
    ),
    "boxes": (boxes, "coco.json", "/research/annotation-export-yolo-coco"),
    "audio": (audio, "audio.csv", "/research/audio-sample-count-after-resampling"),
}


PLAYBOOKS = {
    "audio": "https://sapien1.com/research/images-video-and-sensor-data-guide",
    "boxes": "https://sapien1.com/research/images-video-and-sensor-data-guide",
    "coverage": "https://sapien1.com/research/files-schemas-and-record-ids-guide",
    "jsonl": "https://sapien1.com/research/choosing-and-checking-data-guide",
    "language": "https://sapien1.com/research/language-and-multilingual-tests-guide",
    "model": "https://sapien1.com/research/model-behavior-and-prompts-guide",
    "parquet": "https://sapien1.com/research/files-schemas-and-record-ids-guide",
    "prompts": "https://sapien1.com/research/running-and-auditing-benchmarks-guide",
    "retrieval": "https://sapien1.com/research/search-and-retrieval-evaluation-guide",
    "scores": "https://sapien1.com/research/interpreting-evaluation-scores-guide",
    "service": "https://sapien1.com/research/choosing-and-checking-data-guide",
    "split": "https://sapien1.com/research/running-and-auditing-benchmarks-guide"
}


def report(name, path):
    run, _, source = CHECKS[name]
    return {**run(path), "reference": SITE + source, "guide": PLAYBOOKS[name]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("check", choices=[*CHECKS, "demo"])
    cli.add_argument("file", type=Path, nargs="?")
    args = cli.parse_args()
    if (args.check == "demo") == bool(args.file):
        cli.error("Use demo without a file, or specify one check and one file")
    try:
        if args.check == "demo":
            out = {
                k: report(k, HERE / "examples" / filename)
                for k, (_, filename, _) in CHECKS.items()
            }
            expected = strict_json((HERE / "findings.json").read_text(encoding="utf-8"))
            require(out == expected, "Demo differs from findings.json")
            print(json.dumps(out, indent=2, sort_keys=True))
            return 0
        result = report(args.check, args.file)
    except (
        OSError,
        LookupError,
        ValueError,
        OverflowError,
        TypeError,
        ImportError,
        csv.Error,
        EOFError,
        wave.Error,
    ) as exc:
        cli.error(str(exc))
    print(json.dumps(result, indent=2))
    return int(result["review"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
