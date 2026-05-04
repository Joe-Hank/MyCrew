// MyCrew Desktop — Tauri 主进程
//
// 职责:
//   1. 启动 Python sidecar (FastAPI 后端, 端口 18321)
//   2. 等待后端健康检查通过 (/api/health)
//   3. 创建主窗口, 加载前端页面
//   4. 应用退出时优雅关闭 sidecar
//
// Sidecar 说明:
//   - 后端由 PyInstaller 打包为 mycrew-backend.exe
//   - 开发模式下直接运行: python backend/main.py
//   - tauri.conf.json 中 externalBin 指向 binaries/mycrew-backend

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::sync::Mutex;
use std::time::Duration;
use tauri::Manager;
use tauri_plugin_shell::ShellExt;
use tauri_plugin_shell::process::CommandChild;

const BACKEND_URL: &str = "http://localhost:18321";
const HEALTH_ENDPOINT: &str = "/api/health";
const MAX_HEALTH_RETRIES: u32 = 30;
const HEALTH_RETRY_INTERVAL_MS: u64 = 500;

/// 存储 sidecar 子进程句柄，用于退出时清理
struct SidecarState(Mutex<Option<CommandChild>>);

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(SidecarState(Mutex::new(None)))
        .setup(|app| {
            let handle = app.handle().clone();

            // --- 启动 sidecar ---
            let shell = handle.shell();
            let sidecar_cmd = shell.sidecar("mycrew-backend")
                .expect("failed to create sidecar command");

            let (mut rx, child) = sidecar_cmd.spawn()
                .expect("failed to spawn sidecar");

            // 保存子进程句柄
            let state = handle.state::<SidecarState>();
            *state.0.lock().unwrap() = Some(child);

            // 在后台线程收集 sidecar 输出日志
            let handle_log = handle.clone();
            tauri::async_runtime::spawn(async move {
                use tauri_plugin_shell::process::CommandEvent;
                while let Some(event) = rx.recv().await {
                    match event {
                        CommandEvent::Stdout(line) => {
                            let text = String::from_utf8_lossy(&line);
                            println!("[backend:stdout] {}", text);
                        }
                        CommandEvent::Stderr(line) => {
                            let text = String::from_utf8_lossy(&line);
                            eprintln!("[backend:stderr] {}", text);
                        }
                        CommandEvent::Terminated(payload) => {
                            eprintln!(
                                "[backend] terminated with code={:?} signal={:?}",
                                payload.code, payload.signal
                            );
                            // 如果后端意外退出，通知前端
                            if let Some(win) = handle_log.get_webview_window("main") {
                                let _ = win.emit("backend-crashed", ());
                            }
                            break;
                        }
                        CommandEvent::Error(err) => {
                            eprintln!("[backend:error] {}", err);
                        }
                        _ => {}
                    }
                }
            });

            // --- 等待后端就绪 ---
            let health_url = format!("{}{}", BACKEND_URL, HEALTH_ENDPOINT);
            std::thread::spawn(move || {
                for i in 1..=MAX_HEALTH_RETRIES {
                    match ureq::get(&health_url).call() {
                        Ok(resp) if resp.status() == 200 => {
                            println!("[tauri] Backend ready after {} attempts", i);
                            // 通知前端后端已就绪
                            if let Some(win) = handle.get_webview_window("main") {
                                let _ = win.emit("backend-ready", ());
                            }
                            return;
                        }
                        _ => {
                            println!("[tauri] Waiting for backend... ({}/{})", i, MAX_HEALTH_RETRIES);
                            std::thread::sleep(Duration::from_millis(HEALTH_RETRY_INTERVAL_MS));
                        }
                    }
                }
                eprintln!("[tauri] Backend failed to start after {} retries", MAX_HEALTH_RETRIES);
                if let Some(win) = handle.get_webview_window("main") {
                    let _ = win.emit("backend-timeout", ());
                }
            });

            // 主窗口已由 tauri.conf.json 自动创建
            let window = app.get_webview_window("main")
                .expect("main window not found");

            // 设置窗口标题（含版本号）
            let version = app.config().version.clone().unwrap_or_default();
            window.set_title(&format!("MyCrew Desktop v{}", version))
                .unwrap_or_default();

            Ok(())
        })
        .on_window_event(|window, event| {
            // 窗口关闭时优雅终止 sidecar
            if let tauri::WindowEvent::Destroyed = event {
                let state = window.state::<SidecarState>();
                if let Some(child) = state.0.lock().unwrap().take() {
                    println!("[tauri] Killing sidecar process...");
                    let _ = child.kill();
                    println!("[tauri] Sidecar killed");
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
