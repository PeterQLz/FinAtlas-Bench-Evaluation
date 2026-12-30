#!/usr/bin/env python3
"""Match macro anchors with local Qwen3.5-4B and compute unweighted micro P/R/F1.

The filename follows the published CLI spelling: evalutaion.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

from inference import (
    ROOT, PROTOCOL, LocalGenerator, add_model_args, append_jsonl, atomic_json,
    digest, fingerprint, get_data, load_jsonl, load_rows, model_settings,
    package_versions, parse_events, read_prompt, render, resolve_model, start_run,
    strict_json, validate_model_args,
)


MATCHING_POSTPROCESSOR = "maximum-one-to-one-v2"


def maximum_matching(edges, gold_count, prediction_count):
    """Maximum cardinality, then lower reference IDs and prediction IDs.

    Only model-proposed edges are eligible. No semantic links are invented.
    """
    adjacency = {g: sorted(p for a, p in edges if a == g) for g in range(gold_count)}

    def size(golds, available):
        owners = {}
        def augment(g, seen):
            for p in adjacency[g]:
                if p not in available or p in seen:
                    continue
                seen.add(p)
                if p not in owners or augment(owners[p], seen):
                    owners[p] = g
                    return True
            return False
        return sum(augment(g, set()) for g in golds)

    available = set(range(prediction_count))
    needed = size(range(gold_count), available)
    chosen = []
    for g in range(gold_count):
        if not needed:
            break
        for p in adjacency[g]:
            if p in available and size(range(g + 1, gold_count), available - {p}) == needed - 1:
                chosen.append((g, p))
                available.remove(p)
                needed -= 1
                break
    return chosen


def parse_matching(answer: str, gold: list[str], predicted: list[str]) -> dict:
    value = strict_json(answer.strip())
    keys = {"matches", "unmatched_reference_ids", "unmatched_prediction_ids"}
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError(f"Judge output must have exactly these keys: {sorted(keys)}")
    if any(not isinstance(value[k], list) for k in keys):
        raise ValueError("All judge fields must be arrays")
    gold_ids = {f"G{i + 1}" for i in range(len(gold))}
    pred_ids = {f"P{i + 1}" for i in range(len(predicted))}
    used_g, used_p = [], []
    for match in value["matches"]:
        if not isinstance(match, dict) or set(match) != {"reference_id", "prediction_id"}:
            raise ValueError("Each match must contain reference_id and prediction_id")
        g, p = match["reference_id"], match["prediction_id"]
        if not isinstance(g, str) or not isinstance(p, str) or g not in gold_ids or p not in pred_ids:
            raise ValueError("Judge returned an unknown reference or prediction ID")
        used_g.append(g)
        used_p.append(p)
    # BOOKKEEPING_FIX_V2: derive unmatched IDs from final matches.
    # A reused ID in matches is a conflict between proposed semantic edges.
    # Resolve it globally; unmatched arrays are rebuilt from the final matching.
    edges = {(int(g[1:]) - 1, int(p[1:]) - 1) for g, p in zip(used_g, used_p)}
    selected = maximum_matching(edges, len(gold), len(predicted))
    selected_g, selected_p = {g for g, p in selected}, {p for g, p in selected}
    return {"matches": [{"reference_id": f"G{g+1}", "prediction_id": f"P{p+1}"}
                        for g, p in selected],
            "unmatched_reference_ids": [f"G{g+1}" for g in range(len(gold)) if g not in selected_g],
            "unmatched_prediction_ids": [f"P{p+1}" for p in range(len(predicted)) if p not in selected_p]}


def empty_matching(gold, predicted):
    return {"matches": [], "unmatched_reference_ids": [f"G{i + 1}" for i in range(len(gold))],
            "unmatched_prediction_ids": [f"P{i + 1}" for i in range(len(predicted))]}


def metrics(records: list[dict]) -> dict:
    tp = sum(r["tp"] for r in records)
    fp = sum(r["fp"] for r in records)
    fn = sum(r["fn"] for r in records)
    empty = [r for r in records if r["reference_count"] == 0]
    return {
        "samples": len(records), "tp": tp, "fp": fp, "fn": fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        "format_failures": sum(r["format_failure"] for r in records),
        "empty_reference_samples": len(empty),
        "empty_reference_false_positive_rate": (
            sum(r["prediction_count"] > 0 for r in empty) / len(empty) if empty else None),
    }


def load_predictions(path: Path, rows: list[dict], data_hash: str):
    manifest_path = path.parent / "run.json"
    summary_path = path.parent / "summary.json"
    if not manifest_path.exists() or not summary_path.exists():
        raise ValueError("Predictions need run.json and a completed summary.json from inference.py")
    run = strict_json(manifest_path.read_text(encoding="utf-8"))
    summary = strict_json(summary_path.read_text(encoding="utf-8"))
    config = run["config"]
    if run["signature"] != fingerprint(config):
        raise ValueError("Inference manifest signature mismatch")
    if config.get("stage") != "inference" or config.get("data_sha256") != data_hash:
        raise ValueError("Inference manifest belongs to a different dataset or stage")
    if config.get("protocol") != PROTOCOL:
        raise ValueError("Inference protocol version mismatch")
    if not summary.get("complete") or summary.get("run_signature") != run["signature"]:
        raise ValueError("Inference did not finish. Resume inference before scoring.")
    selected = config["selected_rows"]
    if not isinstance(selected, list) or not selected or any(type(i) is not int for i in selected):
        raise ValueError("Invalid inference row selection")
    if len(selected) != len(set(selected)) or any(i < 0 or i >= len(rows) for i in selected):
        raise ValueError("Duplicate or out-of-range inference rows")
    chosen = [rows[i] for i in selected]
    records = load_jsonl(path)
    if set(records) != {r["id"] for r in chosen}:
        raise ValueError("Prediction records do not exactly cover the selected inference samples")
    for row in chosen:
        rec = records[row["id"]]
        if rec.get("input_hash") != row["input_hash"] or rec.get("row") != row["row"]:
            raise ValueError(f"Prediction input mismatch: {row['id']}")
        if not isinstance(rec.get("answer"), str):
            raise ValueError(f"Prediction has no answer string: {row['id']}")
    return chosen, records, run


def evaluation_main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    add_model_args(parser, model_flag="--judge-model", output_tokens=4096)
    parser.add_argument("--data", help="Same Parquet file used by inference")
    parser.add_argument("--predictions", required=True, type=Path, help="inference.py predictions.jsonl")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--prepare-only", action="store_true", help="Validate data and predictions without loading a judge")
    parser.add_argument("--score-only", action="store_true", help="Recompute metrics from existing judgments, without loading any model")
    parser.add_argument("--judge-retries", type=int, default=2)
    parser.add_argument("--judge-prompt", type=Path, default=ROOT / "prompts/macro-judge.md")
    args = parser.parse_args(argv)
    if args.prepare_only and args.score_only:
        raise ValueError("--prepare-only and --score-only are mutually exclusive")
    validate_model_args(args)
    if args.judge_retries < 0:
        raise ValueError("--judge-retries cannot be negative")
    data = get_data(args.data, args.offline)
    all_rows, data_hash = load_rows(data, references=True)
    rows, predictions, inference_run = load_predictions(args.predictions, all_rows, data_hash)
    system, user_template = read_prompt(args.judge_prompt)
    if "{reference_events_json}" not in user_template or "{predicted_events_json}" not in user_template:
        raise ValueError("Judge prompt must have both event list placeholders")
    parsed = {}
    for row in rows:
        try:
            parsed[row["id"]] = parse_events(predictions[row["id"]]["answer"])
        except ValueError:
            parsed[row["id"]] = None
    needs_judge = sum(bool(row["references"]) and bool(parsed[row["id"]]) for row in rows)
    if args.prepare_only:
        print(json.dumps({"samples": len(rows), "dataset_rows": len(all_rows),
                          "reference_anchors": sum(len(r["references"]) for r in rows),
                          "format_failures": sum(p is None for p in parsed.values()),
                          "samples_requiring_judge": needs_judge,
                          "model_loaded": False, "gpu_tested": False}, indent=2))
        return
    prompt = {"system": system, "user": user_template}
    common = {"stage": "evaluation", "protocol": PROTOCOL, "data_sha256": data_hash,
              "predictions_sha256": digest(args.predictions),
              "inference_signature": inference_run["signature"], "prompt": prompt,
              "selected_rows": [r["row"] for r in rows]}
    if args.score_only:
        run_path = args.output_dir / "run.json"
        if not run_path.exists():
            raise ValueError("--score-only requires an existing evaluation run")
        run = strict_json(run_path.read_text(encoding="utf-8"))
        if run["signature"] != fingerprint(run["config"]):
            raise ValueError("Evaluation manifest signature mismatch")
        if any(run["config"].get(k) != v for k, v in common.items()):
            raise ValueError("Cached judgments belong to different data, predictions, or prompt")
        config, spec = run["config"], None
    else:
        spec = resolve_model(args) if needs_judge else None
        config = {**common, "model": model_settings(args), "model_files": spec,
                  "versions": package_versions(), "judge_retries": args.judge_retries}
        run = start_run(args.output_dir, config, args.resume)
    judge_path = args.output_dir / "judgments.jsonl"
    cached = load_jsonl(judge_path, repair_tail=args.resume and not args.score_only)
    previous_attempts = {}
    if args.resume and not args.score_only:
        attempts = load_jsonl(args.output_dir / "judge_attempts.jsonl", repair_tail=True)
        for attempt in attempts.values():
            if attempt.get("run_signature") == run["signature"]:
                previous_attempts.setdefault(attempt.get("sample_id"), []).append(attempt)
    if set(cached) - {r["id"] for r in rows}:
        raise ValueError("Judge cache contains unknown sample IDs")
    generator, scored = None, []
    pending = []
    for index, row in enumerate(rows, 1):
        gold, pred = row["references"], parsed[row["id"]]
        binding = fingerprint({"reference": gold, "prediction": pred,
                               "input_hash": row["input_hash"]})
        format_failure = pred is None
        if format_failure:
            # One unmatched placeholder prediction; no malformed text goes to the judge.
            result = empty_matching(gold, ["<FORMAT_ERROR>"])
            kind = "prediction_format_failure"
        elif not gold or not pred:
            result, kind = empty_matching(gold, pred), "empty_set"
        elif row["id"] in cached:
            item = cached[row["id"]]
            if item.get("binding") != binding or item.get("run_signature") != run["signature"]:
                raise ValueError(f"Judge cache binding mismatch: {row['id']}")
            result = parse_matching(json.dumps(item["result"]), gold, pred)
            kind = "judge"
        else:
            if args.score_only:
                raise ValueError(f"No saved judgment for row {row['row']}; run without --score-only")
            result = None
            for old_attempt in previous_attempts.get(row["id"], []):
                try:
                    result = parse_matching(old_attempt["answer"], gold, pred)
                except ValueError:
                    continue
                append_jsonl(judge_path, {"id": row["id"], "binding": binding,
                    "run_signature": run["signature"], "result": result,
                    "matching_postprocessor": MATCHING_POSTPROCESSOR,
                    "recovered_attempt_id": old_attempt["id"]})
                print(f"Recovered saved judge response for row {row['row']} with one-to-one matching", flush=True)
                break
            references = [{"id": f"G{i + 1}", "anchor": a} for i, a in enumerate(gold)]
            proposed = [{"id": f"P{i + 1}", "anchor": a} for i, a in enumerate(pred)]
            user = render(user_template, reference_events_json=json.dumps(references, ensure_ascii=False),
                          predicted_events_json=json.dumps(proposed, ensure_ascii=False))
            for attempt in range(0 if result is not None else args.judge_retries + 1):
                if generator is None:
                    generator = LocalGenerator(args, spec)
                response = generator.generate(system, user, args.seed + row["row"] + attempt * 100000)
                try:
                    candidate = parse_matching(response["answer"], gold, pred)
                    error = None
                except ValueError as exc:
                    candidate, error = None, str(exc)
                append_jsonl(args.output_dir / "judge_attempts.jsonl",
                             {"id": f"{row['id']}:{time.time_ns()}", "sample_id": row["id"],
                              "attempt": attempt + 1, "run_signature": run["signature"],
                              **response, "validation_error": error})
                if candidate is not None:
                    result = candidate
                    append_jsonl(judge_path, {"id": row["id"], "binding": binding,
                                             "run_signature": run["signature"], "result": result,
                                             "matching_postprocessor": MATCHING_POSTPROCESSOR})
                    break
            if result is None:
                pending.append({"id": row["id"], "row": row["row"],
                                "reason": "Judge output validation failed; see judge_attempts.jsonl"})
                atomic_json(args.output_dir / "pending_judgments.json", pending)
                print(f"[{index}/{len(rows)}] PENDING row={row['row']}; continuing", flush=True)
                continue
            kind = "judge"
        prediction_count = 1 if format_failure else len(pred)
        tp = len(result["matches"])
        scored.append({"id": row["id"], "row": row["row"], "source": row["source"],
                       "reference_count": len(gold), "prediction_count": prediction_count,
                       "tp": tp, "fp": prediction_count - tp, "fn": len(gold) - tp,
                       "format_failure": format_failure, "method": kind, "matching": result})
        print(f"[{index}/{len(rows)}] TP={tp} FP={prediction_count-tp} FN={len(gold)-tp} ({kind})",
              flush=True)
    atomic_json(args.output_dir / "pending_judgments.json", pending)
    if pending:
        atomic_json(args.output_dir / "per_sample.partial.json", scored)
        atomic_json(args.output_dir / "partial_progress.json", {
            "complete": False, "processed_samples": len(scored),
            "pending_samples": len(pending), "total_samples": len(rows),
            "run_signature": run["signature"], "matching_postprocessor": "maximum-one-to-one-v2"})
        print(f"INCOMPLETE: {len(pending)} judge samples pending. No final score published. "
              "Rerun the same command to retry pending samples.", flush=True)
        return
    summary = {"complete": True, "protocol": PROTOCOL, "scope": "full" if len(rows) == len(all_rows) else "subset",
               "dataset_rows": len(all_rows), "run_signature": run["signature"],
               "overall": metrics(scored),
               "by_source": {source: metrics([r for r in scored if r["source"] == source])
                             for source in sorted({r["source"] for r in scored})},
               "by_reference_count": {
                   "zero": metrics([r for r in scored if r["reference_count"] == 0]),
                   "single": metrics([r for r in scored if r["reference_count"] == 1]),
                   "multiple": metrics([r for r in scored if r["reference_count"] > 1]),
               },
               "judge_reliability_validated": False,
               "matching_postprocessor": MATCHING_POSTPROCESSOR}
    atomic_json(args.output_dir / "per_sample.json", scored)
    atomic_json(args.output_dir / "metrics.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        evaluation_main()
    except KeyboardInterrupt:
        print("\nPaused. Completed judgments are saved. Rerun the same command with --resume.", file=sys.stderr)
        sys.exit(130)
    except (ValueError, OSError, RuntimeError, ImportError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
