"""和 Claude API 溝通的部分：把截圖送給 AI、取回整理好的重點。

金鑰來源（優先順序）：
1. 側邊欄手動輸入的金鑰
2. 環境變數 ANTHROPIC_API_KEY（可以寫在專案資料夾的 .env 檔裡）
金鑰不會被寫進程式碼，也不會被存進任何輸出檔案。
"""

import base64
import io
import json
import os
import re
from pathlib import Path

from PIL import Image, ImageOps

try:  # 有安裝 python-dotenv 就自動讀取 .env；沒有也不影響執行
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

DEFAULT_MODEL = "claude-haiku-5-5"
MAX_IMAGE_SIDE = 1568  # 圖片太大會多花錢，縮到這個長度以內

CATEGORIES = [
    "美食與餐廳",
    "旅遊與景點",
    "課堂筆記",
    "待辦與行程",
    "購物與商品",
    "學習資源",
    "聊天紀錄",
    "迷因與搞笑",
    "其他",
]

LEVELS = ["精簡", "標準", "詳細完整"]
MAX_EXTRA_CHARS = 500


def build_prompt(count: int = 1, level: str = "標準", extra: str = "") -> str:
    """產生給 AI 的指令。

    count：圖片張數（2 張以上視為同一份內容，要合併整理成一則）
    level：詳細程度。精簡＝只留最重要的；標準＝一般重點；詳細完整＝盡量保留所有資訊
    extra：使用者自己補充的要求（例如「公式和數字都要保留」）
    """
    if count > 1:
        intro = f"這 {count} 張圖片是「同一份內容」因為一張截不完而分成多張，依拍攝順序由前到後排列（每張圖片前面有標示第幾張）。"
        merge_rule = "請把它們當成一份連貫的內容，整理成「一則」筆記；相鄰截圖重疊的部分只算一次，不要分開描述每一張。\n"
    else:
        intro = "這張圖可能是社群貼文、課堂投影片或板書照片、聊天紀錄、待辦事項等。"
        merge_rule = ""

    if level == "精簡":
        summary_rule = "用繁體中文只整理 2 到 4 個最重要的重點，每點一行，以「- 」開頭，每點盡量短"
        keywords_rule = "3 到 5 個方便日後搜尋的關鍵字"
    elif level == "詳細完整":
        summary_rule = (
            "用繁體中文盡量完整地保留圖片裡的資訊，不要只挑重點。每個段落、數字、日期、名稱、步驟、公式、條件都要寫進來，"
            "沒有條數限制；內容多的話，用「**小標題**」分段，每段底下每點一行，以「- 」開頭"
        )
        keywords_rule = "5 到 10 個方便日後搜尋的關鍵字"
    else:
        summary_rule = f"用繁體中文整理 {'3 到 8 個' if count > 1 else '3 到 5 個'}重點，每點一行，以「- 」開頭"
        keywords_rule = "3 到 6 個方便日後搜尋的關鍵字"

    extra = (extra or "").strip()[:MAX_EXTRA_CHARS]
    extra_rule = f"\n使用者的補充要求（請務必遵守）：{extra}\n" if extra else ""

    return f"""你是幫大學生整理手機截圖的助理。
{intro}
{merge_rule}{extra_rule}請只回傳一個 JSON 物件，不要有任何其他文字或說明，格式如下：
{{
  "category": "必須從這些選一個：{'、'.join(CATEGORIES)}",
  "title": "15 個字以內的標題",
  "summary": "{summary_rule}",
  "keywords": ["{keywords_rule}"],
  "todo": "如果圖片裡有需要做的事、日期或截止時間就寫出來，沒有就留空字串"
}}"""


# 每一百萬 token 的價格（美元）：(輸入, 輸出)。價格會調整，只用來「粗估」，不是帳單。
PRICE_PER_MILLION = {"claude-haiku-5-5": (0.10, 0.50)}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int):
    """粗估費用。不認得的模型回傳 None（只顯示 token 數，不亂猜價格）。"""
    price = PRICE_PER_MILLION.get(model)
    if not price:
        return None
    return input_tokens / 1_000_000 * price[0] + output_tokens / 1_000_000 * price[1]


def get_api_key(typed_key: str = "") -> str:
    """回傳可用的金鑰；找不到就回傳空字串。"""
    return (typed_key or "").strip() or os.environ.get("ANTHROPIC_API_KEY", "").strip()


def make_client(api_key: str):
    import anthropic

    return anthropic.Anthropic(api_key=api_key, timeout=60.0, max_retries=2)


def image_to_base64(path: Path) -> str:
    """讀圖片 -> 轉正方向 -> 縮小 -> 轉成 JPEG -> base64 文字。"""
    with Image.open(path) as opened:  # 用 with 確實關檔：Windows 上，檔案還被佔用的話，沒辦法搬到垃圾桶
        img = ImageOps.exif_transpose(opened).convert("RGB")
    img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    return base64.standard_b64encode(buffer.getvalue()).decode("ascii")


def parse_analysis(text: str) -> dict:
    """把 AI 回傳的文字解析成固定格式。AI 偶爾會多包一層 ``` 或多講一句話，這裡一併處理。"""
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("AI 的回覆裡找不到 JSON 內容")
    data = json.loads(text[start : end + 1], strict=False)  # strict=False：容許字串裡有真正的換行

    category = str(data.get("category", "其他")).strip()
    if category not in CATEGORIES:
        category = "其他"
    keywords = data.get("keywords", [])
    if isinstance(keywords, str):
        keywords = [k.strip() for k in re.split(r"[,，、\s]+", keywords) if k.strip()]
    summary = data.get("summary", "")
    if isinstance(summary, list):
        summary = "\n".join(str(x) for x in summary)
    return {
        "category": category,
        "title": str(data.get("title", "")).strip() or "（無標題）",
        "summary": str(summary).strip(),
        "keywords": [str(k).strip() for k in keywords if str(k).strip()],
        "todo": str(data.get("todo", "") or "").strip(),
    }


def analyze_images(
    client, paths: list[Path], model: str = DEFAULT_MODEL, level: str = "標準", extra: str = ""
) -> dict:
    """把一張或多張截圖送給 AI，回傳「一則」整理好的結果。多張時視為同一份連貫內容。"""
    total = len(paths)
    content = []
    for i, path in enumerate(paths, 1):
        if total > 1:
            content.append({"type": "text", "text": f"第 {i} 張（共 {total} 張）："})
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": image_to_base64(path),
                },
            }
        )
    content.append({"type": "text", "text": build_prompt(total, level, extra)})
    if level == "詳細完整":
        max_tokens = 4000
    else:
        max_tokens = 1500 if total > 1 else 1000
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": content}],
    )
    if getattr(response, "stop_reason", None) == "max_tokens":
        raise ValueError("內容太多，AI 的回覆被截斷了。請改選比較簡短的程度，或減少合併的張數。")
    text = "".join(block.text for block in response.content if block.type == "text")
    result = parse_analysis(text)
    usage = getattr(response, "usage", None)  # 這次用了多少 token（用來讓使用者知道用量）
    result["usage"] = {
        "input": int(getattr(usage, "input_tokens", 0) or 0),
        "output": int(getattr(usage, "output_tokens", 0) or 0),
    }
    return result


def analyze_image(client, path: Path, model: str = DEFAULT_MODEL, level: str = "標準", extra: str = "") -> dict:
    """單張截圖的整理（其實就是只有一張的 analyze_images）。"""
    return analyze_images(client, [path], model, level, extra)


def explain_error(error: Exception) -> str:
    """把各種錯誤翻成看得懂的中文。"""
    import anthropic

    if isinstance(error, anthropic.AuthenticationError):
        return "金鑰無效或已被刪除，請檢查是否貼錯（前後不要有空白）。"
    if isinstance(error, anthropic.PermissionDeniedError):
        return "這把金鑰沒有權限使用這個模型或功能。"
    if isinstance(error, anthropic.RateLimitError):
        return "呼叫太頻繁，被暫時限制了，請稍等一下再試。"
    if isinstance(error, anthropic.APIConnectionError):
        return "連不上 Anthropic 的伺服器，請檢查網路。"
    if isinstance(error, anthropic.BadRequestError):
        if "credit balance" in str(error).lower():
            return "帳戶額度不足，請到 Billing 頁面儲值。"
        return f"送出的請求有問題：{error}"
    if isinstance(error, anthropic.NotFoundError):
        return "找不到這個模型名稱，請檢查側邊欄的模型設定。"
    if isinstance(error, anthropic.APIStatusError):
        return f"伺服器回報錯誤（{error.status_code}）：{error}"
    if isinstance(error, ValueError):  # JSONDecodeError 也是 ValueError 的一種
        return f"AI 回覆的格式讀不懂，這張可以重試一次：{error}"
    return f"發生未預期的錯誤：{error}"


def is_fatal(error: Exception) -> bool:
    """這類錯誤再試也沒用（金鑰、額度、權限、模型名稱），批次處理時應該直接停下來。"""
    import anthropic

    if isinstance(
        error,
        (anthropic.AuthenticationError, anthropic.PermissionDeniedError, anthropic.NotFoundError),
    ):
        return True
    return isinstance(error, anthropic.BadRequestError) and "credit balance" in str(error).lower()
