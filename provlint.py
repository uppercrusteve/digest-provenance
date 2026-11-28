#!/usr/bin/env python
"""digest 出处纪律检查器。

把「每条判断都要能追到具体仓库和抓取日期」写成事后可跑的静态规则，
并可选地把每条引用回查到当天的 raw.json 抓取记录——编出来的仓库会当场露馅。

用法:
    python provlint.py digest.md --raw raw.json --today 2026-11-29
    python provlint.py digest.md --raw raw.json --json

退出码: 0 干净 / 1 有违规 / 2 用法或读取错误
"""
import argparse
import datetime
import json
import os
import re
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

DEFAULT_SECTIONS = ("可借鉴模式", "反模式与坑", "转化机会")
HEADING_RX = re.compile(r"^#{1,6}\s+(.*?)\s*$")
CLAIM_RX = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*\S)\s*$")
URL_RX = re.compile(r"https?://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
BARE_RX = re.compile(
    r"(?<![\w/.:-])([A-Za-z0-9][A-Za-z0-9_.-]*)/([A-Za-z0-9][A-Za-z0-9_.-]*)(?![\w/])"
)
ISO_RX = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
REL_RX = re.compile(r"\bD-(\d{1,3})\b")
FENCE_RX = re.compile(r"^\s*(?:```|~~~)")

# 裸 token 里长得像 owner/repo 其实是路径的，无 --raw 时按形状判断要排掉
PATH_NOISE = frozenset({"bin/lib", "lib/evals", "evals/docs", "src/lib", "test/data"})

SEVERITY = {
    "PROV001": "error",
    "PROV002": "error",
    "PROV003": "error",
    "PROV004": "warn",
}


class Finding:
    __slots__ = ("line", "code", "message", "snippet")

    def __init__(self, line, code, message, snippet=""):
        self.line = line
        self.code = code
        self.message = message
        self.snippet = snippet

    @property
    def severity(self):
        return SEVERITY.get(self.code, "error")

    def as_dict(self):
        return {
            "line": self.line,
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "snippet": self.snippet,
        }


def split_sections(text):
    """按标题切段，返回 {标题: [(行号, 文本, 是否在围栏内)]}。围栏内的 # 不算标题。"""
    out, current, in_fence = {}, None, False
    for i, raw in enumerate(text.splitlines(), 1):
        if FENCE_RX.match(raw):
            if current is not None:
                out[current].append((i, raw, True))
            in_fence = not in_fence
            continue
        m = None if in_fence else HEADING_RX.match(raw)
        if m:
            current = m.group(1).strip()
            out.setdefault(current, [])
            continue
        if current is not None:
            out[current].append((i, raw, in_fence))
    return out


def load_raw_index(path):
    """fullName -> 抓取日期(YYYY-MM-DD)。raw.json 里没有的仓库就是编的。"""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        data = data.get("rows") or data.get("items") or []
    index = {}
    for row in data:
        fn = row.get("fullName") or row.get("full_name")
        if not fn:
            continue
        stamp = (row.get("collectedAt") or "")[:10]
        index[fn.lower()] = stamp
    return index


def citations_in(text, raw_index):
    """取出这一行里能落地的引用。有 raw_index 时裸 token 必须存在于抓取记录。"""
    found = []
    for m in URL_RX.finditer(text):
        found.append(f"{m.group(1)}/{m.group(2)}")
    stripped = URL_RX.sub(" ", text)
    for m in BARE_RX.finditer(stripped):
        token = f"{m.group(1)}/{m.group(2)}"
        low = token.lower()
        if low in PATH_NOISE:
            continue
        if raw_index is not None:
            if low in raw_index:
                found.append(token)
            continue
        found.append(token)
    # 去重保序
    seen, uniq = set(), []
    for t in found:
        if t.lower() not in seen:
            seen.add(t.lower())
            uniq.append(t)
    return uniq


def dates_in(text, today):
    """取出行内所有绝对日期与 D-n 相对日期，统一成 date 对象。"""
    out = []
    for m in ISO_RX.finditer(text):
        try:
            out.append(datetime.date.fromisoformat(m.group(1)))
        except ValueError:
            out.append(None)
    for m in REL_RX.finditer(text):
        out.append(today - datetime.timedelta(days=int(m.group(1))))
    return out


def lint(text, raw_index=None, today=None, window=7, sections=DEFAULT_SECTIONS):
    today = today or datetime.date.today()
    parsed = split_sections(text)
    findings = [
        Finding(0, "PROV002", f"缺少小节「{name}」", "") for name in sections if name not in parsed
    ]

    for name in sections:
        if name not in parsed:
            continue
        for lineno, raw, fenced in parsed[name]:
            if fenced:
                continue
            m = CLAIM_RX.match(raw)
            if not m:
                continue
            claim = m.group(1)
            snippet = claim[:70]

            cites = citations_in(claim, raw_index)
            if not cites:
                findings.append(
                    Finding(lineno, "PROV001", "这条判断没有可解析的 owner/repo 出处", snippet)
                )

            dates = [d for d in dates_in(claim, today) if d is not None]
            if not dates:
                findings.append(
                    Finding(lineno, "PROV002", "这条判断没有抓取日期（YYYY-MM-DD 或 D-n）", snippet)
                )
                continue

            lo = today - datetime.timedelta(days=window)
            fresh = [d for d in dates if lo <= d <= today]
            if not fresh:
                worst = max(dates)
                findings.append(
                    Finding(
                        lineno,
                        "PROV003",
                        f"日期 {worst.isoformat()} 超出 {window} 天窗口（{lo.isoformat()}..{today.isoformat()}）",
                        snippet,
                    )
                )
                continue

            if raw_index is not None:
                for cite in cites:
                    stamp = raw_index.get(cite.lower())
                    if stamp and stamp not in {d.isoformat() for d in fresh}:
                        findings.append(
                            Finding(
                                lineno,
                                "PROV004",
                                f"{cite} 的抓取日期是 {stamp}，与正文写的日期对不上",
                                snippet,
                            )
                        )

    findings.sort(key=lambda f: (f.line, f.code))
    return findings


def render_text(path, findings):
    lines = []
    for f in findings:
        tag = "WARN" if f.severity == "warn" else "ERR "
        lines.append(f"{path}:{f.line}: {tag} {f.code} {f.message}")
        if f.snippet:
            lines.append(f"    > {f.snippet}")
    errors = sum(1 for f in findings if f.severity == "error")
    warns = len(findings) - errors
    lines.append(f"--- {errors} error, {warns} warn")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="digest 出处纪律检查器")
    ap.add_argument("digest")
    ap.add_argument("--raw", help="当天 raw.json；给了就校验引用是否真被抓到")
    ap.add_argument("--today", help="基准日期 YYYY-MM-DD，默认今天")
    ap.add_argument("--window", type=int, default=7, help="允许的日期回溯天数，默认 7")
    ap.add_argument("--sections", default=",".join(DEFAULT_SECTIONS), help="要检查的小节，逗号分隔")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args(argv)

    try:
        with open(args.digest, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as e:
        print(f"读不到 digest: {e}", file=sys.stderr)
        return 2
    raw_index = None
    if args.raw:
        try:
            raw_index = load_raw_index(args.raw)
        except (OSError, json.JSONDecodeError) as e:
            print(f"读不到 raw.json: {e}", file=sys.stderr)
            return 2
    try:
        today = datetime.date.fromisoformat(args.today) if args.today else datetime.date.today()
    except ValueError:
        print("--today 要 YYYY-MM-DD", file=sys.stderr)
        return 2
    if args.window < 0:
        print("--window 不能为负", file=sys.stderr)
        return 2

    sections = tuple(s.strip() for s in args.sections.split(",") if s.strip())
    findings = lint(text, raw_index, today, args.window, sections)

    if args.json:
        print(json.dumps([f.as_dict() for f in findings], ensure_ascii=False, indent=1))
    else:
        print(render_text(args.digest, findings))
    return 1 if any(f.severity == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
