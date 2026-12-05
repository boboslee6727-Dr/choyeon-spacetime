# ==============================================================================
# 🔍 내 사주팔자 살펴보기 (무료 맛보기) - 1단계: 입력 + 사주 네 기둥 표
#   주소: (앱주소)/?mode=free   ← 카톡 환영 메시지에만 넣어 두는 주소
#   - 입력한 생년월일은 저장하지 않습니다 (화면에 보여 주기만 함)
#   - 계산은 유료 풀이와 똑같이 engine.py 를 그대로 사용합니다
# ==============================================================================
import re
import streamlit as st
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


def _oh(c):
    if c in ("-", "?", " ", ""):
        return "-"
    try:
        return engine.get_color(c)
    except Exception:
        return "-"


def build_table_html(gans, jjis):
    """사주 네 기둥 표 (시주·일주·월주·년주)"""
    head_cell = ("<td style='border:1px solid #444; color:#FFFFFF !important; font-weight:900;'>"
                 "<span style='color:#FFFFFF !important;'>{}</span></td>")
    head = "<td style='border:1px solid #444; color:#FFFFFF !important; font-weight:900;'>" \
           "<span style='color:#FFFFFF !important;'>구분</span></td>" + \
           "".join(head_cell.format(t) for t in ["시주", "일주", "월주", "년주"])

    def label(t):
        return ("<td class='header-cell-main' style='border:1px solid #444; background:#E8EAF6; color:#1A237E; "
                f"font-weight:900; font-size:14px !important;'><span style='color:inherit !important;'>{t}</span></td>")

    def plain(t, color="#000"):
        return (f"<td style='border:1px solid #444; color:{color}; font-size:14px; font-weight:700;'>"
                f"<span style='color:inherit !important;'>{t}</span></td>")

    gan_row = "".join(html_views.td_func(g, engine) for g in gans)
    ji_row = "".join(html_views.td_func(j, engine) for j in jjis)
    read_row = "".join(plain(("-" if g == "-" else GAN_KR.get(g, g) + " " + JI_KR.get(j, j)))
                       for g, j in zip(gans, jjis))
    oh_row = "".join(plain(("-" if g == "-" else f"{_oh(g)} · {_oh(j)}"), "#37474F")
                     for g, j in zip(gans, jjis))

    return f"""
    <table class='result-table' style='width:100%; border-collapse:collapse; text-align:center;'>
        <tr class='top-header-cell'>{head}</tr>
        <tr>{label('천간')}{gan_row}</tr>
        <tr>{label('지지')}{ji_row}</tr>
        <tr>{label('읽기')}{read_row}</tr>
        <tr>{label('오행')}{oh_row}</tr>
    </table>
    """


def render_free_taste():
    # 화면 꾸밈(전체 CSS) + 폭 좁게(휴대폰 보기 좋게)
    st.markdown(html_views.get_global_css(), unsafe_allow_html=True)
    st.markdown("<style>.block-container{max-width:720px !important; margin:auto;}</style>", unsafe_allow_html=True)

    st.markdown("## 🔍 내 사주팔자 살펴보기")
    st.caption("생년월일시만 넣으면, 내 사주의 **네 기둥**을 바로 보여 드려요. (무료)")

    with st.form("free_taste_form"):
        name = st.text_input("이름 또는 별명 (선택)", max_chars=10, placeholder="비워 두셔도 돼요", key="free_name")
        c_g, c_m, c_c = st.columns(3)
        with c_g:
            gender = st.selectbox("성별", ["여성", "남성"], key="free_gender")
        with c_m:
            marital = st.selectbox("결혼유무", ["미혼", "기혼", "돌싱"], key="free_marital")
        with c_c:
            u_cal = st.selectbox("양/음력", ["양력", "음력 평달", "음력 윤달"], key="free_cal")
        c_y, c_mo, c_d = st.columns(3)
        with c_y:
            b_year = st.text_input("생년(YYYY)", max_chars=4, placeholder="1980", key="free_y")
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
            st.error("🚨 생년월일을 숫자로 입력해 주세요. (예: 1980 / 06 / 15)")
        else:
            is_lunar, is_leap = ("음력" in u_cal), ("윤달" in u_cal)
            res = None
            try:
                res = calc_pillars(int(yy), int(mm), int(dd), is_lunar, is_leap, b_time)
            except Exception:
                res = None
            if res is None:
                st.session_state.pop("free_result", None)
                st.error("🚨 없는 날짜예요. 날짜(특히 음력 윤달 여부)를 다시 확인해 주세요.")
            else:
                st.session_state["free_result"] = {
                    "name": name.strip(), "gender": gender, "marital": marital,
                    "cal": u_cal, "date": f"{yy}년 {int(mm)}월 {int(dd)}일", "time": b_time,
                    "gans": res[0], "jjis": res[1],
                }

    r = st.session_state.get("free_result")
    if r:
        who = f"{r['name']}님의" if r["name"] else "나의"
        st.markdown(f"### 🌿 {who} 사주 네 기둥")
        st.caption(f"{r['cal']} {r['date']} · {'시간 모름' if '모름' in r['time'] else r['time']}")
        st.markdown(build_table_html(r["gans"], r["jjis"]), unsafe_allow_html=True)

        ds = r["gans"][1]
        st.info(f"나를 나타내는 중심 글자(일간)는 **{GAN_KR.get(ds, ds)}({ds}) · {_oh(ds)}** 이에요.")
        if r["gans"][0] == "-":
            st.caption("※ 태어난 시간을 모르시면 시주(맨 왼쪽 기둥)는 비워서 보여 드려요.")

        st.caption("🔜 음양·오행·십성 풀이 버튼은 곧 열려요.")

        try:
            import pipeline_manager as _pm
            _add_url = _pm.KAKAO_CHANNEL_ADD_URL
            _order_url = f"{_pm.BASE_URL}/?mode=order&product=1-2"
        except Exception:
            _add_url, _order_url = "", ""
        st.markdown("---")
        st.markdown("계산으로 보는 **기본 풀이**예요. 사람이 검수한 **깊은 풀이(운세·조언)**는 유료 상품으로 정성껏 보내 드려요 💕")
        if _order_url:
            st.markdown(f"👉 [새해 운세 신청하러 가기]({_order_url})")
        if _add_url:
            st.markdown(f"💬 [카카오톡 채널 추가하기]({_add_url})")

    st.caption("※ 입력하신 생년월일은 저장하지 않아요. 오락·참고용 풀이입니다.")
