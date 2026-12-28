# Dataset delivery checks

This offline CLI runs 12 checks on synthetic dataset delivery fixtures. Use it to see how common delivery problems appear before you review a real dataset. Some fixtures raise review flags by design. Each flag marks an item to inspect. No result grants permission to use data. Permissions need a separate review.

Run `python3.11 -B verify.py` before you regenerate any files. It performs a local integrity check of the checked-in files only.

## 行数对得上，数据就交付对了吗？

这是一个合成的小示例。按 `case_id` 核对，预期收到 `a` 和 `b`，实际收到 `a` 和 `a`。两边都是两行，只数行数看不出差别。在仓库根目录用 Python 3.11+ 运行下面的检查，只需标准库。

```sh
python3.11 -B audit.py coverage examples/runs.csv
```

`missing` 为 1，表示缺少 `b`。`repeated` 为 1，表示 `a` 多出一行。两项相加，`review` 为 2。退出码 1 提醒你复核这批数据，程序本身运行正常。

赛百闻数据（Sapien1） · [交付验收示例中的缺失与重复记录](https://sapien1.com/zh-Hans/ai-data-delivery-acceptance#check-what-the-new-delivery-covers) · [交付驗收範例中的遺漏與重複紀錄](https://sapien1.com/zh-Hant-TW/ai-data-delivery-acceptance#check-what-the-new-delivery-covers)

## Reproduce

Python 3.11+ · DuckDB 1.4.4 for Parquet and fixture regeneration

```sh
python3.11 -m pip install -r requirements.txt
python3.11 -B audit.py demo
python3.11 -B -m unittest -v
```

The `demo` command runs 12 examples and includes review flags by design. It exits `0` when it reproduces the expected flags. A named check exits `0` for no flags, `1` for flags and `2` for invalid input. One record can raise several flags, so counts can overlap.

| Check and reference | Input | What to inspect | Review flags | Engineering guide |
|---|---|---|---:|---|
| [`audio`](https://sapien1.com/research/audio-sample-count-after-resampling) | [`audio.csv`](examples/audio.csv) | Mono PCM16, integer milliseconds, sample count and availability at ticket opening, duplicate PCM across splits | 1 | [How to Verify Image, Video, Audio and Sensor Data](https://sapien1.com/research/images-video-and-sensor-data-guide) |
| [`boxes`](https://sapien1.com/research/annotation-export-yolo-coco) | [`coco.json`](examples/coco.json) | COCO pixel boxes and sibling YOLO `<image_id>.txt` files, zero-based category array order, six decimals | 0 | [How to Verify Image, Video, Audio and Sensor Data](https://sapien1.com/research/images-video-and-sensor-data-guide) |
| [`coverage`](https://sapien1.com/research/check-evaluation-case-ids) | [`runs.csv`](examples/runs.csv) | Expected versus observed case IDs, missing, extra and repeated runs | 2 | [How to Check Dataset Files, Schemas and Record IDs](https://sapien1.com/research/files-schemas-and-record-ids-guide) |
| [`jsonl`](https://sapien1.com/research/duplicate-json-keys) | [`rows.jsonl`](examples/rows.jsonl) | Repeated string IDs and duplicate JSON keys | 1 | [How to Check Technical Datasets Before Production](https://sapien1.com/research/choosing-and-checking-data-guide) |
| [`language`](https://sapien1.com/research/check-unicode-case-ids) | [`language.jsonl`](examples/language.jsonl) | Per-locale ID collisions after Unicode NFC normalization | 1 | [How to Test Multilingual and Speech AI Systems](https://sapien1.com/research/language-and-multilingual-tests-guide) |
| [`model`](https://sapien1.com/research/zero-shot-nli-label-order) | [`label-order.csv`](examples/label-order.csv) | Reads a synthetic CSV and counts positions where the model label order differs from the order expected by downstream code. | 2 | [Diagnose Model Behavior Before Rewriting Prompts](https://sapien1.com/research/model-behavior-and-prompts-guide) |
| [`parquet`](https://sapien1.com/research/check-parquet-evaluation-deliveries) | [`scores.parquet`](examples/scores.parquet) | Ordered case_id VARCHAR and score DOUBLE fields, nonblank unique IDs and finite scores in [0, 1] | 1 | [How to Check Dataset Files, Schemas and Record IDs](https://sapien1.com/research/files-schemas-and-record-ids-guide) |
| [`prompts`](https://sapien1.com/research/check-few-shot-prompt-overlap) | [`prompts.jsonl`](examples/prompts.jsonl) | Exact matches between example prompts and test prompts | 1 | [How to Audit a Benchmark From Tasks to Scores](https://sapien1.com/research/running-and-auditing-benchmarks-guide) |
| [`retrieval`](https://sapien1.com/research/prioritize-missing-search-judgments) | [`ranking.csv`](examples/ranking.csv) | Unique query-document pairs and missing judgments | 1 | [How to Evaluate Search and Retrieval Systems](https://sapien1.com/research/search-and-retrieval-evaluation-guide) |
| [`scores`](https://sapien1.com/research/a-scored-test-with-no-score) | [`scores.csv`](examples/scores.csv) | Accuracy among scored cases, separate count of missing results | 1 | [How to Interpret AI Model Evaluation Scores](https://sapien1.com/research/interpreting-evaluation-scores-guide) |
| [`service`](https://sapien1.com/zh-Hans/learn/prepare-a-data-sample) | [`service-cases.csv`](examples/service-cases.csv) | Original contacts with one consistent outcome and explicit review flags | 5 | [How to Check Technical Datasets Before Production](https://sapien1.com/research/choosing-and-checking-data-guide) |
| [`split`](https://sapien1.com/research/check-grouped-evaluation-splits) | [`episodes.csv`](examples/episodes.csv) | Test rows sharing batch and episode with training rows | 1 | [How to Audit a Benchmark From Tasks to Scores](https://sapien1.com/research/running-and-auditing-benchmarks-guide) |

[Full output](findings.json) · [Fixture generator](fixtures.py) · [Delivery and acceptance](https://sapien1.com/ai-data-delivery-acceptance)

## Model label order

This example uses a fictional model configuration. The model returns contradiction, neutral, entailment. The scoring code expects entailment, neutral, contradiction. The first and third positions disagree, so the count is 2 of 3. Neutral matches in both lists. Next, check the label mapping in the model configuration and map scores by label name before scoring.

```sh
python3.11 -B audit.py model examples/label-order.csv
```

## 客服工单

该检查把 8 条合成客服记录按客户与工单号归并为 7 张工单，要求单张工单内所有通话均为原始记录、结果一致且具备对应介质和结果的明确许可。过滤后有 2 张工单满足文本条件，这 2 张里有 1 张同时允许音频。筛选结果基于测试集内的合成许可字段，不构成真实合规授权或模型训练许可。

```sh
python3.11 -B audit.py service examples/service-cases.csv
```

This check groups 8 synthetic service contact rows into 7 tickets by client and ticket ID, requiring every call on a ticket to be original, share one outcome, and carry explicit permissions for the target medium and outcome. Across the fixture, 2 tickets qualify for text, and 1 of those 2 also qualifies for audio. Eligibility reflects synthetic permission fields in the fixture and grants no legal consent or training rights.

## 工业音频

这项检查扫描 48 段合成 PCM 信号，检出 1 段在工单开启后才就绪的音频，且训练集与测试集之间完全匹配的 PCM 波形为 0 例。时长校验通过采样点数与采样率计算，单元测试也会注入合成重复波形来验证查重检测。该检查覆盖音频时效、时长核算与跨集波形查重，不会推断任何工业或设备故障。

```sh
python3.11 -B audit.py audio examples/audio.csv
```

This check inspects 48 generated PCM signals, finding 1 recording available after ticket opening and 0 exact cross-split PCM matches. Duration checks compute length from sample count and sample rate, and a unit test uses a synthetic duplicate to verify match detection. The check covers timestamps, durations, and duplicate waveforms and infers no industrial faults.

这套本地命令行工具全程离线运行，直接校验交付文件的表结构、数据切分、标签、重复 ID、时序、评分和来源字段。运行指定检查时，无复核标记返回退出码 0，命中复核标记返回 1，输入异常返回 2。脚本跑通不代表获得数据共享授权，命中的告警项仍需人工复核。

[样本审阅](https://sapien1.com/zh-Hans/learn/prepare-a-data-sample) · [数据来源](https://sapien1.com/zh-Hans/dataset-evaluation)

[Python code · MIT](LICENSE) · [Original data and tables · CC BY 4.0](LICENSE-DATA.md) · [Citation](CITATION.cff)

[Provenance](provenance.json) · [SHA-256](SHA256SUMS) · [Verification](verify.py)
