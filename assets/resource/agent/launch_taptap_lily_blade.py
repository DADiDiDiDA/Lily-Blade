# launch_taptap_lily_blade.py
# 通过 TapTap 启动《铃兰之剑：为这和平的世界》的 pretask 脚本（桌面端 / Win32 控制器专用）。
#
# 流程：
#   1. 游戏已在运行 -> 直接跳过（不打扰当前游戏）
#   2. 激活 TapTap（未运行则通过同目录的 taptap.lnk 拉起）
#   3. 点击顶部「游戏库」导航
#   4. OCR 定位左侧边栏「铃兰之剑」条目并点击，进入游戏详情页
#   5. OCR 定位「开始游戏」按钮并点击；若显示「更新 / 下载 / 安装」，等待变为「开始游戏」再点
#   6. 等待游戏进程 SoC.exe 与游戏窗口（UnityWndClass / 标题含「铃兰之剑」）出现
#
# 仅 Win32 控制器执行：interface.json 的 pretask.controller 限定「桌面端」，
# 脚本再按 MFAAvalonia 注入的 PI_CONTROLLER 快照校验控制器类型，非 Win32 直接跳过（退出码 0）。
#
# 退出码: 0=成功  1=流程失败  2=未捕获异常  3=taptap.lnk 无效  21=缺少依赖
# 依赖: psutil pyautogui opencv-python numpy pillow
# 说明:
#   - OCR 使用 Windows 自带 Windows.Media.Ocr（中文版 Windows 默认带中文识别语言），
#     由同目录的 ocr.ps1 完成，不需要额外安装 OCR 库。
#   - 识别区域按 TapTap 窗口矩形相对计算，窗口移动 / 缩放不影响。
import os
import re
import sys
import glob
import json
import time
import shutil
import ctypes
import zipfile
import datetime
import subprocess
import signal
import threading

try:
    import psutil
except ImportError:
    print("缺少依赖 psutil，请先执行: pip install psutil")
    raise SystemExit(21)

# ---------- DPI 修复（必须在 import pyautogui 之前） ----------
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 2 = PER_MONITOR_DPI_AWARE
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

try:
    import pyautogui
    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0.05
except ImportError:
    print("缺少依赖 pyautogui(+Pillow)，请先执行: pip install pyautogui")
    raise SystemExit(21)

from PIL import Image

# ---------- 路径与配置 ----------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# 运行痕迹统一放 __pycache__（已被 .gitignore 忽略，不会进仓库）
LOG_DIR = os.path.join(SCRIPT_DIR, "__pycache__")
try:
    os.makedirs(LOG_DIR, exist_ok=True)
except Exception:
    LOG_DIR = SCRIPT_DIR

TAPTAP_LNK = os.path.join(SCRIPT_DIR, "taptap.lnk")
OCR_PS1 = os.path.join(SCRIPT_DIR, "ocr.ps1")
POWERSHELL = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                          "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
DEBUG_LOG = os.path.join(LOG_DIR, "pretask_debug.log")
OCR_TMP = os.path.join(LOG_DIR, "ocr_tmp.png")
RUN_LOG = os.path.join(LOG_DIR, "pretask_run.log")
RUN_PID_FILE = os.path.join(LOG_DIR, "pretask.pid")
STOP_FILE = os.path.join(LOG_DIR, "pretask.stop")
TAKEOVER_GRACE = 8                # 等待旧 pretask 优雅退出的秒数，超时才硬杀

OCR_SCALE = 2                     # OCR 前放大倍数，放大后中文识别更完整
TAPTAP_PROCESS = "TapTap.exe"
GAME_PROCESS = "SoC.exe"
GAME_WINDOW_CLASS = "UnityWndClass"
GAME_TITLE_KEYWORDS = ("铃兰之剑", "Sword of Convallaria")
TEXT_LIBRARY = "游戏库"
TEXT_GAME_ITEM = "铃兰之剑"
TEXT_START = "开始游戏"
TEXT_BUSY = ("更新", "下载", "安装", "校验", "修复")

# ---------- 时间参数 ----------
TAPTAP_WAIT_TIMEOUT = 120         # 拉起 TapTap 后等待窗口出现的最长时间
LIBRARY_TIMEOUT = 30              # 等待并点击「游戏库」的最长时间
GAME_ITEM_TIMEOUT = 45            # 等待并点击侧边栏「铃兰之剑」的最长时间
PAGE_LOAD_TIMEOUT = 25            # 点击侧边栏后等待游戏详情页出现的最长时间
START_WAIT_TIMEOUT = 15 * 60      # 等待「开始游戏」可点（含更新下载/安装）的最长时长
GAME_WAIT_TIMEOUT = 180           # 点击「开始游戏」后等待游戏窗口出现的时间
CLICK_VERIFY_ATTEMPTS = 3         # 最多点击「开始游戏」几次
CLICK_VERIFY_TIMEOUT = 12         # 每次点击后观察多久判定是否生效
POLL_INTERVAL = 3                 # 主循环轮询间隔
POLL_SLOW_INTERVAL = 6            # 长时间等待（例如更新下载中）的轮询间隔
PROGRESS_LOG_INTERVAL = 30        # 进度日志间隔
TAPTAP_LOST_RECOVER = 20          # TapTap 窗口持续消失多久后尝试重新拉起
TOTAL_BUDGET = 25 * 60            # 整次运行硬上限（MFA pretask 本身没有超时）
LOG_RETENTION_DAYS = 7

T_START = time.monotonic()


def log(msg):
    line = f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    # 日志由脚本自己写入文件，不由 cmd 重定向 stdout：
    # 否则残留进程会长期占用日志句柄，导致下一次 pretask 无法写日志直接失败
    try:
        with open(RUN_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _is_script_pid(pid, script_name):
    try:
        p = psutil.Process(pid)
        if not p.is_running() or p.status() == psutil.STATUS_ZOMBIE:
            return False
        return script_name.lower() in " ".join(p.cmdline() or []).lower()
    except Exception:
        return False


def _stop_target_pid():
    """读取接管请求文件里记录的新 pretask pid（0 = 无请求）。"""
    try:
        with open(STOP_FILE, "r", encoding="utf-8") as f:
            return int((f.read() or "0").strip() or 0)
    except Exception:
        return 0


def start_stop_watcher():
    """后台监视线程：命中新一轮 pretask 的接管请求时优雅退出。

    terminate()/kill 属于硬杀，atexit / finally 都不会执行；因此接管方先写
    pretask.stop 并等待本进程自行退出（释放 pid 锁、还原窗口置顶、补 END 日志），
    超时才硬杀。本线程每秒检查一次，命中后完成清理再退出。"""

    def _worker():
        me = os.getpid()
        while True:
            pid = _stop_target_pid()
            if pid and pid != me:
                log(f"🛑 收到新一轮 pretask（pid={pid}）的接管请求，优雅退出")
                try:
                    release_launch_pid()
                except Exception:
                    pass
                try:
                    release_taptap_topmost()
                except Exception:
                    pass
                try:
                    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    with open(DEBUG_LOG, "a", encoding="utf-8") as f:
                        f.write(f"[{ts}] END code=0 (takeover by pid={pid}) "
                                f"elapsed={time.monotonic() - T_START:.0f}s\n")
                except Exception:
                    pass
                os._exit(0)
            time.sleep(1.0)

    t = threading.Thread(target=_worker, name="pretask-stop-watcher", daemon=True)
    t.start()
    return t

def reset_stale_launch():
    """单实例：结束上一次残留的本脚本进程（例如 MFA 停止任务时未被终止的旧 pretask）。"""
    try:
        # 清理上次异常残留的接管请求文件，避免误触发本次的优雅退出
        if os.path.isfile(STOP_FILE):
            os.remove(STOP_FILE)
    except Exception:
        pass
    try:
        old = 0
        if os.path.isfile(RUN_PID_FILE):
            with open(RUN_PID_FILE, "r", encoding="utf-8") as f:
                old = int((f.read() or "0").strip() or 0)
        if old and old != os.getpid() and _is_script_pid(old, "launch_taptap_lily_blade.py"):
            log(f"ℹ️ 发现残留的旧 pretask 进程 pid={old}，先请求其优雅退出再接管")
            try:
                # 写接管请求：旧进程的后台监视线程会在 ≤2s 内完成清理并自行退出
                with open(STOP_FILE, "w", encoding="utf-8") as f:
                    f.write(str(os.getpid()))
            except Exception:
                pass
            deadline = time.time() + TAKEOVER_GRACE
            alive = True
            while time.time() < deadline:
                if not _is_script_pid(old, "launch_taptap_lily_blade.py"):
                    alive = False
                    break
                time.sleep(0.5)
            if alive:
                log(f"ℹ️ 旧 pretask {TAKEOVER_GRACE}s 内未优雅退出，强制结束")
                try:
                    p = psutil.Process(old)
                    p.terminate()
                    try:
                        p.wait(timeout=3)
                    except Exception:
                        pass
                    if _is_script_pid(old, "launch_taptap_lily_blade.py"):
                        p.kill()
                except Exception:
                    pass
    except Exception:
        pass
    try:
        with open(RUN_PID_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass
    try:
        if os.path.isfile(STOP_FILE):
            os.remove(STOP_FILE)
    except Exception:
        pass

def release_launch_pid():
    try:
        if os.path.isfile(RUN_PID_FILE):
            # Windows 下不能删除仍被打开的文件：先读完并关闭句柄，再删除
            with open(RUN_PID_FILE, "r", encoding="utf-8") as f:
                content = (f.read() or "").strip()
            if content == str(os.getpid()):
                os.remove(RUN_PID_FILE)
    except Exception:
        pass


def budget_left():
    return max(0, int(TOTAL_BUDGET - (time.monotonic() - T_START)))


def cleanup_old_logs(days=LOG_RETENTION_DAYS):
    cutoff = time.time() - days * 86400
    for pat in ("pretask_run.log*", "pretask_debug.log*", "pretask_fail_*.zip"):
        for f in glob.glob(os.path.join(LOG_DIR, pat)):
            try:
                if os.path.getmtime(f) < cutoff:
                    os.remove(f)
            except Exception:
                pass


# ---------- 快捷方式校验（跨设备适配：lnk 必须指向本机存在的 TapTap） ----------
def _lnk_targets(path):
    """粗解 .lnk，返回其中出现的本地路径（不依赖 pywin32 / COM）。"""
    try:
        raw = open(path, "rb").read()
    except Exception:
        return []
    out = []
    for txt in (raw.decode("latin-1", "ignore"), raw.decode("utf-16-le", "ignore")):
        for m in re.finditer(r"[A-Za-z]:\\[^\x00-\x1f<>|]{3,200}", txt):
            cand = m.group().rstrip()
            if cand not in out:
                out.append(cand)
    return out


def _reg_taptap_paths():
    """从注册表卸载信息中找 TapTap 安装路径（不依赖第三方库）。"""
    import winreg
    found = []
    roots = ((winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
             (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
             (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"))
    for root, base in roots:
        try:
            with winreg.OpenKey(root, base) as key:
                for i in range(winreg.QueryInfoKey(key)[0]):
                    try:
                        with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                            try:
                                name = str(winreg.QueryValueEx(sub, "DisplayName")[0])
                            except Exception:
                                continue
                            if "taptap" not in name.lower():
                                continue
                            for field in ("InstallLocation", "DisplayIcon", "UninstallString"):
                                try:
                                    val = str(winreg.QueryValueEx(sub, field)[0]).strip('"')
                                except Exception:
                                    continue
                                if not val:
                                    continue
                                if val.lower().endswith(".exe"):
                                    found.append(val)
                                elif os.path.isdir(val):
                                    found.append(os.path.join(val, "TapTap.exe"))
                                # UninstallString 可能带参数，取首个 exe 路径
                                m = re.search(r"[A-Za-z]:\\[^\"\x00]*?\.exe", val, re.I)
                                if m:
                                    found.append(m.group())
                    except Exception:
                        continue
        except Exception:
            continue
    return found


def find_taptap_exe():
    """按优先级定位 TapTap.exe：同目录快捷方式 > 注册表 > 常见安装路径 > 运行中进程。

    返回 (exe_path|None, 说明)。
    """
    fallback_note = ""
    if os.path.isfile(TAPTAP_LNK):
        targets = _lnk_targets(TAPTAP_LNK)
        for t in targets:
            if os.path.isfile(t) and t.lower().endswith(".exe"):
                return t, f"快捷方式 {os.path.basename(TAPTAP_LNK)}"
            if os.path.isdir(t) and os.path.isfile(os.path.join(t, "TapTap.exe")):
                return os.path.join(t, "TapTap.exe"), f"快捷方式 {os.path.basename(TAPTAP_LNK)}"
        # 快捷方式指向的目标在本机不存在（常见于换设备）：不直接失败，
        # 继续从注册表 / 常见安装路径自动定位；冷启动时将绕过失效 lnk 直接启动 exe
        fallback_note = (f"快捷方式指向的目标不存在（{'; '.join(targets or ['(未解析出)'])}），"
                         "已降级自动定位；")

    candidates = []
    candidates.extend(_reg_taptap_paths())
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", ""),
                 os.environ.get("LOCALAPPDATA", ""), r"D:\Game", r"D:\Program Files", r"D:\TapTap"):
        if base:
            candidates.append(os.path.join(base, "TapTap", "TapTap.exe"))
            candidates.append(os.path.join(base, "TapTap.exe"))
    for proc in psutil.process_iter(["name", "exe"]):
        try:
            if (proc.info["name"] or "").lower() == TAPTAP_PROCESS.lower() and proc.info["exe"]:
                candidates.insert(0, proc.info["exe"])
        except Exception:
            continue
    for c in candidates:
        if c and os.path.isfile(c):
            return c, fallback_note + "自动定位"
    return None, (
        fallback_note + "无法自动定位 TapTap.exe。请右键你电脑上的 TapTap 启动程序 → 创建快捷方式，\n"
        f"把快捷方式移动/重命名到脚本目录并命名为 {os.path.basename(TAPTAP_LNK)}")


# ---------- 控制器类型校验（仅 Win32 控制器执行） ----------
def is_win32_controller():
    """按 MFAAvalonia 注入的 PI_CONTROLLER 快照校验控制器类型。

    非 Win32 控制器（如安卓模拟器 Adb）返回 (False, 原因)，pretask 应以退出码 0 跳过；
    未提供 PI_CONTROLLER（独立运行 / 旧版 MFA）或解析失败时按 Win32 继续，不阻塞。
    """
    raw = str(os.environ.get("PI_CONTROLLER") or "").strip()
    if not raw:
        return True, "未提供 PI_CONTROLLER（独立运行），按 Win32 控制器继续"
    try:
        info = json.loads(raw)
    except Exception:
        return True, "PI_CONTROLLER 无法解析，按 Win32 控制器继续"
    if not isinstance(info, dict):
        return True, "PI_CONTROLLER 非对象，按 Win32 控制器继续"
    typ = str(info.get("type") or info.get("Type") or "").strip()
    name = str(info.get("name") or info.get("Name") or "").strip()
    if typ and typ.lower() != "win32":
        return False, (f"当前控制器「{name or '未知'}」类型为 {typ}，"
                       "仅 Win32 控制器执行 pretask")
    return True, f"控制器「{name or '桌面端'}」类型 {typ or 'Win32'}"


# ---------- 进程 ----------
def process_running(name):
    for proc in psutil.process_iter(["name"]):
        try:
            if proc.info["name"] and proc.info["name"].lower() == name.lower():
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return False


# ---------- Win32 窗口枚举 / 置顶 / 前台 ----------
_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32

SW_RESTORE = 9
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
VK_MENU = 0x12
KEYEVENTF_KEYUP = 0x0002
_HWND_TOPMOST = ctypes.c_void_p(-1)
_HWND_NOTOPMOST = ctypes.c_void_p(-2)

_EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

_user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
_user32.SetWindowPos.restype = ctypes.c_bool
_user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
_user32.GetWindowLongW.restype = ctypes.c_long
_user32.IsWindow.argtypes = [ctypes.c_void_p]
_user32.IsWindow.restype = ctypes.c_bool
_user32.IsIconic.argtypes = [ctypes.c_void_p]
_user32.IsIconic.restype = ctypes.c_bool
_user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
_user32.IsWindowVisible.restype = ctypes.c_bool
_user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
_user32.ShowWindow.restype = ctypes.c_bool
_user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
_user32.SetForegroundWindow.restype = ctypes.c_bool
_user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
_user32.BringWindowToTop.restype = ctypes.c_bool
_user32.GetForegroundWindow.restype = ctypes.c_void_p
_user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_user32.GetWindowThreadProcessId.restype = ctypes.c_uint
_user32.AttachThreadInput.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_bool]
_user32.AttachThreadInput.restype = ctypes.c_bool
_user32.SetActiveWindow.argtypes = [ctypes.c_void_p]
_user32.SetActiveWindow.restype = ctypes.c_void_p
_user32.SetFocus.argtypes = [ctypes.c_void_p]
_user32.SetFocus.restype = ctypes.c_void_p
_user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_uint, ctypes.c_void_p]
_user32.SwitchToThisWindow.argtypes = [ctypes.c_void_p, ctypes.c_bool]
_user32.SwitchToThisWindow.restype = None
_user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_long * 4)]
_user32.GetWindowRect.restype = ctypes.c_bool
_kernel32.GetCurrentThreadId.restype = ctypes.c_uint

_PINNED_HWNDS = set()


def enum_windows():
    """返回所有可见顶层窗口: [{hwnd, title, cls, pid, rect}]。"""
    rows = []

    def cb(hwnd, lparam):
        try:
            if not _user32.IsWindowVisible(hwnd):
                return True
            n = _user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            _user32.GetWindowTextW(hwnd, buf, n + 1)
            cls = ctypes.create_unicode_buffer(256)
            _user32.GetClassNameW(hwnd, cls, 256)
            pid = ctypes.c_ulong()
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            rect = (ctypes.c_long * 4)()
            _user32.GetWindowRect(hwnd, ctypes.byref(rect))
            rows.append({
                "hwnd": int(hwnd or 0),
                "title": buf.value,
                "cls": cls.value,
                "pid": int(pid.value),
                "rect": (int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])),
            })
        except Exception:
            pass
        return True

    _user32.EnumWindows(_EnumProc(cb), 0)
    return rows


def get_taptap_window():
    """定位 TapTap 主窗口（标题含 TapTap，取面积最大的候选）。"""
    cands = []
    for w in enum_windows():
        l, t, r, b = w["rect"]
        if (r - l) < 500 or (b - t) < 400:
            continue
        if "taptap" in w["title"].lower():
            cands.append(w)
    if not cands:
        return None
    cands.sort(key=lambda w: (w["rect"][2] - w["rect"][0]) * (w["rect"][3] - w["rect"][1]), reverse=True)
    return cands[0]


def get_game_window():
    for w in enum_windows():
        if w["cls"] == GAME_WINDOW_CLASS and any(k in w["title"] for k in GAME_TITLE_KEYWORDS):
            return w
    return None


def _is_window(hwnd):
    try:
        return bool(hwnd) and bool(_user32.IsWindow(hwnd))
    except Exception:
        return False


def _is_topmost(hwnd):
    try:
        return bool(_user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)
    except Exception:
        return False


def _set_topmost(hwnd, on=True):
    if not _is_window(hwnd):
        return False
    try:
        if on:
            ok = bool(_user32.SetWindowPos(hwnd, _HWND_TOPMOST, 0, 0, 0, 0,
                                           SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW))
            if ok:
                _PINNED_HWNDS.add(hwnd)
            return ok
        ok = bool(_user32.SetWindowPos(hwnd, _HWND_NOTOPMOST, 0, 0, 0, 0,
                                       SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))
        _PINNED_HWNDS.discard(hwnd)
        return ok
    except Exception:
        return False


def release_taptap_topmost():
    """取消 TapTap 置顶：点击「开始游戏」之后 / 脚本退出时必须调用，
    否则 TapTap 会一直盖在随后启动的游戏窗口上。"""
    hwnds = list(_PINNED_HWNDS)
    _PINNED_HWNDS.clear()
    for hwnd in hwnds:
        try:
            if _is_window(hwnd) and _is_topmost(hwnd):
                _user32.SetWindowPos(hwnd, _HWND_NOTOPMOST, 0, 0, 0, 0,
                                     SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        except Exception:
            pass


def keep_window_visible(win):
    hwnd = win["hwnd"]
    try:
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, SW_RESTORE)
    except Exception:
        pass
    if _is_topmost(hwnd):
        return True
    return _set_topmost(hwnd, True)


def bring_to_foreground(hwnd):
    """把窗口抢到前台：后台进程直接 SetForegroundWindow 会被前台锁拒绝，
    这里附加输入队列 + 模拟 Alt 解锁，必要时 SwitchToThisWindow 兜底。"""
    try:
        if _user32.GetForegroundWindow() == hwnd:
            return True
        fg = _user32.GetForegroundWindow()
        cur_tid = _kernel32.GetCurrentThreadId()
        tids = set()
        for h in (fg, hwnd):
            if h:
                tid = _user32.GetWindowThreadProcessId(h, None)
                if tid and tid != cur_tid:
                    tids.add(tid)
        attached = []
        for tid in tids:
            try:
                if _user32.AttachThreadInput(cur_tid, tid, True):
                    attached.append(tid)
            except Exception:
                pass
        try:
            _user32.keybd_event(VK_MENU, 0, 0, None)
            _user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, None)
            _user32.BringWindowToTop(hwnd)
            _user32.SetForegroundWindow(hwnd)
            _user32.SetActiveWindow(hwnd)
            _user32.SetFocus(hwnd)
        finally:
            for tid in attached:
                try:
                    _user32.AttachThreadInput(cur_tid, tid, False)
                except Exception:
                    pass
        if _user32.GetForegroundWindow() != hwnd:
            try:
                _user32.SwitchToThisWindow(hwnd, True)
            except Exception:
                pass
        return _user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def activate_taptap(win=None):
    """置顶 + 抢前台，返回最新的窗口信息。"""
    win = win or get_taptap_window()
    if not win:
        return None
    keep_window_visible(win)
    bring_to_foreground(win["hwnd"])
    return get_taptap_window()


# ---------- 截图 / 点击 / OCR ----------
def _click_at(x, y):
    pyautogui.moveTo(x, y, duration=0.05)
    time.sleep(0.1)
    pyautogui.click()


def _click_in_taptap(x, y):
    """点击 TapTap 上的目标：先确保窗口可见并抢前台，避免点击落到遮挡窗口或只激活窗口。"""
    win = get_taptap_window()
    if not win:
        return False
    activate_taptap(win)
    time.sleep(0.2)
    _click_at(x, y)
    return True


def ocr_image(img, box=None, scale=OCR_SCALE):
    """对截图（或其裁剪区域）做 OCR，返回 [{text,x,y,w,h}]（屏幕物理像素坐标）。"""
    ox, oy = (0, 0) if box is None else (box[0], box[1])
    crop = img if box is None else img.crop(box)
    if crop.width <= 0 or crop.height <= 0:
        return []
    if scale != 1:
        crop = crop.resize((crop.width * scale, crop.height * scale), Image.LANCZOS)
    try:
        crop.save(OCR_TMP)
    except Exception as e:
        log(f"⚠️ OCR 临时图保存失败: {e}")
        return []
    try:
        r = subprocess.run(
            [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", OCR_PS1, "-Path", OCR_TMP],
            capture_output=True, timeout=25,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = r.stdout.decode("utf-8", "replace").strip()
        if r.returncode != 0 or not out:
            log(f"⚠️ OCR 无结果（rc={r.returncode}）")
            return []
        data = json.loads(out)
    except Exception as e:
        log(f"⚠️ OCR 调用失败: {e}")
        return []
    lines = []
    for it in data:
        if not isinstance(it, dict) or not it.get("text"):
            continue
        lines.append({
            "text": it["text"],
            "x": ox + float(it.get("x", 0)) / scale,
            "y": oy + float(it.get("y", 0)) / scale,
            "w": float(it.get("w", 0)) / scale,
            "h": float(it.get("h", 0)) / scale,
        })
    return lines


_STRIP_RE = re.compile(r"[\s:：.．·\-—_|,，]+")


def norm_text(s):
    return _STRIP_RE.sub("", s or "")


def line_center(line):
    return int(round(line["x"] + line["w"] / 2)), int(round(line["y"] + line["h"] / 2))


# 识别区域（均相对 TapTap 窗口矩形计算，窗口移动 / 缩放后仍适用）
def nav_box(win):
    """顶部导航栏：找「游戏库」"""
    l, t, r, b = win["rect"]
    w, h = r - l, b - t
    return (l + int(w * 0.10), t, r - int(w * 0.25), t + int(h * 0.11))


def sidebar_box(win):
    """左侧边栏「最近常玩」：从搜索框下方开始，避开顶部搜索框里的游戏名提示"""
    l, t, r, b = win["rect"]
    w, h = r - l, b - t
    return (l, t + int(h * 0.22), l + int(min(340, w * 0.22)), b - int(h * 0.05))


def start_button_box(win):
    """游戏详情页主内容区下半部分：找「开始游戏」/「更新」按钮"""
    l, t, r, b = win["rect"]
    w, h = r - l, b - t
    return (l + int(w * 0.18), t + int(h * 0.48), r - int(w * 0.03), b - int(h * 0.05))


def find_text_line(lines, keyword, exact=False, max_len=30, exclude=()):
    """在 OCR 结果中查找目标文本行，返回 line|None。"""
    for ln in lines:
        t = norm_text(ln["text"])
        if not t or len(t) > max_len:
            continue
        if any(ex in t for ex in exclude):
            continue
        if (t == keyword) if exact else (keyword in t):
            return ln
    return None


# ---------- 失败现场打包 ----------
def dump_failure(reason=""):
    try:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        work = os.path.join(LOG_DIR, f"pretask_fail_{ts}")
        os.makedirs(work, exist_ok=True)
        try:
            pyautogui.screenshot(os.path.join(work, "screen.png"))
        except Exception:
            pass
        for lf in (DEBUG_LOG, RUN_LOG):
            if os.path.isfile(lf):
                try:
                    shutil.copy2(lf, work)
                except Exception:
                    pass
        with open(os.path.join(work, "reason.txt"), "w", encoding="utf-8") as f:
            f.write(f"失败时间: {ts}\n失败原因: {reason}\n")
            f.write(f"cwd: {os.getcwd()}\n__file__: {os.path.abspath(__file__)}\n")
            f.write(f"TAPTAP_LNK: {TAPTAP_LNK}\nlnk 指向: {'; '.join(_lnk_targets(TAPTAP_LNK)) or '(未解析出)'}\n")
            try:
                win = get_taptap_window()
            except Exception as e:
                win = f"(枚举失败: {e})"
            f.write(f"TapTap 窗口: {win}\n")
            f.write(f"OCR 脚本存在: {os.path.isfile(OCR_PS1)}\n")
        zip_path = os.path.join(LOG_DIR, f"pretask_fail_{ts}.zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _, files in os.walk(work):
                for name in files:
                    full = os.path.join(root, name)
                    zf.write(full, os.path.relpath(full, work))
        shutil.rmtree(work, ignore_errors=True)
        log(f"📦 已打包失败信息: {zip_path}")
    except Exception as e:
        log(f"⚠️ 打包失败: {e}")


# ---------- 各阶段流程 ----------
def ensure_taptap_window(timeout=TAPTAP_WAIT_TIMEOUT):
    """确保 TapTap 窗口存在；没在运行就通过同目录快捷方式拉起。"""
    win = get_taptap_window()
    if win:
        return win
    exe, source = find_taptap_exe()
    if not exe:
        log(f"❌ {source}")
        return None
    log(f"🚀 未检测到 TapTap 窗口，启动（{source}）: {exe}")
    launched = False

    def do_launch():
        try:
            lnk_ok = (os.path.isfile(TAPTAP_LNK)
                      and any((os.path.isfile(t) or os.path.isdir(t))
                              for t in _lnk_targets(TAPTAP_LNK)))
            if lnk_ok:
                # 通过 explorer.exe 打开快捷方式，等效用户双击：
                # TapTap 对非 Shell 父进程直接启动会静默退出（code=0，不写日志）
                subprocess.Popen(["explorer.exe", TAPTAP_LNK], close_fds=True)
            else:
                # 快捷方式失效时的兜底：同样经 explorer 启动 exe，
                # 避免 TapTap 对非 Shell 父进程直接启动静默退出
                subprocess.Popen(["explorer.exe", exe], close_fds=True)
            return True
        except Exception as e:
            log(f"❌ 启动 TapTap 失败: {e}")
            return False

    launched = do_launch()
    if not launched:
        return None
    log(f"⏳ 等待 TapTap 窗口出现（超时 {timeout}s）...")
    start = time.time()
    last = 0
    retried = False
    while time.time() - start < timeout:
        win = get_taptap_window()
        if win:
            log(f"✅ TapTap 窗口已出现: {win['title']} {win['rect']}")
            return win
        elapsed = int(time.time() - start)
        # 部分环境下首次拉起可能静默退出，若既无窗口也无进程则重试一次
        if not retried and elapsed >= 20 and not process_running(TAPTAP_PROCESS):
            log("ℹ️ 首次拉起未形成进程，重试一次")
            retried = True
            do_launch()
        if elapsed - last >= 15:
            log(f"⏳ 已等待 {elapsed}s（进程={process_running(TAPTAP_PROCESS)}）")
            last = elapsed
        time.sleep(2)
    return None


def click_library(win):
    """点击顶部导航「游戏库」。"""
    log("🔍 定位顶部「游戏库」导航...")
    start = time.time()
    last = 0
    while time.time() - start < LIBRARY_TIMEOUT:
        win = get_taptap_window() or win
        activate_taptap(win)
        try:
            img = pyautogui.screenshot()
        except Exception as e:
            log(f"⚠️ 截图失败: {e}")
            time.sleep(POLL_INTERVAL)
            continue
        lines = ocr_image(img, nav_box(win))
        ln = find_text_line(lines, TEXT_LIBRARY, exact=True, max_len=8)
        if ln:
            x, y = line_center(ln)
            log(f"🎯 命中「游戏库」@ {(x, y)}，点击")
            _click_in_taptap(x, y)
            time.sleep(1.5)
            return True
        elapsed = int(time.time() - start)
        if elapsed - last >= 10:
            log(f"⏳ 等待「游戏库」导航 {elapsed}s（OCR: {[x['text'] for x in lines[:12]]}）")
            last = elapsed
        time.sleep(POLL_INTERVAL)
    return False


def click_game_in_sidebar(win):
    """在左侧边栏点击「铃兰之剑」条目。"""
    log("🔍 在左侧边栏定位「铃兰之剑」...")
    start = time.time()
    last = 0
    while time.time() - start < GAME_ITEM_TIMEOUT:
        win = get_taptap_window() or win
        activate_taptap(win)
        try:
            img = pyautogui.screenshot()
        except Exception as e:
            log(f"⚠️ 截图失败: {e}")
            time.sleep(POLL_INTERVAL)
            continue
        lines = ocr_image(img, sidebar_box(win))
        ln = find_text_line(lines, TEXT_GAME_ITEM, max_len=40,
                            exclude=("迷途", "搜索"))
        if ln:
            x, y = line_center(ln)
            log(f"🎯 命中侧边栏「{ln['text']}」@ {(x, y)}，点击")
            _click_in_taptap(x, y)
            time.sleep(2)
            return True
        elapsed = int(time.time() - start)
        if elapsed - last >= 10:
            log(f"⏳ 等待侧边栏游戏条目 {elapsed}s（OCR: {[x['text'] for x in lines[:12]]}）")
            last = elapsed
        time.sleep(POLL_INTERVAL)
    return False


def parse_start_button(lines):
    """解析游戏详情页按钮区域 OCR 结果 -> ('start'|'busy'|None, line|None)。

    只认短文本行，避免把页面其它位置的说明文字误当成按钮。
    """
    short = []
    for ln in lines:
        t = norm_text(ln["text"])
        if not t or len(t) > 8:
            continue
        short.append((ln, t))
    for ln, t in short:
        if TEXT_START in t:
            return "start", ln
    for ln, t in short:
        if any(k in t for k in TEXT_BUSY):
            return "busy", ln
    return None, None


def wait_page_and_click_start(win):
    """等待游戏详情页出现「开始游戏」并点击（必要时等待更新/下载完成）。"""
    log("🔍 等待游戏详情页「开始游戏」按钮...")
    start = time.time()
    last = 0
    last_busy = ""
    win_lost_since = None
    while time.time() - start < min(START_WAIT_TIMEOUT, max(1, budget_left())):
        if get_game_window() or process_running(GAME_PROCESS):
            log("✅ 游戏已开始运行，无需再点击「开始游戏」")
            release_taptap_topmost()
            return True
        win = get_taptap_window() or win
        if not win:
            now = time.time()
            if win_lost_since is None:
                win_lost_since = now
                log("⚠️ TapTap 窗口不见了，等待重新出现...")
                time.sleep(POLL_INTERVAL)
                continue
            if now - win_lost_since < TAPTAP_LOST_RECOVER:
                time.sleep(POLL_INTERVAL)
                continue
            # 窗口持续消失（被关闭/崩溃）：重新拉起 TapTap 并回到游戏详情页，
            # 而不是无日志地空等到 START_WAIT_TIMEOUT
            log(f"⚠️ TapTap 窗口已消失 {int(now - win_lost_since)}s，尝试重新拉起...")
            restored = ensure_taptap_window(timeout=60)
            if not restored:
                log("⛔ 重新拉起 TapTap 失败")
                return False
            log("🔄 TapTap 已重新拉起，重新进入游戏库 → 铃兰之剑...")
            activate_taptap(restored)
            time.sleep(1.5)
            if not click_library(restored) or not click_game_in_sidebar(restored):
                log("⛔ 重新拉起后未能回到游戏详情页")
                return False
            win = restored
            win_lost_since = None
            last_busy = ""
            time.sleep(1.0)
            continue
        win_lost_since = None
        activate_taptap(win)
        try:
            img = pyautogui.screenshot()
        except Exception as e:
            log(f"⚠️ 截图失败: {e}")
            time.sleep(POLL_INTERVAL)
            continue
        kind, ln = parse_start_button(ocr_image(img, start_button_box(win)))
        if kind == "start":
            x, y = line_center(ln)
            log(f"🎯 命中「开始游戏」@ {(x, y)}，点击")
            _click_in_taptap(x, y)
            release_taptap_topmost()  # 避免 TapTap 置顶盖住随后启动的游戏窗口
            return click_start_and_verify((x, y), win)
        if kind == "busy":
            busy = ln["text"]
            if busy != last_busy:
                log(f"⏳ 检测到「{busy}」，等待其变为「开始游戏」...")
                last_busy = busy
        elapsed = int(time.time() - start)
        if elapsed - last >= PROGRESS_LOG_INTERVAL:
            log(f"⏳ 等待「开始游戏」已 {elapsed}s")
            last = elapsed
        time.sleep(POLL_SLOW_INTERVAL if kind == "busy" else POLL_INTERVAL)
    return False


def click_start_and_verify(pos, win):
    """点击「开始游戏」后验证是否生效：必须检测到游戏进程/窗口，或按钮离开「开始游戏」状态。
    TapTap 窗口消失不直接判为生效；未生效则重新定位再点（窗口缺失时先尝试拉起恢复）。"""
    for attempt in range(1, CLICK_VERIFY_ATTEMPTS + 1):
        t_click = time.time()
        last_ocr = t_click
        while time.time() - t_click < CLICK_VERIFY_TIMEOUT:
            if get_game_window() or process_running(GAME_PROCESS):
                log("✅ 已检测到游戏进程/窗口，点击生效")
                return True
            now = time.time()
            w = get_taptap_window()
            if w and now - last_ocr >= 2:
                last_ocr = now
                activate_taptap(w)
                try:
                    img = pyautogui.screenshot()
                    kind, _ = parse_start_button(ocr_image(img, start_button_box(w)))
                except Exception as e:
                    log(f"⚠️ 验证截图失败: {e}")
                    kind = "start"
                if kind != "start":
                    log("✅ 点击已生效：「开始游戏」按钮已离开就绪状态")
                    return True
            time.sleep(0.5)
        log(f"⚠️ 第 {attempt} 次点击「开始游戏」后 {CLICK_VERIFY_TIMEOUT}s 内未检测到游戏，重新定位...")
        if attempt >= CLICK_VERIFY_ATTEMPTS:
            break
        time.sleep(2)
        win = get_taptap_window()
        if not win:
            log("⚠️ TapTap 窗口消失，尝试重新拉起后再确认...")
            win = ensure_taptap_window(timeout=45)
            if not win:
                log("⛔ TapTap 未能恢复")
                return False
        activate_taptap(win)
        try:
            img = pyautogui.screenshot()
        except Exception as e:
            log(f"⚠️ 截图失败: {e}")
            continue
        kind, ln = parse_start_button(ocr_image(img, start_button_box(win)))
        if kind != "start":
            log("✅ 点击已生效：「开始游戏」按钮已离开就绪状态")
            return True
        x, y = line_center(ln)
        log(f"🎯 重新点击「开始游戏」@ {(x, y)}")
        _click_in_taptap(x, y)
        release_taptap_topmost()
    return False


def wait_game_loaded(timeout=GAME_WAIT_TIMEOUT):
    """等待游戏进程与游戏窗口（UnityWndClass / 标题含「铃兰之剑」）出现。"""
    timeout = min(timeout, max(1, budget_left()))
    log(f"⏳ 等待游戏启动（进程 {GAME_PROCESS}，超时 {timeout}s）...")
    start = time.time()
    last_progress = 0
    while time.time() - start < timeout:
        proc = process_running(GAME_PROCESS)
        win = get_game_window() if proc else None
        if proc and win:
            log("✅ 游戏进程与窗口已出现，等待窗口加载完成...")
            time.sleep(6)
            return True
        elapsed = int(time.time() - start)
        if elapsed - last_progress >= 10:
            log(f"⏳ 已等待 {elapsed}s（进程={proc}，窗口={'有' if win else '无'}）")
            last_progress = elapsed
        time.sleep(2)
    log(f"⚠️ 等待游戏窗口超时（{timeout}s）")
    return False


# ---------- 主流程 ----------
def main():
    log("=" * 50)
    log("🎯 TapTap 预处理 - 启动《铃兰之剑》并等待加载")
    log("=" * 50)

    # 仅 Win32 控制器执行（安卓端等其它控制器直接跳过，不视为失败）
    ok_ctrl, msg_ctrl = is_win32_controller()
    if not ok_ctrl:
        log(f"ℹ️ {msg_ctrl}，跳过")
        return 0
    log(f"ℹ️ {msg_ctrl}")

    cleanup_old_logs()

    # 0. 启动器校验（换设备最常见的失败点前置）
    exe, source = find_taptap_exe()
    if not exe:
        log(f"❌ {source}")
        dump_failure("无法定位 TapTap.exe:\n" + source)
        return 3
    log(f"ℹ️ TapTap 启动器（{source}）: {exe}")

    if not os.path.isfile(OCR_PS1):
        msg = f"未找到 OCR 脚本: {OCR_PS1}，无法识别 TapTap 界面"
        log(f"❌ {msg}")
        dump_failure(msg)
        return 1

    # 1. 游戏已在运行：直接跳过
    if get_game_window():
        log("✅ 游戏窗口已在运行，跳过 TapTap 启动流程")
        return 0
    if process_running(GAME_PROCESS):
        log("ℹ️ 游戏进程已在运行，等待窗口出现...")
        if wait_game_loaded(60):
            return 0
        msg = ("游戏进程 SoC.exe 已在运行，但 60s 内未出现游戏窗口，"
               "疑似残留/卡死进程；请手动结束该进程后重试")
        log(f"❌ {msg}")
        dump_failure(msg)
        return 1

    # 2. 确保 TapTap 窗口就绪并激活
    win = ensure_taptap_window()
    if not win:
        dump_failure("TapTap 窗口未能出现（启动失败或超时）")
        return 1
    win = activate_taptap(win) or win
    time.sleep(1.5)

    # 3. 点击顶部「游戏库」
    if not click_library(win):
        dump_failure("未能在 TapTap 顶部找到并点击「游戏库」")
        return 1

    # 4. 左侧边栏点击「铃兰之剑」
    if not click_game_in_sidebar(win):
        dump_failure("未能在 TapTap 左侧边栏找到并点击「铃兰之剑」")
        return 1

    # 5. 等待「开始游戏」并点击
    if not wait_page_and_click_start(win):
        dump_failure("等待/点击「开始游戏」失败（可能仍在更新或页面异常）")
        return 1

    # 6. 等待游戏加载完成
    if not wait_game_loaded():
        dump_failure("点击「开始游戏」后未等到游戏窗口")
        return 1

    release_taptap_topmost()
    log("✅ 游戏已启动，预处理完成")
    return 0


_EXIT_CODE = None


def _log_exit(*_a):
    try:
        release_taptap_topmost()
    except Exception:
        pass
    try:
        with open(DEBUG_LOG, "a", encoding="utf-8") as f:
            ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            f.write(f"[{ts}] END code={_EXIT_CODE} elapsed={time.monotonic() - T_START:.0f}s\n")
    except Exception:
        pass


if __name__ == "__main__":
    import atexit
    import signal

    def _signal_exit(signum, frame):
        raise KeyboardInterrupt

    # Ctrl+C / CTRL_BREAK / 终止信号统一转为 KeyboardInterrupt，走下面的优雅退出
    for _sig_name in ("SIGINT", "SIGBREAK", "SIGTERM"):
        try:
            signal.signal(getattr(signal, _sig_name), _signal_exit)
        except Exception:
            pass

    atexit.register(_log_exit)
    atexit.register(release_launch_pid)
    reset_stale_launch()
    start_stop_watcher()
    try:
        code = main()
    except KeyboardInterrupt:
        log("⚠️ 收到中断信号（Ctrl+C / 接管），优雅退出")
        code = 130
    except Exception:
        import traceback
        try:
            with open(DEBUG_LOG, "a", encoding="utf-8") as f:
                f.write(traceback.format_exc())
        except Exception:
            pass
        dump_failure("脚本抛出未捕获异常")
        code = 2
    _EXIT_CODE = code
    sys.exit(code)
