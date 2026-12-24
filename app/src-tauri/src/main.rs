// The Gyoza window: plain web pages in ../ui that read the knowledge factory through `kf`.
// While it is open it runs the daytime learning and the persistent agents' turns.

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
    // one loop: agents get their turn every 5 minutes, learning runs every 15, both after a short wait
    thread::spawn(|| {
        for tick in 1u64.. {
            thread::sleep(Duration::from_secs(5 * 60));
            let _ = run(&["agent".into(), "turn".into()]);
            if tick % 3 == 0 {
                let _ = run(&["watch".into()]);
            }
        }
    });
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![kf])
        .run(tauri::generate_context!())
        .expect("error while running Gyoza");
}
