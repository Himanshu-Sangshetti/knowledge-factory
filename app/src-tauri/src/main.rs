// The Gyoza window. The screens are plain web pages in ../ui; every one of them reads the
// knowledge factory through the `kf` command below. While the app is open it also runs the
// daytime run every 15 minutes and gives each persistent agent its turn when it is due.

use std::path::PathBuf;
use std::process::Command;
use std::{thread, time::Duration};

/// Where `kf` is: KF_BIN, else the usual install places, else whatever is on PATH.
fn kf_bin() -> PathBuf {
    if let Ok(p) = std::env::var("KF_BIN") {
        return PathBuf::from(p);
    }
    let home = PathBuf::from(std::env::var("HOME").unwrap_or_default());
    [".local/bin/kf", ".knowledge-factory/bin/kf"]
        .iter()
        .map(|p| home.join(p))
        .find(|p| p.exists())
        .unwrap_or_else(|| PathBuf::from("kf"))
}

fn run(args: &[String]) -> Result<String, String> {
    let out = Command::new(kf_bin())
        .args(args)
        .output()
        .map_err(|e| format!("could not start kf: {e}"))?;
    if out.status.success() {
        Ok(String::from_utf8_lossy(&out.stdout).into_owned())
    } else {
        Err(String::from_utf8_lossy(&out.stderr).lines().last().unwrap_or("kf failed").to_string())
    }
}

#[tauri::command]
async fn kf(args: Vec<String>) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || run(&args))
        .await
        .map_err(|e| e.to_string())?
}

fn main() {
    thread::spawn(|| loop {
        let _ = run(&["agent".into(), "turn".into()]);
        thread::sleep(Duration::from_secs(60));
    });
    thread::spawn(|| loop {
        // watch.sh, when the setup made one, also refreshes the agent files after learning
        let script = PathBuf::from(std::env::var("HOME").unwrap_or_default()).join(".knowledge-factory/watch.sh");
        let _ = if script.exists() { Command::new(script).output().map(|_| ()).map_err(|e| e.to_string()) }
                else { run(&["watch".into()]).map(|_| ()) };
        thread::sleep(Duration::from_secs(15 * 60));
    });
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![kf])
        .run(tauri::generate_context!())
        .expect("error while running Gyoza");
}
