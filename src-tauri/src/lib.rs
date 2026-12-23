use serde_json::{Value, json};
use std::path::PathBuf;
use std::{
    io::{BufRead, BufReader, Write},
    process::{Child, ChildStdin, ChildStdout, Command, Stdio},
    sync::Mutex,
};
use tauri::{DragDropEvent, Emitter, Manager, WindowEvent};

#[derive(Default)]
struct PendingDrop {
    id: u64,
    files: Vec<PathBuf>,
}

fn handle_drop(window: &tauri::Window, event: &WindowEvent) {
    let WindowEvent::DragDrop(event) = event else {
        return;
    };
    let (position, id) = match event {
        DragDropEvent::Enter { position, .. } | DragDropEvent::Over { position } => {
            (position, None)
        }
        DragDropEvent::Drop { paths, position } => {
            let state = window.state::<Mutex<PendingDrop>>();
            let Ok(mut pending) = state.lock() else {
                return;
            };
            pending.id += 1;
            pending.files = paths
                .iter()
                .filter(|p| {
                    p.extension()
                        .is_some_and(|ext| ext.eq_ignore_ascii_case("pdf"))
                        && p.is_file()
                })
                .cloned()
                .collect();
            (position, Some(pending.id))
        }
        _ => {
            let _ = window.emit("pdf-drag", json!({"leave":true}));
            return;
        }
    };
    // Wry's WKWebView backend reports Cocoa points, WebView2 reports physical pixels.
    let scale = if cfg!(target_os = "macos") {
        1.0
    } else {
        window.scale_factor().unwrap_or(1.0)
    };
    let _ = window.emit(
        "pdf-drag",
        json!({"x":position.x/scale,"y":position.y/scale,"id":id}),
    );
}

struct Engine {
    child: Child,
    input: Option<ChildStdin>,
    output: BufReader<ChildStdout>,
}
impl Drop for Engine {
    fn drop(&mut self) {
        // EOF lets the worker remove temporary PDFs and its unpacked runtime.
        drop(self.input.take());
        for _ in 0..40 {
            if let Ok(Some(_)) = self.child.try_wait() {
                return;
            }
            std::thread::sleep(std::time::Duration::from_millis(25));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}
impl Engine {
    #[cfg(feature = "bundled-engine")]
    fn command() -> Result<Command, String> {
        let path = std::env::current_exe()
            .map_err(|e| e.to_string())?
            .with_file_name(format!("pdf-worker{}", std::env::consts::EXE_SUFFIX));
        Ok(Command::new(path))
    }

    #[cfg(not(feature = "bundled-engine"))]
    fn command() -> Result<Command, String> {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let python = if cfg!(windows) {
            ".venv/Scripts/python.exe"
        } else {
            ".venv/bin/python3"
        };
        let mut command = Command::new(root.join(python));
        command
            .args(["-E", "-s", "-X", "utf8", "-u"])
            .arg(root.join("engine/worker.py"));
        Ok(command)
    }

    fn start() -> Result<Self, String> {
        let mut command = Self::command()?;
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000);
        }
        let mut child = command
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .map_err(|e| format!("PDF engine: {e}"))?;
        Ok(Self {
            input: child.stdin.take(),
            output: BufReader::new(child.stdout.take().unwrap()),
            child,
        })
    }
    fn call(
        &mut self,
        mut message: Value,
        mut dropped: Option<Vec<PathBuf>>,
    ) -> Result<Value, String> {
        loop {
            writeln!(self.input.as_mut().expect("active engine"), "{message}")
                .map_err(|e| e.to_string())?;
            let mut line = String::new();
            if self
                .output
                .read_line(&mut line)
                .map_err(|e| e.to_string())?
                == 0
            {
                return Err("PDF engine stopped. Restart PDF Assistant.".into());
            }
            let v: Value = serde_json::from_str(&line).map_err(|e| e.to_string())?;
            let Some(kind) = v["request"].as_str() else {
                return Ok(v);
            };
            if kind == "order" {
                let (n, s, t, g): (usize, usize, usize, Vec<usize>) =
                    serde_json::from_value(v["args"].clone()).map_err(|e| e.to_string())?;
                message = match legal_pages::moved_order(n, s, t, &g) {
                    Ok(order) => json!({"value":order}),
                    Err(e) => json!({"error":e}),
                };
                continue;
            }
            if kind == "subset" {
                let (count, selected, extract): (usize, Vec<usize>, bool) =
                    serde_json::from_value(v["args"].clone()).map_err(|e| e.to_string())?;
                message = match legal_pages::page_subset(count, &selected, extract) {
                    Ok(order) => json!({"value":order}),
                    Err(e) => json!({"error":e}),
                };
                continue;
            }
            if kind == "pdf" {
                if let Some(paths) = dropped.take() {
                    message = json!({"value":paths});
                    continue;
                }
            }
            let dialog = rfd::FileDialog::new();
            let paths = match kind {
                "pdf" => dialog
                    .add_filter("PDF", &["pdf"])
                    .pick_files()
                    .unwrap_or_default(),
                "png" => dialog
                    .add_filter("PNG", &["png"])
                    .pick_files()
                    .unwrap_or_default(),
                "image" => dialog
                    .add_filter("Image", &["png", "jpg", "jpeg", "webp", "bmp"])
                    .pick_file()
                    .into_iter()
                    .collect(),
                "save" => dialog
                    .add_filter("PDF", &["pdf"])
                    .set_file_name(v["name"].as_str().unwrap_or("Document.pdf"))
                    .save_file()
                    .into_iter()
                    .collect(),
                _ => return Err("Unknown request".into()),
            };
            message = json!({"value":paths});
        }
    }
}
#[tauri::command]
async fn editor(app: tauri::AppHandle, action: String, payload: Value) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        // The webview can consume a native drop once. Never accept filesystem paths from JS.
        let dropped = if let Some(id) = payload["dropId"].as_u64() {
            if action != "open" && action != "insert_pdf" {
                return Err("Invalid drop action".into());
            }
            let pending = app.state::<Mutex<PendingDrop>>();
            let mut drop = pending.lock().map_err(|_| "Drop unavailable".to_string())?;
            if id != drop.id || drop.files.is_empty() {
                return Err("Выберите PDF-файл".into());
            }
            Some(std::mem::take(&mut drop.files))
        } else {
            None
        };
        let state = app.state::<Mutex<Option<Engine>>>();
        let mut guard = state.lock().map_err(|_| "Engine unavailable".to_string())?;
        if guard.is_none() {
            *guard = Some(Engine::start()?);
        }
        guard
            .as_mut()
            .unwrap()
            .call(json!({"action":action,"payload":payload}), dropped)
    })
    .await
    .map_err(|e| e.to_string())?
}
#[tauri::command]
fn startup_status(app: tauri::AppHandle, ready: bool) {
    if std::env::var("PDF_ASSISTANT_SMOKE").as_deref() == Ok("1") {
        eprintln!("PDF Assistant ready={ready}");
        app.exit(if ready { 0 } else { 1 });
    }
}

pub fn run() {
    tauri::Builder::default()
        .manage(Mutex::new(None::<Engine>))
        .manage(Mutex::new(PendingDrop::default()))
        .on_window_event(handle_drop)
        .invoke_handler(tauri::generate_handler![editor, startup_status])
        .run(tauri::generate_context!())
        .expect("Tauri startup failed");
}
