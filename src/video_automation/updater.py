"""One-click Windows update for the official portable VI and EN bundles."""
import base64
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen
from zipfile import ZipFile

from PySide6.QtCore import QThread, Signal

from .language import VI
from .paths import PROJECT_ROOT

REPO = "Cud13/VideoAutomation"
BASE = "windows-8345f95"
LANG = "VI" if VI else "EN"
EXE = "VideoAutomation.exe"


def select_asset(release, current, built, lang):
    tag = release["tag_name"]
    if release.get("draft") or release.get("prerelease") or tag == current:
        return None
    if datetime.fromisoformat(release["published_at"].replace("Z", "+00:00")).timestamp() <= built:
        return None
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", tag):
        raise ValueError("Invalid release tag")
    name = f"VideoAutomation-Windows-x64-{lang}.zip"
    url = f"https://github.com/{REPO}/releases/download/{tag}/{name}"
    for item in release["assets"]:
        if item["name"] == name and item["browser_download_url"].lower() == url.lower():
            if re.fullmatch(r"sha256:[0-9a-f]{64}", item.get("digest") or "") and 0 < item["size"] <= 1024**3:
                return item
    raise ValueError(f"Missing verified asset: {name}")


def unpack(archive, folder, lang):
    with ZipFile(archive) as package:
        items = package.infolist()
        if len(items) > 25000 or sum(i.file_size for i in items) > 3 * 1024**3:
            raise ValueError("Oversized release")
        for entry in items:
            path = PureWindowsPath(entry.filename)
            if (path.anchor or not path.parts or "\\" in entry.filename or ":" in entry.filename
                    or any(p.endswith((".", " ")) or PureWindowsPath(p).is_reserved() for p in path.parts)):
                raise ValueError("Invalid ZIP path")
        package.extractall(folder)
    app = folder if (folder / EXE).is_file() else folder / "VideoAutomation"
    config = app / "_internal" / "config"
    if (not (app / EXE).is_file() or not (config / "effects.json").is_file()
            or (config / "vi.json").is_file() != (lang == "VI")):
        raise ValueError("Unexpected application bundle")
    return app


def download(asset, target, progress):
    archive = target / "update.zip"
    digest = hashlib.sha256()
    count = 0
    with urlopen(asset["browser_download_url"], timeout=45) as response, archive.open("xb") as out:
        if not response.geturl().startswith("https://"):
            raise ValueError("Expected HTTPS")
        while data := response.read(1024 * 512):
            count += len(data)
            if count > asset["size"]:
                raise ValueError("Unexpected download size")
            digest.update(data)
            out.write(data)
            progress(count * 100 // asset["size"])
    if count != asset["size"] or "sha256:" + digest.hexdigest() != asset["digest"]:
        raise ValueError("SHA-256 mismatch")
    return unpack(archive, target / "package", LANG)


# Environment variables carry paths literally, including spaces and quotes.
INSTALL = r"""
$ErrorActionPreference = 'Stop'
$root = $env:VA_ROOT
$new = $env:VA_NEW
$backup = Join-Path $env:VA_WORK 'backup'
$exe = Join-Path $root 'VideoAutomation.exe'
$names = @('VideoAutomation.exe','_internal')
$saved = @()
$placed = @()
try {
    $parent = Get-Process -Id ([int]$env:VA_PID) -ErrorAction SilentlyContinue
    if ($parent -and !$parent.WaitForExit(60000)) { throw 'App still running' }
    [IO.Directory]::CreateDirectory($backup) | Out-Null
    foreach ($name in $names) {
        Move-Item -LiteralPath (Join-Path $root $name) -Destination $backup
        $saved += $name
    }
    foreach ($name in $names) {
        Move-Item -LiteralPath (Join-Path $new $name) -Destination $root
        $placed += $name
    }
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    $child = Start-Process -FilePath $exe -WorkingDirectory $root -PassThru
    if ($child.WaitForExit(5000) -and $child.ExitCode -ne 0) { throw 'Startup failed' }
} catch {
    $failure = $_.Exception.Message
    foreach ($name in $placed) {
        Move-Item -LiteralPath (Join-Path $root $name) -Destination $new
    }
    foreach ($name in $saved) {
        Move-Item -LiteralPath (Join-Path $backup $name) -Destination $root
    }
    if ($saved.Count) { Start-Process -FilePath $exe -WorkingDirectory $root }
    Add-Type -AssemblyName System.Windows.Forms
    [Windows.Forms.MessageBox]::Show($failure,'VideoAutomation update')
    exit 1
}
Remove-Item -LiteralPath $env:VA_WORK -Recurse -Force
"""


def install(root, stage, app):
    if stage.parent != root.parent or not stage.name.startswith(".va-update-") or stage not in app.parents:
        raise ValueError("Invalid staging directory")
    env = dict(os.environ, VA_ROOT=str(root), VA_NEW=str(app), VA_WORK=str(stage), VA_PID=str(os.getpid()))
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.Popen([str(shell), "-NoProfile", "-NonInteractive", "-EncodedCommand",
                             base64.b64encode(INSTALL.encode("utf-16le")).decode("ascii")],
                            cwd=root.parent, env=env, creationflags=subprocess.CREATE_NO_WINDOW)


class UpdateWorker(QThread):
    progress = Signal(int)

    def run(self):
        self.error = ""
        self.restarting = False
        stage = None
        try:
            if not getattr(sys, "frozen", False) or Path(sys.executable).name != EXE:
                raise ValueError("Hãy dùng bản Windows đóng gói." if VI else "Use the packaged Windows app.")
            root = Path(sys.executable).parent
            info = json.loads((PROJECT_ROOT / "config/build.json").read_text("utf8"))
            req = Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                          headers={"User-Agent": "VideoAutomation", "Cache-Control": "no-cache"})
            with urlopen(req, timeout=20) as response:
                release = json.load(response)
            asset = select_asset(release, info["tag"], info["built"], LANG)
            if not asset:
                return
            stage = Path(tempfile.mkdtemp(prefix=".va-update-", dir=root.parent))
            app = download(asset, stage, self.progress.emit)
            (app / "_internal/config/build.json").write_text(json.dumps({
                "tag": release["tag_name"], "built": datetime.fromisoformat(
                    release["published_at"].replace("Z", "+00:00")).timestamp()}), encoding="utf8")
            install(root, stage, app)
            self.restarting = True
        except Exception as exc:
            self.error = str(exc)
            if stage:
                shutil.rmtree(stage, ignore_errors=True)
