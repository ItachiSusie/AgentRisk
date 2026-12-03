"""Codabench scoring entry point. Never executes participant code."""
import html
import json
import sys
from pathlib import Path
from metrics import read_jsonl, score_rows


def main():
    input_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "/app/input")
    output_dir = Path(sys.argv[2] if len(sys.argv) > 2 else "/app/output")
    output_dir.mkdir(parents=True, exist_ok=True)
    # Clear old scores before validation so a failed local rerun cannot retain a score.
    for filename in ("scores.json", "diagnostics.json", "detailed_results.html"):
        (output_dir / filename).unlink(missing_ok=True)
    config = json.loads((Path(__file__).parent / "task.json").read_text())
    predictions_path = input_dir / "res" / "predictions.jsonl"
    if not predictions_path.is_file():
        raise ValueError("Place predictions.jsonl directly at the root of your submission ZIP")
    if predictions_path.stat().st_size > 50 * 1024 * 1024:
        raise ValueError("predictions.jsonl exceeds the 50 MiB limit")
    gold = read_jsonl(input_dir / "ref" / "gold.jsonl")
    predictions = read_jsonl(predictions_path)
    scores, diagnostics = score_rows(gold, predictions, config["task"])
    (output_dir / "scores.json").write_text(json.dumps(scores, allow_nan=False), encoding="utf-8")
    (output_dir / "diagnostics.json").write_text(json.dumps(diagnostics, indent=2, allow_nan=False), encoding="utf-8")
    report = "<h1>AgentRisk — Subtask {}</h1><p>Development results on {} examples. Only the primary metric determines ranking.</p><pre>{}</pre>".format(
        config["task"], len(gold), html.escape(json.dumps(diagnostics, indent=2)))
    (output_dir / "detailed_results.html").write_text(report, encoding="utf-8")
    print(json.dumps(scores, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        print("SUBMISSION ERROR: " + str(error), file=sys.stderr)
        sys.exit(1)
