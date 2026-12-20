"""外觀：背景圖樣、卡片、按鈕等樣式。

背景用兩張重複的圖樣（格紋、圓點），已經裁成可以無縫重複的小圖放在 assets/ 裡，
再用 CSS 鋪滿整個頁面。主題色另外寫在 .streamlit/config.toml。
"""

import base64
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).parent / "assets"

# 配色（取自背景圖）
CREAM = "#FCF9EE"      # 米白底
SOFT_BLUE = "#D0E0E5"  # 圓點的淺藍
MIST = "#E3EDF2"       # 側邊欄的淡藍
BLUE = "#4F7C95"       # 主色（按鈕、重點）
DEEP = "#2F4858"       # 文字深藍灰


@st.cache_data(show_spinner=False)
def _data_uri(filename: str) -> str:
    mime = "image/png" if filename.endswith(".png") else "image/jpeg"
    data = base64.b64encode((ASSETS / filename).read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


CSS = """
/* ===== 背景 ===== */
html, body, .stApp {
    background-color: __CREAM__;
    background-image: url("__TILE__");
    background-size: __SIZE__;
    background-repeat: repeat;
    background-attachment: fixed;
}
[data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHeader"], .main {
    background: transparent !important;
}
/* 隱藏用不到的 Deploy 按鈕 */
[data-testid="stAppDeployButton"], .stDeployButton { display: none !important; }

/* ===== 主要內容區：米白色圓角卡片，圖樣不會干擾閱讀 ===== */
[data-testid="stMainBlockContainer"], .block-container {
    background: rgba(252, 249, 238, 0.975);
    border-radius: 24px;
    box-shadow: 0 6px 28px rgba(79, 124, 149, 0.16);
    padding: 2.4rem 2.6rem 2.6rem 2.6rem !important;
    margin-top: 1.4rem;
    margin-bottom: 1.4rem;
    max-width: 880px;
}

/* ===== 圖片：高度有上限，大張的截圖也不會把按鈕擠出螢幕 ===== */
[data-testid="stFullScreenFrame"]:has([data-testid="stImage"]) { display: flex; justify-content: center; }
[data-testid="stImage"] img {
    max-height: 66vh;
    width: auto !important;
    max-width: 100%;
    object-fit: contain;
    border-radius: 12px;
}

/* ===== 側邊欄 ===== */
[data-testid="stSidebar"] {
    background: __MIST__;
    border-right: 2px dashed rgba(79, 124, 149, 0.35);
}

/* ===== 標題與文字 ===== */
h1, h2, h3, h4 { color: __DEEP__; letter-spacing: 0.02em; }
h1 { font-weight: 800; }

/* ===== 按鈕 ===== */
.stButton > button, .stDownloadButton > button {
    border-radius: 999px;
    border: 1.5px solid __BLUE__;
    font-weight: 600;
    transition: transform .08s ease, box-shadow .15s ease;
}
.stButton > button:hover, .stDownloadButton > button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(79, 124, 149, 0.28);
}

/* ===== 頂端書籤列：像書籤分頁一樣，目前所在的頁面是實心藍色 ===== */
.st-key-topnav {
    border-bottom: 3px solid __BLUE__;
    margin-bottom: 1.1rem;
}
.st-key-topnav [data-testid="stHorizontalBlock"] { gap: 0.4rem; }
.st-key-topnav .stButton > button {
    border-radius: 16px 16px 0 0;
    border: 2px solid __BLUE__;
    border-bottom: none;
    background: __MIST__;
    color: __DEEP__;
    margin-bottom: -3px;
    padding: .5rem .4rem .55rem .4rem;
    min-height: 0;
    box-shadow: none;
}
.st-key-topnav .stButton > button:hover { transform: none; background: __SOFT_BLUE__; box-shadow: none; }
.st-key-topnav .stButton > button[data-testid="stBaseButton-primary"],
.st-key-topnav .stButton > button[kind="primary"] {
    background: __BLUE__;
    color: #ffffff;
}

/* ===== 有框線的容器 = 卡片 ===== */
[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 18px;
    border-color: rgba(79, 124, 149, 0.28);
    background: rgba(255, 255, 255, 0.72);
}

/* ===== 主頁橫幅 ===== */
.hero {
    text-align: center;
    padding: 2.4rem 1.2rem 2rem 1.2rem;
    border-radius: 22px;
    background-color: __SOFT_BLUE__;
    background-image: radial-gradient(rgba(255,255,255,0.55) 14%, transparent 15%);
    background-size: 34px 34px;
    border: 2px solid rgba(79, 124, 149, 0.25);
    margin-bottom: 1.2rem;
}
.hero .emoji { font-size: 2.6rem; margin-bottom: .2rem; }
.hero .title { font-size: 2.5rem; font-weight: 800; color: __DEEP__; letter-spacing: .08em; line-height: 1.25; }
.hero .subtitle { margin-top: .5rem; font-size: 1.12rem; color: __BLUE__; font-weight: 600; letter-spacing: .06em; }

/* ===== 功能卡片文字 ===== */
.card-icon { font-size: 2rem; line-height: 1.2; }
.card-title { font-size: 1.15rem; font-weight: 700; color: __DEEP__; margin: .15rem 0 .25rem 0; }
.card-desc { font-size: .93rem; color: #4b6272; min-height: 5.6em; }

/* ===== 手冊的引言框 ===== */
.quote {
    border-left: 5px solid __BLUE__;
    background: __MIST__;
    border-radius: 0 14px 14px 0;
    padding: .9rem 1.2rem;
    color: __DEEP__;
    font-size: 1.02rem;
    margin: .6rem 0 1rem 0;
}
.pill {
    display: inline-block; padding: .1rem .75rem; margin-right: .35rem;
    border-radius: 999px; background: __SOFT_BLUE__; color: __DEEP__; font-size: .85rem; font-weight: 600;
}
"""


def inject_theme(kind: str = "dots") -> None:
    """kind='home' 用格紋背景；其他頁面用比較素的圓點背景，內容比較好讀。"""
    if kind == "home":
        tile, size = _data_uri("gingham_tile.jpg"), "266px 281px"  # 原圖 222x234，放大 1.2 倍
    else:
        tile, size = _data_uri("dots_tile.png"), "114px 114px"  # 原圖 143x143，縮小一點
    css = (
        CSS.replace("__TILE__", tile)
        .replace("__SIZE__", size)
        .replace("__CREAM__", CREAM)
        .replace("__SOFT_BLUE__", SOFT_BLUE)
        .replace("__MIST__", MIST)
        .replace("__BLUE__", BLUE)
        .replace("__DEEP__", DEEP)
    )
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
