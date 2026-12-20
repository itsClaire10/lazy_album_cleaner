"""懶人相簿整理器：滑一滑清照片，AI 幫你留重點

三個功能頁：
1. 滑動清理：← 刪除 / → 保留（刪除只是移到「垃圾桶」，可復原；可以隨時先停下來，下次接著清）
2. AI 整理：讓 Claude 看截圖，擷取重點、分類，存成筆記
3. 我的筆記：搜尋、篩選、匯出 AI 整理好的重點

執行方式：
    pip install -r requirements.txt
    streamlit run app.py
"""

import hashlib
import inspect
import io
import re
import shutil
import time
from datetime import datetime
from pathlib import Path, PurePath

import streamlit as st
from PIL import Image, ImageOps

import ai_helper
import notes_store
import photo_cache
import theme
from home_pages import AI, CLEAN, HOME, MANUAL, NOTES, PAGES, TRASH, go_to, page_home, page_manual, top_nav

# 如果有安裝 pillow-heif，就可以讀 iPhone 的 HEIC 照片（沒裝也不影響其他功能）
try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIC_OK = True
except ImportError:
    HEIC_OK = False

APP_DIR = Path(__file__).parent
TRASH_NAME = "_待刪除"
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"} | ({".heic", ".heif"} if HEIC_OK else set())
DEFAULT_FOLDER = APP_DIR / "sample_screenshots"


def clean_path_text(text: str) -> str:
    """整理使用者貼上的路徑。Windows 的「複製為路徑」會在前後加雙引號，這裡拿掉引號和多餘的空白。"""
    return (text or "").strip().strip('"').strip("'").strip()


# 不准當成「照片資料夾」的系統位置（程式會搬動、刪除裡面的檔案，所以要擋）
_POSIX_SYSTEM = {"system", "usr", "bin", "sbin", "etc", "library", "applications", "dev", "proc", "sys", "boot"}
_WINDOWS_SYSTEM = {"windows", "program files", "program files (x86)", "programdata"}


def folder_problem(folder: PurePath):
    """資料夾如果不能用，回傳原因（文字）；可以用就回傳 None。Mac 和 Windows 的路徑都能判斷。"""
    parts = [part.lower() for part in folder.parts]
    if any(part.endswith(".photoslibrary") for part in parts):
        return (
            "這是「照片」App 的資料庫（.photoslibrary）。直接搬動、刪除裡面的檔案，可能弄壞你的照片庫，"
            "所以這個程式不會處理它。請先把要整理的照片匯出（或複製）到另一個普通的資料夾，再貼那個資料夾的路徑。"
        )
    if folder.anchor and folder.parent == folder:
        return "這是整顆磁碟機（最外層）。範圍太大了，為了安全請改選你放照片的那個資料夾。"
    if len(parts) > 1:
        is_windows = bool(folder.drive)
        top = parts[1]
        if (is_windows and top in _WINDOWS_SYSTEM) or (not is_windows and parts[0] == "/" and top in _POSIX_SYSTEM):
            return "這是系統資料夾。為了安全，這個程式不會處理它，請改選你自己放照片的資料夾。"
    return None


def move_file(src, dest, retries: int = 6, delay: float = 0.2) -> None:
    """搬檔案。Windows 上，照片偶爾會被別的程式（預覽視窗、防毒軟體、雲端同步）暫時佔用，
    所以搬不動時先稍等再試幾次，還是不行才放棄（交給呼叫的地方顯示提醒）。"""
    last = None
    for _ in range(retries):
        try:
            shutil.move(str(src), str(dest))
            return
        except PermissionError as e:  # Windows 的「檔案正在使用中」就是這個錯誤
            last = e
            time.sleep(delay)
    raise last


def busy_message(name: str) -> str:
    return (
        f"「{name}」現在被別的程式使用中，暫時搬不動（可能是預覽視窗、防毒軟體或雲端同步）。"
        "把那個程式或視窗關掉，再按一次就可以了。這張照片沒有被動到。"
    )


def safe_resolve(folder: Path) -> Path:
    try:
        return folder.resolve()
    except OSError:
        return folder

st.set_page_config(page_title="懶人相簿整理器", page_icon="📱", layout="centered")


# ---------- 共用：檔案處理 ----------
def list_images(folder: Path) -> list[Path]:
    """列出資料夾（不含子資料夾）內的圖片，最新的排最前面。"""
    if not folder.is_dir():
        return []
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS]
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


def unique_path(dest: Path) -> Path:
    """如果待刪除資料夾已有同名檔案，就在檔名後面加編號，避免覆蓋。"""
    if not dest.exists():
        return dest
    i = 1
    while True:
        candidate = dest.with_name(f"{dest.stem}_{i}{dest.suffix}")
        if not candidate.exists():
            return candidate
        i += 1


def init_state(folder: Path, include_reviewed: bool = False) -> None:
    """載入資料夾。預設會略過「之前已經看過並保留」的照片，讓使用者從還沒看過的接著清。"""
    images = list_images(folder)
    reviewed = {} if include_reviewed else notes_store.load_reviewed(str(folder))
    queue = [p for p in images if notes_store.photo_key(p) not in reviewed]
    st.session_state.folder = str(folder)
    st.session_state.queue = queue
    st.session_state.skipped = len(images) - len(queue)  # 因為之前保留過而略過的張數
    st.session_state.pos = 0
    st.session_state.history = []  # 每筆：(原路徑, 動作, 目前路徑, 檔案大小, 照片辨識碼)
    st.session_state.paused = False  # 是否按了「今天先到這裡」
    skipped_heic = 0
    if not HEIC_OK and folder.is_dir():
        try:
            skipped_heic = sum(1 for f in folder.iterdir() if f.is_file() and f.suffix.lower() in (".heic", ".heif"))
        except OSError:
            pass
    st.session_state.heic_skipped = skipped_heic  # 因為沒裝 HEIC 支援而被略過的張數
    st.session_state.trash_selected = set()  # 垃圾桶頁：已勾選的照片
    st.session_state.trash_page = 0
    st.session_state.trash_confirm = False
    st.session_state.trash_notice = None
    st.session_state.notice = None
    st.session_state.ai_selected = set()  # AI 整理頁：已勾選的圖片路徑
    st.session_state.ai_page = 0
    st.session_state.ai_errors = None
    st.session_state.ai_last = None  # 最近一次「存起來」的紀錄（讓使用者可以復原）
    st.session_state.ai_confirm = False  # 勾選 2 張以上按開始後，是否正在詢問「要不要合併」


# ---------- 共用：AI 整理 ----------
def current_api_key() -> str:
    return ai_helper.get_api_key(st.session_state.get("api_key", ""))


# Streamlit 的輸入框一旦離開畫面，裡面的值就會被清掉。
# 金鑰只在「AI 整理」頁輸入，但在滑動清理頁也要能用（自動整理），
# 所以輸入後另外存到一般變數，換頁也不會消失。
def save_api_key() -> None:
    st.session_state.api_key = st.session_state.get("api_key_widget", "").strip()


def save_model_name() -> None:
    st.session_state.model_name_val = st.session_state.get("model_name_widget", "").strip()


def save_auto_ai() -> None:
    st.session_state.auto_ai_on = bool(st.session_state.get("auto_ai"))


MAX_MERGE = 10  # 一次最多合併幾張（太多張會花很多額度，結果也容易失焦）


def model_name() -> str:
    return st.session_state.get("model_name_val") or ai_helper.DEFAULT_MODEL


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def fmt_size(num_bytes: int) -> str:
    return f"{num_bytes / 1024 / 1024:.1f} MB"


def run_ai(paths: list[Path], level: str = "標準", extra: str = "") -> dict:
    client = ai_helper.make_client(current_api_key())
    result = ai_helper.analyze_images(client, paths, model_name(), level, extra)
    usage = result.get("usage") or {}
    total = st.session_state.get("ai_usage") or {"calls": 0, "input": 0, "output": 0}
    st.session_state.ai_usage = {
        "calls": total["calls"] + 1,
        "input": total["input"] + usage.get("input", 0),
        "output": total["output"] + usage.get("output", 0),
    }
    return result


def usage_caption() -> None:
    """告訴使用者這次開啟程式以來，AI 大概用了多少額度。"""
    u = st.session_state.get("ai_usage")
    if not u or not u["calls"]:
        return
    cost = ai_helper.estimate_cost_usd(model_name(), u["input"], u["output"])
    text = f"📊 這次開啟程式以來，AI 整理了 {u['calls']} 次，共用了約 {u['input']:,} 個輸入 token、{u['output']:,} 個輸出 token"
    if cost is not None:
        text += f"，粗估約 US${cost:.4f}"
    st.caption(text + "。（實際費用以 Anthropic 後台為準）")


def privacy_notice() -> None:
    st.info(
        "🔒 **隱私提醒**：按下「開始 AI 整理」後，你勾選的照片會先縮小，再傳到 Anthropic 的伺服器分析。"
        "含有身分證件、帳號密碼、他人隱私的照片，請不要勾選。"
        "其他功能（滑動清理、垃圾桶、筆記）都只在你自己的電腦上運作。"
    )


def heic_notice() -> None:
    n = st.session_state.get("heic_skipped", 0)
    if n:
        st.warning(
            f"這個資料夾裡有 {n} 張 HEIC／HEIF 照片（iPhone 常見的格式），目前讀不了，所以先略過了。"
            "要處理它們，請在終端機執行 `pip install pillow-heif`（Windows 用 `py -m pip install pillow-heif`），再重新啟動程式。"
        )


def create_draft(paths: list[Path]) -> tuple[str, dict]:
    """請 AI 整理，結果先存成「等你確認」的草稿：還不是筆記，也不會動到原圖。

    已經整理過、或已經在等確認的圖片不會重複送出（省錢）。
    paths 要依順序排好（由前到後）；2 張以上視為同一份內容，合併成一則。
    """
    member_ids = [fid(p) for p in paths]
    merged = len(paths) > 1
    draft_id = notes_store.merged_id(member_ids) if merged else member_ids[0]
    for store in (notes_store.load_notes(), notes_store.load_drafts()):
        found = notes_store.find_note_for(store, draft_id)
        if found:
            return found

    draft = run_ai(paths)
    draft.update(
        level="標準",
        extra="",
        model=model_name(),
        analyzed_at=now_text(),
        members=member_ids,
        files=[p.name for p in paths],
        paths=[str(p) for p in paths],
        file=f"{paths[0].name}（等 {len(paths)} 張）" if merged else paths[0].name,
        path=str(paths[0]),
    )
    if merged:
        draft["merged"] = True
    notes_store.save_draft(draft_id, draft)
    return draft_id, draft


def redo_draft(draft_id: str, level: str, extra: str) -> dict:
    """用不同的詳細程度、或使用者的補充要求，請 AI 重新整理同一則草稿。"""
    draft = notes_store.load_drafts()[draft_id]
    paths = [Path(x) for x in draft["paths"]]
    missing = [p.name for p in paths if not p.exists()]
    if missing:
        raise FileNotFoundError("找不到原圖：" + "、".join(missing))
    draft.update(run_ai(paths, level, extra))
    draft.update(
        level=level,
        extra=(extra or "").strip(),
        model=model_name(),
        analyzed_at=now_text(),
        rev=draft.get("rev", 0) + 1,  # 內容換了，修改表單也要跟著換成新內容
        edited=False,
    )
    notes_store.save_draft(draft_id, draft)
    return draft


def save_draft_edits(draft_id: str, title: str, category: str, summary: str, keywords_text: str, todo: str) -> None:
    """使用者手動修改 AI 整理的內容（存起來之前）。"""
    draft = notes_store.load_drafts().get(draft_id)
    if not draft:
        return
    keywords = [k.strip() for k in re.split(r"[,，、;；\n]+", keywords_text or "") if k.strip()]
    draft.update(
        title=(title or "").strip() or "（無標題）",
        category=category,
        summary=(summary or "").strip(),
        keywords=keywords,
        todo=(todo or "").strip(),
        edited=True,
        rev=draft.get("rev", 0) + 1,
    )
    notes_store.save_draft(draft_id, draft)


def move_to_trash(paths: list[Path]) -> list[tuple[str, str]]:
    """把檔案移到各自所在資料夾的「_待刪除」（可以復原）。中途失敗會全部放回去，不會只做一半。"""
    moved: list[tuple[str, str]] = []
    try:
        for path in paths:
            if not path.exists():
                continue
            trash = path.parent / TRASH_NAME
            trash.mkdir(exist_ok=True)
            dest = unique_path(trash / path.name)
            move_file(path, dest)
            moved.append((str(path), str(dest)))
    except Exception:
        for orig, dest in reversed(moved):
            try:
                move_file(dest, orig)
            except OSError:
                pass
        raise
    return moved


def accept_draft(draft_id: str, delete_originals: bool) -> None:
    """使用者同意：草稿變成正式筆記。delete_originals=True 時，原圖移到「_待刪除」。"""
    s = st.session_state
    draft = notes_store.load_drafts().get(draft_id)
    if not draft:
        return
    moved: list[tuple[str, str]] = []
    try:
        size = sum(Path(x).stat().st_size for x in draft["paths"] if Path(x).exists())
        note = {k: v for k, v in draft.items() if k not in ("level", "extra", "rev")}
        if delete_originals:
            moved = move_to_trash([Path(x) for x in draft["paths"]])
            if moved:
                note["trashed"] = True
                note["paths"] = [dest for _, dest in moved]  # 筆記頁還找得到縮圖
                note["path"] = note["paths"][0]
        notes_store.save_note(draft_id, note)
        notes_store.delete_draft(draft_id)
    except Exception as e:
        for orig, dest in reversed(moved):
            try:
                move_file(dest, orig)
            except OSError:
                pass
        s.ai_error = f"沒有成功，什麼都沒有改動：{e}"
        return
    s.ai_last = {
        "id": draft_id,
        "draft": draft,
        "moved": moved,
        "size": size,
        "title": note.get("title", ""),
        "wanted_delete": delete_originals,
    }


def undo_ai_action() -> None:
    """復原最近一次「存起來」：原圖放回原位、筆記撤銷，內容退回「等你確認」。"""
    s = st.session_state
    last = s.get("ai_last")
    if not last:
        return
    try:
        for orig, dest in last["moved"]:
            if Path(dest).exists() and not Path(orig).exists():
                move_file(dest, orig)
        notes_store.delete_note(last["id"])
        notes_store.save_draft(last["id"], last["draft"])
    except Exception as e:
        s.ai_error = f"復原沒有成功：{e}"
        return
    s.ai_last = None


def discard_draft(draft_id: str) -> None:
    """放棄這則：草稿丟掉，原圖完全沒動，會回到「還沒整理」的清單。"""
    notes_store.delete_draft(draft_id)
    st.session_state.ai_last = None


def show_note(note: dict) -> None:
    st.markdown(f"**{note.get('title', '（無標題）')}**　`{note.get('category', '其他')}`")
    if note.get("edited"):
        st.caption("✏️ 已手動修改")
    if note.get("merged"):
        st.caption(f"🔗 由 {len(note.get('files', []))} 張截圖合併整理：" + "、".join(note.get("files", [])))
    if note.get("summary"):
        st.markdown(note["summary"])
    if note.get("todo"):
        st.info(f"📌 待辦：{note['todo']}")
    if note.get("keywords"):
        st.caption("🏷️ " + "　".join(note["keywords"]))


# ---------- 滑動清理的按鈕動作 ----------
def act(action: str) -> None:
    s = st.session_state
    s.notice = None
    path: Path = s.queue[s.pos]
    size = path.stat().st_size
    key = notes_store.photo_key(path)
    dest = path
    if action == "delete":
        trash = Path(s.folder) / TRASH_NAME
        trash.mkdir(exist_ok=True)
        dest = unique_path(trash / path.name)
        try:
            move_file(path, dest)
        except OSError:
            s.notice = ("warning", busy_message(path.name))
            return  # 這張沒動到，也不往下一張
    else:  # 保留：記下來，下次就不用再看這張
        notes_store.mark_reviewed(s.folder, key, now_text())
    s.history.append((path, action, dest, size, key))
    s.pos += 1

    # 按「保留」時，如果有開啟自動整理，就順便交給 AI
    if action == "keep" and s.get("auto_ai_on"):
        if not current_api_key():
            s.notice = ("warning", "還沒有設定 API 金鑰，這張沒有做 AI 整理。請先到「🧠 AI 整理」頁貼上金鑰。")
        else:
            try:
                create_draft([path])
                s.notice = ("success", f"已保留並完成 AI 整理：{path.name}。到「🧠 AI 整理」頁確認後，才會存進筆記。")
            except Exception as e:  # 失敗也不能影響整理流程
                s.notice = ("warning", f"已保留，但 AI 整理失敗：{ai_helper.explain_error(e)}")


def undo() -> None:
    s = st.session_state
    s.notice = None
    if not s.history:
        return
    path, action, dest, _, key = s.history[-1]
    if action == "delete":
        try:
            move_file(dest, path)
        except OSError:
            s.notice = ("warning", busy_message(Path(dest).name))
            return
    else:
        notes_store.unmark_reviewed(s.folder, key)
    s.history.pop()
    s.pos -= 1


def pause_cleaning() -> None:
    st.session_state.paused = True


def resume_cleaning() -> None:
    st.session_state.paused = False


def restart_review() -> None:
    """重新從頭看：忘記「看過並保留」的記錄，所有照片都重新排進來。"""
    s = st.session_state
    notes_store.clear_reviewed(s.folder)
    init_state(Path(s.folder), include_reviewed=True)


def restore_session_deletes() -> None:
    """把「這次清理」刪掉的照片全部放回原位，然後重新載入。"""
    s = st.session_state
    failed = 0
    for path, action, dest, _, _ in s.history:
        if action == "delete" and Path(dest).exists() and not Path(path).exists():
            try:
                move_file(dest, path)
            except OSError:
                failed += 1
    init_state(Path(s.folder))
    if failed:
        s.notice = ("warning", f"有 {failed} 張照片現在被別的程式使用中，沒有放回去（它們還在垃圾桶裡）。關掉那個程式後，到「🗑️ 垃圾桶」再放回去就可以了。")


def trash_files(folder: Path) -> list[Path]:
    """垃圾桶（資料夾裡的「_待刪除」）裡的照片，最新的在前面。"""
    trash = folder / TRASH_NAME
    if not trash.is_dir():
        return []
    files = [f for f in trash.iterdir() if f.is_file() and f.suffix.lower() in EXTENSIONS]
    return sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)


# ---------- 鍵盤快捷鍵 ----------
KEYBOARD_JS = """
<script>
(function () {
  // 找出「整個頁面」所在的 window：放在 iframe 裡執行時用 parent，直接放在頁面裡執行時就是自己
  let pageWin = window;
  try {
    if (window.parent && window.parent !== window) { void window.parent.document; pageWin = window.parent; }
  } catch (err) { pageWin = window; }
  const doc = pageWin.document;

  // 只綁定一次，避免每次重新整理畫面都重複綁定
  if (pageWin.__lazyAlbumKeysBound) return;
  pageWin.__lazyAlbumKeysBound = true;

  doc.addEventListener("keydown", function (e) {
    const t = e.target;
    const tag = (t.tagName || "").toLowerCase();
    const typing = tag === "input" || tag === "textarea" || t.isContentEditable;

    // 在輸入框按 Enter（例如剛改完資料夾路徑）：讓游標離開輸入框，方向鍵才不會被輸入框吃掉
    if (tag === "input" && e.key === "Enter") { setTimeout(function () { t.blur(); }, 80); return; }
    if (typing) return;                                     // 在輸入框打字時，方向鍵留給輸入框用

    if (e.repeat) return;                                   // 按住不放不連續觸發
    if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return;

    let marker = null;
    if (e.key === "ArrowLeft") marker = "👈";               // 左鍵 = 刪除
    if (e.key === "ArrowRight") marker = "👉";              // 右鍵 = 保留
    if (!marker) return;

    const btn = Array.from(doc.querySelectorAll("button"))
      .find(b => ((b.innerText || b.textContent || "").includes(marker)) && !b.disabled);
    if (btn) {
      e.preventDefault();
      btn.click();
    }
  });
})();
</script>
"""


def enable_keyboard_shortcuts() -> None:
    """在頁面裡放一小段 JavaScript，讓左右方向鍵等於按下「刪除 / 保留」。

    不同版本的 Streamlit 放 JavaScript 的方式不一樣，這裡依序嘗試：
    1. st.html(unsafe_allow_javascript=True)：直接在頁面裡執行（較新的版本）
    2. st.iframe：嵌在一個 1 像素高的框裡
    3. components.html：舊版本
    """
    if "unsafe_allow_javascript" in inspect.signature(st.html).parameters:
        st.html(KEYBOARD_JS, unsafe_allow_javascript=True)
    elif hasattr(st, "iframe"):
        st.iframe(KEYBOARD_JS, height=1)
    else:
        import streamlit.components.v1 as components

        components.html(KEYBOARD_JS, height=0)


# ---------- 頁面 1：滑動清理 ----------
def cleanup_summary(done: bool) -> None:
    """清理告一段落（全部看完，或按了「今天先到這裡」）的摘要。永久刪除統一到「垃圾桶」頁處理。"""
    s = st.session_state
    kept = sum(1 for h in s.history if h[1] == "keep")
    deleted = sum(1 for h in s.history if h[1] == "delete")
    trash = trash_files(Path(s.folder))
    trash_mb = sum(f.stat().st_size for f in trash) / 1024 / 1024
    remaining = max(len(s.queue) - s.pos, 0)

    if done:
        st.success("🎉 全部整理完了！")
    else:
        st.info("⏸ 今天先清到這裡。你保留過的照片已經記下來，下次會從沒看過的接著清。")
    c1, c2, c3 = st.columns(3)
    c1.metric("這次保留", f"{kept} 張")
    c2.metric("這次刪掉", f"{deleted} 張")
    c3.metric("垃圾桶裡共有", f"{len(trash)} 張")
    st.caption(("" if done else f"還有 {remaining} 張沒看過。") + f"垃圾桶約佔 {trash_mb:.1f} MB。")

    b1, b2, b3 = st.columns(3)
    b1.button(
        f"🗑️ 去垃圾桶看看（{len(trash)} 張）",
        on_click=go_to,
        args=(TRASH,),
        type="primary" if trash else "secondary",
        disabled=not trash,
        width="stretch",
    )
    if not done:
        b2.button("▶️ 繼續清理", on_click=resume_cleaning, width="stretch")
    b3.button("↩️ 把這次刪的全部放回去", on_click=restore_session_deletes, disabled=not deleted, width="stretch")
    st.caption("垃圾桶裡的照片還沒有真的刪除，可以放回去；確定不要了，再到垃圾桶永久刪除。")
    st.button("↩️ 復原上一步", on_click=undo, disabled=not s.history)
    if s.skipped or kept:
        st.button("🔁 重新從頭看全部照片（包含保留過的）", on_click=restart_review)


def page_cleaner(folder: Path) -> None:
    st.title("🧹 滑動清理")
    st.caption("一張一張決定：這張還要留嗎？")
    heic_notice()

    s = st.session_state
    total = len(s.queue)
    if total == 0:
        if s.get("skipped"):
            st.success(f"這個資料夾裡的 {s.skipped} 張照片，你都已經看過並保留了 🎉")
            st.button("🔁 重新從頭看全部", on_click=restart_review)
        else:
            st.info("這個資料夾裡沒有可以整理的圖片。")
        return

    st.progress(min(s.pos / total, 1.0), text=f"進度 {min(s.pos, total)} / {total}")
    if s.get("skipped"):
        c_info, c_btn = st.columns([3, 2])
        c_info.caption(f"✅ 你之前保留過的 {s.skipped} 張，已經先略過。")
        c_btn.button("🔁 重新從頭看全部", on_click=restart_review, key="restart_top", width="stretch")

    if s.notice:
        getattr(st, s.notice[0])(s.notice[1])

    if s.pos >= total:
        cleanup_summary(done=True)
    elif s.paused:
        cleanup_summary(done=False)
    else:
        path: Path = s.queue[s.pos]

        # 按鈕放在圖片上方：圖片再大，也不需要捲動就能按到
        enable_keyboard_shortcuts()
        col_del, col_keep = st.columns(2)
        col_del.button("👈 刪除", on_click=act, args=("delete",), width="stretch")
        col_keep.button("保留 👉", on_click=act, args=("keep",), type="primary", width="stretch")
        st.caption("💡 也可以用鍵盤：← 刪除　→ 保留（點一下頁面空白處後再按）")
        col_undo, col_pause = st.columns(2)
        col_undo.button("↩️ 復原上一步", on_click=undo, disabled=not s.history, width="stretch")
        col_pause.button("⏸ 今天先到這裡", on_click=pause_cleaning, width="stretch")
        s["auto_ai"] = bool(s.get("auto_ai_on", False))  # 勾選狀態以 auto_ai_on 為準，換頁回來才不會被重設
        st.checkbox("按「保留」時，順便交給 AI 整理成筆記", key="auto_ai", on_change=save_auto_ai)
        if s.auto_ai and not current_api_key():
            st.caption("⚠️ 還沒有 API 金鑰，請先到「🧠 AI 整理」頁貼上金鑰。")

        try:
            st.image(photo_cache.display_bytes(path), width="stretch")  # 縮好的圖，比原圖快很多
        except Exception as e:  # 壞掉的圖片不要讓整個程式當掉
            st.warning(f"這張圖片讀不出來：{path.name}（{e}）")
        taken = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        st.caption(f"{path.name}　·　{taken}")
        photo_cache.prefetch(s.queue[s.pos + 1 : s.pos + 3])  # 背景先準備接下來兩張，按下去就不用等


# ---------- 頁面 2：AI 整理 ----------
PAGE_SIZE = 12  # 每頁顯示幾張縮圖（4 欄 x 3 列）


def fid(path: Path) -> str:
    """檔案編號（算過的會記住，幾百張照片只有第一次要等）。"""
    return notes_store.cached_file_id(path)


@st.cache_data(show_spinner=False)
def thumbnail_bytes(path_str: str, mtime: float) -> bytes:
    """產生縮圖（小圖載入快，也不會把整頁拖慢）。"""
    with Image.open(path_str) as opened:  # 用 with 確實關檔，Windows 上才不會因為檔案被佔用而搬不動
        opened.draft("RGB", (480, 480))  # JPEG 縮小解碼，大張的照片也很快
        img = photo_cache.flatten(ImageOps.exif_transpose(opened))
    img.thumbnail((240, 480))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=80)
    return buffer.getvalue()


def toggle_selected(path_str: str, key: str) -> None:
    selected = st.session_state.ai_selected
    if st.session_state[key]:
        selected.add(path_str)
    else:
        selected.discard(path_str)


def select_paths(paths: list[str]) -> None:
    st.session_state.ai_selected.update(paths)


def clear_selection() -> None:
    st.session_state.ai_selected.clear()


def go_page(n: int) -> None:
    st.session_state.ai_page = n


def clear_errors() -> None:
    st.session_state.ai_errors = None


def short_name(name: str, limit: int = 16) -> str:
    return name if len(name) <= limit else name[: limit - 1] + "…"


def run_batch(selected: list[Path], merge: bool) -> None:
    """執行整理。merge=True：全部合併成一則；merge=False：每張各自整理。結果先存成「等你確認」的草稿。"""
    s = st.session_state
    s.ai_last = None
    bar = st.progress(0.0, text="準備中…")
    failed = []
    if merge:
        group = sorted(selected, key=lambda p: p.stat().st_mtime)  # 依拍攝（修改）時間，由舊到新
        label = f"合併 {len(group)} 張（{short_name(group[0].name, 12)} 等）"
        bar.progress(0.3, text=f"正在合併分析 {len(group)} 張截圖…")
        try:
            create_draft(group)
            for path in group:
                s.ai_selected.discard(str(path))
        except Exception as e:  # 失敗的保持勾選，方便重試
            failed.append((label, ai_helper.explain_error(e)))
    else:
        for i, path in enumerate(selected, 1):
            bar.progress((i - 1) / len(selected), text=f"正在分析 {path.name}（{i}/{len(selected)}）")
            try:
                create_draft([path])
                s.ai_selected.discard(str(path))
            except Exception as e:
                failed.append((path.name, ai_helper.explain_error(e)))
                if ai_helper.is_fatal(e):  # 金鑰或額度有問題，繼續跑也只會一直失敗
                    break
    s.ai_confirm = False
    s.ai_errors = failed or None
    st.rerun()


def cancel_confirm() -> None:
    st.session_state.ai_confirm = False


def api_key_section() -> bool:
    """AI 整理才需要金鑰：沒有的話就在這一頁請使用者貼上。回傳是否已經有可用的金鑰。"""
    s = st.session_state
    if current_api_key():
        with st.expander("🔑 金鑰與模型設定（✅ 已設定）"):
            s["api_key_widget"] = s.get("api_key", "")
            st.text_input(
                "更換 API 金鑰",
                type="password",
                key="api_key_widget",
                on_change=save_api_key,
                help="只存在這次執行的記憶體裡，關掉程式就消失。",
            )
            s["model_name_widget"] = s.get("model_name_val") or ai_helper.DEFAULT_MODEL
            st.text_input("模型名稱", key="model_name_widget", on_change=save_model_name)
        return True

    with st.container(border=True):
        st.markdown("#### 🔑 第一步：貼上你的 API 金鑰")
        st.markdown(
            "AI 整理要請 Claude 幫忙看圖，需要一把 API 金鑰（可以想成這個功能的「會員卡」）。\n\n"
            "- 到 platform.claude.com 的 API keys 頁面建立，複製後貼在下面，按 Enter\n"
            "- 金鑰只存在這次執行的記憶體裡，關掉程式就消失，不會寫進任何檔案"
        )
        s["api_key_widget"] = s.get("api_key", "")
        st.text_input(
            "API 金鑰",
            type="password",
            key="api_key_widget",
            on_change=save_api_key,
            placeholder="貼上金鑰後按 Enter",
        )
        st.caption("也可以改用專案資料夾裡的 .env 檔（見 README）。沒有金鑰的話，「滑動清理」和「我的筆記」（示範資料）照常能用。")
    return False


def last_action_banner() -> None:
    """剛剛「存起來」之後的提示，並提供復原。"""
    last = st.session_state.get("ai_last")
    if not last:
        return
    with st.container(border=True):
        title = last.get("title", "")
        if last["moved"]:
            st.success(
                f"✅ 已存到「我的筆記」：{title}\n\n"
                f"原圖 {len(last['moved'])} 張已移到「🗑️ 垃圾桶」，約可釋放 {fmt_size(last['size'])}。"
                "到「🗑️ 垃圾桶」可以放回去，或確認後永久刪除（那時空間才會真的釋放）。"
            )
        elif last["wanted_delete"]:
            st.success(f"✅ 已存到「我的筆記」：{title}\n\n（原圖已經不在資料夾裡，所以沒有可刪的檔案。）")
        else:
            st.success(f"✅ 已存到「我的筆記」：{title}\n\n原圖保留在資料夾裡，沒有動。")
        c1, c2 = st.columns(2)
        c1.button("↩️ 復原（原圖放回去，退回「等你確認」）", on_click=undo_ai_action, width="stretch")
        c2.button("🔎 去看我的筆記", on_click=go_to, args=(NOTES,), width="stretch")


def review_panel() -> None:
    """AI 整理好、但還沒存進筆記的內容：先給使用者看，再決定要存、要刪原圖、要重來，還是放棄。"""
    s = st.session_state
    drafts = notes_store.load_drafts()
    if not drafts:
        return
    st.markdown(f"### 📝 等你確認（{len(drafts)} 則）")
    st.caption("AI 整理好了。你確認之前，不會存進「我的筆記」，也不會動到你的照片。")
    can_ai = bool(current_api_key())
    items = sorted(drafts.items(), key=lambda kv: kv[1].get("analyzed_at", ""))
    for draft_id, draft in items:
        paths = [Path(x) for x in draft.get("paths") or [draft.get("path", "")]]
        existing = [p for p in paths if p.exists()]
        total_size = sum(p.stat().st_size for p in existing)
        with st.container(border=True):
            left, right = st.columns([1, 3])
            if existing:
                try:
                    left.image(thumbnail_bytes(str(existing[0]), existing[0].stat().st_mtime), width="stretch")
                except Exception:
                    left.caption("（無法預覽）")
            else:
                left.caption("（原圖已不在資料夾）")
            with right:
                show_note(draft)
                level = draft.get("level", "標準")
                extra = draft.get("extra", "")
                st.caption(f"詳細程度：{level}" + (f"　·　你的補充要求：{extra}" if extra else ""))

            if existing:
                st.caption(f"原圖 {len(existing)} 張，約 {fmt_size(total_size)}。選「刪除原圖」會移到「🗑️ 垃圾桶」，不會直接消失。")
            b1, b2, b3 = st.columns(3)
            b1.button(
                "✅ 存起來，並刪除原圖",
                key=f"acc_del_{draft_id}",
                on_click=accept_draft,
                args=(draft_id, True),
                type="primary",
                disabled=not existing,
                width="stretch",
            )
            b2.button(
                "💾 只存筆記，保留原圖",
                key=f"acc_keep_{draft_id}",
                on_click=accept_draft,
                args=(draft_id, False),
                width="stretch",
            )
            b3.button("🗑️ 放棄這則", key=f"drop_{draft_id}", on_click=discard_draft, args=(draft_id,), width="stretch")

            rev = draft.get("rev", 0)
            with st.expander("✏️ 自己修改內容（標題、重點、關鍵字…）"):
                st.caption("AI 寫錯字、漏了一點，或想自己調整，直接改。改完要按「儲存修改」才會生效。")
                with st.form(key=f"edit_{draft_id}_{rev}"):
                    e_title = st.text_input("標題", value=draft.get("title", ""))
                    cats = list(ai_helper.CATEGORIES)
                    current_cat = draft.get("category", "其他")
                    if current_cat not in cats:
                        cats.append(current_cat)
                    e_cat = st.selectbox("分類", cats, index=cats.index(current_cat))
                    e_summary = st.text_area("重點", value=draft.get("summary", ""), height=220)
                    e_keywords = st.text_input("關鍵字（用逗號或頓號分開）", value="、".join(draft.get("keywords", [])))
                    e_todo = st.text_input("待辦（沒有就留空）", value=draft.get("todo", ""))
                    if st.form_submit_button("💾 儲存修改"):
                        save_draft_edits(draft_id, e_title, e_cat, e_summary, e_keywords, e_todo)
                        st.rerun()

            with st.expander("🔄 不滿意？請 AI 重新整理"):
                st.caption("太簡單、漏掉重點？選「詳細完整」，AI 會盡量把圖片裡的資訊都留下來。也可以直接告訴 AI 你要什麼。")
                if draft.get("edited"):
                    st.caption("⚠️ 你手動修改過這則的內容，重新整理會把它換成 AI 新整理的版本。")
                st.radio(
                    "詳細程度",
                    ai_helper.LEVELS,
                    index=ai_helper.LEVELS.index("詳細完整"),
                    horizontal=True,
                    key=f"lvl_{draft_id}",
                )
                st.text_area(
                    "補充要求（選填）",
                    key=f"extra_{draft_id}",
                    max_chars=ai_helper.MAX_EXTRA_CHARS,
                    height=90,
                    placeholder="例如：公式和數字都要保留、每個步驟都要列出來、多注意日期和地點",
                )
                if not can_ai:
                    st.caption("⚠️ 重新整理需要 API 金鑰，請在下方貼上金鑰。")
                if st.button(
                    "🔄 重新整理這則",
                    key=f"redo_{draft_id}",
                    disabled=(not can_ai) or (not existing),
                    width="stretch",
                ):
                    with st.spinner("AI 重新整理中…"):
                        try:
                            redo_draft(draft_id, s[f"lvl_{draft_id}"], s.get(f"extra_{draft_id}", ""))
                        except Exception as e:
                            s.ai_error = f"重新整理失敗，原本的內容沒有改變：{ai_helper.explain_error(e)}"
                    st.rerun()
    st.markdown("---")


def page_analyze(folder: Path) -> None:
    st.title("🧠 AI 幫你整理資訊")
    st.caption("勾選你想整理的截圖，再按「開始 AI 整理」。整理好的內容會先讓你看過，確認了才存進筆記。")
    privacy_notice()
    heic_notice()

    s = st.session_state
    s.setdefault("ai_selected", set())
    s.setdefault("ai_page", 0)
    s.setdefault("ai_errors", None)
    s.setdefault("ai_last", None)
    s.setdefault("ai_confirm", False)

    if s.get("ai_error"):  # 一次性的錯誤訊息（顯示過就清掉）
        st.error(s.ai_error)
        s.ai_error = None

    last_action_banner()
    review_panel()  # 等你確認的整理結果（就算沒有金鑰，也可以先確認、存起來）

    # 整理失敗的原因（例如金鑰錯誤、額度不足）
    if s.ai_errors:
        with st.container(border=True):
            for name, message in s.ai_errors:
                st.error(f"{name}：{message}")
            st.button("關閉", on_click=clear_errors)

    # 先處理金鑰：沒有金鑰就直接請使用者貼上，不要讓人先乾等耗時的掃描
    if not api_key_section():
        return

    usage_caption()
    images = list_images(folder)
    notes = notes_store.load_notes()
    claimed = notes_store.analyzed_ids(notes) | notes_store.analyzed_ids(notes_store.load_drafts())  # 已存筆記 + 等你確認的
    with st.spinner("正在辨識哪些圖片整理過了…（第一次比較久，之後會記住）"):
        pending = [p for p in images if fid(p) not in claimed]
        notes_store.flush_id_cache()
    st.write(f"資料夾裡有 **{len(images)}** 張圖片，其中 **{len(pending)}** 張還沒整理。")
    if not pending:
        st.success("沒有還沒整理的圖片了！到「🔎 我的筆記」看看吧。")
        return

    # 已經不存在或已整理過的圖片，從勾選清單移除
    pending_paths = [str(p) for p in pending]
    s.ai_selected = s.ai_selected & set(pending_paths)

    # ----- 分頁 -----
    pages = max(1, -(-len(pending) // PAGE_SIZE))
    s.ai_page = max(0, min(s.ai_page, pages - 1))
    page_items = pending[s.ai_page * PAGE_SIZE : (s.ai_page + 1) * PAGE_SIZE]

    b1, b2, b3 = st.columns(3)
    b1.button("全選本頁", on_click=select_paths, args=([str(p) for p in page_items],), width="stretch")
    b2.button(f"全選全部（{len(pending)} 張）", on_click=select_paths, args=(pending_paths,), width="stretch")
    b3.button("清除勾選", on_click=clear_selection, width="stretch")

    # ----- 縮圖格子 -----
    cols = st.columns(4)
    for i, path in enumerate(page_items):
        with cols[i % 4]:
            try:
                st.image(thumbnail_bytes(str(path), path.stat().st_mtime), width="stretch")
            except Exception:
                st.caption("（無法預覽）")
            key = f"sel_{fid(path)}"
            s[key] = str(path) in s.ai_selected  # 勾選狀態以 ai_selected 為準，換頁後才不會弄丟
            st.checkbox(short_name(path.name), key=key, on_change=toggle_selected, args=(str(path), key))

    if pages > 1:
        p1, p2, p3 = st.columns([1, 2, 1])
        p1.button("← 上一頁", on_click=go_page, args=(s.ai_page - 1,), disabled=s.ai_page == 0, width="stretch")
        p2.markdown(f"<div style='text-align:center'>第 {s.ai_page + 1} / {pages} 頁</div>", unsafe_allow_html=True)
        p3.button("下一頁 →", on_click=go_page, args=(s.ai_page + 1,), disabled=s.ai_page >= pages - 1, width="stretch")

    # ----- 開始整理 -----
    selected = [p for p in pending if str(p) in s.ai_selected]
    st.markdown(f"已勾選 **{len(selected)}** 張（跨頁的勾選都會保留）")
    if len(selected) > 20:
        st.caption("一次選很多張會花比較久，也會用掉比較多額度，建議分批整理。")
    if len(selected) < 2:
        s.ai_confirm = False  # 少於 2 張不需要詢問，勾選變動時也順便收起確認框

    if st.button(f"開始 AI 整理（{len(selected)} 張）", type="primary", disabled=not selected):
        if len(selected) >= 2:
            s.ai_confirm = True  # 2 張以上：先確認要不要合併，不直接送出
        else:
            run_batch(selected, merge=False)

    # ----- 確認：要不要合併 -----
    if s.ai_confirm and len(selected) >= 2:
        ordered = sorted(selected, key=lambda p: p.stat().st_mtime)
        with st.container(border=True):
            st.markdown(f"#### 你選了 {len(selected)} 張截圖，要怎麼整理？")
            st.caption(
                "如果這些截圖是**同一份內容**（例如一張截不完、分成好幾張），建議合併成一則筆記；"
                "如果是各自獨立的內容，就選各自整理。合併時會依拍攝時間由舊到新排列："
            )
            for start in range(0, len(ordered), 5):
                row = st.columns(5)
                for col, (n, path) in zip(row, enumerate(ordered[start : start + 5], start + 1)):
                    with col:
                        try:
                            st.image(thumbnail_bytes(str(path), path.stat().st_mtime), width="stretch")
                        except Exception:
                            pass
                        st.caption(f"第 {n} 張")
            too_many = len(ordered) > MAX_MERGE
            if too_many:
                st.warning(f"一次最多合併 {MAX_MERGE} 張，請減少勾選的張數，或選擇各自整理。")
            c1, c2, c3 = st.columns(3)
            merge_clicked = c1.button("🔗 合併成一則", type="primary", disabled=too_many, width="stretch")
            separate_clicked = c2.button("📄 各自整理", width="stretch")
            c3.button("取消", on_click=cancel_confirm, width="stretch")
            if merge_clicked:
                run_batch(selected, merge=True)
            elif separate_clicked:
                run_batch(selected, merge=False)


# ---------- 頁面：垃圾桶 ----------
TRASH_PAGE_SIZE = 12


def trash_key(path: Path) -> str:
    return "tsel_" + hashlib.md5(str(path).encode("utf-8")).hexdigest()[:12]


def trash_toggle(path_str: str, key: str) -> None:
    selected = st.session_state.trash_selected
    if st.session_state[key]:
        selected.add(path_str)
    else:
        selected.discard(path_str)


def trash_select(paths: list[str]) -> None:
    st.session_state.trash_selected.update(paths)


def trash_clear() -> None:
    st.session_state.trash_selected.clear()
    st.session_state.trash_confirm = False


def trash_goto(n: int) -> None:
    st.session_state.trash_page = n


def trash_ask_delete() -> None:
    st.session_state.trash_confirm = True


def trash_cancel() -> None:
    st.session_state.trash_confirm = False


def trash_restore(folder_str: str) -> None:
    """把勾選的照片放回資料夾；有 AI 筆記的，筆記裡的照片路徑也一起更新。"""
    s = st.session_state
    folder = Path(folder_str)
    mapping = {}
    failed = 0
    for raw in sorted(s.trash_selected):
        path = Path(raw)
        if not path.exists():
            continue
        dest = unique_path(folder / path.name)
        try:
            move_file(path, dest)
        except OSError:
            failed += 1
            continue
        mapping[str(path)] = str(dest)
    notes_store.update_note_paths(mapping, TRASH_NAME)
    init_state(folder)  # 重新載入，放回來的照片會出現在滑動清理裡（這會重設頁面狀態，所以訊息要放在後面設定）
    if failed:
        s.trash_notice = ("warning", f"放回了 {len(mapping)} 張；有 {failed} 張現在被別的程式使用中，沒有動到，關掉那個程式後再試一次。")
    else:
        s.trash_notice = ("success", f"已把 {len(mapping)} 張照片放回資料夾。")


def trash_delete_forever() -> None:
    s = st.session_state
    count, size, failed = 0, 0, 0
    for raw in sorted(s.trash_selected):
        path = Path(raw)
        try:
            file_size = path.stat().st_size
            path.unlink()
            size += file_size
            count += 1
        except OSError:
            failed += 1
    trash = Path(s.folder) / TRASH_NAME
    if trash.is_dir() and not any(trash.iterdir()):
        trash.rmdir()  # 垃圾桶空了，就把空資料夾也收掉
    s.trash_selected = set()
    s.trash_confirm = False
    if failed:
        s.trash_notice = ("warning", f"已永久刪除 {count} 張；有 {failed} 張現在被別的程式使用中，沒有刪成，關掉那個程式後再試一次。")
    else:
        s.trash_notice = ("success", f"已永久刪除 {count} 張照片，釋放約 {fmt_size(size)}。")


def page_trash(folder: Path) -> None:
    st.title("🗑️ 垃圾桶")
    st.caption("你刪掉的照片先放在這裡，還沒有真的刪除。勾選照片，決定要放回去，還是永久刪除。")

    s = st.session_state
    s.setdefault("trash_selected", set())
    s.setdefault("trash_page", 0)
    s.setdefault("trash_confirm", False)
    if s.get("trash_notice"):  # 一次性的結果訊息
        getattr(st, s.trash_notice[0])(s.trash_notice[1])
        s.trash_notice = None

    files = trash_files(folder)
    if not files:
        st.info("垃圾桶是空的。")
        return

    total_mb = sum(f.stat().st_size for f in files) / 1024 / 1024
    st.write(f"垃圾桶裡有 **{len(files)}** 張照片，約 {total_mb:.1f} MB。永久刪除之後，空間才會真的釋放。")

    # 哪些照片「已經有 AI 筆記」（內容已經存成文字，通常可以放心刪）
    noted = {
        path
        for note in notes_store.load_notes().values()
        if note.get("trashed")
        for path in (note.get("paths") or [])
    }

    all_paths = [str(f) for f in files]
    s.trash_selected = s.trash_selected & set(all_paths)  # 已經不在垃圾桶的，從勾選清單拿掉

    pages = max(1, -(-len(files) // TRASH_PAGE_SIZE))
    s.trash_page = max(0, min(s.trash_page, pages - 1))
    page_items = files[s.trash_page * TRASH_PAGE_SIZE : (s.trash_page + 1) * TRASH_PAGE_SIZE]

    b1, b2, b3 = st.columns(3)
    b1.button("全選本頁", on_click=trash_select, args=([str(f) for f in page_items],), width="stretch")
    b2.button(f"全選全部（{len(files)} 張）", on_click=trash_select, args=(all_paths,), width="stretch")
    b3.button("清除勾選", on_click=trash_clear, width="stretch")

    selected = [f for f in files if str(f) in s.trash_selected]
    sel_mb = sum(f.stat().st_size for f in selected) / 1024 / 1024
    st.markdown(f"已勾選 **{len(selected)}** 張（約 {sel_mb:.1f} MB，跨頁的勾選都會保留）")

    a1, a2 = st.columns(2)
    a1.button(
        f"↩️ 放回資料夾（{len(selected)} 張）",
        on_click=trash_restore,
        args=(str(folder),),
        type="primary",
        disabled=not selected,
        width="stretch",
    )
    a2.button(
        f"🗑️ 永久刪除（{len(selected)} 張）",
        on_click=trash_ask_delete,
        disabled=not selected,
        width="stretch",
    )

    if s.trash_confirm and selected:
        with st.container(border=True):
            st.warning(
                f"確定要永久刪除這 {len(selected)} 張照片嗎？刪掉就**無法復原**。"
                "有標示「📝 已有筆記」的，筆記內容會保留，但原本的照片就沒有了。"
            )
            c1, c2 = st.columns(2)
            c1.button("是，永久刪除", on_click=trash_delete_forever, type="primary", width="stretch")
            c2.button("取消", on_click=trash_cancel, width="stretch")

    cols = st.columns(4)
    for i, path in enumerate(page_items):
        with cols[i % 4]:
            try:
                st.image(thumbnail_bytes(str(path), path.stat().st_mtime), width="stretch")
            except Exception:
                st.caption("（無法預覽）")
            key = trash_key(path)
            s[key] = str(path) in s.trash_selected  # 勾選狀態以 trash_selected 為準，換頁後才不會弄丟
            st.checkbox(short_name(path.name), key=key, on_change=trash_toggle, args=(str(path), key))
            st.caption(f"{path.stat().st_size / 1024 / 1024:.1f} MB" + ("　·　📝 已有筆記" if str(path) in noted else ""))

    if pages > 1:
        p1, p2, p3 = st.columns([1, 2, 1])
        p1.button("← 上一頁", on_click=trash_goto, args=(s.trash_page - 1,), disabled=s.trash_page == 0, width="stretch", key="trash_prev")
        p2.markdown(f"<div style='text-align:center'>第 {s.trash_page + 1} / {pages} 頁</div>", unsafe_allow_html=True)
        p3.button("下一頁 →", on_click=trash_goto, args=(s.trash_page + 1,), disabled=s.trash_page >= pages - 1, width="stretch", key="trash_next")


# ---------- 頁面 3：我的筆記 ----------
def resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else APP_DIR / p


def page_notes() -> None:
    st.title("🔎 我的筆記")
    notes = notes_store.load_notes()
    is_demo = not notes
    if is_demo:
        notes = notes_store.load_demo_notes()
        st.info("目前還沒有你自己的筆記，以下是**示範資料**（預先寫好的範例，不是 AI 即時產生的）。")
    if not notes:
        st.write("還沒有任何筆記。")
        return

    c1, c2 = st.columns([2, 1])
    query = c1.text_input("搜尋（標題、重點、關鍵字都找得到）", placeholder="例如：拉麵、期中考")
    categories = ["全部"] + sorted({n.get("category", "其他") for n in notes.values()})
    chosen = c2.selectbox("分類", categories)

    def matches(note: dict) -> bool:
        if chosen != "全部" and note.get("category") != chosen:
            return False
        haystack = " ".join(
            [note.get("title", ""), note.get("summary", ""), note.get("todo", ""),
             note.get("category", ""), " ".join(note.get("keywords", []))]
        ).lower()
        return query.strip().lower() in haystack

    shown = [(nid, n) for nid, n in notes.items() if matches(n)]
    shown.sort(key=lambda item: item[1].get("analyzed_at", ""), reverse=True)
    st.caption(f"共 {len(notes)} 則，符合條件 {len(shown)} 則")

    if not is_demo:
        st.download_button(
            "⬇️ 下載全部筆記（CSV）",
            data=notes_store.notes_to_csv(notes).encode("utf-8-sig"),
            file_name="screenshot_notes.csv",
            mime="text/csv",
        )

    for nid, note in shown:
        with st.container(border=True):
            left, right = st.columns([1, 3])
            paths = note.get("paths") or [note.get("path", "")]
            image_path = resolve_path(paths[0]) if paths and paths[0] else None
            if image_path and image_path.exists():
                left.image(str(image_path), width=120)
            else:
                left.caption("（原圖已不在資料夾）")
            if note.get("merged"):
                left.caption(f"🔗 合併 {len(paths)} 張")
            with right:
                show_note(note)
                if not is_demo:
                    if note.get("trashed"):
                        st.caption("🗑️ 原圖在「🗑️ 垃圾桶」裡（永久刪除之前都找得回來）")
                    st.button("刪除這則筆記", key=f"del_{nid}", on_click=notes_store.delete_note, args=(nid,))
                    st.caption("只會刪除這則筆記，照片本身不受影響。")


# ---------- 側邊欄 + 主流程 ----------
with st.sidebar:
    st.markdown("## 📱 懶人相簿整理器")
    st.caption("滑一滑清照片，AI 幫你留重點")
    page = st.radio("功能", PAGES, key="page", label_visibility="collapsed")
    st.markdown("---")
    st.subheader("圖片資料夾")
    folder_text = st.text_input("資料夾路徑", value=str(DEFAULT_FOLDER), label_visibility="collapsed")
    if st.button("🔄 重新載入資料夾"):
        init_state(Path(clean_path_text(folder_text)).expanduser())
    st.caption(
        "把想整理的照片或截圖，傳到電腦的一個資料夾，再把這個資料夾的路徑貼在上面"
        "（怎麼複製路徑，請看「新手使用手冊」）。預設資料夾裡有幾張範例圖可以先試玩。"
    )

    st.caption("🔑 API 金鑰不用事先設定，第一次用到「AI 整理」時再貼上就好。")
    st.caption(f"Streamlit {st.__version__}")

folder = Path(clean_path_text(folder_text)).expanduser()
problem = folder_problem(folder) or folder_problem(safe_resolve(folder))  # 擋掉「照片」資料庫、系統資料夾等危險位置
if problem:
    st.sidebar.error(problem)
elif "folder" not in st.session_state or st.session_state.folder != str(folder):
    init_state(folder)

theme.inject_theme("home" if page == HOME else "dots")

if page != HOME:
    top_nav(page)  # 頂端書籤列：隨時看得到自己在哪、可以一鍵換頁

if page == HOME:
    page_home(0 if problem else len(list_images(folder)), len(notes_store.load_notes()))
elif page == MANUAL:
    page_manual()
elif page == NOTES:
    page_notes()
elif problem:
    st.error(problem)  # 會動到照片的頁面，一律不處理危險的資料夾
elif not folder.is_dir():
    st.error(f"找不到這個資料夾：{folder}")
elif page == CLEAN:
    page_cleaner(folder)
elif page == TRASH:
    page_trash(folder)
else:
    page_analyze(folder)
