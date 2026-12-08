use std::path::Path;
use std::process::{Command, Output};

fn grep(dir: &Path, args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_lancet-grep"))
        .current_dir(dir)
        .args(args)
        .output()
        .unwrap()
}

/// A path as rg prints it: with `\\` on Windows.
fn native(s: &str) -> String {
    s.replace('/', std::path::MAIN_SEPARATOR_STR)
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
        format!(
            "{}:1:fn alpha() {{}}\n{}:1:// alpha again\n",
            native("src/a.rs"),
            native("src/b.rs")
        )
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
    assert_eq!(
        String::from_utf8_lossy(&out.stdout),
        format!("{}\n", native("src/c.rs"))
    );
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

#[test]
fn skill_installs_for_each_agent_and_uninstalls_only_its_own() {
    let home = tempfile::tempdir().unwrap();
    let run = |cmd: &str| {
        Command::new(env!("CARGO_BIN_EXE_lancet-grep"))
            .args(["--skill", cmd])
            .env("HOME", home.path())
            .env("USERPROFILE", home.path())
            .output()
            .unwrap()
    };
    assert!(run("install").status.success());
    let claude = home.path().join(".claude/skills/lancet-grep/SKILL.md");
    let agents = home.path().join(".agents/skills/lancet-grep/SKILL.md");
    assert!(std::fs::read_to_string(&claude)
        .unwrap()
        .starts_with("---\nname: lancet-grep"));
    // A skill the user edited stays.
    std::fs::write(&agents, "mine").unwrap();
    assert!(run("uninstall").status.success());
    assert!(!claude.exists());
    assert_eq!(std::fs::read_to_string(&agents).unwrap(), "mine");
}
