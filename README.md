## 快速啟動

需要 Python 3.10 以上（Windows 安裝時請勾選 Add Python to PATH）。

**Windows：** 點兩下 `start_windows.bat`。若出現「Windows 已保護您的電腦」，按「其他資訊」→「仍要執行」。

**Mac：** 點兩下 `start_mac.command`。若被系統阻擋，到「系統設定 → 隱私權與安全性」按「仍要打開」。從 GitHub 下載的 zip 可能無法點兩下執行，請改用下面的備用方法。

**備用方法（兩種系統都適用）：** 在程式資料夾開啟終端機（Windows 為命令提示字元），輸入：

    pip install -r requirements.txt
    python -m streamlit run app.py

（Mac 請用 `python3`；Windows 若 `python` 無法執行，請改用 `py`。）

瀏覽器開啟後，在路徑欄貼上 `sample_screenshots` 資料夾的路徑，就能試玩。只有「AI 整理」需要自己的 Anthropic API 金鑰，沒有金鑰不影響其他功能。

---
# 📱 懶人相簿整理器

**滑一滑清照片，AI 幫你留重點。**

用「← 刪除　→ 保留」快速清理相簿；再用 AI 把散落在相簿裡的截圖，變成可以搜尋、不佔空間的文字筆記。

## 功能

| 頁面 | 說明 |
|---|---|
| 🏠 主頁 | 入口：新手使用手冊，以及各功能的捷徑 |
| 📖 新手使用手冊 | 為什麼做這個、三步驟開始、每個功能怎麼用、常見問題 |
| 🧹 滑動清理 | 一次顯示一張大圖，← 刪除、→ 保留（也可用滑鼠按按鈕）。刪除的照片先移到「垃圾桶」，可復原。可以按「⏸ 今天先到這裡」隨時停下來，程式會記住保留過的照片，下次從沒看過的接著清 |
| 🧠 AI 幫你整理資訊 | 用縮圖勾選截圖，Claude 產出分類、標題、重點、關鍵字、待辦。整理好的內容先放在「等你確認」，由你決定：存起來並刪除原圖、只存筆記、自己修改內容、請 AI 重新整理（可選詳細程度、寫補充要求）、或放棄；存起來之後還能復原。勾選 2 張以上時，會先詢問要不要合併成一則（依時間由舊到新，最多 10 張） |
| 🔎 我的筆記 | 關鍵字搜尋、分類篩選、匯出 CSV |
| 🗑️ 垃圾桶 | 刪掉的照片先放這裡。用縮圖預覽、勾選，再決定「放回資料夾」或「永久刪除」（會再確認一次）。永久刪除統一在這裡 |

## 快速開始

需要先安裝 **Python 3.10 以上**（建議 3.11 以上）：<https://www.python.org/downloads/>
（Windows 安裝時，請勾選 **Add python.exe to PATH**。）

### 方法一：雙擊啟動檔（最簡單）

- **Windows**：雙擊 `start_windows.bat`
- **Mac**：雙擊 `start_mac.command`（第一次若被擋下，對檔案按右鍵 →「打開」）

第一次會自動安裝需要的套件，要等幾分鐘；之後瀏覽器會自動開啟。要關閉程式，關掉那個黑色視窗即可。

### 方法二：自己輸入指令

在專案資料夾打開終端機（Windows：在資料夾空白處按住 `Shift` 再按右鍵 →「在此處開啟 PowerShell 視窗」；Mac：打開「終端機」，輸入 `cd ` 後把資料夾拖進去，按 Enter）：

```
# Windows
py -m pip install -r requirements.txt
py -m streamlit run app.py

# Mac / Linux
python3 -m pip install -r requirements.txt
python3 -m streamlit run app.py
```

瀏覽器沒有自動開啟的話，手動打開 <http://localhost:8501>。

## 沒有 API 金鑰也能試玩

「滑動清理」、新手手冊、垃圾桶、以及「我的筆記」裡的示範資料，都不需要金鑰。預設的圖片資料夾 `sample_screenshots` 有幾張範例圖，可以直接玩。

## 使用 AI 功能（需要 Claude API 金鑰）

第一次進入「🧠 AI 幫你整理資訊」，會請你貼上金鑰。金鑰只存在這次執行的記憶體裡，關掉程式就消失，不會寫進任何檔案。

金鑰請自己到 <https://platform.claude.com> 的 API keys 頁面建立。**不要把金鑰放進程式碼、README，或上傳到 GitHub。**

（進階：也可以把 `.env.example` 複製一份、改名為 `.env`，填入金鑰。Windows 的記事本會偷偷加上 `.txt`，要確認檔名真的是 `.env`；不確定的話，直接用畫面上貼金鑰的方式就好。）

AI 會用到的額度由你自己的帳戶支付。程式會在 AI 頁顯示這次用了多少 token，並粗估費用（僅供參考，以 Anthropic 後台為準）。

## 怎麼複製資料夾路徑

- **Mac**：在 Finder 對資料夾按右鍵，按住 `Option` 鍵，選「拷貝…為路徑名稱」
- **Windows**：選取資料夾，按 `Ctrl + Shift + C`；或按住 `Shift` 再按右鍵，選「複製為路徑」（前後的雙引號，程式會自動處理）

為了安全，程式**不會處理**「照片」App 的資料庫（`.photoslibrary`）、整顆磁碟機和系統資料夾。請先把要整理的照片匯出或複製到一個普通資料夾。

## iPhone 的 HEIC 照片

iPhone 傳過來的照片有時是 HEIC 格式，需要多裝一個套件才讀得到：

```
pip install -r requirements-heic.txt
```

沒裝的話，程式會在畫面上提醒你有幾張被略過。

## 資料與隱私

- 「滑動清理」、「垃圾桶」、「我的筆記」都只在你自己的電腦上運作。
- 只有按下「開始 AI 整理」（或「重新整理」）時，你勾選的照片才會被縮小，並傳到 Anthropic 的伺服器分析。含有證件、帳號密碼、他人隱私的照片，請不要勾選。
- 刪除的照片會先移到各資料夾裡的 `_待刪除/` 子資料夾（就是畫面上的「垃圾桶」），在垃圾桶按「永久刪除」之前都找得回來。
- 筆記存在專案資料夾的 `data/` 裡。更新程式時如果換了新資料夾，請把舊資料夾 `data/` 裡的 `.json` 檔複製過去。

## 檔案結構

| 檔案 | 用途 |
|---|---|
| `app.py` | 主程式：畫面與各個功能頁 |
| `ai_helper.py` | 和 Claude API 溝通：送出圖片、解析回覆、錯誤處理、用量 |
| `notes_store.py` | 筆記、草稿、「看過的照片」的儲存與讀取、匯出 |
| `photo_cache.py` | 照片顯示加速：先縮成適合螢幕的大小、背景預先準備下一張 |
| `home_pages.py` | 主頁與新手使用手冊，以及頁面名稱（導覽用） |
| `theme.py` | 外觀：背景圖樣、卡片、按鈕等樣式 |
| `requirements.txt` | 需要安裝的套件（寫的是我測過的版本範圍） |
| `requirements-heic.txt` | 選用：讀 iPhone 的 HEIC 照片 |
| `start_windows.bat`／`start_mac.command` | 雙擊啟動檔 |
| `.streamlit/config.toml` | 主題色與啟動設定（要在專案資料夾裡執行才會生效） |
| `assets/` | 背景圖樣（格紋、圓點），已裁成可無縫重複的小圖 |
| `sample_screenshots/` | 範例截圖（試玩用） |
| `data/demo_notes.json` | 示範筆記（預先寫好的範例，不是 AI 即時產生） |
| `data/notes.json` | 你確認過的筆記（自動產生） |
| `data/drafts.json` | AI 整理好、但還沒確認的內容（自動產生；重新整理網頁也不會消失） |
| `data/reviewed.json` | 滑動清理「看過並保留」的記錄（自動產生） |
| `data/id_cache.json` | 照片編號的快取（自動產生，刪掉也沒關係） |
| `.env.example` | 金鑰設定檔範本 |

## 已知限制

- 目前以電腦操作為主，不支援手機直接使用（程式讀的是電腦上的資料夾）。
- 開發與測試環境：macOS ＋ Chrome。另外以自動化測試驗證過 Python 3.10／3.12、Streamlit 1.50／1.68。Windows 已由同學在真機上測試：新安裝 Python（勾選 Add Python to PATH）後，點兩下 start_windows.bat 可正常啟動；若遇到問題請回報。
- 鍵盤左右鍵是靠一小段 JavaScript 做的；如果日後 Streamlit 改版而失效，畫面上的按鈕仍然可以用。

## 交作業或分享前

- **不要**把自己用過的資料夾直接壓縮或上傳。裡面的 `data/*.json` 有你的筆記內容，`.env` 有你的金鑰。
- 這些檔案已經列在 `.gitignore`，用 GitHub 上傳時不會被帶上去。
