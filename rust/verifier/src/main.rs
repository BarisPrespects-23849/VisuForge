//! visuforge-verify <dataset_dir> [--out verdicts.jsonl] [--repeat N] [--accepted-only]
use serde_json::{json, Value};
use std::io::Write;
use std::path::PathBuf;
use std::process::ExitCode;
use std::time::Instant;
use visuforge_verify::{load_dataset, verify_all};

fn usage() -> ExitCode {
    eprintln!("usage: visuforge-verify <dataset_dir> [--out verdicts.jsonl] [--repeat N] [--accepted-only]");
    ExitCode::from(2)
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut dir: Option<PathBuf> = None;
    let mut out: Option<PathBuf> = None;
    let mut repeat: usize = 1;
    let mut accepted_only = false;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--out" => {
                i += 1;
                match args.get(i) {
                    Some(p) => out = Some(PathBuf::from(p)),
                    None => return usage(),
                }
            }
            "--repeat" => {
                i += 1;
                match args.get(i).and_then(|s| s.parse().ok()) {
                    Some(n) if n >= 1 => repeat = n,
                    _ => return usage(),
                }
            }
            "--accepted-only" => accepted_only = true,
            "-h" | "--help" => return usage(),
            a if dir.is_none() && !a.starts_with("--") => dir = Some(PathBuf::from(a)),
            _ => return usage(),
        }
        i += 1;
    }
    let Some(dir) = dir else { return usage() };

    let t_load = Instant::now();
    let mut ds = match load_dataset(&dir) {
        Ok(d) => d,
        Err(e) => {
            eprintln!("error: {e}");
            return ExitCode::from(2);
        }
    };
    if accepted_only {
        ds.tasks.retain(|t| t.status() == Some("accepted"));
    }
    let load_ms = t_load.elapsed().as_secs_f64() * 1e3;

    let t0 = Instant::now();
    let mut verdicts = verify_all(&ds);
    for _ in 1..repeat {
        verdicts = std::hint::black_box(verify_all(std::hint::black_box(&ds)));
    }
    let elapsed_ms = t0.elapsed().as_secs_f64() * 1e3;

    let n = ds.tasks.len();
    let agree = verdicts.iter().filter(|v| v.agree).count();
    let undefined = verdicts
        .iter()
        .filter(|v| matches!(v.answer, Ok(None)))
        .count();
    let errors = verdicts.iter().filter(|v| v.answer.is_err()).count();

    if let Some(p) = &out {
        let f = match std::fs::File::create(p) {
            Ok(f) => f,
            Err(e) => {
                eprintln!("error: {}: {e}", p.display());
                return ExitCode::from(2);
            }
        };
        let mut w = std::io::BufWriter::new(f);
        for (t, v) in ds.tasks.iter().zip(&verdicts) {
            let mut rec = json!({
                "task_id": t.task_id,
                "family": t.family,
                "reference": t.reference,
                "rust_answer": match &v.answer { Ok(Some(a)) => a.clone(), _ => Value::Null },
                "agree": v.agree,
            });
            if let Err(e) = &v.answer {
                rec["error"] = Value::from(e.as_str());
            }
            if writeln!(w, "{rec}").is_err() {
                eprintln!("error: write failed");
                return ExitCode::from(2);
            }
        }
    }
    for (t, v) in ds.tasks.iter().zip(&verdicts) {
        if !v.agree {
            eprintln!(
                "DISAGREE {} ({}): reference={} rust={:?}",
                t.task_id, t.family, t.reference, v.answer
            );
        }
    }
    let total = (n * repeat) as f64;
    let summary = json!({
        "tasks": n,
        "scenes": ds.graphs.len(),
        "agree": agree,
        "disagree": n - agree,
        "undefined": undefined,
        "errors": errors,
        "repeat": repeat,
        "load_ms": (load_ms * 1000.0).round() / 1000.0,
        "elapsed_ms": (elapsed_ms * 1000.0).round() / 1000.0,
        "tasks_per_sec": if elapsed_ms > 0.0 { (total / (elapsed_ms / 1e3)).round() } else { 0.0 },
    });
    println!("{summary}");
    if agree == n {
        ExitCode::SUCCESS
    } else {
        ExitCode::from(1)
    }
}
