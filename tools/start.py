"""啟動探點：由專題資料夾的「一鍵環境建置.bat」（tools\\setup.ps1，或桌面捷徑）執行，不用自己打指令。

依序做這些事，已經做過的會跳過：
1. 第一次執行：安裝執行需要的套件（約 1–2 分鐘，需要網路）；上次安裝到一半中斷（例如斷網）時，會自動補裝。
   有 .python（一鍵環境建置.bat 下載的 Python 免安裝版）就裝在裡面，否則建立虛擬環境 .venv
2. 沒有資料庫時：產生資料庫 db\\events.accdb（約 1 分鐘）；已經有資料庫就只檢查結構是不是最新的
3. 啟動網站，等網站準備好後自動用瀏覽器打開；關掉這個視窗就會停止網站
   （用完要還原到建置前的狀態：雙擊「一鍵環境復原.bat」）
   如果 8000 已經有探點在跑（例如重複點了捷徑），就直接打開瀏覽器；
   8000 被其他程式佔用時，自動改用 8001～8010 中第一個可以用的

另外：
    python tools\\start.py --shortcut     在桌面建立「探點」捷徑（建立桌面捷徑.bat 就是執行這個）
    python tools\\start.py --port 8001    指定連接埠（指定後就不會自動換）
    python tools\\start.py --check-only   只安裝套件並檢查 Access 驅動程式（有：結束代碼 0；沒有：3），不啟動網站
只用 Python 內建模組，還沒建虛擬環境時也能執行。
"""
import argparse
import base64
import json
import pathlib
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
PRIVATE_PYTHON = ROOT / ".python" / "python.exe"  # 一鍵環境建置下載的 Python 免安裝版（不裝到系統）
DB_FILE = ROOT / "db" / "events.accdb"
ICON = ROOT / "tools" / "tandian.ico"
PORTS = range(8000, 8011)  # 沒指定 --port 時，從 8000 開始依序找可以用的連接埠


def step(message):
    print(f"\n▶ {message}", flush=True)


def stop(message, fix=""):
    print(f"\n✗ {message}")
    if fix:
        print(f"  → {fix}")
    print("  也可以執行 python tools\\check_env.py 檢查環境（說明見 docs\\setup-guide.md）。")
    sys.exit(1)


def run(args, error, fix=""):
    if subprocess.run(args, cwd=ROOT).returncode != 0:
        stop(error, fix)


def runtime_requirements() -> list[str]:
    """requirements.txt 裡執行網站需要的套件（「test-only」那一行之後只有跑測試才需要，不裝，省時間）。"""
    packages = []
    for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if "test-only" in line:
            break
        line = line.split("#")[0].strip()
        if line:
            packages.append(line)
    return packages


def runtime_python() -> pathlib.Path:
    """執行網站用的 Python：有 .python（免安裝版）用它，否則用虛擬環境 .venv。"""
    return PRIVATE_PYTHON if PRIVATE_PYTHON.exists() else VENV_PYTHON


def in_runtime() -> bool:
    prefix = pathlib.Path(sys.prefix).resolve()
    return prefix in ((ROOT / ".venv").resolve(), (ROOT / ".python").resolve())


def packages_ready(python: pathlib.Path) -> bool:
    """執行網站需要的套件都裝好了嗎（上次安裝到一半斷網時，Python 在但套件不齊）。"""
    check = "import fastapi, uvicorn, pyodbc, win32com.client"
    return subprocess.run([str(python), "-c", check], cwd=ROOT, capture_output=True).returncode == 0


def ensure_venv():
    """準備執行網站用的 Python（沒有 .python 也沒有 .venv 就建立虛擬環境）；套件不齊就安裝；
    然後改用那個 Python 重新執行本程式。"""
    python = runtime_python()
    if not in_runtime() and not python.exists():
        if sys.version_info < (3, 10):
            stop(f"Python 版本太舊（{sys.version.split()[0]}）", "請改用「一鍵環境建置.bat」，會自動下載 Python")
        step("第一次執行：建立虛擬環境")
        run([sys.executable, "-m", "venv", str(ROOT / ".venv")], "建立虛擬環境失敗")
    if not packages_ready(python):
        step("安裝執行需要的套件（約 1–2 分鐘，需要網路）")
        # --no-cache-dir：不在專題資料夾以外留下載快取，一鍵環境復原才能完全還原
        # --only-binary：全部用編好的套件，不在這台電腦上編譯（沒有編譯器時才不會卡住）
        run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir",
             "--no-warn-script-location", "--only-binary", ":all:", *runtime_requirements()],
            "安裝套件失敗", "請確認有網路，再重新執行（會從還沒裝好的套件接著裝）")
    if in_runtime():
        return
    # Windows 的 os.execv 不會真的取代目前的程式，改用子程式執行並等它結束
    sys.exit(subprocess.run([str(python), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]]).returncode)


def has_access_driver() -> bool:
    import pyodbc  # 執行網站用的 Python 裡才有
    return any("accdb" in d.lower() for d in pyodbc.drivers())


def ensure_database():
    if DB_FILE.exists():
        # 舊的資料庫更新成目前的結構（資料保留；已經是新結構就不會改任何東西）
        result = subprocess.run([sys.executable, str(ROOT / "db" / "upgrade_db.py")], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode != 0:
            print(result.stdout + result.stderr[-1500:])
            stop("資料庫沒有更新成新的結構（可能 Access 正開著 events.accdb）",
                 "關掉 Access 再啟動一次；還是不行的話，把 db\\events.accdb 刪掉（或改名），再啟動會重新產生")
        if "已更新" in result.stdout:
            print("\n" + result.stdout.strip())
        return
    if not has_access_driver():
        bits = 64 if sys.maxsize > 2**32 else 32
        stop("找不到 Access 資料庫驅動程式",
             f"雙擊「一鍵環境建置.bat」會自動安裝；或自己安裝 Microsoft Access Database Engine 2016（{bits} 位元，要和 Python 相同）")
    step("第一次執行：產生資料庫（約 1 分鐘）")
    run([sys.executable, str(ROOT / "db" / "build_db.py")], "產生資料庫失敗",
        "多半是 Python 和 Office 的位元數不一致；若 Access 正開著 events.accdb，請先關掉")


def tandian_running(port: int) -> bool:
    """這個連接埠上是不是已經有探點在跑（看 /api/health 的回應）。"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
            return "database" in json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001  連不上、不是探點都算沒有
        return False


def port_free(port: int) -> bool:
    """沒有程式在用，而且 Windows 允許使用（有些連接埠會被系統保留，要實際綁定才知道）。"""
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            return False
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def open_when_ready(url: str):
    for _ in range(120):
        try:
            urllib.request.urlopen(url, timeout=2)
            webbrowser.open(url)
            print(f"\n✓ 已用瀏覽器打開 {url}（沒有自動打開的話，請自己貼到瀏覽器）")
            print("  Demo 期間請不要關掉這個視窗；關掉視窗就會停止網站。\n", flush=True)
            return
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    print(f"\n網站一分鐘內沒有回應，請看上面的訊息；也可以自己打開 {url}")


def serve(ports, browser: bool):
    """依序看 ports：已經有探點在跑就打開它；可以用就在這裡啟動；被其他程式佔用就看下一個。"""
    for port in ports:
        url = f"http://127.0.0.1:{port}/"
        if tandian_running(port):
            print(f"\n✓ 探點已經在 {url} 執行中，直接打開瀏覽器")
            if browser:
                webbrowser.open(url)
            return
        if port_free(port):
            break
        print(f"\n！連接埠 {port} 不能用（被其他程式佔用或系統保留）", flush=True)
    else:
        stop("找不到可以用的連接埠", "關掉佔用的程式，或指定其他連接埠：python tools\\start.py --port 8080")
    step(f"啟動網站 {url}")
    if browser:
        threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
    try:
        subprocess.run([sys.executable, "-m", "uvicorn", "main:app", "--app-dir", "api", "--port", str(port)], cwd=ROOT)
    except KeyboardInterrupt:
        pass


def make_shortcut():
    """在桌面建立「探點」捷徑，指向專題資料夾的 一鍵環境建置.bat（建置好之後就是啟動網站）。
    用 PowerShell 的 WScript.Shell 建立；指令用 -EncodedCommand 傳，路徑有中文或空格也沒問題。"""
    target = ROOT / "一鍵環境建置.bat"
    q = lambda s: "'" + str(s).replace("'", "''") + "'"  # PowerShell 單引號字串
    script = (
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        "$shell = New-Object -ComObject WScript.Shell; "
        "$path = Join-Path $shell.SpecialFolders('Desktop') '探點.lnk'; "
        "$s = $shell.CreateShortcut($path); "
        f"$s.TargetPath = {q(target)}; $s.WorkingDirectory = {q(ROOT)}; "
        f"$s.IconLocation = {q(ICON)}; $s.Description = '啟動探點網站並打開瀏覽器'; "
        "$s.Save(); Write-Output $path"
    )
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    result = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", encoded], capture_output=True)
    path = result.stdout.decode("utf-8", "replace").strip()
    if result.returncode != 0:
        stop("建立捷徑失敗", result.stderr.decode("utf-8", "replace").strip()[:200])
    print(f"✓ 已在桌面建立捷徑：{path}")
    print("  之後雙擊桌面上的「探點」就會啟動網站。專題資料夾搬家後要重新建立一次。")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="一鍵啟動探點")
    parser.add_argument("--port", type=int, help="指定連接埠（不指定就從 8000 開始找可以用的）")
    parser.add_argument("--no-browser", action="store_true", help="不要自動打開瀏覽器")
    parser.add_argument("--shortcut", action="store_true", help="在桌面建立捷徑")
    parser.add_argument("--check-only", action="store_true", help="只安裝套件並檢查 Access 驅動程式，不啟動網站")
    args = parser.parse_args()
    if args.shortcut:
        make_shortcut()
        return
    print(f"探點｜專題資料夾：{ROOT}")
    ensure_venv()
    if args.check_only:
        found = has_access_driver()
        print("✓ 套件已安裝；Access 資料庫驅動程式：" + ("有" if found else "沒有"))
        sys.exit(0 if found else 3)
    ensure_database()
    serve([args.port] if args.port else PORTS, not args.no_browser)


if __name__ == "__main__":
    main()
