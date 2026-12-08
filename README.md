<div align="center">

<img src="assets/logo.svg" width="88" height="88" alt="">

# lancet-grep

**ripgrep, byte for byte, on an index that is never stale.**

[![CI](https://github.com/CREE1116/lancet-grep/actions/workflows/ci.yml/badge.svg)](https://github.com/CREE1116/lancet-grep/actions/workflows/ci.yml)
[![crates.io](https://img.shields.io/crates/v/lancet-grep.svg)](https://crates.io/crates/lancet-grep)
[![License: MIT OR Apache-2.0](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg)](#license)

</div>

Same flags, same output, same exit codes as `rg`. Build an index once and repeated searches get several times faster; edit files as much as you like and results still match what is on disk, because every search re-checks changed files against the index.

<!-- bench:start -->
Search time after indexing; GitHub Actions `ubuntu-latest`, AMD EPYC 7763 64-Core Processor, 4 threads, Linux 7.0.0-1020-azure; median of 10 runs ([full results](bench/RESULTS.md), [`bench.py`](bench/bench.py)):

| Query | Tree | ripgrep | xgrep | lancet-grep |
|---|---|---:|---:|---:|
| `unexpected EOF` | django | 54.3 ms | **11.1 ms** | 225.4 ms |
| `unexpected EOF` | kubernetes | 138.6 ms | **32.1 ms** | 138.2 ms |
| `unexpected EOF` | linux | 340.6 ms | **71.0 ms** | 76.3 ms |
| `[A-Za-z0-9_]+_lock\(` | linux | 385.5 ms | 156.6 ms | **156.2 ms** |

Index size on linux: lancet-grep 186 MiB, xgrep 541 MiB.

Every tool found an edit and a new file made right after indexing.
<!-- bench:end -->

lancet-grep is a 4.2 MB binary; ripgrep's is 6.3 MB.

Output matches ripgrep's line for line, with one exception ripgrep has itself: in a binary file whose first NUL comes after a very long line, ripgrep's output depends on which files the same thread searched before. lancet-grep prints what ripgrep prints for that file searched alone.

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/CREE1116/lancet-grep/main/install.sh | sh     # macOS / Linux
irm https://raw.githubusercontent.com/CREE1116/lancet-grep/main/install.ps1 | iex         # Windows
brew tap CREE1116/lancet-grep https://github.com/CREE1116/lancet-grep && brew install lancet-grep   # Homebrew
cargo install lancet-grep                                                                  # from source
```

The scripts download a prebuilt binary, check it against the release's SHA256SUMS, and install it to `~/.local/bin` (`%LOCALAPPDATA%\lancet-grep\bin` on Windows).

## Use it as `rg`

lancet-grep takes ripgrep's arguments, so put it where `rg` is looked up. Agents and scripts that already call `rg` then use it without changes:

```bash
ln -s "$(command -v lancet-grep)" ~/.local/bin/rg   # ~/.local/bin must come before ripgrep on PATH
```

Swap `rg` only, not `grep`: grep's flags mean different things (`-r`, `-E`, the default of searching stdin).

## Agents

```bash
lancet-grep --skill install     # Claude Code, Codex and Antigravity
```

The skill tells the agent to search with lancet-grep and to run `--index` once in a large repository. Edits stay with the agent's own tools. `--skill uninstall` removes it; `--skill print` shows it.

## The index

```bash
lancet-grep --index              # build or update the index for this directory (.lancet/)
lancet-grep --index --status     # files, segments, size (JSON)
lancet-grep --index --rebuild    # start over
```

Without an index lancet-grep searches like ripgrep does. With one, it reads only the files that can match, plus any file changed since the index was written. Delete `.lancet/` to remove it.

lancet-grep is the search half of [lancet](https://github.com/CREE1116/lancet), the code and document toolkit for coding agents, and reads and writes the same index: the two can share one checkout.

## License

MIT OR Apache-2.0.
