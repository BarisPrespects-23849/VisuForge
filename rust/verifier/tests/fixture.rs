//! Integration tests on a small fixture copied from a generated dataset (outputs/sample).
use std::path::{Path, PathBuf};
use std::process::Command;

fn fixture() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/mini")
}

#[test]
fn library_agrees_with_every_fixture_reference() {
    let ds = visuforge_verify::load_dataset(&fixture()).unwrap();
    assert_eq!(ds.graphs.len(), 5);
    assert_eq!(ds.tasks.len(), 20);
    let v = visuforge_verify::verify_all(&ds);
    for (t, r) in ds.tasks.iter().zip(&v) {
        assert!(
            r.agree,
            "{} {}: ref {} got {:?}",
            t.task_id, t.family, t.reference, r.answer
        );
    }
    let fams: std::collections::BTreeSet<_> = ds.tasks.iter().map(|t| t.family.as_str()).collect();
    assert_eq!(fams.len(), 6, "fixture covers all six families");
}

#[test]
fn binary_reports_agreement_and_writes_verdicts() {
    let out = std::env::temp_dir().join(format!("vf_verdicts_{}.jsonl", std::process::id()));
    let o = Command::new(env!("CARGO_BIN_EXE_visuforge-verify"))
        .arg(fixture())
        .args(["--out", out.to_str().unwrap(), "--repeat", "3"])
        .output()
        .unwrap();
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    let summary: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(summary["tasks"], 20);
    assert_eq!(summary["agree"], 20);
    assert_eq!(summary["disagree"], 0);
    let lines = std::fs::read_to_string(&out).unwrap();
    assert_eq!(lines.lines().count(), 20);
    for l in lines.lines() {
        let r: serde_json::Value = serde_json::from_str(l).unwrap();
        assert_eq!(r["agree"], true);
        assert_eq!(r["reference"], r["rust_answer"]);
    }
    let _ = std::fs::remove_file(out);
}

#[test]
fn corrupted_reference_is_detected_with_exit_code_1() {
    // copy the fixture and flip one flow answer
    let dir = std::env::temp_dir().join(format!("vf_corrupt_{}", std::process::id()));
    let p = dir.join("private");
    std::fs::create_dir_all(p.join("scenes")).unwrap();
    for e in std::fs::read_dir(fixture().join("private/scenes")).unwrap() {
        let e = e.unwrap();
        std::fs::copy(e.path(), p.join("scenes").join(e.file_name())).unwrap();
    }
    let text = std::fs::read_to_string(fixture().join("private/tasks.jsonl")).unwrap();
    let mut flipped = false;
    let lines: Vec<String> = text
        .lines()
        .map(|l| {
            let mut v: serde_json::Value = serde_json::from_str(l).unwrap();
            if !flipped && v["family"] == "flow" {
                let b = v["reference"].as_bool().unwrap();
                v["reference"] = serde_json::Value::Bool(!b);
                flipped = true;
            }
            v.to_string()
        })
        .collect();
    assert!(flipped);
    std::fs::write(p.join("tasks.jsonl"), lines.join("\n") + "\n").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_visuforge-verify"))
        .arg(&dir)
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    let summary: serde_json::Value = serde_json::from_slice(&o.stdout).unwrap();
    assert_eq!(summary["disagree"], 1);
    let _ = std::fs::remove_dir_all(dir);
}
