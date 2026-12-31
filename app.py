# ==============================================================================
# app.py (ver 90.70 Master - Claude 전용 버젼 - 솔라피 가동)
# ==============================================================================
import streamlit as st
import streamlit.components.v1 as components
import datetime as dt_mod
from datetime import datetime
from korean_lunar_calendar import KoreanLunarCalendar
import os
import re
import anthropic
import time
import json
import math
import pytz
import sys
import importlib
import engine
import prompts
import html_views

# 서브 모듈 변경 사항 즉시 반영 (강제 리로드)
importlib.reload(engine)
importlib.reload(prompts)
importlib.reload(html_views)

extract_ganji = engine.extract_ganji
get_oh_class = engine.get_oh_class

# ==============================================================================
# 1. 초기 설정 및 공통 함수
# ==============================================================================
APP_VERSION = "ver 90.68 Master"
st.set_page_config(page_title=f"초연시공 Claud{APP_VERSION}", layout="wide")

# 화면 하단 "Hosted with Streamlit" 표시와 프로필 사진 숨기기 시도
components.html("""
<script>
function hideBadge(w, wide) {
  try {
    var sel = '[href*="streamlit.io"], [class*="viewerBadge"], [class*="ViewerBadge"]';
    if (wide) sel += ', [href*="github.com"], img[src*="githubusercontent.com"], img[src*="avatar"], [class*="profileContainer"], [class*="ProfileContainer"]';
    w.document.querySelectorAll(sel).forEach(function(e){ e.style.display = 'none'; });
  } catch (err) {}
}
setInterval(function(){ hideBadge(window.parent, false); hideBadge(window.top, true); }, 1000);
</script>
""", height=0)

# 외주 영업부(파이프라인) 호출 문지기
try:
    import pipeline_manager
    importlib.reload(pipeline_manager)
    from pipeline_manager import run_pipeline_router, generate_pdf_bytes, fit_report_html
    run_pipeline_router()
except Exception as e:
    st.error(f"🚨 파이프라인 라우터 오류: {e}")
    import traceback
    st.code(traceback.format_exc())

# 전역 CSS 적용
PC_PHONE_VIEW = True   # True: PC에서도 감명서를 폰 세로 화면 모양(폭 390px, 투명 바탕)으로 보여 줌. 원래대로 되돌리려면 False
if hasattr(html_views, 'get_global_css'):
    st.markdown(html_views.get_global_css(), unsafe_allow_html=True)
    if PC_PHONE_VIEW:
        st.markdown(html_views.get_global_css().replace("@media screen and (max-width: 700px)", "@media screen") + "<style>@media screen { .report-page { max-width: 390px !important; margin-left: auto !important; margin-right: auto !important; } } @media screen and (min-width: 701px) { .block-container, div[data-testid=\"stAppViewBlockContainer\"], div[data-testid=\"stMainBlockContainer\"] { padding-left: 2rem !important; padding-right: 2rem !important; } }</style>", unsafe_allow_html=True)

# 라디오 버튼 두 줄 UI 강제 보장 및 표지 줄바꿈 방지 CSS
st.markdown("""
<style>
    div[data-testid="stRadio"] label p { font-size: 14px !important; white-space: pre-wrap !important; line-height: 1.6 !important; padding-bottom: 4px !important; }
    .cover-page h1, .cover-page h2, .report-page h1, .report-page h2 { white-space: nowrap !important; word-break: keep-all !important; letter-spacing: -0.5px !important; }
</style>
""", unsafe_allow_html=True)

idx_list = ["시간 모름", "00:30 ~ 01:29 (朝子)시", "01:30 ~ 03:29 (丑)시", "03:30 ~ 05:29 (寅)시", 
    "05:30 ~ 07:29 (卯)시", "07:30 ~ 09:29 (辰)시", "09:30 ~ 11:29 (巳)시", "11:30 ~ 13:29 (午)시", 
    "13:30 ~ 15:29 (未)시", "15:30 ~ 17:29 (申)시", "17:30 ~ 19:29 (酉)시", "19:30 ~ 21:29 (戌)시", 
    "21:30 ~ 23:29 (亥)시", "23:30 ~ 00:29 (夜子)시"]

if 'app_running' not in st.session_state: 
    st.session_state['app_running'] = False

@st.cache_data
def load_choyeon_db():
    file_path = 'choyeon_db.json'
    if not os.path.exists(file_path):
        print("⚠️ choyeon_db.json 파일이 없습니다")
        return {}
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            _txt = f.read()
        try:
            return json.loads(_txt)
        except json.JSONDecodeError:
            # 자료를 덩어리째 이어 붙여 놓은 파일도 읽을 수 있게 하나로 합친다
            _dec, _pos, _merged = json.JSONDecoder(), 0, {}
            while True:
                while _pos < len(_txt) and _txt[_pos].isspace():
                    _pos += 1
                if _pos >= len(_txt):
                    break
                _obj, _pos = _dec.raw_decode(_txt, _pos)
                if isinstance(_obj, dict):
                    _merged.update(_obj)
            return _merged
    except Exception as _e:
        print(f"⚠️ choyeon_db.json 읽기 실패: {type(_e).__name__}: {_e}")
        return {}

choyeon_db = load_choyeon_db()
if not choyeon_db:
    _why = ""
    try:
        with open('choyeon_db.json', 'r', encoding='utf-8') as _f:
            json.load(_f)
    except Exception as _e:
        _why = f"{type(_e).__name__}: {_e}"
    st.error(f"⚠️ 초연 풀이 자료(choyeon_db.json)를 읽지 못했습니다. 이유: {_why or '파일이 없거나 비어 있습니다'}")

def _save_report_to_db(html_text):
    """감명서를 주문표(result_html)에 보관 — 앱이 다시 시작돼도 AI를 다시 부르지 않고 불러오기 위함"""
    oid = str(st.session_state.get('last_order_id', '') or '')
    if not oid or not html_text:
        return
    try:
        from pipeline_manager import get_supabase_client
        get_supabase_client().table("orders").update({"result_html": html_text}).eq("order_id", oid).execute()
    except Exception as e:
        st.toast(f"⚠️ 감명서 보관 실패: {e}")

def _load_report_from_db():
    """임시 기억이 비었을 때 보관해 둔 감명서를 불러옴 (주문번호가 없으면 가장 최근 보관본)"""
    try:
        from pipeline_manager import get_supabase_client
        oid = str(st.session_state.get('last_order_id', '') or '')
        q = get_supabase_client().table("orders").select("order_id,result_html")
        if oid:
            r = q.eq("order_id", oid).limit(1).execute()
        else:
            r = q.neq("result_html", "").order("created_at", desc=True).limit(1).execute()
        if r.data and r.data[0].get('result_html'):
            if not oid:
                st.toast(f"가장 최근 보관본(주문 {r.data[0]['order_id']})을 불러왔습니다.")
            return r.data[0]['result_html']
    except Exception:
        pass
    return ''

# ==============================================================================
# 1.5. AI 통신 및 간지 역산 콜백 함수
# ==============================================================================
try:
    client = anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])
    model = client  # 하위 호환용
except Exception as _api_e:
    st.error(f"🚨 Claude API 키 오류: {_api_e}")
    client, model = None, None

# ⚙️ 사용할 모델명. 필요시 여기서 바꾸세요.
CLAUDE_MODEL_NAME = "claude-sonnet-5"  #"claude-haiku-4-5-20251001"

# 📄 쪽 맞춤: True면 감명서 완성 후 쪽 끝이 비거나 넘친 대목의 본문 문단 길이를 AI로 다듬음(PDF 만드는 시간이 늘어남). 끄려면 False
PAGE_FIT_ON = False

def _call_claude(prompt_text, max_tokens=128000):
    if client is None: return "<div style='color:red;'>🚨 Claude 모델이 초기화되지 않았습니다. (ANTHROPIC_API_KEY 확인)</div>"
    try:
        result_text = ""
        stop_reason = None
        import time as _time
        stop_reason = None
        for _attempt in range(3):
            try:
                result_text = ""
                with client.messages.stream(
                    model=CLAUDE_MODEL_NAME,
                    max_tokens=max_tokens,
                    messages=[{"role": "user", "content": [{"type": "text", "text": prompt_text, "cache_control": {"type": "ephemeral"}}]}],
                ) as stream:
                    for text in stream.text_stream:
                        result_text += text
                    final_message = stream.get_final_message()
                    stop_reason = getattr(final_message, "stop_reason", None)
                    _out_tok = getattr(getattr(final_message, "usage", None), "output_tokens", "알 수 없음")
                break
            except Exception as _e:
                if _attempt == 2:
                    raise
                _time.sleep(3 * (_attempt + 1))
        result_text = result_text.strip()
        if stop_reason == "max_tokens":
            result_text += f"\n\n<div style='color:red; font-weight:bold;'>⚠️ [시스템 경고] 응답이 토큰 한도에 도달하여 중간에 끊겼습니다. (사용 토큰: {locals().get('_out_tok', '알 수 없음')} / 한도: {max_tokens}) max_tokens를 늘려 주세요.</div>"
        return result_text
    except Exception as e:
        return f"<div style='color:red;'>🚨 Claude AI 서버 통신 장애: {e}</div>"

def call_claude_api(prompt_text, max_tokens=128000):
    return _call_claude(prompt_text, max_tokens=max_tokens)

# 🔎 [자동 점검] 손님이 이 화면을 직접 쓰면 False로 바꾸세요. (True=점검 결과를 화면에 보임)
QC_SHOW = True

def _qc_scan(html_text, product=""):
    try:
        if str(product).startswith("5-"):
            return []
        txt = re.sub(r'<table.*?</table>', ' ', str(html_text), flags=re.S)
        txt = re.sub(r'</(?:div|p)>', ' ¶ ', txt)   # 제목·문단 경계 표시: 제목 끝말과 본문 첫말이 같아도 '반복'으로 보지 않게
        txt = re.sub(r'<[^>]+>', ' ', txt)
        txt = re.sub(r'\s+', ' ', txt)
        out = []
        _stray = re.search(r'</(?:div|span|p|table|svg|b)>\s*[A-Za-z]{1,3}\s*<', str(html_text))
        if _stray:
            out.append(f"HTML 바깥에 낱글자가 찍힘: …{_stray.group(0)}…")
        _body_txt = " ".join(s for s in txt.split("¶") if len(s.strip()) >= 30)   # 표 칸(짧은 조각)은 빼고 문장이 있는 본문만
        for w in ("엔진", "시스템", "알고리즘", "프로그램", "연산", "인공지능", "천간", "지지 기운", "복음", "자형", "이혼", "일진", "대해수", "사실관계", "번지지는", "지나간 날입니다", "팩트폭격", "마스터 비기", "격합", "격충", "원국", "일간", "창고", "금고", "개고", "입묘", "사실문", "팩트", "상반기", "하반기", "비견", "겁재", "편관", "정관", "편인", "정인", "편재", "정재", "식상", "비겁", "재성", "관성", "인성"):
            
            _src = _body_txt if w in ("비견", "겁재", "편관", "정관", "편인", "정인", "편재", "정재", "식상", "비겁", "재성", "관성", "인성") else txt
            hits = [m for m in re.finditer(("(?<![가-힣])자형" if w == "자형" else (w + ("(?!격|지|\\s?데|\\s?반면)" if w == "편인" else "(?!격)"))), _src)]
            if hits:
                a = max(0, hits[0].start() - 12)
                out.append(f"'{w}' {len(hits)}번: …{_src[a:hits[0].end() + 12]}…")
        for pat, label in ((r'(?<![가-힣])(?!(?:지살|년살|월살|망신살|장성살|반안살|역마살|육해살|화개살|겁살|재살|천살) )([가-힣]{2,6}) \1(?![가-힣])', '같은 말이 연달아 반복됨'),
                           (r'(?<![A-Za-z])(?!(?:Master|SCORE)(?![A-Za-z]))[A-Za-z]{5,}(?![A-Za-z])', '영어 단어가 섞임'),
                           (r'[A-Z_]+_HERE', '표 자리표시가 그대로 남음'),
                           (r'이 구간 밖', '어색한 말'),
                           (r'\{[A-Za-z_][A-Za-z0-9_]*\}', '채워지지 않은 중괄호'),
                           (r'※ ?AI', '내부 지시문이 보임'),
                           (r'○○', '자리표시 ○○ 남음'),
                           (r'\bNone\b|\bnan\b', 'None/nan 보임')):
            m = re.search(pat, txt)
            if m:
                a = max(0, m.start() - 12)
                out.append(f"{label}: …{txt[a:m.end() + 12]}…")

        # ── 날짜와 일진 대조: '11월 21일 己亥일' 표기를 엔진 계산값과 비교 ──
        import datetime as _dtq
        _yr = _dtq.datetime.now().year
        _seen = set()
        for _m in re.finditer(r'(\d{1,2})월\s*(\d{1,2})일\s*(?:\([월화수목금토일]\)\s*)?([甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥])일', txt):
            _mo, _da, _gj = int(_m.group(1)), int(_m.group(2)), _m.group(3)
            if (_mo, _da, _gj) in _seen:
                continue
            _seen.add((_mo, _da, _gj))
            _ok, _real = False, ""
            for _y in (_yr, _yr + 1, _yr - 1):
                try:
                    _g = str(engine.get_ganji_from_date(_y, _mo, _da)[2])
                except Exception:
                    continue
                if _y == _yr:
                    _real = _g
                if _g == _gj:
                    _ok = True
                    break
            if not _ok and _real and _real != "?":
                out.append(f"날짜와 일진 불일치: {_mo}월 {_da}일은 {_real}일인데 {_gj}일로 적힘")
        return out[:30]
    except Exception:
        return []

# 🎯 [신청인] 사주간지 역산 전용 콜백
def do_auto_fill_user():
    st.session_state['app_running'] = False
    u_ry, u_rm, u_rd, u_rt = st.session_state.get("u_ry_rev", ""), st.session_state.get("u_rm_rev", ""), st.session_state.get("u_rd_rev", ""), st.session_state.get("u_rt_rev", "")

    def _extract(text):
        if not text: return ""
        text = text.replace(" ", "").replace("년", "").replace("월", "").replace("일", "").replace("시", "")
        g_char, j_char = "?", "?"
        for c in text:
            if g_char == "?" and c in "甲乙丙丁戊己庚辛壬癸갑을병정무기경신임계":
                g_char = c; continue
            if j_char == "?" and c in "子丑寅卯辰巳午未申酉戌亥자축인묘진사오미신유술해":
                j_char = c
        return g_char + j_char

    _ry, _rm, _rd = _extract(u_ry), _extract(u_rm), _extract(u_rd)

    if not _ry or _ry == "??" or not _rm or _rm == "??" or not _rd or _rd == "??":
        st.session_state.pop('rev_matches_user', None)
        st.session_state['rev_error_msg'] = "간지를 정확히 입력하세요."
        return

    ry_h = engine.K2H_GAN.get(_ry[0], _ry[0]) + engine.K2H_JI.get(_ry[1], _ry[1])
    rm_h = engine.K2H_GAN.get(_rm[0], _rm[0]) + engine.K2H_JI.get(_rm[1], _rm[1])
    rd_h = engine.K2H_GAN.get(_rd[0], _rd[0]) + engine.K2H_JI.get(_rd[1], _rd[1])
    
    rt_ji = None
    if u_rt:
        clean_rt = u_rt.replace("시", "").strip()
        if clean_rt: rt_ji = engine.K2H_JI.get(clean_rt[-1], clean_rt[-1])

    base_year = dt_mod.datetime.now().year
    matched_results = engine.search_dates_by_ganji(ry_h, rm_h, rd_h, rt_ji, base_year)

    if matched_results:
        st.session_state['rev_matches_user'] = matched_results
        st.session_state['s_y'] = matched_results[0]["y"]
        st.session_state['s_m'] = matched_results[0]["m"]
        st.session_state['s_d'] = matched_results[0]["d"]
        if matched_results[0]["t"] != "시간 모름":
            st.session_state['s_t'] = matched_results[0]["t"]
            st.session_state['s_t_select'] = matched_results[0]["t"]
        st.session_state.pop('rev_error_msg', None)
    else:
        st.session_state.pop('rev_matches_user', None)
        st.session_state['rev_error_msg'] = "일치하는 날짜가 없습니다."

# 🎯 [상대방] 사주간지 역산 전용 콜백
def do_auto_fill_partner():
    st.session_state['app_running'] = False
    p_ry, p_rm, p_rd, p_rt = st.session_state.get("p_ry_rev", ""), st.session_state.get("p_rm_rev", ""), st.session_state.get("p_rd_rev", ""), st.session_state.get("p_rt_rev", "")

    def _extract(text):
        if not text: return ""
        text = text.replace(" ", "").replace("년", "").replace("월", "").replace("일", "").replace("시", "")
        g_char, j_char = "?", "?"
        for c in text:
            if g_char == "?" and c in "甲乙丙丁戊己庚辛壬癸갑을병정무기경신임계":
                g_char = c; continue
            if j_char == "?" and c in "子丑寅卯辰巳午未申酉戌亥자축인묘진사오미신유술해":
                j_char = c
        return g_char + j_char

    _p_ry, _p_rm, _p_rd = _extract(p_ry), _extract(p_rm), _extract(p_rd)

    if not _p_ry or _p_ry == "??" or not _p_rm or _p_rm == "??" or not _p_rd or _p_rd == "??":
        st.session_state.pop('rev_matches_partner', None)
        st.session_state['rev_p_error_msg'] = "간지를 정확히 입력하세요."
        return

    p_ry_h = engine.K2H_GAN.get(_p_ry[0], _p_ry[0]) + engine.K2H_JI.get(_p_ry[1], _p_ry[1])
    p_rm_h = engine.K2H_GAN.get(_p_rm[0], _p_rm[0]) + engine.K2H_JI.get(_p_rm[1], _p_rm[1])
    p_rd_h = engine.K2H_GAN.get(_p_rd[0], _p_rd[0]) + engine.K2H_JI.get(_p_rd[1], _p_rd[1])
    
    p_rt_ji = None
    if p_rt:
        clean_p_rt = p_rt.replace("시", "").strip()
        if clean_p_rt: p_rt_ji = engine.K2H_JI.get(clean_p_rt[-1], clean_p_rt[-1])

    base_year = dt_mod.datetime.now().year
    matched_results = engine.search_dates_by_ganji(p_ry_h, p_rm_h, p_rd_h, p_rt_ji, base_year)

    if matched_results:
        st.session_state['rev_matches_partner'] = matched_results
        st.session_state['p_y_in'] = matched_results[0]["y"]
        st.session_state['p_m_in'] = matched_results[0]["m"]
        st.session_state['p_d_in'] = matched_results[0]["d"]
        if matched_results[0]["t"] != "시간 모름":
            st.session_state['p_t_key'] = matched_results[0]["t"]
            st.session_state['p_t_select'] = matched_results[0]["t"]
        st.session_state.pop('rev_p_error_msg', None)
    else:
        st.session_state.pop('rev_matches_partner', None)
        st.session_state['rev_p_error_msg'] = "일치하는 날짜가 없습니다."

# ==============================================================================
# 2. 사이드바 통제 센터 및 스코프(변수) 정규화
# ==============================================================================
is_admin_mode = st.session_state.get('admin_proc_id') is not None

# 모든 기능 동작 변수를 '최상단'에 기본값으로 선언 (NameError 원천 차단)
run_iljin_calc = False
run_delivery_calc = False
delivery_best_days = []
delivery_top5_str = "(해당 없음)"
is_vip_package = False
compare_mode = "자동대조"
other_reading_text = ""
start_date = None
end_date = None
target_date = None
tackil_purpose = "이사"
wealth_goal = ""
career_purpose = ""
career_goal = ""
love_goal = ""
health_goal = ""
baby_gender = "미정"

if is_admin_mode:
    selected_target_date = st.session_state.get('target_date', dt_mod.datetime.now(pytz.timezone('Asia/Seoul')).date())
    main_category = st.session_state.get('main_category', '1. 사주팔자와 운세 풀이 (개인)')
    u_product = st.session_state.get('sub_category_1', '1-1. 사주와 평생 운세 풀이')
    if "2." in main_category: u_product = st.session_state.get('sub_category_2', '2-1. 재물운 특성화 풀이')
    elif "3." in main_category: u_product = st.session_state.get('sub_category_3', '3-1. 결혼·재혼운 (궁합) 풀이')
    elif "4." in main_category: u_product = st.session_state.get('sub_category_4', '4-1. 이름 풀이')
    elif "5." in main_category: u_product = st.session_state.get('sub_category_5', '5-1. 타 감명서 비교 (사주)')
    
    name, gender, u_marital, u_cal = st.session_state.get('u_n', '고객'), st.session_state.get('u_g', '여성'), st.session_state.get('u_m_stat', '선택'), st.session_state.get('u_c', '양력')
    b_year, b_month, b_day, b_time = st.session_state.get('s_y', 2000), st.session_state.get('s_m', 6), st.session_state.get('s_d', 15), st.session_state.get('s_t', '시간 모름')
    is_1person = not ("3-" in u_product or "5-2." in u_product)
    is_2person = ("3-" in u_product or "5-2." in u_product)
    
    f_name, f_gender, f_marital, f_cal = st.session_state.get('f_n', '상대방'), st.session_state.get('f_g', '남성'), st.session_state.get('f_m_stat', '선택'), st.session_state.get('f_c', '양력')
    f_y, f_m, f_d, f_t = st.session_state.get('p_y_in', 2000), st.session_state.get('p_m_in', 6), st.session_state.get('p_d_in', 15), st.session_state.get('p_t_key', '시간 모름')

    # 🗓️ 고객이 신청서에서 고른 기간에 따라 풀이 기준일을 정함 (다음 달 → 다음 달 15일, 다음 주 → 다음 주 월요일)
    _td_kst = dt_mod.datetime.now(pytz.timezone('Asia/Seoul')).date()
    _op_adm = st.session_state.get('order_period', '')
    if u_product.startswith("1-3") and _op_adm == "다음 달":
        _ny_, _nm_ = (_td_kst.year + 1, 1) if _td_kst.month == 12 else (_td_kst.year, _td_kst.month + 1)
        selected_target_date = dt_mod.date(_ny_, _nm_, 15)
    elif u_product.startswith("1-4") and _op_adm == "다음 주(일)":
        _wk_start = _td_kst - dt_mod.timedelta(days=(_td_kst.weekday() + 1) % 7)
        selected_target_date = _wk_start + dt_mod.timedelta(days=8)

else:
    with st.sidebar:
        def stop_ai():
            st.session_state['app_running'] = False

        st.markdown(f"""
            <div style="padding-top: 15px; margin-bottom: 5px; text-align: center;">
                <h1 style="font-family: 'Nanum Gothic', sans-serif; color: #000000; font-weight: 900; font-size: 20px; margin: 0 0 5px 0;">🏮 초연 시공명리 연구소</h1>
                <p style="color: #555555; font-family: sans-serif; font-size: 12px; margin: 0;">{APP_VERSION}</p>
            </div>
            <hr style="margin: 10px 0 15px 0;">
        """, unsafe_allow_html=True)

        st.markdown("<div style='font-size: 15px; font-weight: 900; color: #000000; margin-bottom: 5px; font-family: \"Nanum Gothic\", sans-serif;'>📅 분석 기준 시점 선택</div>", unsafe_allow_html=True)
        kst_tz = pytz.timezone('Asia/Seoul')
        _today_kst = dt_mod.datetime.now(pytz.timezone('Asia/Seoul')).date()
        if st.session_state.get("_last_today_kst") != _today_kst:
            st.session_state["_last_today_kst"] = _today_kst
            st.session_state["target_date"] = _today_kst
            st.session_state["main_target_date_picker"] = _today_kst

        selected_target_date = st.date_input(
            "조회할 연/월/일 선택",
            value=st.session_state.get('target_date', _today_kst),
            min_value=dt_mod.date(1930, 1, 1),
            max_value=dt_mod.date(2100, 12, 31),
            on_change=stop_ai,
            key="main_target_date_picker"
        )
        st.caption(f"💡 현재 지정 기준일: **{selected_target_date.year}년 {selected_target_date.month}월 {selected_target_date.day}일**")
        st.markdown("<hr style='margin: 10px 0;'>", unsafe_allow_html=True)

        st.markdown("<div style='font-family: \"Nanum Gothic\", sans-serif; font-size: 15px; font-weight: 900; color: #000000; margin-top: 14px; margin-bottom: 8px;'>📋 분석 상품 선택</div>", unsafe_allow_html=True)

        st.markdown("""
        <style>
        div[data-testid="stSelectbox"] div[data-baseweb="select"] * { font-size: 16px !important; font-weight: 800 !important; }
        div[data-testid="stRadio"] { margin-left: 14px !important; padding-left: 10px !important; border-left: 3px solid #C5CAE9 !important; }
        div[data-testid="stRadio"] label p { font-size: 13.5px !important; font-weight: 500 !important; color: #333333 !important; }
        </style>
        """, unsafe_allow_html=True)

        main_category = st.selectbox(
            "어떤 상담을 원하십니까?", 
            ["1. 사주팔자와 운세 풀이 (개인)", "2. 테마별 특성화 풀이", "3. 결혼·재혼운 (궁합) 풀이", "4. 이름 풀이 및 짓기", "5. 타 감명서 비교"], 
            key="main_category", 
            on_change=stop_ai
        )
        _OPT_1 = ["1-1. 사주와 평생 운세 풀이", "1-2. 올해/새해 운세 풀이", "1-3. 이번/다음 달 운세 풀이", "1-4. 이번/다음 주(일) 운세 풀이"]
        _OPT_2 = ["2-1. 재물운 특성화 풀이", "2-2. 연애운 특성화 풀이", "2-3. 진학운 특성화 풀이", "2-4. 직업운 특성화 풀이", "2-5. 건강운 특성화 풀이", "2-6. 이사 택일", "2-7. 개업 택일"]
        _OPT_3 = ["3-1. 결혼운 (궁합) 풀이", "3-2. 결혼 택일", "3-3. 출산 택일"]
        _OPT_4 = ["4-1. 이름 풀이", "4-2. 이름 바꾸기", "4-3. 신생아 이름짓기"]
        _OPT_5 = ["5-1. 타 감명서 비교 (사주)", "5-2. 타 감명서 비교 (궁합)"]
        # 신청서(파이프라인)에서 넘어온 상품 이름이 선택지와 글자가 달라도, 앞의 번호(예: 2-2)가 같으면 그 선택지로 맞춰 줌
        for _k, _opts in (("sub_category_1", _OPT_1), ("sub_category_2", _OPT_2), ("sub_category_3", _OPT_3), ("sub_category_4", _OPT_4), ("sub_category_5", _OPT_5)):
            _v = st.session_state.get(_k)
            if isinstance(_v, str) and _v not in _opts:
                _hit = [o for o in _opts if o[:3] == _v[:3]]
                if _hit:
                    st.session_state[_k] = _hit[0]
        u_product = "1-1. 사주와 평생 운세 풀이"
        if main_category == "1. 사주팔자와 운세 풀이 (개인)":
            u_product = st.radio("상세 풀이 항목:", _OPT_1, key="sub_category_1", on_change=stop_ai)
            if u_product.startswith("1-2"):
                st.radio("풀이 기간 (1-2):", ["올해", "새해"], index=None, horizontal=True, key="order_period_sb_1-2", on_change=stop_ai)
            elif u_product.startswith("1-3"):
                st.radio("풀이 기간 (1-3):", ["이번 달", "다음 달"], index=None, horizontal=True, key="order_period_sb_1-3", on_change=stop_ai)
            elif u_product.startswith("1-4"):
                st.radio("풀이 기간 (1-4):", ["이번 주(일)", "다음 주(일)"], index=None, horizontal=True, key="order_period_sb_1-4", on_change=stop_ai)
        elif main_category == "2. 테마별 특성화 풀이":
            u_product = st.radio("특성화 상품 선택:", _OPT_2, key="sub_category_2", on_change=stop_ai)
        elif main_category == "3. 결혼·재혼운 (궁합) 풀이":
            u_product = st.radio("상세 풀이 항목:", _OPT_3, key="sub_category_3", on_change=stop_ai)
        elif main_category == "4. 이름 풀이 및 짓기":
            u_product = st.radio("이름 풀이 및 짓기 선택:", _OPT_4, key="sub_category_4", on_change=stop_ai)
        elif main_category == "5. 타 감명서 비교":
            u_product = st.radio("타 감명서 비교:", _OPT_5, key="sub_category_5", on_change=stop_ai)

        # 🗓️ 직접 실행 때도 '다음 달/다음 주'를 고르면 기준 날짜를 자동으로 맞춤 (신청서 경로와 같은 규칙)
        _sbp = st.session_state.get(f"order_period_sb_{str(u_product)[:3]}") or ""
        if str(u_product).startswith("1-3") and _sbp == "다음 달":
            _ny2, _nm2 = (_today_kst.year + 1, 1) if _today_kst.month == 12 else (_today_kst.year, _today_kst.month + 1)
            selected_target_date = dt_mod.date(_ny2, _nm2, 15)
            st.caption(f"📌 다음 달 풀이: 기준일을 {_ny2}년 {_nm2}월 15일로 맞춥니다.")
        elif str(u_product).startswith("1-4") and _sbp == "다음 주(일)":
            _wk2 = _today_kst - dt_mod.timedelta(days=(_today_kst.weekday() + 1) % 7)
            selected_target_date = _wk2 + dt_mod.timedelta(days=8)
            st.caption(f"📌 다음 주 풀이: 기준일을 {selected_target_date.month}월 {selected_target_date.day}일(월)로 맞춥니다.")

        st.markdown("---")
        
        def sync_partner_gender():
            u_val = st.session_state.get("u_g", "남성")
            st.session_state["f_g"] = "남성" if u_val == "여성" else "여성"
            stop_ai()

        def sync_user_gender():
            f_val = st.session_state.get("f_g", "여성")
            st.session_state["u_g"] = "여성" if f_val == "남성" else "남성"
            stop_ai()

        # =========================================================================
        # 🔍 [신청인] 사주간지 역산 UI
        # =========================================================================
        with st.expander("🔍 신청인 사주간지 역산", expanded=False):
            col_g1, col_g2 = st.columns(2)
            with col_g1: st.text_input("년주", key="u_ry_rev", on_change=stop_ai)
            with col_g2: st.text_input("월주", key="u_rm_rev", on_change=stop_ai)
            col_g3, col_g4 = st.columns(2)
            with col_g3: st.text_input("일주", key="u_rd_rev", on_change=stop_ai)
            with col_g4: st.text_input("시주", key="u_rt_rev", on_change=stop_ai)

            st.button("🔍 신청인 생년월일 자동입력", use_container_width=True, key="btn_user_rev", on_click=do_auto_fill_user)

            if 'rev_matches_user' in st.session_state and st.session_state['rev_matches_user']:
                matches = st.session_state['rev_matches_user']
                if len(matches) > 1:
                    st.success(f"💡 일치하는 생년월일이 **{len(matches)}건** 검색되었습니다.")
                    cur_y_val = st.session_state.get('s_y')
                    match_opts = [m['display'] for m in matches]
                    default_idx = 0
                    for idx, m in enumerate(matches):
                        if m['y'] == cur_y_val:
                            default_idx = idx; break

                    def on_select_user_match():
                        sel_str = st.session_state.get('user_match_selector')
                        for m in matches:
                            if m['display'] == sel_str:
                                st.session_state['s_y'] = m['y']
                                st.session_state['s_m'] = m['m']
                                st.session_state['s_d'] = m['d']
                                if m['t'] != "시간 모름":
                                    st.session_state['s_t'] = m['t']
                                    st.session_state['s_t_select'] = m['t']
                                break
                        stop_ai()

                    st.radio("📅 적용할 생년월일 선택:", options=match_opts, index=default_idx, key="user_match_selector", on_change=on_select_user_match)
                else:
                    st.success(f"✅ {matches[0]['display'].replace(chr(10), ' ')}")

            if 'rev_error_msg' in st.session_state:
                st.error(st.session_state['rev_error_msg'])
                del st.session_state['rev_error_msg']

        # 👤 신청인 기본 정보 입력
        st.markdown("<div style='font-family: \"Nanum Gothic\", sans-serif; font-size: 15px; font-weight: 900; color: #000000; margin-top: 14px; margin-bottom: 8px;'>👤 신청인 기본 정보</div>", unsafe_allow_html=True)
        _is43 = str(u_product).startswith("4-3")
        if _is43: st.caption("👶 신생아 이름짓기: 이름은 신청인(부모님) 이름이고, 성별·생년월일·태어난 시간은 신생아 기준으로 넣어 주세요.")
        name = st.text_input("신청인 이름" if _is43 else "이름", value=st.session_state.get("u_n", ""), placeholder="심청이", key="u_n", on_change=stop_ai)
        _ug_opts = ["여성", "남성"]
        gender = st.selectbox("신생아 성별" if _is43 else "성별", _ug_opts, index=_ug_opts.index(st.session_state.get("u_g_saved", "여성")), key="u_g", on_change=sync_partner_gender)
        st.session_state["u_g_saved"] = gender
        st.session_state["f_g_saved"] = "남성" if gender == "여성" else "여성"
        u_marital = st.selectbox("혼인여부", ["미혼", "기혼", "돌싱", "선택 없음"], key="u_m_stat", on_change=stop_ai,
                                 format_func=lambda x: {"기혼": "기혼 (사실혼·별거 포함)", "돌싱": "돌싱 (이혼·사별)"}.get(x, x))
        u_cal = st.selectbox("달력", ["양력", "음력(평달)", "음력(윤달)"], key="u_c", on_change=stop_ai)

        col_y, col_m, col_d = st.columns(3)
        _t_now = dt_mod.datetime.now(dt_mod.timezone(dt_mod.timedelta(hours=9)))
        _today_ymd = (_t_now.year, _t_now.month, _t_now.day)
        # 4-3(신생아 이름짓기)로 들어오면 생년월일을 오늘로, 나가면(오늘 그대로일 때만) 원래 기본값으로 되돌림
        if st.session_state.get("_prev_is43") != _is43:
            if _is43:
                st.session_state["s_y"], st.session_state["s_m"], st.session_state["s_d"] = _today_ymd
            elif (st.session_state.get("s_y"), st.session_state.get("s_m"), st.session_state.get("s_d")) == _today_ymd:
                st.session_state["s_y"], st.session_state["s_m"], st.session_state["s_d"] = 2000, 6, 15
            st.session_state["_prev_is43"] = _is43
        with col_y: b_year = st.number_input("년도", 1900, 2050, value=st.session_state.get("s_y", 2000), key="s_y", on_change=stop_ai)
        with col_m: b_month = st.number_input("월", 1, 12, value=st.session_state.get("s_m", 6), key="s_m", on_change=stop_ai)
        with col_d: b_day = st.number_input("일", 1, 31, value=st.session_state.get("s_d", 15), key="s_d", on_change=stop_ai)
        
        curr_t_val = st.session_state.get("s_t", idx_list[0])
        t_idx = idx_list.index(curr_t_val) if curr_t_val in idx_list else 0
        b_time = st.selectbox("신생아 태어난 시간" if _is43 else "태어난 시간", idx_list, index=t_idx, key="s_t_select", on_change=stop_ai)
        st.session_state["s_t"] = b_time
        _who_sig = f"{name}|{gender}|{b_year}-{b_month}-{b_day}|{b_time}"
        if "3-" in u_product:
            _who_sig += "|" + str(st.session_state.get("f_n", ""))
        if st.session_state.get("_who_sig") not in (None, _who_sig):
            st.session_state.pop('vip_stack_html', None)
        st.session_state["_who_sig"] = _who_sig

        if not any(f"2-{n}." in u_product for n in range(1, 6)):
            _concern_examples_admin = {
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
            _admin_placeholder = "속상한 일이나 궁금한 점을 자유롭게 적어주세요"
            for _code, _ex in _concern_examples_admin.items():
                if u_product.startswith(_code):
                    _admin_placeholder = "예) " + _ex
                    break

            st.text_area("💬 고민 상담 Q&A (선택사항)", value=st.session_state.get("user_concern", ""), placeholder=_admin_placeholder, key="user_concern", on_change=stop_ai)

        # 🌟 상품별 특수 입력 분기
        is_1person = not (main_category == "3. 결혼·재혼운 (궁합) 풀이" or "5-2." in u_product)
        is_2person = (main_category == "3. 결혼·재혼운 (궁합) 풀이") or ("5-2." in u_product)

        if is_1person:
            if any(u_product.startswith(_p) for _p in ("1-", "2-1", "2-2", "2-3", "2-4", "2-5")):
                is_vip_package = st.checkbox("👑 VIP 패키지 모드", value=st.session_state.get("is_vip_package_val", False), key="is_vip_package_val", on_change=stop_ai)
                if is_vip_package:
                    st.caption("💡 VIP 모드: 상품을 하나씩 순서대로 감명하면 이전 내용 위에 계속 쌓여서 저장됨.")
                    if st.button("🗑️ VIP 누적 내용 초기화", key="btn_vip_reset", use_container_width=True):
                        st.session_state['vip_stack_html'] = []
                        st.session_state.pop('saved_report_html', None)
                        st.success("VIP 누적 내용을 초기화했습니다.")
            if "2-1." in u_product: user_concern = st.text_input("💰 고민되는 금전 문제는?", key="user_concern", on_change=stop_ai)
            elif "2-2." in u_product: user_concern = st.text_input("💘 고민되는 연애/이성 문제는?", key="user_concern", on_change=stop_ai)
            elif "2-3." in u_product: user_concern = st.text_input("고민되는 진학 분야는?", key="user_concern", on_change=stop_ai)
            elif "2-4." in u_product: user_concern = st.text_input("고민되는 직업 분야는?", key="user_concern", on_change=stop_ai)
            elif "2-5." in u_product: user_concern = st.text_input("🩺 좋지 않은 건강 부위는?", key="user_concern", on_change=stop_ai)
            elif "2-6." in u_product:
                st.session_state['tackil_purpose'] = "이사"
                col_start, col_end = st.columns(2)
                start_date = col_start.date_input("시작일", key="moving_start", on_change=stop_ai)
                end_date = col_end.date_input("종료일", key="moving_end", on_change=stop_ai)
                st.date_input("함께 입주하는 배우자 생년월일 (선택)", value=None, min_value=dt_mod.date(1920, 1, 1), max_value=dt_mod.date.today(), key="move_partner_birth", on_change=stop_ai)
            elif "2-7." in u_product:
                st.session_state['tackil_purpose'] = "개업"
                col_start, col_end = st.columns(2)
                start_date = col_start.date_input("시작일", key="moving_start", on_change=stop_ai)
                end_date = col_end.date_input("종료일", key="moving_end", on_change=stop_ai)
                st.date_input("함께 개업하는 배우자·동업자 생년월일 (선택)", value=None, min_value=dt_mod.date(1920, 1, 1), max_value=dt_mod.date.today(), key="move_partner_birth", on_change=stop_ai)
            elif "5-1." in u_product:
                st.markdown("---")
                compare_mode = st.radio("대조 분석 모드", ["전통 명리학과 1:1 자동 대조", "외부 타 감명서 원문 대조"], index=0, key="compare_mode_1")
                if compare_mode == "외부 타 감명서 원문 대조":
                    other_reading_text = st.text_area("비교할 타 감명서 (사주) 원문을 넣어 주세요.", height=150, key="text_4_1")
                st.selectbox("비교할 풀이 종류 (자동이 틀렸을 때만 직접 고르세요)", ["자동(권장)", "1-1 사주팔자·운세 종합", "2-1 재물운", "2-2 연애운", "2-3 진학운", "2-4 직업운", "2-5 건강운"], key="compare_kind_1", on_change=stop_ai)

        # =========================================================================
        # 🔍 [상대방] 정보 및 사주간지 역산 UI
        # =========================================================================
        if is_2person:
            st.markdown("<hr style='border:1px dashed #C62828; margin:15px 0;'>", unsafe_allow_html=True)
            with st.expander("🔍 상대방 사주간지 역산", expanded=False):
                p_col_g1, p_col_g2 = st.columns(2)
                with p_col_g1: st.text_input("상대방 년주", key="p_ry_rev", on_change=stop_ai)
                with p_col_g2: st.text_input("상대방 월주", key="p_rm_rev", on_change=stop_ai)
                p_col_g3, p_col_g4 = st.columns(2)
                with p_col_g3: st.text_input("상대방 일주", key="p_rd_rev", on_change=stop_ai)
                with p_col_g4: st.text_input("상대방 시주", key="p_rt_rev", on_change=stop_ai)
                
                st.button("🔍 상대방 생년월일 자동입력", use_container_width=True, key="btn_partner_rev", on_click=do_auto_fill_partner)

                if 'rev_matches_partner' in st.session_state and st.session_state['rev_matches_partner']:
                    p_matches = st.session_state['rev_matches_partner']
                    if len(p_matches) > 1:
                        st.success(f"💡 상대방 일치 날짜가 **{len(p_matches)}건** 검색되었습니다.")
                        cur_p_y_val = st.session_state.get('p_y_in')
                        p_match_opts = [m['display'] for m in p_matches]
                        p_default_idx = 0
                        for idx, m in enumerate(p_matches):
                            if m['y'] == cur_p_y_val:
                                p_default_idx = idx; break

                        def on_select_partner_match():
                            sel_p_str = st.session_state.get('partner_match_selector')
                            for m in p_matches:
                                if m['display'] == sel_p_str:
                                    st.session_state['p_y_in'] = m['y']
                                    st.session_state['p_m_in'] = m['m']
                                    st.session_state['p_d_in'] = m['d']
                                    if m['t'] != "시간 모름":
                                        st.session_state['p_t_key'] = m['t']
                                        st.session_state['p_t_select'] = m['t']
                                    break
                            stop_ai()

                        st.radio("📅 적용할 상대방 생년월일 선택:", options=p_match_opts, index=p_default_idx, key="partner_match_selector", on_change=on_select_partner_match)
                    else:
                        st.success(f"✅ {p_matches[0]['display'].replace(chr(10), ' ')}")

                if 'rev_p_error_msg' in st.session_state:
                    st.error(st.session_state['rev_p_error_msg'])
                    del st.session_state['rev_p_error_msg']

            st.markdown("<div style='font-family: \"Nanum Gothic\", sans-serif; font-size: 16px; font-weight: 800; color: #111111; margin-top: 14px; margin-bottom: 8px;'>💕 상대방 기본 정보</div>", unsafe_allow_html=True)
            f_name = st.text_input("상대방 이름", value=st.session_state.get("f_n", ""), placeholder="홍길동", key="f_n", on_change=stop_ai)
            _fg_opts = ["남성", "여성"]
            f_gender = st.selectbox("상대방 성별", _fg_opts, index=_fg_opts.index(st.session_state.get("f_g_saved", "남성")), key="f_g", on_change=sync_user_gender)
            f_marital = st.selectbox("상대방 혼인여부", ["미혼", "기혼", "돌싱", "선택 없음"], key="f_m_stat", on_change=stop_ai,
                                     format_func=lambda x: {"기혼": "기혼 (사실혼·별거 포함)", "돌싱": "돌싱 (이혼·사별)"}.get(x, x))
            f_cal = st.selectbox("상대방 달력", ["양력", "음력(평달)", "음력(윤달)"], key="f_c", on_change=stop_ai)
            
            p_col1, p_col2, p_col3 = st.columns(3)
            with p_col1: f_y = st.number_input("년도(상대)", 1900, 2050, value=st.session_state.get("p_y_in", 1993), key="p_y_in", on_change=stop_ai)
            with p_col2: f_m = st.number_input("월(상대)", 1, 12, value=st.session_state.get("p_m_in", 8), key="p_m_in", on_change=stop_ai)
            with p_col3: f_d = st.number_input("일(상대)", 1, 31, value=st.session_state.get("p_d_in", 25), key="p_d_in", on_change=stop_ai)
            
            curr_p_t = st.session_state.get("p_t_key", idx_list[0])
            p_t_idx = idx_list.index(curr_p_t) if curr_p_t in idx_list else 0
            f_t = st.selectbox("태어난 시간(상대)", idx_list, index=p_t_idx, key="p_t_select", on_change=stop_ai)
            st.session_state["p_t_key"] = f_t

            if "3-2." in u_product:
                date_mode = st.radio("결혼 택일 방식", ["기간 선택", "특정일 지정"], key="radio_marriage_mode", on_change=stop_ai)
                if date_mode == "기간 선택":
                    col_start, col_end = st.columns(2)
                    start_date = col_start.date_input("시작일", key="start_date_m", on_change=stop_ai)
                    end_date = col_end.date_input("종료일", key="end_date_m", on_change=stop_ai)
                else:
                    target_date = st.date_input("결혼 예정일 선택", key="target_date_m", on_change=stop_ai)
            elif "3-3." in u_product:
                run_delivery_calc = st.checkbox("👶 출산택일 정밀 분석 가동", value=True, key="run_delivery_calc_cb", on_change=stop_ai)
                if run_delivery_calc:
                    today_dt = dt_mod.date.today()

                    def _sync_delivery_dates():
                        """마지막 생리 시작일·주기가 바뀌면 출산 희망 기간(탐색 시작·종료일)을 자동으로 맞춥니다. (이후 직접 고치셔도 됩니다)"""
                        try:
                            _s = engine.get_earliest_delivery_start(st.session_state['last_period_date'], st.session_state.get('period_cycle', 30))
                            st.session_state['delivery_start_date'] = _s
                            st.session_state['delivery_end_date'] = _s + dt_mod.timedelta(days=365)
                        except Exception:
                            pass
                        stop_ai()

                    last_period_date = st.date_input("마지막 생리 시작일 (산모)", value=today_dt, key="last_period_date", on_change=_sync_delivery_dates)
                    period_cycle = st.number_input("평균 생리 주기 (일, 산모)", 20, 45, value=30, key="period_cycle", on_change=_sync_delivery_dates)
                    try:
                        _auto_start = engine.get_earliest_delivery_start(last_period_date, period_cycle)
                    except Exception:
                        _auto_start = today_dt
                    col_d1, col_d2 = st.columns(2)
                    delivery_start_date = col_d1.date_input("탐색 시작일", value=_auto_start, key="delivery_start_date", on_change=stop_ai)
                    delivery_end_date = col_d2.date_input("탐색 종료일", value=_auto_start + dt_mod.timedelta(days=365), key="delivery_end_date", on_change=stop_ai)
                    baby_gender = st.radio("태아 성별", ["미정", "남아", "여아"], key="baby_gender", on_change=stop_ai)
                    delivery_mode = st.radio("분만 방식", ["미정", "제왕절개", "자연·유도분만"], key="delivery_mode", on_change=stop_ai, horizontal=True)
                    if delivery_mode == "제왕절개":
                        st.selectbox("수술 가능 시간 (병원 사정)", ["병원 진료시간에 맞춤 (평일 09:00~18:00 · 토 08:30~14:30 · 일 09:00~13:00 · 공휴일 휴진)", "24시간 가능 병원 (전 시간·공휴일 포함)"], key="csection_hours", on_change=stop_ai)
                    st.caption("※ 탐색 시작일은 '이번 달에 임신한다면 가장 이른 출산 가능일(임신 39주)'이고, 종료일은 거기서 1년 뒤입니다. 마지막 생리 시작일과 주기를 바꾸면 자동으로 다시 계산되며, 직접 고쳐도 됩니다.")

            elif "5-2." in u_product:
                st.markdown("---")
                compare_mode = st.radio("대조 분석 모드", ["전통 명리학과 1:1 자동 대조", "외부 타 감명서 원문 대조"], index=0, key="compare_mode_2")
                if compare_mode == "외부 타 감명서 원문 대조":
                    other_reading_text = st.text_area("비교할 타 감명서 (궁합) 원문을 넣어 주세요.", height=150, key="text_4_2")

        if is_2person and u_product.startswith("3-"):
            is_vip_package = st.checkbox("👑 VIP 패키지 모드", value=st.session_state.get("is_vip_package_val", False), key="is_vip_package_val", on_change=stop_ai)
            if is_vip_package:
                st.caption("💡 VIP 모드: 같은 커플의 궁합 상품을 하나씩 순서대로 감명하면 이전 내용 위에 계속 쌓여서 저장됩니다. (예: 3-1→3-2→3-3)")
                if st.button("🗑️ VIP 누적 내용 초기화", key="btn_vip_reset_2p", use_container_width=True):
                    st.session_state['vip_stack_html'] = []
                    st.session_state.pop('saved_report_html', None)
                    st.success("VIP 누적 내용을 초기화했습니다.")

        st.markdown("---")
        st.checkbox("🖋️ 낙관(인장) 미리보기", value=False, key="preview_sign_val", on_change=stop_ai)
        
        # 🚨 [가동 모터] 버튼을 눌렀을 때 엔진 활성화! 
        btn_single = st.button("✨ [초연 시공명리 풀이 가동]", key="btn_run", use_container_width=True, type="primary")

        btn_print = st.button("🖨️ 풀이 결과 인쇄 / PDF 저장", key="btn_print", use_container_width=True, type="secondary")
        if btn_print:
            _saved_html = st.session_state.get('saved_report_html', '')
            if not _saved_html:
                st.warning("⚠️ 먼저 [초연 시공명리 풀이 가동] 버튼으로 감명서를 만들어 주세요.")
            else:
                with st.spinner("📄 인쇄 준비 중입니다... (잠시만 기다려 주세요)"):
                    _pdf_bytes = generate_pdf_bytes(_saved_html)
                import pipeline_manager as _pm_chk
                _pn_err = getattr(_pm_chk, "LAST_PN_ERROR", "")
                if _pn_err: st.error(f"⚠️ 쪽번호 삽입 오류: {_pn_err}")
                else: st.caption("✅ 쪽번호 삽입됨")
                _pn = re.sub(r'[^\w가-힣]', '', re.sub(r'\d-\d\.\s*', '', str(u_product).split('(')[0]))
                _oid = str(st.session_state.get('last_order_id', '') or '')[:8]
                if str(u_product).startswith("3-") and 'm_name_val' in globals() and 'f_name_val' in globals():
                    _names = [re.sub(r'[^\w가-힣]', '', str(m_name_val)), re.sub(r'[^\w가-힣]', '', str(f_name_val))]
                else:
                    _names = [re.sub(r'[^\w가-힣]', '', str(st.session_state.get('u_n', '')))]
                _fname = "_".join([x for x in _names + [_pn, _oid] if x]) + ".pdf"
                st.download_button("⬇️ PDF 파일로 저장", data=_pdf_bytes, file_name=_fname, mime="application/pdf", key="dl_pdf_named")
                import base64 as _b64
                _pdf_b64 = _b64.b64encode(_pdf_bytes).decode('utf-8')
                components.html(f"""
                <script>
                var byteChars = atob("{_pdf_b64}");
                var byteNumbers = new Array(byteChars.length);
                for (var i = 0; i < byteChars.length; i++) {{ byteNumbers[i] = byteChars.charCodeAt(i); }}
                var byteArray = new Uint8Array(byteNumbers);
                var blob = new Blob([byteArray], {{type: 'application/pdf'}});
                var blobUrl = URL.createObjectURL(blob);
                var w = window.top.open(blobUrl, '_blank');
                if (w) {{ setTimeout(function() {{ w.print(); }}, 800); }}
                </script>
                """, height=0)

        if btn_single:
            check_u_name = st.session_state.get('u_n', '')
            check_f_name = st.session_state.get('f_n', '')

            if not check_u_name.strip(): 
                st.warning("⚠️ 신청인의 이름을 입력해 주세요.")
            elif (main_category == "5. 타 감명서 비교") and compare_mode == "외부 타 감명서 원문 대조" and not other_reading_text.strip():
                st.warning("⚠️ 타 감명서 원문을 입력해 주세요.")
            elif is_2person and not check_f_name.strip(): 
                st.warning("⚠️ 상대방의 이름을 입력해 주세요.")
            else:
                st.session_state['app_running'] = True
                for key in ['saved_report_html', 'saved_report_2', 'saved_report_gh_cover', 'saved_report_gh_m', 'saved_report_gh_f', 'saved_report_gh_g', 'saved_report_del', 'saved_report_iljin']:
                    if key in st.session_state: del st.session_state[key]

                if is_1person and run_iljin_calc:
                    st.session_state['need_calc'] = True
                    st.session_state['run_waterfall'] = True
                elif is_2person and run_delivery_calc:
                    st.session_state['need_calc'] = True
                    st.session_state['run_delivery_only'] = True
                else:
                    st.session_state['need_calc'] = True
                    st.session_state['run_waterfall'] = False
                    st.session_state['run_delivery_only'] = False
                st.rerun()

# ==============================================================================
# 🆕 이름 풀이 및 짓기 (4-) : 별도 화면으로 처리하고 기존 풀이 연산은 건너뜀
# ==============================================================================
if str(u_product).startswith("4-"):
    import naming_ui
    naming_ui.render_naming_page(engine, u_product, gender, name, b_year, b_month, b_day, b_time, u_cal, ai_func=call_claude_api, prompts_mod=prompts, html_views=html_views, choyeon_db=choyeon_db)
    st.stop()

# ==============================================================================
# 3. 메인 화면 범용 연산 및 AI 통변 모듈 연동부 
# ==============================================================================
if st.session_state.get('app_running', False):
    st.session_state['app_running'] = False  # 🛡️ 진입 즉시 플래그 리셋 (중간에 오류가 나도 다음 클릭에서 재실행되지 않도록 안전장치)

    klc = KoreanLunarCalendar()

    b_year = st.session_state.get("s_y", 2000)
    b_month = st.session_state.get("s_m", 6)
    b_day = st.session_state.get("s_d", 15)

    if "음력" in u_cal:
        is_leap = True if "윤달" in u_cal else False
        _ok = klc.setLunarDate(int(b_year), int(b_month), int(b_day), is_leap)
        if not _ok:
            st.error(f"⚠️ 음력 {int(b_year)}년 {int(b_month)}월 {int(b_day)}일({'윤달' if is_leap else '평달'})은 달력에 없는 날짜입니다. 평달/윤달 선택과 날짜를 확인해 주세요.")
            st.stop()
        sol_y, sol_m, sol_d = klc.solarYear, klc.solarMonth, klc.solarDay
        lun_y, lun_m, lun_d = int(b_year), int(b_month), int(b_day)
        leap_str = "윤달" if is_leap else "평달"
    else:
        klc.setSolarDate(int(b_year), int(b_month), int(b_day))
        sol_y, sol_m, sol_d = int(b_year), int(b_month), int(b_day)
        lun_y, lun_m, lun_d = klc.lunarYear, klc.lunarMonth, klc.lunarDay
        leap_str = "윤달" if klc.isIntercalation else "평달"
        
    curr_year = selected_target_date.year
    # 12월에 접수된 1-2(올해의 운세)는 새해(내년) 운세로 풀이
    _period_sel = (st.session_state.get('order_period', '') if is_admin_mode else (st.session_state.get(f"order_period_sb_{str(u_product)[:3]}") or ''))
    # 고객(또는 연구소)이 '새해'를 골랐으면 새해, '올해'를 골랐으면 올해, 고르지 않은 옛 주문은 예전처럼 12월이면 새해
    new_year_mode = (u_product.startswith("1-2") and (_period_sel == "새해" or (_period_sel == "" and selected_target_date.month == 12))) or (u_product.startswith("1-1") and selected_target_date.month == 12)
    if new_year_mode:
        curr_year += 1
    curr_m = selected_target_date.month if "1-3" in u_product else (engine.get_jeolgi_month_no(selected_target_date) if hasattr(engine, "get_jeolgi_month_no") else selected_target_date.month)
    curr_d = selected_target_date.day
    next_year = curr_year + 1
    
    age = curr_year - sol_y + 1
    u_icon = "♂️" if gender == "남성" else "♀️"
    today_str = selected_target_date.strftime("%Y년 %m월 %d일")

    def extract_time(time_str):
        if "모름" in time_str: return 0, 0
        match = re.search(r'(\d{2}):(\d{2})', time_str)
        return (int(match.group(1)), int(match.group(2))) if match else (0, 0)

    spinner_msg = f"⏳ [{u_product.strip()}] 시공명리 연산 및 정밀 통변 가동 중..."

    with st.spinner(spinner_msg):
        h, m = extract_time(b_time)
        is_lunar_val, is_leap_val = ("음력" in u_cal), ("윤달" in u_cal)
        
        try:
            g_res = engine.get_ganji_from_date(int(b_year), int(b_month), int(b_day), is_lunar_val, is_leap_val)
            d_pillar = g_res[2] if len(g_res) > 2 else "甲子"
            y_pillar = g_res[0] if len(g_res) > 0 else "甲子"
            m_pillar = g_res[1] if len(g_res) > 1 else "甲子"
        except Exception:
            y_pillar, m_pillar, d_pillar = "甲子", "甲子", "甲子"
            
        # 🚨 음력이면 반드시 양력으로 변환한 뒤 절기(태양황경) 계산에 넣어야 함
        s_year, s_month, s_day = int(b_year), int(b_month), int(b_day)
        if is_lunar_val:
            s_year, s_month, s_day = engine.lunar_to_solar(int(b_year), int(b_month), int(b_day), is_leap_val)

        lon = 0
        if hasattr(engine, 'get_true_year_month_pillar'):
            try:
                t_res = engine.get_true_year_month_pillar(s_year, s_month, s_day, h, m)
                if t_res and len(t_res) >= 2:
                    y_pillar = t_res[0]
                    m_pillar = t_res[1]
                    lon = t_res[2] if len(t_res) > 2 else 0
            except Exception:
                pass
        
        ds_hanja = engine.K2H_GAN.get(d_pillar[0], d_pillar[0])
        if "모름" in b_time:
            t_gan, t_ji = "", ""
        else:
            match = re.search(r'\((.*?)\)', b_time)
            raw_ji = match.group(1).replace('朝', '').replace('夜', '') if match else "子"
            t_ji = engine.K2H_JI.get(raw_ji, raw_ji)
            gan_arr = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸']
            ji_arr = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥']
            if ds_hanja in gan_arr and t_ji in ji_arr:
                d_idx, j_idx = gan_arr.index(ds_hanja), ji_arr.index(t_ji)
                t_gan = gan_arr[((d_idx % 5) * 2 + j_idx) % 10]
            else:
                t_gan = ""
         
        gans = [t_gan if t_gan else "-", d_pillar[0] if len(d_pillar)>0 else "甲", m_pillar[0] if len(m_pillar)>0 else "甲", y_pillar[0] if len(y_pillar)>0 else "甲"]
        jjis = [t_ji if t_ji else "-", d_pillar[1] if len(d_pillar)>1 else "子", m_pillar[1] if len(m_pillar)>1 else "子", y_pillar[1] if len(y_pillar)>1 else "子"]
        
        hs, ds, ms, ys = gans[0], gans[1], gans[2], gans[3]
        hb, db, mb, yb = jjis[0], jjis[1], jjis[2], jjis[3]
        
        base_dt = dt_mod.datetime(s_year, s_month, s_day, 12, 0)
        adj_mins = engine.get_total_time_adjustment(base_dt)
        utc_dt = base_dt - dt_mod.timedelta(hours=9) + dt_mod.timedelta(minutes=adj_mins)
        
        ys_idx = engine.GAN.index(ys) if ys in engine.GAN else 0
        order_dir = 1 if (ys_idx % 2 == 0) == (gender == '남성') else -1
        calc_d = engine.get_daeun_su_accurate(utc_dt, order_dir)
        direction_str = "순행" if order_dir == 1 else "역행"
        
        counts = {'목':0, '화':0, '토':0, '금':0, '수':0}
        for c in gans + jjis:
            oh = engine.get_color(c)
            if oh in counts: counts[oh] += 1

        yongshin_fact_str = engine.get_yongshin_analysis(counts, mb, ds, db, gans=[hs, ds, ms, ys], jjis=[hb, db, mb, yb]) if hasattr(engine, 'get_yongshin_analysis') else ""
        _yong_el = engine.get_yongshin_elements(yongshin_fact_str) if hasattr(engine, 'get_yongshin_elements') else {}

        guiin_map = {'甲':'丑, 未','乙':'子, 申','丙':'酉, 亥','丁':'酉, 亥','戊':'丑, 未','己':'子, 申','庚':'丑, 未','辛':'寅, 午','壬':'卯, 巳','癸':'卯, 巳'}
        guiin_str = guiin_map.get(ds_hanja, '없음')
        curr_y_ji = engine.JI[(curr_year - 1984) % 60 % 12]
        
        n_gong = engine.calculate_gongmang(ys, yb) or "-"
        i_gong = engine.calculate_gongmang(ds, db) or "-"
        # 공망 글자가 원국의 어느 자리(시지·일지·월지·년지)에 걸렸는지까지 함께 만든다
        _gm_pos_names = ["시지", "일지", "월지", "년지"]   # jjis 순서와 같음
        def _gm_text(gong):
            if not gong or gong == "-":
                return "공망 해당 없음"
            parts = []
            for c in gong:
                if c in ["-", " "]:
                    continue
                _gm_mean = {"시지": "시지(말년기·자녀)", "일지": "일지(나·배우자)", "월지": "월지(청년기·사회)", "년지": "년지(성장기·집안)"}
                where = [_gm_mean[_gm_pos_names[i]] for i, j in enumerate(jjis) if j == c]
                if not where:
                    continue
                parts.append(f"{c}({engine.get_ss(ds, c)}) → 원국 {'·'.join(where)}에 걸림")
            return ", ".join(parts) if parts else "원국에 같은 글자 없음"
        year_gongmang_sipseong = _gm_text(n_gong)
        day_gongmang_sipseong = _gm_text(i_gong)
        cur_samjae = engine.get_samjae(yb, curr_y_ji)
        samjae_color = "#C62828" if cur_samjae != "해당 없음" else "#555"
        
        sol_str_fmt = f"{sol_y}년 {sol_m:02d}월 {sol_d:02d}일"
        lun_str_fmt = f"{lun_y}년 {lun_m:02d}월 {lun_d:02d}일 ({leap_str})"
        time_str_fmt = f"{b_time}" if b_time != "시간 모름" else "시간 미상"
        
        if u_product.startswith("1-1"): report_title = "사주와 평생 운세 풀이"
        elif u_product.startswith("1-2"): report_title = (f"{curr_year}년 신년 운세 풀이" if new_year_mode else "올 해의 운세 풀이")
        elif u_product.startswith("1-3"): report_title = f"{selected_target_date.year}년 {curr_m}월 운세 풀이"
        elif u_product.startswith("1-4"): report_title = (lambda _s0: f"{_s0.month}/{_s0.day}~{(_s0 + dt_mod.timedelta(days=6)).month}/{(_s0 + dt_mod.timedelta(days=6)).day} 한 주의 운세 풀이")(selected_target_date - dt_mod.timedelta(days=(selected_target_date.weekday() + 1) % 7))
        elif u_product.startswith("2-1"): report_title = "재물운 특성화 풀이"
        elif u_product.startswith("2-2"): report_title = "연애운 특성화 풀이"
        elif u_product.startswith("2-3"): report_title = "진학운 특성화 풀이"
        elif u_product.startswith("2-4"): report_title = "직업운 특성화 풀이"
        elif u_product.startswith("2-5"): report_title = "건강운 특성화 풀이"
        elif u_product.startswith("2-6"): report_title = "이사 택일 추천"
        elif u_product.startswith("2-7"): report_title = "개업 택일 추천"
        elif u_product.startswith("3-1"):
            _ma, _mb = str(u_marital), str(st.session_state.get("f_m_stat", ""))
            if "기혼" in (_ma, _mb) and _ma != _mb:
                report_title = "궁합 풀이"
            elif "돌싱" in (_ma, _mb):
                report_title = "재혼운 (궁합) 풀이"
            else:
                report_title = "결혼운 (궁합) 풀이"
        elif u_product.startswith("3-2"): report_title = "결혼 택일 추천"
        elif u_product.startswith("3-3"): report_title = "출산 택일 추천"
        elif u_product.startswith("5-1"): report_title = "타 감명서 비교 (사주)"
        elif u_product.startswith("5-2"): report_title = "타 감명서 비교 (궁합)"
        else: report_title = "사주팔자 정밀 분석"

        # 🌟 대제목 렌더링
        main_title_html = html_views.get_main_title_html(report_title) if hasattr(html_views, 'get_main_title_html') else f"<h2 style='text-align:center;'>{report_title}</h2>"

        # ----------------------------------------------------------------------
        # 단일 분기: 2인용 vs 1인용 파트너 연산 및 표지 구성
        # ----------------------------------------------------------------------
        if is_2person:
            p_y = st.session_state.get('p_y_in', 2000)
            p_m = st.session_state.get('p_m_in', 6)
            p_d = st.session_state.get('p_d_in', 15)
            p_cal_val = st.session_state.get('f_c', "양력")
            p_is_lunar = "음력" in p_cal_val
            p_is_leap = "윤달" in p_cal_val
            p_time_str = st.session_state.get('p_t_key', "시간 모름")

            try:
                p_g_res = engine.get_ganji_from_date(p_y, p_m, p_d, p_is_lunar, p_is_leap)
                p_y_p = p_g_res[0] if len(p_g_res) > 0 else "甲子"
                p_m_p = p_g_res[1] if len(p_g_res) > 1 else "甲子"
                p_d_p = p_g_res[2] if len(p_g_res) > 2 else "甲子"

                p_ds_hanja = engine.K2H_GAN.get(p_d_p[0], p_d_p[0])
                if "모름" in p_time_str:
                    p_t_gan, p_t_ji = "?", "?"
                else:
                    match = re.search(r'\((.*?)\)', p_time_str)
                    raw_ji = match.group(1).replace('朝', '').replace('夜', '') if match else "子"
                    p_t_ji = engine.K2H_JI.get(raw_ji, raw_ji)
                    gan_arr = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸']
                    ji_arr = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥']
                    if p_ds_hanja in gan_arr and p_t_ji in ji_arr:
                        d_idx, j_idx = gan_arr.index(p_ds_hanja), ji_arr.index(p_t_ji)
                        p_t_gan = gan_arr[((d_idx % 5) * 2 + j_idx) % 10]
                    else:
                        p_t_gan = "?"
                
                partner_bazi = [f"{p_t_gan}{p_t_ji}", p_d_p, p_m_p, p_y_p]
            except Exception:
                partner_bazi = ["甲子", "甲子", "甲子", "甲子"]

            st.session_state['partner_bazi'] = partner_bazi

            curr_yr_for_age = dt_mod.datetime.now(pytz.timezone('Asia/Seoul')).year
            p_age_val = curr_yr_for_age - p_y + 1
            
            f_gender_val = st.session_state.get("f_g", "여성")
            p_name_val = st.session_state.get("f_n", "상대방")
            p_time_val = p_time_str
            
            p_klc = KoreanLunarCalendar()
            if p_is_lunar:
                if not p_klc.setLunarDate(int(p_y), int(p_m), int(p_d), p_is_leap):
                    st.error("⚠️ 상대방의 음력 날짜가 달력에 없습니다. 평달/윤달 선택과 날짜를 확인해 주세요.")
                    st.stop()
                p_sol_str_val = f"{p_klc.solarYear}년 {p_klc.solarMonth:02d}월 {p_klc.solarDay:02d}일"
                p_lun_str_val = f"{p_y}년 {int(p_m):02d}월 {int(p_d):02d}일 ({'윤달' if p_is_leap else '평달'})"
            else:
                p_klc.setSolarDate(int(p_y), int(p_m), int(p_d))
                p_sol_str_val = f"{p_y}년 {int(p_m):02d}월 {int(p_d):02d}일"
                p_leap_txt = "윤달" if getattr(p_klc, 'isIntercalation', False) else "평달"
                p_lun_str_val = f"{p_klc.lunarYear}년 {p_klc.lunarMonth:02d}월 {p_klc.lunarDay:02d}일 ({p_leap_txt})"
            
            m_name_val = name if gender == "남성" else p_name_val
            m_age_val = age if gender == "남성" else p_age_val
            m_sol_val = sol_str_fmt if gender == "남성" else p_sol_str_val
            m_lun_val = lun_str_fmt if gender == "남성" else p_lun_str_val
            m_time_val = time_str_fmt if gender == "남성" else p_time_val

            f_name_val = p_name_val if gender == "남성" else name
            f_age_val = p_age_val if gender == "남성" else age
            f_sol_val = p_sol_str_val if gender == "남성" else sol_str_fmt
            f_lun_val = p_lun_str_val if gender == "남성" else lun_str_fmt
            f_time_val = p_time_val if gender == "남성" else time_str_fmt

            # 🎯 2인용 궁합 표지: 남명(♂️)과 여명(♀️) 데이터를 정확한 자리에 고정 바인딩
            cover_html = html_views.get_couple_cover(
                APP_VERSION, 
                report_title, 
                "♂️", 
                m_name_val, 
                m_age_val, 
                m_sol_val, 
                m_lun_val, 
                m_time_val,
                "♀️", 
                f_name_val, 
                f_age_val, 
                f_sol_val, 
                f_lun_val, 
                f_time_val, 
                today_str
            )
            
            male_data_pack = [f"{hs}{hb}", f"{ds}{db}", f"{ms}{mb}", f"{ys}{yb}"] if gender == "남성" else partner_bazi
            female_data_pack = partner_bazi if gender == "남성" else [f"{hs}{hb}", f"{ds}{db}", f"{ms}{mb}", f"{ys}{yb}"]
            
            try:
                if hasattr(engine, 'UniversalPrintableGunghap'):
                    gh_engine = engine.UniversalPrintableGunghap(m_name_val, f_name_val, male_data_pack, female_data_pack)
                    gh_engine.run_universal_logic()
                    gh_score = gh_engine.final_score
                    gh_grade = gh_engine.grade
                else:
                    gh_score = 0
                    gh_grade = ""
            except Exception as e:
                st.error(f"⚠️ 궁합 엔진 오류: {e}")
                gh_score, gh_grade = 0, "점수 산출 불가"

            
        else:
            # 🎯 1인용 개인 모드: 1인용 표지(get_personal_cover, 8개 인자) 호출
            gh_score = 0
            gh_grade = ""
            partner_bazi = ["?", "?", "?", "?"]

            cover_html = html_views.get_personal_cover(
                APP_VERSION, 
                report_title, 
                u_icon, 
                name, 
                sol_str_fmt, 
                lun_str_fmt, 
                time_str_fmt, 
                today_str
            )

        info_h = html_views.get_info_header(u_icon, name, gender, u_marital, age, sol_str_fmt, lun_str_fmt, time_str_fmt)
        table_html = html_views.generate_saju_table_data(gans, jjis, ds, gender, engine)
        master_bar_html = html_views.get_master_bar(calc_d, counts['목'], counts['화'], counts['토'], counts['금'], counts['수'], guiin_str, n_gong, i_gong, samjae_color, cur_samjae, yongshin_text=(yongshin_fact_str if 'yongshin_fact_str' in locals() else engine.get_yongshin_analysis(counts, mb, ds, db)))
        intro_html = html_views.get_intro_html()
        
        # ----------------------------------------------------------------------
        # 신청인 대운표 연산
        # ----------------------------------------------------------------------
        c_idx = engine.GAN.index(ms) if ms in engine.GAN else 0
        j_idx = engine.JI.index(mb) if mb in engine.JI else 0
        cur_dw_idx = max(0, (age - calc_d) // 10)
        dw_g_cur = engine.GAN[(c_idx + (cur_dw_idx+1)*order_dir)%10]
        dw_j_cur = engine.JI[(j_idx + (cur_dw_idx+1)*order_dir)%12]
        
        # 🚨 [핵심 수술]: 오염된 yb, db 변수 대신 세션에서 순수 '년지/일지 한자'를 직접 추출
        actual_yb = st.session_state['global_jjis'][3] if 'global_jjis' in st.session_state else yb
        actual_db = st.session_state['global_jjis'][1] if 'global_jjis' in st.session_state else db
        
        daewun_data_list = []
        for i in range(10):
            val = i * 10 + calc_d
            c_hangul = engine.GAN[(c_idx + (i + 1) * order_dir) % 10] if ms in engine.GAN else "-"
            j_hangul = engine.JI[(j_idx + (i + 1) * order_dir) % 12] if mb in engine.JI else "-"
            c_hanja = engine.K2H_GAN.get(c_hangul, c_hangul)
            j_hanja = engine.K2H_JI.get(j_hangul, j_hangul)
            is_active = (val <= age < val + 10)
            u_sung_val = engine.get_unsung(ds_hanja, j_hanja) if j_hanja != "-" else "-"
            
            # 년지 12신살 (정화된 actual_yb 사용)
            y_shin_val = engine.get_12_shinsal(actual_yb, j_hangul) if j_hangul != "-" else "-"
            
            # 🚨 일지 12신살 (정화된 actual_db 사용 - 변수 충돌 영구 박멸!)
            d_shin_val = engine.get_12_shinsal(actual_db, j_hangul) if j_hangul != "-" else "-"
            
            daewun_data_list.append({
                "age_range": f"{val}~{val+9}세", "ss_gan": engine.get_ss(ds_hanja, c_hangul),
                "c_hanja": c_hanja, "c_hangul": c_hangul, "j_hanja": j_hanja, "j_hangul": j_hangul,
                "ss_ji": engine.get_ss(ds_hanja, j_hangul), "un_sung": u_sung_val,
                "y_shinsal": y_shin_val, "d_shinsal": d_shin_val, "is_current": is_active, "is_first": (i == 0)
            })

        # 해마다 그해의 대운 지지 (창고 개고 계산용)
        _dw_by_year = {}
        for _d in daewun_data_list:
            _a0 = int(str(_d['age_range']).split('~')[0])
            for _k in range(10):
                _dw_by_year[int(sol_y) + _a0 - 1 + _k] = _d['j_hangul']
        un_html = html_views.generate_daewun_layout(daewun_data_list, direction_str, calc_d, get_oh_class)

        # [추가] 십성의 흐름 그래프 (3. 운의 흐름 분석 → 1) 대운의 흐름 자리에 들어감)
        try:
            import flow_chart
            flow_html = flow_chart.build_flow_html(engine, ds_hanja, gans, jjis, int(sol_y), daewun_data_list, curr_year, height=300)
        except Exception as _fe:
            flow_html = ""
            st.warning(f"⚠️ [십성의 흐름] 그림표를 만들지 못했습니다: {type(_fe).__name__}: {_fe}")
        # [추가] 1-2 올해 운세용: 현재 대운 10년 그래프
        try:
            flow_html_dw = flow_chart.build_flow_dev_year_html(engine, ds_hanja, gans, jjis, int(sol_y), daewun_data_list, curr_year)
        except Exception as _fe2:
            flow_html_dw = ""
            st.warning(f"⚠️ [십성의 흐름 · 대운 10년] 그림표를 만들지 못했습니다: {type(_fe2).__name__}: {_fe2}")
        # [추가] 1-3 월운용: 올해 월별 그래프
        try:
            flow_html_mo = flow_chart.build_flow_month_html(engine, ds_hanja, gans, jjis, int(sol_y), daewun_data_list, curr_year, selected_target_date.month)
        except Exception as _fe3:
            flow_html_mo = ""
            st.warning(f"⚠️ [십성의 흐름 · 월별] 그림표를 만들지 못했습니다: {type(_fe3).__name__}: {_fe3}")
        # [추가] 5-1: 타 감명서 원문을 읽고 비교할 풀이(1-1 또는 2-1~2-5)를 고른다
        def 비교_종류_고르기(text, choice="자동(권장)"):
            """타 감명서 원문을 읽고 어떤 풀이(1-1 종합, 2-1 재물, 2-2 연애, 2-3 진학, 2-4 직업, 2-5 건강)와 비교할지 고른다."""
            _names = {"1-1": "1-1 사주팔자·운세 종합", "2-1": "2-1 재물운", "2-2": "2-2 연애운",
                      "2-3": "2-3 진학운", "2-4": "2-4 직업운", "2-5": "2-5 건강운"}
            for _k in _names:
                if str(choice).startswith(_k):
                    return _k, _names[_k] + " (직접 선택)"
            _t = str(text or "")
            _kw = {
                "2-1": ["재물", "금전", "재산", "사업", "투자", "재테크", "수입", "월급", "부자", "식상생재", "재운", "돈", "돈벼락", "물질", "땅값", "부동산", "거부", "억대", "재복", "재물복"],
                "2-2": ["연애", "이성", "배우자", "결혼", "애인", "남편", "아내", "부부", "도화", "이혼", "궁합"],
                "2-3": ["진학", "학업", "공부", "시험", "합격", "입시", "대학", "성적", "수능", "문창", "학당", "학교"],
                "2-4": ["직업", "적성", "직장", "취업", "진로", "승진", "이직", "공직", "전문직", "직종"],
                "2-5": ["건강", "질병", "체질", "수술", "허약", "오장", "통증", "병원", "수명"],
            }
            _general = ["성격", "격국", "용신", "신강", "신약", "일간", "일주", "조후", "부모", "형제", "십성", "인성", "식상", "관성", "비겁", "편인", "편관", "정관", "식신", "육친", "투간", "월령"]
            _sc = {k: sum(_t.count(w) for w in ws) for k, ws in _kw.items()}
            _gen = sum(_t.count(w) for w in _general)
            _rank = sorted(_sc.items(), key=lambda x: -x[1])
            (_top, _top_n), (_sec, _sec_n) = _rank[0], _rank[1]
            if _top_n >= 4 and _top_n >= 2 * _gen and _top_n >= 1.5 * _sec_n:
                return _top, _names[_top] + " (자동 선택: 재물·연애 등 한 주제가 두드러짐)"
            return "1-1", _names["1-1"] + " (자동 선택: 종합 감명서 또는 한 주제가 뚜렷하지 않음)"
        _kind_5_1, _kind_5_1_label = "1-1", ""
        if str(u_product).startswith("5-1"):
            _kind_5_1, _kind_5_1_label = 비교_종류_고르기(st.session_state.get("text_4_1", "") if st.session_state.get("compare_mode_1") == "외부 타 감명서 원문 대조" else "", st.session_state.get("compare_kind_1", "자동(권장)"))
        # [추가] 2-1~2-4 테마별: 인생 전체 그림 + 테마 강조선
        try:
            _is_m = str(st.session_state.get('u_g', '여성')).startswith("남")
            _th = None
            _pk = _kind_5_1 if str(u_product).startswith("5-1") else str(u_product)
            if _pk.startswith("2-1"): _th = (["재성"], ["식상"], "재물", ["비겁"])
            elif _pk.startswith("2-2"): _th = (["재성"] if _is_m else ["관성"], ["식상"] if _is_m else ["재성"], "연애", ["비겁"] if _is_m else ["식상"])
            elif _pk.startswith("2-3"): _th = (["인성"], ["식상"], "학업", ["재성"])
            elif _pk.startswith("2-4"): _th = (["관성"], ["인성"], "직업", ["식상"])
            elif _pk.startswith("2-5"): _th = (["비겁"], ["인성"], "건강", ["관성"])
            flow_html_th = flow_chart.build_flow_html(engine, ds_hanja, gans, jjis, int(sol_y), daewun_data_list, curr_year, title=f"[ 다섯 기운의 흐름 · {_th[2]} ]", focus=_th[0], sub=_th[1], contra=_th[3]) if _th else ""
        except Exception as _fe5:
            flow_html_th = ""
            st.warning(f"⚠️ [십성의 흐름 · 테마] 그림표를 만들지 못했습니다: {type(_fe5).__name__}: {_fe5}")
        daewun_full_fact_str = " / ".join([f"{dw['age_range']}({dw['c_hanja']}{dw['j_hanja']})" for dw in daewun_data_list])

        # 🚨 초연시공명리 폭포수 체용: 각 대운의 전반기(천간)/후반기(지지) 체(십성 그룹)를 과거~현재 대운까지만 산출
        _current_dw_idx = next((idx for idx, dw in enumerate(daewun_data_list) if dw['is_current']), 0)
        daewun_che_flow_str = engine.get_daewun_che_flow_str(daewun_data_list)
        # 과거~현재 대운 지지가 원국 지지와 맺는 합충·삼합·방합 (미래 대운은 제외)
        daewun_relation_all_str = " / ".join(
            f"{dw['age_range']}({dw['c_hanja']}{dw['j_hanja']}): "
            + engine.get_unun_relation_facts([hb, db, mb, yb], dw['j_hanja'], "대운", gans=[hs, ds, ms, ys], u_g=dw['c_hanja'], yong=_yong_el)
            for _i, dw in enumerate(daewun_data_list)
            if _i <= _current_dw_idx and dw['j_hanja'] != "-"
        )
        guiin_branches = [b.strip() for b in guiin_str.split(",")] if guiin_str != '없음' else []
        target_shinsal_names = ["년살", "망신살", "역마살"]
        cheon_eul_daewun_matches = [f"{dw['age_range']}({dw['c_hanja']}{dw['j_hanja']})" for dw in daewun_data_list if dw['j_hanja'] in guiin_branches]
        shinsal_daewun_matches = []
        gosin_gwasook_ji, gosin_gwasook_label = engine.get_goshin_gwasook_ji(db, gender) if hasattr(engine, 'get_goshin_gwasook_ji') else (None, None)
        gosin_gwasook_daewun_matches = [f"{dw['age_range']}({dw['c_hanja']}{dw['j_hanja']})" for dw in daewun_data_list if gosin_gwasook_ji and dw['j_hanja'] == gosin_gwasook_ji]

        for dw in daewun_data_list:
            hits = [s for s in [dw.get('y_shinsal'), dw.get('d_shinsal')] if s in target_shinsal_names]
            if hits and int(str(dw['age_range']).split('~')[0]) < 90:
                shinsal_daewun_matches.append(f"{dw['age_range']}({dw['c_hanja']}{dw['j_hanja']}): {'/'.join(dict.fromkeys(hits))}")
        # ----------------------------------------------------------------------
        # 상대방 대운표 연산 (2인용 전용)
        # ----------------------------------------------------------------------
        p_un_html = ""
        p_daewun_che_flow_str = ""
        p_daewun_relation_all_str = ""
        couple_daewun_overlap_str = ""
        couple_dw_wave_score, couple_dw_wave_str = None, ""
        couple_sewun_m_str, couple_sewun_f_str, couple_year_ganji_str = "", "", ""
        p_info_h, p_table_html, p_master_bar_html = "", "", ""

        if is_2person:
            try:
                p_ys = partner_bazi[3][0] if len(partner_bazi[3]) > 0 else "甲"
                p_yb = partner_bazi[3][1] if len(partner_bazi[3]) > 1 else "子"
                p_ms = partner_bazi[2][0] if len(partner_bazi[2]) > 0 else "甲"
                p_mb = partner_bazi[2][1] if len(partner_bazi[2]) > 1 else "子"
                p_ds = partner_bazi[1][0] if len(partner_bazi[1]) > 0 else "甲"
                p_db = partner_bazi[1][1] if len(partner_bazi[1]) > 1 else "子"
                p_ds_hanja = engine.K2H_GAN.get(p_ds, p_ds)
                
                p_ys_idx = engine.GAN.index(p_ys) if p_ys in engine.GAN else 0
                p_order_dir = 1 if (p_ys_idx % 2 == 0) == (f_gender_val == '남성') else -1
                
                # 🚨 상대방도 음력이면 반드시 양력으로 변환한 뒤 대운수 계산에 넣어야 함
                p_s_year, p_s_month, p_s_day = int(p_y), int(p_m), int(p_d)
                if p_is_lunar:
                    p_s_year, p_s_month, p_s_day = engine.lunar_to_solar(int(p_y), int(p_m), int(p_d), p_is_leap)

                p_base_dt = dt_mod.datetime(p_s_year, p_s_month, p_s_day, 12, 0)
                p_adj_mins = engine.get_total_time_adjustment(p_base_dt)
                p_utc_dt = p_base_dt - dt_mod.timedelta(hours=9) + dt_mod.timedelta(minutes=p_adj_mins)
                
                p_calc_d = engine.get_daeun_su_accurate(p_utc_dt, p_order_dir)
                p_direction_str = "순행" if p_order_dir == 1 else "역행"
                
                p_c_idx = engine.GAN.index(p_ms) if p_ms in engine.GAN else 0
                p_j_idx = engine.JI.index(p_mb) if p_mb in engine.JI else 0
                
                p_daewun_data_list = []
                for i in range(10):
                    p_val = i * 10 + p_calc_d
                    p_c_hangul = engine.GAN[(p_c_idx + (i + 1) * p_order_dir) % 10] if p_ms in engine.GAN else "-"
                    p_j_hangul = engine.JI[(p_j_idx + (i + 1) * p_order_dir) % 12] if p_mb in engine.JI else "-"
                    p_c_hanja = engine.K2H_GAN.get(p_c_hangul, p_c_hangul) if p_c_hangul != "-" else "-"
                    p_j_hanja = engine.K2H_JI.get(p_j_hangul, p_j_hangul) if p_j_hangul != "-" else "-"
                    p_is_active = (p_val <= p_age_val < p_val + 10)
                    p_u_sung_val = engine.get_unsung(p_ds_hanja, p_j_hanja) if p_j_hanja != "-" else "-"
                    p_y_shin_val = engine.get_12_shinsal(p_yb, p_j_hangul) if p_j_hangul != "-" else "-"
                    p_db_hanja_for_shinsal = engine.K2H_JI.get(p_db, p_db)
                    p_d_shin_val = engine.get_12_shinsal(p_db_hanja_for_shinsal, p_j_hangul) if p_j_hangul != "-" else "-"
                    if not p_d_shin_val or p_d_shin_val == "-":
                        p_d_shin_val = engine.get_12_shinsal(p_db, p_j_hangul) if p_j_hangul != "-" else "-"
                    
                    p_daewun_data_list.append({
                        "age_range": f"{p_val}~{p_val+9}세", "ss_gan": engine.get_ss(p_ds_hanja, p_c_hangul),
                        "c_hanja": p_c_hanja, "c_hangul": p_c_hangul, "j_hanja": p_j_hanja, "j_hangul": p_j_hangul,
                        "ss_ji": engine.get_ss(p_ds_hanja, p_j_hangul), "un_sung": p_u_sung_val,
                        "y_shinsal": p_y_shin_val, "d_shinsal": p_d_shin_val, "is_current": p_is_active, "is_first": (i == 0)
                    })

                p_daewun_che_flow_str = engine.get_daewun_che_flow_str(p_daewun_data_list, p_direction_str)
                _m_info = {'birth_year': int(sol_y), 'dw': daewun_data_list}
                _f_info = {'birth_year': int(p_s_year), 'dw': p_daewun_data_list}
                couple_daewun_overlap_str = engine.get_couple_daewun_overlap_str(*((_m_info, _f_info) if gender == "남성" else (_f_info, _m_info)))
                p_un_html = html_views.generate_daewun_layout(p_daewun_data_list, p_direction_str, p_calc_d, get_oh_class)
                
                p_gans = [partner_bazi[0][0] if len(partner_bazi[0])>0 else "-", partner_bazi[1][0] if len(partner_bazi[1])>0 else "甲", partner_bazi[2][0] if len(partner_bazi[2])>0 else "甲", partner_bazi[3][0] if len(partner_bazi[3])>0 else "甲"]
                p_jjis = [partner_bazi[0][1] if len(partner_bazi[0])>1 else "-", partner_bazi[1][1] if len(partner_bazi[1])>1 else "子", partner_bazi[2][1] if len(partner_bazi[2])>1 else "子", partner_bazi[3][1] if len(partner_bazi[3])>1 else "子"]

                # 🆕 상대방의 과거~현재 대운 지지가 원국과 맺는 합충 (미래 대운은 제외) — 신청자 쪽 daewun_relation_all_str과 같은 방식
                try:
                    _p_cur_idx = next((idx for idx, dw in enumerate(p_daewun_data_list) if dw['is_current']), 0)
                    p_daewun_relation_all_str = " / ".join(
                        f"{dw['age_range']}({dw['c_hanja']}{dw['j_hanja']}): "
                        + engine.get_unun_relation_facts(p_jjis, dw['j_hanja'], "대운", gans=p_gans, u_g=dw['c_hanja'])
                        for _i, dw in enumerate(p_daewun_data_list)
                        if _i <= _p_cur_idx and dw['j_hanja'] != "-"
                    )
                except Exception:
                    p_daewun_relation_all_str = ""

                # 🚨 [3-1 궁합] 두 사람의 올해·내년 세운 사실과 연도별 간지표 (AI가 일반론으로 쓰지 않도록)
                def _gz_of_year(_ty):
                    _b = (_ty - 1984) % 60
                    _c = engine.K2H_GAN.get(engine.GAN[_b % 10], engine.GAN[_b % 10])
                    _j = engine.K2H_JI.get(engine.JI[_b % 12], engine.JI[_b % 12])
                    return _c, _j
                def _sewun_fact_for(_ty, _ds_h, _gans, _jis):
                    _c, _j = _gz_of_year(_ty)
                    _rel = engine.get_unun_relation_facts(_jis, _j, "세운", gans=_gans, u_g=_c)
                    return f"{_ty}년({_c}{_j}): 천간 {engine.get_ss(_ds_h, _c)}, 지지 {engine.get_ss(_ds_h, _j)} / {_rel}"

                _my_sw = " / ".join(_sewun_fact_for(_y, ds_hanja, [hs, ds, ms, ys], [hb, db, mb, yb]) for _y in (curr_year, curr_year + 1))
                _pt_sw = " / ".join(_sewun_fact_for(_y, p_ds_hanja, p_gans, p_jjis) for _y in (curr_year, curr_year + 1))
                couple_sewun_m_str, couple_sewun_f_str = (_my_sw, _pt_sw) if gender == "남성" else (_pt_sw, _my_sw)
                couple_year_ganji_str = " / ".join(f"{_y}년({''.join(_gz_of_year(_y))})" for _y in range(curr_year, curr_year + 21))
                p_counts = {'목':0, '화':0, '토':0, '금':0, '수':0}
                for c in p_gans + p_jjis:
                    p_oh = engine.get_color(c)
                    if p_oh in p_counts: p_counts[p_oh] += 1
                try:
                    _p_yong_str = engine.get_yongshin_analysis(p_counts, p_mb, p_ds, p_db)
                    _my_y, _pt_y = yongshin_fact_str, _p_yong_str
                    if gender == "남성":
                        couple_dw_wave_score, couple_dw_wave_str = engine.get_daewun_wave_compare(_m_info, _f_info, _my_y, _pt_y)
                    else:
                        couple_dw_wave_score, couple_dw_wave_str = engine.get_daewun_wave_compare(_f_info, _m_info, _pt_y, _my_y)
                except Exception:
                    couple_dw_wave_score, couple_dw_wave_str = None, "대운 물결 비교 정보 없음"

                p_guiin_str = guiin_map.get(p_ds_hanja, '없음')
                p_n_gong = engine.calculate_gongmang(p_ys, p_yb) or "-"
                p_i_gong = engine.calculate_gongmang(p_ds, p_db) or "-"
                p_samjae = engine.get_samjae(p_yb, curr_y_ji)
                p_samjae_color = "#C62828" if p_samjae != "해당 없음" else "#555"

                p_info_h = html_views.get_info_header("♀️" if f_gender_val=="여성" else "♂️", p_name_val, f_gender_val, st.session_state.get("f_m_stat","미혼"), p_age_val, p_sol_str_val, p_lun_str_val, p_time_val)
                p_table_html = html_views.generate_saju_table_data(p_gans, p_jjis, p_ds, f_gender_val, engine)
                p_master_bar_html = html_views.get_master_bar(p_calc_d, p_counts['목'], p_counts['화'], p_counts['토'], p_counts['금'], p_counts['수'], p_guiin_str, p_n_gong, p_i_gong, p_samjae_color, p_samjae, yongshin_text=engine.get_yongshin_analysis(p_counts, p_mb, p_ds, p_db, gans=p_gans, jjis=p_jjis))
            except Exception:
                p_un_html = "<p style='text-align:center;'>상대방 대운 연산 중</p>"

            # 🌟 궁합 점수의 '인생 흐름의 조화' 항목: 두 사람의 현재 대운 지지를 넘겨 정확히 재산출
            try:
                _p_cur = [d for d in p_daewun_data_list if d.get('is_current')] if 'p_daewun_data_list' in locals() else []
                _p_dw_ji = _p_cur[0]['j_hanja'] if _p_cur else None
                _m_dw_ji, _f_dw_ji = (dw_j_cur, _p_dw_ji) if gender == "남성" else (_p_dw_ji, dw_j_cur)
                if hasattr(engine, 'UniversalPrintableGunghap') and 'male_data_pack' in locals():
                    gh_engine = engine.UniversalPrintableGunghap(m_name_val, f_name_val, male_data_pack, female_data_pack, _m_dw_ji, _f_dw_ji, dw_wave=couple_dw_wave_score)
                    gh_engine.run_universal_logic()
                    gh_score = gh_engine.final_score
                    gh_grade = gh_engine.grade
            except Exception as e:
                st.error(f"⚠️ 궁합 점수 재산출 오류: {e}")

            # 👶 3-3 출산 택일: 부모의 출산 시점 대운까지 반영하여 추천일 TOP5 계산
            if u_product.startswith("3-3"):
                try:
                    _d_start = st.session_state.get('delivery_start_date', dt_mod.date.today())
                    _d_end = st.session_state.get('delivery_end_date', _d_start + dt_mod.timedelta(days=365))
                    _pa = {'birth_year': int(sol_y), 'dw': daewun_data_list}
                    _pp = {'birth_year': int(p_s_year) if 'p_s_year' in locals() else int(p_y), 'dw': p_daewun_data_list if 'p_daewun_data_list' in locals() else []}
                    _parent_dw_info = {'아버지': _pa if gender == "남성" else _pp, '어머니': _pp if gender == "남성" else _pa}
                    _d_mode = st.session_state.get('delivery_mode', '미정')
                    _hosp = engine.HOSPITAL_HOURS_24H if st.session_state.get('csection_hours', '').startswith("24시간") else engine.HOSPITAL_HOURS_DEFAULT
                    _d_ji = '子丑寅卯辰巳午未申酉戌亥'
                    delivery_best_days = engine.get_optimized_delivery_days(
                        _d_start, _d_end, male_data_pack, female_data_pack,
                        st.session_state.get('last_period_date', None),
                        st.session_state.get('period_cycle', 30),
                        parent_dw_info=_parent_dw_info,
                        baby_gender=st.session_state.get('baby_gender', '미정'),
                        delivery_mode=_d_mode,
                        csection_ji=_d_ji,
                        hospital_hours=_hosp)
                    delivery_top5_str = engine.get_delivery_facts_str(delivery_best_days, baby_gender=st.session_state.get('baby_gender', '미정'))
                except Exception as e:
                    st.error(f"⚠️ 출산 택일 계산 오류: {e}")

        # ----------------------------------------------------------------------
        # 세운 및 월운 연산
        # ----------------------------------------------------------------------
        current_daewun_age = max(0, int(cur_dw_idx) * 10 + int(calc_d))
        start_year = int(sol_y) + current_daewun_age - 1

        se_content = ""
        sewun_years_list = []
        cheon_eul_sewun_matches = []
        shinsal_sewun_matches = []
        gosin_gwasook_sewun_matches = []

        # 🚨 초연시공명리 폭포수 체용: 일주 자체 그룹과 현재 대운 활성 체(둘 다 이 10년 내내 고정값)
        # w_facts를 기다리지 않고, 필요한 값만 가볍게 직접 계산(순서 의존성 제거)
        ilju_lower_group = engine.get_group_ss(engine.get_ss(ds_hanja, db))
        _dw_che_1_tmp = engine.get_group_ss(engine.get_ss(ds_hanja, dw_g_cur))
        _dw_che_2_tmp = engine.get_group_ss(engine.get_ss(ds_hanja, dw_j_cur))
        _dw_che_for_sewun = _dw_che_1_tmp if engine._is_daewun_first_half(age, current_daewun_age) else _dw_che_2_tmp
        sewun_che_flow_parts = []
        _dw_che_by_year = {}
        sewun_relation_10y_parts = []
        for i in range(10):
            ty = start_year + i
            tage = current_daewun_age + i
            base = (ty - 1984) % 60
            tc_hangul, tj_hangul = engine.GAN[base % 10], engine.JI[base % 12]
            tc, tj = engine.K2H_GAN.get(tc_hangul, tc_hangul), engine.K2H_JI.get(tj_hangul, tj_hangul)
            is_cur_yr = (ty == curr_year)
            bg_col = "#E1F5FE" if is_cur_yr else "transparent"
            b_left = "1px solid #ccc"
            y_shin_this_year = engine.get_12_shinsal(yb, tj)
            d_shin_this_year = engine.get_12_shinsal(db, tj)
            se_content += html_views.get_sewun_cell(
                f"{ty}년", tage, engine.get_ss(ds_hanja, tc), tc, get_oh_class(tc), 
                tj, get_oh_class(tj), engine.get_ss(ds_hanja, tj), engine.get_unsung(ds_hanja, tj), 
                y_shin_this_year, d_shin_this_year, bg_col, b_left, is_cur_yr)
            sewun_years_list.append(f"{ty}년({tc}{tj})")
            # 🚨 이 해의 전반기(천간)/후반기(지지) 체 → 용 → 대운 키워드 매칭
            _che_1 = engine.get_group_ss(engine.get_ss(ds_hanja, tc))
            _che_2 = engine.get_group_ss(engine.get_ss(ds_hanja, tj))
            _yong_1 = engine.get_execution_yong(_che_1, ilju_lower_group)
            _yong_2 = engine.get_execution_yong(_che_2, ilju_lower_group)
            # 🚨 이 해가 대운의 앞 5년(천간 체)인지 뒤 5년(지지 체)인지를 해마다 따로 판정
            _dw_first_this_yr = engine._is_daewun_first_half(tage, current_daewun_age)
            _dw_che_this_yr = _dw_che_1_tmp if _dw_first_this_yr else _dw_che_2_tmp
            _dw_che_by_year[ty] = _dw_che_this_yr
            _dw_half_label = "앞5년" if _dw_first_this_yr else "뒤5년"
            _kw_1 = engine.get_matrix_keyword(_dw_che_this_yr, _yong_1)
            _kw_2 = engine.get_matrix_keyword(_dw_che_this_yr, _yong_2)
            _sw_unsung = engine.get_unsung(ds_hanja, tj)
            sewun_che_flow_parts.append(f"{ty}년({tc}{tj}): 대운 {_dw_half_label}체({_dw_che_this_yr}) 아래에서 / 전반기[체({_che_1})→{_kw_1}] / 후반기[체({_che_2})→{_kw_2}] / 세운 지지 12운성({_sw_unsung})")
            sewun_relation_10y_parts.append(f"{ty}년({tc}{tj}): " + engine.get_unun_relation_facts([hb, db, mb, yb], tj, "세운", gans=[hs, ds, ms, ys], u_g=tc, yong=_yong_el))
            if tj in guiin_branches:
                cheon_eul_sewun_matches.append(f"{ty}년({tc}{tj})")
            hits = [s for s in [y_shin_this_year, d_shin_this_year] if s in target_shinsal_names]
            if hits:
                shinsal_sewun_matches.append(f"{ty}년({tc}{tj}): {'/'.join(dict.fromkeys(hits))}")
            if gosin_gwasook_ji and tj == gosin_gwasook_ji:
                gosin_gwasook_sewun_matches.append(f"{ty}년({tc}{tj})")
            
        dw_title_hanja = f"({engine.K2H_GAN.get(dw_g_cur, dw_g_cur)}{engine.K2H_JI.get(dw_j_cur, dw_j_cur)}대운 기준)"
        sewun_html = html_views.get_sewun_layout(f"[ 세운의 흐름 {dw_title_hanja} ]", se_content)
        sewun_full_fact_str = " / ".join(sewun_years_list)
        sewun_che_flow_str = " / ".join(sewun_che_flow_parts)
        try:
            _BANG = {"寅": "인묘진", "卯": "인묘진", "辰": "인묘진", "巳": "사오미", "午": "사오미", "未": "사오미",
                     "申": "신유술", "酉": "신유술", "戌": "신유술", "亥": "해자축", "子": "해자축", "丑": "해자축"}
            _HG = {"寅": "인", "卯": "묘", "辰": "진", "巳": "사", "午": "오", "未": "미",
                   "申": "신", "酉": "유", "戌": "술", "亥": "해", "子": "자", "丑": "축"}
            _bg = []
            for _s in sewun_years_list[-10:]:
                _y = int(_s.split("년")[0])
                _b = _BANG.get(_s[-2], "")
                if _bg and _bg[-1][2] == _b:
                    _bg[-1][1] = _y
                    _bg[-1][3] += _HG.get(_s[-2], "")
                else:
                    _bg.append([_y, _y, _b, _HG.get(_s[-2], "")])
            if len(_bg) > 1 and len(_bg[-1][3]) < 3:
                _bg[-1][2] = _bg[-1][3]
            def _stage_txt(_a, _b):
                _runs = []
                for _yy in range(_a, _b + 1):
                    _nm = engine._DW_STAGE_NAME.get(_dw_che_by_year.get(_yy, ""), "")
                    if not _nm:
                        continue
                    if _runs and _runs[-1][2] == _nm:
                        _runs[-1][1] = _yy
                    else:
                        _runs.append([_yy, _yy, _nm])
                return ", ".join((f"{x}년~{y}년" if x != y else f"{x}년") + f" {n}" for x, y, n in _runs)
            _txt = ", ".join((f"{a}년~{b}년" if a != b else f"{a}년") + f" 지지의 {g}[대운 무대: {_stage_txt(a, b)}]" for a, b, g, _h in _bg)
            sewun_che_flow_str += " / [세운 구간 나누기(이 구간을 그대로 쓰고 하나도 빼거나 합치지 않음): " + _txt + "]"
            sewun_che_flow_str += " / [세운 ◆ 소제목 필수 목록(총 " + str(len(_bg)) + "개, 마지막 것까지 모두 씀): " + " / ".join(f"◆ {a}년~{b}년" if a != b else f"◆ {a}년" for a, b, g, _h in _bg) + "]"
        except Exception:
            pass
        sewun_relation_10y_str = " / ".join(sewun_relation_10y_parts)

        cheon_eul_timing_fact_str = " / ".join(cheon_eul_daewun_matches + cheon_eul_sewun_matches) or "향후 10년 내 해당 대운·세운 없음"
        dohwa_mangsin_yeokma_fact_str = " / ".join(shinsal_daewun_matches + shinsal_sewun_matches) or "향후 10년 내 해당 대운·세운 없음"
        gosin_gwasook_timing_fact_str = (f"{gosin_gwasook_label}({gosin_gwasook_ji}): " + " / ".join(gosin_gwasook_daewun_matches + gosin_gwasook_sewun_matches)) if gosin_gwasook_ji and (gosin_gwasook_daewun_matches or gosin_gwasook_sewun_matches) else "향후 10년 내 해당 대운·세운 없음"

        wol_content = ""
        for i in range(12):
            tm = i + 1
            try:
                _, m_p_res, _ = engine.get_true_year_month_pillar(curr_year, tm, 15, 12, 0)
                wc_hanja, wj_hanja = m_p_res[0], m_p_res[1]
            except Exception:
                wc_hanja, wj_hanja = "甲", "子"
            is_cur_m = (tm == curr_m)
            bg_col = "#E8F5E9" if is_cur_m else "transparent"
            b_left = "1px solid #ccc"
            wol_content += html_views.get_wolun_cell(
                tm, engine.get_ss(ds_hanja, wc_hanja), wc_hanja, get_oh_class(wc_hanja), 
                wj_hanja, get_oh_class(wj_hanja), engine.get_ss(ds_hanja, wj_hanja), 
                engine.get_unsung(ds_hanja, wj_hanja), engine.get_12_shinsal(yb, wj_hanja), 
                engine.get_12_shinsal(db, wj_hanja), bg_col, b_left, is_cur_m)

        wolun_html = html_views.get_wolun_layout(f"[ 월운의 흐름 ({curr_year}년도 양력기준) ]", wol_content)

        w_key, i_key = f"{ms}{mb}".strip(), f"{ds}{db}".strip()
        w_val = choyeon_db.get("wolryeong", {}).get(w_key, f"[{w_key}] 시공간 데이터 없음")
        i_val = choyeon_db.get("ilju", {}).get(i_key, f"[{i_key}] 성품 데이터 없음")
        struct_data = choyeon_db.get("ilju_structure", {}).get(i_key, ["구조 미상", "유형 미상", "성향 미상"])
        ideal_spouse_data = choyeon_db.get("ideal_spouse", {}).get(i_key, {})
        ideal_spouse_fact = ideal_spouse_data.get("남명" if gender == "남성" else "여명", "이상적 배우자상 데이터 없음")
        w_detail = choyeon_db.get("wolryeong_detail", {}).get(w_key, {})
        wolryeong_detail_fact = (
            f"심리적 환경: {w_detail.get('심리적_환경','정보없음')} / "
            f"가문적 배경: {w_detail.get('가문적_배경','정보없음')} / "
            f"사회적 공간: {w_detail.get('사회적_공간','정보없음')}"
        ) if w_detail else "60월령 상세 데이터 없음"
        # 년주(조상·집안)·시주(자식·노년) 자료: 첫 문장(그 기둥 글자 자체의 12운성)은 일간 기준 풀이와 어긋날 수 있어 빼고 둘째·셋째 문장만 넘김
        _ny_t = choyeon_db.get("nyeonju", {}).get(f"{ys}{yb}".strip(), {}).get("조상_소년기", "")
        nyeonju_fact = " ".join(re.split(r'(?<=다\.)\s+', _ny_t)[1:]) or "해당 없음"
        _sj_t = choyeon_db.get("siju", {}).get(f"{hs}{hb}".strip(), {}).get("자식_노년기", "")
        siju_fact = " ".join(re.split(r'(?<=다\.)\s+', _sj_t)[1:]) or "해당 없음"
        # 년주·시주 형상 글귀(끝의 '의 형상입니다.' 제거), 일주 구조 한 줄, 배우자 기본 성향
        nyeonju_shape_fact = re.sub(r'\s*의 형상(입니다)?\.?$', '', choyeon_db.get("nyeonju", {}).get(f"{ys}{yb}".strip(), {}).get("형상", "")) or "해당 없음"
        siju_shape_fact = re.sub(r'\s*의 형상(입니다)?\.?$', '', choyeon_db.get("siju", {}).get(f"{hs}{hb}".strip(), {}).get("형상", "")) or "해당 없음"
        ilju_structure_fact = f"{struct_data[0]} / {struct_data[1]} / {struct_data[2]}" if struct_data and struct_data[0] != "구조 미상" else "해당 없음"
        ideal_spouse_basic_fact = ideal_spouse_data.get("기본_성향", "") or "해당 없음"
        
        gyukgook, gyukgook_detail = engine.get_gyukgook_detailed(ds, ys, ms, hs, mb, jjis=[hb, db, mb, yb], gans=[hs, ds, ms, ys])
        golden_text_html = html_views.get_golden_text(name, w_val, i_val, struct_data[0], struct_data[1], struct_data[2], mb=mb, gyuk_name=gyukgook)
        golden_box_gunghap_html = golden_text_html

        if is_2person:
            try:
                p_ys = partner_bazi[3][0] if len(partner_bazi[3]) > 0 else "甲"
                p_yb = partner_bazi[3][1] if len(partner_bazi[3]) > 1 else "子"
                p_ms = partner_bazi[2][0] if len(partner_bazi[2]) > 0 else "甲"
                p_mb = partner_bazi[2][1] if len(partner_bazi[2]) > 1 else "子"
                p_ds = partner_bazi[1][0] if len(partner_bazi[1]) > 0 else "甲"
                p_db = partner_bazi[1][1] if len(partner_bazi[1]) > 1 else "子"
                p_hs = partner_bazi[0][0] if len(partner_bazi[0]) > 0 and partner_bazi[0][0] != '?' else "甲"
                
                p_w_key = f"{p_ms}{p_mb}".strip()
                p_i_key = f"{p_ds}{p_db}".strip()
                p_w_val = choyeon_db.get("wolryeong", {}).get(p_w_key, f"[{p_w_key}] 시공간 데이터 없음")
                p_i_val = choyeon_db.get("ilju", {}).get(p_i_key, f"[{p_i_key}] 성품 데이터 없음")
                p_struct_data = choyeon_db.get("ilju_structure", {}).get(p_i_key, ["구조 미상", "유형 미상", "성향 미상"])
                p_ideal_spouse_data = choyeon_db.get("ideal_spouse", {}).get(p_i_key, {})

                p_gyuk, _ = engine.get_gyukgook_detailed(p_ds, p_ys, p_ms, p_hs, p_mb)
                
                p_golden_html = html_views.get_golden_text(
                    p_name_val, p_w_val, p_i_val, 
                    p_struct_data[0], p_struct_data[1], p_struct_data[2], 
                    mb=p_mb, gyuk_name=p_gyuk)
                
                m_g_html = golden_text_html if gender == "남성" else p_golden_html
                f_g_html = p_golden_html if gender == "남성" else golden_text_html
                
                if hasattr(html_views, 'get_couple_golden_text'):
                    golden_box_gunghap_html = html_views.get_couple_golden_text(m_name_val, m_g_html, f_name_val, f_g_html)
                else:
                    golden_box_gunghap_html = f"{m_g_html}<br>{f_g_html}"
            except Exception as e:
                golden_box_gunghap_html = golden_text_html

        closing_html = html_views.get_closing_html(name)            
        closing_part = str(closing_html or "").strip()

        part_1_fact = (
            str(main_title_html or "") + 
            str(info_h or "") + 
            str(table_html or "") + 
            str(master_bar_html or "") + 
            str(un_html or "")
        )
        
        part_2_intro = str(intro_html or "")
        part_3_golden = str(golden_text_html or "")
        part_1_fact_gunghap = part_1_fact

        if is_2person:
            _un_for_u, _un_for_p = un_html, p_un_html
            if u_product.startswith("3-3"):
                # 3-3은 부모 대운표 대신 다섯 기운 운세 흐름 그림 (그림을 못 만들면 대운표가 그대로 나옴)
                try:
                    import flow_chart
                    _tag_u, _tag_p = ("남명", "여명") if gender == "남성" else ("여명", "남명")
                    _g_u = flow_chart.build_flow_html(engine, ds_hanja, gans, jjis, int(sol_y), daewun_data_list, curr_year,
                                                      title=f"[ {_tag_u} · {name} 님의 다섯 기운 운세 흐름 ]", height=280)
                    _g_p = flow_chart.build_flow_html(engine, p_ds_hanja, p_gans, p_jjis, int(p_s_year), p_daewun_data_list, curr_year,
                                                      title=f"[ {_tag_p} · {p_name_val} 님의 다섯 기운 운세 흐름 ]", height=280)
                    if _g_u: _un_for_u = _g_u
                    if _g_p: _un_for_p = _g_p
                except Exception as _fe8:
                    st.warning(f"⚠️ [3-3 부모 다섯 기운 운세 흐름] 그림을 만들지 못했습니다: {type(_fe8).__name__}: {_fe8}")
            u_full = str(info_h or "") + str(table_html or "") + str(master_bar_html or "") + str(_un_for_u or "")
            p_full = str(p_info_h or "") + str(p_table_html or "") + str(p_master_bar_html or "") + str(_un_for_p or "")
            
            male_block = u_full if gender == "남성" else p_full
            female_block = p_full if gender == "남성" else u_full

            if u_product.startswith("3-3"):
                # 3-3: 남명 한 페이지, 여명 한 페이지 (순위별 페이지 나누기와 같은 방식)
                _pb = "<div style='break-before: page; page-break-before: always;'></div>"
                part_1_fact_gunghap = f"{male_block}{_pb}{female_block}"
            elif hasattr(html_views, 'get_couple_fact_split_layout'):
                part_1_fact_gunghap = html_views.get_couple_fact_split_layout(male_block, female_block)
            else:
                part_1_fact_gunghap = f"{male_block}<br>{female_block}"

        won_guk_vaults_list = engine.check_vault_status([ys, ms, ds, hs], [yb, mb, db, hb], mb)
        won_guk_vaults_str = " ".join([re.sub(r'<[^>]+>', '', v) for v in won_guk_vaults_list])
        if not won_guk_vaults_str: won_guk_vaults_str = engine.get_won_guk_vaults_str([hb, db, mb, yb])
        def _rel_txt(_a, _ia, _b, _ib):
            _c = engine.get_ji_rel_cell(_a, _b, _ia, _ib)
            if "암합" in _c:
                _m = re.search(r"암합\([^)]*\)", engine.get_ji_rel_show(_a, _b))
                if _m:
                    _c = _c.replace("암합", _m.group(0), 1)
            return _c
        hap_chung_hyoung_pa_hae = f"일-월지:{_rel_txt(db,1,mb,2)}, 일-년지:{_rel_txt(db,1,yb,3)}, 일-시지:{_rel_txt(db,1,hb,0)}, 월-년지:{_rel_txt(mb,2,yb,3)}, 월-시지:{_rel_txt(mb,2,hb,0)}, 년-시지:{_rel_txt(yb,3,hb,0)}"
        adv_saju_data = {'year_ji': yb, 'month_ji': mb, 'day_ji': db, 'hour_ji': hb}
        if hasattr(engine, 'analyze_saju_facts_advanced'):
            sewun_ji_param = curr_y_ji if 'curr_y_ji' in locals() else "-"
            _, _, adv_flags = engine.analyze_saju_facts_advanced(adv_saju_data, dw_j_cur, sewun_ji_param)
            adv_warning_str = adv_flags.get("warning_message", "정상 시공간 흐름")
            health_erosion_str = adv_flags.get("health_erosion_facts", "특이 침식 파동 없음")
            action_solutions_str = adv_flags.get("action_solutions", "자연스러운 기운의 순환을 유지하며 긍정적 마음가짐 유지")
            spouse_issue_str = adv_flags.get("spouse_issue_facts", "배우자궁 비교적 안정적 흐름 유지")
        else:
            adv_warning_str = "정상 시공간 흐름"
            health_erosion_str = "특이 침식 파동 없음"
            action_solutions_str = "자연스러운 기운의 순환을 유지하며 긍정적 마음가짐 유지"
            spouse_issue_str = "배우자궁 비교적 안정적 흐름 유지"

        if hasattr(engine, 'get_spouse_palace_facts'):
            spouse_issue_str = engine.get_spouse_palace_facts(ds, [hs, ds, ms, ys], [hb, db, mb, yb], gender)

        health_cognitive_str = "특이 인지 파동 없음"
        health_tumor_str = "특이 종괴 파동 없음"
        health_siksang_str = "특이 식상 소진 파동 없음"
        
        if u_product.startswith("2-5") and hasattr(engine, 'analyze_health_erosion_4d'):
            temp_sewun_10_list = []
            for i in range(10):
                ty = start_year + i
                temp_sewun_10_list.append({'year': ty, 'ji': engine.JI[(ty - 1984) % 60 % 12]})
                
            health_erosion_str = engine.analyze_health_erosion_4d(
                saju_data={'ji': [hb, db, mb, yb], 'current_dw_ji': dw_j_cur, 'current_sewun_ji': engine.JI[(curr_year - 1984) % 60 % 12]},
                daewun_list=daewun_data_list,
                sewun_10_list=temp_sewun_10_list,
                curr_year=curr_year
            )
            _weak_h = engine.get_weak_health_fact(counts, mb, ds, db=db, mg=ms)
            if _weak_h:
                health_erosion_str = health_erosion_str + "\n" + _weak_h
            health_cognitive_str = engine.analyze_cognitive_decline_facts(
                won_guk_ji=[hb, db, mb, yb],
                daewun_list=daewun_data_list,
                sewun_10_list=temp_sewun_10_list,
                curr_year=curr_year,
                age=age
            )
            health_tumor_str = engine.analyze_tumor_risk_facts(
                gans=[hs, ds, ms, ys],
                jjis=[hb, db, mb, yb],
                daewun_list=daewun_data_list,
                sewun_10_list=temp_sewun_10_list,
                curr_year=curr_year,
                current_dw_j=dw_j_cur
            )
            health_siksang_str = engine.analyze_siksang_drain_facts(
                counts=counts,
                mb=mb,
                ds=ds,
                daewun_list=daewun_data_list,
                sewun_10_list=temp_sewun_10_list,
                curr_year=curr_year,
                current_dw_j=dw_j_cur,
                age=age,
                db=db,
                mg=ms
            )

        adv_gan_data = {'year_gan': ys, 'month_gan': ms, 'day_gan': ds, 'hour_gan': hs}
        if hasattr(html_views, 'analyze_samja_combination'):
            samja_comb_facts = html_views.analyze_samja_combination(adv_gan_data, dw_g_cur)
        else:
            bazi_dict = {
                'year_g': ys, 'year_j': yb,
                'month_g': ms, 'month_j': mb,
                'day_g': ds, 'day_j': db,
                'time_g': hs, 'time_j': hb,
            }
            
            _samja_funcs = [
            'analyze_super_wealth_patterns',
            'analyze_zishui_jiapja_and_gapwood_patterns',
            'analyze_love_and_marriage_patterns',
            'analyze_spacetime_distortion_and_fukim',
            'analyze_jijanggan_spacetime_dynamics',
            'analyze_cosmic_gravity_and_samhyeong_patterns',
            ]
            
            _all_samja_lines = []
            for _fname in _samja_funcs:
                if hasattr(engine, _fname):
                    _result = getattr(engine, _fname)(bazi_dict)
                    if isinstance(_result, dict) and _result.get('fact_summary_text'):
                        _all_samja_lines.extend(_result['fact_summary_text'])
            
            # 내용에 따라 어울리는 상품 테마별로 분류
            _wonjin_lines = [l for l in _all_samja_lines if '원진귀문' in l]
            _career_lines = [l for l in _all_samja_lines if '丁·癸 중력' in l]
            _health_lines = [l for l in _all_samja_lines if '寅巳申' in l]
            _wealth_extra_lines = [l for l in _all_samja_lines if '토(土) 영역 확장' in l]
            _marriage_lines = [l for l in _all_samja_lines if '복음' in l or '卯·戌' in l]
            _routed = set(_wonjin_lines + _career_lines + _health_lines + _wealth_extra_lines + _marriage_lines)
            _general_lines = [l for l in _all_samja_lines if l not in _routed]
            
            samja_comb_facts = "\n".join(_general_lines) if _general_lines else "원국 특이 삼자조합 없음"
            love_wonjin_facts = "\n".join(_wonjin_lines) if _wonjin_lines else ""
            career_aptitude_facts = "\n".join(_career_lines) if _career_lines else ""
            health_samhyeong_facts = "\n".join(_health_lines) if _health_lines else ""
            wealth_earth_facts = "\n".join(_wealth_extra_lines) if _wealth_extra_lines else ""
            marriage_bogeum_facts = "\n".join(_marriage_lines) if _marriage_lines else ""
        
        try:
            shinsal_raw = engine.get_general_shinsal_for_ai(1, gans, jjis, gender) if hasattr(engine, 'get_general_shinsal_for_ai') else []
        except Exception:
            shinsal_raw = []
        shinsal_str = ", ".join([re.sub(r'<[^>]+>', '', str(s)) for s in shinsal_raw]) if shinsal_raw else "특이 신살 없음"

        try:
            palace_names = {0: "시주(말년기·자녀)", 1: "일주(나·배우자)", 2: "월주(청년기·사회)", 3: "년주(성장기·집안)"}
            shinsal_by_palace_parts = []
            for p_idx, p_name in palace_names.items():
                p_raw = engine.get_general_shinsal_for_ai(p_idx, gans, jjis, gender) if hasattr(engine, 'get_general_shinsal_for_ai') else []
                p_clean = [re.sub(r'<[^>]+>', '', str(s)) for s in p_raw]
                shinsal_by_palace_parts.append(f"{p_name}: {', '.join(p_clean) if p_clean else '없음'}")
            shinsal_by_palace_str = " / ".join(shinsal_by_palace_parts)
        except Exception:
            shinsal_by_palace_str = shinsal_str

        jaeseong_status_fact_str = engine.get_jaeseong_status_fact_str(
            ds_hanja, gans, jjis, yb, year_gongmang_sipseong, day_gongmang_sipseong, cur_samjae
        )

        _now_kst = dt_mod.datetime.now(pytz.timezone('Asia/Seoul'))
        if str(u_product).startswith("1-4"):
            # 1-4(일운)는 '풀이하는 날'이 속한 실제 월주(절입일 기준)를 쓴다 (예: 11월 3일은 입동 전이라 무술월)
            _, _cur_wol_pillar, _ = engine.get_true_year_month_pillar(selected_target_date.year, selected_target_date.month, selected_target_date.day, 12, 0)
        else:
            _, _cur_wol_pillar, _ = engine.get_true_year_month_pillar(curr_year, curr_m, 15, 12, 0)
        _, _, _today_pillar_d = engine.get_ganji_from_date(_now_kst.year, _now_kst.month, _now_kst.day)
        _, _, _sel_pillar_d = engine.get_ganji_from_date(selected_target_date.year, selected_target_date.month, selected_target_date.day)

        dw_gj_cur = dw_g_cur + dw_j_cur  # 제목용 짧은 대운 간지 (예: 戊午)
        dw_gj_han_cur = engine.get_han_reading(dw_gj_cur)  # 한글 발음 (예: 무오)
        sewun_gj_cur = engine.GAN[(curr_year-1984)%60%10] + engine.JI[(curr_year-1984)%60%12]  # 제목용 짧은 세운 간지 (예: 丙午)
        sewun_gj_han_cur = engine.get_han_reading(sewun_gj_cur)  # 한글 발음 (예: 병오)
        wolun_gj_cur = _cur_wol_pillar[0] + _cur_wol_pillar[1]         # 월운 간지 (한자, 예: 庚申)
        wolun_gj_han_cur = engine.get_han_reading(wolun_gj_cur)  # 한글 발음 (예: 경신)
        ilun_gj_cur = _sel_pillar_d[0] + _sel_pillar_d[1]                  # 일운 간지 (한자, 예: 甲子)
        ilun_gj_han_cur = engine.get_han_reading(ilun_gj_cur)        # 한글 발음 (예: 갑자)

        try:
            w_facts = engine.get_woonse_analysis_facts(
                ds, db, dw_g_cur, dw_j_cur,
                engine.GAN[(curr_year-1984)%60%10], engine.JI[(curr_year-1984)%60%12],
                _cur_wol_pillar[0], _cur_wol_pillar[1],
                _sel_pillar_d[0], _sel_pillar_d[1],
                age=age, dw_start_age=current_daewun_age, target_dt=_now_kst,
                hour=_now_kst.hour, minute=_now_kst.minute
            )
        except Exception as e:
            st.error(f"⚠️ 폭포수 체용 계산 실패: {e}")
            w_facts = {}

        if is_2person:
            m_h_raw = male_data_pack[0] if len(male_data_pack) > 0 else ""
            m_d_p = male_data_pack[1] if len(male_data_pack) > 1 else "甲子"
            m_m_p = male_data_pack[2] if len(male_data_pack) > 2 else "甲子"
            m_y_p = male_data_pack[3] if len(male_data_pack) > 3 else "甲子"

            f_h_raw = female_data_pack[0] if len(female_data_pack) > 0 else ""
            f_d_p = female_data_pack[1] if len(female_data_pack) > 1 else "甲子"
            f_m_p = female_data_pack[2] if len(female_data_pack) > 2 else "甲子"
            f_y_p = female_data_pack[3] if len(female_data_pack) > 3 else "甲子"

            m_h_p = "미상(시간 모름)" if (not m_h_raw or "?" in m_h_raw or "-" in m_h_raw) else m_h_raw
            f_h_p = "미상(시간 모름)" if (not f_h_raw or "?" in f_h_raw or "-" in f_h_raw) else f_h_raw

            m_gyuk_val = gyukgook_detail if gender == '남성' else (p_gyuk if 'p_gyuk' in locals() else "격국 분석")
            f_gyuk_val = (p_gyuk if 'p_gyuk' in locals() else "격국 분석") if gender == '남성' else gyukgook_detail

            saju_fact_summary = f"""
[남명({m_name_val}) 사주 팩트]
- 명조: {m_sol_val}생 (음력 {m_lun_val}) / {m_time_val}
- 사주팔자: 년주({m_y_p}), 월주({m_m_p}), 일주({m_d_p}), 시주({m_h_p})
- 격국: {m_gyuk_val}

[여명({f_name_val}) 사주 팩트]
- 명조: {f_sol_val}생 (음력 {f_lun_val}) / {f_time_val}
- 사주팔자: 년주({f_y_p}), 월주({f_m_p}), 일주({f_d_p}), 시주({f_h_p})
- 격국: {f_gyuk_val}
"""
        else:
            u_h_raw = f"{hs}{hb}"
            u_h_p = "미상(시간 모름)" if (not u_h_raw or "?" in u_h_raw or "-" in u_h_raw) else u_h_raw

            saju_fact_summary = f"""
- 신청자 사주: 년주({ys}{yb}), 월주({ms}{mb}), 일주({ds}{db}), 시주({u_h_p})
- 원국 12운성(일간 {ds} 기준): 시지({hb}) {engine.get_unsung(ds, hb)}, 일지({db}) {engine.get_unsung(ds, db)}, 월지({mb}) {engine.get_unsung(ds, mb)}, 년지({yb}) {engine.get_unsung(ds, yb)}
- 격국 및 용신 팩트: {gyukgook_detail}
- 원국 오행 분포: 목:{counts['목']}, 화:{counts['화']}, 토:{counts['토']}, 금:{counts['금']}, 수:{counts['수']}
- 공망 궁위 팩트: [일지공망] {i_gong}
- 삼재 여부: {cur_samjae}
- 시공간 파동 정밀 감지: {adv_warning_str}
"""
        target_year_val = st.session_state.get('target_year_input', curr_year)
        cur_sewun_base = (target_year_val - 1984) % 60
        cur_sewun_gan_val = engine.GAN[cur_sewun_base % 10]
        cur_sewun_ji_val = engine.JI[cur_sewun_base % 12]

        # 🆕 올해 세운 공망 판정 (전실공망 반영: 원국에 같은 글자가 이미 있으면 행운 공망으로 보지 않음)
        _sw_ji_h = engine._to_hanja_ji(cur_sewun_ji_val)
        _won_ji_h = [engine._to_hanja_ji(_x) for _x in jjis]
        _sw_gm_parts = []
        for _lbl, _gm in (("일 기준", i_gong),):
            if _gm and _gm != "-" and _sw_ji_h and _sw_ji_h in str(_gm):
                if _sw_ji_h in _won_ji_h:
                    _sw_gm_parts.append(f"{_lbl}: 올해 글자({_sw_ji_h})가 공망이지만 원국에 같은 글자가 이미 있어 공망 운으로 보지 않음(전실)")
                else:
                    _sw_gm_parts.append(f"{_lbl}: 올해 글자({_sw_ji_h})가 공망에 해당(원국에는 없는 글자)")
        sewun_gongmang_fact = " / ".join(_sw_gm_parts) if _sw_gm_parts else "해당 없음"

        # 🆕 병약신 · 상관견관 팩트 (원국 + 현재 대운 + 올해 세운)
        try:
            _haeng = [("현재 대운", dw_g_cur, dw_j_cur), (f"{target_year_val}년 세운", cur_sewun_gan_val, cur_sewun_ji_val)]
            byeongyak_facts = engine.get_byeongyaksin_facts([hs, ds, ms, ys], [hb, db, mb, yb], ds, _haeng)
            sanggwan_gwan_facts = engine.get_sanggwan_gyeongwan_facts([hs, ds, ms, ys], [hb, db, mb, yb], ds, gender, _haeng)
            hapban_facts = engine.get_hapban_warning_facts([hs, ds, ms, ys], [hb, db, mb, yb], ds, gender, _haeng, u_marital)
            sangjin_paryo_facts = engine.get_sangjin_paryo_facts([hs, ds, ms, ys], [hb, db, mb, yb], ds, gender, _haeng)
        except Exception:
            byeongyak_facts = "병약신 해당 없음"
            sanggwan_gwan_facts = "상관견관 해당 없음"
            hapban_facts = "합반 경고 해당 없음"
            sangjin_paryo_facts = "상관상진·파료상관 해당 없음"

        ilju_master_context = engine.get_ilju_master_prompt_context(f"{ds}{db}", choyeon_db, gender)
        ilju_extra_context = engine.get_ilju_extra_context(f"{ds}{db}", choyeon_db, gender, shinsal_by_palace_str) if hasattr(engine, 'get_ilju_extra_context') else ""
        seun_first_half, seun_second_half = engine.get_seun_half_periods(target_year_val) if hasattr(engine, 'get_seun_half_periods') else ("전반기(입춘~입추 전)", "후반기(입추~다음해 입춘 전)")
        wolun_first_half, wolun_second_half = engine.get_wolun_half_periods(target_year_val, curr_m) if hasattr(engine, 'get_wolun_half_periods') else ("전반기(절입일~중기 전)", "후반기(중기~다음 절입일 전)")
        wolun_tail_period = ""

        if "1-3" in u_product and hasattr(engine, 'get_wolun_calendar_periods'):
            wolun_tail_period, wolun_first_half, wolun_second_half = engine.get_wolun_calendar_periods(target_year_val, curr_m)
        _tail_g, _tail_j = "", ""
        if wolun_tail_period:
            try:
                _tm, _ty = (curr_m - 1, target_year_val) if curr_m > 1 else (12, target_year_val - 1)
                _tail_p = engine.get_true_year_month_pillar(_ty, _tm, 15, 12, 0)[1]
                _tail_g, _tail_j = _tail_p[0], _tail_p[1]
            except Exception:
                _tail_g, _tail_j = "", ""

        user_entered_text = ""
        if u_product.startswith("5-1"):
            user_entered_text = (st.session_state.get("text_4_1", "") or st.session_state.get(f"text_{u_product}", "")).strip()
        elif u_product.startswith("5-2"):
            user_entered_text = (st.session_state.get("text_4_2", "") or st.session_state.get(f"text_{u_product}", "")).strip()

        if user_entered_text:
            user_entered_text = re.sub(r'[▷▶◈\[\]\■\□\●\○\◆\◇\★\☆\※\▪\▫]', '', user_entered_text)

        best_moving_days_str = "(이번 신청에서는 별도로 선별된 길일 정보가 없음)"
        if (u_product.startswith("2-6") or u_product.startswith("2-7")) and hasattr(engine, 'get_best_moving_opening_days'):
            tackil_purpose_val = st.session_state.get('tackil_purpose', '이사')
            start_d_val = st.session_state.get('moving_start', selected_target_date)
            end_d_val = st.session_state.get('moving_end', selected_target_date + dt_mod.timedelta(days=30))
            
            avoid_jis_val = []
            _pb = st.session_state.get('move_partner_birth') or st.session_state.get('order_partner_val')
            if _pb:
                try:
                    _py, _pm, _pd = engine.get_ganji_from_date(_pb.year, _pb.month, _pb.day)
                    avoid_jis_val = [_pd[1], _py[1]]
                except Exception:
                    avoid_jis_val = []

            try:
                top3_days = engine.get_best_moving_opening_days(
                    start_date=start_d_val, 
                    end_date=end_d_val, 
                    user_gans=gans, 
                    user_jjis=jjis, 
                    purpose=tackil_purpose_val,
                    avoid_jis=avoid_jis_val
                )
                if top3_days:
                    best_moving_days_str = "\n".join([f"[{i+1}순위 추천일]: {d['date']} ({d['ganji'][0]}{d['ganji'][1]}일) / 명리적합도: {d['score']}점" for i, d in enumerate(top3_days)])
                else:
                    best_moving_days_str = "해당 기간 내 적합한 명리적 길일이 없습니다. 기간을 넓혀주세요."
                if avoid_jis_val:
                    _clash_days = engine.get_partner_clash_days(start_d_val, end_d_val, avoid_jis_val)
                    if _clash_days:
                        best_moving_days_str += "\n[함께 입주하는 분의 일지·띠와 충이 되어 제외한 날] " + ", ".join(_clash_days)
                if hasattr(engine, 'get_avoid_days_facts'):
                    _avoid_txt = engine.get_avoid_days_facts(start_d_val, end_d_val, gans, jjis)
                    if _avoid_txt:
                        best_moving_days_str += "\n" + _avoid_txt
                if hasattr(engine, 'get_sonupnun_days'):
                    _son_days = engine.get_sonupnun_days(start_d_val, end_d_val)
                    if _son_days:
                        best_moving_days_str += "\n[기간 중 손 없는 날(음력 끝자리 9·0일)] " + ", ".join(_son_days)
            except Exception as e:
                best_moving_days_str = f"(길일 선별 정보를 불러오지 못함: {type(e).__name__} {e} / 시작={start_d_val!r} 끝={end_d_val!r})"
                st.sidebar.error(f"길일 오류: {type(e).__name__} {e} / 시작={start_d_val!r} 끝={end_d_val!r}")

        # 🚨 궁합용: 남명/여명 각각의 신살 반기별 재해석 재료 준비
        m_gans_val = gans if gender == "남성" else (p_gans if 'p_gans' in locals() else gans)
        m_jjis_val = jjis if gender == "남성" else (p_jjis if 'p_jjis' in locals() else jjis)
        f_gans_val = (p_gans if 'p_gans' in locals() else gans) if gender == "남성" else gans
        f_jjis_val = (p_jjis if 'p_jjis' in locals() else jjis) if gender == "남성" else jjis

        if is_2person:
            p_cur_dw_idx_safe = max(0, (p_age_val - p_calc_d) // 10) if 'p_age_val' in locals() and 'p_calc_d' in locals() else 0
            p_current_daewun_age = p_cur_dw_idx_safe * 10 + (p_calc_d if 'p_calc_d' in locals() else 0)
            m_current_daewun_age = current_daewun_age if gender == "남성" else p_current_daewun_age
            f_current_daewun_age = p_current_daewun_age if gender == "남성" else current_daewun_age
            m_dynamic_shinsal_fact_str = engine.get_dynamic_shinsal_fact_str(1, m_gans_val, m_jjis_val, "남성", engine._is_daewun_first_half(m_age_val, m_current_daewun_age))
            f_dynamic_shinsal_fact_str = engine.get_dynamic_shinsal_fact_str(1, f_gans_val, f_jjis_val, "여성", engine._is_daewun_first_half(f_age_val, f_current_daewun_age))
            couple_shinsal_compare_str = engine.get_couple_shinsal_compare_str(m_gans_val, m_jjis_val, f_gans_val, f_jjis_val)
            couple_pillars_fact_str = engine.get_couple_pillars_fact_str(m_gans_val, m_jjis_val, f_gans_val, f_jjis_val)
            couple_ji_rel_str = engine.get_couple_ji_rel_facts(m_jjis_val, f_jjis_val)
            try:
                couple_shinsal12_str = ("남명: " + engine.get_12_shinsal_fact_str(m_jjis_val[3], m_jjis_val[1], m_jjis_val)
                                        + " // 여명: " + engine.get_12_shinsal_fact_str(f_jjis_val[3], f_jjis_val[1], f_jjis_val))
            except Exception:
                couple_shinsal12_str = "12신살 정보 없음"
            try:
                _gm_facts = []
                for _who, _g, _j in (("남명", m_gans_val, m_jjis_val), ("여명", f_gans_val, f_jjis_val)):
                    _gm_day = str(engine.calculate_gongmang(_g[1], _j[1]) or "-")
                    if str(_j[1]) in _gm_day:
                        _gm_facts.append(f"{_who}: 배우자궁(일지 {_j[1]})이 일 기준 공망에 걸림")
                couple_gongmang_str = " / ".join(_gm_facts) if _gm_facts else "배우자궁 공망 없음"
            except Exception:
                couple_gongmang_str = "배우자궁 공망 없음"
            # 🆕 두 사람 용신 (3-1 · 5-2 용)
            _yong_lines = []
            for _who, _g, _j in (("남명", m_gans_val, m_jjis_val), ("여명", f_gans_val, f_jjis_val)):
                try:
                    _cnt = {'목': 0, '화': 0, '토': 0, '금': 0, '수': 0}
                    for _c in list(_g) + list(_j):
                        _oh = engine.get_color(_c)
                        if _oh in _cnt:
                            _cnt[_oh] += 1
                    _yong_lines.append(f"{_who}: " + engine.get_yongshin_analysis(_cnt, _j[2], _g[1], _j[1], gans=_g, jjis=_j))
                except Exception:
                    _yong_lines.append(f"{_who}: 용신 정보 없음")
            couple_yongshin_str = " // ".join(_yong_lines)
            # 🆕 두 사람 공망 전체 (5-2 용)
            _gm_full = []
            _pos = ["시지", "일지", "월지", "년지"]
            for _who, _g, _j in (("남명", m_gans_val, m_jjis_val), ("여명", f_gans_val, f_jjis_val)):
                try:
                    _txt = f"{_who}:"
                    for _lbl, _gg, _jj in (("일 기준", _g[1], _j[1]),):
                        _gm = str(engine.calculate_gongmang(_gg, _jj) or "-")
                        _hit = [f"{_pos[i]}({_j[i]})" for i in range(4) if _j[i] and str(_j[i]) not in ("?", "-") and str(_j[i]) in _gm]
                        _txt += f" {_lbl} 공망 {_gm}" + (f", 걸린 곳 {', '.join(_hit)}" if _hit else ", 원국에 걸린 곳 없음") + ";"
                    _gm_full.append(_txt)
                except Exception:
                    _gm_full.append(f"{_who}: 공망 정보 없음")
            couple_gongmang_full_str = " / ".join(_gm_full)
        else:
            m_dynamic_shinsal_fact_str = "해당 없음 (1인 상품)"
            f_dynamic_shinsal_fact_str = "해당 없음 (1인 상품)"
            couple_shinsal_compare_str = "해당 없음 (1인 상품)"
            couple_pillars_fact_str = "해당 없음 (1인 상품)"
            couple_ji_rel_str = "해당 없음 (1인 상품)"
            couple_shinsal12_str = "해당 없음 (1인 상품)"
            couple_gongmang_str = "해당 없음 (1인 상품)"
            couple_yongshin_str = "해당 없음 (1인 상품)"
            couple_gongmang_full_str = "해당 없음 (1인 상품)"

        # 🚨 궁합용: 남명/여명 이상적 배우자상 + 혼인상태(돌싱 포함) 준비
        male_ideal_data = ideal_spouse_data if gender == "남성" else (p_ideal_spouse_data if 'p_ideal_spouse_data' in locals() else {})
        female_ideal_data = (p_ideal_spouse_data if 'p_ideal_spouse_data' in locals() else {}) if gender == "남성" else ideal_spouse_data
        m_ideal_spouse_fact = male_ideal_data.get("남명", "이상적 배우자상 데이터 없음")
        f_ideal_spouse_fact = female_ideal_data.get("여명", "이상적 배우자상 데이터 없음")
        m_marital_val = u_marital if gender == "남성" else st.session_state.get("f_m_stat", "미혼")
        f_marital_val = st.session_state.get("f_m_stat", "미혼") if gender == "남성" else u_marital

        # 🚨 궁합용: 남명/여명 각각의 배우자궁 안정성(spouse_issue_facts) 준비
        if is_2person and hasattr(engine, 'analyze_saju_facts_advanced'):
            m_adv_saju_data = {'year_ji': m_jjis_val[3], 'month_ji': m_jjis_val[2], 'day_ji': m_jjis_val[1], 'hour_ji': m_jjis_val[0]}
            f_adv_saju_data = {'year_ji': f_jjis_val[3], 'month_ji': f_jjis_val[2], 'day_ji': f_jjis_val[1], 'hour_ji': f_jjis_val[0]}
            _, _, m_adv_flags = engine.analyze_saju_facts_advanced(m_adv_saju_data, dw_j_cur, sewun_ji_param)
            _, _, f_adv_flags = engine.analyze_saju_facts_advanced(f_adv_saju_data, dw_j_cur, sewun_ji_param)
            m_spouse_issue_str = m_adv_flags.get("spouse_issue_facts", "배우자궁 비교적 안정적 흐름 유지")
            f_spouse_issue_str = f_adv_flags.get("spouse_issue_facts", "배우자궁 비교적 안정적 흐름 유지")
            if hasattr(engine, 'get_spouse_palace_facts'):
                m_spouse_issue_str = engine.get_spouse_palace_facts(m_gans_val[1], m_gans_val, m_jjis_val, "남성")
                f_spouse_issue_str = engine.get_spouse_palace_facts(f_gans_val[1], f_gans_val, f_jjis_val, "여성")
        else:
            m_spouse_issue_str = spouse_issue_str
            f_spouse_issue_str = spouse_issue_str

        # 🚨 궁합용: 남명/여명 각각의 천간 합 사실문 (쟁합 등)
        m_cheongan_hap_str = ""
        f_cheongan_hap_str = ""
        if is_2person and hasattr(engine, "get_cheongan_hap_fact"):
            m_cheongan_hap_str = engine.get_cheongan_hap_fact(m_gans_val[3], m_gans_val[2], m_gans_val[1], m_gans_val[0], jjis=[m_jjis_val[3], m_jjis_val[2], m_jjis_val[1], m_jjis_val[0]], gender="남성")
            f_cheongan_hap_str = engine.get_cheongan_hap_fact(f_gans_val[3], f_gans_val[2], f_gans_val[1], f_gans_val[0], jjis=[f_jjis_val[3], f_jjis_val[2], f_jjis_val[1], f_jjis_val[0]], gender="여성")
        m_jiji_hap_str = ""
        f_jiji_hap_str = ""
        if is_2person and hasattr(engine, "get_jiji_samhap_bangap_fact"):
            m_jiji_hap_str = engine.get_jiji_samhap_bangap_fact(m_jjis_val[3], m_jjis_val[2], m_jjis_val[1], m_jjis_val[0], m_gans_val[1], gans=[m_gans_val[3], m_gans_val[2], m_gans_val[1], m_gans_val[0]])
            f_jiji_hap_str = engine.get_jiji_samhap_bangap_fact(f_jjis_val[3], f_jjis_val[2], f_jjis_val[1], f_jjis_val[0], f_gans_val[1], gans=[f_gans_val[3], f_gans_val[2], f_gans_val[1], f_gans_val[0]])
        m_cheongan_chung_str = ""
        f_cheongan_chung_str = ""
        if is_2person and hasattr(engine, "get_cheongan_chung_fact"):
            m_cheongan_chung_str = engine.get_cheongan_chung_fact(m_gans_val[3], m_gans_val[2], m_gans_val[1], m_gans_val[0])
            f_cheongan_chung_str = engine.get_cheongan_chung_fact(f_gans_val[3], f_gans_val[2], f_gans_val[1], f_gans_val[0])
        m_jiji_yukhap_str = ""
        f_jiji_yukhap_str = ""
        if is_2person and hasattr(engine, "get_jiji_yukhap_fact"):
            m_jiji_yukhap_str = engine.get_jiji_yukhap_fact(m_jjis_val[3], m_jjis_val[2], m_jjis_val[1], m_jjis_val[0], m_gans_val[1])
            f_jiji_yukhap_str = engine.get_jiji_yukhap_fact(f_jjis_val[3], f_jjis_val[2], f_jjis_val[1], f_jjis_val[0], f_gans_val[1])

        # 🚨 궁합용: marriage_bogeum_facts(복음/卯戌합)를 남녀 각각 계산해서 합치기 (신청자 1인 기준 값을 덮어씀)
        if is_2person and hasattr(engine, 'analyze_love_and_marriage_patterns'):
            m_bazi_dict = {'year_g': m_gans_val[3], 'year_j': m_jjis_val[3], 'month_g': m_gans_val[2], 'month_j': m_jjis_val[2],
                           'day_g': m_gans_val[1], 'day_j': m_jjis_val[1], 'time_g': m_gans_val[0], 'time_j': m_jjis_val[0]}
            f_bazi_dict = {'year_g': f_gans_val[3], 'year_j': f_jjis_val[3], 'month_g': f_gans_val[2], 'month_j': f_jjis_val[2],
                           'day_g': f_gans_val[1], 'day_j': f_jjis_val[1], 'time_g': f_gans_val[0], 'time_j': f_jjis_val[0]}
            _couple_marriage_lines = []
            for _bd in (m_bazi_dict, f_bazi_dict):
                _res = engine.analyze_love_and_marriage_patterns(_bd)
                if isinstance(_res, dict) and _res.get('fact_summary_text'):
                    _couple_marriage_lines.extend([l for l in _res['fact_summary_text'] if '복음' in l or '卯·戌' in l])
            marriage_bogeum_facts = "\n".join(_couple_marriage_lines) if _couple_marriage_lines else ""

        # 🚨 프롬프트의 자리표시자 이름과 재료 이름을 맞추기 위한 팩트 준비
        alternative_space_str = "필요할 때는 물리적 거리를 두는 지혜(각자의 개인 시간과 공간 확보, 각자의 사회활동 유지, 잠시 떨어져 지내는 시간)로 부딪히는 기운을 완화할 수 있음"
        f_gender_str = f_gender_val if 'f_gender_val' in locals() else ("여성" if gender == "남성" else "남성")
        if is_2person:
            spouse_issue_all_str = f"남명: {m_spouse_issue_str} || 여명: {f_spouse_issue_str}"
            if 'gh_engine' in locals() and hasattr(engine, 'get_gunghap_harmony_facts'):
                harmony_index_str = engine.get_gunghap_harmony_facts(gh_engine)
                shinsal_risk_str = engine.get_gunghap_risk_facts(gh_engine)
            else:
                harmony_index_str = "궁합 조화도 산출 정보 없음"
                shinsal_risk_str = "신살 위험 요소 산출 정보 없음"
        else:
            spouse_issue_all_str = spouse_issue_str
            try:
                _ss_grp = [engine.get_group_ss(engine.get_ss(ds, c)) for c in [hs, ms, ys, hb, db, mb, yb]]
                _wealth_n = _ss_grp.count('재성')
                _peace_n = sum(1 for x in _ss_grp if x in ('인성', '비겁'))
                _balance = "재물 쪽으로 기운이 쏠려 있음" if _wealth_n > _peace_n + 1 else ("내면의 안정 쪽 비중이 큼" if _peace_n > _wealth_n + 1 else "재물과 내면 평화가 대체로 균형을 이룸")
                harmony_index_str = f"재물을 뜻하는 재성 {_wealth_n}개, 내면의 안정과 버팀목을 뜻하는 인성·비겁 {_peace_n}개 → {_balance}"
            except Exception:
                harmony_index_str = "재물과 내면 평화의 균형 정보 없음"
            if hasattr(engine, 'get_love_shinsal_risk_facts'):
                shinsal_risk_str = engine.get_love_shinsal_risk_facts([hs, ds, ms, ys], [hb, db, mb, yb], gender)
            else:
                shinsal_risk_str = "연애 관련 신살 판정 정보 없음"

        def _yong_flow_fact_for(_up):
            """그림(1-1~1-4)의 '도움이 되는 기운 선'이 평소보다 센 때·약한 때를 풀이용 글감으로 만듭니다. 해당 상품이 아니면 '(해당 없음)'"""
            try:
                import flow_chart as _fc
                _md = ("life" if "1-1" in _up else "daewun" if "1-2" in _up else "month" if "1-3" in _up else "week" if "1-4" in _up else None)
                if not _md or _md == "daewun" or str(_up).startswith("5-"):
                    return "(해당 없음)"
                _wk = engine.get_weekly_calendar_data(selected_target_date, ds_hanja, yb, db) if (_md == "week" and hasattr(engine, 'get_weekly_calendar_data')) else None
                return _fc.yong_flow_fact(engine, ds_hanja, gans, jjis, int(sol_y), daewun_data_list, _md, curr_year,
                                          selected_target_date.month, selected_target_date, _wk) or "(해당 없음)"
            except Exception:
                return "(해당 없음)"

        prompt_data = {
            "yong_flow_fact_str": _yong_flow_fact_for(u_product),
            # ── A. 신청자 기본 ──
            "name": name, "age": age, "gender": gender, "marital": u_marital,
            "age_prompt": engine.get_age_prompt(age), "gender_prompt": engine.get_gender_prompt(gender),
            "marital_prompt": engine.get_marital_prompt(gender, u_marital), "yukchin_rule": engine.get_yukchin_rule(gender, u_marital),
            "m_marital": m_marital_val,
            "f_marital": f_marital_val,
            "remarriage_facts": engine.get_remarriage_facts(ds_hanja, [hs, ds_hanja, ms, ys], [hb, db, mb, yb], gender, u_marital, dw_g_cur, dw_j_cur),
            "child_star_facts": engine.get_child_star_facts(ds_hanja, [hs, ds_hanja, ms, ys], [hb, db, mb, yb], gender, u_marital),
            "child_daewun_balance_facts": engine.get_child_daewun_balance_facts(ds_hanja, [hs, ds_hanja, ms, ys], [hb, db, mb, yb], gender, daewun_data_list),
            "child_timing_facts": engine.get_child_timing_facts(ds_hanja, gender, daewun_data_list),
            "jae_risk_facts": engine.get_gungeop_jaeseong_risk_facts(ds_hanja, [hs, ds_hanja, ms, ys], [hb, db, mb, yb], next((d.get("c_hanja", "") for d in daewun_data_list if d.get("is_current")), ""), next((d.get("j_hanja", "") for d in daewun_data_list if d.get("is_current")), "")),
            "m_remarriage_facts": engine.get_remarriage_facts(m_gans_val[1], m_gans_val, m_jjis_val, "남성", m_marital_val) if 'm_gans_val' in locals() else "",
            "f_remarriage_facts": engine.get_remarriage_facts(f_gans_val[1], f_gans_val, f_jjis_val, "여성", f_marital_val) if 'f_gans_val' in locals() else "",
            "couple_link_facts": engine.get_couple_link_facts(m_gans_val, m_jjis_val, f_gans_val, f_jjis_val, m_marital_val, f_marital_val) if ('m_gans_val' in locals() and 'f_gans_val' in locals()) else "",
            "couple_love_shinsal_facts": ("남명: " + engine.get_love_shinsal_risk_facts(m_gans_val, m_jjis_val, "남성") + " || 여명: " + engine.get_love_shinsal_risk_facts(f_gans_val, f_jjis_val, "여성")) if ('m_gans_val' in locals() and 'f_gans_val' in locals()) else "",
            "m_name": name if gender == "남성" else p_name_val if 'p_name_val' in locals() else "신랑",
            "f_name": p_name_val if 'p_name_val' in locals() and gender == "남성" else name,
            "f_gender": f_gender_str,
            "user_concern": st.session_state.get('user_concern', '').strip() or "(특별히 남기신 고민 사항 없음)",

            # ── B. 원국 기본 팩트 ──
            "ds": ds, "db": db, "gyukgook_detail": gyukgook_detail,
            "gyuk_name_fact": gyukgook, "w_val_fact": w_val, "i_val_fact": i_val,
            "ilju_name_fact": i_key,
            "ilgan_fact": engine.get_ilgan_fact(ds_hanja), "ilji_fact": engine.get_ilji_fact(db), "daewun_heading_str": engine.get_daewun_heading_str(daewun_data_list),
            "ilgwi_fact": engine.get_ilgwi_fact(ds_hanja, db, hb, [hb, db, mb, yb]),
            "gosin_gwasook_wonguk_fact": engine.get_gosin_gwasook_wonguk_fact(ds_hanja, db, [hb, db, mb, yb], gender),
            "ilju_master_prompt_context": ilju_master_context,
            "ilju_extra_context": ilju_extra_context,
            "saju_fact_summary": saju_fact_summary,
            "oheng_counts_str": f"목:{counts['목']} 화:{counts['화']} 토:{counts['토']} 금:{counts['금']} 수:{counts['수']}",
            "hap_chung_hyoung_pa_hae": hap_chung_hyoung_pa_hae, "won_guk_vaults_str": won_guk_vaults_str,
            "amyeonghap_fact_str": engine.get_amyeonghap_facts([hs, ds, ms, ys], [hb, db, mb, yb], ds),
            "wolryeong_fact": w_val,
            "wolryeong_detail_fact": wolryeong_detail_fact,
            "nyeonju_fact": nyeonju_fact,
            "siju_fact": siju_fact,
            "nyeonju_shape_fact": nyeonju_shape_fact,
            "siju_shape_fact": siju_shape_fact,
            "ilju_structure_fact": ilju_structure_fact,
            "ideal_spouse_basic_fact": ideal_spouse_basic_fact,
            "yongshin_fact_str": yongshin_fact_str,
            "jaeda_sinyak_fact_str": engine.get_jaeda_sinyak_fact(counts, mb, ds, db, mg=ms),

            # ── C. 신살 · 귀인 · 공망 · 삼재 ──
            "shinsal_str": shinsal_str, "shinsal_by_palace_str": shinsal_by_palace_str,
            "shinsal12_fact_str": engine.get_12_shinsal_fact_str(yb, db, [hb, db, mb, yb], dw_j_cur, cur_sewun_ji_val, _cur_wol_pillar[1], _sel_pillar_d[1]),
            "shinsal12_book_facts": engine.get_12shinsal_book_facts(ds_hanja, yb, db, [hb, db, mb, yb], dw_j_cur, cur_sewun_ji_val, gender),
            "spouse_star_facts": engine.get_spouse_star_facts(ds_hanja, [hs, ds_hanja, ms, ys], [hb, db, mb, yb], gender) + engine.get_gwandasinyak_fact(counts, mb, ds, gender, db, ms),
            "dongju_pothae_facts": engine.get_dongju_pothae_facts(ds_hanja, db, [hb, db, mb, yb], gender, dw_j_cur, cur_sewun_ji_val, [hs, ds_hanja, ms, ys]),
            "eumyang_facts": engine.get_eumyang_facts([hs, ds_hanja, ms, ys], [hb, db, mb, yb]),
            "vault_timing_fact_str": engine.get_vault_timing_fact_str(ds_hanja, [yb, mb, db, hb], [ys, ms, ds_hanja, hs], curr_year, dw_j_cur, cur_sewun_ji_val, _cur_wol_pillar[1], gender, _dw_by_year, int(sol_y), str(u_product).startswith("1-1")),
            "cheon_eul": guiin_str, "cheoneul_wonguk_fact": engine.get_cheoneul_wonguk_fact(ds_hanja, [hb, db, mb, yb]), "samjae_str": cur_samjae,
            "year_gongmang": n_gong, "day_gongmang": i_gong,
            "sewun_gongmang_fact": sewun_gongmang_fact,
            "year_gongmang_sipseong": year_gongmang_sipseong,
            "day_gongmang_sipseong": day_gongmang_sipseong,
            "gongmang_book_facts": engine.get_gongmang_book_facts(gans, jjis) if hasattr(engine, 'get_gongmang_book_facts') else "",
            "sipseong_dist_fact": engine.get_sipsung_dist_fact([(gans[3], jjis[3]), (gans[2], jjis[2]), (gans[1], jjis[1]), (gans[0], jjis[0])]) if hasattr(engine, 'get_sipsung_dist_fact') else "",
            "dynamic_shinsal_fact_str": engine.get_dynamic_shinsal_fact_str(1, gans, jjis, gender, engine._is_daewun_first_half(age, current_daewun_age)),
            "m_dynamic_shinsal_fact_str": m_dynamic_shinsal_fact_str,
            "f_dynamic_shinsal_fact_str": f_dynamic_shinsal_fact_str,
            "shinsal_risk_facts": shinsal_risk_str,

            # ── D. 대운 ──
            "dw_g_cur": dw_g_cur, "dw_j_cur": dw_j_cur,
            "dw_gj_cur": dw_gj_cur,
            "dw_gj_han_cur": dw_gj_han_cur,
            "dw_fact_str": f"현재 {dw_g_cur}{dw_j_cur}대운 가동 중 (체: {w_facts.get('dw_che', '-')})",
            "dw_relation_fact_str": engine.get_unun_relation_facts([hb, db, mb, yb], dw_j_cur, "대운", gans=[hs, ds, ms, ys], u_g=dw_g_cur, yong=_yong_el),
            "gan_hap_chung_str": engine.get_gan_rel_facts([hs, ds, ms, ys]),
            "siksang_jae_fact_str": engine.get_siksang_jae_fact(ds_hanja, [hs, ds, ms, ys], [hb, db, mb, yb]),
            "daewun_relation_all_str": daewun_relation_all_str,
            "dw_che": w_facts.get("dw_che", "대운 시공간 무대"),
            "daewun_che_flow_str": daewun_che_flow_str,
            "m_daewun_che_flow_str": daewun_che_flow_str if gender == "남성" else p_daewun_che_flow_str,
            "f_daewun_che_flow_str": p_daewun_che_flow_str if gender == "남성" else daewun_che_flow_str,
            "m_daewun_relation_all_str": daewun_relation_all_str if gender == "남성" else p_daewun_relation_all_str,
            "f_daewun_relation_all_str": p_daewun_relation_all_str if gender == "남성" else daewun_relation_all_str,
            "couple_daewun_overlap_str": couple_daewun_overlap_str,
            "couple_daewun_wave_str": couple_dw_wave_str,
            "couple_sewun_m_str": couple_sewun_m_str,
            "couple_sewun_f_str": couple_sewun_f_str,
            "couple_year_ganji_str": couple_year_ganji_str,
            "couple_shinsal_compare_str": couple_shinsal_compare_str,
            "couple_pillars_fact_str": couple_pillars_fact_str,
            "couple_ji_rel_str": couple_ji_rel_str,
            "couple_shinsal12_str": couple_shinsal12_str,
            "couple_gongmang_str": couple_gongmang_str,
            "couple_yongshin_str": couple_yongshin_str,
            "couple_gongmang_full_str": couple_gongmang_full_str,
            "daewun_full_fact_str": daewun_full_fact_str,
            "hang_un_vaults_str": engine.get_hang_un_vaults_str(dw_j_cur, [ys, ms, ds, hs], [yb, mb, db, hb]),

            # ── E. 세운 ──
            "new_year_note_str": (f"이 풀이는 새해 운세입니다. 풀이의 해는 {curr_year}년이며, 글에서 '올해'라는 말 대신 '새해' 또는 '{curr_year}년'이라고 써 주십시오. 새해는 아직 시작 전이므로 새해의 전반기와 후반기는 모두 앞으로 다가올 일이며 '지나온'이라고 쓰지 않고 미래형으로 씁니다." if new_year_mode else ""),
            "curr_year": target_year_val, "target_year": target_year_val,
            "next_year": target_year_val + 1,
            "cur_sewun_gan": cur_sewun_gan_val, "cur_sewun_ji": cur_sewun_ji_val,
            "curr_sewun_gan": cur_sewun_gan_val, "curr_sewun_ji": cur_sewun_ji_val,
            "sewun_gj_cur": sewun_gj_cur,
            "sewun_gj_han_cur": sewun_gj_han_cur,
            "sewun_che_flow_str": sewun_che_flow_str,
            "sewun_full_fact_str": sewun_full_fact_str,
            "sewun_relation_fact_str": engine.get_unun_relation_facts([hb, db, mb, yb], engine.JI[(curr_year-1984)%60%12], "세운", gans=[hs, ds, ms, ys], u_g=engine.GAN[(curr_year-1984)%60%10], yong=_yong_el),
            "sewun_relation_10y_str": sewun_relation_10y_str,
            "year_month_facts_str": engine.get_year_month_facts(target_year_val, ds, db, ys, yb, [hb, db, mb, yb], guiin_str, dw_j_cur, yong=engine.get_yongshin_elements(yongshin_fact_str), today=_now_kst.date(), gans=gans),
            "month_week_flow_str": (engine.get_month_week_flow_str(selected_target_date.year, curr_m, ds, db, today=_now_kst.date()) if ("1-3" in u_product and hasattr(engine, "get_month_week_flow_str")) else ""),
            "year_wolun_che_flow_str": engine.get_year_wolun_che_flow_str(target_year_val, ds, db, today=_now_kst.date()) if hasattr(engine, "get_year_wolun_che_flow_str") else "",
            "yeonin_wolun_str": engine.get_yeonin_wolun_flow_str(_now_kst.year, ds, db, st.session_state.get("u_g", "여성"), today=_now_kst.date()) if hasattr(engine, "get_yeonin_wolun_flow_str") else "",
            "cheongan_hap_fact_str": engine.get_cheongan_hap_fact(ys, ms, ds, hs, jjis=[yb, mb, db, hb], gender=gender) if hasattr(engine, "get_cheongan_hap_fact") else "",
            "jiji_hap_group_fact_str": engine.get_jiji_samhap_bangap_fact(yb, mb, db, hb, ds, gans=[ys, ms, ds, hs], yong=_yong_el) if hasattr(engine, "get_jiji_samhap_bangap_fact") else "",
            "cheongan_chung_fact_str": engine.get_cheongan_chung_fact(ys, ms, ds, hs) if hasattr(engine, "get_cheongan_chung_fact") else "",
            "jiji_yukhap_fact_str": engine.get_jiji_yukhap_fact(yb, mb, db, hb, ds) if hasattr(engine, "get_jiji_yukhap_fact") else "",

            # ── F. 월운 ──
            "curr_m": curr_m,
            "wolun_gj_cur": wolun_gj_cur,
            "wolun_gj_han_cur": wolun_gj_han_cur,
            "wolun_relation_fact_str": engine.get_unun_relation_facts([hb, db, mb, yb], _cur_wol_pillar[1], "월운", gans=[hs, ds, ms, ys], u_g=_cur_wol_pillar[0], yong=_yong_el),
            "samhyung_wolun_fact_str": engine.check_samhyung_facts([yb, mb, db, hb], dw_j_cur, sewun_j=engine.JI[(curr_year-1984)%60%12], wolun_j=_cur_wol_pillar[1]),
            "wolun_first_half_facts_str": engine.get_half_period_day_facts(wolun_first_half, ds, db, ys, yb, [hb, db, mb, yb], guiin_str, yong=engine.get_yongshin_elements(yongshin_fact_str), today=_now_kst.date(), gans=gans),
            "wolun_second_half_facts_str": engine.get_half_period_day_facts(wolun_second_half, ds, db, ys, yb, [hb, db, mb, yb], guiin_str, yong=engine.get_yongshin_elements(yongshin_fact_str), today=_now_kst.date(), gans=gans),
            "wolun_tail_period": re.sub(r'\d{4}년 ', '', wolun_tail_period),
            "wolun_tail_pillar": f"{_tail_g}{_tail_j}",
            "wolun_tail_facts_str": (engine.get_half_period_day_facts(wolun_tail_period, ds, db, ys, yb, [hb, db, mb, yb], guiin_str, yong=engine.get_yongshin_elements(yongshin_fact_str), today=_now_kst.date(), gans=gans) if wolun_tail_period else ""),
            "wolun_tail_fact_str": (engine.get_wolun_tail_fact(ds, db, _tail_g, _tail_j, w_facts.get("sewun_che", "")) if (wolun_tail_period and _tail_j and hasattr(engine, "get_wolun_tail_fact")) else ""),
            "period_day_facts_str": (engine.get_wolun_month_day_facts((wolun_tail_period or wolun_first_half), wolun_second_half, ds, db, ys, yb, [hb, db, mb, yb], guiin_str, yong=engine.get_yongshin_elements(yongshin_fact_str), today=_now_kst.date(), gans=gans) if ("1-3" in u_product and hasattr(engine, "get_wolun_month_day_facts")) else engine.get_period_day_facts(selected_target_date, 30, ds, db, ys, yb, [hb, db, mb, yb], guiin_str, yong=engine.get_yongshin_elements(yongshin_fact_str), today=_now_kst.date(), gans=gans)),

            # ── G. 일운 · 주간 ──
            "target_date_str": selected_target_date.strftime("%Y년 %m월 %d일"),
            "ilun_gj_cur": ilun_gj_cur,
            "ilun_gj_han_cur": ilun_gj_han_cur,
            "ilun_relation_fact_str": engine.get_unun_relation_facts([hb, db, mb, yb], _sel_pillar_d[1], "일운", gans=[hs, ds, ms, ys], u_g=_sel_pillar_d[0], yong=_yong_el),
            "ilun_gongmang_fact": "; ".join([x for x in [("일 기준 공망" if (_sel_pillar_d[1] in str(i_gong) and _sel_pillar_d[1] not in _won_ji_h) else "")] if x]) or "(해당 없음 — 공망은 글에 한 글자도 쓰지 말 것)",
            "time_block_relation_str": engine.get_time_block_relation_facts([hb, db, mb, yb], wolun_j=_cur_wol_pillar[1], ilun_j=_sel_pillar_d[1], now=(_now_kst if selected_target_date == _now_kst.date() else None)),
            "week_range_str": (lambda _s0: f"{_s0.month}/{_s0.day}~{(_s0 + dt_mod.timedelta(days=6)).month}/{(_s0 + dt_mod.timedelta(days=6)).day}")(selected_target_date - dt_mod.timedelta(days=(selected_target_date.weekday() + 1) % 7)),
            "week_day_kw_str": (engine.get_week_day_kw_str(selected_target_date, ds, db, today=_now_kst.date()) if ("1-4" in u_product and hasattr(engine, "get_week_day_kw_str")) else ""),
            "week_day_facts_str": engine.get_period_day_facts(selected_target_date - dt_mod.timedelta(days=(selected_target_date.weekday() + 1) % 7), 7, ds, db, ys, yb, [hb, db, mb, yb], guiin_str, yong=engine.get_yongshin_elements(yongshin_fact_str), today=_now_kst.date(), gans=gans, keep_past=True),

            # ── H. 폭포수 체용 종합 · 삼형 · 반기 ──
            "woonse_fact_str": w_facts.get("woonse_fact_str", "[⚠️ 이 항목은 근거 자료가 부족함 — 이 항목에 근거해 재물·구체적 사건을 절대 단정하지 말고, 세운 십성의 일반적 의미만 원론적으로 서술할 것]"),
            "sewun_kw": w_facts.get("sewun_kw", "변화 감지"),
            "wolun_kw": w_facts.get("wolun_kw", "변화 감지"),
            "ilun_kw": w_facts.get("ilun_kw", "변화 감지"),
            "ilun_kw_first": w_facts.get("ilun_kw_first", "변화 감지"),
            "ilun_kw_second": w_facts.get("ilun_kw_second", "변화 감지"),
            "unun_yongshin_status_str": engine.get_unun_yongshin_status(yongshin_fact_str, _cur_wol_pillar[0], _cur_wol_pillar[1], _sel_pillar_d[0], _sel_pillar_d[1]) if hasattr(engine, "get_unun_yongshin_status") else "",
            "first_half_period": ((re.sub(r'\([^)]*\)', '', re.sub(r'\d{4}년 ', '', seun_first_half)) if u_product.startswith("1-2") else seun_first_half) if any(u_product.startswith(_p) for _p in ("1-1", "1-2", "2-4")) else re.sub(r'\d{4}년 ', '', wolun_first_half)) + (" [아직 시작 전: 앞으로 다가올 흐름이므로 미래형으로만 쓰고 '지금 지나고 있는'·'이미'·'지나온'은 쓰지 않음]" if ('new_year_mode' in globals() and new_year_mode and u_product.startswith("1-1")) else ""),
            "second_half_period": ((re.sub(r'\([^)]*\)', '', re.sub(r'\d{4}년 ', '', seun_second_half)) if u_product.startswith("1-2") else seun_second_half) if any(u_product.startswith(_p) for _p in ("1-1", "1-2", "2-4")) else re.sub(r'\d{4}년 ', '', wolun_second_half)) + (" [아직 시작 전: 앞으로 다가올 흐름이므로 미래형으로만 쓰고 '지금 지나고 있는'·'이미'·'지나온'은 쓰지 않음]" if ('new_year_mode' in globals() and new_year_mode and u_product.startswith("1-1")) else ""),
            "half_tense_rule": ("새해 풀이이므로 전반기와 후반기는 둘 다 아직 시작되지 않은 때입니다. 두 구간 모두 '앞으로 다가올 흐름'으로 미래형('~하기 쉬워요', '~흐름이 열립니다')으로만 쓰고, 과거형과 '지금 지나고 있는'·'이미'·'지나온'은 쓰지 않습니다." if ('new_year_mode' in globals() and new_year_mode and u_product.startswith("1-1")) else "전반기 구간의 마지막 날이 오늘보다 앞서 있을 때는 '지나온 흐름'으로 과거형으로 짧게, 오늘이 그 구간 안에 있으면 '지금 지나고 있는 흐름'으로 써 주십시오. 두 구간이 모두 오늘보다 뒤에 있으면 둘 다 '다가올 흐름'으로 미래형으로 써 주십시오."),
            "today_str": _now_kst.strftime("%Y년 %m월 %d일"),
            "period_note_str": (
                (f"[이 풀이의 대상 기간] 고객이 직접 고른 '다음 달'({curr_m}월) 풀이입니다. 글에서 '이번 달'이라는 말 대신 '다음 달' 또는 '{curr_m}월'이라고 쓰고, "
                 f"오늘({_now_kst.strftime('%Y년 %m월 %d일')})은 이 달이 시작되기 전이므로 이 달의 모든 날짜는 앞으로의 일로 씁니다. "
                 f"아래 지시문에 나오는 '이번 달'은 모두 이 풀이의 대상 달을 뜻하므로 글에서는 '다음 달' 또는 '{curr_m}월'로 바꾸어 쓰고, '이번 달'은 한 번도 쓰지 않습니다. "
                 f"이 달 시작 앞의 며칠도 아직 오지 않은 때이므로 과거형으로 쓰지 않고 '~로 이어질 듯합니다'처럼 앞날의 말로 씁니다.")
                if (u_product.startswith("1-3") and _period_sel == "다음 달") else
                (f"[이 풀이의 대상 기간] 고객이 직접 고른 '다음 주'({(selected_target_date - dt_mod.timedelta(days=(selected_target_date.weekday() + 1) % 7)).month}/{(selected_target_date - dt_mod.timedelta(days=(selected_target_date.weekday() + 1) % 7)).day}~) 풀이입니다. "
                 f"글에서 '이번 주' 대신 '다음 주'로 쓰고, 오늘({_now_kst.strftime('%Y년 %m월 %d일')})은 그 주가 시작되기 전이므로 모든 날짜는 앞으로의 일로 씁니다. "
                 f"하루 단위 풀이는 다음 주 월요일({today_str}) 하루이며, 이 날을 가리킬 때 '오늘' 대신 '그날'이라고 씁니다.")
                if (u_product.startswith("1-4") and _period_sel == "다음 주(일)") else ""),
            "samhyung_fact_str": engine.check_samhyung_facts([yb, mb, db, hb], dw_j_cur, sewun_j=engine.JI[(curr_year-1984)%60%12], wolun_j=_cur_wol_pillar[1], ilun_j=_sel_pillar_d[1]),
            "samhyung_potential_facts": engine.check_samhyung_facts([yb, mb, db, hb], dw_j_cur),
            "samhyung_sewun_facts": engine.check_samhyung_facts([yb, mb, db, hb], dw_j_cur, sewun_j=engine.JI[(curr_year-1984)%60%12]),
            "ohang_supply_str": engine.get_ohang_deficiency_supply_str(counts, [
                ("대운", dw_g_cur, dw_j_cur, engine._is_daewun_first_half(age, current_daewun_age)),
                ("세운", engine.GAN[(curr_year-1984)%60%10], engine.JI[(curr_year-1984)%60%12], engine._is_sewun_first_half(_now_kst)),
                ("월운", _cur_wol_pillar[0], _cur_wol_pillar[1], engine._is_wolun_first_half(_now_kst)),
                ("일운", _sel_pillar_d[0], _sel_pillar_d[1], engine._is_ilun_first_half(_now_kst.hour, _now_kst.minute)),
            ]),

            # ── I. 귀인 · 도화 · 고신과숙 시기 ──
            "cheon_eul_timing_fact_str": cheon_eul_timing_fact_str,
            "dohwa_mangsin_yeokma_fact_str": dohwa_mangsin_yeokma_fact_str,
            "gosin_gwasook_timing_fact_str": gosin_gwasook_timing_fact_str,

            # ── J. 재물 · 건강 · 직업 · 연애 · 배우자 특화 ──
            "adv_warning_str": adv_warning_str,
            "health_erosion_facts": health_erosion_str,
            "health_tumor_facts": health_tumor_str,
            "health_cognitive_facts": health_cognitive_str,
            "health_siksang_facts": health_siksang_str,
            "health_samhyeong_facts": health_samhyeong_facts,
            "byeongyak_facts": byeongyak_facts,
            "sanggwan_gwan_facts": sanggwan_gwan_facts,
            "hapban_facts": hapban_facts,
            "sangjin_paryo_facts": sangjin_paryo_facts,
            "jaeseong_status_fact_str": jaeseong_status_fact_str,
            "samja_comb_facts": samja_comb_facts,
            "wealth_earth_facts": wealth_earth_facts,
            "love_wonjin_facts": love_wonjin_facts,
            "career_aptitude_facts": career_aptitude_facts,
            "marriage_bogeum_facts": marriage_bogeum_facts,
            "action_solutions": action_solutions_str,
            "ideal_spouse_fact": ideal_spouse_fact,
            "m_ideal_spouse_fact": m_ideal_spouse_fact,
            "f_ideal_spouse_fact": f_ideal_spouse_fact,
            "m_spouse_issue_facts": m_spouse_issue_str,
            "f_spouse_issue_facts": f_spouse_issue_str,
            "m_cheongan_hap_fact_str": m_cheongan_hap_str,
            "f_cheongan_hap_fact_str": f_cheongan_hap_str,
            "m_jiji_hap_group_fact_str": m_jiji_hap_str,
            "f_jiji_hap_group_fact_str": f_jiji_hap_str,
            "m_cheongan_chung_fact_str": m_cheongan_chung_str,
            "f_cheongan_chung_fact_str": f_cheongan_chung_str,
            "m_jiji_yukhap_fact_str": m_jiji_yukhap_str,
            "f_jiji_yukhap_fact_str": f_jiji_yukhap_str,
            "spouse_issue_facts": spouse_issue_all_str,

            # ── K. 상담 목표 · 택일 · 출산 ──
            "wealth_goal": st.session_state.get('wealth_goal', '자산 증식'),
            "career_goal": st.session_state.get('career_goal', '직업 적성'),
            "love_goal": st.session_state.get('love_goal', '인연 관계'),
            "health_goal": st.session_state.get('health_goal', '건강 관리'),
            "study_goal": st.session_state.get('study_goal', '학업 전반'),
            "tackil_purpose": st.session_state.get('tackil_purpose', '이사'),
            "target_date_range": f"{st.session_state.get('moving_start', selected_target_date)} ~ {st.session_state.get('moving_end', selected_target_date + dt_mod.timedelta(days=30))}",
            "best_moving_days_str": best_moving_days_str,
            "alternative_space_facts": alternative_space_str,
            "delivery_top5_str": delivery_top5_str,
            "baby_gender": st.session_state.get('baby_gender', '미정'),

            # ── L. 궁합 · 타 감명서 비교 ──
            "gh_score": gh_score, "gh_grade": gh_grade,
            "harmony_index_facts": harmony_index_str,
            "other_reading_text": (engine.원문_번호붙이기(user_entered_text)[0] if u_product.startswith("5-") else user_entered_text) if compare_mode == "외부 타 감명서 원문 대조" else "(실제 제출된 외부 원문 없음 - AI가 일반적인 전통 명리학 술사가 신살 나열과 오행 개수 위주로만 통상적으로 작성했을 법한 정형화된 해석을 먼저 짧게(3~5문장) 스스로 재현하여 이것을 비교 대상으로 삼을 것)",
            "other_report": user_entered_text,
            "dosik_fact_str": engine.get_dosik_fact(ds, [hs, ms, ys], [hb, db, mb, yb]),
            "jaeseong_fact_str": engine.get_jaeseong_fact(ds, [hs, ms, ys], [hb, db, mb, yb], st.session_state.get("u_g", "여성"), u_marital),
            "inseong_fact_str": engine.get_inseong_fact(ds, [hs, ds, ms, ys], [hb, db, mb, yb]),
            "other_year_relation_facts": (
                engine.get_text_year_relation_facts(user_entered_text, [hb, db, mb, yb], sol_y, daewun_data_list, gans=[hs, ds, ms, ys])
                if ("5-1." in u_product and compare_mode == "외부 타 감명서 원문 대조") else "(해당 없음)"
            )
        }

        class SafeDict(dict):
            def __missing__(self, key): return '{' + key + '}'
        
        def get_prompt_var_name(u_prod):
            if "1-1" in u_prod: return "프롬프트_1_1_기본"
            if "1-2" in u_prod: return "프롬프트_1_2_연도운_신"
            if "1-3" in u_prod: return "프롬프트_1_3_월운"
            if "1-4" in u_prod: return "프롬프트_1_4_일운"
            if "2-1" in u_prod: return "프롬프트_2_1_재물운"
            if "2-2" in u_prod: return "프롬프트_2_2_연애운"
            if "2-3" in u_prod: return "프롬프트_2_3_진학운"
            if "2-4" in u_prod: return "프롬프트_2_4_직업운"
            if "2-5" in u_prod: return "프롬프트_2_5_건강운"
            if "2-6" in u_prod: return "프롬프트_2_6_이사_택일"
            if "2-7" in u_prod: return "프롬프트_2_7_개업_택일"
            if "3-1" in u_prod: return "프롬프트_3_1_궁합"
            if "3-2" in u_prod: return "프롬프트_3_2_결혼택일"
            if "3-3" in u_prod: return "프롬프트_3_3_출산택일"
            if "5-1" in u_prod: return "프롬프트_5_1_사주대조"
            if "5-2" in u_prod: return "프롬프트_5_2_궁합대조"
            return "프롬프트_1_1_기본"

        prompt_var_name = get_prompt_var_name(u_product)
        if str(u_product).startswith("5-1") and _kind_5_1 != "1-1":
            prompt_var_name = {"2-1": "프롬프트_5_1_재물운", "2-2": "프롬프트_5_1_연애운", "2-3": "프롬프트_5_1_진학운", "2-4": "프롬프트_5_1_직업운", "2-5": "프롬프트_5_1_건강운"}.get(_kind_5_1, prompt_var_name)
        if not hasattr(prompts, prompt_var_name):
            st.error(f"🚨 시스템 경고: prompts.py 파일 안에 '{prompt_var_name}' 변수가 없습니다!")
            target_prompt = getattr(prompts, "프롬프트_1_1_기본", "")
        else:
            target_prompt = getattr(prompts, prompt_var_name, "")

        if hasattr(engine, 'build_shinsal_dict_str'):
            prompt_data["shinsal_dict_str"] = engine.build_shinsal_dict_str(" ".join(str(_v) for _k, _v in prompt_data.items() if isinstance(_v, str) and _k != "ilju_master_prompt_context"))
        formatted_prompt = target_prompt.format_map(SafeDict(prompt_data))

        # 🆕 관리자가 입력한 'AI 수정 지시사항'을 실제로 프롬프트에 반영
        feedback_note = st.session_state.get('ai_feedback_prompt', '').strip()
        if feedback_note:
            formatted_prompt += f"""

        🚨 [관리자 최우선 수정 지시사항 - 반드시 100% 반영하여 다시 작성할 것]
        {feedback_note}
        """

        raw_response = call_claude_api(formatted_prompt)
        if isinstance(raw_response, str) and "\ufffd" in raw_response:
            raw_response = call_claude_api(formatted_prompt) or raw_response
        
        if raw_response and isinstance(raw_response, str):
            clean_raw = raw_response.replace("```html", "").replace("```markdown", "").replace("```", "").replace("\ufffd", "").strip()
            clean_raw = re.sub(r"</?span[^>]*>", "", clean_raw)      # AI가 섞은 HTML 색상 태그 제거
            clean_raw = re.sub(r"\s*[—–]\s*", ", ", clean_raw)       # 줄표(—)는 쉼표로
            if "1-4" in u_product:
                clean_raw = re.sub(r"[^.\n]*(?:삼형|천을귀인|공망)[^.\n]*?(?:해당하지 (?:도 )?않|해당되지 않|해당 사항이 없|아니며|아닙니다|보이지 않)[^.\n]*\.[ ]*", "", clean_raw)
            if u_product.startswith("3-3"):
                clean_raw = re.sub(r'^\s*(?:1\.\s*)?(새 생명 마중을 위한 출산 길일 추천 방법)\s*$', r'1. \1', clean_raw, count=1, flags=re.M)
            ai_output_html = html_views.format_ai_text_to_html(clean_raw, applicant_name=name, extra_names=[p_name_val] if 'p_name_val' in locals() and p_name_val else [])
        else:
            ai_output_html = "<p style='padding:20px;'>분석 결과를 불러오지 못했습니다.</p>"

        # ----------------------------------------------------------------------
        # 📦 마커 치환 유틸리티 함수
        # ----------------------------------------------------------------------
        def sub_marker(text, marker_name, table_code):
            safe_table_code = str(table_code)
            pattern = r'[ \t]*\[\s*\*?\*?\s*' + marker_name + r'\s*\*?\*?\s*\]'
            return re.sub(pattern, lambda m: safe_table_code, text, flags=re.IGNORECASE)

        # 안전 변수 로드
        safe_part_1 = str(part_1_fact).replace('\n', ' ') if 'part_1_fact' in locals() else ""
        safe_part_2 = str(part_2_intro).replace('\n', ' ') if 'part_2_intro' in locals() else ""
        safe_part_3 = str(part_3_golden) if 'part_3_golden' in locals() and part_3_golden else ""
        safe_part_1_gh = str(part_1_fact_gunghap).replace('\n', ' ') if 'part_1_fact_gunghap' in locals() else ""

        # ----------------------------------------------------------------------
        # 🔒 [입금확인 보안 규칙] 입금확인 완료 시에만 직인 날인, 미입금 시 미날인
        # ----------------------------------------------------------------------
        is_paid = False
        if is_admin_mode:
            is_paid = True
        elif st.session_state.get('is_paid', False) or st.session_state.get('payment_verified', False):
            is_paid = True
        elif 'admin_orders' in st.session_state:
            curr_gid = st.session_state.get('admin_proc_id', '')
            if curr_gid and st.session_state['admin_orders'].get(curr_gid, {}).get('is_paid', False):
                is_paid = True
        elif st.session_state.get('preview_sign_val', False):
            is_paid = True

        safe_part_5 = html_views.get_choyeon_sign_html() if is_paid and hasattr(html_views, 'get_choyeon_sign_html') else ""
        closing_part = html_views.get_closing_html(name, sign_html=safe_part_5).strip()
        safe_sign_full = html_views.get_signature_block_html(safe_part_5, 14)   # 글자 서명 + 낙관
        current_ai = ai_output_html if 'ai_output_html' in locals() and ai_output_html else "<p>분석 결과를 불러오지 못했습니다.</p>"

        final_render_html = ""

        # ==============================================================================
        # 📦 1인용 공통 본문 상단 기본 5대 묶음 (1-1 ~ 2-5, 5-1 사용)
        # ==============================================================================
        # 공통 테이블 및 텍스트 안전 변수 로드
        sewun_table_code = sewun_html if 'sewun_html' in locals() and sewun_html else ""
        wolun_table_code = wolun_html if 'wolun_html' in locals() and wolun_html else ""
        golden_text_code = safe_part_3 if 'safe_part_3' in locals() and safe_part_3 else ""
        intro_block = intro_html if 'intro_html' in locals() and intro_html else ""

        base_top_block = f"""
        {main_title_html}
        {info_h}
        {table_html}
        {master_bar_html}
        {un_html}
        {golden_text_code}
        """

        # ==============================================================================
        # 🎯 전 상품(1-1 ~ 5-2) 본문 조립 및 마커 치환 분기
        # ==============================================================================

        # ----------------------------------------------------------------------
        # [1계열] 종합 및 시계열 운세
        # ----------------------------------------------------------------------
        if u_product.startswith("1-1"):
            # 1-1. 사주팔자 및 총 운세 풀이 (대운표 바로 아래에 intro_html, 그 다음 golden_text, 그 다음 통변 — golden_text는 위에서 이미 보여줬으므로 본문 안 마커는 빈 값으로 제거)
            formatted_ai = sub_marker(current_ai, 'DAEWUN_TABLE_HERE', un_html)
            formatted_ai = sub_marker(formatted_ai, 'SEWUN_TABLE_HERE', sewun_table_code)
            formatted_ai = sub_marker(formatted_ai, 'GOLDEN_TEXT_HERE', '')
            formatted_ai = sub_marker(formatted_ai, 'CHOYEON_SIGN_HERE', '')
            # 다섯 기운의 흐름 그림은 2장 '1) 대운의 흐름' 소제목 바로 아래에 넣음 (소제목을 못 찾으면 아래 기본 자리에 그대로 나옴)
            if flow_html and flow_html not in formatted_ai:
                formatted_ai = re.sub(r"(<div class='sub-title'[^>]*>\s*(?:<b>)?\s*1\)\s*대운의 흐름[^<]*(?:</b>)?\s*</div>)", lambda m: m.group(1) + "\n" + flow_html + "\n", formatted_ai, count=1)
            if flow_html and flow_html not in formatted_ai:
                formatted_ai = re.sub(r'(^[ \t]*(?:#{1,4}[ \t]*)?(?:\*\*)?1\)[ \t]*대운의 흐름[^\n]*\n)', lambda m: m.group(1) + flow_html + "\n", formatted_ai, count=1, flags=re.M)
            
            body_content = f"""
            {main_title_html}
            {info_h}
            {table_html}
            {master_bar_html}
            {'' if ('대운의 흐름 (대운수' in formatted_ai) else un_html}
            {'' if (not flow_html or flow_html in formatted_ai) else flow_html}
            {intro_block}
            {formatted_ai}
            {closing_part}
            """
            final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        elif u_product.startswith("1-2"):
            # 1-2. 올 해 운세 풀이 (연운)
            _sw_pat = r'[ \t]*\[\s*\*?\*?\s*SEWUN_TABLE_HERE\s*\*?\*?\s*\]'
            _sw_cnt = [0]
            def _sw_first_only(m):
                _sw_cnt[0] += 1
                return ""
            formatted_ai = re.sub(_sw_pat, _sw_first_only, current_ai, flags=re.IGNORECASE)
            formatted_ai = sub_marker(formatted_ai, 'WOLUN_TABLE_HERE', wolun_table_code)
            formatted_ai = sub_marker(formatted_ai, 'DAEWUN_TABLE_HERE', '')
            
            _top_12 = f"""
            {main_title_html}
            {info_h}
            {table_html}
            {master_bar_html}
            {flow_html}
            <div style='break-before: page; page-break-before: always;'></div>
            """
            body_content = f"{_top_12}{formatted_ai}{closing_part}"
            final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        elif u_product.startswith("1-3"):
            # 1-3. 이번 달 운세 풀이 (월운)
            formatted_ai = sub_marker(current_ai, 'SEWUN_TABLE_HERE', '')
            formatted_ai = sub_marker(formatted_ai, 'WOLUN_TABLE_HERE', '')
            formatted_ai = sub_marker(formatted_ai, 'DAEWUN_TABLE_HERE', '')
            formatted_ai = sub_marker(formatted_ai, 'WEEKLY_CALENDAR_HERE', '')

            _top_13 = f"""
            {main_title_html}
            {info_h}
            {table_html}
            {master_bar_html}
            {flow_html}
            <div style='break-before: page; page-break-before: always;'></div>
            """
            body_content = f"{_top_13}{formatted_ai}{closing_part}"
            final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        elif u_product.startswith("1-4"):
            # 1-4. 주간 및 일일 운세 풀이 (폭포수 운세)
            formatted_ai = sub_marker(current_ai, 'SEWUN_TABLE_HERE', '')
            formatted_ai = sub_marker(formatted_ai, 'WOLUN_TABLE_HERE', '')
            formatted_ai = sub_marker(formatted_ai, 'DAEWUN_TABLE_HERE', '')
            _wk_days_14 = engine.get_weekly_calendar_data(selected_target_date, ds_hanja, yb, db) if hasattr(engine, 'get_weekly_calendar_data') else []
            _wk_table_14 = html_views.generate_weekly_calendar_html(_wk_days_14, selected_target_date.day, yb, db, engine) if _wk_days_14 and hasattr(html_views, 'generate_weekly_calendar_html') else ""
            formatted_ai = sub_marker(formatted_ai, 'WEEKLY_CALENDAR_HERE', _wk_table_14)

            _top_14 = f"""
            {main_title_html}
            {info_h}
            {table_html}
            {master_bar_html}
            {flow_html}
            <div style='break-before: page; page-break-before: always;'></div>
            """
            body_content = f"{_top_14}{formatted_ai}{closing_part}"
            final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        # ----------------------------------------------------------------------
        # [2계열] 2030 테마별 인생 특화 분석 (2-1 ~ 2-5)
        # ----------------------------------------------------------------------
        elif u_product.startswith("2-6") or u_product.startswith("2-7"):
            # 2-6. 이사 택일 / 2-7. 개업 택일
            tackil_target_dt = st.session_state.get('moving_start', selected_target_date)
            weekly_days_data = engine.get_weekly_calendar_data(tackil_target_dt, ds_hanja, yb, db) if hasattr(engine, 'get_weekly_calendar_data') else []
            weekly_table_code = html_views.generate_weekly_calendar_html(weekly_days_data, tackil_target_dt.day, yb, db, engine) if hasattr(html_views, 'generate_weekly_calendar_html') else ""            
            formatted_ai = sub_marker(current_ai, 'DAEWUN_TABLE_HERE', '')
            formatted_ai = sub_marker(formatted_ai, 'SEWUN_TABLE_HERE', sewun_table_code)
            formatted_ai = sub_marker(formatted_ai, 'WOLUN_TABLE_HERE', wolun_table_code)
            formatted_ai = sub_marker(formatted_ai, 'WEEKLY_CALENDAR_HERE', weekly_table_code)
            
            body_content = f"{base_top_block}{formatted_ai}{closing_part}"
            final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        elif u_product.startswith("2-"):
            # 2-1 ~ 2-5. 재물 / 연애 / 진학 / 직업 / 건강 특화
            formatted_ai = sub_marker(current_ai, 'DAEWUN_TABLE_HERE', '')  
            formatted_ai = sub_marker(formatted_ai, 'SEWUN_TABLE_HERE', sewun_table_code + flow_html_th)
            formatted_ai = sub_marker(formatted_ai, 'WEEKLY_CALENDAR_HERE', '')
            
            body_content = f"{base_top_block}{formatted_ai}{closing_part}"
            final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        # ----------------------------------------------------------------------
        # [3계열] 2인용 궁합 및 택일 분석 (3-1 ~ 3-3)
        # ----------------------------------------------------------------------
        elif u_product.startswith("3-1") or u_product.startswith("5-2"):
            # 3-1. 결혼·재혼운 (궁합) 풀이 (3단 멀티 페이지 분할)
            m_ess, f_ess, g_ess = "", "", current_ai
            m_match = re.search(r'\[MALE_START\](.*?)\[MALE_END\]', current_ai, re.DOTALL)
            if m_match: m_ess = m_match.group(1).strip()
            f_match = re.search(r'\[FEMALE_START\](.*?)\[FEMALE_END\]', current_ai, re.DOTALL)
            if f_match: f_ess = f_match.group(1).strip()
            g_match = re.search(r'\[GUNGHAP_START\](.*?)\[GUNGHAP_END\]', current_ai, re.DOTALL)
            if g_match:
                g_ess = g_match.group(1).strip()
            else:
                # 🚨 AI가 [GUNGHAP_START]~[GUNGHAP_END] 태그를 제대로 못 닫았을 때,
                # 남명/여명 파트가 궁합란에 중복으로 섞이지 않도록 그 부분을 빼고 나머지만 사용
                g_ess = current_ai
                if m_match: g_ess = g_ess.replace(m_match.group(0), "")
                if f_match: g_ess = g_ess.replace(f_match.group(0), "")
                g_ess = g_ess.strip()

            m_daewun_html = un_html if gender == "남성" else (p_un_html if 'p_un_html' in locals() else un_html)
            f_daewun_html = (p_un_html if 'p_un_html' in locals() else un_html) if gender == "남성" else un_html
            c_daewun_html = html_views.get_daewun_compare_box(m_name_val, m_daewun_html, f_name_val, f_daewun_html) if hasattr(html_views, 'get_daewun_compare_box') else ""
            # [추가] 남명·여명 대운표 대신 십성 흐름 그림 (실패하면 위의 대운표가 그대로 나옴)
            try:
                _me = dict(ds=ds_hanja, gans=gans, jjis=jjis, by=int(sol_y), dw=daewun_data_list, name=name)
                _pt = dict(ds=p_ds_hanja, gans=p_gans, jjis=p_jjis, by=int(p_s_year), dw=p_daewun_data_list, name=p_name_val)
                _m_i, _f_i = (_me, _pt) if gender == "남성" else (_pt, _me)
                _cf = flow_chart.build_flow_couple_html(engine, _m_i, _f_i, curr_year)
                if _cf:
                    c_daewun_html = _cf
            except Exception as _fe6:
                st.warning(f"⚠️ [궁합 십성의 흐름] 그림표를 만들지 못했습니다: {type(_fe6).__name__}: {_fe6}")
            
            # 5-2: 제2부가 [GUNGHAP_END] 밖으로 나갔으면 궁합 쪽 글에 붙임
            if u_product.startswith("5-2") and g_match and "제2부" not in g_ess:
                _after52 = current_ai[g_match.end():].strip()
                if "제2부" in _after52:
                    g_ess = g_ess + "\n\n" + _after52
            g_ess = sub_marker(g_ess, 'COUPLE_DAEWUN_TABLES_HERE', c_daewun_html)
            g_ess = sub_marker(g_ess, 'DAEWUN_TABLE_HERE', c_daewun_html)

            # 5-2: 타 감명서 원문 상자를 "제2부" 바로 앞에 넣고, 인용되지 않은 원문 문장을 알려 줌
            if u_product.startswith("5-2"):
                external_raw_box = html_views.get_external_raw_text_box(user_entered_text) if hasattr(html_views, 'get_external_raw_text_box') else f"<div>{user_entered_text}</div>"
                _번호글, _총수 = engine.원문_번호붙이기(user_entered_text)
                g_ess, _빠짐 = engine.원문_번호_정리(g_ess, _총수)
                _p2 = g_ess.find('제2부')
                if _p2 >= 0:
                    _p2s = g_ess.rfind('\n', 0, _p2) + 1
                    g_ess = g_ess[:_p2s] + "<div style='break-before: page; page-break-before: always;'></div>" + external_raw_box + "\n" + g_ess[_p2s:]
                else:
                    g_ess = g_ess + "\n" + external_raw_box
                if _총수 and _빠짐:
                    import html as _html
                    _빠진줄 = [ln for ln in _번호글.splitlines() if int(ln[2:ln.index("]")]) in _빠짐]
                    g_ess = g_ess + "<div style='margin:14px 0; padding:10px 14px; border:1px solid #bbb; border-radius:8px; font-size:13px; color:#555;'><b>미대조 원문 문장 (" + str(len(_빠짐)) + "개)</b><br>" + "<br>".join(_html.escape(x) for x in _빠진줄) + "</div>"
            score_ui, closing_ui = "", ""
            if 'gh_engine' in locals() and hasattr(html_views, 'get_gunghap_score_visual_html') and not u_product.startswith("5-2"):
                score_ui = html_views.get_gunghap_score_visual_html(gh_engine)
                closing_ui = html_views.get_gunghap_closing(m_name_val, f_name_val, sign_html=safe_part_5) if hasattr(html_views, 'get_gunghap_closing') else ""
            g_ess += score_ui + closing_ui   # 낙관은 맺음말 서명 안에 함께 들어감
            
            if hasattr(html_views, 'get_gunghap_three_page_report'):
                final_render_html = html_views.get_gunghap_three_page_report(male_block, m_ess, female_block, f_ess, g_ess)
            else:
                p1 = html_views.get_final_report_box(f"{male_info_h if 'male_info_h' in locals() else info_h}{male_table_html if 'male_table_html' in locals() else table_html}{m_ess}")
                p2 = html_views.get_final_report_box(f"{female_info_h if 'female_info_h' in locals() else info_h}{female_table_html if 'female_table_html' in locals() else table_html}{f_ess}")
                p3 = html_views.get_final_report_box(f"{main_title_html}{g_ess}")
                final_render_html = f"{p1}<div style='page-break-before: always;'></div>{p2}<div style='page-break-before: always;'></div>{p3}"

        elif u_product.startswith("3-2"):
            # 3-2. 결혼 택일
            m_target_dt = st.session_state.get('start_date_m', st.session_state.get('target_date_m', selected_target_date))
            weekly_days_data = engine.get_weekly_calendar_data(m_target_dt, ds_hanja, yb, db) if hasattr(engine, 'get_weekly_calendar_data') else []
            weekly_table_code = html_views.generate_weekly_calendar_html(weekly_days_data, m_target_dt.day, yb, db, engine) if hasattr(html_views, 'generate_weekly_calendar_html') else ""            
            formatted_ai = sub_marker(current_ai, 'WEEKLY_CALENDAR_HERE', weekly_table_code)
            formatted_ai = formatted_ai + safe_sign_full
            
            couple_header = couple_info_h if 'couple_info_h' in locals() else safe_part_1_gh
            body_content = f"{main_title_html}{couple_header}{formatted_ai}"
            final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        elif u_product.startswith("3-3"):
            # 3-3. 출산 택일 (엔진이 계산한 TOP5 요약 상자 + 순위별 아기 사주표·마스터바·대운표 삽입)
            delivery_summary_code = html_views.get_delivery_summary_box(delivery_best_days) if hasattr(html_views, 'get_delivery_summary_box') else ""
            if delivery_best_days:
                delivery_summary_code += ("<div style='font-size:13px; color:#555; margin:0 0 6px 0; line-height:1.6;'>"
                                          "※ 자연분만은 진통이 오는 시각, 제왕절개는 정한 수술 시각을 따르며, 유도분만은 날짜만 정할 수 있어 시간대는 참고용입니다. "
                                          "분만 방식과 시기는 담당 의료진의 판단이 우선입니다.</div>")
            delivery_summary_code = f"<div style='break-inside: avoid; page-break-inside: avoid;'>{delivery_summary_code}</div>"
            # 1장(상자 앞쪽 글)만 줄 간격을 줄여 "출산 길일 한눈에 보기" 상자가 앞 쪽에 올라가기 쉽게 함
            _wk_pos = current_ai.find('WEEKLY_CALENDAR_HERE')
            if _wk_pos > 0:
                current_ai = current_ai[:_wk_pos].replace('line-height: 1.85 !important', 'line-height: 1.6 !important') + current_ai[_wk_pos:]
            formatted_ai = sub_marker(current_ai, 'WEEKLY_CALENDAR_HERE', delivery_summary_code)
            _baby_gender = st.session_state.get('baby_gender', '미정')
            _OH_KR = ['목', '화', '토', '금', '수']

            def _baby_chart_html(di, bg):
                """순위별 '아기 완성 명식' 머리글 + 사주원국표 + 마스터바 (자연분만 추천 시각 기준)"""
                if not di or 'chart' not in di:
                    return ""
                def _ts(t):
                    s = str(t.get('time_str', ''))
                    j = t.get('ji', '')
                    return (s.split(' (')[0] + f" {j}<span>시</span>") if j else s 
                y_p, m_p, d_p, h_p = di['chart']
                gans = [h_p[0], d_p[0], m_p[0], y_p[0]]
                jjis = [h_p[1], d_p[1], m_p[1], y_p[1]]
                table = html_views.generate_saju_table_data(gans, jjis, d_p[0], "여성" if bg == "여아" else "남성", engine)
                cnt = {k: 0 for k in _OH_KR}
                for c in gans + jjis:
                    o = engine.get_color(c)
                    if o in cnt: cnt[o] += 1
                guiin = {'甲': '丑, 未', '乙': '子, 申', '丙': '酉, 亥', '丁': '酉, 亥', '戊': '丑, 未', '己': '子, 申', '庚': '丑, 未', '辛': '寅, 午', '壬': '卯, 巳', '癸': '卯, 巳'}.get(d_p[0], '없음')
                n_gong = engine.calculate_gongmang(y_p[0], y_p[1]) or "-"
                i_gong = engine.calculate_gongmang(d_p[0], d_p[1]) or "-"
                dw_parts = [f"{g} {di['baby_daewun'][g]['calc_d']}" for g in ('남아', '여아') if bg in ('미정', g)]
                dt_ = di['delivery_dt']
                _basis = {'제왕절개': '제왕절개 추천 시각 기준', '자연·유도분만': '자연·유도분만 희망 시각 기준'}.get(di.get('delivery_mode', '미정'), '자연분만 추천 시각 기준')
                head = (f"<div style='text-align:center; margin:10px 0 12px 0; line-height:1.6;'>"
                        f"<span style='font-size:17px; font-weight:900; color:#1A237E;'>👶 아기 완성 명식 — {dt_.year}년 {dt_.month}월 {dt_.day}일({di['weekday_kr']}) {_ts(di['best_time'])}</span><br>"
                        f"<span style='font-size:13px; font-weight:bold; color:#555;'>(명리 종합점수 {di['score']}점 · {_basis})</span></div>")
                _dw = '/'.join(f"{g}({di['baby_daewun'][g]['calc_d']},{di['baby_daewun'][g]['dir']})" for g in ('남아', '여아') if bg in ('미정', g))
                bar = ("<div style='border:2px solid #3E2723; margin-top:8px; padding:8px; display:flex; flex-wrap:nowrap; justify-content:space-between; gap:0 6px; white-space:nowrap; "
                       "font-weight:900; font-size:11.5px; border-radius:8px;'>"
                       f"<div>🔢 대운수: {_dw}</div>"
                       f"<div>💥 오행: 木{cnt['목']} 火{cnt['화']} 土{cnt['토']} 金{cnt['금']} 水{cnt['수']}</div>"
                       f"<div>🌟 천을귀인: {guiin.replace(', ', '·')}</div>"
                       f"<div>🎯 공망: [일] {i_gong}</div></div>")
                try:
                    _ys_txt = engine.get_yongshin_analysis(cnt, m_p[1], d_p[0], d_p[1], gans=gans, jjis=jjis)
                    _ys_full = html_views.get_master_bar(0, 0, 0, 0, 0, 0, "", "", "", "", "", yongshin_text=_ys_txt)
                    _ys_i = _ys_full.find("<div style='border:2px solid #3E2723; margin-top:6px")
                    if _ys_i >= 0:
                        bar += _ys_full[_ys_i:]
                except Exception:
                    pass
                note = ""
                day_t = di.get('best_day_time', {})
                any_t = di.get('best_any_time', {})
                if di.get('delivery_mode') == '제왕절개':
                    if any_t and any_t.get('time_str') != di['best_time']['time_str']:
                        note = (f"<div style='margin-top:8px; font-size:13px; font-weight:bold; color:#555; white-space:nowrap;'>🌿 자연·유도분만 희망 시간대: {str(any_t['time_str']).split(' (')[0]} "
                                f"<span style='color:#1A237E;'>{any_t['time_pillar']}</span>. (출생 시각은 미리 정할 수 없어 참고용)</div>")
                elif day_t and day_t.get('time_str') != di['best_time']['time_str']:
                    note = (f"<div style='margin-top:8px; font-size:13px; font-weight:bold; color:#555;'>🏥 제왕절개(수술 가능 시간) 추천 {_ts(day_t)}에는 시주만 "
                            f"<span style='color:#1A237E;'>{day_t['time_pillar']}</span>(으)로 바뀝니다.</div>")
                return f"<div style='break-inside: avoid; page-break-inside: avoid;'>{head}{table}{bar}{note}</div>"

            def _baby_daewun_html(di, bg):
                """순위별 아기 십성운세 흐름 그림 (성별 미정이면 남아·여아 두 장, 정해졌으면 해당 성별만)"""
                if not di or 'baby_daewun' not in di or 'chart' not in di:
                    return ""
                import flow_chart
                y_p, m_p, d_p, h_p = di['chart']
                _gans = [h_p[0], d_p[0], m_p[0], y_p[0]]
                _jjis = [h_p[1], d_p[1], m_p[1], y_p[1]]
                out = ""
                for g, icon in (('남아', '♂️'), ('여아', '♀️')):
                    if bg in ('미정', g):
                        bd = di['baby_daewun'][g]
                        out += flow_chart.build_flow_html(
                            engine, d_p[0], _gans, _jjis, di['delivery_dt'].year, bd['list'], -1,
                            title=f"{icon} {g}일 때의 다섯 기운 운세 흐름 (대운수 {bd['calc_d']}, {bd['dir']})", height=300)
                if out:
                    # 그림은 한 쪽에, 나이대별 풀이 글은 다음 쪽부터 (그림 쪽에 글이 끼어들지 않게)
                    out += "<div style='break-before: page; page-break-before: always;'></div>"
                return out

            def _unwrap_marker(text, name):
                # AI 문장 처리 과정에서 마커가 <p>...</p> 로 감싸져도 표가 깨지지 않도록 벗겨냄
                return re.sub(r"<(p|div)[^>]*>\s*\[\s*\*?\*?\s*" + name + r"\s*\*?\*?\s*\]\s*</\1>", "[" + name + "]", text, flags=re.IGNORECASE)

            for _k in range(1, 6):
                _di = delivery_best_days[_k - 1] if _k <= len(delivery_best_days) else None
                for _name, _builder in ((f"BABY_SAJU_{_k}_HERE", _baby_chart_html), (f"BABY_DAEWUN_{_k}_HERE", _baby_daewun_html)):
                    formatted_ai = _unwrap_marker(formatted_ai, _name)
                    formatted_ai = sub_marker(formatted_ai, _name, _builder(_di, _baby_gender) if _di else "")

            # 각 순위는 새 페이지에서 시작 (표가 페이지 중간에서 잘리는 것을 방지)
            formatted_ai = re.sub(r"(<div class='sub-title'[^>]*><b>\d\)\s*\d순위)", r"<div style='break-before: page; page-break-before: always;'></div>\1", formatted_ai)
            # '(2) 성별에 따른 대운 진단' 은 새 쪽에서 시작 (남아·여아 그림이 한 쪽에 같이 들어가도록)
            formatted_ai = re.sub(r"(<div[^>]*><b>\(2\)\s*성별에 따른 대운 진단)", r"<div style='break-before: page; page-break-before: always;'></div>\1", formatted_ai)
            formatted_ai = formatted_ai + safe_sign_full      

            couple_header = couple_info_h if 'couple_info_h' in locals() else safe_part_1_gh
            _t33 = html_views.get_main_title_html("커플의 사주팔자")
            body_content = f"{_t33}{couple_header}<div style='break-before: page; page-break-before: always;'></div>{formatted_ai}"
            final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        # ----------------------------------------------------------------------
        # [4계열] 연구소 타 감명서 비교 정밀 분석 (5-1, 5-2)
        # ----------------------------------------------------------------------
        elif u_product.startswith("5-1"):
            # 5-1. 사주 비교 분석 (1인용)
            if not user_entered_text:
                warn_html = html_views.get_warning_box("타 감명서 원문 미입력 경고", "비교 분석을 진행할 <b>[외부 타 감명서 원문 텍스트]</b>가 입력되지 않았습니다.") if hasattr(html_views, 'get_warning_box') else "<p>경고: 원문 누락</p>"
                final_render_html = html_views.get_final_report_box(warn_html)
            else:
                external_raw_box = html_views.get_external_raw_text_box(user_entered_text) if hasattr(html_views, 'get_external_raw_text_box') else f"<div>{user_entered_text}</div>"
                _번호글, _총수 = engine.원문_번호붙이기(user_entered_text)
                _정리글, _빠짐 = engine.원문_번호_정리(current_ai, _총수)
                if _kind_5_1 == "1-1":
                    formatted_ai = sub_marker(_정리글, 'DAEWUN_TABLE_HERE', un_html + flow_html)
                    formatted_ai = sub_marker(formatted_ai, 'SEWUN_TABLE_HERE', sewun_table_code)
                else:
                    formatted_ai = sub_marker(_정리글, 'DAEWUN_TABLE_HERE', '')
                    formatted_ai = sub_marker(formatted_ai, 'SEWUN_TABLE_HERE', sewun_table_code + flow_html_th)
                    formatted_ai = sub_marker(formatted_ai, 'WEEKLY_CALENDAR_HERE', '')
                formatted_ai = sub_marker(formatted_ai, 'GOLDEN_TEXT_HERE', '')
                formatted_ai = sub_marker(formatted_ai, 'CHOYEON_SIGN_HERE', '')
                external_raw_box = f"<div style='margin:10px 0; padding:8px 12px; border:1px solid #bbb; border-radius:8px; font-size:13px; color:#555;'>비교한 풀이: {_kind_5_1_label}</div>" + external_raw_box
                # 타 감명서 원문 상자는 "제2부" 바로 앞에 넣고 쪽을 나눈다 (제2부를 못 찾으면 맨 위에 둔다)
                _p2 = formatted_ai.find('제2부')
                if _p2 >= 0:
                    _p2s = max(formatted_ai.rfind('<div', 0, _p2), formatted_ai.rfind('<p', 0, _p2))
                    _p2s = _p2s if _p2s >= 0 else _p2
                    formatted_ai = formatted_ai[:_p2s] + "<div style='break-before: page; page-break-before: always;'></div>" + external_raw_box + formatted_ai[_p2s:]
                    external_raw_box = ""
                if _총수 and _빠짐:
                    import html as _html
                    _빠진줄 = [ln for ln in _번호글.splitlines() if int(ln[2:ln.index("]")]) in _빠짐]
                    formatted_ai = formatted_ai + "<div style='margin:14px 0; padding:10px 14px; border:1px solid #bbb; border-radius:8px; font-size:13px; color:#555;'><b>미대조 원문 문장 (" + str(len(_빠짐)) + "개)</b><br>" + "<br>".join(_html.escape(x) for x in _빠진줄) + "</div>"
                
                body_content = f"""
                {main_title_html}
                {info_h}
                {table_html}
                {master_bar_html}
                {'' if ('대운의 흐름 (대운수' in formatted_ai) else un_html}
                {'' if (_kind_5_1 != "1-1" or not flow_html or flow_html in formatted_ai) else flow_html}
                {intro_block if _kind_5_1 == "1-1" else ''}
                {golden_text_code}
                {external_raw_box}
                {formatted_ai}
                """
                final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        elif u_product.startswith("5-2"):
            # 5-2. 궁합 비교 분석 (2인용)
            if not user_entered_text:
                warn_html = html_views.get_warning_box("타 궁합 감명서 원문 미입력 경고", "비교 분석을 진행할 <b>[외부 타 궁합 감명서 원문 텍스트]</b>가 입력되지 않았습니다.") if hasattr(html_views, 'get_warning_box') else "<p>경고: 궁합 원문 누락</p>"
                final_render_html = html_views.get_final_report_box(warn_html)
            else:
                external_raw_box = html_views.get_external_raw_text_box(user_entered_text) if hasattr(html_views, 'get_external_raw_text_box') else f"<div>{user_entered_text}</div>"
                # 남명·여명 대운표 (아래 그림이 실패하면 이 표가 그대로 나옴)
                _m_dw = un_html if gender == "남성" else (p_un_html if 'p_un_html' in locals() else un_html)
                _f_dw = (p_un_html if 'p_un_html' in locals() else un_html) if gender == "남성" else un_html
                _c_dw = html_views.get_daewun_compare_box(m_name_val, _m_dw, f_name_val, _f_dw) if hasattr(html_views, 'get_daewun_compare_box') else ""
                # 남명·여명 대운표 대신 십성 흐름 그림
                try:
                    _me = dict(ds=ds_hanja, gans=gans, jjis=jjis, by=int(sol_y), dw=daewun_data_list, name=name)
                    _pt = dict(ds=p_ds_hanja, gans=p_gans, jjis=p_jjis, by=int(p_s_year), dw=p_daewun_data_list, name=p_name_val)
                    _m_i, _f_i = (_me, _pt) if gender == "남성" else (_pt, _me)
                    _cf = flow_chart.build_flow_couple_html(engine, _m_i, _f_i, curr_year)
                    if _cf:
                        _c_dw = _cf
                except Exception as _fe7:
                    st.warning(f"⚠️ [궁합 십성의 흐름] 그림표를 만들지 못했습니다: {type(_fe7).__name__}: {_fe7}")
                formatted_ai = sub_marker(current_ai, 'COUPLE_DAEWUN_TABLES_HERE', _c_dw)
                
                couple_header_box = couple_info_h if 'couple_info_h' in locals() else safe_part_1_gh
                body_content = f"{main_title_html}{couple_header_box}{external_raw_box}{formatted_ai}"
                final_render_html = html_views.get_final_report_box(body_content) if hasattr(html_views, 'get_final_report_box') else f"<div class='vip-frame-box'>{body_content}</div>"

        # ==============================================================================
        # 🚀 [최종 패키징 및 화면 렌더링 - 소스코드 노출 원천 차단]
        # ==============================================================================
        if 'final_render_html' not in locals() or final_render_html is None:
            final_render_html = ""

        safe_cover_str = cover_html if 'cover_html' in locals() and cover_html else ""

        # 본문 프레임 규격 적용 (HTML 태그 앞 공백 없이 인라인 결합하여 마크다운 코드블록 오인 방지)
        if "report-page" not in final_render_html:
            content_body = f"<div class='report-page' style='margin-top: 20px;'><div class='vip-inset-frame'>{final_render_html}</div></div>"
        else:
            content_body = final_render_html

        # 🆕 [안전장치] 맺음말이 누락된 경우, A4 규격 액자(report-page)로 감싸서 별도 페이지로 추가
        if closing_part and closing_part not in content_body and not u_product.startswith("3-") and not u_product.startswith("5-"):
            closing_page = html_views.get_final_report_box(closing_part) if hasattr(html_views, 'get_final_report_box') else f"<div class='report-page'><div class='vip-inset-frame'>{closing_part}</div></div>"
            content_body += closing_page

        # 전체 HTML 단순 결합
        combined_report_html = f"{safe_cover_str}\n{content_body}"

        # 1. 잔여 백틱 및 대제목 대괄호 제거
        clean_report_html = combined_report_html.replace('```html', '').replace('```markdown', '').replace('```', '')
        clean_report_html = re.sub(r'<h1([^>]*)>\s*\[\s*(.*?)\s*\]\s*</h1>', r'<h1\1>\2</h1>', clean_report_html)
        clean_report_html = re.sub(r'<h2([^>]*)>\s*\[\s*(.*?)\s*\]\s*</h2>', r'<h2\1>\2</h2>', clean_report_html)
        # AI가 날짜를 쓰다 스스로 고친 흔적("(원문 ○○ 아닌 △△, 수정)…")이 손님 글에 나가지 않게 제거
        clean_report_html = re.sub(r'\(\s*원문[^)]{0,60}수정\s*\)\s*(?:\.{2,3}|…)?\s*', '', clean_report_html)
        # 번호 제목("1. ○○") 앞에 AI가 임의로 붙인 🎯 이모지 제거 (공망 상자의 "🎯 공망"은 그대로 둠)
        clean_report_html = re.sub(r'🎯\s*(?=\d+\.\s)', '', clean_report_html)
        # AI가 풀이 맨 앞에 마음대로 적은 "○○일주, …" 제목줄과 "고민 사연: …" 줄 제거
        clean_report_html = re.sub(r'[^\n<>]{0,8}일주,[^\n<>]{0,60}(?=\s*(?:<[^>]+>\s*)*고민 사연:)', '', clean_report_html)
        clean_report_html = re.sub(r'고민 사연:[^\n<]*', '', clean_report_html)
        clean_report_html = re.sub(r'🎯\s*[^\n<>]{0,12}님의\s*[^\s<>]{1,4}\s*일주,[^\n<>]{0,60}', '', clean_report_html)
        clean_report_html = re.sub(r"위\s*(?:<[^>]{1,80}>|\*{1,3}|&#x27;|&#39;|&quot;|&lsquo;|&rsquo;|[‘’'\"“”「」『』]|\s)*일주\s*심화\s*자료(?:<[^>]{1,80}>|\*{1,3}|&#x27;|&#39;|&quot;|&lsquo;|&rsquo;|[‘’'\"“”」』])*(?:에서|의|를|을|에는|에)?\s*(?:보듯이|보듯|보면)?\s*", '', clean_report_html)
        # AI가 속으로 정한 결정을 손님 글에 적은 문장, 천간·지지 서두 삭제
        clean_report_html = re.sub(r'[^.<>]{0,80}별도의 전환기 단락[^.<>]{0,20}않습니다\.?\s*', '', clean_report_html)
        clean_report_html = re.sub(r'천간끼리의 관계를 보면,?\s*', '', clean_report_html)
        clean_report_html = re.sub(r'(?<![가-힣])지지로는\s*', '', clean_report_html)
        clean_report_html = re.sub(r'(년|월|일|시)?천간\s*기운', lambda m: '기운' if not m.group(1) else m.group(1) + ' 기운', clean_report_html)
        # 일주 형상 글귀: AI가 괄호 속 한자를 빼고 써도 자료(DB) 원문 그대로 되돌림
        try:
            _shape_plain = re.sub(r'\([^)]*\)', '', i_val)
            if _shape_plain != i_val and len(_shape_plain) > 6:
                clean_report_html = clean_report_html.replace(_shape_plain, i_val)
        except Exception:
            pass

        # 12월 새해 모드(1-2): 글 속 '올해'는 '새해'로, 그다음 해 '내년'은 '이듬해'로 바꿈
        if 'new_year_mode' in globals() and new_year_mode:
            _ny_yr = str(curr_year)
            _ny_next = str(curr_year + 1)
            clean_report_html = re.sub(r'내년(?=(?:인|은|의|에는|에도|에)?\s*[\'‘“"]?' + _ny_next + r')', '이듬해', clean_report_html)
            clean_report_html = re.sub(r'(' + _ny_yr + r'년[^<]{0,14}?[\'’]?)인 지금', r'\1인 새해', clean_report_html)
            clean_report_html = re.sub(r'현재\s*' + _ny_yr + r'\s*년운', _ny_yr + '년 운', clean_report_html)
            clean_report_html = re.sub(r'지금\s+(?:들어선\s+)?(?=[\'‘]' + _ny_yr + r'년)', '새해 ', clean_report_html)
            clean_report_html = clean_report_html.replace('올 한 해', '새해 한 해').replace('올 한해', '새해 한 해').replace('올해', '새해')

        # 1-2·1-3·1-4: 풀이 대상이 지금과 다른 달·주·해일 때 글 속 말투를 바로잡음
        if str(u_product).startswith(("1-2", "1-3", "1-4")):
            if str(u_product).startswith("1-3") and _period_sel == "다음 달":
                clean_report_html = clean_report_html.replace('이번 달', '다음 달')
                clean_report_html = clean_report_html.replace('오늘부터', '지금부터')
            if str(u_product).startswith("1-4") and _period_sel == "다음 주(일)":
                clean_report_html = clean_report_html.replace('이번 주', '다음 주')
                clean_report_html = clean_report_html.replace('오늘(그날)', '그날').replace('오늘', '그날')
                clean_report_html = clean_report_html.replace("따라서 그날의 '초연 시공명리와의 인연'", "따라서 오늘의 '초연 시공명리와의 인연'")
            # 풀이 해가 올해와 다르면(예: 12월에 신청한 1월 풀이) '올해'는 그 해의 연도로 씀
            if (not new_year_mode) and selected_target_date.year != _now_kst.year:
                _yy = f"{selected_target_date.year}년"
                def _fix_olhae(m):
                    _pr = m.group(1) or ''
                    if re.fullmatch(r'\(\d{4}년\)', _pr): _pr = ''
                    _pt = m.group(2) or ''
                    return _yy + _pr + {'는': '은', '가': '이', '를': '을', '와': '과', '로': '으로'}.get(_pt, _pt)
                clean_report_html = re.sub(r'올해(\([^)]{1,8}\))?(는|가|를|와|로)?', _fix_olhae, clean_report_html)
            
            clean_report_html = clean_report_html.replace('그 자리에서 바로', '바로')
            # 용어 뜻을 괄호로 되풀이한 것("뜻인 ○○(뜻)")은 한 번만 남김
            clean_report_html = re.sub(r'([가-힣 ,]{6,40}?)인 ([가-힣]{2,8})\(\1\)', r'\2(\1)', clean_report_html)
            clean_report_html = clean_report_html.replace('전통 오행으로 보면', '타고난 기운으로 보면')
            clean_report_html = re.sub(r'(뜻하는|나타내는|상징하는|가리키는) 자리', r'\1 부분', clean_report_html)
            clean_report_html = clean_report_html.replace('부분와', '부분과').replace('부분는', '부분은').replace('부분를', '부분을').replace('부분가', '부분이')
            # 문장 속 날짜·연도·월은 항상 작은따옴표로 강조 (표·그림·제목·생년월일·번호제목은 제외), 요일은 (월) 형태로 통일
            _WD = r'(?:[월화수목금토일]요일|\([월화수목금토일]\))'
            _GAN = r'\([甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]일\)'
            _DAY = r'\d{1,2}월 \d{1,2}일(?: ?' + _WD + r')?(?: ' + _GAN + r')?'
            _DQ_RE = re.compile(
                r"(?P<keep>'[^'\n<>]{1,80}'|\d{4}년 \d{1,2}월 \d{1,2}일)"
                r"|(?P<date>(?<![\d])" + _DAY + r"(?:, \d{1,2}일(?: ?" + _WD + r")?)*)"
                r"|(?P<ym>(?<![\d])20\d\d년(?: \d{1,2}월)?(?![가-힣]*생)(?!\d)(?! ·))"
                r"|(?P<mo>(?<![\d])(?:\d{1,2}~)?\d{1,2}월(?!\d))")
            def _dq_sub(m):
                if m.group('keep'):
                    return m.group(0)
                if re.search(r'\(\d{1,2}\) $', m.string[max(0, m.start() - 6):m.start()]):
                    return m.group(0)
                if m.group('date'):
                    return "<span style='font-weight:600;'>'" + re.sub(r'(?<=[\d일])\s?([월화수목금토일])요일', r'(\1)', m.group('date')) + "'</span>"
                return "<span style='font-weight:600;'>'" + m.group(0) + "'</span>"
            _DQ_PROT = re.compile(r'(<(?:h[1-6]|table|svg|style|script)\b.*?</(?:h[1-6]|table|svg|style|script)>)|>([^<]+)<', re.S)
            _TITLE_RE = re.compile(r'^\s*(?:\d+[.)]\s|\(\d+\)\s|[◆▶▷■◈●•\[]|\d{4}년\s[가-힣 ]{0,15}풀이\s*$)')
            clean_report_html = re.sub(r"<span style='white-space:nowrap;'>(\(?\d{1,2}/\d{1,2}[^<]*)</span>", r"\1", clean_report_html)
            clean_report_html = clean_report_html.replace("넉넉한이 아니", "넉넉한 편이 아니")
            clean_report_html = clean_report_html.replace("잠나 책상", "잠자리나 책상")
            clean_report_html = clean_report_html.replace("거리감을로", "거리감으로")
            clean_report_html = clean_report_html.replace("사주 타고난 사주와", "타고난 사주와")
            clean_report_html = clean_report_html.replace("잠가 한결", "잠자리가 한결")
            clean_report_html = clean_report_html.replace("모임든", "모임이든")
            clean_report_html = clean_report_html.replace(" 배움공망'의", " '배움공망'의")
            clean_report_html = clean_report_html.replace("잠는 최대한", "잠자리는 최대한")
            def _josa_fix(m):
                _c = ord(m.group(1)) - 0xAC00
                _has = (_c % 28) != 0
                _pair = {'은': '은는', '는': '은는', '과': '과와', '와': '과와', '을': '을를', '를': '을를'}[m.group(3)]
                return m.group(1) + m.group(2) + (_pair[0] if _has else _pair[1])
            clean_report_html = re.sub(r"([가-힣])(')(은|는|과|와|을|를)(?![가-힣])", _josa_fix, clean_report_html)
            clean_report_html = re.sub(r"([가-힣])(')(이|가)(?= )", lambda m: m.group(1) + m.group(2) + ('이' if (ord(m.group(1)) - 0xAC00) % 28 else '가'), clean_report_html)
            clean_report_html = re.sub(r"(?<!')배움공망'", "'배움공망'", clean_report_html)
            clean_report_html = clean_report_html.replace("품고 품받는", "품고 받는")
            clean_report_html = _DQ_PROT.sub(
                lambda m: m.group(1) if m.group(1) else ('>' + m.group(2) + '<' if _TITLE_RE.match(m.group(2)) else '>' + _DQ_RE.sub(_dq_sub, m.group(2)) + '<'),
                clean_report_html)
            # 그림 선 색깔 말에 색 입히기: ★은 보라, '회색 선' 같은 말은 그 선의 색
            _COLW = {'초록': '#2E7D32', '빨간': '#C62828', '빨강': '#C62828', '노란': '#B07800', '노랑': '#B07800', '회': '#808080', '검은': '#212121', '검정': '#212121'}
            _COLRE = re.compile(r'(초록|빨간|빨강|노란|노랑|회|검은|검정)(색)?( 선)')
            def _col_sub(m):
                if m.group(1) == '회' and not m.group(2):
                    return m.group(0)
                return "<span style='color:%s;font-weight:700;'>%s</span>" % (_COLW[m.group(1)], m.group(0))
            def _col_text(t):
                t = _COLRE.sub(_col_sub, t)
                return t.replace('★', "<span style='color:#7B1FA2;font-weight:900;'>★</span>")
            clean_report_html = _DQ_PROT.sub(lambda m: m.group(1) if m.group(1) else '>' + _col_text(m.group(2)) + '<', clean_report_html)
            # "~쪽" 정리: 몸(건강) 이야기 외의 '쪽'은 없애고 조사를 맞춤, 하루 앞쪽/뒤쪽은 시각으로 바꿈
            clean_report_html = clean_report_html.replace('하루 앞쪽', '오후 한 시 반 전')
            clean_report_html = re.sub(r'(?:하루 )?뒤쪽은', '그 이후는', clean_report_html)
            def _jjok_sub(m):
                w, j = m.group(1), m.group(2) or ''
                if w in ('어느', '이', '그', '저', '한', '양', '반대', '어디', '다른') or re.search(r'(?:심장|허리|눈|간|소화기|호흡기|피부|신장|귀|건강|몸|무릎|위장|관절|목|어깨|혈액순환)$', w):
                    return m.group(0)
                if w[-1] in '는은ㄴ':
                    return w + ' 방향' + j
                if j in ('이', '가', '은', '는', '을', '를', '과', '와', '으로', '로'):
                    _b = (ord(w[-1]) - 0xAC00) % 28 != 0 if '가' <= w[-1] <= '힣' else False
                    _ra = (ord(w[-1]) - 0xAC00) % 28 == 8 if '가' <= w[-1] <= '힣' else False
                    _pair = {'이': ('이', '가'), '가': ('이', '가'), '은': ('은', '는'), '는': ('은', '는'),
                             '을': ('을', '를'), '를': ('을', '를'), '과': ('과', '와'), '와': ('과', '와'),
                             '으로': ('으로', '로'), '로': ('으로', '로')}[j]
                    if j in ('으로', '로'):
                        return w + (_pair[0] if (_b and not _ra) else _pair[1])
                    return w + (_pair[0] if _b else _pair[1])
                return w + j
            clean_report_html = re.sub(r'([가-힣·]+) 쪽(이|가|은|는|을|를|과|와|으로|로|에서|에는|에|도|만)?(?![가-힣])', _jjok_sub, clean_report_html)

        # 1-1~1-4·2-1~2-5·3-1: 손님 글에서 '자리'라는 낱말을 없앰('쪽'·'있다'로 바꿈, 자리 잡다·일자리 같은 관용구는 그대로)
        if str(u_product).startswith(("1-1", "1-2", "1-3", "1-4", "2-1", "2-2", "2-3", "2-4", "2-5", "3-1")):
            def _jari_clean(text):
                """손님 글에서 '자리'라는 낱말을 없앱니다(자리 잡다·일자리 같은 관용구는 그대로 둠)."""
                _keep = ('자리 잡', '자리를 잡', '자리잡', '일자리', '빈자리', '그 자리에서', '자리가 잡', '자리를 지키', '자리에 앉', '자리를 비', '자리를 다지', '자리를 굳', '자리라', '자리란', '만난 자리', '자리를 맡', '자리는 오르', '자리가 오르', '자리에 오르', '자리에 올', '자리에 서')
                for _k, _w in enumerate(_keep):
                    text = text.replace(_w, '\uE000%d\uE001' % _k)
                for _a, _b in (('자리하고 있', '있'), ('자리해 있', '있'), ('자리한', '있는'), ('자리하는', '있는'), ('자리합니다', '있습니다'),
                               ('자리했', '있었'), ('자리하며', '있으며'), ('자리하고', '있고'), ('자리해', '있어'), ('자리하기', '머물기'), ('자리할', '있을'), ('자리하게', '있게'), ('자리하면', '있으면'), ('자리하여', '있어'), ('자리하지', '있지'), ('자리하니', '있으니'), ('자리하였', '있었'), ('자리함', '있음'), ('자리하다', '있다'), ('자리하도록', '있도록')):
                    text = text.replace(_a, _b)
                text = text.replace('자리를 옮', '몸을 옮')
                for _a, _b in (('자리하던', '있던'), ('자리했던', '있었던'), ('자리 변화', '입지 변화'), ('자리를 다져', '기반을 다져'), ('자리를 만들', '입지를 만들'), ('소통 자리를', '소통 시간을'), ('소통 자리', '소통 시간'), ('모임 자리를', '모임을'), ('모임 자리', '모임'), ('잠자리에 드', '잠에 드'), ('잠자리', '잠')):
                    text = text.replace(_a, _b)
                _pj = {'가': '이', '는': '은', '를': '을', '와': '과', '로': '으로'}
                text = re.sub(r'(와|과)의\s*자리(가|는|를)?(?![가-힣])', lambda m: m.group(1) + '의 인연' + {None: '', '가': '이', '는': '은', '를': '을'}[m.group(2)], text)
                text = re.sub(r'쪽(와|를|가|는|로)', lambda m: '쪽' + _pj[m.group(1)], text)
                text = re.sub(r'쪽\s*쪽', '쪽', text)
                text = re.sub(r'쪽(예요|이에요)', '쪽이에요', text)
                text = re.sub(r'쪽(?:이)?였', '쪽이었', text)
                text = re.sub(r'쪽(나|라고|라는)(?![가-힣])', lambda m: '쪽이' + m.group(1), text)
                for _k, _w in enumerate(_keep):
                    text = text.replace('\uE000%d\uE001' % _k, _w)
                return text
            clean_report_html = _jari_clean(clean_report_html)
            clean_report_html = re.sub(r'([木金])\)예요', r'\1)이에요', clean_report_html)
            clean_report_html = re.sub(r'([火土水])\)이에요', r'\1)예요', clean_report_html)

        # 손님 글에 '원국'이 노출되지 않게 '타고난 사주'로 바꿈 (4-x 타 감명서 비교 상품은 제외)
        if not str(u_product).startswith("5-"):
            clean_report_html = re.sub(r'(?<!사주)원국', '타고난 사주', clean_report_html)
            clean_report_html = re.sub(r'타고난 사주(과|은|을|으로)', lambda m: '타고난 사주' + {'과': '와', '은': '는', '을': '를', '으로': '로'}[m.group(1)], clean_report_html)
            clean_report_html = re.sub(r'타고난 사주이(?![가-힣])', '타고난 사주가', clean_report_html)
            clean_report_html = re.sub(r'(타고난 )\1+', r'\1', clean_report_html)
            clean_report_html = re.sub(r'(?<![가-힣])일간(?!지)', '나 자신', clean_report_html)
            clean_report_html = re.sub(r'나 자신\s*본인', '나 자신', clean_report_html)
            clean_report_html = re.sub(r'동료과', '동료와', clean_report_html)
            clean_report_html = re.sub(r'배우자\s?궁', '배우자와의 인연', clean_report_html)
            clean_report_html = re.sub(r'자녀\s?궁', '자녀와의 인연', clean_report_html)
            if str(u_marital) != "기혼":
                clean_report_html = re.sub(r'(?<![가-힣])(?:장모|처가|시댁|시부모)(?:님|댁)?(?:\s*쪽)?', '배우자 쪽 가족', clean_report_html)
                clean_report_html = re.sub(r'배우자 쪽 가족(가|는|를|와|로)(?![가-힣])', lambda m: '배우자 쪽 가족' + {'가': '이', '는': '은', '를': '을', '와': '과', '로': '으로'}[m.group(1)], clean_report_html)
            clean_report_html = re.sub(r'재물 창고', '재물 곳간', clean_report_html)
            for _a, _b in (('가', '이'), ('는', '은'), ('를', '을'), ('와', '과'), ('로', '으로')):
                clean_report_html = re.sub(r'(?:창고|금고)' + _a, '곳간' + _b, clean_report_html)
            clean_report_html = re.sub(r'(?:창고|금고)', '곳간', clean_report_html)
            clean_report_html = re.sub(r'(?:비견|겁재|식신|상관|편재|정재|편관|정관|편인|정인)(?:의 기운)?\s*,\s*즉\s*', '', clean_report_html)
            clean_report_html = re.sub(r'다행히\s*,?\s*', '', clean_report_html)
            clean_report_html = re.sub(r'겹치는\s*복음의', '겹치는', clean_report_html)
            clean_report_html = re.sub(r'복음', '같은 글자 겹침', clean_report_html)
            clean_report_html = re.sub(r'(\d{4}년)\s*하반기(?:\s*무렵)?', r'\1 8월 이후', clean_report_html)
            clean_report_html = re.sub(r'(?<![가-힣])상반기', '전반기', clean_report_html)
            clean_report_html = re.sub(r'(?<![가-힣])하반기', '후반기', clean_report_html)
            clean_report_html = re.sub(r'사실문(?:을|에서|에)?\s*(?:살펴보니|보니|확인해 보니)', '계산해 보니', clean_report_html)
            clean_report_html = re.sub(r'사실문(?:을|에서|에)?\s*(?:살펴보면|보면|확인해 보면)', '계산해 보면', clean_report_html)
            clean_report_html = clean_report_html.replace('사실문', '내용')
            clean_report_html = re.sub(r'(?<![가-힣])상반기', '전반기', clean_report_html)
            clean_report_html = re.sub(r'(?<![가-힣])하반기', '후반기', clean_report_html)
            clean_report_html = re.sub(r'(\d{4}년)\s*상반기(?:\s*무렵)?', r'\1 2월~8월 사이', clean_report_html)
            clean_report_html = re.sub(r'신약한', '약한', clean_report_html)
            clean_report_html = re.sub(r'신강한', '강한', clean_report_html)
            clean_report_html = re.sub(r'\s*이후(?:의)?\s*(?:내용|모든 조언|설명)(?:도|은)\s*이\s*(?:방향|결론)을\s*축으로\s*(?:이어\s*가겠습니다|삼겠습니다)\.?', '', clean_report_html)
            clean_report_html = re.sub(r'조열한', '뜨겁고 마른', clean_report_html)
            clean_report_html = re.sub(r'\s*\(공망\)', '', clean_report_html)
            clean_report_html = re.sub(r'시공간\s*흐름', '흐름', clean_report_html)
            clean_report_html = re.sub(r'용신으로 볼 때\s*', '', clean_report_html)
            clean_report_html = re.sub(r'쌓아 둔 기운의 곳간', '쌓아 둔 기운의 곳간', clean_report_html)
            clean_report_html = re.sub(r"'?나 자신'?\s*자신", '나 자신', clean_report_html)
            clean_report_html = re.sub(r"'시간'의 기운", '말년기의 기운', clean_report_html)
            clean_report_html = re.sub(r"((?:월운|일운|세운)|'[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥](?:월|일|년)')의 천간 기운", r'\1의 기운', clean_report_html)
            clean_report_html = re.sub(r'천간(?:으로|에서|에)\s*', '겉으로 ', clean_report_html)
            clean_report_html = re.sub(r'오늘\s*일진', '오늘의 기운', clean_report_html)
            clean_report_html = re.sub(r'(?<![가-힣])일진의\s*', '그날의 ', clean_report_html)
            clean_report_html = re.sub(r'(?<![가-힣])일진\s*기운', '그날의 기운', clean_report_html)
            clean_report_html = re.sub(r'(?<![가-힣])일진', '그날의 기운', clean_report_html)
            clean_report_html = re.sub(r'천간의\s*', '겉으로 드러난 ', clean_report_html)
            clean_report_html = re.sub(r'천간(은|는|이|가)(?![가-힣])', r'하늘 기운\1', clean_report_html)
            clean_report_html = re.sub(r'천간(?=\s*[\'‘"“]?[甲乙丙丁戊己庚辛壬癸])', '하늘 기운', clean_report_html)
            clean_report_html = re.sub(r'지지(?=\s*[\'‘"“]?[子丑寅卯辰巳午未申酉戌亥])', '땅의 기운', clean_report_html)
            clean_report_html = re.sub(r'사실관계(?:를|는)?\s*보면,?\s*', '', clean_report_html)
            clean_report_html = re.sub(r'사실관계', '내용', clean_report_html)
            clean_report_html = re.sub(r'지지 기운', '땅의 기운', clean_report_html)
            clean_report_html = re.sub(r'크게 번지지는 않는', '크게 퍼지지는 않는', clean_report_html)
            clean_report_html = re.sub(r'번지지는', '퍼지지는', clean_report_html)
            clean_report_html = re.sub(r'천간(?=\([甲乙丙丁戊己庚辛壬癸]\))', '하늘 기운', clean_report_html)
            clean_report_html = re.sub(r'\s*\(\s*(?:천지동|쌍)?복음\s*\)', '', clean_report_html)
            clean_report_html = re.sub(r'쌍복음', '같은 글자가 겹치는 것', clean_report_html)
            _SI_MAP = {'子': '밤 11시 30분~새벽 1시 30분', '丑': '새벽 1시 30분~3시 30분', '寅': '새벽 3시 30분~5시 30분', '卯': '오전 5시 30분~7시 30분', '辰': '오전 7시 30분~9시 30분', '巳': '오전 9시 30분~11시 30분', '午': '오전 11시 30분~오후 1시 30분', '未': '오후 1시 30분~3시 30분', '申': '오후 3시 30분~5시 30분', '酉': '오후 5시 30분~7시 30분', '戌': '오후 7시 30분~9시 30분', '亥': '오후 9시 30분~11시 30분'}
            clean_report_html = re.sub(r'(?<![甲乙丙丁戊己庚辛壬癸])([子丑寅卯辰巳午未申酉戌亥])시\([^)]*시[^)]*\)', lambda m: _SI_MAP[m.group(1)], clean_report_html)
            clean_report_html = re.sub(r'(?<![가-힣甲乙丙丁戊己庚辛壬癸])([子丑寅卯辰巳午未申酉戌亥])시(?![가-힣]*지)', lambda m: _SI_MAP[m.group(1)], clean_report_html)
            clean_report_html = re.sub(r"'재물 감당력'", '재물을 지키는 힘', clean_report_html)
            clean_report_html = re.sub(r'(관성|재성|식상|비겁|인성)\(([^)]{1,12})\)', r'\2', clean_report_html)
            clean_report_html = re.sub(r"'?(관성|재성|식상|비겁|인성)'?", lambda m: {'관성': '책임', '재성': '재물', '식상': '표현', '비겁': '동료', '인성': '배움'}[m.group(1)], clean_report_html)
            clean_report_html = re.sub(r'((?:오늘|이번 주|이번 달|이 달)의 기운)의 천간(?: 글자)?(가|이|은|는)', r'\1\2', clean_report_html)
            clean_report_html = re.sub(r'(자신|본인|나)의 천간', r'\1의 기운', clean_report_html)
            # 대운·세운 이름 앞의 불필요한 한글 천간 읽기 제거: '을乙卯대운' → '乙卯대운'
            clean_report_html = re.sub(r"(?<![가-힣])[갑을병정무기경신임계]([甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥](?:대운|세운|년|월|일주|일))", r"\1", clean_report_html)
            # 손님 글에 새어 나온 '자형' 용어를 쉬운 말로 교체 (교육자형 같은 단어는 건드리지 않음)
            # 표(<table>) 바깥의 글에서만 용어·표현을 교정 (표 안의 신살 이름은 그대로 둠)
            _parts = re.split(r"(<table.*?</table>)", clean_report_html, flags=re.S)
            for _i in range(0, len(_parts), 2):
                _t = _parts[_i]
                _t = re.sub(r"(?<![가-힣])자형의 기운", "스스로를 몰아세우는 기운", _t)
                _t = re.sub(r"(?<![가-힣])자형", "같은 글자가 겹친 흐름", _t)
                _t = re.sub(r"(?:배우자에 대한 마음이 깊어\s*)?집착과 의심으로 번지기 쉬운\s*의처의부(?:살)?(?:의|라는)?\s*기운", "배우자를 아끼는 마음이 깊어 그 마음을 확인하고 표현하는 연습이 필요한 기운", _t)
                _t = re.sub(r"의처의부(?:살)?(?:의|라는|이라는)?\s*기운", "마음을 확인하고 표현하는 연습이 필요한 기운", _t)
                _t = re.sub(r"의처의부(?:살)?(가|는|를|와)?", lambda m: "마음을 확인하고 표현하는 연습이 필요한 부분" + {"가": "이", "는": "은", "를": "을", "와": "과"}.get(m.group(1) or "", m.group(1) or ""), _t)
                _t = re.sub(r"((?:오늘|그날|이번 주|이번 달)의) 기운의 (하늘 기운|땅의 기운)", r"\1 \2", _t)
                _t = re.sub(r"(?<=['’\"“‘;])간여지동\s*[,，]\s*[^'’\"”<>&]{0,60}?(?=['’\"”]|&#x27;|&#39;|&quot;|&rdquo;|&rsquo;)", "간여지동", _t)
                _t = re.sub(r"간여지동(?:의 기운)?(['’\"]?)(이라는|이라고|과|이|은|을|으로)?", lambda m: "태어난 날의 위아래 글자가 같은 기운인 구조" + m.group(1) + {"이라는": "라는", "이라고": "라고", "과": "와", "이": "가", "은": "는", "을": "를", "으로": "로"}.get(m.group(2) or "", ""), _t)
                _t = re.sub(r"(같은 기운인 구조)(['’\"”]|&#x27;|&#39;|&quot;|&rdquo;|&rsquo;)?(이라는|이라고|과|이|은|을|으로)(?![가-힣])", lambda m: m.group(1) + (m.group(2) or "") + {"이라는": "라는", "이라고": "라고", "과": "와", "이": "가", "은": "는", "을": "를", "으로": "로"}[m.group(3)], _t)
                _t = re.sub(r"\s*이후의 모든 (?:풀이|조언)(?:도|는)[^.。]*?(?:이어 가겠습니다|삼겠습니다)\.", "", _t)
                _t = re.sub(r"[가-힣]+님(?:에게는|은)\s*천간 세 글자가 묶여[^.]*?눈에 띄지 않습니다\.\s*대신\s*", "", _t)
                _t = _t.replace("천간 세 글자", "세 글자").replace("겉으로 는 ", "겉으로는 ")
                _parts[_i] = _t
            clean_report_html = "".join(_parts)
            def _josa_pick(_w, _j):
                _f = (ord(_w) - 0xAC00) % 28
                if _j in ('으로', '로'):
                    return '으로' if (_f != 0 and _f != 8) else '로'
                _p = {'은': '은는', '는': '은는', '과': '과와', '와': '과와', '을': '을를', '를': '을를', '이': '이가', '가': '이가'}[_j]
                return _p[0] if _f != 0 else _p[1]
            clean_report_html = re.sub(r"([가-힣])(['’])((?:</span>)?)(은|는|과|와|을|를|이|가|으로|로)(?![가-힣])", lambda m: m.group(1) + m.group(2) + m.group(3) + _josa_pick(m.group(1), m.group(4)), clean_report_html)
            clean_report_html = re.sub(r"([가-힣])으로", lambda m: m.group(1) + ('로' if (ord(m.group(1)) - 0xAC00) % 28 == 8 else '으로'), clean_report_html)
            clean_report_html = re.sub(r"(?<![가-힣])자형(?![가-힣]*(?:활동|[을를은는이가도]?\s*(?:있|없)))(?![^<>]*</t[dh]>)", "같은 글자가 겹친 흐름", clean_report_html)
            _NUM_PROT = re.compile(r'(<(?:table|svg|style|script)\b.*?</(?:table|svg|style|script)>)|>([^<]+)<', re.S)
            clean_report_html = _NUM_PROT.sub(lambda m: m.group(0) if m.group(1) else ">" + re.sub(r"\(?\d{1,2}/\d{1,2}(?:~\d{1,2}/\d{1,2})?\)?|\d[\d,]*(?:\.\d+)?(?:퍼센트|%|세|년|월|일|원|번째|번|가지|개|시|분)", lambda d: "<span style='white-space:nowrap; font-family:inherit !important;'>" + d.group(0) + "</span>", m.group(2)) + "<", clean_report_html)

        # 2. 🛡️ 마크다운 코드블록/문단 오인 방지용 정밀 트림
        #    (a) 각 줄 시작 부분의 4칸 이상 공백/탭 제거 (들여쓰기 → 코드블록 오인 차단)
        #    (b) 빈 줄(공백만 있는 줄 포함) 완전 제거
        #        -> HTML 블록 중간의 빈 줄이 있으면 CommonMark 파서가 그 지점에서
        #           HTML 블록을 종료시키고, 그 뒤에 오는 <div> 등을 다시 '일반 문단'으로
        #           재해석하면서 인라인 style(!important 포함)이 무시되는 문제가 있었음.
        #           (표지 하단 발행일자/연구소명이 16px 일반 문단체로 나오던 근본 원인)
        clean_lines = [re.sub(r'^[ \t]+(?=<)', '', line) for line in clean_report_html.split('\n') if line.strip() != '']
        final_clean_html = "\n".join(clean_lines)
        if PAGE_FIT_ON and client is not None:
            with st.spinner("📄 쪽 모양을 맞추는 중입니다... (여백에 맞춰 풀이 길이를 다듬는 중)"):
                final_clean_html = fit_report_html(final_clean_html, client, CLAUDE_MODEL_NAME)
            try:
                import page_fit as _pf_chk
                if is_admin_mode:
                    st.caption("📄 쪽맞춤 기록: " + " / ".join(_pf_chk.LAST_LOG[-3:]))
            except Exception as _e:
                st.caption(f"📄 쪽맞춤 기록 읽기 실패: {_e}")
        _qc_list = _qc_scan(final_clean_html, u_product)
        if is_admin_mode:
            _qc_gid = st.session_state.get('admin_proc_id', '')
            st.session_state.setdefault(f"qc_{_qc_gid}", {})[str(u_product)[:40]] = _qc_list
        elif _qc_list and QC_SHOW:
            with st.expander(f"🔎 자동 점검: 확인할 곳 {len(_qc_list)}건", expanded=True):
                for _w in _qc_list:
                    st.write("• " + _w)
        if _qc_list:
            print(f"[자동점검] {u_product}: {len(_qc_list)}건 / " + " | ".join(_qc_list[:5]))

        # ----------------------------------------------------------------------
        # 🤖 [스텔스 생산 파이프라인 연계 및 정식 렌더링]
        # ----------------------------------------------------------------------
        if is_admin_mode:
            gid = st.session_state.get('admin_proc_id', '')
            _pkg_queue = st.session_state.get('admin_pkg_queue', [])

            if _pkg_queue:
                # 🆕 패키지 자동화: 지금 만든 결과를 쌓아두고, 대기열의 다음 상품으로 자동 진행
                if 'vip_stack_html' not in st.session_state:
                    st.session_state['vip_stack_html'] = []
                st.session_state['vip_stack_html'].append(final_clean_html)

                next_product = _pkg_queue[0]
                st.session_state['order_period'] = next((t for t in ("올해", "새해", "이번 달", "다음 달", "이번 주(일)", "다음 주(일)") if t in next_product), "")
                st.session_state['admin_pkg_queue'] = _pkg_queue[1:]
                if "1-" in next_product: st.session_state['main_category'], st.session_state['sub_category_1'] = "1. 사주팔자와 운세 풀이 (개인)", next_product
                elif "2-" in next_product: st.session_state['main_category'], st.session_state['sub_category_2'] = "2. 테마별 특성화 풀이", next_product
                elif "3-" in next_product: st.session_state['main_category'], st.session_state['sub_category_3'] = "3. 결혼·재혼운 (궁합) 풀이", next_product

                st.session_state['app_running'] = True
                st.rerun()
            else:
                # 대기열이 비었으면(마지막 상품까지 다 끝났으면) 지금까지 쌓인 걸 합쳐서 완결
                if st.session_state.get('vip_stack_html'):
                    combined = "<div style='page-break-before: always;'></div>".join(st.session_state['vip_stack_html'] + [final_clean_html])
                    st.session_state.pop('vip_stack_html', None)
                else:
                    combined = final_clean_html
                combined = html_views.insert_promo_into_last_frame(combined, 5500)

                st.session_state[f'html_{gid}'] = combined
                st.session_state['saved_report_html'] = combined
                if 'admin_orders' in st.session_state and gid in st.session_state['admin_orders']:
                    st.session_state['admin_orders'][gid]['html'] = combined
                    st.session_state['admin_orders'][gid]['is_generated'] = True
                    st.session_state['admin_orders'][gid]['status'] = '제작완료'
                st.session_state['app_running'] = False
                st.session_state['admin_proc_id'] = None
                st.rerun()
        else:
            if is_vip_package:
                if 'vip_stack_html' not in st.session_state or st.session_state.get('vip_stack_who') != st.session_state.get('_who_sig'):
                    st.session_state['vip_stack_html'] = []
                st.session_state['vip_stack_who'] = st.session_state.get('_who_sig')
                st.session_state['vip_stack_html'].append(final_clean_html)
                combined_vip_html = "<div style='page-break-before: always;'></div>".join(st.session_state['vip_stack_html'])
                st.session_state['saved_report_html'] = combined_vip_html
                st.markdown(combined_vip_html, unsafe_allow_html=True)
            else:
                st.session_state['saved_report_html'] = final_clean_html
                st.markdown(final_clean_html, unsafe_allow_html=True)

elif st.session_state.get('saved_report_html') and not is_admin_mode:
    st.markdown(st.session_state['saved_report_html'], unsafe_allow_html=True)
