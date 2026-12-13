"""Verification trail. Every operation that changes or checks something appends one entry:
what ran, on which inputs (content hashes), what it produced, and the pass/fail of its checks.
verify/log.jsonl is machine-readable; verify/VERIFY.md is the human-readable trail.
"""
import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG, MD = ROOT / "verify" / "log.jsonl", ROOT / "verify" / "VERIFY.md"


def digest(path):
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12] if p.exists() else None


def record(op, inputs=(), outputs=(), checks=(), note=""):
    """checks: list of (status, message) with status in ✓ ✗ ⚠. Returns True when no ✗."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    rel = lambda p: str(Path(p).resolve().relative_to(ROOT)) if str(Path(p).resolve()).startswith(str(ROOT)) else str(p)
    entry = {"time": now, "op": op, "inputs": {rel(p): digest(p) for p in inputs},
             "outputs": {rel(p): digest(p) for p in outputs}, "checks": [list(c) for c in checks], "note": note,
             "ok": not any(c[0] == "✗" for c in checks)}
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    if not MD.exists():
        MD.write_text("# 验证记录\n\n每条：时间、操作、输入/输出（内容哈希）、检查结果。机器可读版本在 `log.jsonl`。\n\n")
    lines = [f"## {now} · {op} · {'通过' if entry['ok'] else '未通过'}"]
    if note:
        lines.append(note)
    lines += [f"- 输入 `{k}` ({v})" for k, v in entry["inputs"].items()]
    lines += [f"- 输出 `{k}` ({v})" for k, v in entry["outputs"].items()]
    lines += [f"  - {s} {m}" for s, m in entry["checks"]]
    with MD.open("a") as f:
        f.write("\n".join(lines) + "\n\n")
    return entry["ok"]
