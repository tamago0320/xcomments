import streamlit as st
import google.generativeai as genai
import requests
import re
import json
from io import BytesIO
from PIL import Image
import concurrent.futures

st.set_page_config(page_title="X Comment Tool", layout="centered", initial_sidebar_state="collapsed")

st.markdown("""
<style>
[data-testid="stAppViewContainer"] { background-color: #15202b; color: #ffffff; }
[data-testid="stHeader"] { background-color: #15202b; }
.stButton > button { background-color: #1da1f2; color: white; border-radius: 9999px; border: none; font-weight: bold; width: 100%; padding: 12px; transition: 0.2s; }
.stButton > button:hover { background-color: #1a91da; color: white; }
.stTextInput > div > div > input, .stTextArea > div > textarea, .stSelectbox > div > div { background-color: #22303c !important; color: #ffffff !important; border: 1px solid #38444d !important; border-radius: 12px !important; }
h1, h2, h3, label, p { color: #ffffff !important; }
hr { border-color: #38444d; }
</style>
""", unsafe_allow_html=True)

for key in ["target_post", "generated_comments", "fetched_images", "learning_data"]:
    if key not in st.session_state:
        st.session_state[key] = None if key == "learning_data" else ("" if key != "fetched_images" else [])

def load_learning_data(api_key, bin_id):
    if not api_key or not bin_id:
        return {}
    try:
        url = f"https://api.jsonbin.io/v3/b/{bin_id}/latest"
        headers = {"X-Master-Key": api_key}
        res = requests.get(url, headers=headers, timeout=5)
        if res.status_code == 200:
            return res.json().get("record", {})
    except:
        pass
    return {}

def save_learning_data(api_key, bin_id, category, post, comment):
    data = load_learning_data(api_key, bin_id)
    if category not in data:
        data[category] = []
    data[category].append({"post": post, "comment": comment})
    try:
        url = f"https://api.jsonbin.io/v3/b/{bin_id}"
        headers = {"X-Master-Key": api_key, "Content-Type": "application/json"}
        requests.put(url, json=data, headers=headers, timeout=5)
        return True
    except:
        return False

def fetch_single_image(url):
    try:
        res = requests.get(url, timeout=5)
        if res.status_code == 200:
            return Image.open(BytesIO(res.content))
    except:
        pass
    return None

def fetch_x_data(url):
    if "pic.twitter.com" in url:
        try:
            target_url = url if url.startswith("http") else f"https://{url}"
            res = requests.head(target_url, allow_redirects=True, timeout=5)
            url = res.url
        except:
            pass
            
    match = re.search(r"status/(\d+)", url)
    if not match:
        return "", []
        
    tweet_id = match.group(1)
    api_url = f"https://api.vxtwitter.com/Twitter/status/{tweet_id}"
    
    try:
        res = requests.get(api_url, timeout=5).json()
        text = res.get("text", "")
        media_urls = [m["url"] for m in res.get("media_extended", []) if m["type"] == "image"]
        
        images = []
        if media_urls:
            with concurrent.futures.ThreadPoolExecutor() as executor:
                results = executor.map(fetch_single_image, media_urls)
                images = [img for img in results if img is not None]
                
        return text, images
    except:
        return "", []

st.title("Xコメント作成ツール")

with st.expander("API設定を開く"):
    gemini_api_key = st.text_input("Gemini API Key", type="password")
    jsonbin_api_key = st.text_input("JSONBin API Key", type="password")
    jsonbin_bin_id = st.text_input("JSONBin Bin ID")

if jsonbin_api_key and jsonbin_bin_id and st.session_state.learning_data is None:
    st.session_state.learning_data = load_learning_data(jsonbin_api_key, jsonbin_bin_id)
    
past_data = st.session_state.learning_data if st.session_state.learning_data else {}
categories = list(past_data.keys()) if past_data else ["スポーツ", "アニメ", "ビジネス", "日常"]

st.subheader("1 ポスト情報とジャンル設定")

col1, col2 = st.columns(2)
with col1:
    selected_category = st.selectbox("ジャンルを選択", categories + ["新しく追加する"])
with col2:
    new_category = ""
    if selected_category == "新しく追加する":
        new_category = st.text_input("新規ジャンル名")

final_category = new_category if new_category else selected_category

tweet_url = st.text_input("XのポストURLまたはpic.twitter.comを入力")
if st.button("URLから情報を取得"):
    if tweet_url:
        with st.spinner("情報を取得中..."):
            fetched_text, fetched_imgs = fetch_x_data(tweet_url)
            if fetched_text or fetched_imgs:
                st.session_state.target_post = fetched_text
                st.session_state.fetched_images = fetched_imgs
                st.rerun()
            else:
                st.write("情報の取得に失敗したよ")

target_post = st.text_area("対象のポスト内容", value=st.session_state.target_post, height=100)

if st.session_state.fetched_images:
    for img in st.session_state.fetched_images:
        st.image(img, use_container_width=True)

st.divider()

st.subheader("2 コメントの生成")
if st.button("バズるコメントを生成"):
    if gemini_api_key and (target_post or st.session_state.fetched_images) and final_category:
        with st.spinner("思考回路を展開中..."):
            genai.configure(api_key=gemini_api_key)
            model = genai.GenerativeModel("gemini-2.5-flash")
            
            learning_context = ""
            if final_category in past_data and past_data[final_category]:
                learning_context = "僕の過去の正解データ\n以下のポストとコメントの対応傾向を完璧に模倣すること\n"
                for item in past_data[final_category][-5:]:
                    learning_context += f"対象ポスト: {item['post']}\n僕のコメント: {item['comment']}\n\n"
            
            prompt = f"""
            あなたは僕の思考回路を完全に再現するクローンだ。
            以下の対象ポストに対して僕がXに投稿するためのコメントをA共感上げ型Bカスタム型1Cカスタム型2の3パターン作成しろ。
            {learning_context}
            絶対厳守のルール
            ・一人称は僕
            ・読点は一切使用しないこと
            ・カギ括弧は一切使用しないこと
            ・〜というの表現は〜っていうに変換すること
            ・文末には必ず句点（。）をつけその直後に改行すること
            ・賢しらな評論家用語や分析用語は使用しないこと
            ・推測や弱気な語尾は使用しないこと
            ・他のファンの話はせず常に僕目線で語ること
            ・ブランドの言葉遣いに乗っかり具体的なメリットや今後の貢献意欲を示すこと
            ・毎回表現は変えるようにすること
            ・前置きやポイントなどの解説は一切出力せずコメントの本文のみを出力すること
            ・現在は2026年3月であることを前提にすること
            
            対象ポスト: {target_post}
            """
            
            inputs = [prompt]
            if st.session_state.fetched_images:
                inputs.extend(st.session_state.fetched_images)
                
            response = model.generate_content(inputs)
            st.session_state.generated_comments = response.text
            st.rerun()
    else:
        st.write("APIキーとポスト内容を入力してほしい")

st.divider()

st.subheader("3 コメントの学習と保存")
edited_comments = st.text_area("ここで生成結果を編集できるよ", value=st.session_state.generated_comments, height=200)

my_ideal_comment = st.text_area("自分ならこう作るっていう理想のコメントを登録する", height=100)
if st.button("このペアを学習データに追加"):
    if my_ideal_comment and target_post and final_category and jsonbin_api_key and jsonbin_bin_id:
        with st.spinner("クラウドデータベースに学習データを保存中..."):
            success = save_learning_data(jsonbin_api_key, jsonbin_bin_id, final_category, target_post, my_ideal_comment)
            if success:
                st.session_state.learning_data = load_learning_data(jsonbin_api_key, jsonbin_bin_id)
                st.success(f"ジャンル {final_category} の学習データをクラウドに更新したよ")
            else:
                st.error("保存に失敗したよAPIキーやBin IDを確認してほしい")
    else:
        st.write("対象のポストと理想のコメントとジャンルとJSONBinのAPI設定がすべて必要だよ")
