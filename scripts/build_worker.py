"""Build the native sidecar for the host Rust target."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
host = next(line.split(": ")[1] for line in subprocess.check_output(
    ["rustc", "-vV"], text=True).splitlines() if line.startswith("host: "))
subprocess.run([
    sys.executable, "-m", "PyInstaller", "--onefile", "--noconfirm",
    "--name", f"pdf-worker-{host}", "--distpath", "src-tauri/binaries",
    "--specpath", "build", "--workpath", "build/worker",
    "--collect-all", "pypdfium2_raw", "--collect-data", "reportlab",
    "engine/worker.py",
], cwd=root, check=True)
