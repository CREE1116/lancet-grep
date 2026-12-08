use std::path::Path;
use std::process::{Command, Output};

fn grep(dir: &Path, args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_lancet-grep"))
        .current_dir(dir)
        .args(args)
        .output()
        .unwrap()
}

fn tree() -> tempfile::TempDir {
    let d = tempfile::tempdir().unwrap();
    std::fs::create_dir_all(d.path().join("src")).unwrap();
    std::fs::write(d.path().join("src/a.rs"), "fn alpha() {}\nlet beta = 1;\n").unwrap();
    std::fs::write(d.path().join("src/b.rs"), "// alpha again\n").unwrap();
    std::fs::write(d.path().join("notes.txt"), "nothing here\n").unwrap();
    d
}

#[test]
fn matches_ripgrep_output_and_exit_codes() {
    let d = tree();
    let ok = grep(d.path(), &["--sort", "path", "-n", "alpha"]);
    assert_eq!(ok.status.code(), Some(0));
    assert_eq!(
        String::from_utf8_lossy(&ok.stdout),
        "src/a.rs:1:fn alpha() {}\nsrc/b.rs:1:// alpha again\n"
    );
    assert_eq!(grep(d.path(), &["zzz_absent"]).status.code(), Some(1));
    assert_eq!(grep(d.path(), &["("]).status.code(), Some(2));
    // Byte-for-byte against ripgrep itself when it is installed.
    if let Ok(rg) = Command::new("rg")
        .current_dir(d.path())
        .args(["--sort", "path", "-n", "alpha"])
        .output()
    {
        assert_eq!(rg.stdout, ok.stdout);
    }
}

#[test]
fn index_flag_builds_an_index_that_searches_stay_fresh_on() {
    let d = tree();
    let built = grep(d.path(), &["--index"]);
    assert_eq!(built.status.code(), Some(0), "{built:?}");
    assert!(d.path().join(".lancet").is_dir());
    let status = grep(d.path(), &["--index", "--status"]);
    assert!(String::from_utf8_lossy(&status.stdout).contains("\"live_docs\""));
    // A file written after indexing is still found.
    std::fs::write(d.path().join("src/c.rs"), "alpha_new\n").unwrap();
    let out = grep(d.path(), &["-l", "alpha_new"]);
    assert_eq!(String::from_utf8_lossy(&out.stdout), "src/c.rs\n");
    // The index directory itself is never searched.
    let all = grep(d.path(), &["--files"]);
    assert!(!String::from_utf8_lossy(&all.stdout).contains(".lancet"));
}

#[test]
fn version_names_both_tools() {
    let d = tree();
    let v = String::from_utf8(grep(d.path(), &["--version"]).stdout).unwrap();
    assert!(
        v.starts_with("lancet-grep ") && v.contains("(lancet "),
        "{v}"
    );
    // After `--`, `--version` is a pattern, as in ripgrep.
    assert_eq!(grep(d.path(), &["--", "--version"]).status.code(), Some(1));
}
