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

| Query | Tree | lancet-grep | xgrep | codesearch | zoekt | lancet-grep (no index) | ripgrep (no index) |
|---|---|---:|---:|---:|---:|---:|---:|
| `unexpected EOF` | django | 12.3 ms | 11.0 ms | **1.7 ms** | 42.1 ms | 41.6 ms | 55.5 ms |
| `unexpected EOF` | cpython | 10.9 ms | 8.5 ms | **5.5 ms** | 42.5 ms | 43.4 ms | 27.9 ms |
| `unexpected EOF` | vscode | 11.9 ms | 12.4 ms | **2.0 ms** | 43.4 ms | 57.5 ms | 51.4 ms |
| `unexpected EOF` | spring | 14.9 ms | 16.3 ms | **1.7 ms** | 38.5 ms | 49.7 ms | 55.9 ms |
| `unexpected EOF` | kubernetes | 41.6 ms | 32.6 ms | **6.7 ms** | 48.4 ms | 149.2 ms | 139.0 ms |
| `unexpected EOF` | rust | 43.9 ms | 47.1 ms | **2.9 ms** | 46.4 ms | 208.4 ms | 165.8 ms |
| `unexpected EOF` | linux | 76.7 ms | 70.2 ms | **17.6 ms** | 81.2 ms | 542.2 ms | 346.7 ms |
| `[A-Za-z0-9_]+_lock\(` | linux | 155.9 ms | **152.1 ms** | 1,291.6 ms | 6,897.9 ms | 569.9 ms | 383.8 ms |

Index on linux (build, update after 4 changes, size): lancet-grep 7.5 s, 1.7 s, 186 MiB; xgrep 6.8 s, –, 541 MiB; codesearch 12.1 s, 11.5 s, 155 MiB; zoekt 166.1 s, 166.2 s, 2,908 MiB.

Right after a file was edited, added, deleted or renamed: no indexed tool returned current results; codesearch missed the edited file, new file, renamed file; zoekt missed the deleted file, edited file, new file, renamed file; ag missed the edited file, renamed file; lancet-grep missed the edited file; lancet-grep --no-index missed the edited file; ripgrep missed the edited file; xgrep missed the edited file; ugrep missed the edited file.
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
