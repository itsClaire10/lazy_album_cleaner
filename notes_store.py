"""筆記的儲存與讀取：AI 整理好的結果存成 data/notes.json。

為什麼用 JSON 檔而不是資料庫？
這個專案資料量很小，一個純文字檔就夠用，而且老師打開就看得懂、不用另外安裝東西。
"""

import csv
import hashlib
import io
import json
import os
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
NOTES_FILE = DATA_DIR / "notes.json"
DEMO_FILE = DATA_DIR / "demo_notes.json"
DRAFTS_FILE = DATA_DIR / "drafts.json"  # AI 整理好、但使用者還沒確認的內容
REVIEWED_FILE = DATA_DIR / "reviewed.json"  # 滑動清理：每個資料夾裡「已經看過並保留」的照片


def file_id(path: Path) -> str:
    """用檔案內容算出一組固定的編號。同一張圖就算改名、搬家，編號也一樣，可以避免重複分析。"""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def merged_id(member_ids: list[str]) -> str:
    """合併筆記的編號：由所有成員圖片的編號（依順序）算出來，同一組圖片會得到同一個編號。"""
    return "m_" + hashlib.sha1("|".join(member_ids).encode("utf-8")).hexdigest()[:16]


def analyzed_ids(notes: dict) -> set:
    """所有「已經整理過」的圖片編號，包含被合併進某一則筆記的成員。"""
    ids = set(notes.keys())
    for note in notes.values():
        ids.update(note.get("members", []))
    return ids


def find_note_for(notes: dict, image_id: str):
    """找出某張圖片屬於哪一則筆記（單張或合併都找得到），沒有就回傳 None。"""
    if image_id in notes:
        return image_id, notes[image_id]
    for key, note in notes.items():
        if image_id in note.get("members", []):
            return key, note
    return None


ID_CACHE_FILE = DATA_DIR / "id_cache.json"
_id_cache = None
_id_cache_dirty = False


def cached_file_id(path: Path) -> str:
    """跟 file_id 一樣，但算過的會記在 data/id_cache.json。

    算編號要把整個檔案讀一遍，幾百張手機原圖會很慢；有了快取，只有第一次要等。
    （檔案的路徑、大小、修改時間都沒變，就視為同一個檔案。）
    """
    global _id_cache, _id_cache_dirty
    if _id_cache is None:
        _id_cache = _read(ID_CACHE_FILE)
    stat = path.stat()
    key = f"{path}|{stat.st_size}|{int(stat.st_mtime)}"
    value = _id_cache.get(key)
    if not value:
        value = file_id(path)
        _id_cache[key] = value
        _id_cache_dirty = True
    return value


def flush_id_cache() -> None:
    """把新算出來的編號一次寫進檔案（不要每算一張就寫一次）。"""
    global _id_cache_dirty
    if not (_id_cache_dirty and _id_cache is not None):
        return
    try:
        DATA_DIR.mkdir(exist_ok=True)
        tmp = ID_CACHE_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_id_cache, f, ensure_ascii=False)
        os.replace(tmp, ID_CACHE_FILE)
        _id_cache_dirty = False
    except OSError:
        pass  # 快取寫不進去也沒關係，只是下次要重算


def _read(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _write_json(path: Path, data: dict) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)  # 先寫暫存檔再取代，避免寫到一半當機把原本的資料弄壞


def _write(notes: dict) -> None:
    _write_json(NOTES_FILE, notes)


def load_notes() -> dict:
    return _read(NOTES_FILE)


def load_demo_notes() -> dict:
    return _read(DEMO_FILE)


def save_note(note_id: str, note: dict) -> None:
    notes = load_notes()
    notes[note_id] = note
    _write(notes)


def delete_note(note_id: str) -> None:
    notes = load_notes()
    if note_id in notes:
        del notes[note_id]
        _write(notes)


def load_drafts() -> dict:
    return _read(DRAFTS_FILE)


def save_draft(draft_id: str, draft: dict) -> None:
    drafts = load_drafts()
    drafts[draft_id] = draft
    _write_json(DRAFTS_FILE, drafts)


def delete_draft(draft_id: str) -> None:
    drafts = load_drafts()
    if draft_id in drafts:
        del drafts[draft_id]
        _write_json(DRAFTS_FILE, drafts)


def photo_key(path: Path) -> str:
    """辨識「同一張照片」：檔名＋大小＋修改時間。不用讀整個檔案，很快；照片沒被改過就不會變。"""
    stat = path.stat()
    return f"{path.name}|{stat.st_size}|{int(stat.st_mtime)}"


def load_reviewed(folder: str) -> dict:
    """這個資料夾裡，已經看過並選了「保留」的照片（key → 時間）。"""
    data = _read(REVIEWED_FILE).get(folder, {})
    return data if isinstance(data, dict) else {}


def mark_reviewed(folder: str, key: str, when: str) -> None:
    data = _read(REVIEWED_FILE)
    data.setdefault(folder, {})[key] = when
    _write_json(REVIEWED_FILE, data)


def unmark_reviewed(folder: str, key: str) -> None:
    data = _read(REVIEWED_FILE)
    if key in data.get(folder, {}):
        del data[folder][key]
        _write_json(REVIEWED_FILE, data)


def clear_reviewed(folder: str) -> None:
    """重新從頭看：忘記這個資料夾裡所有「看過」的記錄。"""
    data = _read(REVIEWED_FILE)
    if folder in data:
        del data[folder]
        _write_json(REVIEWED_FILE, data)


def update_note_paths(mapping: dict, trash_name: str = "_待刪除") -> None:
    """照片被搬動（例如從垃圾桶放回去）時，同步更新筆記裡記的照片路徑，縮圖才找得到。"""
    notes = load_notes()
    changed = False
    for note in notes.values():
        paths = note.get("paths") or ([note["path"]] if note.get("path") else [])
        new_paths = [mapping.get(p, p) for p in paths]
        if new_paths != paths:
            note["paths"] = new_paths
            note["path"] = new_paths[0]
            if note.get("trashed") and not any(trash_name in p for p in new_paths):
                note["trashed"] = False
            changed = True
    if changed:
        _write(notes)


def notes_to_csv(notes: dict) -> str:
    """把筆記轉成 CSV 文字，可以用 Excel 打開。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["分類", "標題", "重點", "關鍵字", "待辦", "檔名", "整理時間"])
    for note in notes.values():
        writer.writerow(
            [
                note.get("category", ""),
                note.get("title", ""),
                note.get("summary", ""),
                "、".join(note.get("keywords", [])),
                note.get("todo", ""),
                "、".join(note["files"]) if note.get("files") else note.get("file", ""),
                note.get("analyzed_at", ""),
            ]
        )
    return buffer.getvalue()
