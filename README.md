<img width="1919" height="1028" alt="螢幕擷取畫面 2026-12-17 185706" src="https://github.com/user-attachments/assets/fc3e2990-cbbf-4f9a-8ad6-2b231be51878" />

# SoundCloud CSV 播放佇列 (Desktop Player)

一款基於 Python (`pywebview`) 與 Edge WebView2 打造的輕量級 Windows 桌面端 SoundCloud 播放器。

專為管理大量歌曲的本地 CSV 播放清單設計，提供穩定的本地佇列持久化、免受 SoundCloud 官方佇列限制的播放體驗，以及與 Windows 11 融合的暗黑半透明桌面介面。


## 主要特色

* **大型 CSV 播放清單匯入**：支援匯入數千首曲目的 `.csv` 清單，採用動態視窗渲染（僅渲染當前曲目前後 400 首），保持清單捲動流暢不卡頓。

* **本地進度持久化**：自動將播放清單與當前曲目索引儲存於本地 `playlist_state.json`，關閉或重啟程式時無縫恢復上次的佇列位置。

* **Windows 11 原生視覺整合**：透過 Win32 與 DWM API 套用沉浸式暗黑標題列、圓角外框與視窗整體半透明質感，搭配 `#121212` 深色半透明網頁介面。

* **系統匣背景常駐與單一實例**：
  * 視窗最小化時自動收合至右下角系統匣（System Tray），點擊圖示可快速切換顯示或隱藏。
  * 內建 Mutex 與本地 IPC 喚醒機制，重複開啟程式時會自動喚醒並置頂既有視窗，不會重複啟動多個播放器。

* **貼近主流播放器的操作細節**：
  * **智慧「上一首」**：曲目播放超過 5 秒後點擊「上一首 (`⏮`)」會直接將進度歸零重頭播放；未滿 5 秒點擊則切換至前一首曲目。
  * **跑馬燈點擊複製**：頂部曲名過長時自動平滑捲動，點擊跑馬燈區域即可一鍵複製純曲名至剪貼簿。
  * **不可播曲目自動跳過**：遇到創作者禁止外部嵌入或地區受限的音軌時，自動標記並於逾時後跳至下一首，避免自動續播中斷。
  * **外部瀏覽器備用開啟**：在佇列清單中的任一曲目上點擊滑鼠右鍵，可直接以系統預設瀏覽器開啟該首歌曲的 SoundCloud 原生頁面。
  * **視窗位置與尺寸自動記憶**：首次啟動會依據主螢幕解析度自動置中並調整合適高度；拖曳移動或縮放視窗後，會自動將座標與大小儲存於本地 `window_config.json`，下次開啟無縫恢復原位（支援多螢幕配置）。


## 專案檔案結構

```text
soundcloud_player/
├── player_app.py          # 主程式：pywebview 視窗、本地 HTTP 服務、DWM 外觀與系統匣控制
├── sc_player.html         # 前端介面：SoundCloud Widget SDK 整合、CSV 解析與播放佇列邏輯
├── run.bat                # Windows 相對路徑靜默啟動腳本
├── sample_playlist.csv    # 範例測試播放清單
├── playlist_state.json    # 本地播放清單與進度紀錄（執行後自動產生）
└── window_config.json     # 視窗位置與尺寸記憶（執行後自動產生）
└── README.md              # 專案說明文件
```

> **提示**：請確保本地資料夾中的主程式與前端檔名與程式碼內的參照一致（目前 `player_app.py` 預設載入 `sc_player.html`，`run.bat` 預設執行 `player_app.py`）。


## 環境需求與安裝步驟

### 1. 系統環境

* **作業系統**：Windows 10 / Windows 11（需具備 Microsoft Edge WebView2 Runtime，Windows 11 已內建）
* **Python 版本**：Python 3.10 或以上

### 2. 安裝 Python 依賴套件

在專案資料夾內開啟終端機，執行以下指令安裝必要套件：

```bash
pip install pywebview pystray Pillow
```


## 啟動與使用方式

### 啟動播放器

* **方式一（推薦）**：雙擊專案目錄內的 **`run.bat`**，將透過 `pythonw.exe` 啟動。
  * *若需建立桌面捷徑，可對 `run.bat` 按右鍵 $\rightarrow$「傳送到」$\rightarrow$「桌面快捷方式」。*
* **方式二**：在終端機直接執行：

  ```bash
  python player_app.py
  ```

### 視窗位置與大小記憶（支援多螢幕）
* **開箱即用**：首次啟動時，程式會自動偵測主螢幕解析度並將視窗置中顯示，避免視窗超出不同螢幕的可視範圍。
* **自動記憶狀態**：當你拖曳視窗（包含移至副螢幕）或調整視窗大小後，程式會自動將目前的座標與尺寸寫入本地 `window_config.json`，下次啟動時自動恢復上次的位置與大小。
* **重置視窗位置**：若更換螢幕導致視窗超出畫面，只需刪除專案目錄下的 `window_config.json` 並重新啟動程式，即可恢復主螢幕預設置中狀態。


## CSV 播放清單格式說明

點擊播放器左下角的 **`📁`** 按鈕即可匯入 UTF-8 編碼的 `.csv` 檔案（支援含 BOM 的 UTF-8 格式）。解析器會自動尋找包含 `soundcloud.com` 的欄位作為播放網址，並取其前一欄作為曲目標題：

```csv
id,title,url
1,Track Title Example A,https://soundcloud.com/artist/track-a
2,"Track Title, With Comma",https://soundcloud.com/artist/track-b
```

* 程式內附 **`sample_playlist.csv`** 可直接匯入測試。


## 已知限制

本專案透過 SoundCloud 官方公開的 [Widget SDK](https://developers.soundcloud.com/docs/api/html5-widget) 進行串流播放，因此受限於 SoundCloud 官方伺服器政策：

1. **SoundCloud Go+ 付費曲目**：部分商業版權歌曲在未登入會員的外部 Embed 環境中僅提供前 **30 秒**試聽片段。
2. **禁止嵌入曲目**：若創作者在後台關閉第三方網站嵌入權限，播放器將無法串流音訊並自動跳至下一首（可對該曲目按滑鼠右鍵在外部瀏覽器開啟收聽）。


## 授權與聲明

* 本工具為非官方第三方桌面封裝應用，所有音訊串流與版權皆歸 SoundCloud 及其原創作者所有。
