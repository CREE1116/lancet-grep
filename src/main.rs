//! `lancet-grep`: ripgrep on lancet's index. Every argument goes to `rg`,
//! except `--index ...` (manage the index) and `--version`.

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
