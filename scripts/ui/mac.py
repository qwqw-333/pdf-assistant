"""Run native WebKit UI regression tests in an isolated copy on macOS."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from pypdf import PdfReader
root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root/"engine/tests"), str(root/"engine")]
from test_engine import make_template
os.chdir(root)
def run(*args, **kw):
    subprocess.run(args, check=True, **kw)

with tempfile.TemporaryDirectory(prefix="assistant-ui-") as temp:
    tmp = Path(temp).resolve()
    for folder in ("src","public","src-tauri","crates","engine"):
        shutil.copytree(folder,tmp/folder,ignore=shutil.ignore_patterns("target","gen","binaries","__pycache__"))
    for pattern in ("*.json","*.html","vite.config.ts"):
        for file in root.glob(pattern):
            shutil.copy(file,tmp)
    for folder in ("node_modules",".venv"):
        (tmp/folder).symlink_to(root/folder)
    os.chdir(tmp)
    make_template(tmp/"форма.pdf")
    pdf=Canvas(str(tmp/"pages.pdf"))
    for i in range(4):
        pdf.drawString(35,760,"Test page "+str(i+1))
        pdf.showPage()
    pdf.save()
    Image.new("RGBA",(130,50),(20,40,60,220)).save("test.png")
    cfg=Path("src-tauri/tauri.conf.json")
    config=json.loads(cfg.read_text())
    config.update(productName="Assistant QA",identifier="local.assistant.qa")
    config["app"]["windows"][0].update(width=int(os.getenv("UI_WIDTH","1000")),height=670)
    cfg.write_text(json.dumps(config))
    lib=Path("src-tauri/src/lib.rs")
    s=lib.read_text().replace("let mut command = Self::command()?;",'''let mut command = Self::command()?;
        command.env("HOME",env!("QA_ROOT"));''')
    s=s.replace("let dialog = rfd::FileDialog::new();",'''let filename = match kind {
                "save" => "копия.pdf", "image" | "png" => "test.png",
                "pdf" => if message["action"]=="open" {"форма.pdf"} else {"pages.pdf"},
                _ => panic!("unexpected dialog")
            };
            message=json!({"value":[std::path::Path::new(env!("QA_ROOT")).join(filename)]});
            continue;
            #[allow(unreachable_code)]
            let dialog = rfd::FileDialog::new();''')
    s=s.replace("fn startup_status(app: tauri::AppHandle, ready: bool) {",'''fn startup_status(app: tauri::AppHandle, ready: bool, report: String) {
        if report.starts_with("step "){std::fs::write(std::path::Path::new(env!("QA_ROOT")).join("step"),report).unwrap();return;}
        std::fs::write(std::path::Path::new(env!("QA_ROOT")).join("report"),report).unwrap();
        app.exit(if ready {0} else {1});''')
    if 'command.env("HOME"' not in s or 'let filename = match kind' not in s or 'report: String' not in s:
        raise RuntimeError("UI test isolation hooks no longer match the application")
    s=s.replace("    tauri::async_runtime::spawn_blocking(move || {", """    if action=="qa_drop" {
        let window=app.get_webview_window("main").unwrap().as_ref().window();
        let event=tauri::DragDropEvent::Drop {
            paths:vec![std::path::Path::new(env!("QA_ROOT")).join("pages.pdf")],
            position:tauri::PhysicalPosition::new(payload["x"].as_f64().unwrap(),payload["y"].as_f64().unwrap())
        };
        handle_drop(&window,&tauri::WindowEvent::DragDrop(event));
        return Ok(json!({"ok":true}));
    }
    tauri::async_runtime::spawn_blocking(move || {""")
    lib.write_text(s)
    js=Path("src/editor/app.js")
    js.write_text(js.read_text().replace('void native("startup_status",{ready:!!$("#empty-open").textContent && !$("#empty").hidden});','void exercise();').replace('void native("startup_status",{ready:false});','void native("startup_status",{ready:false,report:String(e)});')+"\n"+(root/"scripts/ui/check.js").read_text())
    target=root/"build/qa-target"
    options=[]
    if "--bundled" in sys.argv:
        shutil.copytree(root/"src-tauri/binaries","src-tauri/binaries")
        options=["--config","src-tauri/standalone.json"]
    run("npm","run","tauri","build","--","--debug","--bundles","app",*options,env=dict(os.environ,CARGO_TARGET_DIR=str(target),QA_ROOT=str(tmp)))
    app=target/"debug/bundle/macos/Assistant QA.app"
    try:
        run("open","-n","-g","-W",str(app),timeout=150)
    except subprocess.TimeoutExpired:
        if Path("step").exists():
            print(Path("step").read_text())
        raise
    report=Path("report").read_text()
    print(report)
    assert report.endswith("PASS")
    assert len(PdfReader("копия.pdf").pages)==2
