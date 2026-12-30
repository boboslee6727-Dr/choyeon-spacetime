# ==============================================================================
# 🏮 사주박사: (ver 90.70) 신청접수 ~ AI 감명 ~ 솔라피 가동
# ==============================================================================
import streamlit as st
import sqlite3
import os
import uuid
import pandas as pd
from datetime import datetime, date, timedelta
import datetime as dt_mod
import time
import hmac
import hashlib
import json
import requests
import re
import pytz
import html_views
DB_FILE = "choyeon_orders.db"

ADMIN_PASSWORD = None  # 코드에는 절대 실제 비밀번호를 적지 않습니다
BASE_URL = "https://choyeon-spacetime.streamlit.app"
KAKAO_CHAT_URL = "http://pf.kakao.com/_xexizSX/chat"
KAKAO_CHANNEL_ADD_URL = "http://pf.kakao.com/_xexizSX/friend"

# 💡 [핵심] 신버전 AI와 연동하기 위한 PRODUCT_MAP 정의 (DB 무결성 보호 + 감명서 타이틀 '풀이/추천' 적용)
PRODUCT_MAP = {
    "1-1. 사주 및 평생운세 (정가 44,000원➡️특가 22,000원)": "사주와 평생 운세 풀이",
    "1-2. 올 해 운세 (정가 22,000원➡️특가 11,000원)": "올 해 운세 풀이",
    "1-3. 이번 달 운세 (정가 11,000원➡️특가 5,500원)": "이번 달 운세 풀이",
    "1-4. 주간·일 운세 (정가 11,000원➡️특가 5,500원)": "주간 및 일일 운세 풀이",
    "2-1. 재물운 (정가 22,000원➡️특가 11,000원)": "재물운 특성화 풀이",
    "2-2. 연애운 (정가 22,000원➡️특가 11,000원)": "연애운 특성화 풀이",
    "2-3. 진학운 (정가 22,000원➡️특가 11,000원)": "진학운 특성화 풀이",
    "2-4. 직업운 (정가 22,000원➡️특가 11,000원)": "직업운 특성화 풀이",
    "2-5. 건강운 (정가 11,000원➡️특가 5,500원)": "건강운 특성화 풀이",
    "2-6. 이사 택일 (정가 11,000원➡️특가 5,500원)": "이사 택일 추천",
    "2-7. 개업 택일 (정가 11,000원➡️특가 5,500원)": "개업 택일 추천",
    "3-1. 결혼·재혼운 (정가 44,000원➡️특가 22,000원)": "결혼 및 재혼운 (궁합) 풀이",
    "3-2. 결혼 택일 (정가 22,000원➡️특가 11,000원)": "결혼 택일 추천",
    "3-3. 출산 택일 (정가 66,000원➡️특가 33,000원)": "출산 택일 추천",
    "4-1. 이름 풀이 (정가 36,000원➡️특가 18,000원)": "이름 풀이",
    "4-2. 이름 바꾸기 (정가 88,000원➡️특가 44,000원)": "이름 바꾸기 추천",
    "4-3. 신생아 이름 짓기 (정가 110,000원➡️특가 55,000원)": "신생아 이름 짓기 추천",
}

U_PRODUCT_LIST = list(PRODUCT_MAP.keys())

TIME_OPTIONS = [
    "시간 모름", "00:30 ~ 01:29 (朝子)시", "01:30 ~ 03:29 (丑)시", "03:30 ~ 05:29 (寅)시", "05:30 ~ 07:29 (卯)시", 
    "07:30 ~ 09:29 (辰)시", "09:30 ~ 11:29 (巳)시", "11:30 ~ 13:29 (午)시", "13:30 ~ 15:29 (未)시", 
    "15:30 ~ 17:29 (申)시", "17:30 ~ 19:29 (酉)시", "19:30 ~ 21:29 (戌)시", "21:30 ~ 23:29 (亥)시", "23:30 ~ 00:29 (夜子)시"
]

# ------------------------------------------------------------------------------
# 🗄️ [데이터베이스 구조 - 24 Columns 신형 장부 엔진]
# ------------------------------------------------------------------------------
def get_db_connection(): return sqlite3.connect(DB_FILE)

def ensure_db_table_exists():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY, created_at TEXT, phone TEXT, email TEXT, name TEXT, gender TEXT,
            marital TEXT, u_cal TEXT, b_year INTEGER, b_month INTEGER, b_day INTEGER, b_time TEXT,
            u_product TEXT, f_name TEXT, f_gender TEXT, f_marital TEXT, f_cal TEXT, f_y INTEGER,
            f_m INTEGER, f_d INTEGER, f_t TEXT, user_concern TEXT, status TEXT, result_html TEXT
        )
    ''')
    try:
        c.execute("ALTER TABLE orders ADD COLUMN pdf_url TEXT")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()

def save_report_to_db(order_id, result_html):
    get_supabase_client().table("orders").update({"result_html": result_html}).eq("order_id", order_id).execute()

def update_order_status(order_id, status):
    get_supabase_client().table("orders").update({"status": status}).eq("order_id", order_id).execute()

def save_pdf_url_to_db(order_id, pdf_url):
    get_supabase_client().table("orders").update({"pdf_url": pdf_url}).eq("order_id", order_id).execute()

def get_supabase_client():
    from supabase import create_client
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

def _add_page_numbers(pdf_bytes, skip_cover=True, align="center", bottom_mm=7.5):
    """PDF 각 페이지 하단에 '현재쪽 / 전체쪽'을 찍습니다. (align: 'center' 또는 'right')"""
    import io
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas
    reader = PdfReader(io.BytesIO(pdf_bytes))
    total = len(reader.pages)
    writer = PdfWriter()
    for i, _src in enumerate(reader.pages, start=1):
        page = writer.add_page(_src)
        if not (skip_cover and i == 1):
            w, h = float(page.mediabox.width), float(page.mediabox.height)
            buf = io.BytesIO()
            c = canvas.Canvas(buf, pagesize=(w, h))
            c.setFont("Helvetica", 9)
            c.setFillGray(0.35)
            y = bottom_mm * 72 / 25.4
            if align == "right":
                c.drawRightString(w - 14 * 72 / 25.4, y, f"- {i}/{total} -")
            else:
                c.drawCentredString(w / 2, y, f"- {i}/{total} -")
            c.save()
            buf.seek(0)
            page.merge_page(PdfReader(buf).pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()

@st.cache_resource
def _ensure_chromium_installed():
    import subprocess, sys
    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
    return True


def build_full_html(result_html):
    """감명서 HTML을 PDF용 완성 HTML(글꼴·공통 CSS 포함)로 감쌉니다. PDF 만들기와 쪽 맞춤이 똑같이 씁니다."""
    font_link = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@400;600;900&family=Nanum+Gothic:wght@400;700;800;900&family=Nanum+Myeongjo:wght@400;700;800&display=swap">'
    reset_css = "<style>html, body { margin: 0 !important; padding: 0 !important; }</style>"
    no_css_pn = "<style>@media print { @page { @bottom-center { content: none; } } }</style>"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{font_link}{reset_css}{html_views.get_global_css()}{no_css_pn}</head><body>{result_html}</body></html>"""


def fit_report_html(result_html, client, model_name, max_rounds=3):
    """쪽 끝 여백에 맞춰 본문 문단 길이를 AI로 다듬은 감명서 HTML을 돌려줍니다. (실패하면 원본 그대로)"""
    try:
        import page_fit
        _ensure_chromium_installed()
        rewriter = page_fit.make_claude_rewriter(client, model_name)
        return page_fit.fit_html(result_html, build_full_html, rewriter, max_rounds=max_rounds, log=print)
    except Exception as _e:
        print(f"쪽 맞춤 건너뜀(원본 그대로): {type(_e).__name__}: {_e}")
        return result_html


LAST_PN_ERROR = ""   # 마지막 PDF의 쪽번호 삽입 오류 (비어 있으면 정상)


def generate_pdf_bytes(result_html):
    """감명서 HTML을 PDF 바이트로 변환합니다 (브라우저와 동일한 방식 - Playwright/Chromium 사용)."""
    from playwright.sync_api import sync_playwright

    _ensure_chromium_installed()

    full_html = build_full_html(result_html)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 794, "height": 1123})
        page.set_content(full_html, wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(500)
        page.emulate_media(media="print")
        pdf_bytes = page.pdf(format="A4", print_background=True, margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        browser.close()
    global LAST_PN_ERROR
    try:
        _out = _add_page_numbers(pdf_bytes)
        LAST_PN_ERROR = ""
        return _out
    except Exception as _e:
        LAST_PN_ERROR = f"{type(_e).__name__}: {_e}"
        print(f"쪽번호 삽입 실패(번호 없이 진행): {_e}")
        try:
            st.warning(f"⚠️ 쪽번호를 넣지 못했습니다: {type(_e).__name__}: {_e}")
        except Exception:
            pass
        return pdf_bytes

def generate_phone_pdf_bytes(result_html, order_id=None):
    """감명서를 핸드폰 세로화면 크기(폭 390px)의 PDF로 만듭니다. (A4 PDF와 별도)
    표지만 한 쪽으로 두고, 나머지는 쪽 나눔 없이 길게 이어지게 만듭니다. (아주 길면 큰 덩어리 몇 쪽으로 나뉨)"""
    from playwright.sync_api import sync_playwright
    _ensure_chromium_installed()
    full_html = build_full_html(result_html)
    if order_id:
        _a4_url = f"{BASE_URL}/?mode=a4&code={order_id}"
        _a4_box = (
            f"<div style='margin:30px 12px 20px 12px; break-inside: avoid;'>"
            f"<a href='{_a4_url}' style='display:block; padding:18px 10px; background:#1A237E; border-radius:12px; text-align:center; "
            "font-family:\"Noto Serif KR\", serif; font-size:18px; font-weight:900; color:#FFFFFF; text-decoration:none;'>"
            "PDF로 저장하기 (A4 크기)</a>"
            "<div style='font-size:12px; color:#666; text-align:center; margin-top:8px;'>위 파란 칸을 누르면 저장 화면이 열립니다.</div>"
            "</div>"
        )
        full_html = full_html.replace("</body>", _a4_box + "</body>")
    _margin = {"top": "0", "bottom": "0", "left": "0", "right": "0"}
    _no_break_css = (
        ".cover-page, [style*='break-before'], [style*='page-break-before'], .page-break-before "
        "{ break-before: auto !important; page-break-before: auto !important; } "
        ".cover-page { break-after: auto !important; page-break-after: auto !important; } "
        "table, svg, div:has(> svg), div[style*='break-inside'] "
        "{ break-inside: avoid !important; page-break-inside: avoid !important; } "
        "h1, h2, h3, .ai-title-l1, .sub-title { break-after: avoid !important; page-break-after: avoid !important; } "
        "p { orphans: 2; widows: 2; }"
    )
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.set_content(full_html, wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(500)
        page.emulate_media(media="screen")
        page.add_style_tag(content="html, body { background: #E8F5E9 !important; } body { padding-top: 8px !important; padding-bottom: 8px !important; }")
        has_cover = page.evaluate("!!document.querySelector('.cover-page')")
        cover_bytes = None
        if has_cover:
            cover_bytes = page.pdf(width="390px", height="780px", print_background=True, margin=_margin, page_ranges="1")
            page.evaluate("() => { const c = document.querySelector('.cover-page'); if (c) c.style.setProperty('display', 'none', 'important'); }")
        page.add_style_tag(content=_no_break_css)
        page.add_style_tag(content="body { padding-left: 8px !important; padding-right: 8px !important; }")
        page.wait_for_timeout(200)
        total_h = int(page.evaluate("Math.ceil(document.documentElement.scrollHeight)"))
        _page_h = total_h + 60   # 표지 말고는 쪽을 나누지 않고 한 장으로 길게 만듭니다
        body_bytes = page.pdf(width="390px", height=f"{_page_h}px", print_background=True, margin=_margin)
        browser.close()
    if not cover_bytes:
        return body_bytes
    import io
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    def _blank_page(_p):
        # 글자도 그림도 없는 빈 쪽인지 확인
        try:
            if (_p.extract_text() or "").strip():
                return False
            _res = _p.get("/Resources")
            _res = _res.get_object() if _res is not None else {}
            _xo = _res.get("/XObject")
            _xo = _xo.get_object() if _xo is not None else {}
            return len(_xo) == 0
        except Exception:
            return False
    for _pdf in (cover_bytes, body_bytes):
        _pages = list(PdfReader(io.BytesIO(_pdf)).pages)
        for _pg in _pages:
            if _pdf is body_bytes and len(_pages) > 1 and _blank_page(_pg):
                continue   # 본문의 빈 쪽은 넣지 않음
            writer.add_page(_pg)
    _buf = io.BytesIO()
    writer.write(_buf)
    return _buf.getvalue()

def generate_and_upload_pdf(order_id, name, result_html, phone=False):
    """감명서 HTML을 실제 PDF 파일로 변환하여 choyeonsaju.com(GitHub Pages)에 저장하고, 신뢰감 있는 공개 주소를 반환합니다."""
    try:
        pdf_bytes = generate_phone_pdf_bytes(result_html, order_id) if phone else generate_pdf_bytes(result_html)

        import base64, re
        safe_name = re.sub(r'[^\w가-힣]', '', name)  # 파일명에 위험한 특수문자 제거
        short_id = order_id[:8]
        file_path = f"report/{safe_name}_{short_id}_m.pdf" if phone else f"report/{safe_name}_{short_id}.pdf"

        repo = st.secrets["GITHUB_PAGES_REPO"]
        token = st.secrets["GITHUB_TOKEN"]
        api_url = f"https://api.github.com/repos/{repo}/contents/{file_path}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json"
        }

        # 같은 이름 파일이 이미 있으면 "sha" 값을 받아와야 덮어쓰기가 됨
        existing = requests.get(api_url, headers=headers)
        sha = existing.json().get("sha") if existing.status_code == 200 else None

        payload = {
            "message": f"감명서 PDF 업로드: {name} ({order_id})",
            "content": base64.b64encode(pdf_bytes).decode("utf-8"),
        }
        if sha:
            payload["sha"] = sha

        res = requests.put(api_url, headers=headers, json=payload)
        if res.status_code not in (200, 201):
            st.error(f"🚨 GitHub 업로드 실패: {res.status_code} {res.text}")
            return None

        from urllib.parse import quote
        public_url = f"https://choyeonsaju.com/{quote(file_path)}"
        return public_url
    except Exception as e:
        st.error(f"🚨 PDF 생성/업로드 오류: {e}")
        return None

def wait_until_pdf_opens(pdf_url, max_wait_sec=240):
    """올린 PDF가 인터넷에서 실제로 열릴 때까지 최대 4분 기다립니다."""
    waited = 0
    while waited <= max_wait_sec:
        try:
            r = requests.head(pdf_url, timeout=10, allow_redirects=True)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(10)
        waited += 10
    return False

# ------------------------------------------------------------------------------
# 📡 [솔라피 (Solapi) 발송 엔진] 
# ------------------------------------------------------------------------------
def get_solapi_auth_header(api_key, api_secret):
    date_str = datetime.now().astimezone().isoformat()
    salt = str(uuid.uuid4().hex)
    combined = date_str + salt
    signature = hmac.new(api_secret.encode('utf-8'), combined.encode('utf-8'), hashlib.sha256).hexdigest()
    return f"HMAC-SHA256 apiKey={api_key}, date={date_str}, salt={salt}, signature={signature}"

def send_solapi_admin_alert(now_str, name, product_summary, base_price, discount_amt, final_price):
    try:
        api_key = st.secrets["SOLAPI_API_KEY"]
        api_secret = st.secrets["SOLAPI_API_SECRET"]
        admin_phone = "01038576727"
        short_time = now_str[:16]
        short_prod = product_summary.split('(')[0].strip()
        msg_body = f"{short_time}/{name}/{short_prod}/{base_price}/{final_price}"
        res = requests.post("https://api.solapi.com/messages/v4/send", 
            headers={"Authorization": get_solapi_auth_header(api_key, api_secret), "Content-Type": "application/json"}, 
            json={"message": {"to": admin_phone, "from": admin_phone, "text": msg_body}}
        )
        if res.status_code == 200:
            return True, "알림 발송 완료"
        return False, f"발송 실패: {res.text[:150]}"
    except Exception as e:
        return False, str(e)

def send_solapi_custom_message(to_phone, name, msg_body):
    try:
        api_key = st.secrets["SOLAPI_API_KEY"]
        api_secret = st.secrets["SOLAPI_API_SECRET"]
        res = requests.post("https://api.solapi.com/messages/v4/send", 
            headers={"Authorization": get_solapi_auth_header(api_key, api_secret), "Content-Type": "application/json"}, 
            json={"message": {"to": to_phone.replace("-", ""), "from": "01038576727", "text": msg_body}}
        )
        return (True, "발송 성공") if res.status_code == 200 else (False, f"발송 실패: {res.text}")
    except Exception as e: 
        return False, str(e)

def send_solapi_kakao_first(to_phone, name, link_url, sms_text):
    """카톡(알림톡)을 먼저 보내고, 카톡이 안 되면 솔라피가 문자로 자동 대체 발송합니다.
    카톡 설정값(Secrets)이 없거나 솔라피가 접수를 거절하면 예전처럼 문자로 바로 보냅니다."""
    try:
        pf_id = st.secrets.get("KAKAO_PF_ID", "")
        template_id = st.secrets.get("KAKAO_TEMPLATE_ID", "")
    except Exception:
        pf_id, template_id = "", ""
    if not pf_id or not template_id:
        return send_solapi_custom_message(to_phone, name, sms_text)
    try:
        api_key = st.secrets["SOLAPI_API_KEY"]
        api_secret = st.secrets["SOLAPI_API_SECRET"]
        res = requests.post("https://api.solapi.com/messages/v4/send",
            headers={"Authorization": get_solapi_auth_header(api_key, api_secret), "Content-Type": "application/json"},
            json={"message": {
                "to": to_phone.replace("-", ""),
                "from": "01038576727",
                "kakaoOptions": {
                    "pfId": pf_id,
                    "templateId": template_id,
                    "variables": {"#{이름}": name, "#{링크}": link_url.replace("https://", "", 1).replace("http://", "", 1)}
                }
            }}
        )
        if res.status_code == 200:
            return True, "카톡 발송 접수 (카톡이 안 되면 문자로 자동 대체됩니다)"
        ok, msg = send_solapi_custom_message(to_phone, name, sms_text)
        return ok, f"카톡 접수가 거절되어 문자로 대신 발송: {msg} (사유: {res.text[:100]})"
    except Exception:
        return send_solapi_custom_message(to_phone, name, sms_text)

def send_solapi_kakao_receipt(to_phone, name, product_name, price_text):
    """'접수 완료'를 카톡(알림톡)으로 보냅니다. 카톡이 안 되거나 양식이 아직 준비되지 않았으면 문자로 대신 보냅니다."""
    fallback_sms = f"[사주박사] {name}님, 신청이 정상적으로 접수되었습니다. 신청 상품: {product_name} 진행 상황은 문자로 안내해 드립니다."
    try:
        pf_id = st.secrets.get("KAKAO_PF_ID", "")
        template_id = st.secrets.get("KAKAO_TEMPLATE_ID_RECEIPT", "")
    except Exception:
        pf_id, template_id = "", ""
    if not pf_id or not template_id:
        return send_solapi_custom_message(to_phone, name, fallback_sms)
    try:
        api_key = st.secrets["SOLAPI_API_KEY"]
        api_secret = st.secrets["SOLAPI_API_SECRET"]
        res = requests.post("https://api.solapi.com/messages/v4/send",
            headers={"Authorization": get_solapi_auth_header(api_key, api_secret), "Content-Type": "application/json"},
            json={"message": {
                "to": to_phone.replace("-", ""),
                "from": "01038576727",
                "kakaoOptions": {
                    "pfId": pf_id,
                    "templateId": template_id,
                    "variables": {"#{이름}": name, "#{상품명}": product_name}
                }
            }},
            timeout=10
        )
        return (True, "접수 카톡 발송 접수") if res.status_code == 200 else (False, f"접수 카톡 거절: {res.text[:100]}")
    except Exception as e:
        return False, str(e)

# ------------------------------------------------------------------------------
# 0. 🧮 [패키지 연산 엔진]
# ------------------------------------------------------------------------------

def send_email_with_pdf(to_email, name, product_name, pdf_bytes):
    """고객 이메일로 감명서 PDF를 첨부해 보냅니다. 반환: (성공여부, 안내글)"""
    try:
        import smtplib
        from email.message import EmailMessage
        to_email = str(to_email or "").strip()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", to_email):
            return False, "이메일 주소가 비어 있거나 형식이 올바르지 않습니다."
        sender = st.secrets["GMAIL_ADDRESS"]
        app_pw = str(st.secrets["GMAIL_APP_PASSWORD"]).replace(" ", "")
        msg = EmailMessage()
        msg["Subject"] = f"[사주박사] {name}님의 감명서가 완성되었습니다"
        msg["From"] = f"사주박사 <{sender}>"
        msg["To"] = to_email
        msg.set_content(
            f"{name}님, 안녕하십니까. 사주박사입니다.\n\n"
            f"요청하신 [{product_name}] 감명서가 완성되어 PDF 파일로 첨부해 드립니다.\n\n"
            "※ 이 메일이 보이지 않으면 '스팸함(정크메일함)'도 꼭 확인해 주세요.\n"
            "※ 스팸함에 있다면 '스팸 아님'으로 표시해 주시면 다음부터 편하게 받으실 수 있습니다.\n\n"
            "궁금하신 점은 카카오톡 채널로 문의해 주세요.\n감사합니다.\n사주박사 드림"
        )
        if pdf_bytes:
            msg.add_attachment(pdf_bytes, maintype="application", subtype="pdf", filename=f"{name}_감명서.pdf")
        _errs = []
        for _port, _use_ssl in ((587, False), (465, True)):
            _stage = "접속"
            try:
                if _use_ssl:
                    smtp = smtplib.SMTP_SSL("smtp.gmail.com", _port, timeout=90)
                else:
                    smtp = smtplib.SMTP("smtp.gmail.com", _port, timeout=90)
                    smtp.ehlo()
                    smtp.starttls()
                    smtp.ehlo()
                with smtp:
                    _stage = "로그인"
                    smtp.login(sender, app_pw)
                    _stage = "발송"
                    smtp.send_message(msg)
                return True, f"이메일 발송 완료 ({to_email})"
            except Exception as _e:
                _errs.append(f"{_port}번 길({_stage} 단계): {_e}")
        raise Exception(" / ".join(_errs))
    except Exception as e:
        return False, f"이메일 발송 실패: {e}"

def calculate_package_price(selected_products):
    if not selected_products: return 0, 0, 0, 0, 0
    total_original = 0
    total_chuseok = 0
    for item in selected_products:
        prices = re.findall(r'([\d,]+)원', item)
        if len(prices) >= 2:
            total_original += int(prices[0].replace(',', ''))
            total_chuseok += int(prices[1].replace(',', ''))

    # 🎁 패키지(2개 이상) 추가 할인: 개수 기준과 금액 기준 중 더 유리한 쪽 적용
    n = len(selected_products)
    if n >= 4:
        count_based_pct = 20
    elif n == 3:
        count_based_pct = 15
    elif n == 2:
        count_based_pct = 10
    else:
        count_based_pct = 0

    if total_chuseok >= 100000:
        amount_based_pct = 20
    elif total_chuseok >= 50000:
        amount_based_pct = 10
    else:
        amount_based_pct = 0

    extra_discount_pct = max(count_based_pct, amount_based_pct)
    final_price = int(total_chuseok * (1 - extra_discount_pct / 100))

    total_rate_pct = int(((total_original - final_price) / total_original) * 100) if total_original > 0 else 0
    return total_original, total_chuseok, extra_discount_pct, total_rate_pct, final_price

# ------------------------------------------------------------------------------
# 🎯 [자동화 마케팅 메시지 제네레이터]
# ------------------------------------------------------------------------------
def generate_smart_marketing_text(row, view_url):
    name = row.get('name', '고객')
    product = row.get('u_product', '')

    # 상품명을 상품 개수와 무관하게 정확히 추출 (괄호 자르기보다 '+' 분리를 먼저 수행)
    raw_items = [p.strip() for p in product.split('+') if p.strip()]
    clean_items = [re.sub(r'^\d-\d\.\s*', '', item).split('(')[0].strip() for item in raw_items]
    clean_items = [c for c in clean_items if c]
    if len(clean_items) >= 2:
        clean_product = f"{clean_items[0]} 외 {len(clean_items)-1}건"
    else:
        clean_product = clean_items[0] if clean_items else "감명서"

    msg = f"💌 {name}님, [{clean_product}] 감명서가 완성되었습니다.\n\n"
    msg += f"🔗 감명서 확인하기: {view_url}\n"
    msg += "(우측 상단 'PDF 다운로드' 버튼을 누르시면 저장하실 수 있습니다.)\n\n"
    msg += "🔮사주박사🔮를 찾아주셔서 감사합니다."
    return msg

# ------------------------------------------------------------------------------
# 1. 📱 [고객 모바일 접수 화면]
# ------------------------------------------------------------------------------
def render_customer_order_form():
    ensure_db_table_exists()

    # 🎁 카카오 채널 쿠폰 자동 채우기: URL의 ?serial=쿠폰번호 를 감지해서 미리 입력해둠
    _serial_from_url = get_safe_query_param("serial")
    if _serial_from_url and "order_coupon_code" not in st.session_state:
        st.session_state["order_coupon_code"] = _serial_from_url
    # 🔧 임시 점검: 주소에 dbg=1 이 있으면 받은 값의 이름을 화면에 보여 줌 (시험 끝나면 삭제)
    if get_safe_query_param("dbg") == "1":
        try:
            st.warning("받은 주소 값: " + str(dict(st.query_params)))
        except Exception:
            pass

    # 🎯 특정 상품 바로가기: URL의 ?product=1-4 등을 감지해서 대제목/소제목을 미리 선택해둠
    _product_from_url = get_safe_query_param("product")
    if _product_from_url and f"order_chk_url_applied_{_product_from_url}" not in st.session_state:
        _matched_products = [p for p in U_PRODUCT_LIST if p.startswith(f"{_product_from_url}.")]
        if _matched_products:
            st.session_state[f"order_chk_{_matched_products[0]}"] = True
        st.session_state[f"order_chk_url_applied_{_product_from_url}"] = True

    EVENT_TITLE = "🎊 2027년 새해맞이 특가! 🎊"
    EVENT_DESC_1 = "한 해를 따뜻하게 마무리하고<br>새해를 맞이하시라는 마음으로,<br><b style='letter-spacing:-0.3px;'>전 상품 50% 특별 할인</b>을 진행합니다."
    EVENT_DESC_2 = "(※ 2개 이상 선택 시 최대 20% 패키지 할인!)"

    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Gowun+Dodum&family=Nanum+Myeongjo:wght@700&family=Nanum+Pen+Script&display=swap');
        .mobile-box { max-width: 480px; margin: 0 auto; background: #FFFFFF; border: 3px solid #1A237E; border-radius: 15px; padding: 20px; }
        .m-title { font-family: 'Nanum Pen Script', cursive; font-size: 38px; color: #1A237E; text-align: center; margin-bottom: 20px; border-bottom: 2px dashed #1A237E; padding-bottom: 10px; }
        .guide-box { background: #FCFCFD; border: 2px solid #3F51B5; border-radius: 12px; padding: 22px; margin-top: 15px; line-height: 1.8; color: #2D3748; font-family: 'Gowun Dodum', sans-serif; box-shadow: 0 4px 12px rgba(0,0,0,0.05); }
        .pay-title { font-size: 20px; font-weight: bold; color: #1A237E; text-align: center; margin-bottom: 12px; }
        .bank-info-box { font-family: 'Nanum Myeongjo', serif; background: #F4F6F9; padding: 14px; border-radius: 8px; border-left: 4px solid #1A237E; font-size: 16px; line-height: 1.9; margin: 12px 0; }
        .share-card { background: #FFFDF5; border: 1.5px solid #FFE082; border-radius: 12px; padding: 20px; font-family: 'Gowun Dodum', sans-serif; font-size: 16px; line-height: 1.8; color: #2D3748; }
        .promo-banner { background: #FFF3E0; border: 2px solid #FF9800; border-radius: 12px; padding: 15px; margin-bottom: 20px; text-align: center; font-family: 'Gowun Dodum', sans-serif; box-shadow: 0 4px 12px rgba(0,0,0,0.08); }
        .promo-banner, .promo-banner * { word-break: keep-all !important; overflow-wrap: normal !important; text-wrap: balance; }
        [data-testid="stAlert"] p, [data-testid="stAlert"] { word-break: keep-all !important; overflow-wrap: normal !important; }
        .guide-box, .share-card, .guide-box *, .share-card * { word-break: keep-all !important; overflow-wrap: normal !important; }
    </style>
    """, unsafe_allow_html=True)
    
    page_title = "🔮사주박사 신청완료🔮" if "submitted_order" in st.session_state else "🔮사주박사 신청서🔮"
    st.markdown(f"<div class='m-title'>{page_title}</div>", unsafe_allow_html=True)
    
    if "submitted_order" in st.session_state:
        ord_info = st.session_state["submitted_order"]

        # 🧹 신청자 개인정보 흔적 지우기 (이름·연락처·생년월일·고민 글 등)
        for _k in [k for k in list(st.session_state.keys()) if k.startswith("order_")]:
            try:
                del st.session_state[_k]
            except Exception:
                pass
        if ord_info["discount_amt"] > 0:
            price_display = f"<s style='color:#757575;'>{ord_info['total_raw']:,}원</s> ➡️ <b style='color:#D50000; font-size:18px;'>{ord_info['final_price']:,}원</b> <span style='color:#2E7D32; font-size:13px; font-weight:bold;'>({ord_info['rate_pct']}% 특가)</span>"
        else:
            price_display = f"<b style='font-size:17px;'>{ord_info['final_price']:,}원</b>"

        st.markdown(f"""
<div class='guide-box'>
<div class='pay-title'>[ 🌸 신청 접수 완료 ! 🌸 ]</div>
<b style='color:#1A237E; font-size:17px;'>{ord_info['name']}</b>님, 소중한 인연에 감사합니다! <br>
<b>"{ord_info['product_desc']}"</b> 접수가 완료되었습니다.<br><br>
{"무료 이벤트 상품이라 <b>입금 없이</b> 접수되었어요. 곧바로 정성껏 사주풀이하여 보내 드릴게요~ 💕" if ord_info['final_price'] == 0 else "아래 계좌로 <b>🥰복비</b>를 입금해 주시면 입금확인 후 곧바로 정성껏 사주풀이하여 바로 받아 보실 수 있어용~ 💕"}
</div>
""", unsafe_allow_html=True)

        display_price_1line = price_display.replace("특가 할인", "특가")

        if ord_info['final_price'] > 0:
          st.markdown(f"""
<div style='background-color: #F8F9FA; border: 1px solid #E0E0E0; border-radius: 12px; padding: 20px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); margin-top: 15px;'>
<div style='font-size: 15.5px; line-height: 1.8; color: #31333F; letter-spacing: -0.5px;'>
💳 <b>국민은행  231402-04-133221</b><br>
👤 <b>예금주: 이 * 호</b><br>
<div style='white-space: nowrap;'>💰 <b>복비:</b> <span style='color: #E53935; font-weight: bold;'>{display_price_1line}</span></div>
</div>
<button onclick="navigator.clipboard.writeText('23140204133221'); this.innerText='✅ 복사 완료!'; setTimeout(()=>{{this.innerText='📋 계좌번호 복사하기'}}, 2000);" style='width:100%; margin-top:12px; padding:12px; background-color:#1A237E; color:white; border:none; border-radius:8px; font-weight:bold; font-size:14.5px; cursor:pointer;'>📋 계좌번호 복사하기</button>
<hr style='border: 0; border-top: 1px dashed #BDBDBD; margin: 15px 0;'>
<div style='text-align: center; color: #E53935; font-weight: bold; font-size: 13.5px; margin-bottom: 12px;'>
※ 신청자 이름과 입금자 이름이 다르면<br>반드시 아래 "카톡 채팅"으로 알려주세요!
</div>
<a href='{KAKAO_CHAT_URL}' target='_blank' style='text-decoration:none;'>
<div style='background-color:#FEE500; color:#191919; text-align:center; padding:12px 15px; border-radius:8px; font-weight:bold; font-size:14.5px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); width: 100%;'>
💬 사주박사 카톡 1:1 채팅 문의하기
</div>
</a>
</div>
""", unsafe_allow_html=True)

        st.markdown("<div style='height: 15px;'></div>", unsafe_allow_html=True)
        st.markdown("""
<style>
div.stButton > button { background-color: #4CAF50 !important; color: #FFFFFF !important; border: 1px solid #388E3C !important; font-weight: bold !important; border-radius: 8px !important; }
div.stButton > button:hover, div.stButton > button:active { background-color: #388E3C !important; color: #FFFFFF !important; }
</style>
""", unsafe_allow_html=True)

        if st.button("➕ 새로운 사주풀이 추가 신청하기", use_container_width=True):
            del st.session_state["submitted_order"]
            st.rerun()

        ref_order_link = f"{BASE_URL}/?mode=order&ref={ord_info['order_id']}"
        from urllib.parse import quote
        share_msg_plain = f"'사주박사' 알아? 카톡 채널 친구 추가하면 할인 쿠폰 준대! 너도 한번 봐봐 ㅎㅎ💥🎉\n\n👇 아래 링크에서 채널만 추가해봐!\n{KAKAO_CHANNEL_ADD_URL}"
        share_msg = quote(share_msg_plain, safe="")
        import json as _json
        _js_msg = _json.dumps(share_msg_plain)

        st.components.v1.html(f"""
<div style='background-color: #FFFDF5; border: 1.5px solid #FFE082; border-radius: 12px; padding: 20px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); margin-top: 20px; margin-bottom: 20px; font-family: sans-serif;'>
<div style='text-align: center; margin-bottom: 12px;'>
<span style='font-size: 17px; font-weight: bold; color: #E53935;'>🎁 [ Win-Win 친구 소개 이벤트 ]</span>
</div>
<div style='font-size: 14.5px; color: #31333F; line-height: 1.6; text-align: center; margin-bottom: 15px;'>
친구에게 [사주박사]를 소개해 주세요! <br> 친구가 카톡 채널을 추가하고 신청서에 <br> 소개해 주신 분 성함(또는 카톡 이름)을 적으면 <br> <b>두 분 모두 5,500원 쿠폰</b>을 드려요! 💥🎉
</div>
<div id="kbtn" onclick="shareKakao()" style='display:block; cursor:pointer; background-color:#FEE500; color:#191919; text-align:center; padding:14px 20px; border-radius:10px; font-weight:bold; font-size:15px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); width: 100%; box-sizing:border-box;'>
🟡 친구에게 카톡 보내기 (문구 자동 복사)
</div>
<div id="kmsg" style='text-align:center; font-size:13px; color:#555; margin-top:8px;'></div>
<div style='text-align:center; margin-top:8px;'>
<a href="sms:?&body={share_msg}" style='font-size:13px; color:#777;'>문자로 보내기</a>
</div>
</div>
<script>
function shareKakao() {{
  var msg = {_js_msg};
  var ta = document.createElement('textarea');
  ta.value = msg; document.body.appendChild(ta); ta.select();
  var ok = false;
  try {{ ok = document.execCommand('copy'); }} catch(e) {{}}
  document.body.removeChild(ta);
  document.getElementById('kmsg').innerText = ok ? '✅ 문구가 복사되었어요! 카톡 대화창에 붙여넣기 하세요.' : '⚠️ 아래 글을 복사해서 붙여 넣어 주세요.';
  setTimeout(function() {{ window.location.href = 'kakaotalk://launch'; }}, 700);
}}
</script>
""", height=260)
        st.caption("📋 컴퓨터이거나 문자 앱이 열리지 않으면, 아래 글 오른쪽 위의 복사 버튼을 눌러 카톡에 붙여 넣으세요.")
        st.code(share_msg_plain, language=None)
        return

    st.markdown(f"""
    <div class='promo-banner'>
        <b style='color:#E65100; font-size:17px; letter-spacing:-0.5px;'>{EVENT_TITLE}</b><br>
        <div style='height: 6px;'></div>
        <span style='color:#424242; font-size:14px; line-height: 1.5; letter-spacing:-0.4px;'>
            {EVENT_DESC_1}
        </span><br>
        <span style='color:#1A237E; font-size:12px; font-weight:bold; letter-spacing:-0.6px; white-space:nowrap;'>
            {EVENT_DESC_2}
        </span>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <style>
    div[data-testid="stSelectbox"] label p { font-size: 17px !important; font-weight: 900 !important; color: #1A237E !important; }
    div[data-testid="stSelectbox"] div[data-baseweb="select"] * { font-size: 16px !important; font-weight: 800 !important; }
    div[data-testid="stRadio"] { margin-left: 14px !important; padding-left: 10px !important; border-left: 3px solid #C5CAE9 !important; }
    </style>
    """, unsafe_allow_html=True)

    st.success("🛍️ **1. 상품 선택**  \n(여러 상품을 선택하면 할인 적용됨)")
    MAIN_CATEGORIES = {
        "1. 사주팔자와 운세 풀이 (개인)": "1-",
        "2. 테마별 특성화 풀이": "2-",
        "3. 결혼·재혼운 (궁합) 풀이": "3-",
        "4. 이름 풀이 및 짓기": "4-",
    }

    def format_product_name(item):
        if " (" in item:
            formatted = item.replace(" (", "  \n(")
            formatted = formatted.replace("➡️", ") ➡️ ")
            if formatted.endswith(")"): formatted = formatted[:-1]
            return formatted
        return item

    selected_products = []
    for cat_name, prefix in MAIN_CATEGORIES.items():
        cat_items = [item for item in U_PRODUCT_LIST if item.startswith(prefix)]
        with st.expander(f"📂 {cat_name}", expanded=(prefix == "1-")):
            for item in cat_items:
                if st.checkbox(format_product_name(item), key=f"order_chk_{item}"):
                    selected_products.append(item)
            # 12월에는 1-2 풀이가 새해 운세로 나간다는 안내
            if prefix == "1-" and datetime.now(pytz.timezone('Asia/Seoul')).month == 12:
                _ny = datetime.now(pytz.timezone('Asia/Seoul')).year + 1
                st.caption(f"📌 12월에 신청하시는 '올해 운세'는  \n**{_ny}년 새해 운세**로 풀이해 드립니다.")

    def sync_partner_gender_order():
        u_val = st.session_state.get('order_gender', '여성')
        st.session_state['order_f_gender'] = '남성' if u_val == '여성' else '여성'

    def sync_user_gender_order():
        f_val = st.session_state.get('order_f_gender', '남성')
        st.session_state['order_gender'] = '여성' if f_val == '남성' else '남성'

    is_couple_product = any(item.startswith("3-") for item in selected_products)

    st.info("👤 **2. 신청자 정보**")
    # 무료 사주보기에서 넘어온 입력값을 미리 채움 (처음 한 번만, 손님이 고칠 수 있음)
    if not st.session_state.get("order_prefilled"):
        st.session_state["order_prefilled"] = True
        _pf = {"order_name": "n", "order_gender": "g", "order_marital": "mr", "order_u_cal": "cal",
               "order_b_year": "y", "order_b_month": "m", "order_b_day": "d", "order_b_time": "t"}
        _allowed = {"order_gender": ["여성", "남성"],
                    "order_marital": ["미혼", "기혼", "돌싱", "선택 없음"],
                    "order_u_cal": ["양력", "음력 평달", "음력 윤달"],
                    "order_b_time": TIME_OPTIONS}
        for _k, _p in _pf.items():
            _v = get_safe_query_param(_p)
            if not _v:
                continue
            if _k in _allowed and _v not in _allowed[_k]:
                continue
            if _k not in st.session_state:
                st.session_state[_k] = _v
    name = st.text_input("이름 :red[(필수)]", placeholder="이름을 입력하세요", key="order_name")
    def _format_phone_on_enter():
        raw = st.session_state.get("order_phone", "")
        digits = re.sub(r'\D', '', raw or '')
        if len(digits) == 11 and digits.startswith('010'):
            st.session_state["order_phone"] = f"{digits[:3]}-{digits[3:7]}-{digits[7:]}"

    phone_input = st.text_input(
        "휴대폰 번호 :red[(필수)]", max_chars=13, placeholder="예) 010-1234-5678",
        key="order_phone", on_change=_format_phone_on_enter
    )
    _digits = re.sub(r'\D', '', phone_input or '')
    phone_full = f"{_digits[:3]}-{_digits[3:7]}-{_digits[7:]}" if (len(_digits) == 11 and _digits.startswith('010')) else None
    if phone_input:
        if phone_full:
            st.caption("⚠️ 본인의 핸드폰 번호가 맞는지 확인해 주세요.")
        else:
            st.caption("⚠️ 010으로 시작하는 숫자 11자리를 입력해 주세요. (예: 010-1234-5678)")

    memo_info = st.text_input("이메일 (선택)", placeholder="예: cy1234@example.com", key="order_email")
    st.caption("📧 감명서를 PDF 파일로도 받아보고 싶으신 분만 적어 주세요. 선택 사항이며, 감명서 발송 외에는 사용하지 않습니다.")

    c_g, c_m, c_c = st.columns(3)
    with c_g: gender = st.selectbox("성별", ["여성", "남성"], key="order_gender", on_change=sync_partner_gender_order)
    with c_m: marital = st.selectbox("결혼유무", ["미혼", "기혼", "돌싱", "선택 없음"], key="order_marital",
                                     format_func=lambda x: {"미혼": "미혼", "기혼": "기혼 (사실혼·별거 포함)", "돌싱": "돌싱 (이혼·사별)"}.get(x, x))
    with c_c: u_cal = st.selectbox("양/음력", ["양력", "음력 평달", "음력 윤달"], key="order_u_cal")

    c_y, c_mo, c_d = st.columns(3)
    with c_y: b_year = st.text_input("생년:red[(필수)]", max_chars=4, placeholder=("1995" if gender == "남성" else "2000"), key="order_b_year")
    with c_mo: b_month = st.text_input("월:red[(필수)]", max_chars=2, placeholder="06", key="order_b_month")
    with c_d: b_day = st.text_input("일:red[(필수)]", max_chars=2, placeholder="15", key="order_b_day")
    b_time = st.selectbox("태어난 시간", TIME_OPTIONS, key="order_b_time")

    f_name, f_marital, f_cal, f_t = "", "", "", "시간 모름"
    f_y, f_m, f_d = "", "", ""
    if "order_f_gender" not in st.session_state:
        st.session_state["order_f_gender"] = "남성"
    f_gender = st.session_state["order_f_gender"]

    p_tackil_purpose = "이사"
    p_moving_start = date.today()
    p_moving_end = date.today() + timedelta(days=30)
    p_partner_birth = None

    is_tackil_moving = any(item.startswith("2-6.") for item in selected_products)
    is_tackil_opening = any(item.startswith("2-7.") for item in selected_products)

    if is_tackil_moving or is_tackil_opening:
        p_tackil_purpose = "이사" if is_tackil_moving else "개업"
        st.info("🗓️ **택일 상세 정보 (필수)**")
        col_start, col_end = st.columns(2)
        p_moving_start = col_start.date_input("희망 시작일", key="order_moving_start")
        p_moving_end = col_end.date_input("희망 종료일", key="order_moving_end")
        p_partner_birth = st.date_input(
            "함께 입주하는 배우자 생년월일 (선택)" if is_tackil_moving else "함께 개업하는 배우자·동업자 생년월일 (선택)",
            value=None, min_value=date(1920, 1, 1), max_value=date.today(), key="order_partner_birth")

    if is_couple_product:
        st.error("👩‍❤️‍👨 **3. 상대방 정보 (궁합 및 택일용 필수)**")
        f_name = st.text_input("상대방 이름 :red[(필수)]", placeholder="이름을 입력하세요", key="order_f_name")
        f_c_g, f_c_m, f_c_c = st.columns(3)
        with f_c_g:
            f_gender = st.selectbox("상대방 성별", ["남성", "여성"], key="order_f_gender", on_change=sync_user_gender_order)
        with f_c_m: f_marital = st.selectbox("상대방 결혼유무", ["미혼", "기혼", "돌싱", "선택 없음"], key="order_f_marital",
                                             format_func=lambda x: {"미혼": "미혼", "기혼": "기혼 (사실혼·별거 포함)", "돌싱": "돌싱 (이혼·사별)"}.get(x, x))
        with f_c_c: f_cal = st.selectbox("상대방 양/음력", ["양력", "음력 평달", "음력 윤달"], key="order_f_cal")
        f_c_y, f_c_mo, f_c_d = st.columns(3)
        with f_c_y: f_y = st.text_input("상대방 생년:red[(필수)]", max_chars=4, placeholder=("1995" if f_gender == "남성" else "2000"), key="order_f_y")
        with f_c_mo: f_m = st.text_input("상대방 월:red[(필수)]", max_chars=2, placeholder="06", key="order_f_m")
        with f_c_d: f_d = st.text_input("상대방 일:red[(필수)]", max_chars=2, placeholder="15", key="order_f_d")
        f_t = st.selectbox("상대방 태어난 시간", TIME_OPTIONS, key="order_f_t")

    # ── 4번 상품(이름 풀이·바꾸기·짓기)일 때만: 성씨·이름 한자 받기
    need_cur_name = any(i.startswith(("4-1", "4-2")) for i in selected_products)
    need_new_opt = any(i.startswith(("4-2", "4-3")) for i in selected_products)
    is_baby = any(i.startswith("4-3") for i in selected_products)
    is_naming = need_cur_name or need_new_opt
    naming_pre, naming_ok = {}, True
    if is_naming:
        import naming_ui
        _neng = naming_ui.get_neng()
        st.error("✍️ **이름 정보 (필수)** — 한글로 입력하면 한자 목록이 나옵니다. 목록에서 골라 주세요.")
        st.caption("정확한 한자는 가족관계증명서(호적)에서 확인하실 수 있습니다.")
        _sur = naming_ui.pick_surname(_neng, "성씨 (한글)", "order_nm_s1")
        if _sur:
            naming_pre['sur'] = {'r': _sur['r'], 'h': _sur['h']}
        else:
            naming_ok = False
        if st.checkbox("어머니 성씨도 이어 붙이기 (예: 김이○○)" if is_baby else "성씨를 두 개 이어 씁니다 (예: 김이○○ 의 '김이')", key="order_nm_two"):
            _sur2 = naming_ui.pick_surname(_neng, "이어 붙일 성씨 (한글)", "order_nm_s2")
            if _sur2:
                naming_pre['sur2'] = {'r': _sur2['r'], 'h': _sur2['h']}
            else:
                naming_ok = False
        if need_cur_name:
            st.markdown("**현재 이름** (성씨를 뺀 이름 글자)")
            _cn = st.radio("현재 이름 글자 수", [2, 1], format_func=lambda n: "두 글자 (예: 수연)" if n == 2 else "한 글자 (예: 솔)", horizontal=True, key="order_nm_curn")
            _a = naming_ui.pick_hanja(_neng, "이름 첫 글자 (한글)", "order_nm_c1")
            _b = naming_ui.pick_hanja(_neng, "이름 둘째 글자 (한글)", "order_nm_c2") if _cn == 2 else None
            naming_pre['n_cur'] = _cn
            if _a and (_cn == 1 or _b):
                naming_pre['cur'] = [{'r': _a['r'], 'h': _a['h']}] + ([{'r': _b['r'], 'h': _b['h']}] if _b else [])
            else:
                naming_ok = False
        if need_new_opt:
            st.markdown("**새 이름 조건**")
            if is_baby:
                naming_pre['n_new'] = st.radio("이름 글자 수", [2, 1], format_func=lambda n: "두 글자 (예: 수연)" if n == 2 else "한 글자 외자 (예: 호)", horizontal=True, key="order_nm_newn")
                naming_pre['script'] = st.radio("이름 표기", ["한자 이름", "한글 이름"], horizontal=True, key="order_nm_script")
            else:
                naming_pre['n_new'] = naming_pre.get('n_cur', 2)   # 이름 바꾸기: 현재 이름과 같은 글자 수
            if st.checkbox("돌림자가 있습니다", key="order_nm_dol"):
                naming_pre['dol_pos'] = st.radio("돌림자 위치", ["가운데 글자", "마지막 글자"], horizontal=True, key="order_nm_dolpos")
                _d = naming_ui.pick_hanja(_neng, "돌림자 (한글 한 글자)", "order_nm_dolch")
                if _d:
                    naming_pre['dol'] = {'r': _d['r'], 'h': _d['h']}
                else:
                    naming_ok = False

    st.markdown("<div style='height:15px;'></div>", unsafe_allow_html=True)
    st.markdown("""
    <div style='background: #F4F6F9; border-radius: 12px; padding: 20px; border-left: 4px solid #FFCA28; margin-bottom: 15px;'>
        <b style='color:#1A237E; font-size: 16px;'>💡 [ 사주박사 1:1 비밀상담소 ]</b>
        <p style='font-size: 14px; color: #424242; line-height: 1.7; margin-top: 8px; margin-bottom: 0;'>
        혼자 끙끙 앓지 말고, 답답한 고민들을<br> 솔직하게 털어놓아 보세요.<br>
        명리학적 원인 분석과 함께 <br><b>'명쾌한 솔루션'</b>을 알려 드릴게요!
        </p>
    </div>
    """, unsafe_allow_html=True)

    _concern_examples = {
        "1-1": "제 사주에서 가장 눈여겨봐야 할 부분이 궁금해요",
        "1-2": "올해 안에 큰 변화가 있을까요?",
        "1-3": "이번 달에 중요한 결정을 내려도 될까요?",
        "1-4": "이번 주에 중요한 약속을 잡아도 될까요?",
        "2-1": "올해 재물이 들어오는지 나가는지 궁금해요",
        "2-2": "좋은 인연이 언제쯤 생길까요?",
        "2-3": "원하는 곳에 합격할 수 있을까요?",
        "2-4": "지금 이직을 해도 괜찮을까요?",
        "2-5": "요즘 건강이 안 좋은데 언제쯤 나아질까요?",
        "2-6": "이사하기 좋은 시기가 언제인가요?",
        "2-7": "가게를 열기 좋은 날짜가 언제인가요?",
        "3-1": "이 사람과 잘 맞을지 궁금해요",
        "3-2": "저희 결혼식 날짜로 좋은 날이 언제인가요?",
        "3-3": "아이를 가지기 좋은 시기가 언제인가요?",
        "4-1": "지금 이름이 제 사주와 잘 맞는지 궁금해요",
        "4-2": "이름을 바꾸면 달라질 점이 궁금해요",
        "4-3": "아기 이름을 지을 때 가장 신경 쓰고 싶은 점이 있어요",
    }
    _matched_examples = []
    for _item in selected_products:
        for _code, _ex in _concern_examples.items():
            if _item.startswith(_code) and _ex not in _matched_examples:
                _matched_examples.append(_ex)
                break
    if _matched_examples:
        _placeholder_text = "예) " + " / ".join(_matched_examples[:2])
    else:
        _placeholder_text = "속상한 일이나 궁금한 점을 자유롭게 적어 주세요."

    user_concern = st.text_area("✍️ 고민 상담 Q&A (선택)", height=100, max_chars=500, placeholder=_placeholder_text, key="order_user_concern")

    st.caption("🎁 카카오 쿠폰 화면에서 [쿠폰번호 복사하기]를 누른 뒤, 아래 칸에 붙여 넣어 주세요.")
    coupon_code = st.text_input("🎁 할인 쿠폰 번호 (선택, 카카오톡 발급)", placeholder="복사한 쿠폰 번호를 붙여 넣어 주세요", key="order_coupon_code")

    referrer_name = st.text_input("🎁 소개해 주신 분 (선택, 성함 또는 카톡 이름)", placeholder="친구 소개로 오셨다면 소개해 주신 분 이름을 적어 주세요", key="order_referrer")

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
    agree = st.checkbox("개인정보 수집 및 사주풀이 서비스 제공에 동의합니다. :red[(필수)]", key="order_agree")
    agree_marketing = st.checkbox("이벤트, 할인 등 마케팅 정보 문자 수신에 동의합니다. (선택)", key="order_agree_marketing")
    submitted = st.button("🏮 사주풀이 신청하기 ", type="primary", use_container_width=True)

    if submitted:
        inflow_code = "직접접속"
        try:
            src_val = st.query_params.get("src", "")
            if src_val == "insta": inflow_code = "인스타그램"
            elif src_val == "x" or src_val == "twitter": inflow_code = "트위터(X)"
            elif src_val == "kmong": inflow_code = "크몽"
        except: pass

        final_concern = f"[{inflow_code}] {user_concern}" if inflow_code != "직접접속" else user_concern
        meta_data = {}
        if is_tackil_moving or is_tackil_opening:
            meta_data['tackil_purpose'] = p_tackil_purpose
            meta_data['moving_start'] = p_moving_start.isoformat()
            meta_data['moving_end'] = p_moving_end.isoformat()
            if p_partner_birth:
                meta_data['partner_birth'] = p_partner_birth.isoformat()
        if coupon_code and coupon_code.strip():
            meta_data['coupon_code'] = coupon_code.strip()
        if referrer_name and referrer_name.strip():
            meta_data['referrer'] = referrer_name.strip()
        if is_naming:
            if not naming_ok:
                st.error("🚨 이름 정보(성씨·이름 한자)를 모두 골라 주세요.")
                return
            meta_data['naming'] = naming_pre

        if meta_data:
            final_concern += f"\n\n---META_START---\n{json.dumps(meta_data)}\n---META_END---"

        if not phone_full:
            st.error("🚨 휴대폰 번호를 010으로 시작하는 숫자 11자리로 입력해 주세요. (예: 01012345678)")
            return

        _missing = []
        if not selected_products: _missing.append("상품 선택")
        if not name.strip(): _missing.append("이름")
        if not b_year.isdigit(): _missing.append("생년")
        if not agree: _missing.append("개인정보 동의")
        if _missing:
            st.error("🚨 다음 항목을 확인해 주세요: " + ", ".join(_missing))
            return

        if not (b_month.isdigit() and 1 <= int(b_month) <= 12 and b_day.isdigit() and 1 <= int(b_day) <= 31):
            st.error("🚨 생년월일의 월(MM)과 일(DD)을 숫자로 입력해 주세요. (예: 월 06, 일 15)")
            return

        try:
            kst_today = datetime.now(pytz.timezone('Asia/Seoul')).date()
            birth_y = int(b_year)
            birth_m = int(b_month) if b_month.isdigit() else 1
            birth_d = int(b_day) if b_day.isdigit() else 1
            calc_age = kst_today.year - birth_y - ((kst_today.month, kst_today.day) < (birth_m, birth_d))
        except Exception:
            calc_age = 99

        if calc_age < 14:
            st.error("🚨 만 14세 미만은 법정대리인의 동의 없이 서비스를 이용하실 수 없습니다. 카카오 채팅으로 문의해 주세요.")
            return

        calc_result = calculate_package_price(selected_products)
        total_original, total_chuseok, pkg_rate_pct, total_rate_pct, final_price = calc_result
        discount_amt = total_original - final_price
        effective_rate = total_rate_pct if total_original > 0 else 0
        base_price_to_show = total_original

        db_product_codes = " + ".join(selected_products)
        clean_ui_names = [re.sub(r'\d-\d\.\s*', '', PRODUCT_MAP.get(p, p)) for p in selected_products]
        ui_product_desc = " + ".join(clean_ui_names) + f" ({final_price:,}원)"
        order_id = str(uuid.uuid4())[:8]

        kst = pytz.timezone('Asia/Seoul')
        now_str = datetime.now(kst).strftime('%Y-%m-%d %H:%M:%S')

        supply_amount_calc = round(final_price / 1.1)
        vat_amount_calc = final_price - supply_amount_calc

        if "음력" in u_cal:
            from korean_lunar_calendar import KoreanLunarCalendar as _KLC
            if not _KLC().setLunarDate(int(b_year), int(b_month), int(b_day), "윤달" in u_cal):
                st.error(f"⚠️ 음력 {int(b_year)}년 {int(b_month)}월 {int(b_day)}일({'윤달' if '윤달' in u_cal else '평달'})은 달력에 없는 날짜입니다. 평달/윤달 선택과 날짜를 다시 확인해 주세요.")
                st.stop()

        insert_result = get_supabase_client().table("orders").insert({
            "order_id": order_id, "created_at": now_str, "phone": phone_full, "email": memo_info,
            "name": name.strip(), "gender": gender, "marital": marital, "u_cal": u_cal,
            "b_year": int(b_year), "b_month": int(b_month), "b_day": int(b_day), "b_time": b_time,
            "u_product": db_product_codes, "f_name": f_name, "f_gender": f_gender, "f_marital": f_marital,
            "f_cal": f_cal, "f_y": f_y if f_y else 0, "f_m": f_m if f_m else 0, "f_d": f_d if f_d else 0,
            "f_t": f_t, "user_concern": final_concern, "status": "입금대기", "result_html": "",
            "final_price": final_price, "supply_amount": supply_amount_calc, "vat_amount": vat_amount_calc,
            "marketing_agree": agree_marketing,
        }).execute()

        _alert_ok, _alert_msg = send_solapi_admin_alert(now_str, name.strip(), ui_product_desc, base_price_to_show, discount_amt, final_price)
        if not _alert_ok:
            st.toast(f"⚠️ 관리자 알림 발송 실패: {_alert_msg}")

        # 신청자에게 '접수 완료' 카톡 발송 (설정이 없으면 조용히 건너뜀)
        send_solapi_kakao_receipt(phone_full, name.strip(), " + ".join(clean_ui_names), f"{final_price:,}원")

        # 신청자에게 '입금 안내' 문자 발송 (화면을 닫아도 계좌를 알 수 있도록)
        _pay_msg = (f"[사주박사] {name.strip()}님, 신청해 주셔서 감사합니다.\n\n"
                    f"복비 {final_price:,}원을 아래 계좌로 입금해 주시면 확인 후 바로 풀이를 시작합니다.\n\n"
                    f"💳 국민은행 231402-04-133221 (예금주 이*호)\n\n"
                    f"입금자명이 신청자 이름과 다르면 카톡 채팅으로 알려 주세요.")
        if final_price > 0:
            _pay_ok, _pay_res = send_solapi_custom_message(phone_full, name.strip(), _pay_msg)
            if not _pay_ok:
                st.toast(f"⚠️ 입금 안내 문자 발송 실패: {_pay_res}")

        st.session_state["submitted_order"] = {
            "order_id": order_id,
            "name": name.strip(),
            "product_desc": ui_product_desc,
            "total_raw": base_price_to_show,
            "discount_amt": discount_amt,
            "rate_pct": effective_rate,
            "final_price": final_price
        }
        st.rerun()
# ------------------------------------------------------------------------------
# 2. 👑 [박사님 전용 중앙 통제실 - 3단 서랍장 SPA 로직]
# ------------------------------------------------------------------------------
def render_admin_panel():
    ensure_db_table_exists()
    st.markdown("""
    <style>
        [data-testid="stExpander"] { background-color: #FAFAFC !important; border: 1px solid #E0E7FF !important; border-radius: 12px !important; box-shadow: 0 4px 10px rgba(0,0,0,0.03) !important; margin-bottom: 18px !important; }
        [data-testid="stExpander"] details summary { background-color: #EDF2F9 !important; color: #1E293B !important; font-size: 16px !important; font-weight: 800 !important; border-radius: 12px !important; padding: 10px 15px !important; }
        [data-testid="stExpander"] details[open] summary { border-radius: 12px 12px 0 0 !important; border-bottom: 1.5px dashed #CBD5E1 !important; }
    </style>
    """, unsafe_allow_html=True)

    with st.sidebar:
        st.markdown("<h3 style='text-align:center;'>👑 관리자 로그인</h3>", unsafe_allow_html=True)
        pwd = st.text_input("관리자 비밀번호", type="password", key="admin_pwd_input")
        
    admin_pwd = st.secrets.get("ADMIN_PASSWORD") if hasattr(st, "secrets") else None
    if not admin_pwd:
        st.error("🚨 관리자 비밀번호가 설정되지 않았습니다. Streamlit Secrets에 ADMIN_PASSWORD를 등록해주세요.")
    elif pwd == admin_pwd:
        st.session_state['admin_logged_in'] = True
    if not st.session_state.get('admin_logged_in', False):
        st.info("👈 좌측 사이드바에 관리자 암호를 입력하여 주십시오.")
        return

    st.subheader("👑 초연명리 통합 상황실 (URL 이동 없음)")
    if st.session_state.get('last_mail_result'):
        st.info(f"📧 최근 이메일 발송 결과: {st.session_state['last_mail_result']}")
    
    resp = get_supabase_client().table("orders").select("*").order("created_at", desc=True).execute()
    df = pd.DataFrame(resp.data) if resp.data else pd.DataFrame(columns=["order_id","created_at","phone","email","name","gender","marital","u_cal","b_year","b_month","b_day","b_time","u_product","f_name","f_gender","f_marital","f_cal","f_y","f_m","f_d","f_t","user_concern","status","result_html","pdf_url","final_price","supply_amount","vat_amount"])
    
    active_gid, active_row = None, None
    pending_orders = df[df["status"] == "입금대기"]
    for _, row in pending_orders.iterrows():
        if f"html_{row['order_id']}" in st.session_state:
            active_gid = row['order_id']
            active_row = row
            break
            
    with st.expander("📊 [서랍장 1] 영업 장부 및 대기열 (항상 유지)", expanded=True):
        col1, col2 = st.columns(2)
        with col1: st.download_button("💾 [1] 고객 기초 장부 (전체 DB)", data=df.to_csv(index=False).encode('utf-8-sig'), file_name="basic_orders.csv", mime="text/csv", use_container_width=True)
        with col2: 
            crm_df = df[['created_at', 'name', 'phone', 'u_product', 'user_concern', 'b_year']].copy()
            st.download_button("💾 [2] 영업 마케팅 타겟 장부 (CRM용)", data=crm_df.to_csv(index=False).encode('utf-8-sig'), file_name="crm_marketing.csv", mime="text/csv", use_container_width=True)
        
        st.markdown("---")
        if pending_orders.empty:
            st.success("대기 중인 신규 주문이 없습니다.")
        else:
            for _, row in pending_orders.iterrows():
                r_oid = row['order_id']
                r_name = row['name']
                r_prod = row['u_product']
                r_prod_list = [p.strip() for p in r_prod.split('+') if p.strip()]
                r_prod_first = r_prod_list[0] if r_prod_list else r_prod.strip()
                engine_prod = PRODUCT_MAP.get(r_prod_first) or next((v for k, v in PRODUCT_MAP.items() if k[:4] == r_prod_first[:4]), "1-1. 사주팔자 및 총 운세 풀이")
                
                with st.container():
                    st.markdown(f"**📌 [{r_name}]** | 📝 상품: {r_prod.split('+')[0][:15]}... | 🕒 신청일: {row['created_at']}")
                    st.caption(f"💬 고민: {str(row['user_concern']).split('---META_START---')[0].strip()}")
                    
                    if st.session_state.get('app_running') and st.session_state.get('admin_proc_id') == r_oid:
                        st.info(f"⏳ [{r_name}]님의 감명서를 작성 중입니다. 화면을 끄지 마시고 잠시만 대기해 주십시오...")
                    elif active_gid == r_oid:
                        st.success(f"✅ [{r_name}]님 감명 완료! 아래 서랍장 2번, 3번을 열어주세요.")
                    else:
                        btn_col1, btn_col2, btn_col3 = st.columns(3, gap="small")
                        
                        with btn_col1:
                            if st.button("💰 입금 확인 (무소음 감명 시작)", key=f"pay_{r_oid}", use_container_width=True):
                                st.session_state['u_n'], st.session_state['u_g'], st.session_state['u_m_stat'], st.session_state['u_c'] = r_name, row['gender'], row['marital'], row['u_cal']
                                # 🆕 성별 기억칸도 같이 갱신 (상품을 바꿔도 성별이 남성으로 돌아가지 않도록)
                                st.session_state['u_g_saved'] = row['gender']
                                st.session_state['f_g_saved'] = "남성" if row['gender'] == "여성" else "여성"
                                st.session_state['s_y'], st.session_state['s_m'], st.session_state['s_d'] = int(row['b_year']), int(row['b_month']), int(row['b_day'])
                                st.session_state['s_t'], st.session_state['s_t_select'] = row['b_time'], row['b_time']
                                
                                # 🆕 [버그 수정] engine_prod(값)가 아니라 r_prod_first(원본 키)로 판별해야 정확함
                                if "3-" in r_prod_first:
                                    st.session_state['f_n'], st.session_state['f_g'] = row['f_name'], row['f_gender']
                                    # 🆕 궁합 상품: 상대방/신청인 성별 기억칸도 DB 값 그대로 맞춤
                                    st.session_state['f_g_saved'] = row['f_gender']
                                    st.session_state['u_g_saved'] = row['gender']
                                    st.session_state['f_m_stat'], st.session_state['f_c'] = row.get('f_marital', '선택'), row.get('f_cal', '양력')
                                    st.session_state['p_y_in'], st.session_state['p_m_in'], st.session_state['p_d_in'], st.session_state['p_t_key'] = int(row.get('f_y', 1980)), int(row.get('f_m', 1)), int(row.get('f_d', 1)), row.get('f_t', '시간 모름')
                                
                                u_concern = str(row.get('user_concern', ''))
                                clean_concern = u_concern
                                for _k in [k for k in st.session_state.keys() if k.startswith("nm_")]:
                                    del st.session_state[_k]
                                if "---META_START---" in u_concern:
                                    try:
                                        parts = u_concern.split("---META_START---")
                                        clean_concern = parts[0].strip()
                                        meta_json = parts[1].split("---META_END---")[0].strip()
                                        meta = json.loads(meta_json)
                                        if 'naming' in meta:
                                            st.session_state['nm_pre'] = meta['naming']
                                        
                                        if 'tackil_purpose' in meta:
                                            st.session_state['tackil_purpose'] = meta['tackil_purpose']
                                            st.session_state['moving_start'] = date.fromisoformat(meta['moving_start'])
                                            st.session_state['moving_end'] = date.fromisoformat(meta['moving_end'])
                                            if meta.get('partner_birth'):
                                                st.session_state['move_partner_birth'] = date.fromisoformat(meta['partner_birth'])
                                                st.session_state['order_partner_val'] = date.fromisoformat(meta['partner_birth'])
                                            else:
                                                st.session_state['move_partner_birth'] = None
                                                st.session_state['order_partner_val'] = None
                                    except Exception:
                                        pass                                
                                st.session_state['user_concern'] = clean_concern
                                
                                if "1-" in r_prod_first: st.session_state['main_category'], st.session_state['sub_category_1'] = "1. 사주팔자와 운세 풀이 (개인)", r_prod_first
                                elif "2-" in r_prod_first: st.session_state['main_category'], st.session_state['sub_category_2'] = "2. 테마별 특성화 풀이", r_prod_first
                                elif "3-" in r_prod_first: st.session_state['main_category'], st.session_state['sub_category_3'] = "3. 결혼·재혼운 (궁합) 풀이", r_prod_first
                                elif "4-" in r_prod_first: st.session_state['main_category'], st.session_state['sub_category_4'] = "4. 이름 풀이 및 짓기", r_prod_first

                                # 🆕 패키지 자동화: 남은 상품들을 대기열에 저장
                                st.session_state['admin_pkg_queue'] = r_prod_list[1:]  # 첫 상품 뺀 나머지
                                st.session_state.pop('vip_stack_html', None)  # 이전 찌꺼기 제거

                                st.session_state['admin_proc_id'] = r_oid
                                st.session_state['last_order_id'] = r_oid
                                st.session_state['app_running'] = True
                                st.rerun()

                        with btn_col2:
                            if st.button("🔔 미입금 재촉", key=f"remind_{r_oid}", use_container_width=True):
                                remind_msg = f"💌 [사주박사 안내]\n{r_name}님, 신청하신 감명 접수가 보류 중입니다. 혹시 바쁘셔서 잊으셨을까 봐 안내해 드려요! 😊\n\n💳 국민은행 231402-04-133221 (이*호)\n\n위 계좌로 복비가 입금되면 즉시 박사님의 정밀 분석이 시작됩니다. (입금자명이 다르시면 꼭 카톡으로 알려주세요!)"
                                if row['phone']:
                                    send_solapi_custom_message(row['phone'], r_name, remind_msg)
                                    st.toast(f"✅ {r_name}님께 미입금 안내 문자를 발송했습니다!")
                        with btn_col3:
                            if st.session_state.get(f"confirm_del_{r_oid}"):
                                st.caption("정말 삭제할까요?")
                                c_yes, c_no = st.columns(2, gap="small")
                                with c_yes:
                                    if st.button("✅ 네", key=f"del_yes_{r_oid}", use_container_width=True):
                                        get_supabase_client().table("orders").delete().eq("order_id", r_oid).execute()
                                        st.session_state.pop(f"confirm_del_{r_oid}", None)
                                        st.toast(f"🗑️ [{r_name}]님 신청을 삭제했습니다.")
                                        st.rerun()
                                with c_no:
                                    if st.button("취소", key=f"del_no_{r_oid}", use_container_width=True):
                                        st.session_state.pop(f"confirm_del_{r_oid}", None)
                                        st.rerun()
                            else:
                                if st.button("🗑️ 삭제", key=f"del_{r_oid}", use_container_width=True):
                                    st.session_state[f"confirm_del_{r_oid}"] = True
                                    st.rerun()
    if active_gid:
        gid = active_gid
        row = active_row
        with st.expander(f"🔍 [서랍장 2] 감명서 미리보기 및 AI 수정 스튜디오 ({row['name']}님)", expanded=True):
            preview_full_html = f"""<!DOCTYPE html><html><head><meta charset="utf-8">{html_views.get_global_css()}</head><body>{st.session_state[f"html_{gid}"]}</body></html>"""
            st.components.v1.html(preview_full_html, height=500, scrolling=True)
            _qc_d = st.session_state.get(f"qc_{gid}", {})
            _qc_n = sum(len(v) for v in _qc_d.values())
            if _qc_n:
                st.warning(f"🔎 자동 점검: 확인할 곳 {_qc_n}건")
                for _k, _v in _qc_d.items():
                    for _w in _v:
                        st.write(f"• [{_k}] {_w}")
            elif _qc_d:
                st.success("🔎 자동 점검: 발견된 문제 없음")
            st.markdown("---")
            st.markdown("#### 📝 AI 수정 지시사항 (선택)")
            st.caption("AI의 문투나 내용이 맘에 들지 않으면 아래에 지시사항(ex: '직업운 부분을 더 긍정적으로 써줘')을 적어주세요.")
            feedback_text = st.text_input("지시사항 입력", key=f"fb_{gid}", placeholder="예: 재물운 파트에 투자 유의 내용을 강조해 줘")
            
            if st.session_state.get('app_running') and st.session_state.get('admin_proc_id') == gid:
                st.warning("⏳ AI가 지시사항을 100% 반영하여 감명서를 다시 쓰고 있습니다. 잠시만 대기해 주십시오...")
            else:
                if st.button("🔴 AI 감명서 재생성 해! ", type="secondary"):
                    st.session_state['ai_feedback_prompt'] = feedback_text
                    st.session_state['app_running'] = True
                    st.session_state['admin_proc_id'] = gid
                    st.rerun() 

            st.download_button(
                label="🌐 브라우저용 HTML 다운로드 (PDF 임시 대안)",
                data=preview_full_html.encode('utf-8'),
                file_name=f"{row['name']}_미리보기.html",
                mime="text/html",
                key=f"html_download_{gid}"
            )
            st.caption("👆 다운로드한 파일을 더블클릭해서 여신 후, Ctrl+P로 'PDF로 저장'하시면 됩니다. (packages.txt 문제와 무관하게 항상 작동)")

            st.markdown("---")
            if st.button("📄 PDF 미리보기 생성", key=f"pdf_preview_btn_{gid}"):
                with st.spinner("📄 실제 PDF 결과물을 만드는 중... (저장고에는 저장되지 않습니다)"):
                    try:
                        st.session_state[f"pdf_preview_{gid}"] = generate_pdf_bytes(st.session_state[f"html_{gid}"])
                        st.success("✅ PDF 생성 완료! 아래 버튼으로 다운로드해서 확인하세요.")
                    except Exception as e:
                        st.error(f"🚨 PDF 미리보기 생성 오류: {e}")

            if f"pdf_preview_{gid}" in st.session_state:
                _pcode = str(row['u_product']).split('+')[0].strip()[:3]
                _pshort = {"1-1": "종합", "1-2": "올해운세", "1-3": "이번달운세", "1-4": "주간일운", "2-1": "재물운", "2-2": "연애운", "2-3": "진학운", "2-4": "직업운", "2-5": "건강운", "2-6": "이사택일", "2-7": "개업택일", "3-1": "궁합", "3-2": "결혼택일", "3-3": "출산택일", "4-1": "이름풀이", "4-2": "이름바꾸기", "4-3": "이름짓기"}.get(_pcode, _pcode)
                st.download_button(
                    label="⬇️ 미리보기 PDF 다운로드",
                    data=st.session_state[f"pdf_preview_{gid}"],
                    file_name=f"{row['name']}_{_pshort}_미리보기.pdf",
                    mime="application/pdf",
                    key=f"pdf_download_{gid}"
                )

            if st.button("📱 폰용 PDF 미리보기 생성", key=f"pdf_phone_preview_btn_{gid}"):
                with st.spinner("📱 핸드폰 세로화면용 PDF를 만드는 중... (손님에게는 발송되지 않습니다)"):
                    try:
                        st.session_state[f"pdf_phone_preview_{gid}"] = generate_phone_pdf_bytes(st.session_state[f"html_{gid}"], gid)
                        st.success("✅ 폰용 PDF 생성 완료! 아래 버튼으로 다운로드해서 확인하세요.")
                    except Exception as e:
                        st.error(f"🚨 폰용 PDF 미리보기 생성 오류: {e}")

            if f"pdf_phone_preview_{gid}" in st.session_state:
                st.download_button(
                    label="⬇️ 폰용 미리보기 PDF 다운로드",
                    data=st.session_state[f"pdf_phone_preview_{gid}"],
                    file_name=f"{row['name']}_폰용_미리보기.pdf",
                    mime="application/pdf",
                    key=f"pdf_phone_download_{gid}"
                )
                
        with st.expander(f"💌 [서랍장 3] 카톡 마케팅 발송소 ({row['name']}님)", expanded=True):
            if f"sms_{gid}" not in st.session_state:
                view_url = f"{BASE_URL}/?mode=view&code={gid}"
                st.session_state[f"sms_{gid}"] = generate_smart_marketing_text(row, view_url)
            
            st.markdown("#### 💡 영업부가 작성해 온 [맞춤형 1:1 타겟팅 영업 문자] 입니다.")
            st.info(st.session_state[f"sms_{gid}"])
            
            _raw_mail = row.get('email', '')
            _to_mail = "" if pd.isna(_raw_mail) else str(_raw_mail).strip()
            if _to_mail:
                st.caption(f"📧 고객 이메일: {_to_mail}")
                if st.button("📧 이메일로 PDF 발송", key=f"mail_btn_{gid}"):
                    with st.spinner("📄 PDF를 만들어 이메일로 보내는 중..."):
                        try:
                            _mail_pdf = st.session_state.get(f"pdf_preview_{gid}") or generate_pdf_bytes(st.session_state[f"html_{gid}"])
                            _mok, _mmsg = send_email_with_pdf(_to_mail, row['name'], str(row['u_product']).split('(')[0].strip(), _mail_pdf)
                        except Exception as e:
                            _mok, _mmsg = False, f"이메일 발송 실패: {e}"
                    if _mok: st.success(f"📧 {_mmsg}")
                    else: st.error(f"🚨 {_mmsg}")
            else:
                st.caption("📧 고객이 이메일을 적지 않아 문자로만 안내합니다.")

            if st.button("🟢 최종 발송 및 완료 처리!", type="primary"):
                save_report_to_db(gid, st.session_state[f"html_{gid}"])
                update_order_status(gid, "분석완료")

                phone_pdf_url = None
                with st.spinner("📱 핸드폰 세로화면용 PDF를 만들어 저장고에 안전하게 저장하는 중..."):
                    phone_pdf_url = generate_and_upload_pdf(gid, row['name'], st.session_state[f"html_{gid}"], phone=True)
                if phone_pdf_url:
                    with st.spinner("⏳ PDF 주소가 열릴 때까지 확인 중입니다 (최대 4분)..."):
                        _phone_ready = wait_until_pdf_opens(phone_pdf_url)
                    if _phone_ready:
                        save_pdf_url_to_db(gid, phone_pdf_url)
                        st.success(f"📱 폰용 PDF 저장 완료: {phone_pdf_url}")
                    else:
                        st.error(f"🚨 PDF 주소가 4분이 지나도 열리지 않습니다. 이 주소를 박사님께서 확인해 주세요: {phone_pdf_url}")
                        phone_pdf_url = None
                else:
                    st.warning("⚠️ PDF 생성에 실패했습니다. 기존 링크 문자로 발송됩니다.")

                if row['phone']:
                    st.toast("⏳ 발송 중입니다...")
                    _send_url = phone_pdf_url
                    if _send_url:
                        final_msg = f"[사주박사] {row['name']}님, 감명서가 완성되었습니다.\n아래 파일을 눌러 바로 확인하세요.\n{_send_url}"
                    else:
                        final_msg = st.session_state[f"sms_{gid}"]
                    _kakao_link = _send_url if _send_url else f"{BASE_URL}/?mode=view&code={gid}"
                    _ok, _msg = send_solapi_kakao_first(row['phone'], row['name'], _kakao_link, final_msg)
                    st.toast(f"📨 {_msg}")

                _fm_ok, _fm_msg = True, ""
                _fm_raw = row.get('email', '')
                _fm_to = "" if pd.isna(_fm_raw) else str(_fm_raw).strip()
                if _fm_to:
                    with st.spinner("📧 이메일로 PDF를 보내는 중..."):
                        try:
                            _fm_pdf = st.session_state.get(f"pdf_preview_{gid}") or generate_pdf_bytes(st.session_state[f"html_{gid}"])
                            _fm_ok, _fm_msg = send_email_with_pdf(_fm_to, row['name'], str(row['u_product']).split('(')[0].strip(), _fm_pdf)
                        except Exception as e:
                            _fm_ok, _fm_msg = False, f"이메일 발송 실패: {e}"
                    if _fm_ok: st.success(f"📧 {_fm_msg}")
                    else: st.error(f"🚨 {_fm_msg} (카톡은 이미 발송되었습니다)")
                    st.session_state['last_mail_result'] = (f"{row['name']}님 · " + ("✅ " if _fm_ok else "🚨 ") + str(_fm_msg))
                else:
                    st.info("📧 이메일 주소가 없어 카톡(문자)으로만 발송했습니다.")
                    st.session_state['last_mail_result'] = f"{row['name']}님 · 이메일 주소가 없어 카톡(문자)으로만 발송"
                st.session_state.pop(f"html_{gid}", None)
                st.session_state.pop(f"sms_{gid}", None)
                st.session_state.pop(f"pdf_preview_{gid}", None)
                st.session_state.pop('ai_feedback_prompt', None)
                st.session_state.pop('admin_proc_id', None)
                st.success(f"✅ [{row['name']}]님 발송 완료!")
                time.sleep(4 if (phone_pdf_url and _fm_ok) else 25)
                st.rerun()

    # ----- [서랍장 4] 완료된 주문 이메일 재발송 -----
    done_orders = df[df["status"] == "분석완료"].head(30)
    with st.expander("📧 [서랍장 4] 완료된 주문 이메일 재발송 (고객이 못 받았다고 할 때)", expanded=False):
        if done_orders.empty:
            st.caption("완료된 주문이 아직 없습니다.")
        else:
            _labels = {}
            for _, _r in done_orders.iterrows():
                _labels[_r['order_id']] = f"{_r['name']} | {str(_r['u_product']).split('(')[0].strip()} | {_r['created_at']}"
            _pick = st.selectbox("주문 선택 (최근 30건)", list(_labels.keys()), format_func=lambda k: _labels[k], key="resend_pick")
            _rr = done_orders[done_orders["order_id"] == _pick].iloc[0]
            _raw_em = _rr.get('email', '')
            _def_mail = "" if pd.isna(_raw_em) else str(_raw_em).strip()
            _to = st.text_input("받을 이메일 (바꿔서 보내도 됩니다)", value=_def_mail, key=f"resend_to_{_pick}")
            _saved_html = _rr.get('result_html', '')
            if st.button("📧 이 주문 감명서를 이메일로 다시 보내기", key=f"resend_btn_{_pick}"):
                if pd.isna(_saved_html) or not str(_saved_html).strip():
                    st.error("🚨 저장된 풀이서가 없어 보낼 수 없습니다.")
                else:
                    with st.spinner("📄 PDF를 만들어 이메일로 보내는 중... (30초쯤 걸립니다)"):
                        try:
                            _re_pdf = generate_pdf_bytes(str(_saved_html))
                            _re_ok, _re_msg = send_email_with_pdf(_to, _rr['name'], str(_rr['u_product']).split('(')[0].strip(), _re_pdf)
                        except Exception as e:
                            _re_ok, _re_msg = False, f"이메일 발송 실패: {e}"
                    if _re_ok: st.success(f"📧 {_re_msg}")
                    else: st.error(f"🚨 {_re_msg}")
            _def_ph = _rr.get('phone', '')
            _def_ph = "" if pd.isna(_def_ph) else str(_def_ph).strip()
            _to_ph = st.text_input("받을 전화번호 (바꿔서 보내도 됩니다)", value=_def_ph, key=f"resend_ph_{_pick}")
            if st.button("📱 카톡(문자)으로 감명서 확인 링크 다시 보내기", key=f"resend_kakao_{_pick}"):
                _ph_digits = re.sub(r"\D", "", _to_ph)
                _pu = _rr.get('pdf_url', '')
                _pu = "" if pd.isna(_pu) else str(_pu).strip()
                if not re.match(r"^01[0-9]{8,9}$", _ph_digits):
                    st.error("🚨 전화번호 형식이 올바르지 않습니다. (예: 010-1234-5678)")
                else:
                    _klink = _pu if _pu else f"{BASE_URL}/?mode=view&code={_pick}"
                    _kmsg = f"[사주박사] {_rr['name']}님, 감명서가 완성되었습니다.\n아래 파일을 눌러 바로 확인하세요.\n{_klink}"
                    _k_ok, _k_msg = send_solapi_kakao_first(_ph_digits, _rr['name'], _klink, _kmsg)
                    if _k_ok: st.success(f"📨 {_k_msg}")
                    else: st.error(f"🚨 {_k_msg}")

# ------------------------------------------------------------------------------
# 3. 📜 [고객 전용 결과 열람창]
# ------------------------------------------------------------------------------
def render_view_page(order_id):
    resp = get_supabase_client().table("orders").select("*").eq("order_id", order_id).execute()
    df = pd.DataFrame(resp.data)

    if df.empty: st.error("존재하지 않거나 만료된 링크입니다."); return
    row = df.iloc[0]
    if row.get('status', '') != "분석완료" or not row.get('result_html', ''):
        st.warning(f"열일 중! 💦 뚝딱뚝딱~ 현재 {row.get('name','고객')}님의 사주를 제가 꼼꼼하게 분석하고 있어요. 🧐✨ 입금 확인 후 하루(24시간) 안에는 무조건 도착하니 쪼금만 기다려주세요! 완성되면 카톡/문자로 알림 팍! 쏴드릴게요! 🚀")
        return
    import html_views
    st.markdown(html_views.get_global_css(), unsafe_allow_html=True)
    st.markdown("<style>@media print { header {visibility: hidden;} footer {visibility: hidden;} .stApp [data-testid='stToolbar'] {display: none;} button {display: none !important;} }</style>", unsafe_allow_html=True)
    _pdf_link = str(row.get('pdf_url', '') or '').strip()
    if _pdf_link:
        st.link_button("📄 평생 소장용 PDF 다운로드", _pdf_link, use_container_width=True)
    st.markdown(str(row['result_html']).strip(), unsafe_allow_html=True)

# ------------------------------------------------------------------------------
# 📄 [손님이 직접 누르는 A4 PDF 저장 화면]  (폰용 PDF 맨 끝의 [PDF로 저장하기] 글자가 여기로 연결)
# ------------------------------------------------------------------------------
def render_a4_page(order_id):
    resp = get_supabase_client().table("orders").select("*").eq("order_id", order_id).execute()
    df = pd.DataFrame(resp.data)
    if df.empty:
        st.error("존재하지 않거나 만료된 링크입니다.")
        return
    row = df.iloc[0]
    if row.get('status', '') != "분석완료" or not row.get('result_html', ''):
        st.warning("아직 감명서가 완성되지 않았습니다. 완성 후 다시 눌러 주세요.")
        return
    st.markdown("<div style='text-align:center; font-size:20px; font-weight:900; color:#1A237E; margin:20px 0 8px 0;'>📄 A4 크기 PDF로 저장하기</div>", unsafe_allow_html=True)
    st.markdown("<div style='text-align:center; font-size:14px; color:#444; line-height:1.7; margin-bottom:16px;'>아래 [A4 PDF 만들기]를 누르고 10~20초만 기다려 주세요.<br>다 만들어지면 [내려받기] 버튼이 나옵니다.</div>", unsafe_allow_html=True)
    _key = f"a4_pdf_{order_id}"
    if _key not in st.session_state:
        if st.button("📄 A4 PDF 만들기", type="primary", use_container_width=True, key=f"a4_make_{order_id}"):
            with st.spinner("📄 A4 크기에 맞춰 PDF를 만드는 중입니다..."):
                try:
                    st.session_state[_key] = generate_pdf_bytes(str(row['result_html']).strip())
                except Exception as e:
                    st.error(f"🚨 PDF를 만들지 못했습니다. 잠시 후 다시 눌러 주세요. ({type(e).__name__})")
            if _key in st.session_state:
                st.rerun()
    if _key in st.session_state:
        st.download_button("⬇️ A4 PDF 내려받기", data=st.session_state[_key], file_name="사주박사_감명서_A4.pdf", mime="application/pdf", use_container_width=True, key=f"a4_dl_{order_id}")

# ------------------------------------------------------------------------------
# 💡 최상위 라우터
# ------------------------------------------------------------------------------
def get_safe_query_param(key):
    try:
        if hasattr(st, "query_params"):
            val = st.query_params.get(key, "")
            if isinstance(val, list): return str(val[0]) if len(val) > 0 else ""
            return str(val)
        else:
            params = st.experimental_get_query_params()
            if key in params: return str(params[key][0]) if len(params[key]) > 0 else ""
            return ""
    except Exception: return ""

def run_pipeline_router():
    mode = get_safe_query_param("mode")
    code = get_safe_query_param("code")
    
    if mode == "order": 
        render_customer_order_form()
        st.stop()
    elif mode == "admin": 
        render_admin_panel()
        if st.session_state.get('app_running', False):
            return 
        st.stop()
    elif mode == "free":
        import free_taste
        free_taste.render_free_taste()
        st.stop()
    elif mode == "view": 
        if code: render_view_page(code)
        else: st.warning("⚠️ 올바른 링크로 접속해 주세요.")
        st.stop()
    elif mode == "a4": 
        if code: render_a4_page(code)
        else: st.warning("⚠️ 올바른 링크로 접속해 주세요.")
        st.stop()
