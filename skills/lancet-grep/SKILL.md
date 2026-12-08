---
name: lancet-grep
description: Search file contents with `lancet-grep` instead of grep, rg or the built-in Grep tool — it takes ripgrep's flags and prints ripgrep's output, and answers from an index that is checked against the files on disk, so large repositories search several times faster with nothing stale.
---

# lancet-grep

`lancet-grep` is ripgrep: same flags, same output, same exit codes (`0` match, `1` none, `2` error). Use it for every content search, the way you would use `rg`.

```bash
lancet-grep -n 'fn handle_request' src
lancet-grep -w -t rust spin_lock
lancet-grep -l TODO -g '!tests/**'
```

- **Large repository (≳ 5k files):** run `lancet-grep --index` once at its root. Later searches read only the files that can match. You don't need to re-run it after edits: every search re-checks what changed on disk, so results always match the files.
- `lancet-grep --index --status` shows what is indexed; delete `.lancet/` to remove the index.
- Without an index it searches like ripgrep does, so it is never slower to start with it.
- Narrow big result sets with ripgrep's own flags (`-m N`, `-g GLOB`, `-t TYPE`, `-l`) instead of piping through `head`.
