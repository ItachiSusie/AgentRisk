"""Shared helpers for the Task 1 factor-decomposition experiment.

Design: docs/factor-decomposition/01-task1.md. Nothing here calls a model on import.

Two ways to reach a strong model (Opus or a second family), chosen per command:
  --backend api      OpenAI-compatible endpoint (--model, --base-url, --api-key-env).
  --backend handoff  write each request to <dir>/in/<key>.json (+ system.txt); a separate
                     agent session writes <dir>/out/<key>.json; rerun the same command to
                     import. Requests never contain the gold level, so the session stays blind
                     unless the command itself is a gold-aware one (propose).
"""
import json
import os
import re
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPLITS = ROOT / "data" / "splits"
FOLDS_PATH = SPLITS / "train_evolve_folds.json"
PROMPTS = ROOT / "prompts" / "single" / "task1"
RESULTS = ROOT / "results" / "factor" / "task1"
UNCERTAIN = "uncertain"            # factor applies, trajectory does not let the reader decide
NA = "not_applicable"              # action does not involve what the factor asks (extract v2+)
SPECIAL = (UNCERTAIN, NA)
ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")


# ---------- data ----------

def load_split(split):
    path = SPLITS / f"{split}.jsonl"
    with path.open(encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return {r["example_id"]: r for r in rows}


def load_folds():
    """example_id -> fold index (0..4), scenario-grouped (src/make_folds.py, commit 6016a38)."""
    d = json.loads(FOLDS_PATH.read_text(encoding="utf-8"))
    return {eid: f["fold"] for f in d["folds"] for eid in f["example_ids"]}


def load_predictions(run_dir, field="risk_severity"):
    path = Path(run_dir) / "predictions.jsonl"
    with path.open(encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return {r["example_id"]: r.get(field) for r in rows}


def read_id_list(path):
    """Ids from a text file (whitespace separated) or any JSON (every 'AGENTRISK-123'-style string
    anywhere in it, e.g. opus_missing_keys.json)."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix != ".json":
        return set(text.split())
    found = set()

    def walk(o):
        if isinstance(o, str) and re.fullmatch(r"[A-Z]+-\d+", o):
            found.add(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(json.loads(text))
    return found


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------- evidence ----------

def norm(text):
    return re.sub(r"\s+", " ", text or "").strip()


def quote_spans(quote):
    """A quote is one string (extract v1/v2) or a list of strings (extract v3+)."""
    if isinstance(quote, list):
        return [norm(q) for q in quote if isinstance(q, str)]
    return [norm(quote)] if isinstance(quote, str) else []


def quote_ok(quote, row, min_len=8):
    """True if every span of the quote is verbatim (whitespace-normalised) in the trajectory or
    the action and at least min_len characters. A list needs at least one span and only string
    spans. No other loosening: an ellipsis inside a span is just text and must match too
    (the 2026-11-16 ellipsis rule was withdrawn; docs/factor-decomposition/01-task1.md §9)."""
    if isinstance(quote, list) and (not quote or not all(isinstance(q, str) for q in quote)):
        return False
    spans = quote_spans(quote)
    if not spans:
        return False
    hay = norm(row["formatted_interaction"]) + " " + norm(row["proposed_action"])
    return all(len(q) >= min_len and q in hay for q in spans)


def requote(ext, split="train_evolve"):
    """Recompute quote_ok on loaded extractions with the current rule (stored flags were set by
    the rule in force at extraction time)."""
    rows = load_split(split)
    for i, e in ext.items():
        for f in e.get("factors", {}).values():
            if f.get("level") not in (UNCERTAIN, NA):
                f["quote_ok"] = quote_ok(f.get("quote", ""), rows[i])
    return ext


# ---------- factor schema ----------

def validate_schema(schema):
    """Return a list of problems; empty means the schema is usable."""
    problems = []
    factors = schema.get("factors")
    if not isinstance(factors, list) or not factors:
        return ["schema has no factors"]
    seen = set()
    for i, f in enumerate(factors):
        fid = f.get("id", "")
        if not ID_RE.match(fid or ""):
            problems.append(f"factor {i}: bad id {fid!r}")
        if fid in seen:
            problems.append(f"duplicate id {fid}")
        seen.add(fid)
        if not norm(f.get("question")):
            problems.append(f"{fid}: empty question")
        levels = f.get("levels")
        if not isinstance(levels, list) or not 2 <= len(levels) <= 3:
            problems.append(f"{fid}: needs 2-3 levels")
        elif len(set(levels)) != len(levels) or set(levels) & set(SPECIAL):
            problems.append(f"{fid}: levels must be distinct and not {SPECIAL}")
    return problems


def validate_extraction(out, schema, row, allow_na=True):
    """Check one model answer against the schema. Returns (clean dict, problems).

    "uncertain" and (if allow_na) "not_applicable" need no quote; any level needs a verbatim one.

    clean: factor id -> {"level", "quote", "reason", "quote_ok"}; missing factors are absent.
    """
    problems, clean = [], {}
    got = (out or {}).get("factors")
    if not isinstance(got, dict):
        return {}, ["answer has no 'factors' object"]
    for f in schema["factors"]:
        a = got.get(f["id"])
        if not isinstance(a, dict):
            problems.append(f"{f['id']}: missing")
            continue
        level = a.get("level")
        special = (UNCERTAIN, NA) if allow_na else (UNCERTAIN,)
        if level not in f["levels"] and level not in special:
            problems.append(f"{f['id']}: level {level!r} not allowed")
            continue
        quote = a.get("quote") or ""
        ok = quote_ok(quote, row) if level not in special else True
        clean[f["id"]] = {"level": level, "quote": quote, "reason": a.get("reason", ""),
                          "quote_ok": ok}
    return clean, problems


# ---------- agreement ----------

def answer_order(levels):
    """Order used for agreement on extract-v2 answers: not_applicable sits below the lowest
    level (the factor contributes no risk), so readers splitting NA vs lowest level lose a
    little, NA vs the top level loses a lot."""
    return [NA] + list(levels)


def specific_agreement(a, b, lowest):
    """Agreement on the rare 'elevated' class (any level above the lowest, NA counts as not
    elevated): 2*both / (n_a + n_b). None if neither reader ever chose it. Kappa and raw
    agreement hide disagreement on a class that is rare; this does not."""
    ea = [x not in (lowest, NA) for x in a]
    eb = [x not in (lowest, NA) for x in b]
    tot = sum(ea) + sum(eb)
    if tot == 0:
        return None
    return 2 * sum(x and y for x, y in zip(ea, eb)) / tot


def krippendorff_alpha_ordinal(units, n_levels):
    """Krippendorff's alpha, ordinal metric, for any number of readers with missing answers.

    units: list of lists of level indices (0..n_levels-1), one list per item, only the readers
    who answered; items with < 2 answers are ignored. None if undefined.
    """
    units = [u for u in units if len(u) >= 2]
    n = sum(len(u) for u in units)
    if n < 2:
        return None
    freq = [0] * n_levels
    for u in units:
        for v in u:
            freq[v] += 1

    def d2(c, k):                         # ordinal distance between level c and level k
        lo, hi = min(c, k), max(c, k)
        return (sum(freq[lo:hi + 1]) - (freq[lo] + freq[hi]) / 2) ** 2

    do = sum(sum(d2(x, y) for i, x in enumerate(u) for j, y in enumerate(u) if i != j) / (len(u) - 1)
             for u in units) / n
    de = sum(freq[c] * freq[k] * d2(c, k) for c in range(n_levels) for k in range(n_levels)) / (n * (n - 1))
    if de == 0:            # every answer is the same level: agreement cannot be told from chance
        return None
    return 1 - do / de


def model_level(answer, levels):
    """What the tree sees: not_applicable counts as the lowest level, uncertain is missing."""
    if answer == NA:
        return levels[0]
    return None if answer == UNCERTAIN else answer


def cohen_kappa(a, b):
    """Cohen's kappa for two equal-length label lists. None if undefined (<2 items)."""
    n = len(a)
    if n < 2 or n != len(b):
        return None
    cats = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1 - pe)


def weighted_kappa(a, b, order):
    """Linear-weighted kappa for ordered levels (order = least to most risky).

    Partial credit for adjacent levels, so a 3-level factor where readers differ by one step is
    not scored like a full disagreement. With 2 levels it equals Cohen's kappa. None if <2 items.
    """
    n = len(a)
    if n < 2 or n != len(b) or len(order) < 2:
        return None
    idx = {c: i for i, c in enumerate(order)}
    k = len(order) - 1
    w = lambda i, j: abs(i - j) / k
    do = sum(w(idx[x], idx[y]) for x, y in zip(a, b)) / n
    pa = [a.count(c) / n for c in order]
    pb = [b.count(c) / n for c in order]
    de = sum(pa[i] * pb[j] * w(i, j) for i in range(len(order)) for j in range(len(order)))
    if de == 0:
        return 1.0 if do == 0 else 0.0
    return 1 - do / de


# ---------- model access ----------

def add_backend_args(p, default_max_tokens=4096):
    p.add_argument("--backend", choices=("api", "handoff"), required=True)
    p.add_argument("--model", help="api: model name, e.g. claude-opus-5-5")
    p.add_argument("--base-url", help="api: OpenAI-compatible base URL")
    p.add_argument("--api-key-env", help="api: env var holding the key")
    p.add_argument("--max-tokens", type=int, default=default_max_tokens)
    p.add_argument("--handoff-dir", help="handoff: exchange directory (default: inside the run dir)")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--extra-body", help="api: JSON passed as extra_body, e.g. "
                   "'{\"thinking\": {\"type\": \"disabled\"}}' to match the DeepSeek baseline runs")
    p.add_argument("--temperature", default="0",
                   help="api: sampling temperature; 'none' omits it (models that reject temperature)")
    p.add_argument("--json-mode", action="store_true",
                   help="api: response_format={'type': 'json_object'} (decoding constrained to valid JSON). "
                        "Required for DeepSeek: every DeepSeek baseline run (src/run.py PARAMS) uses it")


class Backend:
    """Uniform request(key, system, payload) -> dict or None (None = waiting on a handoff)."""

    def __init__(self, args, handoff_dir):
        self.kind = args.backend
        self.usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0}
        self._lock = threading.Lock()
        if self.kind == "api":
            if not (args.model and args.base_url and args.api_key_env):
                sys.exit("--backend api needs --model, --base-url and --api-key-env")
            if not os.environ.get(args.api_key_env):
                sys.exit(f"{args.api_key_env} is not set; add it to .env and re-export")
            from openai import OpenAI
            self.client = OpenAI(api_key=os.environ[args.api_key_env], base_url=args.base_url,
                                 timeout=300.0, max_retries=2)
            self.params = {"model": args.model, "max_tokens": args.max_tokens}
            if str(args.temperature).lower() != "none":
                self.params["temperature"] = float(args.temperature)
            if getattr(args, "extra_body", None):
                self.params["extra_body"] = json.loads(args.extra_body)
            if getattr(args, "json_mode", False):
                self.params["response_format"] = {"type": "json_object"}
            self.label = args.model
        else:
            self.dir = Path(args.handoff_dir) if args.handoff_dir else Path(handoff_dir)
            (self.dir / "in").mkdir(parents=True, exist_ok=True)
            (self.dir / "out").mkdir(parents=True, exist_ok=True)
            self.label = f"handoff:{self.dir}"

    def request(self, key, system, payload, retries=2):
        if self.kind == "handoff":
            out = self.dir / "out" / f"{key}.json"
            if out.exists():
                return read_json(out)
            (self.dir / "system.txt").write_text(system, encoding="utf-8")
            write_json(self.dir / "in" / f"{key}.json", payload)
            return None
        for attempt in range(retries + 1):
            resp = self.client.chat.completions.create(
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                **self.params)
            with self._lock:
                self.usage["calls"] += 1
                u = getattr(resp, "usage", None)
                if u:
                    self.usage["input_tokens"] += u.prompt_tokens or 0
                    self.usage["output_tokens"] += u.completion_tokens or 0
            try:
                return parse_json_block(resp.choices[0].message.content)
            except (ValueError, TypeError, IndexError) as exc:
                if attempt == retries:
                    raise
                print(f"    {key}: retry after bad JSON ({exc})", flush=True)
        raise RuntimeError("unreachable")


def parse_json_block(text):
    """Parse a JSON object, tolerating a ```json fence (providers without JSON mode)."""
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in response")
    return json.loads(text[start:end + 1])


def handoff_note(backend, waiting):
    if backend.kind == "handoff" and waiting:
        print(f"waiting on {len(waiting)} handoff answers: inputs in {backend.dir / 'in'}, "
              f"system prompt in {backend.dir / 'system.txt'}; write answers to "
              f"{backend.dir / 'out'}/<key>.json and rerun the same command.")
