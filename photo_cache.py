"""顯示照片用的快取：先縮成適合螢幕的大小，並在背景先準備好下一張。

為什麼需要它？
手機原圖動輒 1200 萬畫素以上。如果直接把原圖交給 st.image，Streamlit 會先用最高畫質把整張圖
重新編碼，再解碼、縮小、再編碼，才送到瀏覽器，每按一次「保留／刪除」就要等好幾秒。
這裡改成：自己先用 JPEG 的「縮小解碼」快速縮到 1600px 以內，結果存起來，
而且在使用者看這一張的時候，背景就先把後面兩張準備好。
"""

import io
import threading
from collections import OrderedDict
from pathlib import Path

from PIL import Image, ImageOps

DISPLAY_SIDE = 1600  # 長邊最多幾 px：夠清楚（還能放大），又不會太大
MAX_CACHED = 16  # 最多記住幾張，避免吃太多記憶體

_cache: "OrderedDict[tuple, bytes]" = OrderedDict()
_inflight: dict = {}
_lock = threading.Lock()


def flatten(img: Image.Image) -> Image.Image:
    """有透明背景的圖（部分 PNG）轉成白底，避免變成一片黑。"""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, "white")
        bg.paste(rgba, mask=rgba.split()[-1])
        return bg
    return img.convert("RGB")


def _render(path_str: str) -> bytes:
    with Image.open(path_str) as opened:  # 用 with 確實關檔，Windows 上才不會因為檔案被佔用而搬不動
        opened.draft("RGB", (DISPLAY_SIDE, DISPLAY_SIDE))  # 只對 JPEG 有效：解碼時直接縮小，快很多
        img = flatten(ImageOps.exif_transpose(opened))
    img.thumbnail((DISPLAY_SIDE, DISPLAY_SIDE))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def _key(path: Path) -> tuple:
    return (str(path), path.stat().st_mtime)


def _store(key: tuple, data: bytes) -> None:
    with _lock:
        _cache[key] = data
        _cache.move_to_end(key)
        while len(_cache) > MAX_CACHED:
            _cache.popitem(last=False)


def display_bytes(path: Path) -> bytes:
    """回傳縮好的 JPEG 資料。已經準備好（或背景正在準備）的就直接用，不會重做。"""
    key = _key(path)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        waiting = _inflight.get(key)
    if waiting is not None:  # 背景正在做同一張：等它做完，不要重複做
        waiting.wait(timeout=15)
        with _lock:
            if key in _cache:
                return _cache[key]
    data = _render(str(path))
    _store(key, data)
    return data


def _prefetch_one(path: Path) -> None:
    try:
        key = _key(path)
    except OSError:
        return
    with _lock:
        if key in _cache or key in _inflight:
            return
        event = threading.Event()
        _inflight[key] = event
    try:
        _store(key, _render(str(path)))
    except Exception:  # 背景預先準備失敗沒關係，真的要顯示時會再處理（並顯示錯誤訊息）
        pass
    finally:
        with _lock:
            _inflight.pop(key, None)
        event.set()


def prefetch(paths) -> None:
    """在背景先把接下來要看的幾張準備好。"""
    for path in paths:
        threading.Thread(target=_prefetch_one, args=(path,), daemon=True).start()
