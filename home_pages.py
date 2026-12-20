"""主頁與新手使用手冊，以及各頁面的名稱（導覽用）。"""

import streamlit as st

HOME = "🏠 主頁"
MANUAL = "📖 新手使用手冊"
CLEAN = "🧹 滑動清理"
AI = "🧠 AI 幫你整理資訊"
NOTES = "🔎 我的筆記"
TRASH = "🗑️ 垃圾桶"
PAGES = [HOME, MANUAL, CLEAN, AI, NOTES, TRASH]


# 主要功能：(頁面名稱, 按鈕文字)
FEATURES = [(CLEAN, "🧹 滑動清理"), (AI, "🧠 AI 整理"), (NOTES, "🔎 我的筆記"), (TRASH, "🗑️ 垃圾桶")]
# 頂端書籤列：主頁 + 手冊 + 各個功能
NAV = [(HOME, "🏠 主頁"), (MANUAL, "📖 手冊")] + FEATURES


def go_to(page: str) -> None:
    """切換頁面：直接改左側選單的選項，畫面重新整理後就會換頁。"""
    st.session_state.page = page


def top_nav(current: str) -> None:
    """頁面最上方的書籤列：隨時看得到自己在哪一頁，也可以一鍵切到別頁。"""
    with st.container(key="topnav"):
        cols = st.columns(len(NAV))
        for i, (col, (page, label)) in enumerate(zip(cols, NAV)):
            col.button(
                label,
                key=f"tnav_{i}",
                on_click=go_to,
                args=(page,),
                type="primary" if page == current else "secondary",
                width="stretch",
            )


# ---------- 主頁 ----------
def feature_card(icon: str, title: str, desc: str, target: str, key: str) -> None:
    with st.container(border=True):
        st.markdown(
            f'<div class="card-icon">{icon}</div>'
            f'<div class="card-title">{title}</div>'
            f'<div class="card-desc">{desc}</div>',
            unsafe_allow_html=True,
        )
        st.button("前往 →", key=key, on_click=go_to, args=(target,), width="stretch")


def page_home(image_count: int, note_count: int) -> None:
    st.markdown(
        '<div class="hero">'
        '<div class="emoji">📱✨</div>'
        '<div class="title">懶人相簿整理器</div>'
        '<div class="subtitle">滑一滑清照片，AI 幫你留重點</div>'
        "</div>",
        unsafe_allow_html=True,
    )

    st.markdown("#### 🌱 第一次使用？")
    st.button(
        "📖 新手使用手冊　—　3 分鐘看懂怎麼用",
        key="home_manual",
        on_click=go_to,
        args=(MANUAL,),
        type="primary",
        width="stretch",
    )

    st.markdown("#### 🚀 已經會用了？直接選一個開始")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        feature_card("🧹", "滑動清理", "一次一張大圖<br>← 刪除　→ 保留<br>可以隨時先停下來", CLEAN, "home_clean")
    with c2:
        feature_card("🧠", "AI 幫你整理資訊", "讓 AI 讀截圖，變成可搜尋的文字筆記", AI, "home_ai")
    with c3:
        feature_card("🔎", "我的筆記", "搜尋、篩選、匯出<br>找回被遺忘的資訊", NOTES, "home_notes")
    with c4:
        feature_card("🗑️", "垃圾桶", "刪掉的照片先放這裡<br>確認後才永久刪除", TRASH, "home_trash")

    st.caption(f"📂 目前的圖片資料夾有 {image_count} 張圖片　·　📝 已整理 {note_count} 則筆記")


# ---------- 新手使用手冊 ----------
def page_manual() -> None:
    st.title("📖 新手使用手冊")
    st.caption("看完這一頁，你就知道每個功能是做什麼的、該怎麼用。")

    # ---- 為什麼需要它 ----
    st.markdown("### 💡 為什麼做這個？")
    st.markdown(
        "手機儲存空間不足時，相簿常常佔掉最大一塊。想清理，卻總是做不完：\n\n"
        "- **縮圖太小看不清**：在縮圖狀態下勾選刪除，看不出到底是什麼照片；改成一張一張點開刪，又慢又重複，"
        "最後半途而廢。\n"
        "- **被遺忘的截圖與筆記照**：社群上覺得重要而截的資訊、上課來不及抄而拍的重點，"
        "我們都以為「之後會回來看」，但它們只是在相簿裡積灰塵、佔空間。"
    )
    st.markdown(
        '<div class="quote">連當下都懶得好好吸收這些資訊了，我們又怎麼會期待自己在未來會記得它們？<br>'
        "所以這個工具做兩件事：<b>讓清理變輕鬆</b>，以及<b>把截圖變成不佔空間、找得到的文字</b>。</div>",
        unsafe_allow_html=True,
    )

    # ---- 三步驟 ----
    st.markdown("### 🧭 三步驟開始")
    st.markdown(
        "1. **把照片傳到電腦**：把想整理的截圖或照片，存到電腦上的一個資料夾"
        "（iPhone 可以用 AirDrop，也可以用傳輸線、iCloud 或其他雲端相簿、通訊軟體）。\n"
        "2. **告訴程式資料夾在哪**：在左側「圖片資料夾」貼上這個資料夾的路徑。\n"
        "   - **Mac**：在 Finder 對資料夾按右鍵，按住 `Option` 鍵，選「拷貝…為路徑名稱」。\n"
        "   - **Windows**：選取資料夾，按 `Ctrl + Shift + C`；或按住 `Shift` 再按右鍵，選「複製為路徑」。"
        "（前後多出來的雙引號，程式會自動處理。）\n"
        "3. **選一個功能**：想先清理就去「滑動清理」，想把截圖變筆記就去「AI 幫你整理資訊」。"
    )
    st.info("建議的順序：先「滑動清理」刪掉不要的 → 把值得留的資訊交給 AI 整理成筆記 → 確認筆記存好，就能放心刪掉原圖。")

    # ---- 功能解說 ----
    st.markdown("### 🧩 功能怎麼用")

    with st.expander("🧹 滑動清理：一次一張，快速決定", expanded=True):
        st.markdown(
            "**它在解決什麼？** 縮圖看不清、一張張刪又太慢。這裡一次只顯示一張大圖，你只要做一個決定。\n\n"
            '<span class="pill">← 左鍵 / 按鈕</span> 刪除　　<span class="pill">→ 右鍵 / 按鈕</span> 保留\n\n'
            "- **刪除不是真的刪掉**：照片會先移到「🗑️ 垃圾桶」，隨時可以按「↩️ 復原上一步」。\n"
            "- **一次清不完沒關係**：按「⏸ 今天先到這裡」，會看到這次的摘要，可以去垃圾桶確認、把這次刪的全部放回去，或之後再繼續。\n"
            "- **程式會記得你保留過的照片**：下次回來，會從還沒看過的照片接著清；想重看，按「重新從頭看」。\n"
            "- 用鍵盤時，**先點一下頁面空白處**，方向鍵才會有反應。",
            unsafe_allow_html=True,
        )

    with st.expander("🧠 AI 幫你整理資訊：把截圖變成文字筆記"):
        st.markdown(
            "**它在解決什麼？** 截圖放在相簿裡只會被遺忘。AI 讀完圖，產出"
            "**分類、標題、重點摘要、關鍵字、待辦事項**，變成可以搜尋、又不佔空間的文字。\n\n"
            "1. 第一次進入這一頁，會請你貼上 API 金鑰（只存在這次執行的記憶體裡，關掉程式就消失）。\n"
            "2. 在縮圖上**勾選**想整理的截圖（可跨頁勾選、全選、清除），按「開始 AI 整理」。\n"
            "3. 整理好的內容會先放在「📝 等你確認」，**這時還沒有存進筆記，也沒有動到你的照片**。你可以選：\n"
            "   - **✅ 存起來，並刪除原圖**：存成筆記，原圖移到「🗑️ 垃圾桶」（之後到垃圾桶永久刪除，才會真的釋放空間）\n"
            "   - **💾 只存筆記，保留原圖**\n"
            "   - **✏️ 自己修改**：AI 寫錯字或漏了一點，展開「自己修改內容」直接改標題、重點、關鍵字，按「儲存修改」\n"
            "   - **🔄 重新整理**：覺得太簡單、漏掉重點？選「詳細完整」，還可以寫下補充要求，例如「公式和數字都要保留」\n"
            "   - **🗑️ 放棄這則**：什麼都不存，照片完全沒動\n"
            "4. 存起來之後，上方會出現「↩️ 復原」，可以把原圖放回去、退回確認前的狀態。\n\n"
            "- **只選 1 張**：直接整理。**選 2 張以上**：會問你要不要**合併成一則**。"
            "如果是一張截不完、分成好幾張的連貫內容，選合併（依拍攝時間由舊到新，最多 10 張）；各自獨立就選各自整理。\n"
            "- 整理過、或正在等你確認的圖片，不會重複送出，不會重複花額度。\n"
            "- 在「滑動清理」頁勾選「按保留時自動整理」，按「保留」就會順便交給 AI，結果一樣會先放在「等你確認」。"
        )

    with st.expander("🔎 我的筆記：找回被遺忘的資訊"):
        st.markdown(
            "**它在解決什麼？** 整理好的重點不該又躺在某個角落。這裡可以：\n\n"
            "- **搜尋**：標題、重點、關鍵字都找得到，例如輸入「期中考」。\n"
            "- **依分類篩選**：美食、課堂筆記、待辦…\n"
            "- **下載 CSV**：用 Excel 打開，或自己備份。\n"
            "- 還沒有自己的筆記時，會先顯示**示範資料**（預先寫好的範例），讓你看看長什麼樣子。"
        )

    with st.expander("🗑️ 垃圾桶：最後再確認，才永久刪除"):
        st.markdown(
            "**它在解決什麼？** 滑動清理和 AI 整理刪掉的照片，都先放在這裡，所以那兩個地方不用再一直問你「要不要永久刪除」。\n\n"
            "- 用縮圖一次看全部，**勾選**要處理的照片（可跨頁勾選、全選、清除）。\n"
            "- **↩️ 放回資料夾**：照片回到原來的資料夾；如果它有 AI 筆記，筆記裡的縮圖也會一起恢復。\n"
            "- **🗑️ 永久刪除**：會再問一次確認，刪掉就**無法復原**。\n"
            "- 有標示「📝 已有筆記」的照片，內容已經存成文字，通常可以放心刪除。"
        )

    # ---- 常見問題 ----
    st.markdown("### ❓ 常見問題")
    with st.expander("沒有 API 金鑰也能用嗎？"):
        st.write("可以。「滑動清理」完全不需要金鑰；「我的筆記」也能看示範資料。只有「AI 幫你整理資訊」需要金鑰。")
    with st.expander("Windows 可以用嗎？"):
        st.write(
            "可以，Mac 和 Windows 都能執行，安裝與啟動的方式請看 README。"
            "有一點要注意：如果瀏覽器或檔案總管正開著某張照片，Windows 有時會不讓程式搬動它，關掉那張照片再試一次就好。"
        )
    with st.expander("iPhone 的 HEIC 照片讀不到，被略過了？"):
        st.write(
            "iPhone 傳過來的照片有時是 HEIC 格式，需要多裝一個套件才讀得到：在終端機執行 `pip install pillow-heif`"
            "（Windows 用 `py -m pip install pillow-heif`），再重新啟動程式。"
            "程式發現資料夾裡有 HEIC 照片、卻沒裝這個套件時，會在畫面上提醒你。"
        )
    with st.expander("我的照片會被傳到哪裡？"):
        st.write(
            "「滑動清理」和「我的筆記」都在你自己的電腦上運作。只有使用 AI 整理時，"
            "你勾選的那幾張圖片才會傳到 Anthropic 的伺服器分析。含有個資或隱私的截圖，請先不要選。"
        )
    with st.expander("不小心刪錯了怎麼辦？"):
        st.write("在清理頁按「↩️ 復原上一步」；或到「🗑️ 垃圾桶」勾選照片，按「放回資料夾」。只要還沒在垃圾桶按「永久刪除」，都找得回來。")
    with st.expander("AI 整理得不夠詳細或漏掉重點，可以重來嗎？"):
        st.write(
            "可以。在「等你確認」的卡片裡展開「🔄 不滿意？請 AI 重新整理」，選「詳細完整」，"
            "還可以寫下你要的重點（例如「每個步驟都要列出來」），再按「重新整理這則」。重新整理不滿意的話，原本的內容不會被弄壞。"
        )
    with st.expander("刪除一則筆記，原本的照片也會被刪掉嗎？"):
        st.write(
            "不會。刪除筆記只會刪掉那則文字筆記。照片只有在 AI 頁選「存起來，並刪除原圖」時，才會被移到「🗑️ 垃圾桶」，"
            "而且在垃圾桶按「永久刪除」之前都找得回來。"
        )
    with st.expander("按方向鍵沒有反應？"):
        st.write(
            "先用滑鼠點一下頁面空白處。游標停在文字輸入框裡的時候，方向鍵是留給輸入框用的"
            "（這是刻意的，避免誤刪）；在輸入框按 Enter 之後，游標會自動離開，方向鍵就能用了。"
        )
    with st.expander("資料夾裡有幾百張照片，會很慢嗎？"):
        st.write(
            "清理時，每張照片會先縮成適合螢幕的大小，而且背景會先準備好接下來兩張，所以按下去大約是 0.2 到 0.4 秒。"
            "「AI 幫你整理資訊」頁第一次載入會花幾秒辨識哪些圖片整理過了，之後會記住，不用再等。"
        )
    with st.expander("我保留的照片，下次還會再出現嗎？"):
        st.write(
            "不會。程式會記得你在「滑動清理」保留過哪些照片，下次從還沒看過的接著清。"
            "如果想重新看一遍，在清理頁按「重新從頭看」。照片如果被你改過（例如編輯後存檔），會被當成新照片。"
        )
    with st.expander("合併時順序不對怎麼辦？"):
        st.write("合併是依檔案的修改時間排序。如果確認框裡顯示的順序不對，請先選「取消」，改選各自整理。")
