import os
import sys
import json
import threading
import time
import ctypes
from ctypes import wintypes
from http.server import HTTPServer, SimpleHTTPRequestHandler
from PIL import Image

# 0. 單一實例(Single Instance)與喚醒機制
import socket

MUTEX_NAME = "Global\\SC_Player_SingleInstance_Mutex"
IPC_PORT = 18521  # 專門用於喚醒的本地監聽 Port

def bring_window_to_front():
    """將視窗從系統匣喚醒、還原並強制置頂"""
    if not window:
        return
    try:
        window.show()
        window.restore()

        hwnd = None
        if hasattr(window, 'native') and hasattr(window.native, 'Handle'):
            hwnd = window.native.Handle.ToInt32()
        elif hasattr(window, 'hwnd'):
            hwnd = window.hwnd

        if hwnd:
            user32 = ctypes.windll.user32
            # 突破 Windows 前景鎖定限制（強制喚醒焦點）
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
    except Exception as e:
        print(f"喚醒視窗失敗: {e}")

def start_ipc_server():
    """第一個實例背景監聽喚醒指令"""
    def _listen():
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", IPC_PORT))
            s.listen(5)
            while not is_exiting:
                conn, _ = s.accept()
                data = conn.recv(1024)
                if data == b"WAKE":
                    bring_window_to_front()
                conn.close()
        except Exception:
            pass

    threading.Thread(target=_listen, daemon=True).start()

def enforce_single_instance():
    """檢查是否已有實例，若有則通知它喚醒並退出本進程"""
    kernel32 = ctypes.windll.kernel32
    ERROR_ALREADY_EXISTS = 183

    kernel32.SetLastError(0)
    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        # 已有實例：發送喚醒指令給已存在的實例
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(1.0)
            s.connect(("127.0.0.1", IPC_PORT))
            s.sendall(b"WAKE")
            s.close()
        except Exception:
            pass
        sys.exit(0)

    # 第一個實例：啟動監聽線程
    start_ipc_server()
    return mutex

# 1. 注入 Chromium 核心放行參數
CHROMIUM_FLAGS = (
    "--disable-background-timer-throttling "
    "--disable-backgrounding-occluded-windows "
    "--disable-renderer-backgrounding "
    "--autoplay-policy=no-user-gesture-required "
    "--disable-features=CalculateNativeWinOcclusion,IntensiveWakeUpThrottling,AudioServiceOutOfProcess "
    "--enable-features=EncryptedMediaExtensions "
    "--unsafely-treat-insecure-origin-as-secure=http://127.0.0.1:18520"
)
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = CHROMIUM_FLAGS

current_dir = os.path.dirname(os.path.abspath(__file__))
state_file = os.path.join(current_dir, "playlist_state.json")
icon_file = os.path.join(current_dir, "sc_icon.ico")

import webview
import pystray

# 2. 本地 HTTP 服務
PORT = 18520
class QuietHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=current_dir, **kwargs)
    def log_message(self, format, *args):
        pass

def start_server():
    server = HTTPServer(("127.0.0.1", PORT), QuietHandler)
    server.serve_forever()

threading.Thread(target=start_server, daemon=True).start()
time.sleep(0.3)

file_lock = threading.Lock()

# 記憶體常駐狀態：僅保存清單與進度
current_state = {
    "playlist": [],
    "current_index": 0
}

def load_initial_state():
    """啟動時僅載入清單與播放進度"""
    global current_state
    if os.path.exists(state_file):
        try:
            with open(state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    current_state["playlist"] = data.get("playlist", [])
                    current_state["current_index"] = data.get("current_index", 0)
        except Exception as e:
            print(f"讀取初次設定失敗: {e}")

load_initial_state()

def flush_state_to_disk():
    """安全寫入硬碟"""
    with file_lock:
        try:
            with open(state_file, "w", encoding="utf-8") as f:
                json.dump(current_state, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"狀態寫入硬碟失敗: {e}")

# 3. 提供給前端 JS 呼叫的 Python 儲存 API
class StorageAPI:
    def save_state(self, playlist, current_index):
        if playlist and len(playlist) > 0:
            current_state["playlist"] = playlist
            current_state["current_index"] = current_index
            flush_state_to_disk()
        return True

    def load_state(self):
        return {
            "playlist": current_state["playlist"],
            "current_index": current_state["current_index"]
        }

storage_api = StorageAPI()

# 4. Windows DWM 原生標題列染色、圓角與 SoundCloud 圖示載入
def apply_dark_titlebar_and_icon(win):
    try:
        time.sleep(0.2)
        hwnd = None
        if hasattr(win, 'native') and hasattr(win.native, 'Handle'):
            hwnd = win.native.Handle.ToInt32()
        elif hasattr(win, 'hwnd'):
            hwnd = win.hwnd

        if not hwnd:
            return

        user32 = ctypes.windll.user32
        dwmapi = ctypes.WinDLL("dwmapi")

        # 載入實體 .ico 圖示
        if os.path.exists(icon_file):
            IMAGE_ICON = 1
            LR_LOADFROMFILE = 0x00000010
            LR_DEFAULTSIZE = 0x00000040
            WM_SETICON = 0x0080
            hicon = user32.LoadImageW(None, icon_file, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if hicon:
                user32.SendMessageW(hwnd, WM_SETICON, 0, hicon)  # ICON_SMALL
                user32.SendMessageW(hwnd, WM_SETICON, 1, hicon)  # ICON_BIG

        # DWM 沉浸式暗黑標題列與大圓角
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        DWMWA_BORDER_COLOR = 34
        DWMWA_CAPTION_COLOR = 35
        DWMWA_TEXT_COLOR = 36
        DWMWA_WINDOW_CORNER_PREFERENCE = 33

        # 1. 暗黑模式
        use_dark = wintypes.BOOL(True)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(use_dark), ctypes.sizeof(use_dark))

        # 2. Windows 11 大圓角
        corner_pref = wintypes.DWORD(2)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref))

        # 3. 標題列底色 (#121212)
        caption_color = wintypes.DWORD(0x00121212)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_CAPTION_COLOR, ctypes.byref(caption_color), ctypes.sizeof(caption_color))

        # 4. 外邊框細線 (#2A2A2A)
        border_color = wintypes.DWORD(0x00333333)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ctypes.byref(border_color), ctypes.sizeof(border_color))

        # 5. 標題文字顏色 (#FF5500)
        text_color = wintypes.DWORD(0x000055FF)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_TEXT_COLOR, ctypes.byref(text_color), ctypes.sizeof(text_color))
        
        # 6. 將視窗設為分層視窗並設定整體透明度
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        LWA_ALPHA = 0x00000002

        # 取得原擴展樣式並加上分層樣式
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_LAYERED)

        # 設定整體透明度：範圍 0 (全透明) ~ 255 (不透明)
        user32.SetLayeredWindowAttributes(hwnd, 0, 250, LWA_ALPHA)
        
    except Exception as e:
        print(f"原生標題列暗黑或圖示設定未生效: {e}")

# 5. 系統匣托盤相關
window = None
tray_icon = None
is_exiting = False

def get_tray_image():
    if os.path.exists(icon_file):
        try:
            return Image.open(icon_file)
        except Exception:
            pass
    from PIL import ImageDraw
    img = Image.new('RGBA', (64, 64), color=(0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, 60, 60), fill='#ff5500')
    draw.polygon([(24, 18), (24, 46), (46, 32)], fill='#ffffff')
    return img

def toggle_window(icon=None, item=None):
    """點擊系統匣圖示：已顯示則先存位置再隱藏，已隱藏則喚醒"""
    if not window:
        return
    try:
        hwnd = None
        if hasattr(window, 'native') and hasattr(window.native, 'Handle'):
            hwnd = window.native.Handle.ToInt32()
        elif hasattr(window, 'hwnd'):
            hwnd = window.hwnd

        user32 = ctypes.windll.user32
        is_visible = user32.IsWindowVisible(hwnd) if hwnd else False
        is_iconic = user32.IsIconic(hwnd) if hwnd else False

        if is_visible and not is_iconic:
            save_window_geometry()  # 隱藏進托盤前先存檔
            window.hide()
        else:
            window.show()
            window.restore()
            if hwnd:
                user32.SetForegroundWindow(hwnd)
    except Exception:
        window.show()
        window.restore()

def quit_app(icon=None, item=None):
    global is_exiting
    if is_exiting:
        return
    save_window_geometry()  # 結束程式前先存檔
    is_exiting = True

    if tray_icon:
        try:
            tray_icon.stop()
        except Exception:
            pass
    time.sleep(0.1)
    os._exit(0)

def on_system_minimized():
    """縮小時先存位置，再收合進系統匣"""
    if window and not is_exiting:
        save_window_geometry()
        window.restore()
        window.hide()

def setup_tray():
    global tray_icon
    menu = pystray.Menu(
        # 設為 default=True，左鍵點擊/雙擊托盤圖示時會直接觸發此行為
        pystray.MenuItem("開啟/隱藏", toggle_window, default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("結束", quit_app)
    )
    tray_icon = pystray.Icon("SC_Player", get_tray_image(), "CSV 播放佇列", menu)
    tray_icon.run()

# 6. 視窗座標與大小
window_config_file = os.path.join(current_dir, "window_config.json")
geom_save_timer = None

def get_initial_window_geometry():
    """讀取本地記憶的視窗座標與大小；若無紀錄則依據主螢幕自動置中"""
    default_width = 520
    default_height = 820

    if os.path.exists(window_config_file):
        try:
            with open(window_config_file, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                w = cfg.get("width", default_width)
                h = cfg.get("height", default_height)
                x = cfg.get("x")
                y = cfg.get("y")
                if w >= 280 and h >= 170:
                    return {"width": w, "height": h, "x": x, "y": y}
        except Exception:
            pass

    # 首次啟動：偵測 Windows 主螢幕解析度並置中
    try:
        user32 = ctypes.windll.user32
        screen_w = user32.GetSystemMetrics(0)
        screen_h = user32.GetSystemMetrics(1)
        width = min(default_width, screen_w - 80)
        height = min(default_height, screen_h - 100)
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        return {"width": width, "height": height, "x": x, "y": y}
    except Exception:
        return {"width": default_width, "height": default_height, "x": None, "y": None}

def save_window_geometry():
    """透過 Win32 GetWindowRect 精準讀取並寫入視窗位置與尺寸"""
    if not window:
        return
    try:
        hwnd = None
        if hasattr(window, 'native') and hasattr(window.native, 'Handle'):
            hwnd = window.native.Handle.ToInt32()
        elif hasattr(window, 'hwnd'):
            hwnd = window.hwnd

        if not hwnd:
            return

        user32 = ctypes.windll.user32
        # 僅在視窗可見且非最小化狀態下才紀錄（避免寫入系統匣隱藏時的無效座標）
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return

        rect = wintypes.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            width = rect.right - rect.left
            height = rect.bottom - rect.top
            x = rect.left
            y = rect.top

            if width >= 280 and height >= 170 and x > -10000 and y > -10000:
                cfg = {
                    "width": width,
                    "height": height,
                    "x": x,
                    "y": y
                }
                with open(window_config_file, "w", encoding="utf-8") as f:
                    json.dump(cfg, f, indent=2)
    except Exception as e:
        print(f"儲存視窗位置失敗: {e}")

def schedule_save_geometry(*args):
    """拖曳或縮放視窗後延遲 0.5 秒自動存檔（防抖動）"""
    global geom_save_timer
    if geom_save_timer:
        geom_save_timer.cancel()
    geom_save_timer = threading.Timer(0.5, save_window_geometry)
    geom_save_timer.daemon = True
    geom_save_timer.start()

if __name__ == "__main__":

    instance_mutex = enforce_single_instance()
    geom = get_initial_window_geometry()

    window_kwargs = {
        "title": "SoundCloud CSV 播放佇列",
        "url": f"http://127.0.0.1:{PORT}/sc_player.html",
        "width": geom["width"],
        "height": geom["height"],
        "resizable": True,
        "min_size": (280, 170),
        "frameless": False,
        "background_color": "#121212",
        "js_api": storage_api
    }

    # 僅在有有效座標時傳入 x, y
    if geom["x"] is not None and geom["y"] is not None:
        window_kwargs["x"] = geom["x"]
        window_kwargs["y"] = geom["y"]

    window = webview.create_window(**window_kwargs)

    # 綁定事件
    window.events.minimized += on_system_minimized
    window.events.closed += quit_app
    window.events.loaded += lambda: threading.Thread(
        target=apply_dark_titlebar_and_icon, args=(window,), daemon=True
    ).start()

    threading.Thread(target=setup_tray, daemon=True).start()
    webview.start(gui="edgechromium", debug=False)