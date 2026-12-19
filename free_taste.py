# ==============================================================================
# 🔍 내 사주팔자 살펴보기 (무료 맛보기) - 1단계: 입력 + 사주 네 기둥 표
#   주소: (앱주소)/?mode=free&k=비밀글자   ← 카톡 환영 메시지에만 넣어 두는 주소 (비밀글자는 Secrets의 FREE_KEY)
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

_JI_READ = {"朝子": "조자", "夜子": "야자", "丑": "축", "寅": "인", "卯": "묘", "辰": "진", "巳": "사",
            "午": "오", "未": "미", "申": "신", "酉": "유", "戌": "술", "亥": "해"}


def _time_show(t):
    """목록에 보이는 글자만 '오(午)시' 식으로 바꿈 (안쪽 값은 그대로)"""
    m = re.search(r"\((朝子|夜子|.)\)시", t)
    if not m:
        return t
    return t.replace(m.group(0), f"{_JI_READ.get(m.group(1), '')}({m.group(1)})시")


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
    wdetail = db_json.get("wolryeong_detail", {}).get(w_key, {})
    injong = db_json.get("ilju_full_master", {}).get(i_key, {}).get("injong_beob", "")
    spouse = db_json.get("ideal_spouse", {}).get(i_key, {})
    gyuk, _ = engine.get_gyukgook_detailed(ds, ys, ms, hs, mb, jjis=[hb, db, mb, yb], gans=[hs, ds, ms, ys])

    who = name if name else "손"   # 뒤에 '님'이 붙어 "손님"이 됩니다
    icon = "♂️" if gender == "남성" else "♀️"
    # 신청자 정보: 이름줄 + 양력줄 + 음력줄 (휴대폰에서 줄이 어색하게 꺾이지 않도록 따로 만듭니다)
    _tm = re.match(r"(\d\d:\d\d ~ \d\d:\d\d) \(([^)]+)\)시", time_str or "")
    if _tm:
        t_sol, t_lun = f" {_tm.group(1)}", f" {_tm.group(2)}시"
    else:
        t_sol, t_lun = " (시간 미상)", ""
    _mar = f", {marital}" if marital else ""
    _sty = "font-family:'Nanum Gothic',sans-serif; font-weight:bold; color:#555; font-size:13px;"
    info_h = (f"<div style='text-align:center; margin:4px 0 10px 0; line-height:1.7;'>"
              f"<span style='font-size:18px; font-weight:900; color:#1A237E; font-family:\"Nanum Gothic\",sans-serif;'>{icon} {who}님 ({gender}{_mar}, {age}세)</span><br>"
              f"<span style=\"{_sty}\">[양력: {sol_str}{t_sol}]</span><br>"
              f"<span style=\"{_sty}\">[음력: {lun_str}{t_lun}]</span></div>")
    table_html = html_views.generate_saju_table_data(gans, jjis, ds, gender, engine)
    master = html_views.get_master_bar(calc_d, counts['목'], counts['화'], counts['토'], counts['금'], counts['수'],
                                       guiin_str, n_gong, i_gong, samjae_color, cur_samjae, yongshin_text=yong_str)
    golden = html_views.get_golden_text(who, w_val, i_val, struct[0], struct[1], struct[2], mb=mb, gyuk_name=gyuk)

    # 휴대폰에서는 표가 넓어서 옆으로 밀어 볼 수 있게 감쌉니다
    page = "<div class='free-wrap'>" + info_h + table_html + "</div>"
    # 줄 앞 빈칸·빈 줄이 있으면 화면이 HTML을 '코드'로 오해해 그대로 보여 주므로, 한 줄로 붙입니다
    page = "".join(line.strip() for line in page.splitlines())
    return {"html": page, "year": target_year, "gans": gans, "jjis": jjis, "yong": yong_str,
            "samjae": cur_samjae, "gyuk": gyuk, "w_val": w_val, "i_val": i_val, "struct": struct, "age": age, "gender": gender,
            "wdetail": wdetail, "injong": injong, "spouse": spouse}

# ------------------------------------------------------------------------------
# 🔎 검색어 버튼별 쉬운 풀이 (엔진이 계산한 값을 쉬운 문장으로 바꿉니다)
# ------------------------------------------------------------------------------
def _oh(c):
    """글자 하나의 오행(목화토금수). 모르면 '-'"""
    if c in ("-", "?", " ", ""):
        return "-"
    try:
        return engine.get_color(c)
    except Exception:
        return "-"


CHIPS = ["태어난 시기와 성향", "사주팔자", "음양·오행", "격국", "일간과 십성"]

_OH_MEAN = {"목": "성장·시작·인정을 받고 싶은 마음", "화": "열정·표현·밝고 따뜻한 에너지",
            "토": "안정·중심·포용하는 힘", "금": "결단·원칙·깔끔하게 정리하는 힘",
            "수": "지혜·유연함·깊이 생각하는 힘"}
_OH_HANJA = {"목": "木", "화": "火", "토": "土", "금": "金", "수": "水"}

_SS_GROUP = {"비견": "비겁", "겁재": "비겁", "식신": "식상", "상관": "식상", "편재": "재성", "정재": "재성",
             "편관": "관성", "정관": "관성", "편인": "인성", "정인": "인성"}
_SS_MEAN = {"비겁": ("나와 같은 기운", "자존심·독립심·경쟁심·동료"),
            "식상": ("내가 밖으로 표현하는 기운", "재능·표현력·아이디어"),
            "재성": ("내가 다루는 기운", "현실감각·재물·실속"),
            "관성": ("나를 다스리는 기운", "책임감·규칙·직장·명예"),
            "인성": ("나를 돕는 기운", "공부·보호·깊은 생각·어른의 도움")}


# ------------------------------------------------------------------------------
# 말투: 39세 이하는 부드러운 '해요체', 40세 이상은 정중한 '합니다체'
def _has_batchim(ch):
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0


def _ah_formal(m):
    c = m.group(1)
    if not _has_batchim(c):
        return m.group(0)
    if (ord(c) - 0xAC00) % 28 == 8:
        return chr(ord(c) + 9) + "니다"
    return c + "습니다"

def _more_formal(t):
    """위 목록에 없는 해요체 끝맺음(지쳐요·드릴게요·모여요 …)을 합니다체로 바꿉니다."""
    t = t.replace("불러요", "부릅니다").replace("써요", "씁니다")
    t = re.sub(r"([가-힣])게요", lambda m: (chr(ord(m.group(1)) - 8) + "겠습니다") if (ord(m.group(1)) - 0xAC00) % 28 == 8 else m.group(0), t)
    t = re.sub(r"([가-힣])라요", lambda m: (chr(ord(m.group(1)) - 8) + "릅니다") if (ord(m.group(1)) - 0xAC00) % 28 == 8 else m.group(0), t)
    t = re.sub(r"([가-힣])워요", lambda m: (chr(ord(m.group(1)) + 17) + "습니다") if (ord(m.group(1)) - 0xAC00) % 28 == 0 else m.group(0), t)
    for a, b in (("져요", "집니다"), ("쳐요", "칩니다"), ("껴요", "낍니다"), ("겨요", "깁니다"), ("여요", "입니다"),
                 ("내요", "냅니다"), ("태요", "탭니다"), ("서요", "섭니다"), ("타요", "탑니다"), ("사요", "삽니다"),
                 ("자요", "잡니다"), ("파요", "팝니다"), ("켜요", "켭니다"), ("펴요", "폅니다")):
        t = t.replace(a, b)
    return t


def _tone(text, formal):
    if not formal:
        return text
    t = text
    for a, b in (("거예요", "것입니다"), ("이에요", "입니다"), ("예요", "입니다"),
                 ("하세요", "하십시오"), ("보세요", "보십시오"), ("세요", "십시오"),
                 ("해요", "합니다"), ("돼요", "됩니다"), ("줘요", "줍니다"), ("려요", "립니다"),
                 ("보여요", "보입니다"), ("되어요", "됩니다"), ("와요", "옵니다"), ("나요", "납니다"),
                 ("쉬워요", "쉽습니다"), ("여겨요", "여깁니다"), ("움직여요", "움직입니다"), ("커요", "큽니다"), ("가요", "갑니다"),
                 ("가까워요", "가깝습니다"), ("더해져요", "더해집니다"), ("띄어요", "띕니다"), ("봐요", "봅니다"),
                 ("살펴볼게요", "살펴보겠습니다"), ("아니에요", "아닙니다"), ("잡혀요", "잡힙니다")):
        t = t.replace(a, b)
    t = re.sub(r"([가-힣])(아요|어요)", _ah_formal, t)
    t = _more_formal(t)
    return t


_SEASON_LONG = {
    "봄": "새싹이 땅을 뚫고 올라오듯 시작하는 힘과 호기심이 큰 편이에요. 새로운 일을 배우고 시도할 때 에너지가 살아나요. 다만 시작만 많고 마무리가 흐려지지 않도록 끝까지 가는 습관을 챙기면 좋아요.",
    "여름": "한여름 햇볕처럼 표현이 시원하고 사람을 끌어당기는 열기가 있어요. 감정이 밖으로 잘 드러나서 주변을 환하게 만들어요. 다만 뜨거울 때일수록 한 템포 쉬어 가면 관계와 건강을 지키는 데 도움이 돼요.",
    "가을": "열매를 거두는 계절처럼 현실감각이 있고 맺고 끊음이 분명한 편이에요. 일을 정리하고 결과를 내는 데 강해요. 다만 스스로에게 엄격해지기 쉬우니 가끔은 마음을 느슨하게 풀어 주면 좋아요.",
    "겨울": "깊은 겨울의 고요처럼 생각이 깊고 속으로 차분히 준비하는 힘이 있어요. 겉으로 드러내지 않아도 속이 단단해요. 다만 마음을 혼자만 품기 쉬우니 믿을 만한 사람에게 속마음을 나누면 좋아요.",
}
_OH_LONG = {
    "목": "새로운 것을 시작하고 키워 가는 일에 힘이 나요. 인정받고 성장하고 싶은 마음이 크고, 곧게 뻗으려는 고집도 있어요.",
    "화": "표현력과 열정이 풍부해요. 사람들 앞에서 빛나고 분위기를 띄우는 힘이 있지만, 쉽게 달아올랐다 식을 수 있어요.",
    "토": "믿음직하고 중심을 잡아 주는 힘이 커요. 사람들을 품고 조율하는 데 강하지만, 변화에는 조금 느릴 수 있어요.",
    "금": "결단력과 원칙이 분명해요. 일을 깔끔하게 정리하고 맺는 힘이 있지만, 말이 직선적으로 들릴 수 있어요.",
    "수": "생각이 깊고 유연하게 흐르는 지혜가 있어요. 상황 판단이 빠르고 적응을 잘하지만, 생각이 많아 행동이 늦어질 수 있어요.",
}
_OH_LACK = {
    "목": "시작하는 힘과 성장의 에너지는 일부러 채워 주면 좋아요. 새로운 배움이나 산책, 식물 가꾸기가 도움이 돼요.",
    "화": "열정과 표현의 불꽃은 일부러 지펴 주면 좋아요. 사람들과 어울리고 마음을 말로 표현해 보세요.",
    "토": "중심을 잡는 힘은 일부러 다져 주면 좋아요. 규칙적인 생활과 믿을 수 있는 사람과의 시간이 도움이 돼요.",
    "금": "맺고 끊는 힘은 일부러 키워 주면 좋아요. 정리 정돈과 약속을 지키는 습관이 도움이 돼요.",
    "수": "쉬고 생각하는 힘은 일부러 챙겨 주면 좋아요. 충분한 잠과 혼자만의 조용한 시간이 도움이 돼요.",
}
_SS_LONG = {
    "비겁": "자존심이 강하고 스스로 서려는 힘이 커요. 동료와 친구의 인연이 많지만 경쟁도 따라와요. 내 것을 나누는 마음을 함께 챙기면 더 좋아요.",
    "식상": "재능과 표현이 풍부해요. 말과 글, 기술로 자신을 드러낼 때 빛나요. 감정이 앞서지 않게 한 번 더 다듬어서 전하면 더 좋아요.",
    "재성": "현실감각과 실속이 있어요. 돈과 일을 다루는 감각이 좋지만, 너무 따지다 보면 마음이 바빠질 수 있어요.",
    "관성": "책임감과 규칙을 중요하게 여겨요. 조직과 사회에서 인정받는 힘이 있지만, 스스로를 너무 누르지 않도록 쉼도 챙기면 좋아요.",
    "인성": "공부하고 깊이 생각하는 힘이 커요. 어른과 배움의 도움을 받는 복이 있지만, 생각만 길어지지 않도록 행동으로 옮기면 좋아요.",
}
_SS_LACK = {
    "비겁": "내 편이 되어 줄 동료와 자립심은 의식해서 키우면 좋아요. 혼자 끌어안지 말고 함께할 사람을 찾아보세요.",
    "식상": "내 생각을 표현하는 연습이 도움이 돼요. 말과 글, 취미로 마음을 꺼내 보세요.",
    "재성": "돈과 현실을 챙기는 감각은 의식해서 키우면 좋아요. 작은 가계부나 계획부터 시작해 보세요.",
    "관성": "스스로를 다잡는 규칙과 책임감은 의식해서 키우면 좋아요. 작은 약속부터 지켜 보세요.",
    "인성": "배우고 쉬는 시간은 의식해서 챙기면 좋아요. 책이나 멘토의 조언이 힘이 돼요.",
}
_GAN_IMG = {"甲": "곧게 뻗은 큰 나무", "乙": "유연하게 휘어 자라는 풀과 덩굴", "丙": "세상을 비추는 태양",
            "丁": "어둠을 밝히는 촛불과 별빛", "戊": "듬직한 큰 산", "己": "만물을 길러 내는 부드러운 논밭",
            "庚": "단단한 바위와 쇳덩이", "辛": "빛나는 보석", "壬": "넓게 흐르는 큰 강과 바다",
            "癸": "조용히 스며드는 비와 이슬"}
_GYUK_GROUP = {"비견격": "비겁", "겁재격": "비겁", "건록격": "비겁", "양인격": "비겁", "월겁격": "비겁",
               "식신격": "식상", "상관격": "식상", "편재격": "재성", "정재격": "재성",
               "편관격": "관성", "정관격": "관성", "편인격": "인성", "정인격": "인성"}


def chip_eumyang(gans, jjis):
    ya, n = engine.get_eumyang_counts(gans, jjis)
    eu = n - ya
    r = ya / n if n else 0.5
    if r >= 0.75:
        msg = ("양의 기운이 아주 강해요. 활동적이고 적극적이며 추진력이 있어요. 생각보다 몸이 먼저 움직이는 때가 많아 일을 빠르게 풀어 가요. "
               "다만 서두르다 놓치는 것이 없도록 쉬어 가는 여유와 신중함을 챙기면 더 좋아요.")
    elif r > 0.625:
        msg = ("양의 기운이 조금 더 많아요. 활발하고 표현이 시원한 편이에요. 사람들과 어울리며 에너지를 얻고, 마음먹은 일은 비교적 빠르게 시작해요.")
    elif r >= 0.375:
        msg = ("음과 양이 고르게 섞여 있어요. 상황에 따라 적극적일 때와 차분할 때를 오가는 균형 잡힌 모습이에요. "
               "나서야 할 때와 물러서야 할 때를 스스로 가려내는 힘이 있어요.")
    elif r > 0.25:
        msg = ("음의 기운이 조금 더 많아요. 차분하고 생각이 깊은 편이에요. 겉으로 크게 드러내기보다 속으로 헤아리며 신중하게 움직여요.")
    else:
        msg = ("음의 기운이 아주 강해요. 신중하고 섬세하며 속이 깊어요. 남의 마음을 잘 헤아리고 한 번 마음먹으면 오래 가요. "
               "마음속에만 담아 두지 말고 표현하는 연습이 도움이 돼요.")
    note = "" if n >= 8 else f"\n\n(태어난 시간을 모르셔서 {n}글자만 세었어요.)"
    return f"**양 {ya}개 · 음 {eu}개** (총 {n}글자)\n\n{msg}{note}"


def chip_ohaeng(gans, jjis):
    counts = {"목": 0, "화": 0, "토": 0, "금": 0, "수": 0}
    for c in list(gans) + list(jjis):
        oh = _oh(c)
        if oh in counts:
            counts[oh] += 1
    line = " · ".join(f"{k}({_OH_HANJA[k]}) {v}" for k, v in counts.items())
    top = max(counts.values())
    tops = [k for k, v in counts.items() if v == top and v > 0]
    miss = [k for k, v in counts.items() if v == 0]
    parts = [f"**{line}**"]
    if top >= 3 or len(tops) == 1:
        parts.append("가장 두드러지는 기운은 " + ", ".join(f"**{t}**({_OH_MEAN[t]})" for t in tops) + "이에요.")
    else:
        parts.append("가장 많은 기운은 " + ", ".join(f"**{t}**({_OH_MEAN[t]})" for t in tops) + "으로, 크기가 비슷해요.")
    for t in tops[:2]:
        parts.append(f"**{t}** 기운이 많으면 — {_OH_LONG[t]}")
    if miss:
        parts.append("겉으로 드러나지 않는 기운은 " + ", ".join(f"**{m}**({_OH_MEAN[m]})" for m in miss) +
                     "이에요. 이 쪽은 일부러 챙기면 균형에 도움이 돼요.")
        for m_ in miss[:2]:
            parts.append(f"**{m_}** 기운이 없다면 — {_OH_LACK[m_]}")
    else:
        parts.append("다섯 기운이 모두 있어서 비교적 고르게 갖춰져 있어요.")
    parts.append("(겉으로 드러난 글자 기준이에요. 지지 속에 숨은 기운은 세지 않았어요.)")
    return "\n\n".join(parts)


def chip_sipsung(gans, jjis):
    ds = gans[1]
    others = [gans[0], gans[2], gans[3]] + list(jjis)
    grp = {"비겁": 0, "식상": 0, "재성": 0, "관성": 0, "인성": 0}
    for c in others:
        if c in ("-", "?", " ", ""):
            continue
        g = _SS_GROUP.get(engine.get_ss(ds, c))
        if g:
            grp[g] += 1
    line = " · ".join(f"{k} {v}" for k, v in grp.items())
    top = max(grp.values())
    tops = [k for k, v in grp.items() if v == top and v > 0]
    miss = [k for k, v in grp.items() if v == 0]
    parts = [f"**{line}**"]
    if tops and (top >= 2 or len(tops) == 1):
        for t in tops[:2]:
            nm, mean = _SS_MEAN[t]
            parts.append(f"**{t}**({nm})이 많아요. {mean}의 힘이 크게 작용해요. {_SS_LONG[t]}")
    else:
        parts.append("한쪽으로 크게 쏠리지 않고 고르게 퍼져 있어요.")
    if miss:
        parts.append("눈에 띄지 않는 쪽은 " + ", ".join(f"**{m}**({_SS_MEAN[m][1]})" for m in miss) +
                     "이에요. 이 부분은 의식해서 키우면 좋아요. " + " ".join(_SS_LACK[m_] for m_ in miss[:2]))
    parts.append("(겉으로 드러난 글자 기준이에요.)")
    return "\n\n".join(parts)


def chip_ilgan(gans, yong_str):
    ds = gans[1]
    head = (f"일간은 **{GAN_KR.get(ds, ds)}({ds}) · {_oh(ds)}**이에요. 일간은 사주의 주인공, 바로 **나 자신**을 뜻해요. "
            f"{GAN_KR.get(ds, ds)} 일간은 '{_GAN_IMG.get(ds, '')}'에 비유돼요.")
    m = re.search(r'최종 점수는 ([\d.]+) vs ([\d.]+)로 (신강|신약|[^\s(]+)', str(yong_str))
    if not m:
        return head + "\n\n힘의 세기는 지금 계산하기 어려워요."
    a, b, kind = m.group(1), m.group(2), m.group(3)
    kind = re.sub(r"(입니다|이다|이에요|이며|이고)$", "", kind)
    base = f"나를 돕는 힘 **{a}** : 내 힘을 쓰는 힘 **{b}**"
    if kind == "신약":
        msg = ("내 힘을 쓰는 쪽이 더 커서 **신약**이에요. 주변을 먼저 챙기다 보면 정작 내 힘이 먼저 닳기 쉬워요. "
               "에너지를 아껴 쓰고, 도움이 되는 사람과 공부, 충분한 휴식으로 힘을 채우면 좋아요.")
    elif kind == "신강":
        msg = ("나를 돕는 힘이 더 커서 **신강**이에요. 자기 주관이 뚜렷하고 버티는 힘이 있어요. "
               "고집으로 비치지 않도록 남의 말을 한 번 더 듣는 여유를 두면 더 좋아요. "
               "그 힘을 일·표현·책임 같은 밖의 활동에 쓰면 빛나요.")
    else:
        msg = f"힘이 **{kind}**, 곧 균형이 잡힌 모습이에요. 나를 돕는 힘과 내 힘을 쓰는 힘이 한쪽으로 크게 기울지 않았어요."
    try:
        if abs(float(a) - float(b)) <= 1:
            msg += " 두 힘의 차이가 크지 않아 균형에 가까운 편이에요."
    except ValueError:
        pass
    return f"{head}\n\n{base}\n\n{msg}"


_SS_ONE = {"비견": "동료·자립심", "겁재": "경쟁심·승부욕", "식신": "여유·재능·먹거리", "상관": "표현력·재치",
           "편재": "활동적인 재물·사업 감각", "정재": "안정된 수입·성실함", "편관": "도전·추진력·책임",
           "정관": "명예·규칙·안정된 직장", "편인": "독특한 감각·직관", "정인": "학문·보호·도움"}

_GYUK_EASY = {'비견격': '스스로 서는 힘이 강한', '겁재격': '경쟁 속에서 힘을 키우는', '식신격': '꾸준히 베풀고 표현하는',
              '상관격': '재주와 표현이 앞서는', '편재격': '재물의 흐름을 크게 다루는', '정재격': '알뜰하게 재물을 지키는',
              '편관격': '직장과 책임의 무게를 짊어지는', '정관격': '규율과 명예를 바르게 지키는',
              '편인격': '남다른 배움과 감각을 지닌', '정인격': '배움과 도움을 받는', '건록격': '스스로 일어서 자리를 지키는',
              '양인격': '강한 기개와 추진력을 지닌', '월겁격': '동료와 힘을 겨루며 서는'}

_PILLAR_ROLE = {"년주": "어린 시절·집안·조상의 자리", "월주": "청년기·사회·부모의 자리(월령)",
                "일주": "나 자신과 배우자의 자리", "시주": "말년·자녀의 자리"}

_TEASER = {
    "태어난 시기와 성향": "💡 이 타고난 기운이 대운·세운과 만나 언제 힘을 얻고 언제 조심해야 하는지는 정식 풀이에서 풀어 드려요.",
    "사주팔자": "💡 이 네 기둥이 시기별 흐름(대운·세운)과 만나 내 인생에 어떻게 나타나는지는 정식 풀이에서 풀어 드려요.",
    "음양·오행": "💡 부족한 기운을 채우는 방법과 나에게 꼭 필요한 기운(용신)은 정식 풀이에서 자세히 알려 드려요.",
    "격국": "💡 이 그릇이 내 재물·직업·연애에서 어떻게 쓰이는지는 정식 풀이에서 풀어 드려요.",
    "일간과 십성": "💡 십성이 내 재물·직업·연애·건강에 어떻게 나타나는지는 정식 풀이에서 풀어 드려요.",
}


def _ss_phrase(ds, c):
    ss = engine.get_ss(ds, c)
    return f"{ss}({_SS_ONE.get(ss, '')})" if ss in _SS_ONE else ss


def chip_saju(r):
    gans, jjis = r["gans"], r["jjis"]
    ds = gans[1]
    # 표시 순서: 년주 → 월주 → 일주 → 시주  (gans/jjis 는 [시, 일, 월, 년] 순서)
    order = [("년주", 3), ("월주", 2), ("일주", 1), ("시주", 0)]
    out = []
    for nm, i in order:
        g, j = gans[i], jjis[i]
        role = _PILLAR_ROLE[nm]
        if g == "-" or j == "-":
            out.append(f"**{nm}** — {role}\n\n태어난 시간을 몰라서 시주는 풀 수 없어요. 시간을 알면 말년과 자녀 자리까지 더 정확하게 볼 수 있어요.")
            continue
        head = f"**{nm} {g}{j}({GAN_KR.get(g, g)}{JI_KR.get(j, j)})** — {role}"
        if nm == "일주":
            body = f"천간은 나 자신(일간)이고, 지지는 {_ss_phrase(ds, j)}의 기운이 자리 잡고 있어요."
            i_val, st_ = r.get("i_val", ""), r.get("struct", [])
            extra = f"\n\n'{i_val}'과 같은 내면적 성품을 지녔어요." if i_val and "데이터 없음" not in i_val else ""
            if len(st_) >= 3 and "미상" not in st_[1]:
                extra += f" 한마디로 **{st_[1]}**, '{st_[2]}' 기질이에요."
            body += extra
        elif nm == "월주":
            body = f"천간에 {_ss_phrase(ds, g)}, 지지에 {_ss_phrase(ds, j)}의 기운이 있어요."
            w_val = r.get("w_val", "")
            if w_val and "데이터 없음" not in w_val:
                body += f"\n\n'{w_val}'의 시공간에서 태어났어요."
        else:
            body = f"천간에 {_ss_phrase(ds, g)}, 지지에 {_ss_phrase(ds, j)}의 기운이 있어요."
        out.append(head + "\n\n" + body)
    return "\n\n---\n\n".join(out) + "\n\n네 기둥은 서로 영향을 주고받으며 한 사람의 이야기를 만들어요. 각 기둥이 말하는 시기를 떠올리며 읽어 보세요."


_SEASON = {"寅": ("봄", "1월"), "卯": ("봄", "2월"), "辰": ("봄", "3월"), "巳": ("여름", "4월"), "午": ("여름", "5월"),
           "未": ("여름", "6월"), "申": ("가을", "7월"), "酉": ("가을", "8월"), "戌": ("가을", "9월"),
           "亥": ("겨울", "10월"), "子": ("겨울", "11월"), "丑": ("겨울", "12월")}
_SEASON_MEAN = {"봄": "싹이 트고 자라는 계절이라 시작·성장·배움의 기운이 따라붙어요.",
                "여름": "뜨겁게 피어나는 계절이라 열정·표현·활동의 기운이 따라붙어요.",
                "가을": "열매를 거두는 계절이라 결실·결단·정리의 기운이 따라붙어요.",
                "겨울": "씨앗을 품고 쉬는 계절이라 사색·인내·저장의 기운이 따라붙어요."}
_OH_SANG = {"목": "화", "화": "토", "토": "금", "금": "수", "수": "목"}   # 목→화→토→금→수→목


def chip_season(r):
    gans, jjis = r["gans"], r["jjis"]
    ds, mb = gans[1], jjis[2]
    season, mon = _SEASON.get(mb, ("", ""))
    if not season:
        return "태어난 시기를 알기 어려워요."
    out = [f"**{season}에 태어났어요.** (절기로 따진 {mon}, 월지 {mb}({JI_KR.get(mb, mb)}))",
           _SEASON_MEAN[season], _SEASON_LONG[season]]
    me, mo = _oh(ds), _oh(mb)
    if me != "-" and mo != "-":
        if me == mo:
            out.append("태어난 달의 기운이 **나와 같은 기운**이라, 타고난 힘이 든든한 편이에요. 어려운 상황에서도 스스로 중심을 잡고 버티는 힘이 있어요.")
        elif _OH_SANG.get(mo) == me:
            out.append("태어난 달의 기운이 **나를 길러 주는 기운**이라, 도움을 받으며 자라는 편이에요. 주변의 도움이나 배움을 잘 받아들이면 더 크게 자랄 수 있어요.")
        else:
            out.append("태어난 달의 기운이 나와 달라서, **스스로 노력해 자리를 만드는** 힘이 길러지는 편이에요. 처음엔 힘들어도 경험이 쌓일수록 단단해지는 타입이에요.")
    i_val, st_ = r.get("i_val", ""), r.get("struct", [])
    if i_val and "데이터 없음" not in i_val:
        out.append(f"타고난 성향은 '{i_val}'과 같은 내면을 지녔어요.")
    if len(st_) >= 3 and "미상" not in st_[1]:
        out.append(f"한마디로 **{st_[1]}**, '{st_[2]}' 기질이에요.")
    return "\n\n".join(out)


def chip_gyuk(r):
    gyuk = r.get("gyuk", "")
    if not gyuk or gyuk == "알수없음격":
        return "격국을 정하기 어려운 사주예요."
    easy = _GYUK_EASY.get(gyuk)
    head = f"**{gyuk}**이에요. 격국은 타고난 **그릇**, 곧 내가 세상에서 쓰이는 방식을 뜻해요."
    grp = _GYUK_GROUP.get(gyuk)
    long_ = f"\n\n{_SS_LONG[grp]}" if grp in _SS_LONG else ""
    if easy:
        return f"{head}\n\n{easy} 기질의 그릇을 갖고 태어났어요.{long_}"
    return f"{head}\n\n'{gyuk}'의 그릇을 갖고 태어났어요."


def chip_text(name, r):
    gans, jjis = r["gans"], r["jjis"]
    if name == "태어난 시기와 성향":
        body = chip_season(r)
    elif name == "사주팔자":
        body = chip_saju(r)
    elif name == "음양·오행":
        body = chip_eumyang(gans, jjis) + "\n\n---\n\n" + chip_ohaeng(gans, jjis)
    elif name == "격국":
        body = chip_gyuk(r)
    elif name == "일간과 십성":
        body = chip_ilgan(gans, r["yong"]) + "\n\n---\n\n" + chip_sipsung(gans, jjis)
    else:
        return ""
    return _tone(body + "\n\n" + _TEASER.get(name, ""), r.get("age", 0) >= 40)

# 🔤 부드러운 글꼴(고운바탕 → 명조 계열)을 화면 전체(제목·버튼·입력칸·선택 목록)에 적용
_SOFT_FONT_CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&display=swap');
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6, .stApp button, .stApp button p, .stApp button div, .stApp input, .stApp textarea, .stApp [data-testid="stSelectbox"] div, .stApp [data-testid="stRadio"] label p, .stApp [data-testid="stLinkButton"] a, .stApp [data-testid="stLinkButton"] p, [data-baseweb="popover"] li, [data-baseweb="popover"] [role="option"], [data-baseweb="popover"] [role="option"] div, [role="listbox"] li, [role="listbox"] div{font-family:'Gowun Batang','Noto Serif KR','Nanum Myeongjo',serif !important;}
.stApp [data-testid="stMarkdownContainer"] p, .stApp [data-testid="stMarkdownContainer"] li, .stApp [data-testid="stCaptionContainer"] p{font-family:'Gowun Batang','Noto Serif KR','Nanum Myeongjo',serif !important;}
.stApp [data-testid="stAlert"] *, .stApp [data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] p, .stApp [data-testid="stVerticalBlockBorderWrapper"] [data-testid="stMarkdownContainer"] li, .stApp .free-wrap, .stApp .free-wrap *{font-family:'Noto Sans KR','Malgun Gothic','Apple SD Gothic Neo',sans-serif !important;}
</style>"""

def _log_free(stage, gender="", decade=""):
    """무료 사주보기 이용 기록: 날짜·유입경로·단계·성별·출생 연대만 남김(이름·번호·생년월일은 안 남김). 실패해도 화면에는 영향 없음."""
    try:
        _seen = st.session_state.setdefault("free_logged", [])
        if stage in _seen:
            return
        _seen.append(stage)
        _src = st.query_params.get("src", "")
        if isinstance(_src, list):
            _src = _src[0] if _src else ""
        _src = re.sub(r"[^a-z0-9_-]", "", str(_src).strip().lower())[:20] or "direct"
        from pipeline_manager import get_supabase_client
        get_supabase_client().table("free_log").insert({"src": _src, "stage": stage, "gender": gender, "decade": decade}).execute()
    except Exception:
        pass


def render_free_taste():
    # 🔐 비밀 주소 확인: Secrets에 FREE_KEY가 있으면, 주소 끝에 k=같은 글자가 있어야 입력 화면이 열립니다.
    #    (FREE_KEY를 아직 안 넣었으면 지금처럼 누구나 열림 → 안전하게 순서대로 적용 가능)
    try:
        _need = str(st.secrets.get("FREE_KEY", "") or "").strip()
    except Exception:
        _need = ""
    if _need and not st.session_state.get("free_pass"):
        _got = st.query_params.get("k", "")
        if isinstance(_got, list):
            _got = _got[0] if _got else ""
        if str(_got).strip() == _need:
            st.session_state["free_pass"] = True
        else:
            st.markdown(_SOFT_FONT_CSS, unsafe_allow_html=True)
            st.markdown("<style>.stApp [data-testid='stLinkButton'] a{background:#FEE500 !important; border:1px solid #F5D800 !important; color:#191919 !important;} .stApp [data-testid='stLinkButton'] a:hover{background:#FADA0A !important; border-color:#E8C900 !important;} .stApp [data-testid='stLinkButton'] a p{color:#191919 !important; font-weight:700 !important;}</style>", unsafe_allow_html=True)
            st.markdown("<div style=\"font-family:'Gowun Batang','Noto Serif KR',serif; font-size:24px; font-weight:700; margin:4px 0 10px 0;\">🔍 무료 사주보기</div>", unsafe_allow_html=True)
            st.markdown("<div style=\"font-family:'Gowun Batang','Noto Serif KR',serif; font-size:15px; line-height:1.8; margin-bottom:10px;\">무료 사주보기는<br><b>카카오톡 채널 '사주박사'</b><br>친구가 되시면 열 수 있어요.</div>", unsafe_allow_html=True)
            st.link_button("💬 카카오톡 채널 친구 추가하기", "https://pf.kakao.com/_xexizSX", use_container_width=True)
            st.markdown("<div style=\"font-family:'Gowun Batang','Noto Serif KR',serif; font-size:15px; line-height:1.8; margin-top:10px;\">친구 추가 후 환영 메시지의<br><b>[무료 사주보기]</b>를 눌러 주세요.</div>", unsafe_allow_html=True)
            _log_free("locked")
            return
    _log_free("open")
    # 화면 꾸밈(전체 CSS) + 폭 좁게(휴대폰 보기 좋게)
    st.markdown(html_views.get_global_css(), unsafe_allow_html=True)
    st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&display=swap');
.block-container{max-width:720px !important; margin:auto;}
.st-key-free_row_gender [data-testid="stHorizontalBlock"], .st-key-free_row_date [data-testid="stHorizontalBlock"], .st-key-free_row_marital [data-testid="stHorizontalBlock"]{
  flex-direction:row !important; flex-wrap:nowrap !important; gap:8px !important;}
.st-key-free_row_gender [data-testid="stColumn"], .st-key-free_row_date [data-testid="stColumn"], .st-key-free_row_marital [data-testid="stColumn"]{
  flex:1 1 0 !important; min-width:0 !important; width:auto !important;}
.st-key-free_row_date [data-testid="stColumn"]:nth-child(1){flex:2.4 1 0 !important;}
.st-key-free_row_date [data-testid="stColumn"]:nth-child(n+2){flex:2.3 1 0 !important;}
.st-key-free_row_date [data-baseweb="select"] > div{padding-left:6px !important; padding-right:2px !important;}
.st-key-free_row_date button[aria-label="Clear value"]{display:none !important;}
.st-key-free_row_date input[role="combobox"]{padding-left:6px !important; padding-right:0 !important; min-width:0 !important;}
.st-key-free_row_date button[aria-label="Open"]{padding-left:0 !important; padding-right:4px !important; width:24px !important; min-width:0 !important;}
[class*="st-key-free_chips_row"] [data-testid="stElementContainer"], [class*="st-key-free_chips_row"] [data-testid="stButtonGroup"]{width:100% !important; max-width:100% !important;}
[class*="st-key-free_chips_row"] [role="radiogroup"]{flex-wrap:nowrap !important; overflow-x:auto !important; padding-bottom:6px; -webkit-overflow-scrolling:touch;}
[class*="st-key-free_chips_row"] [role="radiogroup"] button{flex:0 0 auto !important; white-space:nowrap !important;}
.st-key-free_row_marital button{padding:0.25rem 0.1rem !important; font-size:14px !important; white-space:nowrap !important;}
@media (max-width: 640px){
  .free-wrap .report-page{padding:0 !important; margin:0 !important; width:100% !important;}
  .free-wrap .vip-inset-frame{padding:6px 3px !important; border-width:1px !important; border-radius:10px !important;}
  .free-wrap .result-table td{font-size:10px !important; line-height:1.15 !important; padding:1px 0 !important; word-break:keep-all; overflow-wrap:anywhere;}
  .free-wrap .result-table td[style*="font-size: 18px"]{font-size:20px !important;}
  .free-wrap .header-cell-main{font-size:10px !important;}
  .free-wrap .top-header-cell td{font-size:12px !important;}
  .free-wrap div[style*="space-between"]{flex-wrap:wrap !important; white-space:normal !important; gap:3px 10px !important; font-size:11px !important;}
  .free-wrap div[style*="space-between"] > div{white-space:normal !important;}
  .free-wrap div[style*="border-radius: 8px"][style*="text-align: center"]{font-size:11px !important; white-space:normal !important;}
  .free-wrap span[style*="nowrap"]{white-space:normal !important;}
  .free-wrap p{font-size:14px !important; line-height:1.7 !important;}
}
[class*="st-key-free_say_"] [data-testid="stMarkdownContainer"] p{font-family:'Gowun Batang','Noto Serif KR','Nanum Myeongjo',serif !important; text-indent:1em; text-align:justify; text-justify:inter-character; word-break:break-all; line-height:1.95; font-size:16px; margin:0 0 14px 0;}
[class*="st-key-free_say_"] [data-testid="stMarkdownContainer"] strong{font-weight:700;}
[class*="st-key-free_say_"] [data-testid="stMarkdownContainer"] a{text-indent:0;}
[data-testid="stChatMessage"] p, [data-testid="stCaptionContainer"] p, [data-testid="stWidgetLabel"] p, [data-testid="stProgress"] p{font-family:'Gowun Batang','Noto Serif KR','Nanum Myeongjo',serif !important;}
</style>""", unsafe_allow_html=True)
    st.markdown(_SOFT_FONT_CSS, unsafe_allow_html=True)

    st.markdown("<div style=\"font-family:'Gowun Batang','Noto Serif KR',serif; font-size:24px; font-weight:700; margin:4px 0 10px 0;\">🔍 무료 사주보기</div>", unsafe_allow_html=True)
    st.caption("생년월일시만 넣으면, \n내 사주의 **네 기둥**을 바로 보여드려요.(무료)")

    # ---------------- 대화형 입력 (4문항 + 확인) ----------------
    # 1 성별 → 2 생년월일+태어난 시(화면 2/3) → 4 혼인 여부(화면 3/3) → 5 확인 → 6 결과
    step = st.session_state.get("free_step", 1)
    ans = st.session_state.setdefault("free_ans", {})

    def _bot(text):
        with st.chat_message("assistant", avatar="🔮"):
            st.markdown(text)

    def _restart():
        for k in list(st.session_state.keys()):
            if k in ("free_step", "free_ans", "free_result", "free_time", "free_y", "free_mo", "free_d",
                     "free_cal", "free_name", "free_done", "free_scroll", "free_new", "free_lock", "free_round") or k.startswith("free_chip"):
                st.session_state.pop(k, None)
        st.rerun()

    def _summary_line():
        parts = []
        if ans.get("gender"):
            parts.append(ans["gender"])
        if ans.get("date_label"):
            parts.append(f"{ans.get('cal_label', '')} {ans['date_label']}")
        if ans.get("time"):
            parts.append(ans["time"])
        if ans.get("marital"):
            parts.append(ans["marital"])
        return " · ".join(parts)

    def _time_picked():
        v = st.session_state.get("free_time")
        if v:
            ans["time"] = v
            st.session_state["free_step"] = 4

    if step <= 4:
        _disp = {1: 1, 2: 2, 4: 3}.get(step, 3)
        st.progress(_disp / 3, text=f"{_disp} / 3")
        _sl = _summary_line()
        if _sl:
            st.caption(f"✔ {_sl}")

    if step == 1:
        _bot("이름이나 예명(별명)을 알려 주세요. (선택)")
        st.text_input("이름 또는 예명(별명) (선택)", max_chars=10, placeholder="이름이나 예명(별명)",
                      key="free_name", label_visibility="collapsed")
        st.caption("예명(별명)도 좋아요. 저장하지 않고 풀이에만 써요. 적지 않으면 '손님'이라고 불러 드려요.")
        _bot("성별을 선택해 주세요.")
        pick = None
        with st.container(key="free_row_gender"):
            c1, c2 = st.columns(2)
            if c1.button("여성", use_container_width=True, key="free_g_f"):
                pick = "여성"
            if c2.button("남성", use_container_width=True, key="free_g_m"):
                pick = "남성"
        if pick:
            ans["gender"] = pick
            ans["name"] = (st.session_state.get("free_name") or "").strip()
            st.session_state["free_step"] = 2
            st.rerun()

    elif step == 2:
        _bot("생년월일과 태어난 시를 선택해 주세요.")
        st.caption("년·월·일과 태어난 시를 고르면 자동으로 다음으로 넘어갑니다.  \n태어난 시를 모르면 '시간 모름'을 골라 주세요. 다만 시주를 알 수 없어 풀이가 덜 정확해집니다.")
        def _birth_next():
            ss = st.session_state
            yy, mm, dd, tt = ss.get("free_y"), ss.get("free_mo"), ss.get("free_d"), ss.get("free_time")
            ss.pop("free_err2", None)
            if yy is None or mm is None or dd is None or not tt:
                return  # 네 칸이 모두 채워질 때까지 기다림
            cal = ss.get("free_cal", "양력")
            is_lunar, is_leap = ("음력" in cal), ("윤달" in cal)
            try:
                good = calc_pillars(int(yy), int(mm), int(dd), is_lunar, is_leap, "시간 모름") is not None
            except Exception:
                good = False
            if not good:
                ss["free_err2"] = "🚨 없는 날짜예요. 날짜(특히 음력 윤달 여부)를 다시 확인해 주세요."
                return
            ans.update({"y": int(yy), "m": int(mm), "d": int(dd), "is_lunar": is_lunar, "is_leap": is_leap,
                        "cal_label": cal, "date_label": f"{int(yy)}년 {int(mm)}월 {int(dd)}일", "time": tt})
            ss["free_step"] = 4

        st.radio("양력 / 음력", ["양력", "음력 평달", "음력 윤달"], horizontal=True, key="free_cal",
                 on_change=_birth_next)
        with st.container(key="free_row_date"):
            c_y, c_mo, c_d = st.columns([3, 2, 2])
        with c_y:
            st.selectbox("태어난 해", list(range(2026, 1919, -1)), index=None,
                         placeholder="년", key="free_y", on_change=_birth_next)
        with c_mo:
            st.selectbox("월", list(range(1, 13)), index=None, placeholder="월",
                         key="free_mo", on_change=_birth_next)
        with c_d:
            st.selectbox("일", list(range(1, 32)), index=None, placeholder="일",
                         key="free_d", on_change=_birth_next)
        st.selectbox("태어난 시간", TIME_OPTIONS, index=None, format_func=_time_show,
                     placeholder="시간을 골라 주세요", key="free_time", on_change=_birth_next)
        if st.session_state.get("free_err2"):
            st.error(st.session_state["free_err2"])
        if st.button("◀ 전 단계", key="free_back2"):
            st.session_state["free_step"] = 1
            st.rerun()

    elif step == 4:
        _bot("혼인 여부를 선택해 주세요.")
        st.caption("알려 주시면 배우자·인연 풀이가 더 정확해집니다. '선택 없음'이면 일반적인 표현으로 풀어 드립니다.")
        mpick = None
        with st.container(key="free_row_marital"):
            mcols = st.columns(4)
            for _i, _m in enumerate(["미혼", "기혼", "돌싱", "선택 없음"]):
                if mcols[_i].button(_m, use_container_width=True, key=f"free_m_{_i}"):
                    mpick = _m
        if mpick:
            ans["marital"] = mpick
            st.session_state["free_step"] = 5
            st.rerun()
        if st.button("◀ 전 단계", key="free_back4"):
            st.session_state["free_step"] = 2
            st.rerun()

    elif step == 5:
        st.markdown("##### ✅ 입력한 내용을 확인해 주세요")
        with st.container(border=True):
            st.markdown(f"**성별** : {ans.get('gender', '')}  \n"
                        f"**생년월일** : {ans.get('cal_label', '')} {ans.get('date_label', '')}  \n"
                        f"**태어난 시간** : {ans.get('time', '')}  \n"
                        f"**결혼 여부** : {ans.get('marital', '')}")
        if st.button("🔍 내 사주 보기", use_container_width=True, key="free_go"):
            out = None
            b_time = ans.get("time", "시간 모름")
            try:
                out = build_free_report(ans.get("name", ""), ans.get("gender", "여성"),
                                        ("" if ans.get("marital") == "선택 없음" else ans.get("marital", "")),
                                        ans["y"], ans["m"], ans["d"], ans["is_lunar"], ans["is_leap"], b_time)
            except Exception:
                out = None
            if out is None:
                st.error("🚨 계산 중 문제가 생겼어요. 전 단계로 돌아가 다시 해 주세요.")
            else:
                out["no_time"] = "모름" in b_time
                out["time_label"] = b_time
                try:
                    _log_free("done", str(ans.get("gender", "")), f"{int(ans.get('y', 0)) // 10 * 10}년대")
                except Exception:
                    pass
                st.session_state["free_result"] = out
                st.session_state["free_step"] = 6
                st.rerun()
        if st.button("◀ 전 단계", key="free_back5"):
            st.session_state["free_step"] = 4
            st.rerun()

    elif step == 6:
        st.caption(f"✔ {_summary_line()}")
        if st.button("🔄 다른 사주 보기", key="free_again"):
            _restart()

    r = st.session_state.get("free_result")
    if r:
        st.markdown("### 🌿 내 사주팔자")
        st.markdown(r["html"], unsafe_allow_html=True)
        if r.get("samjae", "해당 없음") != "해당 없음":
            st.caption(f"※ 삼재는 {r['year']}년 기준이에요.")
        if r["no_time"]:
            st.caption("※ 태어난 시간을 모르면 시주(맨 왼쪽 기둥)를 알 수 없어서 풀이가 덜 정확해요.")

        # 🔎 검색어: 서술형 풀이가 대화처럼 아래로 쌓이고, 본 검색어는 빼고 나머지를 다시 보여 줘요
        import free_story as _fs
        import time as _time
        FREE_MAX = 5
        formal = r.get("age", 0) >= 40
        try:
            import pipeline_manager as _pm0
            _base = _pm0.BASE_URL
        except Exception:
            _base = ""

        def _order_link(code):
            # 앞에서 입력한 내용을 신청서가 미리 채우도록 링크에 함께 실어 보냅니다 (이름·성별·생년월일·시·혼인)
            from urllib.parse import urlencode, quote
            _q = {"mode": "order", "product": code}
            try:
                _q.update({"n": ans.get("name", ""), "g": ans.get("gender", ""),
                           "mr": ans.get("marital", ""), "cal": ans.get("cal_label", ""),
                           "y": ans.get("y", ""), "m": ans.get("m", ""), "d": ans.get("d", ""),
                           "t": ans.get("time", "")})
            except Exception:
                pass
            _q = {k: v for k, v in _q.items() if v not in ("", None)}
            return f"{_base}/?" + urlencode(_q, quote_via=quote)

        def _typer(text, step=3, delay=0.016):
            for i in range(0, len(text), step):
                yield text[i:i + step]
                _time.sleep(delay)

        def _locked_html(fake, lock):
            return ("<div style='position:relative; margin:6px 0 10px 0;'>"
                    f"<div style='filter:blur(5px); -webkit-user-select:none; user-select:none; color:#444; line-height:1.7;'>{fake}</div>"
                    "<div style='position:absolute; top:0; left:0; right:0; bottom:0; display:flex; align-items:center; "
                    "justify-content:center; text-align:center; padding:0 12px; font-weight:700; font-size:14px; color:#1A237E;'>"
                    f"{lock}</div></div>")

        done = st.session_state.setdefault("free_done", [])
        left = FREE_MAX - len(done)
        st.markdown("<div style='font-size:18px; font-weight:700; white-space:nowrap; margin:6px 0 4px 0;'>🔎 궁금한 풀이를 눌러 보세요</div>", unsafe_allow_html=True)
        st.caption(f"무료 풀이 **{max(left, 0)}개** 남았어요. (모두 {FREE_MAX}개까지 열어 드려요)")

        new_idx = st.session_state.pop("free_new", None)
        for _n, nm in enumerate(done):
            _s = _fs.story(nm, r)
            if not _s:
                continue
            body = "\n\n".join(_tone(p_, formal) for p_ in _s["paras"])
            with st.container(key=f"free_ans_{_n}"):
                with st.chat_message("user"):
                    st.markdown(f"**{_fs.chip_title(nm)}**")
                with st.container(key=f"free_say_{_n}"):
                    if _n == new_idx and hasattr(st, "write_stream"):
                        st.write_stream(_typer(body))
                    else:
                        st.markdown(body)
                    if _s.get("basic"):
                        if _base:
                            st.markdown(f"*지금 풀이한 내용이 맞다고 느껴지시거나 더 자세한 풀이를 원하시면, "
                                        f"다양한 풀이를 해 드릴 수 있으니 아래 [{_s['label']} 알아보기]({_order_link(_s['code'])})에서 알아보세요.*")
                    else:
                        if _s["q"]:
                            st.markdown(_tone(_s["q"], formal))
                        st.markdown(_locked_html(_tone(_s["fake"], formal), _s["lock"]), unsafe_allow_html=True)
                        if _base:
                            st.markdown(f"[{_s['label']} 신청하기]({_order_link(_s['code'])})")

        lock_pick = st.session_state.get("free_lock")
        if left <= 0 and lock_pick:
            _ls = _fs.story(lock_pick, r)
            with st.container(key="free_lockbox", border=True):
                st.markdown(f"**무료 풀이 {FREE_MAX}개를 모두 보셨어요.**  \n"
                            f"'{_fs.chip_label(lock_pick)}' 풀이는 정식 풀이에서 자세히 풀어 드려요.")
                if _ls and _base:
                    st.markdown(f"[{_ls['label']} 신청하기]({_order_link(_ls['code'])})")

        rnd = st.session_state.setdefault("free_round", 0)
        pick = None
        for gi, (gtitle, gchips) in enumerate(_fs.CHIP_GROUPS):
            opts = [c for c in gchips if c not in done]
            if not opts:
                continue
            st.caption(gtitle)
            show = [("🔒 " + _fs.chip_label(o)) if left <= 0 else _fs.chip_label(o) for o in opts]
            with st.container(key=f"free_chips_row_{gi}"):
                _ck = f"free_chip_{gi}_{rnd}"
                if hasattr(st, "pills"):
                    _p = st.pills(gtitle, show, key=_ck, label_visibility="collapsed")
                else:
                    _p = st.radio(gtitle, show, index=None, horizontal=True, key=_ck, label_visibility="collapsed")
            if _p:
                _pl = _p.replace("🔒 ", "")
                pick = _fs.CHIP_FROM_LABEL.get(_pl, _pl)
        if pick:
            if left <= 0:
                st.session_state["free_lock"] = pick
            else:
                done.append(pick)
                st.session_state["free_new"] = len(done) - 1
                st.session_state.pop("free_lock", None)
            st.session_state["free_round"] = rnd + 1
            st.session_state["free_scroll"] = True
            st.rerun()

        if st.session_state.pop("free_scroll", False):
            import streamlit.components.v1 as _components
            _target = f".st-key-free_ans_{len(done) - 1}" if (left > 0 or not lock_pick) and done else ".st-key-free_lockbox"
            if left <= 0 and st.session_state.get("free_lock"):
                _target = ".st-key-free_lockbox"
            _components.html(
                "<script>setTimeout(function(){try{var d=window.parent.document;"
                f"var e=d.querySelector('{_target}');"
                "if(e){e.scrollIntoView({behavior:'smooth',block:'start'});}}catch(x){}},300);</script>", height=0)
        st.caption("풀이는 정해진 운명이 아니라, 나를 이해하고 방향을 살피는 참고 자료예요.")

        try:
            import pipeline_manager as _pm
            _add_url = _pm.KAKAO_CHANNEL_ADD_URL
            _order_url = _order_link("1-2") if _base else f"{_pm.BASE_URL}/?mode=order&product=1-2"
        except Exception:
            _add_url, _order_url = "", ""
        st.markdown("---")
        st.markdown("AI가 본 **기본 풀이**예요. 사주박사가 직접 검수하여 정성껏 풀어 드리는 정식 풀이는 "
                    "유료 상품으로, **평생 소장할 수 있게** 보내 드려요 💕")
        if _order_url:
            st.markdown(f"👉 [새해 운세 신청하러 가기]({_order_url})")
        st.markdown("아래 카카오톡 채널을 추가하면 **5,500원 쿠폰**을 보내 드려요. "
                    "친구를 소개하면 **소개한 분과 친구 모두 5,500원 쿠폰**을 받아요. "
                    "(친구가 신청서에 소개한 분 성함 또는 카톡 이름을 적어 주세요.)")
        if _add_url:
            st.markdown(f"💬 [카카오톡 채널 추가하기]({_add_url})")

    st.caption("입력하신 생년월일 등 개인정보와 대화내용은 다른 사람에게 공개되지 않고, 채널은 언제든 삭제할 수 있어요.")
