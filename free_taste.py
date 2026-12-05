# ==============================================================================
# 🔍 내 사주팔자 살펴보기 (무료 맛보기) - 1단계: 입력 + 사주 네 기둥 표
#   주소: (앱주소)/?mode=free   ← 카톡 환영 메시지에만 넣어 두는 주소
#   - 입력한 생년월일은 저장하지 않습니다 (화면에 보여 주기만 함)
#   - 계산은 유료 풀이와 똑같이 engine.py 를 그대로 사용합니다
#   - 화면: 사주원국 표 + 마스터바(용신 바 포함) + 황금 텍스트 (유료 풀이 첫머리와 같은 부품)
# ==============================================================================
import re
import os
import json
import datetime as dt_mod
import pytz
import streamlit as st
from korean_lunar_calendar import KoreanLunarCalendar
import engine
import html_views

TIME_OPTIONS = [
    "시간 모름", "00:30 ~ 01:29 (朝子)시", "01:30 ~ 03:29 (丑)시", "03:30 ~ 05:29 (寅)시", "05:30 ~ 07:29 (卯)시",
    "07:30 ~ 09:29 (辰)시", "09:30 ~ 11:29 (巳)시", "11:30 ~ 13:29 (午)시", "13:30 ~ 15:29 (未)시",
    "15:30 ~ 17:29 (申)시", "17:30 ~ 19:29 (酉)시", "19:30 ~ 21:29 (戌)시", "21:30 ~ 23:29 (亥)시", "23:30 ~ 00:29 (夜子)시"
]

GAN_KR = dict(zip("甲乙丙丁戊己庚辛壬癸", "갑을병정무기경신임계"))
JI_KR = dict(zip("子丑寅卯辰巳午未申酉戌亥", "자축인묘진사오미신유술해"))


def _extract_time(time_str):
    if "모름" in time_str:
        return 0, 0
    m = re.search(r'(\d{2}):(\d{2})', time_str)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _to_hanja_gan(c):
    return engine.K2H_GAN.get(c, c)


def _to_hanja_ji(c):
    return engine.K2H_JI.get(c, c)


def calc_pillars(b_year, b_month, b_day, is_lunar, is_leap, time_str):
    """사주 네 기둥을 계산합니다. 실패하면 None.
    돌려주는 값: (gans, jjis)  ← 둘 다 [시, 일, 월, 년] 순서"""
    h, mi = _extract_time(time_str)
    g_res = engine.get_ganji_from_date(b_year, b_month, b_day, is_lunar, is_leap)
    if not g_res or "?" in g_res[:3]:
        return None
    y_p, m_p, d_p = g_res[0], g_res[1], g_res[2]

    # 음력이면 양력으로 바꾼 뒤 절기(월주) 계산
    s_year, s_month, s_day = b_year, b_month, b_day
    if is_lunar:
        s_year, s_month, s_day = engine.lunar_to_solar(b_year, b_month, b_day, is_leap)
    try:
        t_res = engine.get_true_year_month_pillar(s_year, s_month, s_day, h, mi)
        if t_res and len(t_res) >= 2:
            y_p, m_p = t_res[0], t_res[1]
    except Exception:
        pass

    ys, yb = _to_hanja_gan(y_p[0]), _to_hanja_ji(y_p[1])
    ms, mb = _to_hanja_gan(m_p[0]), _to_hanja_ji(m_p[1])
    ds, db = _to_hanja_gan(d_p[0]), _to_hanja_ji(d_p[1])

    # 시주: 일간과 태어난 시(지지)로 계산 (본 앱과 같은 방식)
    if "모름" in time_str:
        hs, hb = "-", "-"
    else:
        mt = re.search(r'\((.*?)\)', time_str)
        raw_ji = mt.group(1).replace('朝', '').replace('夜', '') if mt else "子"
        hb = _to_hanja_ji(raw_ji)
        gan_arr = list(engine.GAN)
        ji_arr = list(engine.JI)
        if ds in gan_arr and hb in ji_arr:
            hs = gan_arr[((gan_arr.index(ds) % 5) * 2 + ji_arr.index(hb)) % 10]
        else:
            hs, hb = "-", "-"

    return [hs, ds, ms, ys], [hb, db, mb, yb]


_DB_CACHE = {}


def _load_db():
    """choyeon_db.json (60월령·60일주 풀이 자료)을 읽어 둡니다."""
    if _DB_CACHE:
        return _DB_CACHE
    try:
        with open('choyeon_db.json', 'r', encoding='utf-8') as f:
            txt = f.read()
        try:
            data = json.loads(txt)
        except json.JSONDecodeError:
            dec, pos, data = json.JSONDecoder(), 0, {}
            while True:
                while pos < len(txt) and txt[pos].isspace():
                    pos += 1
                if pos >= len(txt):
                    break
                obj, pos = dec.raw_decode(txt, pos)
                if isinstance(obj, dict):
                    data.update(obj)
        _DB_CACHE.update(data)
    except Exception:
        pass
    return _DB_CACHE


def build_free_report(name, gender, marital, b_year, b_month, b_day, is_lunar, is_leap, time_str):
    """사주원국 표 + 마스터바(용신 바) + 황금 텍스트를 한 덩어리 HTML로 만듭니다. 실패하면 None."""
    res = calc_pillars(b_year, b_month, b_day, is_lunar, is_leap, time_str)
    if res is None:
        return None
    gans, jjis = res
    hs, ds, ms, ys = gans
    hb, db, mb, yb = jjis

    # 양력/음력 날짜 글자
    klc = KoreanLunarCalendar()
    if is_lunar:
        klc.setLunarDate(b_year, b_month, b_day, is_leap)
        sol_y, sol_m, sol_d = klc.solarYear, klc.solarMonth, klc.solarDay
        lun_y, lun_m, lun_d, leap_str = b_year, b_month, b_day, ("윤달" if is_leap else "평달")
    else:
        klc.setSolarDate(b_year, b_month, b_day)
        sol_y, sol_m, sol_d = b_year, b_month, b_day
        lun_y, lun_m, lun_d = klc.lunarYear, klc.lunarMonth, klc.lunarDay
        leap_str = "윤달" if klc.isIntercalation else "평달"
    sol_str = f"{sol_y}년 {sol_m:02d}월 {sol_d:02d}일"
    lun_str = f"{lun_y}년 {lun_m:02d}월 {lun_d:02d}일 ({leap_str})"
    time_disp = time_str if "모름" not in time_str else "시간 미상"

    now = dt_mod.datetime.now(pytz.timezone('Asia/Seoul'))
    age = now.year - sol_y + 1
    target_year = now.year + 1 if now.month == 12 else now.year   # 12월에는 새해 기준 삼재

    # 오행 개수
    counts = {'목': 0, '화': 0, '토': 0, '금': 0, '수': 0}
    for c in gans + jjis:
        oh = engine.get_color(c)
        if oh in counts:
            counts[oh] += 1

    # 용신 (유료 풀이와 같은 계산)
    yong_str = engine.get_yongshin_analysis(counts, mb, ds, db, gans=[hs, ds, ms, ys], jjis=[hb, db, mb, yb])

    # 천을귀인 · 공망 · 삼재 · 대운수
    guiin_map = {'甲': '丑, 未', '乙': '子, 申', '丙': '酉, 亥', '丁': '酉, 亥', '戊': '丑, 未',
                 '己': '子, 申', '庚': '丑, 未', '辛': '寅, 午', '壬': '卯, 巳', '癸': '卯, 巳'}
    guiin_str = guiin_map.get(ds, '없음')
    n_gong = engine.calculate_gongmang(ys, yb) or "-"
    i_gong = engine.calculate_gongmang(ds, db) or "-"
    cur_ji = engine.JI[(target_year - 1984) % 60 % 12]
    cur_samjae = engine.get_samjae(yb, cur_ji)
    samjae_color = "#C62828" if cur_samjae != "해당 없음" else "#555"

    base_dt = dt_mod.datetime(sol_y, sol_m, sol_d, 12, 0)
    utc_dt = base_dt - dt_mod.timedelta(hours=9) + dt_mod.timedelta(minutes=engine.get_total_time_adjustment(base_dt))
    ys_idx = engine.GAN.index(ys) if ys in engine.GAN else 0
    order_dir = 1 if (ys_idx % 2 == 0) == (gender == '남성') else -1
    calc_d = engine.get_daeun_su_accurate(utc_dt, order_dir)

    # 황금 텍스트용 자료
    db_json = _load_db()
    w_key, i_key = f"{ms}{mb}".strip(), f"{ds}{db}".strip()
    w_val = db_json.get("wolryeong", {}).get(w_key, f"[{w_key}] 시공간 데이터 없음")
    i_val = db_json.get("ilju", {}).get(i_key, f"[{i_key}] 성품 데이터 없음")
    struct = db_json.get("ilju_structure", {}).get(i_key, ["구조 미상", "유형 미상", "성향 미상"])
    gyuk, _ = engine.get_gyukgook_detailed(ds, ys, ms, hs, mb, jjis=[hb, db, mb, yb], gans=[hs, ds, ms, ys])

    who = name if name else "고객"
    icon = "♂️" if gender == "남성" else "♀️"
    info_h = html_views.get_info_header(icon, who, gender, marital, age, sol_str, lun_str, time_disp)
    table_html = html_views.generate_saju_table_data(gans, jjis, ds, gender, engine)
    master = html_views.get_master_bar(calc_d, counts['목'], counts['화'], counts['토'], counts['금'], counts['수'],
                                       guiin_str, n_gong, i_gong, samjae_color, cur_samjae, yongshin_text=yong_str)
    golden = html_views.get_golden_text(who, w_val, i_val, struct[0], struct[1], struct[2], mb=mb, gyuk_name=gyuk)

    # 휴대폰에서는 표가 넓어서 옆으로 밀어 볼 수 있게 감쌉니다
    inner = f"{info_h}{table_html}{master}<div style='height:10px;'></div>{golden}"
    page = ("<div style='overflow-x:auto; -webkit-overflow-scrolling:touch;'>"
            "<div style='min-width:640px;'>" + html_views.get_final_report_box(inner) + "</div></div>")
    # 줄 앞 빈칸·빈 줄이 있으면 화면이 HTML을 '코드'로 오해해 그대로 보여 주므로, 한 줄로 붙입니다
    page = "".join(line.strip() for line in page.splitlines())
    return page, target_year

def render_free_taste():
    # 화면 꾸밈(전체 CSS) + 폭 좁게(휴대폰 보기 좋게)
    st.markdown(html_views.get_global_css(), unsafe_allow_html=True)
    st.markdown("<style>.block-container{max-width:720px !important; margin:auto;}</style>", unsafe_allow_html=True)

    st.markdown("### 🔍 내 사주팔자 무료보기")
    st.caption("생년월일시만 넣으면,  \n내 사주의 **네 기둥**을 바로 보여드려요.(무료)")

    gender = st.radio("성별", ["여성", "남성"], horizontal=True, key="free_gender")

    with st.form("free_taste_form"):
        name = st.text_input("이름 또는 별명 (선택)", max_chars=10, placeholder="비워 두셔도 돼요", key="free_name")
        c_m, c_c = st.columns(2)
        with c_m:
            marital = st.selectbox("결혼유무", ["미혼", "기혼", "돌싱"], key="free_marital")
        with c_c:
            u_cal = st.selectbox("양/음력", ["양력", "음력 평달", "음력 윤달"], key="free_cal")
        c_y, c_mo, c_d = st.columns(3)
        with c_y:
            b_year = st.text_input("생년(YYYY)", max_chars=4, placeholder=("1995" if gender == "남성" else "2000"), key="free_y")
        with c_mo:
            b_month = st.text_input("월(MM)", max_chars=2, placeholder="06", key="free_mo")
        with c_d:
            b_day = st.text_input("일(DD)", max_chars=2, placeholder="15", key="free_d")
        b_time = st.selectbox("태어난 시간", TIME_OPTIONS, key="free_time")
        go = st.form_submit_button("🔍 내 사주 보기", use_container_width=True)

    if go:
        yy, mm, dd = b_year.strip(), b_month.strip(), b_day.strip()
        ok = (yy.isdigit() and len(yy) == 4 and 1900 <= int(yy) <= 2100
              and mm.isdigit() and 1 <= int(mm) <= 12 and dd.isdigit() and 1 <= int(dd) <= 31)
        if not ok:
            st.session_state.pop("free_result", None)
            st.error("🚨 생년월일을 숫자로 입력해 주세요. (예: 2000 / 06 / 15)")
        else:
            is_lunar, is_leap = ("음력" in u_cal), ("윤달" in u_cal)
            out = None
            try:
                out = build_free_report(name.strip(), gender, marital, int(yy), int(mm), int(dd),
                                        is_lunar, is_leap, b_time)
            except Exception:
                out = None
            if out is None:
                st.session_state.pop("free_result", None)
                st.error("🚨 없는 날짜예요. 날짜(특히 음력 윤달 여부)를 다시 확인해 주세요.")
            else:
                st.session_state["free_result"] = {"html": out[0], "year": out[1], "no_time": "모름" in b_time}

    r = st.session_state.get("free_result")
    if r:
        st.markdown("### 🌿 내 사주팔자")
        st.markdown(r["html"], unsafe_allow_html=True)
        st.caption(f"※ 삼재는 {r['year']}년 기준이에요. 휴대폰에서는 표를 옆으로 밀어서 보세요.")
        if r["no_time"]:
            st.caption("※ 태어난 시간을 모르시면 시주(맨 왼쪽 기둥)는 비워서 보여 드려요.")

        st.caption("🔜 음양·오행·십성 풀이 버튼은 곧 열려요.")

        try:
            import pipeline_manager as _pm
            _add_url = _pm.KAKAO_CHANNEL_ADD_URL
            _order_url = f"{_pm.BASE_URL}/?mode=order&product=1-2"
        except Exception:
            _add_url, _order_url = "", ""
        st.markdown("---")
        st.markdown("계산으로 보는 **기본 풀이**예요. 박사가 직접 검수한 **풀이글·대운과 세운의 흐름·삶의 조언**은 유료 상품으로 정성껏 보내 드려요 💕")
        if _order_url:
            st.markdown(f"👉 [새해 운세 신청하러 가기]({_order_url})")
        if _add_url:
            st.markdown(f"💬 [카카오톡 채널 추가하기]({_add_url})")

    st.caption("※ 입력하신 생년월일은 저장하지 않아요. 오락·참고용 풀이입니다.")
