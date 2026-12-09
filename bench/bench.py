#!/usr/bin/env python3
"""lancet-grep against indexed searchers (xgrep, Google codesearch, zoekt) and
full-scan ones (ripgrep, ugrep, The Silver Searcher, GNU grep, git grep) on
pinned open-source checkouts: search time, index build and update time, index
size, and whether results are fresh right after files change.

    python3 bench/bench.py                    # clones corpora into bench/corpora
    BENCH_CORPORA=/path python3 bench/bench.py django kubernetes

Needs hyperfine and the tools on PATH (a missing tool is skipped). Every tool
runs with its defaults except where noted, on a warm file cache. Writes
bench/RESULTS.md and bench/results.json.
"""
import json
import re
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
    "django": ("https://github.com/django/django", "5.1"),               # Python
    "cpython": ("https://github.com/python/cpython", "v3.13.0"),         # C, Python
    "vscode": ("https://github.com/microsoft/vscode", "1.95.0"),         # TypeScript
    "spring": ("https://github.com/spring-projects/spring-framework", "v6.1.14"),  # Java
    "kubernetes": ("https://github.com/kubernetes/kubernetes", "v1.31.0"),  # Go
    "rust": ("https://github.com/rust-lang/rust", "1.83.0"),             # Rust
    "linux": ("https://github.com/torvalds/linux", "v6.12"),             # C
}

# name, pattern, is_regex. Same queries on every corpus, picked to span rare
# literal, common identifier, regex with a literal, and a regex with none.
QUERIES = [
    ("rare literal", "unexpected EOF", False),
    ("common word", "return", False),
    ("regex with literal", r"[A-Za-z0-9_]+_lock\(", True),
    ("regex, no literal", r"[A-Z]{4}[0-9]{2}", True),
]


IXDIR = Path(tempfile.gettempdir()) / "lancet-grep-bench-ix"
# `lancet-grep --trust-index` skips the freshness check, as codesearch and zoekt do:
# the like-for-like comparison with them, on lancet-grep's index.
INDEXED = ["lancet-grep", "lancet-grep --trust-index", "xgrep", "codesearch", "zoekt"]
SCAN = ["lancet-grep --no-index", "ripgrep", "ugrep", "ag", "GNU grep", "git grep"]
# Untracked files planted before indexing, deleted and renamed afterwards.
GONE, MOVED, MOVED_TO, NEW = "lancet_bench_gone.txt", "lancet_bench_moved.txt", "lancet_bench_moved2.txt", "lancet_bench_new.txt"


def re2_literal(p):
    """`p` as an RE2 regex matching it literally (Python's re.escape also escapes
    spaces, which RE2 rejects)."""
    return re.sub(r"([\\.+*?()|\[\]{}^$])", r"\\\1", p)


def zoekt_query(p, rx):
    # case:yes, and the whole pattern as one quoted regex term (a bare space would
    # AND two terms). Inside quotes a backslash escapes, so regex backslashes double.
    term = (p if rx else re2_literal(p)).replace('\\', '\\\\').replace('"', '\\"')
    return 'case:yes regex:"' + term + '"'


def tools(cname):
    """name -> (argv builder, index build argv or None, env). Case-sensitive everywhere."""
    cs = str(IXDIR / f"{cname}.csearch")
    zk = str(IXDIR / f"{cname}.zoekt")
    # Every tool gets an explicit "." so none of them reads an empty stdin instead.
    t = {
        "lancet-grep": (lambda p, rx: [LG, "-n", p, "."] if rx else [LG, "-n", "-F", p, "."], [LG, "--index", "--rebuild"], {}),
        # The same binary reading the tree, as when no index has been built.
        "lancet-grep --trust-index": (lambda p, rx: [LG, "--trust-index", "-n", p, "."] if rx else [LG, "--trust-index", "-n", "-F", p, "."], None, {}),
        "lancet-grep --no-index": (lambda p, rx: [LG, "--no-index", "-n", p, "."] if rx else [LG, "--no-index", "-n", "-F", p, "."], None, {}),
        "ripgrep": (lambda p, rx: ["rg", "-n", p, "."] if rx else ["rg", "-n", "-F", p, "."], None, {}),
        # xgrep is smart-case by default; -s makes it case-sensitive like the rest.
        "xgrep": (lambda p, rx: ["xg", "-s", "--no-hints", "-e", p, "."] if rx else ["xg", "-s", "--no-hints", p, "."], ["xg", "init"], {}),
        "codesearch": (lambda p, rx: ["csearch", "-n", p if rx else re2_literal(p)], ["cindex", "-reset", "."], {"CSEARCHINDEX": cs}),
        "zoekt": (lambda p, rx: ["zoekt", "-index_dir", zk, zoekt_query(p, rx)], ["zoekt-index", "-index", zk, "-ignore_dirs", ".git,.hg,.svn,.lancet", "."], {}),
        "ugrep": (lambda p, rx: ["ugrep", "-rnI", "--ignore-files", p, "."] if rx else ["ugrep", "-rnI", "--ignore-files", "-F", p, "."], None, {}),
        "ag": (lambda p, rx: ["ag", "--nocolor", "-s", p, "."] if rx else ["ag", "--nocolor", "-s", "-Q", p, "."], None, {}),
        # GNU grep reads ignored and hidden files too: its counts differ.
        "GNU grep": (lambda p, rx: ["grep", "-rnIE", "--exclude-dir=.git", "--exclude-dir=.lancet", p, "."] if rx else ["grep", "-rnIF", "--exclude-dir=.git", "--exclude-dir=.lancet", p, "."], None, {}),
        "git grep": (lambda p, rx: ["git", "grep", "-n", "-E", p, "--", "."] if rx else ["git", "grep", "-n", "-F", p, "--", "."], None, {}),
    }
    return {k: v for k, v in t.items() if shutil.which(v[0]("x", False)[0])
            and (v[1] is None or shutil.which(v[1][0]))}


def version(name):
    exe = {"lancet-grep": LG, "lancet-grep --no-index": LG, "lancet-grep --trust-index": LG, "ripgrep": "rg", "xgrep": "xg", "ugrep": "ugrep", "git grep": "git",
           "ag": "ag", "GNU grep": "grep", "codesearch": None, "zoekt": None}[name]
    if exe is None:  # no --version: the Go module version installed
        bin_ = shutil.which({"codesearch": "csearch", "zoekt": "zoekt"}[name])
        out = subprocess.run(["go", "version", "-m", bin_], capture_output=True, text=True).stdout
        mod = next((l.split()[1:3] for l in out.splitlines() if l.strip().startswith("mod")), None)
        return f"{name} {mod[1]}" if mod else name
    out = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout
    return out.splitlines()[0] if out else "?"


def corpus(name):
    path = CORPORA / name
    if not path.exists():
        url, tag = CORPUS[name]
        CORPORA.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", tag, url, str(path)], check=True)
    return path


# A search slower than this is stopped and reported as "> 60 s" (glibc's regex
# engine behind git grep can take many minutes on a large tree).
SEARCH_LIMIT = 60


def lines(argv, cwd, env=None):
    """Matching lines, or None if the search ran past SEARCH_LIMIT."""
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, env={**os.environ, **(env or {})},
                           timeout=SEARCH_LIMIT)
    except subprocess.TimeoutExpired:
        return None
    return r.stdout.count(b"\n")


def hyperfine(argv, cwd, env=None):
    env = {**os.environ, **(env or {})}
    # A tool that takes seconds per search (git grep on a regex) gets 3 runs, not RUNS.
    t0 = time.perf_counter()
    subprocess.run(argv, cwd=cwd, capture_output=True, env=env)
    runs, warm = (3, 0) if time.perf_counter() - t0 > 3 else (RUNS, 2)
    with tempfile.NamedTemporaryFile(suffix=".json") as f:
        cmd = " ".join(shlex_quote(a) for a in argv)
        subprocess.run(
            # --output=pipe: some tools (ugrep, GNU grep) stop at the first match when
            # stdout is /dev/null, which is hyperfine's default.
            ["hyperfine", "-N", "-i", "--output=pipe", "-w", str(warm), "-r", str(runs), "--export-json", f.name, cmd],
            cwd=cwd, capture_output=True, check=True, env=env,
        )
        r = json.load(open(f.name))["results"][0]
        # hyperfine 1.x keeps "median" at the top; 2.x moves it under summary.
        median = r["median"] if "median" in r else r["summary"]["time_wall_clock"]["median"]
        return median * 1000


def shlex_quote(s):
    import shlex
    return shlex.quote(s)


def du(path):
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def xgrep_index_dir(cwd):
    out = subprocess.run(["xg", "status"], cwd=cwd, capture_output=True, text=True).stdout
    for line in out.splitlines():
        for word in line.split():
            if "/xgrep/" in word and Path(word).exists():
                return Path(word).parent if Path(word).is_file() else Path(word)
    return None


def update_argv(name, ix):
    """The command a user runs to bring the index up to date."""
    return [LG, "--index"] if name == "lancet-grep" else ix


def index_size(name, cwd, cname):
    return {
        "lancet-grep": lambda: du(cwd / ".lancet"),
        "xgrep": lambda: du(d) if (d := xgrep_index_dir(cwd)) else None,
        "codesearch": lambda: du(IXDIR / f"{cname}.csearch"),
        "zoekt": lambda: du(IXDIR / f"{cname}.zoekt"),
    }[name]()


def timed(argv, cwd, env):
    t0 = time.perf_counter()
    subprocess.run(argv, cwd=cwd, capture_output=True, check=True, env={**os.environ, **env})
    return time.perf_counter() - t0


def stdout(argv, cwd, env):
    return subprocess.run(argv, cwd=cwd, capture_output=True, env={**os.environ, **env}).stdout.decode(errors="replace")


def freshness(name, build, ix, cwd, env, stamp):
    """Right after indexing: edit a tracked file, add a file, delete one and rename
    one, then search at once. Then time the index update. Restores everything."""
    tracked = subprocess.run(["git", "ls-files", "*.py", "*.go", "*.c", "*.ts", "*.java", "*.rs"],
                             cwd=cwd, capture_output=True, text=True).stdout.split()
    # A file every tool searches: one ripgrep lists (tracked files can still be
    # ignored, as vscode's are), small, and with no local changes, since the checkout
    # below must not discard anyone's work.
    searched = set(subprocess.run(["rg", "--files"], cwd=cwd, capture_output=True, text=True).stdout.split())
    victim = next(p for p in tracked
                  if p in searched and (cwd / p).stat().st_size < 64 << 10
                  and subprocess.run(["git", "diff", "--quiet", "--", p], cwd=cwd).returncode == 0)
    find = lambda token: stdout(build(token, False)[:2] + ["--untracked"] + build(token, False)[2:]
                                if name == "git grep" else build(token, False), cwd, env)
    try:
        with open(cwd / victim, "a") as f:
            f.write(f"\n# {stamp}_edit\n")
        (cwd / NEW).write_text(f"{stamp}_new\n")
        (cwd / GONE).unlink()
        (cwd / MOVED).rename(cwd / MOVED_TO)
        moved = find(f"{stamp}_moved")
        fresh = {
            "edit": f"{stamp}_edit" in find(f"{stamp}_edit"),
            "new": f"{stamp}_new" in find(f"{stamp}_new"),
            "delete": find(f"{stamp}_gone").strip() == "",
            "rename": MOVED_TO in moved and MOVED + ":" not in moved,
        }
        update = None
        if ix:
            # The searches above may have started a rebuild in the background (xgrep
            # does, and refuses a second one): wait for it, then time a full update.
            for _ in range(300):
                try:
                    update = round(timed(update_argv(name, ix), cwd, env), 2)
                    break
                except subprocess.CalledProcessError as e:
                    msg = e.stderr.decode(errors="replace")
                    if "in progress" in msg:
                        time.sleep(1)
                        continue
                    # Reported as "–", with the tool's own message in the log.
                    print(f"{name}: update failed ({e.returncode}): {msg[:500]}", file=sys.stderr)
                    break
        return fresh, update
    finally:
        (cwd / NEW).unlink(missing_ok=True)
        (cwd / GONE).write_text(f"{stamp}_gone\n")
        if (cwd / MOVED_TO).exists():
            (cwd / MOVED_TO).rename(cwd / MOVED)
        subprocess.run(["git", "checkout", "-q", "--", victim], cwd=cwd)


def main():
    names = sys.argv[1:] or list(CORPUS)
    versions = {}
    res = {"machine": machine(), "versions": versions, "runs": RUNS, "corpora": {}}
    for cname in names:
        cwd = corpus(cname)
        ts = tools(cname)
        for n in ts:
            versions.setdefault(n, version(n))
        ls = subprocess.run(["git", "ls-files", "-z"], cwd=cwd, capture_output=True).stdout.split(b"\0")
        src = sum((cwd / p.decode()).stat().st_size for p in ls if p and (cwd / p.decode()).is_file())
        c = res["corpora"][cname] = {"files": len([p for p in ls if p]), "source_bytes": src, "commit": git_rev(cwd),
                                     "index": {}, "search": {}, "matches": {}, "fresh": {}}
        stamp = f"zq{int(time.time() * 1000)}x"
        (cwd / GONE).write_text(f"{stamp}_gone\n")
        (cwd / MOVED).write_text(f"{stamp}_moved\n")
        time.sleep(2)  # past any tool's racy window: the planted files are settled
        IXDIR.mkdir(parents=True, exist_ok=True)
        try:
            for tname, (build, ix, env) in ts.items():
                if ix:
                    print(f"[{cname}] index {tname}", file=sys.stderr)
                    secs = timed(ix, cwd, env)
                    c["index"][tname] = {"seconds": round(secs, 2), "bytes": index_size(tname, cwd, cname)}
            for qname, pat, rx in QUERIES:
                for tname, (build, _, env) in ts.items():
                    print(f"[{cname}] {qname}: {tname}", file=sys.stderr)
                    argv = build(pat, rx)
                    n = lines(argv, cwd, env)
                    if n is None:
                        c.setdefault("timeouts", {}).setdefault(qname, []).append(tname)
                        continue
                    c["matches"].setdefault(qname, {})[tname] = n
                    c["search"].setdefault(qname, {})[tname] = round(hyperfine(argv, cwd, env), 1)
            # --trust-index first: lancet-grep's own check updates the index it shares,
            # with the very changes the trust-index check then looks for.
            for tname, (build, ix, env) in sorted(ts.items(), key=lambda kv: kv[0] != "lancet-grep --trust-index"):
                print(f"[{cname}] freshness: {tname}", file=sys.stderr)
                fresh, update = freshness(tname, build, ix, cwd, env, stamp)
                c["fresh"][tname] = fresh
                if ix:
                    c["index"][tname]["update_seconds"] = update
        finally:
            (cwd / GONE).unlink(missing_ok=True)
            (cwd / MOVED).unlink(missing_ok=True)
            shutil.rmtree(IXDIR, ignore_errors=True)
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


def tname_timed_out(c, qname, tname):
    return tname in c.get("timeouts", {}).get(qname, [])


def ms_table(c, cols, label):
    out = [f"| {label} | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    for qname, row in c["search"].items():
        ref = c["matches"][qname].get("ripgrep")
        best = min((row[t] for t in cols if t in row), default=None)
        cells = []
        for t in cols:
            ms, n = row.get(t), c["matches"][qname].get(t)
            slow = tname_timed_out(c, qname, t)
            cell = f"> {SEARCH_LIMIT} s" if slow else "–" if ms is None else (f"**{ms:,.1f}**" if ms == best else f"{ms:,.1f}")
            if ms is not None and ref is not None and n != ref:
                cell += f" ({n:,})"
            cells.append(cell)
        out.append(f"| {qname} | " + " | ".join(cells) + " |")
    return out


FRESH = [("edit", "edited file"), ("new", "new file"), ("delete", "deleted file"), ("rename", "renamed file")]


def report(res):
    out = ["# Benchmark results", "",
           f"{res['machine']}. Warm file cache, median of {res['runs']} runs ([hyperfine](https://github.com/sharkdp/hyperfine) `-N --output=pipe`: every tool writes its full output; a tool taking over 3 s per search gets 3 runs). "
           "Generated by [`bench.py`](bench.py).", "",
           "Indexed searchers answer from an index built beforehand; full-scan ones read the tree on every search. "
           "`lancet-grep` checks that its index is current on every search; `lancet-grep --trust-index` skips that check, "
           "as codesearch and zoekt always do, and answers from the index as it is. "
           "Output lines are in parentheses where a tool differs from ripgrep: GNU grep also reads ignored and hidden files, "
           "codesearch and zoekt index files ripgrep skips and skip some it reads.", "",
           "Versions: " + "; ".join(f"`{v}`" for v in dict.fromkeys(res["versions"].values())), ""]
    for cname, c in res["corpora"].items():
        ix_cols = [t for t in INDEXED if t in res["versions"]]
        scan_cols = [t for t in SCAN if t in res["versions"]]
        out += [f"## {cname} ({c['commit']}, {c['files']:,} files, {c['source_bytes'] / 2**20:,.0f} MiB)", "",
                "Indexed search, ms:", ""] + ms_table(c, ix_cols, "Query") + [
                "", "Full scan, no index, ms:", ""] + ms_table(c, scan_cols, "Query") + [
                "", "| Index | build | update after 4 changes | size | size / source |", "|---|---:|---:|---:|---:|"]
        for t, ix in c["index"].items():
            size = f"{ix['bytes'] / 2**20:,.1f} MiB" if ix["bytes"] else "?"
            ratio = f"{ix['bytes'] / c['source_bytes']:.2f}×" if ix["bytes"] else "?"
            upd = f"{ix['update_seconds']:.2f} s" if ix.get("update_seconds") is not None else "–"
            out.append(f"| {t} | {ix['seconds']:.2f} s | {upd} | {size} | {ratio} |")
        out += ["", "Freshness: right after indexing, a tracked file is edited, a file added, one deleted and one renamed; then each is searched at once (full-scan tools always pass):", "",
                "| Tool | " + " | ".join(h for _, h in FRESH) + " |", "|---|" + ":---:|" * len(FRESH)]
        for t in ix_cols:
            f = c["fresh"].get(t)
            if f:
                out.append(f"| {t} | " + " | ".join("yes" if f[k] else "**stale**" for k, _ in FRESH) + " |")
        out.append("")
    return "\n".join(out)


def update_readme(res):
    """Rewrite the summary between the bench markers in README.md."""
    readme = HERE.parent / "README.md"
    start, end = "<!-- bench:start -->", "<!-- bench:end -->"
    text = readme.read_text()
    if start not in text or end not in text:
        return
    cols = [t for t in INDEXED if t in res["versions"]]
    refs = [t for t in ("lancet-grep --no-index", "ripgrep") if t in res["versions"]]
    rows = [(c, "rare literal") for c in res["corpora"]]
    if "linux" in res["corpora"]:
        rows.append(("linux", "regex with literal"))
    pat = {q: p for q, p, _ in QUERIES}
    out = [f"Search time after indexing; {res['machine']}; median of {res['runs']} runs ([full results](bench/RESULTS.md), [`bench.py`](bench/bench.py)):", "",
           "| Query | Tree | " + " | ".join(cols + [f"{t.replace(' --no-index', '')} (no index)" for t in refs]) + " |",
           "|---|---|" + "---:|" * (len(cols) + len(refs))]
    for cname, q in rows:
        row = res["corpora"][cname]["search"][q]
        best = min((row[t] for t in cols if t in row), default=None)
        cells = [("–" if t not in row else (f"**{row[t]:,.1f} ms**" if row[t] == best else f"{row[t]:,.1f} ms")) for t in cols]
        cells += [f"{row[t]:,.1f} ms" if t in row else "–" for t in refs]
        out.append(f"| `{pat[q]}` | {cname} | " + " | ".join(cells) + " |")
    if "linux" in res["corpora"]:
        c = res["corpora"]["linux"]
        out += ["", "Index on linux (build, update after 4 changes, size): " + "; ".join(
            f"{t} {v['seconds']:.1f} s, " + (f"{v['update_seconds']:.1f} s" if v.get("update_seconds") is not None else "–")
            + f", {v['bytes'] / 2**20:,.0f} MiB" for t, v in c["index"].items() if v["bytes"]) + "."]
    stale = {}
    for x in res["corpora"].values():
        for t, f in x["fresh"].items():
            for k, h in FRESH:
                if not f[k]:
                    stale.setdefault(t, set()).add(h)
    fresh_ok = [t for t in cols if t not in stale]
    out += ["", "Right after a file was edited, added, deleted or renamed: "
            + (", ".join(fresh_ok) + " returned current results" if fresh_ok else "no indexed tool returned current results")
            + ("; " + "; ".join(f"{t} missed the {', '.join(sorted(v))}" for t, v in stale.items()) if stale else "") + "."]
    i, j = text.index(start) + len(start), text.index(end)
    readme.write_text(text[:i] + "\n" + "\n".join(out) + "\n" + text[j:])


if __name__ == "__main__":
    main()
