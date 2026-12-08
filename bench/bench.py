#!/usr/bin/env python3
"""Search speed, index cost and freshness: lancet-grep against ripgrep, xgrep,
ugrep and git grep on pinned open-source checkouts.

    python3 bench/bench.py                    # clones corpora into bench/corpora
    BENCH_CORPORA=/path python3 bench/bench.py django kubernetes

Needs hyperfine and the tools on PATH (a missing tool is skipped). Every tool
runs with its defaults except where noted, on a warm file cache. Writes
bench/RESULTS.md and bench/results.json.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORPORA = Path(os.environ.get("BENCH_CORPORA", HERE / "corpora"))
RUNS = int(os.environ.get("BENCH_RUNS", "10"))
LG = os.environ.get("LANCET_GREP", "lancet-grep")

CORPUS = {
    "django": ("https://github.com/django/django", "5.1"),
    "kubernetes": ("https://github.com/kubernetes/kubernetes", "v1.31.0"),
    "linux": ("https://github.com/torvalds/linux", "v6.12"),
}

# name, pattern, is_regex. Same queries on every corpus, picked to span rare
# literal, common identifier, regex with a literal, and a regex with none.
QUERIES = [
    ("rare literal", "unexpected EOF", False),
    ("common word", "return", False),
    ("regex with literal", r"[A-Za-z0-9_]+_lock\(", True),
    ("regex, no literal", r"[A-Z]{4}[0-9]{2}", True),
]


def tools():
    """name -> (argv builder, index build argv or None). Case-sensitive everywhere."""
    # Every tool gets an explicit "." so none of them reads an empty stdin instead.
    t = {
        "lancet-grep": (lambda p, rx: [LG, "-n", p, "."] if rx else [LG, "-n", "-F", p, "."], [LG, "--index", "--rebuild"]),
        "ripgrep": (lambda p, rx: ["rg", "-n", p, "."] if rx else ["rg", "-n", "-F", p, "."], None),
        # xgrep is smart-case by default; -s makes it case-sensitive like the rest.
        "xgrep": (lambda p, rx: ["xg", "-s", "--no-hints", "-e", p, "."] if rx else ["xg", "-s", "--no-hints", p, "."], ["xg", "init"]),
        "ugrep": (lambda p, rx: ["ugrep", "-rnI", "--ignore-files", p, "."] if rx else ["ugrep", "-rnI", "--ignore-files", "-F", p, "."], None),
        "git grep": (lambda p, rx: ["git", "grep", "-n", "-E", p, "--", "."] if rx else ["git", "grep", "-n", "-F", p, "--", "."], None),
    }
    return {k: v for k, v in t.items() if shutil.which(v[0]("x", False)[0])}


def version(name):
    exe = {"lancet-grep": LG, "ripgrep": "rg", "xgrep": "xg", "ugrep": "ugrep", "git grep": "git"}[name]
    out = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout
    return out.splitlines()[0] if out else "?"


def corpus(name):
    path = CORPORA / name
    if not path.exists():
        url, tag = CORPUS[name]
        CORPORA.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", tag, url, str(path)], check=True)
    return path


def lines(argv, cwd):
    r = subprocess.run(argv, cwd=cwd, capture_output=True)
    return r.stdout.count(b"\n")


def hyperfine(argv, cwd):
    with tempfile.NamedTemporaryFile(suffix=".json") as f:
        cmd = " ".join(shlex_quote(a) for a in argv)
        subprocess.run(
            # --output=pipe: some tools (ugrep, GNU grep) stop at the first match when
            # stdout is /dev/null, which is hyperfine's default.
            ["hyperfine", "-N", "-i", "--output=pipe", "-w", "2", "-r", str(RUNS), "--export-json", f.name, cmd],
            cwd=cwd, capture_output=True, check=True,
        )
        r = json.load(open(f.name))["results"][0]
        # hyperfine 1.x keeps "median" at the top; 2.x moves it under summary.
        median = r["median"] if "median" in r else r["summary"]["time_wall_clock"]["median"]
        return median * 1000


def shlex_quote(s):
    import shlex
    return shlex.quote(s)


def du(path):
    return sum(f.stat().st_size for f in Path(path).rglob("*") if f.is_file())


def xgrep_index_dir(cwd):
    out = subprocess.run(["xg", "status"], cwd=cwd, capture_output=True, text=True).stdout
    for line in out.splitlines():
        for word in line.split():
            if "/xgrep/" in word and Path(word).exists():
                return Path(word).parent if Path(word).is_file() else Path(word)
    return None


def build_index(name, argv, cwd):
    t0 = time.perf_counter()
    subprocess.run(argv, cwd=cwd, capture_output=True, check=True)
    secs = time.perf_counter() - t0
    size = du(cwd / ".lancet") if name == "lancet-grep" else (du(d) if (d := xgrep_index_dir(cwd)) else None)
    return secs, size


def freshness(name, build, cwd):
    """Edit a tracked file and add a new one right after indexing, then search at
    once: does the tool see both? Restores the checkout afterwards."""
    tracked = subprocess.run(["git", "ls-files", "*.py", "*.go", "*.c"], cwd=cwd, capture_output=True, text=True).stdout.split()
    # Only a file with no local changes: the checkout below must not discard anyone's work.
    victim = next(cwd / p for p in tracked
                  if subprocess.run(["git", "diff", "--quiet", "--", p], cwd=cwd).returncode == 0)
    new = cwd / "lancet_grep_bench_new.txt"
    stamp = f"zq{int(time.time() * 1000)}x"
    try:
        with open(victim, "a") as f:
            f.write(f"\n# {stamp}_edit\n")
        new.write_text(f"{stamp}_new\n")
        seen = []
        for token in (f"{stamp}_edit", f"{stamp}_new"):
            argv = build(token, False)
            if name == "git grep":
                argv = argv[:2] + ["--untracked"] + argv[2:]
            seen.append(lines(argv, cwd) > 0)
        return seen
    finally:
        new.unlink(missing_ok=True)
        subprocess.run(["git", "checkout", "-q", "--", str(victim.relative_to(cwd))], cwd=cwd)


def main():
    names = sys.argv[1:] or list(CORPUS)
    ts = tools()
    res = {"machine": machine(), "versions": {n: version(n) for n in ts}, "runs": RUNS, "corpora": {}}
    for cname in names:
        cwd = corpus(cname)
        files = int(subprocess.run(["git", "ls-files"], cwd=cwd, capture_output=True, text=True).stdout.count("\n"))
        c = res["corpora"][cname] = {"files": files, "commit": git_rev(cwd), "index": {}, "search": {}, "matches": {}, "fresh": {}}
        for tname, (build, ix) in ts.items():
            if ix:
                print(f"[{cname}] index {tname}", file=sys.stderr)
                secs, size = build_index(tname, ix, cwd)
                c["index"][tname] = {"seconds": round(secs, 2), "bytes": size}
        for qname, pat, rx in QUERIES:
            for tname, (build, _) in ts.items():
                print(f"[{cname}] {qname}: {tname}", file=sys.stderr)
                argv = build(pat, rx)
                c["matches"].setdefault(qname, {})[tname] = lines(argv, cwd)
                c["search"].setdefault(qname, {})[tname] = round(hyperfine(argv, cwd), 1)
        for tname, (build, ix) in ts.items():
            c["fresh"][tname] = freshness(tname, build, cwd)
    (HERE / "results.json").write_text(json.dumps(res, indent=2) + "\n")
    (HERE / "RESULTS.md").write_text(report(res))
    update_readme(res)
    print(report(res))


def git_rev(cwd):
    return subprocess.run(["git", "describe", "--tags", "--always"], cwd=cwd, capture_output=True, text=True).stdout.strip()


def machine():
    import platform
    cpu = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    if not cpu and Path("/proc/cpuinfo").exists():
        cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "")
    where = "GitHub Actions `ubuntu-latest`, " if os.environ.get("GITHUB_ACTIONS") else ""
    return f"{where}{cpu or platform.processor()}, {os.cpu_count()} threads, {platform.system()} {platform.release()}"


def report(res):
    ts = list(res["versions"])
    out = ["# Benchmark results", "",
           f"{res['machine']}. Warm file cache, median of {res['runs']} runs ([hyperfine](https://github.com/sharkdp/hyperfine) `-N --output=pipe`: every tool writes its full output). "
           "Generated by [`bench.py`](bench.py).", "",
           "Versions: " + "; ".join(f"`{v}`" for v in res["versions"].values()), ""]
    for cname, c in res["corpora"].items():
        out += [f"## {cname} ({c['commit']}, {c['files']:,} files)", "",
                "Search time in ms (lower is better); output lines in parentheses where a tool differs from ripgrep.", "",
                "| Query | " + " | ".join(ts) + " |", "|---|" + "---:|" * len(ts)]
        for qname, row in c["search"].items():
            ref = c["matches"][qname].get("ripgrep")
            cells = []
            for t in ts:
                ms, n = row.get(t), c["matches"][qname].get(t)
                cell = "–" if ms is None else f"{ms:,.1f}"
                if ms is not None and ref is not None and n != ref:
                    cell += f" ({n:,})"
                cells.append(cell)
            out.append(f"| {qname} | " + " | ".join(cells) + " |")
        out += ["", "| Index | build | size |", "|---|---:|---:|"]
        for t, ix in c["index"].items():
            size = f"{ix['bytes'] / 2**20:,.1f} MiB" if ix["bytes"] else "?"
            out.append(f"| {t} | {ix['seconds']:.2f} s | {size} |")
        out += ["", "Right after indexing, an edit to a tracked file and a new file, searched at once:", "",
                "| Tool | sees the edit | sees the new file |", "|---|:---:|:---:|"]
        for t, (e, n) in c["fresh"].items():
            out.append(f"| {t} | {'yes' if e else '**no**'} | {'yes' if n else '**no**'} |")
        out.append("")
    return "\n".join(out)


def update_readme(res):
    """Rewrite the summary table in README.md between the bench markers."""
    readme = HERE.parent / "README.md"
    start, end = "<!-- bench:start -->", "<!-- bench:end -->"
    text = readme.read_text()
    if start not in text or end not in text:
        return
    cols = [t for t in ("ripgrep", "xgrep", "lancet-grep") if t in res["versions"]]
    rows = [(c, "rare literal") for c in res["corpora"]]
    if "linux" in res["corpora"]:
        rows.append(("linux", "regex with literal"))
    pat = {q: p for q, p, _ in QUERIES}
    out = [f"Search time after indexing; {res['machine']}; median of {res['runs']} runs ([full results](bench/RESULTS.md), [`bench.py`](bench/bench.py)):", "",
           "| Query | Tree | " + " | ".join(cols) + " |", "|---|---|" + "---:|" * len(cols)]
    for cname, q in rows:
        row = res["corpora"][cname]["search"][q]
        best = min((row[t] for t in cols if t in row), default=None)
        cells = [("–" if t not in row else (f"**{row[t]:,.1f} ms**" if row[t] == best else f"{row[t]:,.1f} ms")) for t in cols]
        out.append(f"| `{pat[q]}` | {cname} | " + " | ".join(cells) + " |")
    sizes = [(c, x) for c, x in res["corpora"].items() if {"lancet-grep", "xgrep"} <= set(x["index"])]
    if sizes:
        c, x = sizes[-1]
        mib = lambda t: x["index"][t]["bytes"] / 2**20
        out += ["", f"Index size on {c}: lancet-grep {mib('lancet-grep'):,.0f} MiB, xgrep {mib('xgrep'):,.0f} MiB."]
    stale = sorted({t for x in res["corpora"].values() for t, f in x["fresh"].items() if not all(f)})
    out += ["", "Every tool found an edit and a new file made right after indexing." if not stale
            else "Right after indexing, an edit or a new file was missed by: " + ", ".join(stale) + "."]
    i, j = text.index(start) + len(start), text.index(end)
    readme.write_text(text[:i] + "\n" + "\n".join(out) + "\n" + text[j:])


if __name__ == "__main__":
    main()
