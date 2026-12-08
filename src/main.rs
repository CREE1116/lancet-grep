//! `lancet-grep`: ripgrep on lancet's index. Every argument goes to `rg`,
//! except `--index ...` (manage the index), `--skill ...` and `--version`.

use std::ffi::OsString;
use std::io::Write;
use std::process::ExitCode;

const PROGRAM: &str = "lancet-grep";

fn main() -> ExitCode {
    let mut args: Vec<OsString> = std::env::args_os().collect();
    if args.is_empty() {
        args.push(PROGRAM.into());
    }
    args[0] = PROGRAM.into();
    if args.get(1).is_some_and(|a| a == "--index") {
        // `lancet-grep --index [PATH] [--status|--rebuild|--compact ...]`
        args.remove(1);
        args[0] = format!("{PROGRAM} --index").into();
        return lancet::cli::run_process_with(lancet::cli::index_main, args);
    }
    if args.get(1).is_some_and(|a| a == "--skill") {
        return skill(args.get(2).and_then(|a| a.to_str()));
    }
    if wants_version(&args[1..]) {
        let _ = writeln!(
            std::io::stdout(),
            "{PROGRAM} {} (lancet {})",
            env!("CARGO_PKG_VERSION"),
            lancet::VERSION
        );
        return ExitCode::SUCCESS;
    }
    lancet::cli::run_process_with(lancet::cli::rg_main, args)
}

/// `-V` / `--version` before any `--`, as ripgrep reads it.
fn wants_version(args: &[OsString]) -> bool {
    args.iter()
        .take_while(|a| *a != "--")
        .any(|a| a == "--version" || a == "-V")
}

const SKILL: &str = include_str!("../skills/lancet-grep/SKILL.md");

/// Where agents load user skills from: Claude Code, and Codex / Antigravity.
fn skill_dirs() -> Vec<std::path::PathBuf> {
    let home = std::env::var_os("HOME")
        .or_else(|| std::env::var_os("USERPROFILE"))
        .map(std::path::PathBuf::from);
    home.map(|h| {
        [".claude/skills", ".agents/skills"]
            .iter()
            .map(|d| h.join(d).join(PROGRAM))
            .collect()
    })
    .unwrap_or_default()
}

/// `--skill install|uninstall|print`: the agent skill that tells agents to search with lancet-grep.
fn skill(cmd: Option<&str>) -> ExitCode {
    let mut out = std::io::stdout();
    match cmd {
        Some("print") => {
            let _ = out.write_all(SKILL.as_bytes());
        }
        Some("install") => {
            for d in skill_dirs() {
                let f = d.join("SKILL.md");
                if let Err(e) = std::fs::create_dir_all(&d).and_then(|()| std::fs::write(&f, SKILL))
                {
                    eprintln!("{PROGRAM}: {}: {e}", f.display());
                    return ExitCode::from(2);
                }
                let _ = writeln!(out, "installed {}", f.display());
            }
        }
        Some("uninstall") => {
            for d in skill_dirs() {
                // Only a skill this binary wrote: leave one the user changed.
                let f = d.join("SKILL.md");
                if std::fs::read_to_string(&f).is_ok_and(|s| s == SKILL) {
                    let _ = std::fs::remove_file(&f);
                    let _ = std::fs::remove_dir(&d);
                    let _ = writeln!(out, "removed {}", f.display());
                }
            }
        }
        _ => {
            eprintln!("usage: {PROGRAM} --skill install|uninstall|print");
            return ExitCode::from(2);
        }
    }
    ExitCode::SUCCESS
}
