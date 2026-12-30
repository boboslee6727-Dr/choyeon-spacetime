# ==============================================================================
# engine.py (ver 90.70 - 상품별 정리판)
# ==============================================================================
import os
import streamlit as st
import math
import datetime as dt_mod
from datetime import datetime
import pytz
import ephem
import re
from korean_lunar_calendar import KoreanLunarCalendar

# ==============================================================================
# PART 0. 시스템 상수 · 한자/한글 변환 · 공용 유틸 (모든 상품 공통)
# ==============================================================================

K2H_GAN = {
    '갑':'甲', '甲':'甲', '을':'乙', '乙':'乙', 
    '병':'丙', '丙':'丙', '정':'丁', '丁':'丁', 
    '무':'戊', '戊':'戊', '기':'己', '己':'己', 
    '경':'庚', '庚':'庚', '신':'辛', '辛':'辛', 
    '임':'壬', '壬':'壬', '계':'癸', '癸':'癸'
}

K2H_JI = {
    '자':'子', '子':'子', '축':'丑', '丑':'丑', '인':'寅', '寅':'寅',
    '묘':'卯', '卯':'卯', '진':'辰', '辰':'辰', '사':'巳', '巳':'巳',
    '오':'午', '午':'午', '미':'未', '未':'未', '신':'申', '申':'申',
    '유':'酉', '酉':'酉', '술':'戌', '戌':'戌', '해':'亥', '亥':'亥'
}

GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]

JI  = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

JIJANGGAN = {
    '子': ['壬', '-', '癸'], '丑': ['癸', '辛', '己'], '寅': ['戊', '丙', '甲'],
    '卯': ['甲', '-', '乙'], '辰': ['乙', '癸', '戊'], '巳': ['戊', '庚', '丙'],
    '午': ['丙', '己', '丁'], '未': ['丁', '乙', '己'], '申': ['戊', '壬', '庚'],
    '酉': ['庚', '-', '辛'], '戌': ['辛', '丁', '戊'], '亥': ['戊', '甲', '壬']
}

_AM_GAN_HAP = {frozenset(x) for x in ["甲己", "乙庚", "丙辛", "丁壬", "戊癸"]}

def _has_amhap(a, b):
    """두 지지의 지장간(여기·중기·정기 전부) 속 천간끼리 합이 하나라도 있으면 True (암합)."""
    ga = [g for g in JIJANGGAN.get(a, []) if g != '-']
    gb = [g for g in JIJANGGAN.get(b, []) if g != '-']
    return any(frozenset((x, y)) in _AM_GAN_HAP for x in ga for y in gb)

def get_amyeonghap_list(gans, jjis):
    """암명합은 일주(일간+일지)만 본다. 임오·무자·정해·신사(본기합), 갑오·기해·계사(중기·여기합) 7개 일주.
    반환: [(지지칸 번호, 천간 글자, 천간 위치 이름, 지장간 글자), ...]"""
    out = []
    if len(gans) < 2 or len(jjis) < 2:
        return out
    g = _to_hanja(gans[1])
    jj = _to_hanja(jjis[1])
    if (g + jj) not in ("壬午", "戊子", "丁亥", "辛巳", "甲午", "己亥", "癸巳"):
        return out
    for x in [h for h in JIJANGGAN.get(jj, []) if h != '-']:
        if frozenset((g, x)) in _AM_GAN_HAP:
            out.append((1, g, "일", x))
    return out

def get_amyeonghap_cells(gans, jjis):
    """원국표용: 시·일·월·년 지지 칸마다 '丙(시)↔辛' 모양의 줄바꿈 문자열 4개."""
    lst = get_amyeonghap_list(gans, jjis)
    return ["<br>".join(f"{g}({lab})↔{x}" for ci2, g, lab, x in lst if ci2 == ci) or "-" for ci in range(4)]

def get_amyeonghap_facts(gans, jjis, ds=None):
    """풀이용 사실문. 일간·일지가 낀 것을 앞에 둔다."""
    _lab = ["시", "일", "월", "년"]
    lst = get_amyeonghap_list(gans, jjis)
    if not lst:
        return "(없음 — 글에 쓰지 말 것)"
    def _pri(t):
        ci, g, lab, x = t
        return (0 if lab == "일" else 1, 0 if ci == 1 else 1, ci)
    lines = []
    for ci, g, lab, x in sorted(lst, key=_pri):
        same = " (같은 기둥 안)" if _lab[ci] == lab else ""
        _ss = f"[{get_ss(ds, x)}]" if ds else ""
        lines.append(f"{lab}간 {g}과 {_lab[ci]}지 {jjis[ci]} 속 {x}{_ss}가 합{same}")
    return " / ".join(lines)

# 🚨 한자 간지 → 한글 발음 변환 (기존 K2H_GAN / K2H_JI 표를 거꾸로 재사용, 별도 표 관리 안 함)
_H2K_MAP = {}

for _k, _v in {**K2H_GAN, **K2H_JI}.items():
    if _k != _v:
        _H2K_MAP[_v] = _k

def get_han_reading(hanja_str):
    """한자 간지 문자열(예: '戊午')을 한글 발음(예: '무오')으로 변환"""
    return ''.join(_H2K_MAP.get(ch, ch) for ch in hanja_str)

def _to_hanja(char):
    if not char or char in ["?", " ", "-"]: return ""
    char = str(char).strip()
    return K2H_GAN.get(char, K2H_JI.get(char, char))

def _to_hanja_ji(char):
    if not char or char in ["?", " ", "-"]: return ""
    char = str(char).strip()
    return K2H_JI.get(char, K2H_GAN.get(char, char))

def extract_ganji(text):
    if not text: return ""
    return re.sub(r'[^가-힣一-龥]', '', text)

def get_oh_class(ganji):
    oh = get_color(ganji)
    return f"color-{oh}" if oh != '무' else ""

def get_master_system_prompt():
    return (
        "당신은 대한민국 최고의 정통 명리학이자 초연시공명리학 권위자 '초연 박사'입니다. "
        "주어진 사주 팩트 데이터에 근거하여 엄정하게 분석하십시오.\n\n"
        "🚨 [최고 엄수 규칙]: 어떠한 경우에도 텍스트에 색상을 입히지 마십시오! "
        "Streamlit 색상 마크다운이나 HTML 색상 태그 사용을 엄격히 금지합니다. "
        "오직 순수한 검정색 텍스트와 기본 기호만 사용하여 출력하십시오."
    )

# ==============================================================================
# PART 1. 공통 명리 코어 (1-x · 2-x · 3-x 모든 상품이 함께 쓰는 계산)
# ==============================================================================

# ---- 1-A. 만세력 · 절기 · 간지 계산 ----

def get_total_time_adjustment(dt):
    adj = -30
    if dt_mod.datetime(1954, 3, 21) <= dt <= dt_mod.datetime(1961, 8, 9, 23, 59): adj = 0
    si = [
        (dt_mod.datetime(1948,5,31), dt_mod.datetime(1948,9,22)),
        (dt_mod.datetime(1949,3,31), dt_mod.datetime(1949,9,30)),
        (dt_mod.datetime(1950,4,1), dt_mod.datetime(1950,9,10)),
        (dt_mod.datetime(1951,5,6), dt_mod.datetime(1951,9,9)),
        (dt_mod.datetime(1954,3,21), dt_mod.datetime(1954,5,5)),
        (dt_mod.datetime(1955,4,6), dt_mod.datetime(1955,9,22)),
        (dt_mod.datetime(1956,5,20), dt_mod.datetime(1956,9,30)),
        (dt_mod.datetime(1957,5,5), dt_mod.datetime(1957,9,22)),
        (dt_mod.datetime(1958,5,4), dt_mod.datetime(1958,9,21)),
        (dt_mod.datetime(1959,5,4), dt_mod.datetime(1959,9,20)),
        (dt_mod.datetime(1960,5,1), dt_mod.datetime(1960,9,18)),
        (dt_mod.datetime(1987,5,10,2), dt_mod.datetime(1987,10,11,3)),
        (dt_mod.datetime(1988,5,8,2), dt_mod.datetime(1988,10,9,3))
    ]
    for s, e in si:
        if s <= dt <= e: adj -= 60; break
    return adj

def lunar_to_solar(y, m, d, is_leap=False):
    """음력 날짜(y, m, d)를 양력(year, month, day)으로 변환"""
    klc = KoreanLunarCalendar()
    if klc.setLunarDate(y, m, d, is_leap):
        return klc.solarYear, klc.solarMonth, klc.solarDay
    return y, m, d  # 변환 실패 시 원본 반환 (안전장치)

def get_true_year_month_pillar(year, month, day, hour, minute):
    kst = pytz.timezone('Asia/Seoul')
    dt_kst = kst.localize(datetime(year, month, day, hour, minute))
    dt_utc = dt_kst.astimezone(pytz.utc)
 
    sun = ephem.Sun()
    _ed = ephem.Date(dt_utc)
    sun.compute(dt_utc, epoch=_ed)                          # 그 순간의 기준점으로 계산
    lon = math.degrees(ephem.Ecliptic(sun, epoch=_ed).lon) % 360.0
 
    actual_year = year
    if month <= 2 and lon < 315.0:
        actual_year -= 1
 
    year_idx = (actual_year - 1984) % 60
    y_gan_kor = GAN[year_idx % 10]
    y_ji_kor = JI[year_idx % 12]
 
    if 315 <= lon < 345: m_ji_idx = 2
    elif 345 <= lon or lon < 15: m_ji_idx = 3
    elif 15 <= lon < 45: m_ji_idx = 4
    elif 45 <= lon < 75: m_ji_idx = 5
    elif 75 <= lon < 105: m_ji_idx = 6
    elif 105 <= lon < 135: m_ji_idx = 7
    elif 135 <= lon < 165: m_ji_idx = 8
    elif 165 <= lon < 195: m_ji_idx = 9
    elif 195 <= lon < 225: m_ji_idx = 10
    elif 225 <= lon < 255: m_ji_idx = 11
    elif 255 <= lon < 285: m_ji_idx = 0
    elif 285 <= lon < 315: m_ji_idx = 1
 
    y_gan_idx = year_idx % 10
    start_month_gan_idx = ((y_gan_idx % 5) * 2 + 2) % 10
    m_offset = (m_ji_idx - 2) % 12
    m_gan_kor = GAN[(start_month_gan_idx + m_offset) % 10]
    m_ji_kor = JI[m_ji_idx]
 
    y_pillar = K2H_GAN[y_gan_kor] + K2H_JI[y_ji_kor]
    m_pillar = K2H_GAN[m_gan_kor] + K2H_JI[m_ji_kor]
 
    return y_pillar, m_pillar, lon

def get_ganji_from_date(y, m, d, is_lunar=False, is_leap=False):
    klc = KoreanLunarCalendar()
    if is_lunar:
        if not klc.setLunarDate(y, m, d, is_leap): return "?", "?", "?"
    else:
        if not klc.setSolarDate(y, m, d): return "?", "?", "?"
 
    gapja_str = klc.getChineseGapJaString()
    parts = gapja_str.split()
    if len(parts) < 3: return "?", "?", "?"
    return parts[0][:2], parts[1][:2], parts[2][:2]

def get_time_ganji(day_gan, time_str, dt_obj=None):
    if "시간 모름" in time_str: return "?", "?"
    if dt_obj:
        adj_mins = get_total_time_adjustment(dt_obj)
        dt_obj += dt_mod.timedelta(minutes=adj_mins)
 
    target_ji, t_idx = "子", 0
    if "朝子" in time_str or "夜子" in time_str: target_ji, t_idx = "子", 0
    else:
        for j in list(JI):
            if j in time_str: target_ji, t_idx = j, list(JI).index(j); break
    start_gan_idx = {"甲":0,"己":0,"乙":2,"庚":2,"丙":4,"辛":4,"丁":6,"壬":6,"戊":8,"癸":8}.get(day_gan, 0)
    return list(GAN)[(start_gan_idx + t_idx) % 10], target_ji

def _get_term_day(y, m):
    """해당 월의 절입일(월주가 바뀌는 날)을 찾아 반환"""
    _, p1, _ = get_true_year_month_pillar(y, m, 1, 12, 0)
    for d in range(2, 12):
        _, pd, _ = get_true_year_month_pillar(y, m, d, 23, 59)
        if pd != p1:
            return d, pd
    return 5, p1

def _true_term_day(y, m):
    """그 달의 절입일(일)을 정밀 월주 계산으로 찾습니다. 실패하면 기존 _get_term_day로 대신합니다."""
    try:
        _, p_end, _ = get_true_year_month_pillar(y, m, 28, 12, 0)   # 절입 이후의 월주
        for d in range(1, 16):
            _, p, _ = get_true_year_month_pillar(y, m, d, 23, 59)   # 그날 자정 직전의 월주
            if p == p_end:
                return d
    except Exception:
        pass
    return _get_term_day(y, m)[0]

def get_seun_half_periods(target_year):
    y = int(target_year)
    try:
        ipchun = _true_term_day(y, 2)          # 올해 입춘 날짜(일)
        ipchu = _true_term_day(y, 8)           # 올해 입추 날짜(일)
        ipchun_next = _true_term_day(y + 1, 2) # 다음 해 입춘 날짜(일)
        end1 = dt_mod.date(y, 8, ipchu) - dt_mod.timedelta(days=1)
        end2 = dt_mod.date(y + 1, 2, ipchun_next) - dt_mod.timedelta(days=1)
        return (
            f"{y}년 2월 {ipchun}일(입춘) ~ {end1.year}년 {end1.month}월 {end1.day}일(입추 전날)",
            f"{y}년 8월 {ipchu}일(입추) ~ {end2.year}년 {end2.month}월 {end2.day}일(입춘 전날)",
        )
    except Exception:
        return f"{y}년 2월 4일(입춘) ~ {y}년 8월 6일(입추 전날)", f"{y}년 8월 7일(입추) ~ {y+1}년 2월 3일(입춘 전날)"

def get_jeolgi_month_no(d):
    """날짜(d)가 속한 절기월의 월 번호를 돌려줍니다. 예) 11월 4일 → 10 (입동 11월 7일 전이라 아직 한로월·무술월)
    절입일 당일부터 새 달로 칩니다. 1월 1~4일처럼 전년도 12월 절기월에 걸리는 날은 그대로 둡니다."""
    try:
        if d.month == 1:
            return 1
        if d.day < _true_term_day(d.year, d.month):
            return d.month - 1
    except Exception:
        pass
    return d.month

def get_wolun_tail_fact(ds, db, tail_g, tail_j, sewun_che):
    """양력 달의 첫머리(전달 절기월의 끝자락) 구간의 월운 체용 키워드를 만듭니다.
    끝자락은 전달 절기월의 후반기(지지 기준)이므로 전달 월지의 체를 씁니다. sewun_che는 현재 세운의 활성 체."""
    ilju_lower_group = get_group_ss(get_ss(ds, db))
    che = get_group_ss(get_ss(ds, tail_j))
    yong = get_execution_yong(che, ilju_lower_group)
    kw = get_matrix_keyword(sewun_che, yong)
    return f"- [전달 끝자락 월운 {tail_g}{tail_j}: 체(후반기/지지) {che} + 실행({yong}) ➔ 키워드: [{kw}]]"

def get_wolun_calendar_periods(target_year, target_month):
    """양력 한 달을 절기에 맞춰 세 구간으로 나눕니다.
    ① 전달 절기월의 끝자락(1일 ~ 이번 달 절입 전날) ② 상반기(절입 ~ 중기 전날) ③ 후반기(중기 ~ 말일)
    돌려주는 값: (끝자락, 상반기, 후반기). 끝자락이 없는 달(절입이 1일)은 끝자락이 빈 글자("")입니다."""
    y = int(target_year)
    m = int(target_month)
    JUL = {1: "소한", 2: "입춘", 3: "경칩", 4: "청명", 5: "입하", 6: "망종", 7: "소서", 8: "입추", 9: "백로", 10: "한로", 11: "입동", 12: "대설"}
    JUNG = {1: "대한", 2: "우수", 3: "춘분", 4: "곡우", 5: "소만", 6: "하지", 7: "대서", 8: "처서", 9: "추분", 10: "상강", 11: "소설", 12: "동지"}
    last_day = (dt_mod.date(y + (m == 12), m % 12 + 1, 1) - dt_mod.timedelta(days=1)).day
    jul_day = _true_term_day(y, m)
    jung_day = jul_day + 15
    tail = ""
    if jul_day > 1:
        tail = f"{y}년 {m:02d}월 01일 ~ {y}년 {m:02d}월 {jul_day-1:02d}일({JUL[m]} 전날)"
    first = f"{y}년 {m:02d}월 {jul_day:02d}일({JUL[m]}) ~ {y}년 {m:02d}월 {jung_day-1:02d}일({JUNG[m]} 전날)"
    # 후반기는 달력의 월말이 아니라 다음 절입 전날까지 (절기월 기준)
    _ny, _nm = (y + (m == 12), m % 12 + 1)
    _end = dt_mod.date(_ny, _nm, _true_term_day(_ny, _nm)) - dt_mod.timedelta(days=1)
    second = f"{y}년 {m:02d}월 {jung_day:02d}일({JUNG[m]}) ~ {_end.year}년 {_end.month:02d}월 {_end.day:02d}일({JUL[_nm]} 전날)"
    return tail, first, second

def get_wolun_half_periods(target_year, target_month):
    y = int(target_year)
    m = int(target_month)
    next_m = m + 1 if m < 12 else 1
    next_y = y if m < 12 else y + 1
    JUL = {1: "소한", 2: "입춘", 3: "경칩", 4: "청명", 5: "입하", 6: "망종", 7: "소서", 8: "입추", 9: "백로", 10: "한로", 11: "입동", 12: "대설"}
    JUNG = {1: "대한", 2: "우수", 3: "춘분", 4: "곡우", 5: "소만", 6: "하지", 7: "대서", 8: "처서", 9: "추분", 10: "상강", 11: "소설", 12: "동지"}
    try:
        jul_day = _true_term_day(y, m)                 # 이달 절입일(일)
        next_jul_day = _true_term_day(next_y, next_m)  # 다음 달 절입일(일)
        jung_day = jul_day + 15                          # 중기 (엔진의 전·후반기 판정과 같은 기준)
        end2 = dt_mod.date(next_y, next_m, next_jul_day) - dt_mod.timedelta(days=1)
        return (
            f"{y}년 {m:02d}월 {jul_day:02d}일({JUL[m]}) ~ {y}년 {m:02d}월 {jung_day-1:02d}일({JUNG[m]} 전날)",
            f"{y}년 {m:02d}월 {jung_day:02d}일({JUNG[m]}) ~ {end2.year}년 {end2.month:02d}월 {end2.day:02d}일({JUL[next_m]} 전날)",
        )
    except Exception:
        terms_map = {1: (5, 20), 2: (4, 19), 3: (6, 21), 4: (5, 20), 5: (5, 21), 6: (6, 21), 7: (7, 23), 8: (7, 23), 9: (8, 23), 10: (8, 23), 11: (7, 22), 12: (7, 22)}
        jul_day, jung_day = terms_map.get(m, (5, 20))
        next_jul_day = terms_map.get(next_m, (5, 20))[0]
        return f"{y}년 {m:02d}월 {jul_day:02d}일 ~ {y}년 {m:02d}월 {jung_day-1:02d}일", f"{y}년 {m:02d}월 {jung_day:02d}일 ~ {next_y}년 {next_m:02d}월 {next_jul_day-1:02d}일"

# ---- 1-B. 십성 · 12운성 · 12신살 · 삼재 ----

def get_ilji_fact(db):
    """신청자 일지를 '거대한 강물인 해수(亥水)'처럼 쉬운 말로 (일주 형상 문구의 땅 글자 그림 + 한글 이름)"""
    _IMG = {"子": "검은 연못", "丑": "버드나무 언덕", "寅": "넓은 들판", "卯": "옥 같이 아름다운 숲", "辰": "우거진 늪지", "巳": "커다란 역", "午": "봉화대", "未": "아름다운 화원", "申": "대도시", "酉": "사찰의 종", "戌": "불 태우는 근원", "亥": "거대한 강물"}
    _HG = {"子": "자수", "丑": "축토", "寅": "인목", "卯": "묘목", "辰": "진토", "巳": "사화", "午": "오화", "未": "미토", "申": "신금", "酉": "유금", "戌": "술토", "亥": "해수"}
    _OH = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火", "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水"}
    h = _to_hanja(db)
    if h not in _IMG:
        return ""
    return f"{_IMG[h]}인 {_HG[h]}({h}{_OH[h]})"

def get_ilgan_fact(ds):
    """신청자 일간을 '봄비와 같은 계수(癸水)'처럼 쉬운 말로 (자평명리 요약정리 표의 자의형상)"""
    _MS = {"甲": "천둥번개", "乙": "바람", "丙": "태양", "丁": "별", "戊": "노을", "己": "구름", "庚": "달", "辛": "서리", "壬": "가을비", "癸": "봄비"}
    _HG = {"甲": "갑", "乙": "을", "丙": "병", "丁": "정", "戊": "무", "己": "기", "庚": "경", "辛": "신", "壬": "임", "癸": "계"}
    _OH = {"목": "木", "화": "火", "토": "土", "금": "金", "수": "水"}
    h = _to_hanja(ds)
    if h not in _MS:
        return ""
    ms = _MS[h]
    jo = "과" if (ord(ms[-1]) - 0xAC00) % 28 else "와"
    o = get_color(h)
    return f"{ms}{jo} 같은 {_HG[h]}{o}({h}{_OH[o]})"

def get_gosin_gwasook_wonguk_fact(ds, db, jjis, gender):
    """원국에 고신(남)·과숙(여) 글자가 있는지 보는 사실문(신살명리학: 일지 방합 기준). jjis=[시,일,월,연]. 없으면 빈 문자열."""
    try:
        is_m = str(gender).startswith("남")
        ds_h = _to_hanja(ds)
        J = [_to_hanja_ji(x) for x in jjis]
        my_ji, my_nm = get_goshin_gwasook_ji(db, "남성" if is_m else "여성")
        other_ji, other_nm = get_goshin_gwasook_ji(db, "여성" if is_m else "남성")
        if not my_ji:
            return ""
        names = ["시지", "일지", "월지", "연지"]
        out, mixed = [], False
        for i in (0, 2, 3):
            j = J[i]
            if j in ("-", "?", "", " "):
                continue
            if other_ji and j == other_ji:
                mixed = True
            if j != my_ji:
                continue
            ss, us = get_ss(ds_h, j), get_unsung(ds_h, j)
            ln = f"{names[i]}에 {my_nm}({j})이 있음(십성 {ss}, 12운성 {us})"
            if is_m and ss in ("비견", "겁재", "편인", "정인"):
                ln += " → 비겁·인성이 고신이면 결혼이 늦어지거나 해로가 어려운 흐름"
            elif is_m and ss in ("편재", "정재") and us in ("사", "절"):
                ln += " → 재성이 사·절에 놓인 고신이면 결혼이 어려운 흐름"
            elif (not is_m) and ss in ("편관", "정관") and us in ("사", "절"):
                ln += " → 관성이 사·절에 놓인 과숙이면 해로가 어려운 흐름"
            out.append(ln)
        if not out:
            return ""
        if mixed:
            out.append(f"{other_nm}({other_ji})도 함께 있어 부모·형제 인연이 엷고 만혼하거나 생리사별을 겪기 쉬운 흐름(부부가 각각 이 살을 가졌다면 서로 아껴 무방)")
        out.append(f"{my_nm}은 부부·육친 인연이 엷고 외로움을 타기 쉬운 기운이며 남을 돕는 활인·봉사·종교의 일에 마음을 두면 흉이 줄어듦")
        return " / ".join(out)
    except Exception:
        return ""


def get_ilgwi_fact(ds, db, hb, jjis):
    """일귀(日貴): 일주 자체가 천을귀인인 丁酉·丁亥·癸卯·癸巳의 사실문. 시지가 주귀(巳午未시)·야귀(亥子丑시) 조건에 맞고
    원국 지지에 충·형·해·파가 없으면 '귀함이 더해짐'을 덧붙인다. 해당 일주가 아니면 빈 문자열."""
    try:
        gj = _to_hanja(ds) + _to_hanja_ji(db)
        kind = {"丁酉": "夜", "丁亥": "夜", "癸卯": "晝", "癸巳": "晝"}.get(gj)
        if not kind:
            return ""
        base = f"일귀(日貴): 태어난 날의 일주({gj}) 자체가 천을귀인임. 내가 선 바탕이 곧 귀인의 바탕이라서 후원성이 강하고, 어려울 때 뜻밖의 도움(천우신조)이 따르는 길한 기운"
        J = [_to_hanja_ji(x) for x in jjis if x not in ("-", "?", "", " ", None)]
        h = _to_hanja_ji(hb) if hb not in ("-", "?", "", " ", None) else ""
        if not h:
            return base + " / 태어난 시간을 몰라 주귀·야귀는 말하지 않음"
        ok_time = (h in "巳午未") if kind == "晝" else (h in "亥子丑")
        broken = False
        for i in range(len(J)):
            for k in range(i + 1, len(J)):
                pr = {J[i], J[k]}
                if J[i] != J[k] and any(pr in tbl for tbl in (_GM_CH, _GM_HYUNG, _GM_HAE, _GM_PA)):
                    broken = True
        nm = "주귀(낮에 태어난 귀인)" if kind == "晝" else "야귀(밤에 태어난 귀인)"
        if ok_time and not broken:
            return base + f" / 태어난 시({h}시)가 {nm} 조건에 맞고 원국에 충·형·해·파가 없어 귀함이 한층 더해짐"
        return base + " / 주귀·야귀 조건(태어난 시간, 원국의 충·형·해·파 없음)에 맞지 않으므로 주귀·야귀는 말하지 않고 일귀만 설명"
    except Exception:
        return ""

def get_color(c):
    c = _to_hanja(c)
    if not c: return "무"   # 빈 글자('?', 공백, '-')는 오행 없음 (빈 글자를 목으로 세던 오류 방지)
    if c in "甲乙寅卯": return "목"
    if c in "丙丁巳午": return "화"
    if c in "戊己辰戌丑未": return "토"
    if c in "庚辛申酉": return "금"
    if c in "壬癸亥子": return "수"
    return "무"

def get_ss(dg, tc):
    dg, tc = _to_hanja(dg), _to_hanja(tc)
    if tc in ["?", " ", "-"]: return "-"
    rels = {
        '甲':{'甲':'비견','乙':'겁재','丙':'식신','丁':'상관','戊':'편재','己':'정재','庚':'편관','辛':'정관','壬':'편인','癸':'정인','寅':'비견','卯':'겁재','巳':'식신','午':'상관','辰':'편재','戌':'편재','丑':'정재','未':'정재','申':'편관','酉':'정관','亥':'편인','子':'정인'},
        '乙':{'乙':'비견','甲':'겁재','丁':'식신','丙':'상관','己':'편재','戊':'정재','辛':'편관','庚':'정관','癸':'편인','壬':'정인','卯':'비견','寅':'겁재','午':'식신','巳':'상관','丑':'편재','未':'편재','辰':'정재','戌':'정재','酉':'편관','申':'정관','子':'편인','亥':'정인'},
        '丙':{'丙':'비견','丁':'겁재','戊':'식신','己':'상관','庚':'편재','辛':'정재','壬':'편관','癸':'정관','甲':'편인','乙':'정인','巳':'비견','午':'겁재','辰':'식신','戌':'식신','未':'상관','丑':'상관','申':'편재','酉':'정재','亥':'편관','子':'정관','寅':'편인','卯':'정인'},
        '丁':{'丁':'비견','丙':'겁재','己':'식신','戊':'상관','辛':'편재','庚':'정재','癸':'편관','壬':'정관','乙':'편인','甲':'정인','午':'비견','巳':'겁재','未':'식신','丑':'식신','辰':'상관','戌':'상관','酉':'편재','申':'정재','子':'편관','亥':'정관','卯':'편인','寅':'정인'},
        '戊':{'戊':'비견','己':'겁재','庚':'식신','辛':'상관','壬':'편재','癸':'정재','甲':'편관','乙':'정관','丙':'편인','丁':'정인','辰':'비견','戌':'비견','丑':'겁재','未':'겁재','申':'식신','酉':'상관','亥':'편재','子':'정재','寅':'편관','卯':'정관','巳':'편인','午':'정인'},
        '己':{'己':'비견','戊':'겁재','辛':'식신','庚':'상관','癸':'편재','壬':'정재','乙':'편관','甲':'정관','丁':'편인','丙':'정인','丑':'비견','未':'비견','辰':'겁재','戌':'겁재','酉':'식신','申':'상관','子':'편재','亥':'정재','卯':'편관','寅':'정관','午':'편인','巳':'정인'},
        '庚':{'庚':'비견','辛':'겁재','壬':'식신','癸':'상관','甲':'편재','乙':'정재','丙':'편관','丁':'정관','戊':'편인','己':'정인','申':'비견','酉':'겁재','亥':'식신','子':'상관','寅':'편재','卯':'정재','巳':'편관','午':'정관','辰':'편인','戌':'편인','丑':'정인','未':'정인'},
        '辛':{'辛':'비견','庚':'겁재','癸':'식신','壬':'상관','乙':'편재','甲':'정재','丁':'편관','丙':'정관','己':'편인','戊':'정인','酉':'비견','申':'겁재','子':'식신','亥':'상관','卯':'편재','寅':'정재','午':'편관','巳':'정관','未':'편인','丑':'편인','辰':'정인','戌':'정인'},
        '壬':{'壬':'비견','癸':'겁재','甲':'식신','乙':'상관','丙':'편재','丁':'정재','戊':'편관','己':'정관','庚':'편인','辛':'정인','亥':'비견','子':'겁재','寅':'식신','卯':'상관','巳':'편재','午':'정재','辰':'편관','戌':'편관','丑':'정관','未':'정관','申':'편인','酉':'정인'},
        '癸':{'癸':'비견','壬':'겁재','乙':'식신','甲':'상관','丁':'편재','丙':'정재','己':'편관','戊':'정관','辛':'편인','庚':'정인','子':'비견','亥':'겁재','卯':'식신','寅':'상관','午':'편재','巳':'정재','未':'편관','丑':'편관','戌':'정관','辰':'정관','酉':'편인','申':'정인'}
    }
    return rels.get(dg, {}).get(tc, "-")

def get_unsung(dg, ji):
    dg_h = _to_hanja(dg)
    ji_h = _to_hanja(ji)
    if not dg_h or not ji_h: return "-"
    table = {
        '甲': "亥子丑寅卯辰巳午未申酉戌", '丙': "寅卯辰巳午未申酉戌亥子丑",
        '戊': "寅卯辰巳午未申酉戌亥子丑", '庚': "巳午未申酉戌亥子丑寅卯辰",
        '壬': "申酉戌亥子丑寅卯辰巳午未", '乙': "午巳辰卯寅丑子亥戌酉申未",
        '丁': "酉申未午巳辰卯寅丑子亥戌", '己': "酉申未午巳辰卯寅丑子亥戌",
        '辛': "子亥戌酉申未午巳辰卯寅丑", '癸': "卯寅丑子亥戌酉申未午巳辰"
    }
    idx = table.get(dg_h, "").find(ji_h)
    if idx != -1:
        return ["장생", "목욕", "관대", "건록", "제왕", "쇠", "병", "사", "묘", "절", "태", "양"][idx]
    return "-"

def get_12_shinsal(base_ji, target_ji):
    b_h = _to_hanja_ji(base_ji)
    t_h = _to_hanja_ji(target_ji)
    if not b_h or not t_h: return "-"
    jis = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
    if b_h not in jis or t_h not in jis: return "-"
    samhap_geob_map = {'申':'巳', '子':'巳', '辰':'巳', '寅':'亥', '午':'亥', '戌':'亥', '巳':'寅', '酉':'寅', '丑':'寅', '亥':'申', '卯':'申', '未':'申'}
    geob_start_ji = samhap_geob_map.get(b_h, "")
    if not geob_start_ji: return "-"
    start_idx = jis.index(geob_start_ji)
    target_idx = jis.index(t_h)
    diff = (target_idx - start_idx) % 12
    return ["겁살", "재살", "천살", "지살", "년살", "월살", "망신살", "장성살", "반안살", "역마살", "육해살", "화개살"][diff]

def get_dual_12_shinsal(yb, db, target_ji):
    try:
        y_shinsal = get_12_shinsal(yb, target_ji)
        d_shinsal = get_12_shinsal(db, target_ji)
        if not y_shinsal or y_shinsal == "-": y_shinsal = "-"
        if not d_shinsal or d_shinsal == "-": d_shinsal = "-"
        if y_shinsal == "-" and d_shinsal == "-": return "-"
        if y_shinsal == d_shinsal: return f"{y_shinsal}"
        else: return f"{y_shinsal} ({d_shinsal})"
    except: return "-"

def get_all_dual_12_shinsal(yb, db, target_list):
    try: return [get_dual_12_shinsal(yb, db, j) for j in target_list]
    except: return ["-"] * len(target_list) if target_list else ["-", "-", "-", "-"]

def get_all_12_shinsal(yb, mb, db, hb):
    try:
        results = [get_12_shinsal(yb, yb), get_12_shinsal(yb, mb), get_12_shinsal(yb, db), get_12_shinsal(yb, hb)]
        return ", ".join(results)
    except: return "년지 기준 12신살 풀이 완료"

def get_12_shinsal_fact_str(yb, db, jjis, dw_j=None, sewun_j=None, wolun_j=None, ilun_j=None):
    """년지 기준·일지 기준 12신살을 원국 4기둥과 대운·세운·월운·일운 지지에 대해 팩트 문자열로 만든다."""
    def _ok(j):
        return j not in (None, "", "?", "-", " ")
    names = ["시지", "일지", "월지", "년지"]
    parts = []
    for n, j in zip(names, jjis):
        if _ok(j):
            parts.append(f"원국 {n}({_to_hanja_ji(j)}): 년지기준 {get_12_shinsal(yb, j)} / 일지기준 {get_12_shinsal(db, j)}")
    for label, j in [("대운", dw_j), ("세운", sewun_j), ("월운", wolun_j), ("일운", ilun_j)]:
        if _ok(j):
            parts.append(f"{label} 지지({_to_hanja_ji(j)}): 년지기준 {get_12_shinsal(yb, j)} / 일지기준 {get_12_shinsal(db, j)}")
    return " / ".join(parts) if parts else "12신살 정보 없음"

# ─────────────────────────────────────────────────────────────
# 12신살 사전 · 동주포태(욕·묘·절·사) 전용 규칙  (신살명리학 기준, 일지 기준이 주)
# ─────────────────────────────────────────────────────────────
_S12_BOOK = {
    '겁살': {
        '뜻': "내 것을 지키려다 오히려 빼앗기거나 일에 휘말리기 쉬운 기운. 욕심을 줄이고 신중하게 움직이면 손해를 막을 수 있음",
        '기둥': {'년': "성장기 객지살이나 살림의 어려움을 겪었을 수 있음", '월': "부모·형제와 정이 얇을 수 있고 건강 관리가 중요함", '시': "자식 일이나 말년의 건강·살림을 미리 준비해 두면 좋음"},
        '십성': {'비겁': "형제·동료와 인연이 엷을 수 있고, 동업과 지나친 욕심은 조심", '식상': "하는 일이 막히거나, 실속 없이 넓히면 힘들어질 수 있음. 건강도 챙길 것", '재성': "{재} 일이나 돈 문제에서 손해·속임을 조심", '관성': "직업 변화가 많고 {관}에 신경 쓸 일이 생길 수 있음. 구설 조심", '인성': "부모와 떨어져 지내거나 계약·문서에서 불리할 수 있으니 서명 전에 꼼꼼히 확인"},
        '행운': "씀씀이가 커지거나 투기·도박성 투자에 끌리기 쉬운 때. 절제하고, 증개축·계약은 절차를 지켜 처리. 주도권 다툼은 한 발 물러서면 편안함",
    },
    '재살': {
        '뜻': "일이 꼬이거나 구설·다툼에 얽히기 쉬운 기운(수옥살). 서두르지 않고 말과 문서를 조심하면 무난함",
        '기둥': {'년': "성장기 건강이 약했거나 이곳저곳 옮겨 다닌 흔적", '월': "부모·형제와 정이 얇고 종교·정신세계에 관심이 생길 수 있음", '시': "마음고생은 있어도 재물 복은 따르는 편"},
        '십성': {'비겁': "동료·친지와 거리가 생기기 쉬움", '식상': "겉과 속이 달라 일이 잘 안 풀릴 수 있으니 말과 행동을 맞추면 좋음", '재성': "{재} 문제로 재물 손실이나 이성 문제를 조심", '관성': "{관}이나 직장 일로 힘든 일이 생길 수 있고, 서두르면 일이 깨질 수 있음", '인성': "부모 걱정, 학업·문서 일이 순탄치 않을 수 있어 생활 기반을 다지는 것이 좋음"},
        '행운': "남의 기운에 눌리거나 분실·실수가 생기기 쉬운 때. 반면 공부·시험·치장에는 유리한 힘이 있음. 끝무렵에는 방심하지 말 것",
    },
    '천살': {
        '뜻': "하늘이 시험하듯 뜻밖의 일이 닥치기 쉬운 기운. 자존심을 낮추고 베풀면 오히려 도움을 얻음",
        '기둥': {'년': "조상 덕이 약하다고 느끼거나 외로움·소극적인 마음이 있을 수 있음", '월': "가족 사이 마음이 맞지 않거나 건강을 살필 일이 있고, 배우자의 뜻밖의 행동이 있을 수 있음", '시': "일이 매듭지어지지 않고 말이 많아질 수 있어 말년에 베풀며 지내면 도움을 받음"},
        '십성': {'비겁': "잘난 체·자만을 낮추면 좋음", '식상': "반항심·구설이 있고 시작은 좋으나 끝이 약할 수 있음", '재성': "애는 많이 쓰는데 실속이 적을 수 있어 쓰임새를 점검하면 좋음", '관성': "직장·주거 이동, 신경이 예민해지는 일(두통 등)에 유의", '인성': "의식주가 불안하게 느껴지고 감정 기복이 있을 수 있음"},
        '행운': "문서 계약·매매는 서두르지 말 것. 자존심이 세져 남 밑에서 일하기 힘들 수 있고, 직업·신앙의 변화가 올 수 있는 때",
    },
    '지살': {
        '뜻': "새로운 일을 처음 시작하는 기운(시작살). 이동·이사·해외와 인연이 있고, 움직일수록 길이 열림",
        '기둥': {'년': "일찍 타향에서 자수성가하나 부모와 떨어질 수 있음", '월': "이동이 잦고 {배우}와 마음이 어긋날 때가 있으며 사고에 조심", '일': "재능에 비해 결과가 늦게 보일 수 있고, 먼 곳이나 이동이 많은 일과 인연이 있음. 일지가 寅申巳亥이면 한 번 바닥을 친 뒤 크게 일어나는 흐름", '시': "부모·형제와 인연이 엷으나 말년에 귀한 결실을 얻는 흐름"},
        '십성': {'비겁': "친인척·동료의 자본으로 사업, 일찍 고향을 떠남", '식상': "바쁜 데 돈은 안 되는 일이 많을 수 있음", '재성': "재물에 대한 집착이 강하나 뜻대로 되기 어려울 수 있음", '관성': "먼 곳 사업·무역·직장 이동으로 재물을 얻는 흐름", '인성': "참견이 많고 씀씀이가 커질 수 있으며 방랑 기질이 있음. 편인이면 아이디어가 뛰어남"},
        '행운': "이사·여행·이동의 일이 생기는 때. 일지와 같은 해에는 반복되는 일이 생기고, 충이 오면 이동 중 사고를 조심",
    },
    '년살': {
        '뜻': "매력과 인기, 사람을 끄는 기운(도화살). 표현력과 예술 감각이 좋고, 사람 관계 속에서 빛남",
        '기둥': {'년': "이성운이 좋고 일찍 인연이 닿는 경우가 많음", '월': "활동적이고 명랑하나 부모 덕은 약할 수 있음", '시': "나이 들어서도 적극적이고 멋진 삶을 추구함"},
        '십성': {'비겁': "감정을 거침없이 드러내는 경향", '식상': "예능·표현·감성 분야 재능이 뛰어남", '재성': "{재} 덕이 있고 사람을 상대하는 사업에 인연", '관성': "편관이면 이성에 대한 관심이 큼, 정관이면 반듯하고 단정함", '인성': "정인은 반듯하고 단정함, 편인은 호기심이 지나쳐 관계에서 조심할 일이 생길 수 있음"},
        '행운': "사람 만남과 인기가 늘고 소비도 늘어나는 때. 전문 분야는 이름이 알려지기 좋고, 결과가 더디더라도 참고 견디면 기회가 옴",
    },
    '월살': {
        '뜻': "앞길이 잘 안 보여 답답하고 일이 더디게 풀리는 기운(고초살). 기도·공부·봉사 같은 마음 닦는 일로 길을 찾으면 좋음",
        '기둥': {'년': "윗대에 어려움이 있었음을 뜻함", '월': "부모·형제와 인연이 엷고 일이 더디게 풀리는 흐름", '시': "자식 문제로 마음고생이 있다가 자식은 잘 풀림"},
        '십성': {},
        '행운': "일의 진척이 느리고 마음이 답답한 때. 심리·역사·종교·철학 같은 본원 공부나 남을 돕는 일로 풀어가면 좋음",
    },
    '망신살': {
        '뜻': "숨기고 싶던 일이 드러나 체면이 상하기 쉬운 기운. 평소 미뤄 둔 일을 이때 정리하면 오히려 얻음이 있음",
        '기둥': {'년': "일찍 변화가 많고 일찍 고향을 떠남", '월': "몸이 약해지기 쉽고 대인관계에 신경 써야 함", '시': "자식 일과 말년의 살림에 신경 쓸 일이 있음"},
        '십성': {'비겁': "형제·동료 때문에 마음 상할 일이 있을 수 있음", '식상': "남명은 가까운 사람 사이, 여명은 자식 일로 체면 상할 일을 조심", '재성': "{재} 때문에 체면이나 재물에 신경 쓸 일이 생길 수 있음", '관성': "{관}·사회적 명예와 관련해 마음 쓸 일이 생길 수 있음", '인성': "어머니와 관련해 신경 쓸 일이 생길 수 있음"},
        '행운': "속마음이 드러나기 쉬운 때. 뜻밖의 돈이 들어오기도 하고, 만남은 짧고 이별이 길 수 있음. 새 이성·부하 인연은 다툼에 주의",
    },
    '장성살': {
        '뜻': "가장 힘이 오르는 기운. 앞에서 이끄는 역할을 맡기 쉽고 일을 키우는 힘이 있음. 다만 분위기를 몰고 가려는 마음은 내려놓을 것",
        '기둥': {'년': "윗대가 힘 있는 집안이었음을 뜻함", '월': "객지에서 성공하나 부모·형제 덕은 약함", '시': "남의 도움 없이 자수성가하며, 본인과 자손이 크게 성공할 흐름"},
        '십성': {},
        '행운': "승진·승급 등 길한 일이 있는 때. 지살과 합하면 더욱 좋고, 화개와 합하면 차분히 가라앉음",
    },
    '반안살': {
        '뜻': "말 위의 안장처럼 안정되고 반듯한 기운. 성공·출세·번영의 힘이며 귀인의 도움이 따름",
        '기둥': {'년': "특별한 명문이 아니라면 평범하고 무난한 집안", '월': "마음이 온화하고 스스로 일어서는 운", '시': "부귀의 길함이 있고 자식이 현달함. 일지와 시지가 이 조건이면 글재주가 뛰어남(조건에 쓰인 어려운 용어는 글에 쓰지 말고 '글재주가 뛰어난 면'만 말할 것)"},
        '십성': {},
        '행운': "하늘이 돕듯 어려운 일도 잘 풀리고, 학생은 진학·직장인은 승진·사업자는 기반이 마련됨. 다만 새 사업 확장보다 지키는 것이 이로움",
    },
    '역마살': {
        '뜻': "움직이고 옮겨 다니는 기운. 이동·이사·유학·해외·출장과 인연이 있고, 움직이는 일에서 기회가 옴",
        '기둥': {'년': "일찍 고향을 떠나 먼 곳에서 공부하거나 객지 경험이 많음", '월': "후원을 받아 재물을 빨리 이루고 먼 곳과 인연", '시': "직장·주거 이동이 많고 속세의 얽매임을 벗어나려는 마음이 있음"},
        '십성': {'비겁': "자수성가형, 일찍 고향을 떠나고 감정 기복이 있을 수 있음", '식상': "박학다식하고 능수능란하며 사람들의 관심을 모음", '재성': "이재 능력이 뛰어나고 먼 곳 인연이 있으나 {배우}와 거리가 생길 수 있음", '관성': "직장·주거 이동, 권력과 거리가 있고 체면을 중시함", '인성': "학문을 좇아 이동이 많고 윗사람 덕은 약할 수 있음"},
        '행운': "이사·이동·여행·출장이 많은 때. 일지와 같은 해에는 움직임이 더 커지고 새로운 세계로 나아가는 계기가 됨",
    },
    '육해살': {
        '뜻': "마음이 가라앉고 일이 막히는 느낌이 들기 쉬운 기운. 서두르지 않고 사람 사이를 살피면 무난함",
        '기둥': {'년': "부모의 보살핌이 부족한 가운데 스스로 공부한 흔적", '월': "신앙심이 깊은 배우자와 인연이 있고 성격이 급함", '시': "분주한데 얻는 것이 적다고 느끼기 쉬움"},
        '십성': {},
        '행운': "이유 없이 마음이 가라앉고 의욕이 처지기 쉬운 때. 여명은 친정·시댁 일에 마음 쓸 일이 있을 수 있음. 도화(년살) 운과 겹치면 오히려 길함",
    },
    '화개살': {
        '뜻': "마음을 안으로 모아 연구·종교·예술·학문에 몰두하는 기운. 겉은 조용하나 속이 깊고, 다시 일어서는 힘(재생)이 있음",
        '기둥': {'년': "부모와 인연이 엷고 홀로 서는 힘이 강함", '월': "형제 덕은 약하나 본인은 크게 발복하는 바탕", '일': "스스로 일어서고 종교·정신세계에 마음이 감", '시': "연구·기술의 결실로 재물 복을 얻고 말년이 편안함"},
        '십성': {'비겁': "자기 세계가 강하고 자유로운 성향", '식상': "능수능란하고 호기심이 많으나 바쁘고 허무감도 올 수 있음", '재성': "재물에 알뜰하고 이해타산이 밝음", '관성': "공명심은 있으나 우유부단·약속 지키기에 신경 쓸 것", '인성': "은둔·신비·종교·학문에 깊이 들어감"},
        '행운': "멈췄던 일이 다시 풀리고 헤어진 인연이 다시 이어지는 때(복고). 지살·장성살과 만나면 이름과 재물이 따름",
    },
}
_S12_ORDER = ["겁살", "재살", "천살", "지살", "년살", "월살", "망신살", "장성살", "반안살", "역마살", "육해살", "화개살"]
 
 
def _s12_ss_group(ss):
    if ss in ("비견", "겁재"): return "비겁"
    if ss in ("식신", "상관"): return "식상"
    if ss in ("편재", "정재"): return "재성"
    if ss in ("편관", "정관"): return "관성"
    if ss in ("편인", "정인"): return "인성"
    return ""
 
 
def get_12shinsal_book_facts(ds, yb, db, jjis, dw_j=None, sewun_j=None, gender="남"):
    """일지 기준 12신살 사전(원국 기둥별·십성별·행운). 일지 기준 하나만 쓴다."""
    gender = "남" if str(gender).startswith("남") else "여"
    def _ok(j):
        return j not in (None, "", "?", "-", " ")
    jae = "아내" if gender == "남" else "아버지·시어머니"
    gwan = "자식·직장" if gender == "남" else "남편·직장"
    bae = "아내" if gender == "남" else "남편"
    def _fx(t):
        return t.replace("{재}", jae).replace("{관}", gwan).replace("{배우}", bae)
    out = []
    for n, key, j in zip(["시지", "일지", "월지", "년지"], ["시", "일", "월", "년"], jjis):
        if not _ok(j): continue
        jh = _to_hanja_ji(j)
        nm = get_12_shinsal(db, jh)
        d = _S12_BOOK.get(nm)
        if not d: continue
        ss = get_ss(ds, jh)
        grp = _s12_ss_group(ss)
        line = f"원국 {n}({jh})는 일지 기준 '{nm}'이며 이 글자의 십성은 {ss}: {d['뜻']}"
        pil = d['기둥'].get(key)
        if pil: line += f" / 이 글자에서는 → {_fx(pil)}"
        sip = d['십성'].get(grp)
        if sip and key != "일":
            if nm == "년살" and grp in ("관성", "인성"):
                if ss == "편관": sip = "편관이면 이성에 대한 관심이 큼"
                elif ss == "정관": sip = "정관이면 반듯하고 단정함"
                elif ss == "정인": sip = "정인이면 반듯하고 단정함"
                elif ss == "편인": sip = "편인이면 호기심이 지나쳐 관계에서 조심할 일이 생길 수 있음"
            if nm == "지살" and grp == "인성" and ss == "편인":
                sip += " (편인이라 아이디어와 창의성이 뛰어남)"
            line += f" / 십성으로 보면 → {_fx(sip)}"
        out.append(line)
    for label, j in [("대운", dw_j), ("세운", sewun_j)]:
        if not _ok(j): continue
        jh = _to_hanja_ji(j)
        nm = get_12_shinsal(db, jh)
        d = _S12_BOOK.get(nm)
        if not d: continue
        ss = get_ss(ds, jh)
        grp = _s12_ss_group(ss)
        line = f"{label} 지지({jh})는 일지 기준 '{nm}' 운이며 십성은 {ss}: {_fx(d['행운'])}"
        sip = d['십성'].get(grp)
        if sip: line += f" / 십성으로 보면 → {_fx(sip)}"
        out.append(line)
    return " || ".join(out) if out else "12신살 사전 정보 없음"
 
# ---- 공망 (책 '신살명리학' 기준: 태어난 날(일주)의 순중공망·오행공망 하나만 쓴다) ----
_GM_OHAENG = {'子': '水', '丑': '水', '寅': '木', '卯': '木', '辰': '土', '巳': '土', '午': '火', '未': '火', '申': '金', '酉': '金'}   # 戌亥는 오행공망 없음
_GM_GAN_OH = {'甲': '木', '乙': '木', '丙': '火', '丁': '火', '戊': '土', '己': '土', '庚': '金', '辛': '金', '壬': '水', '癸': '水'}
_GM_JI_OH = {'子': '水', '丑': '土', '寅': '木', '卯': '木', '辰': '土', '巳': '火', '午': '火', '未': '土', '申': '金', '酉': '金', '戌': '土', '亥': '水'}
_GM_POS_GAN = {0: ("태어난 시간의 글자", "이상과 꿈에 비해 결과가 늦게 드러나는 흐름(자식·노년의 일)"), 1: ("태어난 날의 글자", "채우고 싶은 마음은 큰데 스스로 채워 가야 하는 허전함(나 자신)"),
               2: ("태어난 달의 글자", "형제·가까운 육친과 거리감이 생기기 쉬운 흐름"), 3: ("태어난 해의 글자", "윗대·조상의 도움이 약해 스스로 서야 하는 흐름")}
_GM_POS_JI = {0: ("태어난 시간의 글자", "자식·말년 인연이 정해진 틀 없이 열려 있어, 자녀·후배·제자처럼 마음을 쏟을 대상을 폭넓게 두게 되는 흐름"), 1: ("태어난 날의 글자", "배우자궁(나의 터전)이 허전해 마음이 불안하기 쉬운 흐름"),
              2: ("태어난 달의 글자", "성장 환경이 넉넉하지 않고 육친 인연이 엷게 느껴지는, 사회·직업 바탕이 흔들리기 쉬운 흐름"), 3: ("태어난 해의 글자", "일찍 고향을 떠나 스스로 일어서야 하는 흐름(부모 덕이 약함)")}
_GM_SS_MEAN = {'비견': "겉은 밝아도 속이 허한", '겁재': "자신감이 앞서 부딪히기 쉬운", '식신': "편안함에 안주하기 쉬운", '상관': "다재다능하나 성패의 굴곡이 있는",
               '편재': "재물 욕심에 비해 결실이 더딘", '정재': "마음이 작아지고 소심해지기 쉬운", '편관': "영민하나 압박감을 느끼기 쉬운", '정관': "명예와 인정이 한 박자 늦게 오는",
               '편인': "배움을 구하는 마음이 큰", '정인': "배운 만큼 인정받기 어렵다고 느끼기 쉬운"}
_GM_CH = [{'子', '午'}, {'丑', '未'}, {'寅', '申'}, {'卯', '酉'}, {'辰', '戌'}, {'巳', '亥'}]
_GM_HYUNG = [{'寅', '巳'}, {'巳', '申'}, {'寅', '申'}, {'丑', '戌'}, {'戌', '未'}, {'丑', '未'}, {'子', '卯'}]
_GM_HAE = [{'子', '未'}, {'丑', '午'}, {'寅', '巳'}, {'卯', '辰'}, {'申', '亥'}, {'酉', '戌'}]
_GM_PA = [{'子', '酉'}, {'丑', '辰'}, {'寅', '亥'}, {'卯', '午'}, {'巳', '申'}, {'未', '戌'}]
_GM_HAP3 = [{'申', '子', '辰'}, {'寅', '午', '戌'}, {'亥', '卯', '未'}, {'巳', '酉', '丑'}, {'寅', '卯', '辰'}, {'巳', '午', '未'}, {'申', '酉', '戌'}, {'亥', '子', '丑'}]
_GM_GANHAP = [{'甲', '己'}, {'乙', '庚'}, {'丙', '辛'}, {'丁', '壬'}, {'戊', '癸'}]


def get_gongmang_book_facts(gans, jjis):
    """태어난 날(일주) 기준 순중공망·오행공망을 원국 여덟 글자에 적용한 사실문. gans·jjis는 [시, 일, 월, 연] 순서.
    지지 공망은 진공망/반공망(음양)과 해공(충·형·해·파·삼합/방합 합국, 천간은 천간합)을 판정한다."""
    try:
        G = [_to_hanja(x) for x in gans]; J = [_to_hanja_ji(x) for x in jjis]
        ds, db = G[1], J[1]
        pair = calculate_gongmang(ds, db)
        if not pair or pair == "-" or len(pair) < 2:
            return "공망 정보 없음"
        oh = _GM_OHAENG.get(pair[0]) if pair[0] != '戌' else None
        _oi = "木火土金水".index(oh) if oh else 0
        _gi = "木火土金水".index(_GM_GAN_OH[ds])
        _grp = ["비겁", "식상", "재성", "관성", "인성"][(_oi - _gi) % 5]
        _gm = {"비겁": "주체성·형제·동료 인연의 허전함", "식상": "표현력·재능·자식 인연이 늦게 꽃피는 흐름", "재성": "재물·아버지·(남자는) 아내 인연의 결실이 더딘 흐름", "관성": "직장·명예·(여자는) 남편 인연의 인정이 늦게 오는 흐름", "인성": "배움·어머니·문서 인연의 인정이 늦게 오는 흐름"}[_grp]
        _jo = "은" if oh in ("木", "金") else "는"
        head = f"태어난 날 기준(일주 {ds}{db}) 순중공망은 {pair[0]}·{pair[1]}" + (f", 오행공망은 {oh}이고 일간 {ds}에게 {oh}{_jo} {_grp}이므로 '{_grp}공망'({_gm}) — 오행공망은 이 한 줄로만 풀이하고 천간·지지 위치별로 나누어 풀이하지 않음" if oh else "")
        oh = None   # 이 아래 위치별 풀이는 순중공망(子·丑 같은 글자)만 사용
        yang_gan = ds in "甲丙戊庚壬"
        lines = []
        for i in range(4):                       # 천간
            g = G[i]
            if g in ("-", "?", "", " ") or not oh or _GM_GAN_OH.get(g) != oh:
                continue
            nm, mean = _GM_POS_GAN[i]
            ss = "" if i == 1 else f"({get_ss(ds, g)})"
            line = f"{nm} {g}{ss}: 오행공망 → {mean}"
            if i != 1 and ss:
                m2 = _GM_SS_MEAN.get(get_ss(ds, g))
                if m2: line += f", 이 글자의 기운이 '{m2}' 성향"
            hap = any({g, G[k]} in _GM_GANHAP for k in range(4) if k != i and G[k] not in ("-", "?", "", " "))
            line += " / 천간합으로 풀림(해공): 공망의 허전함이 크게 줄어듦" if hap else " / 풀어 주는 합이 없어 그대로 작용"
            lines.append(line)
        sj = set(x for x in J if x not in ("-", "?", "", " "))
        for i in range(4):                       # 지지
            j = J[i]
            if j in ("-", "?", "", " "):
                continue
            in_pair = j in pair
            by_oh = bool(oh) and _GM_JI_OH.get(j) == oh
            if not (in_pair or by_oh):
                continue
            nm, mean = _GM_POS_JI[i]
            kind = "순중공망" if in_pair else "오행공망"
            ss = get_ss(ds, j)
            line = f"{nm} {j}({ss}): {kind} → {mean}"
            m2 = _GM_SS_MEAN.get(ss)
            if m2: line += f", 이 글자의 기운이 '{m2}' 성향"
            if in_pair:
                yang_j = j in "子寅辰午申戌"
                line += " / 진공망(일간과 음양이 같아 공망의 영향이 큰 편)" if yang_j == yang_gan else " / 반공망(일간과 음양이 달라 영향이 약한 편)"
            reasons = []
            for k in range(4):
                if k == i or J[k] in ("-", "?", "", " ") or J[k] == j:
                    continue
                pr = {j, J[k]}
                for lab, tbl in (("충", _GM_CH), ("형", _GM_HYUNG), ("해", _GM_HAE), ("파", _GM_PA)):
                    if pr in tbl and f"{lab}({J[k]})" not in reasons:
                        reasons.append(f"{lab}({J[k]})")
            for grp in _GM_HAP3:
                if j in grp and grp <= sj:
                    reasons.append("".join(sorted(grp, key="子丑寅卯辰巳午未申酉戌亥".index)) + " 합국")
            line += (" / 해공: " + "·".join(dict.fromkeys(reasons)) + "로 풀려 공망의 허전함이 크게 줄어듦") if reasons else " / 풀어 주는 글자가 원국에 없어 그대로 작용(훗날 운에서 풀리면 오히려 힘이 살아남)"
            lines.append(line)
        if not lines:
            return head + " || 원국에 순중공망이 걸린 곳 없음(위치별 공망 풀이는 하지 않음)"
        return head + " || " + " || ".join(lines)
    except Exception:
        return "공망 정보 없음"


_DONGJU = {
    '동주욕': {
        'list': ['甲子', '乙巳', '庚午', '辛亥'],
        'head': "일간이 일지에서 목욕(씻고 옷을 갈아입는 단계)에 앉은 일주. 사교성과 매력이 좋고 변화·이동·새로운 만남을 즐김. 마음이 쉽게 바뀌고 시작에 비해 마무리가 약해지기 쉬우니 꾸준함이 열쇠. 허영과 이성에 대한 호기심은 절제하면 좋음",
        'ss': {'식상': "표현력·말솜씨·미각·예술 감각이 뛰어나고 멋을 즐기는 기질", '관성': "정관이면 단정하고 원칙적, 편관이면 외향적이고 활동적임", '인성': "다정다감하나 주변에 휩쓸려 주체성이 약해지기 쉽고, 어머니가 미인이거나 정이 깊음"},
        'extra': {'충': "일지가 충을 받으면 부부 사이에 변화가 생기기 쉬우니 서로 배려와 대화가 필요함", '합': "일지가 합을 이루면 이성 인연이 풍성하나 유혹에 흔들리지 않도록 절제가 필요함"},
    },
    '동주입묘': {
        'list': ['丙戌', '丁丑', '戊戌', '己丑', '壬辰', '癸未'],
        'head': "일간이 일지의 창고(묘고)에 들어앉은 일주. 알뜰하고 낭비를 싫어하며 속이 깊고 혼자 생각하는 시간이 많음. 금융·재정·연구·종교·활인(남을 살리는 일)에 적성이 있고, 가진 것을 쉽게 내놓지 않는 성향이 있음",
        'ss': {'식상': "식상입묘: 재능·표현이 안으로 쌓여 드러나기까지 시간이 걸리고, 자식과 거리감이 생길 수 있음", '재성': "재성입묘: 재물을 모으고 지키는 힘이 크나 쓰는 데 인색할 수 있음. 재물 창고로서 아버지·{재}와의 인연을 살필 것", '관성': "관성입묘: 직장·명예가 안으로 감춰지는 모양. 남명은 자식, 여명은 남편과의 인연을 살필 것. 여명은 재정이나 마음을 남편 몰래 쌓는 경향", '비겁': "일간 자신이 창고에 든 모양으로 자기 세계가 강하고 고독을 즐김"},
        'female_gwan': "여명 관성입묘(남편성이 창고에 듦): 남편을 가볍게 여기거나 마음이 멀어지기 쉬우니 존중하는 마음을 가지면 좋음. 남자가 많은 직장은 무난하나 결혼이 늦어질 수 있음",
        'extra': {'합': "일간이 합으로 묶이면 입묘의 작용이 멈춰 있는 상태", '충형': "일지가 충·형을 만나면 창고가 열려 입묘의 작용이 나타남", '백호': "백호살이 함께 있으면 충·형이 올 때 더 신중하게 움직이는 것이 좋음"},
    },
    '동주절': {
        'list': ['甲申', '乙酉', '庚寅', '辛卯'],
        'head': "일간이 일지에서 절(끊어졌다 다시 시작하는 단계)에 앉은 일주. 환경 변화에 민감하고 분위기에 쉽게 동화되며, 마음먹은 일이 중간에 끊겼다 다시 이어지기 쉬움. 거절을 잘 못하고 고집과 변덕이 섞여 있으니, 일을 시작할 때 끝까지 이어갈 구조를 만들어 두면 좋음. 새롭게 거듭나는 힘도 큼",
        'ss': {'비겁': "비겁 절: 애써도 얻는 것이 적다고 느끼기 쉬우니 동업은 신중히", '식상': "식상 절: 안으로 가라앉는 시기가 있어 재능이 늦게 꽃핌", '재성': "재성 절: 얻는 것보다 쓰는 것이 많을 수 있으니 지출 관리가 중요", '관성': "관성 절: 한 길만 고집하는 외골수 기질이 있음. 융통성을 가지면 직장운이 좋아짐", '인성': "인성 절: 어머니와 정이 담담할 수 있고, 학문은 끈기 있게 이어가면 곤곤함이 풀림"},
        'extra': {'일지': "일지가 절이므로 배우자를 인정하고 치켜세워 주면 오히려 어려워질 수 있으니 서로 존중하는 균형이 필요함. 남명은 중년 이후 아내에게 양보하는 모습이 늘 수 있음"},
    },
    '동주사': {
        'list': ['甲午', '乙亥', '庚子', '辛巳'],
        'head': "일간이 일지에서 사(힘이 다 빠져 멈추는 단계)에 앉은 일주. 몸을 쓰는 일보다 머리·전문 영역에서 빛나며, 고집과 자기 방식이 강해 논쟁에서 물러서기 어려움. 일이 멈추거나 끊기고 사람과 갈라지는 일이 있을 수 있으나, 전문가의 길을 걸으면 오히려 빛남",
        'ss': {'식상': "식상 사: 자식과 이별하거나 자식 보기가 어려울 수 있고, 건록을 놓은 상관(갑오·경자)은 직장 상사와 부딪히기 쉬움(관성을 밀어냄). 전문 분야로 나아가면 좋음", '인성': "인성 사: 부모와 일찍 떨어지거나 학업이 순탄치 않을 수 있고, 고부 사이 마음을 쓸 일이 있을 수 있음", '관성': "관성 사: 남명은 자식과 거리가 생기기 쉽고, 여명은 남편과 떨어지는 일을 살필 것. 건강과 인연을 소중히 하면 좋음"},
        'extra': {},
    },
}
 
_YANG_CHARS = set("甲丙戊庚壬子寅辰午申戌")


def get_eumyang_counts(gans, jjis):
    """사주 글자의 (양 개수, 전체 글자 수). 시간을 모르면 전체가 6이 된다. gans/jjis 는 한글·한자 어느 쪽이든 됨"""
    chars = [c for c in [_to_hanja(x) for x in gans] + [_to_hanja_ji(x) for x in jjis] if c]
    return sum(1 for c in chars if c in _YANG_CHARS), len(chars)

def get_eumyang_facts(gans, jjis):
    """사주 여덟 글자의 음양 개수와 쏠림(팔통·7개 이상/1개 이하) 사실문. 여덟 글자가 모두 있을 때만 쏠림을 판단한다."""
    ya, n = get_eumyang_counts(gans, jjis)
    eu = n - ya
    head = f"음양 개수: 양 {ya}개, 음 {eu}개"
    if n < 8:
        return head + f" (태어난 시간을 몰라 {n}글자만 셈) / 쏠림 판단: 해당 없음"
    if ya == 8:
        return head + " / 쏠림 판단: 양팔통 (여덟 글자가 모두 양)"
    if eu == 8:
        return head + " / 쏠림 판단: 음팔통 (여덟 글자가 모두 음)"
    if ya == 7:
        return head + " / 쏠림 판단: 양 쏠림 (7:1)"
    if eu == 7:
        return head + " / 쏠림 판단: 음 쏠림 (1:7)"
    return head + " / 쏠림 판단: 해당 없음"
 
def get_dongju_pothae_facts(ds, db, jjis, gender="남", dw_j=None, sewun_j=None, gans=None):
    """동주욕·동주입묘·동주절·동주사 전용 규칙. 해당 일주일 때만 풀이 글감을 돌려준다."""
    gender = "남" if str(gender).startswith("남") else "여"
    ilju = f"{_to_hanja(ds)}{_to_hanja_ji(db)}"
    kind = None
    for k, v in _DONGJU.items():
        if ilju in v['list']:
            kind = k; break
    if not kind:
        return "동주포태 해당 없음"
    d = _DONGJU[kind]
    jae = "아내" if gender == "남" else "아버지·시어머니"
    out = [f"일주 {ilju}({kind}): {d['head']}"]
    ss = get_ss(ds, _to_hanja_ji(db))
    grp = _s12_ss_group(ss)
    # 일지의 십성 (사·절·묘·욕이 어느 십성 위에 놓였는가)
    if kind == '동주사' and grp == '식상' and ilju in ('乙亥',):
        grp = '인성'
    sx = d['ss'].get(grp)
    if sx:
        out.append(f"일지 십성 {ss} 기준 → {sx.replace('{재}', jae)}")
    if kind == '동주입묘' and grp == '관성' and gender == "여":
        out.append(d['female_gwan'])
    others = [_to_hanja_ji(j) for i, j in enumerate(jjis) if i != 1 and j not in (None, "", "?", "-", " ")]
    haeng = [_to_hanja_ji(j) for j in (dw_j, sewun_j) if j not in (None, "", "?", "-", " ")]
    db_h = _to_hanja_ji(db)
    _CH = {frozenset(p) for p in ("子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥")}
    _HP = {frozenset(p) for p in ("子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未")}
    won_ch = any(frozenset((db_h, o)) in _CH for o in others)
    won_hp = any(frozenset((db_h, o)) in _HP for o in others)
    hg_ch = any(frozenset((db_h, o)) in _CH for o in haeng)
    hg_hp = any(frozenset((db_h, o)) in _HP for o in haeng)
    if kind == '동주욕':
        if won_ch: out.append(d['extra']['충'])
        if won_hp: out.append(d['extra']['합'])
        if hg_ch: out.append("지금 대운·세운 지지가 일지와 충을 이루는 시기이니, 부부 사이에 변화가 생기기 쉬워 서로 배려와 대화가 필요함")
        if hg_hp: out.append("지금 대운·세운 지지가 일지와 합을 이루는 시기이니, 이성 인연과 표현 욕구가 커져 유혹에 흔들리지 않도록 절제가 필요함")
        if gender == "여" and ilju in ('乙巳', '辛亥'):
            out.append("여명의 을사·신해일주는 고란살이 겹쳐 있어 배우자 인연의 굴곡을 살피면 좋음")
    elif kind == '동주입묘':
        _HG = {frozenset(p) for p in ("甲己", "乙庚", "丙辛", "丁壬", "戊癸")}
        ds_h = _to_hanja(ds)
        og = [_to_hanja(g) for i, g in enumerate(gans or []) if i != 1 and g not in (None, "", "?", "-", " ")]
        if any(frozenset((ds_h, g)) in _HG for g in og):
            out.append(d['extra']['합'] + " (현재 원국에 일간의 합이 있음)")
        out.append(d['extra']['충형'] + (" (현재 원국에 충이 있음)" if won_ch else ""))
        if hg_ch: out.append("지금 대운·세운 지지가 일지와 충을 이뤄 창고가 열리는 시기이니 입묘의 작용이 나타날 수 있음")
        if ilju in BAEKHO_GANJI:
            out.append(d['extra']['백호'])
    elif kind == '동주절':
        out.append(d['extra']['일지'])
    return " || ".join(out)

# ─────────────────────────────────────────────────────────────
# 돌싱(이혼·사별) 재혼·새 인연 글감 (신살명리학 + 배우자궁 기준, 단정 없이 흐름만)
# ─────────────────────────────────────────────────────────────
_GAN_YEOJU = {'甲寅', '乙卯', '丙午', '丁巳', '戊辰', '戊戌', '己丑', '己未', '庚申', '辛酉', '壬子', '癸亥'}
_JI_TTI = {'子': '쥐', '丑': '소', '寅': '호랑이', '卯': '토끼', '辰': '용', '巳': '뱀', '午': '말', '未': '양', '申': '원숭이', '酉': '닭', '戌': '개', '亥': '돼지'}
_JI_HAP = {'子': '丑', '丑': '子', '寅': '亥', '亥': '寅', '卯': '戌', '戌': '卯',
           '辰': '酉', '酉': '辰', '巳': '申', '申': '巳', '午': '未', '未': '午'}
 
 
def get_remarriage_facts(ds, gans, jjis, gender, marital, dw_g=None, dw_j=None):
    """돌싱(이혼·사별)일 때만 쓰는 재혼·새 인연 글감. gans·jjis 는 [시, 일, 월, 년] 순서.
    과거 인연의 모양(원국의 배우자성·배우자궁)과 새 인연의 모양·때를 사실문으로 만든다. 사건은 단정하지 않는다."""
    if str(marital).strip() != "돌싱":
        return "혼인 상태가 돌싱이 아니므로 재혼 풀이는 쓰지 않음"
    is_f = str(gender).startswith("여")
    star = ("정관", "편관") if is_f else ("정재", "편재")
    star_nm = "남편별(관성)" if is_f else "아내별(재성)"
    ds_h = _to_hanja(ds)
    gh = [_to_hanja(g) for g in gans]
    jh = [_to_hanja_ji(j) for j in jjis]
    if len(jh) < 4 or not jh[1] or jh[1] not in JI:
        return "재혼 풀이에 필요한 일지 정보가 부족함"
    dj = jh[1]
    out = []
    # 1) 배우자성의 구조 (정·편 혼잡 / 없음 / 개수)
    names = ["시", "일", "월", "년"]
    cnt = {"정": 0, "편": 0}
    for i in range(4):
        if i != 1 and gh[i] and gh[i] not in ("?", "-", ""):
            s = get_ss(ds_h, gh[i])
            if s in star: cnt[s[0]] += 1
        if jh[i] and jh[i] in JI:
            s = get_ss(ds_h, jh[i])
            if s in star: cnt[s[0]] += 1
    tot = cnt["정"] + cnt["편"]
    if cnt["정"] and cnt["편"]:
        out.append(f"{star_nm}이 정(正)과 편(偏) 두 가지로 섞여 있어(혼잡) 인연의 모양이 하나로 모이지 않고 마음이 여러 갈래로 갈리기 쉬운 구조. 지난 인연도 이 구조의 영향으로 읽을 수 있고, 새 인연은 한 사람에게 마음을 모으는 편이 길함")
    elif tot == 0:
        out.append(f"사주에 {star_nm}이 드러나 있지 않아 인연을 붙잡기 어렵고 인연이 늦게 닿는 구조. 운에서 {star_nm}이 들어오는 때가 새 인연의 문이 열리는 때")
    elif tot >= 3:
        out.append(f"{star_nm}이 {tot}개로 많아 인연의 무게와 부담이 큰 구조. 상대에게 기대는 마음이 커지지 않도록 균형을 잡는 것이 중요")
    else:
        out.append(f"{star_nm}이 {tot}개로 적당히 있어 인연의 줄기는 갖춘 구조")
    # 2) 배우자성 공망
    try:
        gm_set = set()
        if gh[3] and jh[3]: gm_set |= set(calculate_gongmang(gh[3], jh[3]))
        if ds_h and dj: gm_set |= set(calculate_gongmang(ds_h, dj))
        gm_set.discard("-")
        hit = []
        for i in range(4):
            if jh[i] and jh[i] in gm_set and get_ss(ds_h, jh[i]) in star:
                hit.append(f"{names[i]}지({jh[i]})")
        if hit:
            out.append(f"{star_nm}이 인연이 비어 있는 곳에 놓인 글자: {', '.join(hit)}. 마음의 기대에 비해 인연이 허전하게 느껴지기 쉬우니, 그 빈 곳이 채워지는 운(해당 글자가 들어오는 때)에 새 인연이 실속 있게 맺히기 쉬움(이미 채워졌다고 단정하지 말 것. 아래 띠 항목과 이어서 쓰지 말 것)")
        if dj in gm_set:
            out.append(f"배우자궁(일지 {dj}) 자체가 인연이 비어 있는 곳에 놓여 인연이 늦거나 허전함을 느끼기 쉬운 구조")
    except Exception:
        pass
    # 3) 일지의 특수 기운 (간여지동·백호·합충)
    ilju = f"{ds_h}{dj}"
    if ilju in _GAN_YEOJU:
        out.append("일주가 간여지동(태어난 날의 위아래 글자가 같은 기운)이라 자기 뜻이 또렷해 배우자와 각자의 영역을 지킬 때 오히려 오래감. 새 인연은 서로의 영역을 존중하는 사람이 좋음")
    if ilju in BAEKHO_GANJI:
        out.append("일주에 백호대살이 있어 인연에 큰 굴곡이 한 번 지나가기 쉬운 기운. 새 인연에서는 평상심과 건강 관리가 힘이 됨")
    for i in (0, 2, 3):
        o = jh[i]
        if not o or o not in JI: continue
        rel = get_ji_rel_set(dj, o)
        if rel and rel != "-":
            tags = [t.strip() for t in rel.split(",")]
            neg = [t for t in tags if t in ("충", "형", "원진", "파", "해")]
            if neg:
                out.append(f"일지({dj})와 {names[i]}지({o})가 {'·'.join(neg)} 관계라 배우자궁이 흔들린 흔적. 새 인연에서는 같은 부딪힘이 반복되지 않도록 속도를 천천히 맞추는 것이 길함")
    # 4) 새 인연이 닿기 쉬운 띠(합) — 단정하지 말고 끌림의 방향으로만
    hap_ji = _JI_HAP.get(dj)
    if hap_ji:
        out.append(f"배우자궁과 합이 되는 글자는 {hap_ji}({_JI_TTI.get(hap_ji, '')}띠)로, 이 띠의 기운을 가진 사람에게 끌리기 쉬움(만남을 단정하지 말 것)")
    # 5) 현재 대운이 새 인연에 어떤 무대인가
    if dw_g and dw_j:
        dws = get_ss(ds_h, _to_hanja(dw_g))
        dwj = get_ss(ds_h, _to_hanja_ji(dw_j))
        t = []
        if dws in star or dwj in star:
            t.append(f"현재 대운에 {star_nm.split('(')[0]}({dws if dws in star else dwj})이 들어와 새 인연이 열리기 쉬운 무대")
        if _JI_HAP.get(dj) == _to_hanja_ji(dw_j):
            t.append(f"현재 대운 지지({_to_hanja_ji(dw_j)})가 일지와 합이라 인연이 묶이기 쉬운 시기")
        o = get_ji_rel_set(dj, _to_hanja_ji(dw_j))
        if o and "충" in o:
            t.append(f"현재 대운 지지({_to_hanja_ji(dw_j)})가 일지와 충이라 관계에 변화가 큰 시기이니 서두르지 말 것")
        if t: out.append(" / ".join(t))
        else: out.append("현재 대운에는 배우자별이 직접 들어오지 않아, 대운 자체는 인연을 서두르기보다 일과 생활의 기반을 다지는 무대이고 새 인연은 해마다 들어오는 운(세운)에서 열리기 쉬움")
    return " || ".join(out) if out else "재혼 풀이에 특별히 짚을 구조가 없음"

# ─────────────────────────────────────────────────────────────
# 두 사람을 직접 잇는 연결 고리 글감 (궁합용, 돌싱 포함). gans·jjis 는 [시, 일, 월, 년] 순서
# ─────────────────────────────────────────────────────────────
def get_couple_link_facts(m_gans, m_jjis, f_gans, f_jjis, m_marital="", f_marital=""):
    """남명·여명 사주를 서로 맞대어, 두 사람이 직접 끌리는 근거(일지 합, 상대 일간이 배우자별, 일간 합)와
    지난 인연(돌싱)에 관한 마음가짐 글감을 만든다. 만남·결혼은 단정하지 않는다."""
    out = []
    try:
        mg = [_to_hanja(g) for g in m_gans]
        fg = [_to_hanja(g) for g in f_gans]
        mj = [_to_hanja_ji(j) for j in m_jjis]
        fj = [_to_hanja_ji(j) for j in f_jjis]
        if len(mg) < 4 or len(fg) < 4 or len(mj) < 4 or len(fj) < 4:
            return "두 분 연결 정보가 부족함"
        names = ["시지", "일지", "월지", "년지"]
        _PW = {"일지": "일지는 배우자궁끼리 맞닿아 가장 강한 근거", "월지": "월지는 생활·사회 속에서 맞닿는 보조 근거",
               "시지": "시지는 말년·자녀의 일에서 맞닿는 보조 근거", "년지": "년지는 집안·뿌리의 일에서 맞닿는 보조 근거"}
        def _pwtxt(pos):
            return " / ".join(_PW[p] for p in pos)

        # 1) 지난 인연(돌싱) 상태 — 마음가짐 글감
        if m_marital == "돌싱" and f_marital == "돌싱":
            out.append("두 분 모두 지난 인연을 겪은 분들이라, 이번 인연은 서로의 지난 아쉬움을 이해하고 같은 부딪힘을 반복하지 않는 것이 열쇠(지난 인연을 비교하거나 캐묻지 말고 새 약속을 쌓아 갈 것)")
        elif m_marital == "돌싱" or f_marital == "돌싱":
            who = "남명" if m_marital == "돌싱" else "여명"
            out.append(f"{who}께서 지난 인연을 겪은 분이라, 지난 일을 비교하거나 캐묻지 말고 천천히 속도를 맞추며 새 약속을 쌓아 가는 것이 중요")

        # 2) 일지 합: 한 사람의 배우자궁과 합이 되는 글자가 상대 사주에 있는가
        hf = _JI_HAP.get(fj[1])
        hm = _JI_HAP.get(mj[1])
        if hf:
            pos = [names[i] for i in range(4) if mj[i] == hf]
            if pos:
                out.append(f"여명의 배우자궁({fj[1]})와 합이 되는 글자({hf})가 남명 사주의 {', '.join(pos)}에 있어, 여명이 남명에게 마음이 끌리고 묶이기 쉬운 근거 [{_pwtxt(pos)}]")
        if hm:
            pos = [names[i] for i in range(4) if fj[i] == hm]
            if pos:
                out.append(f"남명의 배우자궁({mj[1]})와 합이 되는 글자({hm})가 여명 사주의 {', '.join(pos)}에 있어, 남명이 여명에게 마음이 끌리고 묶이기 쉬운 근거 [{_pwtxt(pos)}]")

        # 2-2) 일지 삼합(반합): 한 사람의 배우자궁과 상대 지지가 같은 삼합의 두 글자를 이루는가
        _SAMHAP = (("申子辰", "물"), ("亥卯未", "나무"), ("寅午戌", "불"), ("巳酉丑", "금속"))
        for who, me_ji, other_ji, other_nm in (("여명", fj[1], mj, "남명"), ("남명", mj[1], fj, "여명")):
            for grp, elem in _SAMHAP:
                if me_ji in grp:
                    pos = [names[i] for i in range(4) if other_ji[i] in grp and other_ji[i] != me_ji]
                    if pos:
                        out.append(f"{who}의 배우자궁({me_ji})와 {other_nm} 사주의 {', '.join(pos)}({'·'.join(other_ji[names.index(p)] for p in pos)})가 서로 끌어당겨 {elem}의 기운을 이루어, {who}의 마음이 {other_nm}에게 끌리고 하나로 묶이기 쉬운 근거 [{_pwtxt(pos)}]")

        # 3) 상대 일간이 나의 배우자별인가
        if get_ss(fg[1], mg[1]) in ("정관", "편관"):
            out.append(f"남명의 일간({mg[1]})이 여명에게는 남편별({get_ss(fg[1], mg[1])})에 해당해, 여명이 남명을 의지할 만한 사람으로 느끼기 쉬움")
        if get_ss(mg[1], fg[1]) in ("정재", "편재"):
            out.append(f"여명의 일간({fg[1]})이 남명에게는 아내별({get_ss(mg[1], fg[1])})에 해당해, 남명이 여명을 가정을 맡길 사람으로 느끼기 쉬움")

        # 4) 일간 합 (남명 양간·여명 음간)
        _HG = {frozenset(p) for p in ("甲己", "乙庚", "丙辛", "丁壬", "戊癸")}
        if frozenset((mg[1], fg[1])) in _HG and mg[1] in "甲丙戊庚壬" and fg[1] in "乙丁己辛癸":
            out.append(f"두 분의 일간({mg[1]}·{fg[1]})이 서로 합을 이루어, 고전에서 인연이 닿는 표지로 보는 끌림이 있음")

    # 5) 음간 남명·양간 여명(합이 아닌 짝): 책 — 남명이 신강하면 식상, 신약하면 인성의 오행을 가진 여명이 어울림
        if mg[1] in "乙丁己辛癸" and fg[1] in "甲丙戊庚壬":
            _cm = {}
            for _ch in list(mg) + list(mj):
                _o = get_color(_ch)
                if _o:
                    _cm[_o] = _cm.get(_o, 0) + 1
            _st = _judge_strength(_cm, mj[2], mg[1], mj[1], mg[2])[0]
            _dm = get_color(mg[1]); _fo = get_color(fg[1])
            if _st == "신강" and _fo == _oh_next(_dm):
                out.append(f"남명이 힘이 센 편이고 여명의 일간({fg[1]})이 남명의 기운을 덜어 주는 기운({_fo})이라, 고전에서 균형이 맞는다고 보는 짝(음양 합은 아니지만 힘의 균형으로 어울리는 근거)")
            elif _st == "신약" and _fo == _oh_prev(_dm):
                out.append(f"남명이 힘이 약한 편이고 여명의 일간({fg[1]})이 남명을 북돋아 주는 기운({_fo})이라, 고전에서 균형이 맞는다고 보는 짝(음양 합은 아니지만 힘의 균형으로 어울리는 근거)")
    except Exception:
        return "두 분 연결 정보를 계산하지 못함"
    return " || ".join(out) if out else "두 분 사이에 특별히 짚을 직접 연결 고리는 크지 않음"

# ─────────────────────────────────────────────────────────────
# 배우자별(남=재성, 여=관성)의 위치·정편혼잡·천간/지지 판단 글감.  gans·jjis 는 [시, 일, 월, 년] 순서
# ─────────────────────────────────────────────────────────────
def get_spouse_star_facts(ds, gans, jjis, gender="남"):
    """배우자별이 어느 기둥(앞쪽=년·월 / 일지 / 뒤쪽=시)에 있는지, 정·편이 섞였는지, 천간·지지 어디에 있는지를
    AI 용 팩트 문자열로 만든다. 나이 숫자는 쓰지 않는다(수명이 길어져 구간이 달라지므로)."""
    try:
        g = "남" if str(gender).startswith("남") else "여"
        ds = _to_hanja(ds)
        gs = [_to_hanja(x) for x in gans]
        js = [_to_hanja_ji(x) for x in jjis]
        if len(gs) < 4 or len(js) < 4 or not ds:
            return "배우자별 판정 정보가 부족함"
        pair = ("정재", "편재") if g == "남" else ("정관", "편관")
        star = "아내별" if g == "남" else "남편별"
        _ro = lambda w: w + ("로" if w.endswith("재") else "으로")   # 편재→편재로, 편관→편관으로
        gan_hit, ji_hit = [], []          # (기둥인덱스, 십성)
        for i in (0, 2, 3):               # 천간: 일간 제외
            if gs[i] and get_ss(ds, gs[i]) in pair:
                gan_hit.append((i, get_ss(ds, gs[i])))
        for i in range(4):                # 지지(정기 기준)
            if js[i] and get_ss(ds, js[i]) in pair:
                ji_hit.append((i, get_ss(ds, js[i])))
        all_ss = [s for _, s in gan_hit + ji_hit]
        out = []
        if not all_ss:
            _nm0 = "재" if g == "남" else "관"
            _hid = [c for j in js for c in JIJANGGAN.get(j, []) if c != "-" and get_ss(ds, c) in pair]
            if _hid:
                _psy1 = ("재물은 본인이 직접 챙기고 관리하려는 마음이 있고, 재산 관리를 아내와 나누어 맡으면 가정이 평화로워지기 쉬움"
                         if g == "남" else
                         "남편별을 어느 정도 의식하며 행동하는 편이지만, 누군가에게 기대기보다 자기 힘으로 집안과 일을 이끌려는 주관이 뚜렷함")
                return f"{star}이 원국의 천간·지지 겉에는 안 보이고 지지 속(지장간)에만 숨어 있음(원국무{_nm0}: 완전히 없는 것은 아니라 인연이 조용히 늦게 드러나거나, 운에서 {star}이 들어올 때 뚜렷해지는 구조). 심리: {_psy1}"
            _psy2 = ("재물을 배우자에게 맡기려는 다소 초연한 마음이 강하고, 재산 관리를 아내에게 맡기고 본인은 든든한 조력자로 지낼 때 가정이 평화로워지기 쉬움"
                     if g == "남" else
                     "남편별을 크게 의식하지 않고 자주적으로 서려는 마음이 강해, 집안의 중심이 되려 하고 스스로 길을 여는 성향이며 가정 밖의 일과 명예에도 마음이 감. 남편에게 기대기보다 함께 이끄는 관계가 맞는 구조")
            return f"{star}이 천간·지지·지장간 어디에도 없음(천지무{_nm0}: 인연의 때는 운에서 {star}이 들어오는 시기. 없으니 오히려 이성을 간절히 찾는 마음이 생기기 쉬우나 만족하기 어려울 수 있다는 점을 단정하지 말고 조심스럽게 짚을 것). 심리: {_psy2}"

        # 1) 위치: 앞쪽(년·월) / 일지 / 뒤쪽(시)
        pos = {i for i, _ in gan_hit + ji_hit}
        front = bool(pos & {2, 3})
        back = 0 in pos
        day = any(i == 1 for i, _ in ji_hit)
        if day:
            out.append(f"{star}이 일지(나와 배우자·일상)에 직접 앉아 있어 인연이 가장 직접적")
        if front and not back:
            out.append(f"{star}이 앞쪽(년·월)에 있어 이른 시기에 이성 인연이 오기 쉬운 구조(나이를 단정하지 말 것)")
        elif back and not front:
            out.append(f"{star}이 뒤쪽(시)에 있어 늦게 올수록 안정적인 구조(나이를 단정하지 말 것)")
        elif front and back:
            out.append(f"{star}이 앞쪽(년·월)과 뒤쪽(시)에 모두 있어 이른 인연과 늦은 인연이 모두 열려 있는 구조")

        # 1-1) 만혼 쪽 부드러운 표현(자평명리학 14부: 시지·연지에만 있고 일지·월지에는 없는 경우)
        _ji_pos = {i for i, _ in ji_hit}
        if (_ji_pos & {0, 3}) and not (_ji_pos & {1, 2}):
            out.append(f"{star}이 일지·월지에는 없고 양쪽 끝(년지·시지)에만 있어, 서둘러 정하기보다 충분히 알아보고 마음이 굳은 뒤에 인연을 정할수록 더 단단해지는 구조(나이는 말하지 말고, '늦게 결혼한다'고 단정하지 말 것)")

        # 1-2) 조혼 쪽 부드러운 표현(자평명리학 14부 조혼사주)
        _HG2 = {frozenset(p) for p in ("甲己", "乙庚", "丙辛", "丁壬", "戊癸")}
        _jo = False
        if gs[2] and frozenset((ds, gs[2])) in _HG2 and get_ss(ds, gs[2]) in pair:      # 일간이 월간의 배우자별과 합
            _jo = True
        else:
            _fm = [get_ss(ds, gs[i]) for i in (2, 3) if gs[i]]                              # 연간·월간에 드러난 것만
            _oth = ("정관", "편관") if g == "남" else ("식신", "상관")                        # 남: 재성+관성 / 여: 관성+식상
            if any(x in pair for x in _fm) and any(x in _oth for x in _fm):
                _jo = True
        if _jo:
            out.append(f"{star}이 년·월의 글자에서 일찍 움직이는 구조라 이성 인연이 일찍 닿기 쉬움. 마음이 앞서 서두르기보다 속도를 맞추며 서로를 충분히 알아 가는 것이 중요(나이를 말하지 말고, '일찍 결혼한다'고 단정하지 말 것)")

        # 2) 정·편 혼잡
        has_j = any(s == pair[0] for s in all_ss)
        has_p = any(s == pair[1] for s in all_ss)
        if has_j and has_p:
            out.append("안정을 주는 별과 강하게 끌리는 별이 함께 있어(혼잡) 마음이 갈리기 쉬움. 끌림은 강하게 끌리는 별로 가더라도 오래 가는 인연은 안정을 주는 별의 사람이 기준이라는 점을 짚을 것")
        elif has_j:
            out.append(f"{star}이 안정을 주는 모습으로만 있어 안정과 신뢰를 주는 인연을 만나기 쉬움")
        else:
            out.append(f"{star}이 강하게 끌리는 모습으로만 있어 강렬하고 자극적인 끌림을 따라 인연이 시작되기 쉬움")
        # 3) 천간·지지 구분
        if gan_hit and ji_hit:
            out.append(f"{star}이 겉(천간)과 속(지지) 모두에 있어 겉으로 만나는 인연과 속으로 맞는 실속이 함께 이어지는 구조")
        elif gan_hit and not ji_hit:
            out.append(f"{star}이 겉(천간)에만 있고 속(지지)에는 없어 이성 인연은 눈에 띄게 오지만 실속으로 붙잡는 데는 노력이 필요한 구조")
        else:
            out.append(f"{star}이 속(지지)에만 있고 겉(천간)에는 드러나지 않아 겉으로는 눈에 띄지 않아도 조용히 실속 있는 인연이 이어지기 쉬운 구조")
        out.append(f"{star} 개수: 천간 {len(gan_hit)}개, 지지 {len(ji_hit)}개")
        return " || ".join(out)
    except Exception:
        return "배우자별 판정 정보를 계산하지 못함"

# ─────────────────────────────────────────────────────────────
# 자녀별(남=관성, 여=식상)의 위치·겉속·자녀궁 에너지·눌림·부부 균형 글감. gans·jjis 는 [시, 일, 월, 년] 순서
# ─────────────────────────────────────────────────────────────
def get_child_star_facts(ds, gans, jjis, gender="남", marital=""):
    """자녀별이 어디에 있는지, 겉에 드러났는지 속에 숨었는지, 자녀궁(시지) 에너지, 자녀별을 누르는 기운,
    배우자별과의 균형·합을 AI 용 팩트 문자열로 만든다. 자녀의 성별·유무·사건은 단정하지 않는다."""
    try:
        g = "남" if str(gender).startswith("남") else "여"
        ds = _to_hanja(ds)
        gs = [_to_hanja(x) for x in gans]
        js = [_to_hanja_ji(x) for x in jjis]
        if len(gs) < 4 or len(js) < 4 or not ds:
            return "자녀별 판정 정보가 부족함"
        pair = ("정관", "편관") if g == "남" else ("식신", "상관")      # 자녀별
        mate = ("정재", "편재") if g == "남" else ("정관", "편관")      # 배우자별
        star = "자녀별(관성)" if g == "남" else "자녀별(식상)"
        mate_nm = "아내별" if g == "남" else "남편별"
        gan_hit = [(i, get_ss(ds, gs[i])) for i in (0, 2, 3) if gs[i] and get_ss(ds, gs[i]) in pair]
        ji_hit = [(i, get_ss(ds, js[i])) for i in range(4) if js[i] and get_ss(ds, js[i]) in pair]
        hid_hit = []          # 지지 속 숨은 자녀별(정기 제외)
        for i in range(4):
            raw = [c for c in JIJANGGAN.get(js[i], []) if c != "-"]
            for c in raw[:-1]:
                if get_ss(ds, c) in pair:
                    hid_hit.append((i, get_ss(ds, c)))
        if gan_hit or ji_hit:
            hid_hit = []      # 천간·지지에 자녀별이 있으면 지장간은 살피지 않음(없을 때만 속을 본다)
        out = []
        # 0) 혼인 상태에 따른 분량·어조
        if marital == "미혼":
            out.append("아직 결혼 전이므로 자녀 풀이는 2~3문장으로 짧게만 쓰되, 자녀 인연을 '결혼한 뒤'로만 한정하지 말 것(혼인과 별개로 자녀 인연이 있었거나 있을 수 있음). 자녀가 있다·없다·있었다를 가정하지 말 것. 배우자·부부·'가정을 꾸리실 때'처럼 앞으로의 가정 이야기와, 팩트에 없는 균형·합 문장은 쓰지 말 것")
        elif marital == "돌싱":
            out.append("지난 인연을 겪은 분이므로 부부 이야기는 지난 시절의 일로 과거형으로만 쓰고, 앞날 조언은 자녀·가까운 사람과의 균형과 새 인연을 대하는 마음가짐으로 쓸 것(지금 부부 사이가 있다고 가정하지 말고, 자녀가 있는지도 가정하지 말 것)")
        else:
            out.append("자녀가 있는지는 알 수 없으므로 있다·없다를 가정하지 말고, 자녀·돌보는 사람·이끌어 주는 후배와의 인연까지 폭넓게 풀 것")
        allpos = {i for i, _ in gan_hit + ji_hit + hid_hit}
        main_pos = {i for i, _ in gan_hit + ji_hit}
        if not allpos:
            out.append(f"{star}이 원국의 천간·지지·속에 보이지 않음(자녀 인연의 때는 운에서 {star}이 들어오는 시기이며, 약하다·없다고 쓰지 말 것)")
        else:

            # 1) 위치
            main_pos = {i for i, _ in gan_hit + ji_hit}
            if 0 in main_pos:
                out.append(f"자녀궁(시주)에 {star}이 또렷이 있어 자녀와의 인연이 직접적")
            if 1 in main_pos:
                out.append(f"내 곁(일지)에 {star}이 있어 마음이 자녀에게 가까이 놓이는 구조")
            if main_pos & {2, 3}:
                out.append(f"앞쪽 기둥(년·월)에 {star}이 있어 자녀 일이 일찍부터 마음에 남기 쉬움(나이를 단정하지 말 것)")

            # 2) 겉·속
            if gan_hit and ji_hit:
                out.append(f"{star}이 겉(천간)에도 지지에도 있어 자녀를 향한 마음과 현실의 일이 함께 이어지기 쉬운 구조")
            elif gan_hit:
                _lv = 0      # 겉에 드러난 자녀별 글자가 지지 속에 뿌리(통근)를 둔 정도: 2=중기 이상, 1=여기
                for _i, _ in gan_hit:
                    for _jj in js:
                        _raw = [c for c in JIJANGGAN.get(_jj, []) if c != "-"]
                        if gs[_i] in _raw:
                            _lv = max(_lv, 2 if _raw.index(gs[_i]) >= 1 else 1)
                if _lv == 2:
                    out.append(f"{star}이 겉(천간)에 드러나 있고 지지 속에도 뿌리를 두고 있어, 자녀를 향한 마음과 기대가 현실의 일로도 이어지기 쉬운 구조")
                elif _lv == 1:
                    out.append(f"{star}이 겉(천간)에 드러나 있고 지지 속에 가늘게 뿌리를 두고 있어, 마음과 기대는 분명하지만 현실에서 이어 가는 힘은 약한 편(약하다고 쓰되 '잃는다·일찍 떠난다' 같은 결과는 단정하지 말고, 섬세하게 살필수록 단단해지는 인연이라는 조언으로 마무리할 것)")
                else:
                    out.append(f"{star}이 겉(천간)에는 드러나 있으나 지지에는 뿌리가 없어, 자녀를 향한 마음과 기대는 분명하지만 현실에서 이어 가는 힘은 약한 편(약하다고 쓰되 결과는 단정하지 말고, 마음이 앞서는 구조로 쓸 것)")
            elif ji_hit:
                out.append(f"{star}이 겉에는 없고 속(지지의 중심 기운)에만 있어, 자녀를 향한 마음은 깊지만 겉으로 표현하는 데는 서툴기 쉬운 구조")
            else:
                out.append(f"{star}이 겉에는 없고 속 깊이 약하게만 있어, 자녀를 향한 마음은 조용히 이어지며 표현은 늦거나 서툴기 쉬운 구조")

            # 3) 혼잡
            ss_all = {s for _, s in gan_hit + ji_hit + hid_hit}
            if len(ss_all) == 2:
                if g == "여":
                    out.append("부드럽게 표현하는 기운과 날카롭게 표현하는 기운이 함께 있어 자녀를 향한 마음이 포근함과 날카로움 사이를 오가기 쉬움(십성 이름은 글에 쓰지 말 것)")
                else:
                    out.append("책임을 다지는 기운과 압박을 주는 기운이 함께 있어 자녀에게 거는 기대와 책임감이 엇갈리기 쉬움(십성 이름은 글에 쓰지 말 것)")
        # 4) 자녀궁(시지) 에너지 — 12운성 이름은 글에 쓰지 않는다
        u = get_unsung(ds, js[0])
        if get_ss(ds, js[0]) not in pair:
            out.append("자녀궁(시지)에는 자녀별이 아닌 다른 기운이 앉아 있으므로, 자녀궁의 힘이나 덕을 좋게 말하는 문장은 쓰지 말 것(십성 이름은 글에 쓰지 말 것)")
        elif u in ("장생", "건록", "제왕", "관대"):
            out.append("자녀궁(시지)의 에너지가 강한 편이라 자녀 인연의 바탕이 든든한 구조('건강'이라는 낱말과 운성 이름은 글에 쓰지 말 것)")
        elif u in ("쇠", "병", "사", "묘", "절"):
            out.append("자녀궁(시지)의 에너지가 잔잔한 편이라 정성에 비해 보람이 늦게 느껴질 수 있으나 마음을 나눌수록 깊어지는 구조(약하다·늦다·없다고 쓰지 말 것)")
        else:
            out.append("자녀궁(시지)의 에너지가 보통이라 자녀 인연의 바탕은 무난한 구조")

        # 5) 자녀별을 누르는 기운
        if g == "여":
            ins_cnt = sum(1 for i in (0, 2, 3) if get_ss(ds, gs[i]) in ("편인", "정인")) + \
                      sum(1 for i in range(4) if get_ss(ds, js[i]) in ("편인", "정인"))
            if allpos and ins_cnt >= 3:
                out.append("자녀를 향한 마음을 생각과 걱정이 누르는 기운이 강해, 마음은 깊은데 표현이 서툴거나 걱정이 앞서기 쉬움(단정하지 말고 마음 표현을 권할 것)")
        else:
            if (gan_hit or ji_hit) and (any(get_ss(ds, gs[i]) == "상관" for i in (0, 2, 3)) or any(get_ss(ds, js[i]) == "상관" for i in range(4))):
                out.append("자녀별을 누르는 기운(상관)이 함께 있어 자녀에게 엄격하거나 말이 부딪히기 쉬움(말투를 부드럽게 권할 것)")

        # 6) 자녀별과 배우자별의 균형
        mate_gan = [i for i in (0, 2, 3) if get_ss(ds, gs[i]) in mate]
        mate_ji = [i for i in range(4) if get_ss(ds, js[i]) in mate]
        mate_hid = any(get_ss(ds, c) in mate for i in range(4) for c in JIJANGGAN.get(js[i], []) if c != "-")
        child_vis = len(gan_hit) + len(ji_hit)
        mate_vis = len(mate_gan) + len(mate_ji)
        if marital in ("미혼", "선택 없음"):
            pass      # 아직 결혼 전이므로 부부 균형 문장은 만들지 않음
        elif allpos and not mate_gan and not mate_ji and not mate_hid:
            out.append(f"{mate_nm}이 원국에 보이지 않고 {star}만 있어, 마음이 자녀에게 쏠리기 쉬우니 배우자에게도 일부러 시간과 관심을 나누어 두는 것이 가정의 균형을 지키는 열쇠(이혼·별거는 언급하지 말 것)")
        elif child_vis >= 2 and mate_vis <= 1:
            out.append(f"{star}이 강하고 {mate_nm}이 약해, 마음이 자녀에게 쏠리기 쉬우니 배우자에게도 시간과 관심을 나누어 두는 것이 가정의 균형을 지키는 열쇠(이혼·별거는 언급하지 말 것)")
        elif (child_vis + len(hid_hit)) >= 3 and mate_vis == 0:
            out.append(f"{star}은 풍성한데 {mate_nm}은 겉에 없고 속에만 약하게 있어, 마음이 자녀에게 쏠리기 쉬우니 배우자에게도 시간과 관심을 나누어 두는 것이 가정의 균형을 지키는 열쇠(이혼·별거는 언급하지 말 것)")

        # 7) 자녀별과 배우자별의 합
        _HAP = {frozenset(p) for p in ("甲己", "乙庚", "丙辛", "丁壬", "戊癸")}
        child_hid_all = [c for i in range(4) for c in JIJANGGAN.get(js[i], []) if c != "-" and get_ss(ds, c) in pair]
        mate_hid_all = [c for i in range(4) for c in JIJANGGAN.get(js[i], []) if c != "-" and get_ss(ds, c) in mate]
        ch_gan = [gs[i] for i, _ in gan_hit]
        mt_gan = [gs[i] for i in mate_gan]
        if marital not in ("미혼", "선택 없음") and (any(frozenset((a, b)) in _HAP for a in mt_gan for b in child_hid_all) or
                                  any(frozenset((a, b)) in _HAP for a in ch_gan for b in mate_hid_all)):
            out.append(f"{star}과 {mate_nm}이 서로 합하는 모습이라, 자녀 일이 부부 사이를 이어 주기도 하고 부부의 이야기가 자녀 일로 번지기도 하는 구조(좋고 나쁨을 단정하지 말 것)")

        # 8) 지지에서 삼합 세 글자가 모두 모여 자녀별의 기운으로 한 덩어리가 된 경우
        _SAM = (("申子辰", "壬癸"), ("亥卯未", "甲乙"), ("寅午戌", "丙丁"), ("巳酉丑", "庚辛"))
        for trio, reps in _SAM:
            if all(c in js for c in trio) and any(get_ss(ds, r) in pair for r in reps):
                out.append(f"지지에서 세 글자가 모여 {star}의 기운이 한 덩어리로 크게 뭉쳐 있어, 자녀·표현·활동으로 마음과 힘이 크게 쏠리는 구조(속에 숨어 있다가 운을 만나면 크게 드러날 수 있음)")

        # 9) 일간(나)과 자녀별 천간이 바로 옆(시간·월간)에서 합하는 경우
        for i in (0, 2):
            if gs[i] and get_ss(ds, gs[i]) in pair and frozenset((ds, gs[i])) in _HAP:
                out.append(f"내(일간)가 바로 옆 {'시' if i == 0 else '월'}의 {star}과 합하는 모습이라 자녀와 정이 깊게 묶이고 마음이 자녀에게 쏠리기 쉬운 구조")
        return " || ".join(out)
    except Exception:
        return "자녀별 판정 정보를 계산하지 못함"

# ─────────────────────────────────────────────────────────────
# 자녀별(식상)이 대운으로 들어와 남편별(관성)과 합·극을 일으키는 시기 글감 (여명 전용).  gans·jjis 는 [시, 일, 월, 년] 순서
# ─────────────────────────────────────────────────────────────
def get_child_daewun_balance_facts(ds, gans, jjis, gender="남", daewun_list=None):
    """여명에서 대운 천간이 식신·상관이고, 원국 천간의 남편별(정관·편관)과 합하거나(식신) 극할 때(상관) 해당 대운을 짚는다.
    부부 사이에 마음 쏠림·거리감·말 부딪힘이 생기기 쉬운 시기로만 쓰며, 이혼·별거는 단정하지 않는다."""
    try:
        if not str(gender).startswith("여") or not daewun_list:
            return ""
        ds = _to_hanja(ds)
        gs = [_to_hanja(x) for x in gans]
        js = [_to_hanja_ji(x) for x in jjis]
        if len(gs) < 4 or len(js) < 4 or not ds:
            return ""
        _HAP = {frozenset(p) for p in ("甲己", "乙庚", "丙辛", "丁壬", "戊癸")}
        mate_gans = [gs[i] for i in (0, 2, 3) if gs[i] and get_ss(ds, gs[i]) in ("정관", "편관")]
        if not mate_gans:
            return ""
        out = []
        for dw in daewun_list:
            cg = _to_hanja(dw.get("c_hanja", ""))
            cj = _to_hanja_ji(dw.get("j_hanja", ""))
            ss = get_ss(ds, cg) if cg else "-"
            if ss not in ("식신", "상관"):
                continue
            tag = ""
            if ss == "식신" and any(frozenset((cg, m)) in _HAP for m in mate_gans):
                tag = "자녀별이 남편별을 합으로 끌어가 마음이 자녀에게 쏠리고 부부 사이에 거리감이 생기기 쉬운 시기"
            elif ss == "상관":
                tag = "자녀별이 남편별을 눌러 부부 사이에 말이 부딪히기 쉬운 시기"
            if not tag:
                continue
            if cj and js[1] == cj:
                tag += "(배우자궁과 같은 글자가 대운에 겹쳐 부부 관계의 변화가 더 크게 느껴지기 쉬움)"
            tag += "(이혼·별거는 언급하지 말고 '부부 관계의 변화·거리감'으로만 쓸 것)"
            mark = "현재 대운" if dw.get("is_current") else "대운"
            out.append(f"{dw.get('age_range', '')} {mark}: {tag}")
        return " || ".join(out) if out else ""
    except Exception:
        return ""

# ─────────────────────────────────────────────────────────────
# 자녀별(남=관성, 여=식상)이 대운으로 들어오는 시기 글감 (미혼·기혼·돌싱 공통). 자녀의 유무·성별은 단정하지 않는다.
# ─────────────────────────────────────────────────────────────
def get_child_timing_facts(ds, gender="남", daewun_list=None):
    """대운 천간·지지(정기)에 자녀별이 들어오는 대운을 나이대와 함께 짚는다."""
    try:
        if not daewun_list:
            return ""
        g = "남" if str(gender).startswith("남") else "여"
        ds = _to_hanja(ds)
        if not ds:
            return ""
        pair = ("정관", "편관") if g == "남" else ("식신", "상관")
        star = "자녀별(관성)" if g == "남" else "자녀별(식상)"
        out = []
        for dw in daewun_list:
            cg = _to_hanja(dw.get("c_hanja", ""))
            cj = _to_hanja_ji(dw.get("j_hanja", ""))
            gan_in = bool(cg) and cg != "-" and get_ss(ds, cg) in pair
            ji_in = bool(cj) and cj != "-" and get_ss(ds, cj) in pair
            if not (gan_in or ji_in):
                continue
            if gan_in and ji_in:
                how = f"{star}이 대운의 겉(천간)과 속(지지)으로 함께 들어와 자녀 인연의 기운이 가장 강하게 열리는 시기"
            elif gan_in:
                how = f"{star}이 대운의 겉(천간)으로 들어와 자녀 인연이 눈에 띄게 다가오기 쉬운 시기"
            else:
                how = f"{star}이 대운의 속(지지)으로 들어와 자녀 인연이 조용히 다가오기 쉬운 시기"
            mark = "현재 대운" if dw.get("is_current") else "대운"
            out.append(f"{dw.get('age_range', '')} {mark}: {how}(자녀가 생긴다·없다고 단정하지 말고 '인연의 기운이 열리는 때'로만 쓸 것)")
        return " || ".join(out)
    except Exception:
        return ""

def get_gungeop_jaeseong_risk_facts(ds, gans, jjis, dw_g="", dw_j="", sewun_g="", sewun_j=""):
    """군겁쟁재 + 편재 운 + 재성 입묘 사실문 (한 번에 크게 벌려는 승부 주의). gans/jjis = [시,일,월,년]"""
    try:
        ds = _to_hanja(ds)
        _g = [_to_hanja(x) for x in gans]
        _j = [_to_hanja_ji(x) for x in jjis]
        _pos = ("시지", "일지", "월지", "년지")

        def _bongi(j):
            try:
                lst = [x for x in JIJANGGAN[j] if x not in ("-", "", " ")]
                return lst[-1] if lst else ""
            except Exception:
                return ""

        bigeop = 0
        jae_vis = 0
        for k in range(4):
            if k != 1 and _g[k] not in ("?", "-", " ", ""):
                _s = get_ss(ds, _g[k])
                if _s in ("비견", "겁재"):
                    bigeop += 1
                if _s in ("정재", "편재"):
                    jae_vis += 1
            _b = _bongi(_j[k])
            if _b:
                _s2 = get_ss(ds, _b)
                if _s2 in ("비견", "겁재"):
                    bigeop += 1
                if _s2 in ("정재", "편재"):
                    jae_vis += 1
        gunggeop = (bigeop >= 3 and jae_vis <= 1)

        _MYO = {"壬": "辰", "癸": "辰", "丙": "戌", "丁": "戌", "庚": "丑", "辛": "丑", "甲": "未", "乙": "未"}
        out = []
        if gunggeop:
            out.append("형제·동료 기운이 많고 눈에 드러난 재물 기운은 약해, 재물을 나누어 갖거나 새기 쉬운 구조")
        for nm, g, j in (("현재 대운", dw_g, dw_j), ("올해 세운", sewun_g, sewun_j)):
            g = _to_hanja(g) if g else ""
            j = _to_hanja_ji(j) if j else ""
            if gunggeop:
                _hit = []
                if g and get_ss(ds, g) == "편재":
                    _hit.append("겉(천간)")
                if j and _bongi(j) and get_ss(ds, _bongi(j)) == "편재":
                    _hit.append("속(지지)")
                if _hit:
                    out.append(nm + ": 편재 기운이 " + "·".join(_hit) + "으로 들어와 '한 번에 크게 벌려는 마음'이 커지기 쉬운 때 → 한 번에 크게 얻으려는 승부, 내기성 돈거래, 보증·동업을 특히 조심하라고 쉬운 말로 경고할 것")
            if g and g in _MYO and get_ss(ds, g) in ("정재", "편재") and _MYO[g] in _j:
                _where = "·".join([_pos[k] for k in range(4) if _j[k] == _MYO[g]])
                out.append(nm + ": 천간의 재물 기운이 원국 " + _where + "의 창고에 들어가 쌓이는 모양(입고) → 재물이 모이기 쉬운 때. 좋고 나쁨의 판정은 체용 분석 사실문을 따르고 여기서 단정하지 말 것." + (" 군겁쟁재 구조이므로 모은 재물을 지키는 데 무게를 둘 것." if gunggeop else "") + " 창고가 열리는 해는 별도의 창고 사실문만 따를 것")
        if not out:
            return "(해당 없음 — 이 항목은 글에 쓰지 말 것)"
        out.append("(도박·투기라는 낱말은 직접 쓰지 말고, 한 번에 크게 벌려는 승부·내기성 돈거래로 표현할 것. 이 내용은 재물 풀이와 현재 대운 풀이에만 반영할 것)")
        return " || ".join(out)
    except Exception:
        return "(해당 없음 — 이 항목은 글에 쓰지 말 것)"

def get_samjae(year_ji, target_ji):
    year_ji, target_ji = _to_hanja(year_ji), _to_hanja(target_ji)
    if year_ji in ["?", " ", "-"] or target_ji in ["?", " ", "-"]: return "해당 없음"
    s_map = {'申': ['寅','卯','辰'], '子': ['寅','卯','辰'], '辰': ['寅','卯','辰'], '亥': ['巳','午','未'], '卯': ['巳','午','未'], '未': ['巳','午','未'], '寅': ['申','酉','戌'], '午': ['申','酉','戌'], '戌': ['申','酉','戌'], '巳': ['亥','子','丑'], '酉': ['亥','子','丑'], '丑': ['亥','子','丑']}
    sj_list = s_map.get(year_ji, [])
    if not sj_list: return "해당 없음"
    if target_ji == sj_list[0]: return "들삼재"
    elif target_ji == sj_list[1]: return "눌삼재"
    elif target_ji == sj_list[2]: return "날삼재"
    return "해당 없음"


# ---- 1-C. 합충형파해 · 지장간 · 격국 · 공망 · 일반신살 ----

def get_gan_rel_all(idx, gans):
    gans = [_to_hanja(g) for g in gans]
    me = gans[idx]; res = []; far = False; far_ch = False
    if me in ["-", "?", " "]: return "-"
    _OH = {'甲':'木','乙':'木','丙':'火','丁':'火','戊':'土','己':'土','庚':'金','辛':'金','壬':'水','癸':'水'}
    _GEUK = {('木','土'), ('土','水'), ('水','火'), ('火','金'), ('金','木')}
    _HAP = [{'甲','己'}, {'乙','庚'}, {'丙','辛'}, {'丁','壬'}, {'戊','癸'}]
    _CHUNG = [{'甲','庚'}, {'乙','辛'}, {'丙','壬'}, {'丁','癸'}]
    for i, other in enumerate(gans):
        if i == idx or other in ["-", "?", " "]: continue
        s = {me, other}
        if abs(i - idx) != 1:
            if s in _HAP: far = True
            elif s in _CHUNG: far_ch = True
            continue
        if s in _HAP:
            res.append("합")
        elif s in _CHUNG:
            res.append("충")
        elif (_OH.get(me), _OH.get(other)) in _GEUK or (_OH.get(other), _OH.get(me)) in _GEUK:
            res.append("극")
    txt = "".join(x for x in ["합", "충", "극"] if x in res)
    far_html = ("<span style='color:#9E9E9E; font-weight:700;'>격합</span>" if far else "") + (" " if far and far_ch else "") + ("<span style='color:#9E9E9E; font-weight:700;'>격충</span>" if far_ch else "")
    out = txt + (" " if txt and far_html else "") + far_html
    return out if out else "-"


# ── 일간합 성합·불합·합화 판정 (합충형해파 책 16~39쪽) ──
_IH_HAP = {'甲': '己', '己': '甲', '乙': '庚', '庚': '乙', '丙': '辛', '辛': '丙', '丁': '壬', '壬': '丁', '戊': '癸', '癸': '戊'}
_IH_HWA_OH = {frozenset("甲己"): "土", frozenset("乙庚"): "金", frozenset("丙辛"): "水", frozenset("丁壬"): "木", frozenset("戊癸"): "火"}
_IH_OH = {'甲': '木', '乙': '木', '丙': '火', '丁': '火', '戊': '土', '己': '土', '庚': '金', '辛': '金', '壬': '水', '癸': '水'}
_IH_KEUK = {('木', '土'), ('土', '水'), ('水', '火'), ('火', '金'), ('金', '木')}
_IH_CHUNG = {frozenset(x) for x in ("甲庚", "乙辛", "丙壬", "丁癸")}
_IH_ORGAN = {
    frozenset("甲己"): "위장·소화를 살필 것, 기운이 처지기 쉬움",
    frozenset("乙庚"): "머리와 허리·치아를 살필 것",
    frozenset("丙辛"): "피부와 호흡기·대장을 살필 것",
    frozenset("丁壬"): "심장·혈관을 살피고 마음의 기복에 신경 쓸 것",
    frozenset("戊癸"): "신장·방광과 혈액순환을 살필 것, 임신·출산 때 몸조심, 술·약 같은 지나친 습관에 신경 쓸 것",
}


def _ih_attacks(x, y):
    """천간 x가 천간 y를 극하거나 충하면 True"""
    return (_IH_OH.get(x), _IH_OH.get(y)) in _IH_KEUK or frozenset((x, y)) in _IH_CHUNG


def _ih_ji_bongi(ch):
    jj = JIJANGGAN.get(_to_hanja(ch)) if ch not in (None, "-", "?", " ") else None
    return jj[2] if jj else None


def _ih_judge(g, j, ds, partner, others):
    """성합(통근 없음 + 방해 없음)과 합화(월지 본기가 합화 오행 + 합화 오행을 치는 기운 없음) 판정.
    g=[년,월,일,시] 천간, j=[년,월,일,시] 지지, others=합 글자를 뺀 나머지 천간 번호"""
    pr = frozenset((ds, partner))
    why = []
    bon = _ih_ji_bongi(j[2])
    root = bool(bon) and _SS_GROUP.get(get_ss(ds, bon)) in ("비겁", "인성")
    if root:
        why.append(f"일지({j[2]}) 속 주된 기운({bon})이 일간의 뿌리라 합에 완전히 묶이지 않음")
    names = ["년간", "월간", "일간", "시간"]
    hind = []
    for k in others:
        x = g[k]
        if x in _IH_OH and x not in pr:
            for y in pr:
                if _ih_attacks(x, y):
                    hind.append(f"{names[k]} {x}이(가) {y}을(를) 쳐서 합이 묶이기 어려움")
                    break
    why.extend(hind)
    seong = (not root) and (not hind)
    hoh = _IH_HWA_OH[pr]
    mbon = _ih_ji_bongi(j[1])
    month_ok = bool(mbon) and _IH_OH.get(mbon) == hoh
    killers = []
    for k in others:
        x = g[k]
        if x in _IH_OH and x not in pr and (_IH_OH[x], hoh) in _IH_KEUK:
            killers.append(f"{names[k]} {x}")
    for k, nm in ((0, "년지"), (1, "월지"), (2, "일지"), (3, "시지")):
        b = _ih_ji_bongi(j[k])
        if b and (_IH_OH[b], hoh) in _IH_KEUK:
            killers.append(f"{nm} {j[k]}")
    hwa = month_ok and not killers
    hwhy = []
    if not month_ok:
        hwhy.append(f"월지가 합의 기운({hoh})이 아님")
    if killers:
        hwhy.append(f"합의 기운({hoh})을 치는 기운({'·'.join(killers)})이 있음")
    return {"seong": seong, "hwa": hwa, "why": why, "hwhy": hwhy, "hoh": hoh, "root": root, "hind": hind, "killers": killers}


def _ih_state(gans, jjis):
    """gans=[년,월,일,시], jjis=[년,월,일,시]. 일간과 이웃한 합(월간 우선, 없으면 시간)이 있으면 판정 결과, 없으면 None"""
    g = [_to_hanja(x) if x not in (None, "") else "-" for x in gans]
    j = [_to_hanja(x) if x not in (None, "") else "-" for x in jjis]
    ds = g[2]
    if ds not in _IH_HAP:
        return None
    cand = [k for k in (1, 3) if g[k] == _IH_HAP[ds]]
    if not cand:
        return None
    k = cand[0]
    r = _ih_judge(g, j, ds, g[k], [x for x in (0, 1, 3) if x != k])
    r.update({"k": k, "me": ds, "ob": g[k], "g": g, "j": j, "name": ["년간", "월간", "일간", "시간"][k]})
    return r


def _ih_origin_line(gans, jjis):
    st = _ih_state(gans, jjis)
    if not st:
        return ""
    me, ob, nm = st["me"], st["ob"], st["name"]
    if st["seong"] and st["hwa"]:
        tag, body = "[일간합 판정·성합 합화가능]", "합이 단단히 묶이고 월령도 합의 기운을 받쳐 새 기운으로 바뀔 가능성이 있는 짜임: 마음이 상대에게 깊이 끌리고 합의 기운이 강하게 작용"
    elif st["seong"]:
        tag, body = "[일간합 판정·성합 불화]", "합으로 묶이지만 새 기운으로 바뀌지는 못해 상대에게 묶인 채 본인 중심이 흔들리기 쉬운 짜임(" + " / ".join(st["hwhy"]) + ")"
    else:
        tag, body = "[일간합 판정·불합]", "끌리는 모양은 있지만 합에 완전히 묶이지는 않는 짜임: 인연에 끌려도 본인 중심을 지키는 힘이 남아 있음(" + " / ".join(st["why"]) + ")"
    return f"{tag} 일간({me})과 {nm}({ob})의 합 — {body}. 운에서 합과 같은 글자가 올 때 길흉이 달라지니 운 문장과 함께 볼 것(고객 글에는 '합'·'통근'·'성합'·'불합'·'합화' 같은 말과 한자 없이 성향만 한 문장, 단정 금지)"


def _ih_un_facts(gans, jjis, u_g, u_type):
    """원국 일간합과 운 천간의 관계(용봉·합봉·불합길·합파)와 행운 일간합. gans=[시,일,월,년], jjis=[시,일,월,년]"""
    try:
        if not gans or not u_g or len(gans) < 4 or len(jjis) < 4:
            return ""
        g = [gans[3], gans[2], gans[1], gans[0]]
        j = [jjis[3], jjis[2], jjis[1], jjis[0]]
        u = _to_hanja(str(u_g).strip()[-1])
        gh = [_to_hanja(x) if x else "-" for x in g]
        ds = gh[2]
        if ds not in _IH_HAP or u not in _IH_OH:
            return ""
        tail = "(고객 글에는 '합'·'충'·'극'·'통근'·'용봉'·'합봉'·'십성' 같은 말과 한자 없이 흐름만 한두 문장, 단정 금지)"
        st = _ih_state(g, j)
        if st:
            me, ob = st["me"], st["ob"]
            org = _IH_ORGAN[frozenset((me, ob))]
            if u in (me, ob):
                kind = "일간과 같은 글자(내가 주도하는 글자)" if u == me else "합 상대와 같은 글자(남이 끼어드는 글자)"
                if st["seong"] and st["hwa"]:
                    return (f"[일간합 용봉] {u_type} 천간({u})이 {kind}로 와 새 기운으로 바뀐 합을 한 번 더 묶음: 타고난 균형이 막혀 재물·명예·건강이 불안해지기 쉬운 때. 가까운 사람이나 동료의 말에 속아 구설·손재가 생기지 않게 주의. 건강 점검: {org}(병명을 단정하지 말 것)" + tail)
                if st["seong"]:
                    return (f"[일간합 합봉] {u_type} 천간({u})이 {kind}로 와 이미 묶인 합이 더 단단히 묶임: 가까운 사람과의 마찰, 손재, 일이 중간에 멈추기 쉬운 때. 건강 점검: {org}(병명을 단정하지 말 것)" + tail)
                return (f"[일간합 불합·합운 길] {u_type} 천간({u})이 {kind}로 와 묶이지 않던 합의 좋은 면이 살아남: 일과 인연이 순조롭게 풀리기 쉬운 때(운이 지나면 다시 원래대로 돌아옴). 건강 점검: {org}(병명을 단정하지 말 것)" + tail)
            hit = [y for y in (me, ob) if _ih_attacks(u, y)]
            if hit:
                a1 = _ss_plain(ds, u)
                a2 = _ss_plain(ds, ob)
                return (f"[일간합 합파] {u_type} 천간({u})이 {'·'.join(hit)}을(를) 쳐 묶여 있던 합이 깨짐(성합·불합과 상관없이 적용): " + (f"{a1}" if a1 else "") + (f"과 {a2}" if a2 else "") + " 관련 일이 흔들리기 쉬운 때" + tail)
            return ""
        if _IH_HAP[ds] == u:
            others = [0, 1, 3]
            r = _ih_judge(gh, [_to_hanja(x) if x else "-" for x in j], ds, u, [])
            hind = []
            nms = {0: "년간", 1: "월간", 3: "시간"}
            for k in others:
                x = gh[k]
                if x in _IH_OH and x not in (ds, u) and (_ih_attacks(x, ds) or _ih_attacks(x, u)):
                    hind.append(f"{nms[k]} {x}")
            seong = (not r["root"]) and (not hind)
            org = _IH_ORGAN[frozenset((ds, u))]
            if seong:
                extra = "" if r["hwa"] else " 다만 합의 기운을 받쳐 주는 조건은 부족해 좋은 일이 크게 부풀지는 않음"
                return (f"[행운 일간합·길] {u_type} 천간({u})이 일간({ds})과 새로 합을 이룸(원국에는 이웃한 일간합 없음): 새 인연과 기회가 달라붙는 길한 때.{extra} 운 글자가 사주에 불리하거나 합의 기운({r['hoh']})을 치는 기운이 원국에 있으면 길함이 줄어듦. 건강 점검: {org}(병명을 단정하지 말 것)" + tail)
            why = "일지에 일간의 뿌리가 있어" if r["root"] else "합을 방해하는 천간(" + "·".join(hind) + ")이 있어"
            return (f"[행운 일간합·주의] {u_type} 천간({u})이 일간({ds})과 새로 합을 이룸(원국에는 이웃한 일간합 없음): {why} 합이 제대로 묶이지 못하고 끌려다니다 흔들리기 쉬운 때. 건강 점검: {org}(병명을 단정하지 말 것)" + tail)
        return ""
    except Exception:
        return ""

# ── 일간합 5쌍 특성 (합충형해파 책 15~16쪽, 27~32쪽) ──
_IH_TRAIT = {
    frozenset("甲己"): ("중정지합", "공명정대하고 정직하며 중도를 지키려는 편. 재물 욕심에 바쁘게 움직이지만 얻는 것보다 수고가 많기 쉬움"),
    frozenset("乙庚"): ("인의지합", "진취적이고 결단이 빠르지만 고집과 아집이 강하고 먼저 행동한 뒤 후회하기 쉬움. 조화와 균형을 앞세우면 득이 큼"),
    frozenset("丙辛"): ("위제지합", "인품과 위엄이 있고 이지적이지만 변화가 빠르고 속을 알기 어렵게 보이며 시류를 따라가는 면이 있음. 이동·이직·이사에 마음이 쏠리기 쉬우니 결과를 신중히 볼 것"),
    frozenset("丁壬"): ("인수지합", "정이 많고 감정이 풍부하며 활력이 왕성함. 나이 차가 있는 사람에게 끌리기도 하고, 선민의식과 고집·변덕 때문에 사람들과 어울리기 어려울 수 있음. 서로 이용하려는 마음이 생기기 쉬움"),
    frozenset("戊癸"): ("무정지합", "겉은 담담하고 야박해 보여도 속은 담백함. 지혜에 비해 결과가 흐지부지되기 쉽고, 초년에 고향을 떠나 자수성가하되 재물이 흩어지기 쉬움. 서두르고 자만하면 배우자와 다툼이 생기기 쉬움"),
}
_IH_TRAIT_X = {'戊': " 일간이 戊이거나 토가 많으면 옛것을 지키려는 보수적 기질이 강함", }
_IH_SPOUSE = {  # 일간: (배우자상, 일반 특성)  남명=양간 일간(정재합), 여명=음간 일간(정관합)
    '甲': ("모성애가 있고 헌신적인 여성", "안정적이고 정직하며 순리를 따름"),
    '丙': ("이지적이고 세련된 여성", "원칙을 지키고 정도를 걸으며 순수함"),
    '戊': ("감성적이고 순종적인 여성", "한 길을 가며 소극적이고 차분함"),
    '庚': ("생활력이 강하고 현실적인 여성", "경쟁심과 고집, 자존심이 강함"),
    '壬': ("활동적이고 명랑한 여성", "활발하고 창의적이며 적극적임"),
    '乙': ("의협심이 있고 순정파인 남성", "규범과 체면을 중시하고 행동으로 보여 줌"),
    '丁': ("이해심이 깊고 이지적인 남성", "직관과 수용력이 있고 과정을 중시함"),
    '己': ("자존심이 강하고 진취적인 남성", "주관이 뚜렷하고 독창적이며 직선적임"),
    '辛': ("인간미가 있고 털털한 남성", "감성적이고 배려심이 있으며 감동을 잘 줌"),
    '癸': ("포용력이 있고 듬직한 남성", "상황에 따라 유연하고 결과와 실리를 중시함"),
}
_IH_WISH = {
    ('甲', '남성'): "아내를 통해 재물을 넓히고 싶어 하는 마음", ('庚', '남성'): "아내를 통해 자신의 정체성을 세우고 싶어 하는 마음",
    ('戊', '남성'): "아내가 사회활동이나 사업을 하기를 바라는 마음", ('壬', '남성'): "본인이 열심히 일해 아내에게 도움이 되고 싶어 하는 마음",
    ('己', '여성'): "남편과 직업을 통해 자존심을 높이고 싶어 하는 마음", ('乙', '여성'): "남편을 통해 사회활동과 명예를 얻고 싶어 하는 마음",
    ('癸', '여성'): "남편의 도움으로 재물을 모으고 싶어 하는 마음", ('丁', '여성'): "남편을 통해 편안한 삶을 누리고 싶어 하는 마음",
}
_IH_HWA_NOTE = {
    frozenset("甲己"): "판단력이 흐려지면 불평이 늘고 신용을 잃기 쉬움",
    frozenset("乙庚"): "머리와 근육을 살필 것",
    frozenset("丙辛"): "심장·소장을 살피고 잠과 소화 리듬을 챙길 것",
    frozenset("丁壬"): "위장을 살피고 마음의 변덕에 신경 쓸 것",
    frozenset("戊癸"): "폐와 대장을 살필 것",
}

def _ih_trait_line(me, ob, gender=None, st=None):
    """일간합 5쌍 특성 한 줄. gender는 '남성'/'여성'(없으면 배우자상 생략)"""
    pr = frozenset((me, ob))
    if pr not in _IH_TRAIT:
        return ""
    nm, tx = _IH_TRAIT[pr]
    yang = me in "甲丙戊庚壬"
    mind = "현실을 중시하고 실리를 따지는 기질" if yang else "체면을 중시하고 보수적인 기질"
    parts = [f"[일간합 특성] 일간({me})과 {ob}의 합({nm}): {tx}. 합이 있으면 다정하고 분위기에 휩쓸리는 의지하는 면이 있고, 속마음은 {mind}" + _IH_TRAIT_X.get(me, "") ]
    g = str(gender) if gender else ""
    g = "남성" if g.startswith("남") else ("여성" if g.startswith("여") else "")
    if g and ((g == "남성" and yang) or (g == "여성" and not yang)) and me in _IH_SPOUSE:
        sp, gn = _IH_SPOUSE[me]
        parts.append(f"마음에 그리는 배우자상: {sp}({gn}). 본인의 성향과 마음속 그림일 뿐 실제로 그런 사람을 만나는 것과는 별개")
        w = _IH_WISH.get((me, g))
        if w:
            parts.append(f"속마음: {w}")
    if st and st.get("hwa"):
        parts.append(f"합의 기운이 이루어질 때: {_IH_HWA_NOTE[pr]}")
    return " / ".join(parts) + "(고객 글에는 '합'·'일간'·'정재'·'정관'·'합화' 같은 말과 한자 없이 성향만 두세 문장, 단정 금지)"

def get_cheongan_hap_fact(ys, ms, ds, hs=None, jjis=None, gender=None):
    """천간 합의 사실문: 이웃한 합/떨어진 합(격합), 쟁합·투합(일간합일 때만), 합화생·합화극, 일간이 묶이는지"""
    try:
        _HAP = {'甲':'己','己':'甲','乙':'庚','庚':'乙','丙':'辛','辛':'丙','丁':'壬','壬':'丁','戊':'癸','癸':'戊'}
        names = ["년간", "월간", "일간", "시간"]
        gans = [_to_hanja(g) if g is not None else "-" for g in (ys, ms, ds, hs)]
        _HAP_NAME = {
            frozenset(('甲','己')): "중정지합(중후하고 믿음으로 맺어지는 합. 위로 오르는 기운과 아래로 내리는 기운이 번갈아 방향을 바꾸는 움직임)",
            frozenset(('乙','庚')): "인의지합(의리와 정으로 맺어지는 합. 퍼지려는 기운과 거두어들이는 기운이 맞물려 열매를 만들어 가는 움직임)",
            frozenset(('丙','辛')): "위엄지합(체면과 위엄으로 맺어지는 합. 빛을 퍼뜨렸다 거두었다 하는 움직임)",
            frozenset(('丁','壬')): "음닉지합(겉으로 드러나지 않게 속으로 이끌리는 합. 열기를 모았다 풀었다 하는 움직임)",
            frozenset(('戊','癸')): "무정지합(겉보기에 정이 깊지 않고 담담하게 맺어지는 합. 퍼지는 기운을 넓혔다 줄였다 하는 움직임)",
        }
        def _lab(k):
            if k == 2 or gans[k] in ("-", "?", ""):
                return gans[k]
            try:
                return f"{gans[k]}, {get_ss(ds, gans[k])}"
            except Exception:
                return gans[k]
        links = []
        for i in range(4):
            for j in range(i + 1, 4):
                if gans[i] in _HAP and _HAP[gans[i]] == gans[j]:
                    links.append((i, j, j - i == 1))
        if not links:
            return "천간에 서로 합이 되는 글자 쌍은 사실문에 없음"
        lines = []
        for i, j, adj in links:
            how = "바로 이웃해 있어 합의 힘이 온전함" if adj else "[격합] 서로 떨어져 있어 합의 힘이 약함(멀리서 은근히 당기는 정도로 한 구절만, 합이 이루어졌다고 단정 금지)"
            hn = _HAP_NAME.get(frozenset((gans[i], gans[j])), "")
            lines.append(f"{names[i]}({_lab(i)})과 {names[j]}({_lab(j)})이 합을 이룸: {how}" + (f" / 합의 성격: {hn}" if hn and adj else ""))
        # [쟁합·투합] 책 기준: 원국 일간합(일간과 이웃한 합)에서만 판단
        _il_adj = [(a, b) for a, b, ad in links if ad and 2 in (a, b)]
        if _il_adj:
            _me = gans[2]
            _ob = _HAP[_me]
            _same = [k for k in (0, 1, 3) if gans[k] == _me]
            _objs = [k for k in (0, 1, 3) if gans[k] == _ob]
            _sn = "·".join(names[k] for k in _same)
            _on = "·".join(names[k] for k in _objs)
            if _same and len(_objs) == 1:
                lines.append(f"[쟁합] 일간({_me})과 같은 글자({_sn})가 함께 하나의 상대({_on} {_ob})를 두고 다투는 모양: 일간이 앞서 주도하는 모양이라 해당 육친을 본인 뜻대로 이끌려 함. 인정이 많고 모질지 못해 분위기에 휩쓸리기 쉬워 굴곡이 있을 수 있고, 이성 인연이 빠른 편이며 기대는 마음이 있어 자기 뜻대로 삶을 이끌기 어려운 때가 있음(단정하지 말 것)")
            elif len(_objs) >= 2 and not _same:
                lines.append(f"[투합] 상대 글자({_on} {_ob})가 둘 이상 하나의 일간({_me})을 두고 다투는 모양: 상대가 앞서는 모양이라 해당 육친이 남의 손에 의해 정해지는 느낌. 인정이 많고 모질지 못해 분위기에 휩쓸리기 쉬워 굴곡이 있을 수 있고, 이성 인연이 빠른 편이며 기대는 마음이 있어 자기 뜻대로 삶을 이끌기 어려운 때가 있음(단정하지 말 것)")
        _hwa_done = False
        for i, j, adj in links:
            if adj and 2 in (i, j):
                o = j if i == 2 else i
                try:
                    ss = get_ss(ds, gans[o])
                except Exception:
                    ss = ""
                lines.append(f"일간({gans[2]})이 이웃한 {names[o]}({gans[o]})과 합: 일간이 합에 묶임" + (f" (상대는 일간 기준 {ss})" if ss else ""))
                if _hwa_done:
                    continue
                _hwa_done = True
                _SAENG = {'己', '庚', '丁', '戊'}
                if gans[2] in _SAENG:
                    lines.append("[합화생] 합이 되어 변한다고 가정하면 그 오행이 일간을 돕는 경우: 총명하고 학술·기예에 관심이 많으며 양순하고 다정다감해 대인관계가 원만한 편. 다만 이성의 관심을 받거나 분위기에 휩쓸려 구설에 오르기 쉬움(단정하지 말 것)")
                else:
                    lines.append("[합화극] 합이 되어 변한다고 가정하면 그 오행이 일간의 힘을 덜어내는 경우: 신강하면 큰 문제가 없으나 신약하면 소심하고 한쪽으로 치우치기 쉬움(신강·신약은 별도 사실문으로 판단, 단정하지 말 것)")
        _st_ih = None
        if jjis is not None and len(jjis) >= 4:
            _jl = _ih_origin_line([ys, ms, ds, hs], jjis)
            if _jl:
                lines.append(_jl)
            _st_ih = _ih_state([ys, ms, ds, hs], jjis)
        if _il_adj:
            _tl = _ih_trait_line(gans[2], _HAP.get(gans[2]), gender, _st_ih)
            if _tl:
                lines.append(_tl)
        lines.append("합에 든 글자는 서로 당기는 힘 때문에 제 성질을 온전히 내기 어렵고 힘이 줄어드는 경향이 있음(결과를 단정하지 말 것)")
        lines.append("합화(다른 오행으로 변함)는 월령과 세력 조건이 모두 맞아야 하므로 기본은 변하지 않는 합으로 보고, 합화는 단정하지 말 것. 일간이 아닌 글자끼리의 합은 합화를 따지지 않고 일간에 미치는 심리 영향으로만 볼 것")
        return "[천간 합 사실] " + " / ".join(lines)
    except Exception:
        return "천간 합 정보 없음"


_G_EL = {'甲': '목', '乙': '목', '丙': '화', '丁': '화', '戊': '토', '己': '토', '庚': '금', '辛': '금', '壬': '수', '癸': '수'}
_EL_SAENG = {'목': '화', '화': '토', '토': '금', '금': '수', '수': '목'}
_EL_GEUK = {'목': '토', '토': '수', '수': '화', '화': '금', '금': '목'}


_EL_K = {'木': '목', '火': '화', '土': '토', '金': '금', '水': '수'}
_EL_GEUKED_BY = {v: k for k, v in _EL_GEUK.items()}                 # 오행 -> 그 오행을 극하는 오행
_SEASON_NEXT = {'목': '화', '화': '금', '금': '수', '수': '목'}
_PREV_SAGO = {'목': '丑', '화': '辰', '금': '未', '수': '戌'}


def _gukse_hee(el, yong):
    """국 오행이 용신 쪽(도움)인지 기신 쪽(부담)인지. yong = get_yongshin_elements() 결과"""
    try:
        if not yong:
            return ""
        good = [yong.get(k) for k in ("용신", "희신", "겸용") if yong.get(k)]
        bad = [yong.get(k) for k in ("기신", "구신") if yong.get(k)]
        if el in good:
            return "[희기·도움] 모인 기운이 용신 기준으로 도움이 되는 기운이라 좋게 작용함"
        if el in bad:
            return "[희기·부담] 모인 기운이 용신 기준으로 부담이 되는 기운이라 한쪽으로 쏠릴수록 해롭게 작용하기 쉬움"
        return ""
    except Exception:
        return ""


def _gukse_ilwon(el, ds, gans, kind):
    """일간 오행이 국 오행과 같을 때(성방간투일원신·성국간투일관성). gans=[년간,월간,일간,시간]"""
    try:
        if not gans or len(gans) < 4 or not ds:
            return ""
        if _G_EL.get(_to_hanja(ds)) != el:
            return ""
        sik, gwan = _EL_SAENG[el], _EL_GEUKED_BY[el]
        sk, gw = [], []
        for n, i in (("년간", 0), ("월간", 1), ("시간", 3)):
            g = _to_hanja(gans[i]) if gans[i] else None
            x = _G_EL.get(g)
            if x == sik:
                sk.append(f"{n} {g}")
            elif x == gwan:
                gw.append(f"{n} {g}")
        parts = []
        if sk:
            parts.append(f"모인 기운을 풀어 주는 천간({'·'.join(sk)})이 있어 쏠린 힘이 풀리는 길한 편")
        if gw:
            parts.append(f"천간({'·'.join(gw)})에 직장·명예·배우자를 뜻하는 기운이 있어도 힘을 제대로 못 쓰기 쉬움")
        if not sk and not gw and kind == "방합":
            parts.append("기운을 풀어 줄 곳이 없어 한쪽으로 몰려 답답해지기 쉬움")
        return "[일원신국] 일간 자신이 모인 기운과 같은 오행이라 힘이 한쪽으로 크게 쏠림: " + ", ".join(parts) if parts else \
               "[일원신국] 일간 자신이 모인 기운과 같은 오행이라 힘이 한쪽으로 크게 쏠림"
    except Exception:
        return ""


def _bang_flow(brs, mem, ds):
    """방합 글자의 계절 흐름(순방/역방)과 연지의 진기·퇴기"""
    out = []
    try:
        idxs = [mem.index(brs[i]) for i in range(4) if brs[i] in mem]
        if len(idxs) >= 2:
            if all(a <= b for a, b in zip(idxs, idxs[1:])) and idxs[0] < idxs[-1]:
                out.append("[방합 순방] 방합 글자가 연→시 순서로 계절 순서대로 놓여 흐름이 원만한 편")
            elif all(a >= b for a, b in zip(idxs, idxs[1:])) and idxs[0] > idxs[-1]:
                _rv = False
                try:                                           # 순환: 오행이 한 방향으로 상생으로 막힘없이 이어지는가
                    _els = [_G_EL.get(JIJANGGAN[b][2]) for b in brs if b in JIJANGGAN]
                    if len(_els) == 4 and None not in _els:
                        for _seq in (_els, _els[::-1]):       # 연→시(순행) 또는 시→연(역행) 어느 쪽이든
                            _st = [(_EL_SAENG[a] == b) for a, b in zip(_seq, _seq[1:]) if a != b]
                            _bad = [a for a, b in zip(_seq, _seq[1:]) if a != b and _EL_SAENG[a] != b]
                            if (not _bad) and sum(_st) >= 2:
                                _rv = True
                except Exception:
                    _rv = False
                if _rv:
                    out.append("[방합 역방·순환] 방합 글자가 계절을 거슬러 놓였지만 지지의 오행이 한 방향으로 상생으로 막힘없이 이어지는 순환 구조라 흐름이 순탄한 편(단정 금지)")
                else:
                    out.append("[방합 역방] 방합 글자가 계절을 거슬러 놓여 연월의 순환이 매끄럽지 않은 편(단정 금지)")
        if ds and brs[0] in mem:
            grp = _SS_GROUP.get(get_ss(ds, brs[0]))
            if grp in ("비겁", "인성"):
                out.append("[진기] 연지가 방합에 들고 일간과 비겁·인성 관계라 앞길이 비교적 순조로워 조직 안에서 안정되기 쉬운 편(단정 금지)")
            elif grp:
                out.append("[퇴기] 연지가 방합에 들지만 일간과 비겁·인성 관계가 아니라 스스로 길을 열어야 하는 자립형이라 자격·전문 분야에 유리한 편(단정 금지)")
    except Exception:
        pass
    return out


def _gukse_gandu(el, gans):
    """국(오행 el)이 완성됐을 때 천간이 국세를 건드리는지(간두반복/설기/무반복). gans=[년간,월간,일간,시간]"""
    try:
        if not gans or len(gans) < 4:
            return ""
        nm = ["년간", "월간", "일간", "시간"]
        rep, sul = [], []
        for i in (0, 1, 3):                                    # 일간(본인)은 제외
            g = _to_hanja(gans[i]) if gans[i] else None
            x = _G_EL.get(g)
            if not x or x == el:
                continue
            if _EL_GEUK[x] == el or _EL_SAENG[x] == el:
                rep.append(f"{nm[i]} {g}")
            elif _EL_SAENG[el] == x:
                sul.append(f"{nm[i]} {g}")
        if rep:
            return ("[간두반복] 모인 기운을 천간(" + "·".join(rep) + ")이 겉에서 건드려, 한쪽으로 뭉친 힘이 매끄럽게 흐르지 못하고 일이 꼬이거나 반복되기 쉬움(단정 금지)")
        if sul:
            return ("[간두설기] 모인 기운이 천간(" + "·".join(sul) + ")으로 자연스럽게 빠져나가 흐름이 순탄한 편")
        return "[간두무반복] 모인 기운을 건드리는 천간이 없어 국의 힘이 흐트러지지 않고 그대로 유지됨"
    except Exception:
        return ""


def get_jiji_samhap_bangap_fact(yb, mb, db, hb, ds=None, gans=None, yong=None):
    """지지 삼합·방합 사실문: 세 글자가 모두 모인 완성 여부, 반합(가운데 글자 포함), 합을 흔드는 충·형·해"""
    try:
        names = ["년지", "월지", "일지", "시지"]
        brs = [_to_hanja(b) if b is not None else "-" for b in (yb, mb, db, hb)]
        SAMHAP = [("목국", ('亥', '卯', '未'), '甲'), ("화국", ('寅', '午', '戌'), '丙'),
                  ("금국", ('巳', '酉', '丑'), '庚'), ("수국", ('申', '子', '辰'), '壬')]
        BANGHAP = [("목", ('寅', '卯', '辰')), ("화", ('巳', '午', '未')),
                   ("금", ('申', '酉', '戌')), ("수", ('亥', '子', '丑'))]
        CH = {'子':'午','午':'子','丑':'未','未':'丑','寅':'申','申':'寅','卯':'酉','酉':'卯','辰':'戌','戌':'辰','巳':'亥','亥':'巳'}
        HYUNG = [{'子','卯'}, {'寅','巳'}, {'巳','申'}, {'寅','申'}, {'丑','戌'}, {'戌','未'}, {'丑','未'}]
        HAE = [{'子','未'}, {'丑','午'}, {'寅','巳'}, {'卯','辰'}, {'申','亥'}, {'酉','戌'}]

        def _pos(letters):
            return "·".join(f"{names[i]} {brs[i]}" for i in range(4) if brs[i] in letters)

        def _damage(members):
            out = []
            for m in members:
                for i in range(4):
                    o = brs[i]
                    if o in members or o in ("-", "?", ""):
                        continue
                    if CH.get(m) == o:
                        out.append(f"{names[i]} {o}이(가) {m}과 충")
                    elif {m, o} in HYUNG:
                        out.append(f"{names[i]} {o}이(가) {m}과 형")
                    elif {m, o} in HAE:
                        out.append(f"{names[i]} {o}이(가) {m}과 해")
            return out

        lines = []
        for nm, mem, rep in SAMHAP:
            have = [x for x in mem if x in brs]
            if len(have) == 3:
                s = f"[삼합 완성] {_pos(mem)}이(가) 모여 {nm} 삼합이 완성됨"
                try:
                    if ds:
                        s += f" (일간 기준 {get_group_ss(get_ss(ds, rep))}의 기운이 크게 모임)"
                except Exception:
                    pass
                if brs[1] in mem:
                    s += ". 월지가 포함되어 계절의 힘을 얻음"
                _el = _G_EL[rep]
                if gans and len(gans) >= 4:
                    _gs = [_to_hanja(g) for g in gans if g]
                    _shown = [g for g in _gs if _G_EL.get(g) == _el]
                    if _shown:
                        s += f". 왕지({mem[1]})의 기운이 천간({'·'.join(_shown)})에도 드러나 겉으로도 힘이 나타남"
                    else:
                        s += f". 왕지({mem[1]})의 기운이 천간에는 드러나지 않아 힘이 겉으로 크게 드러나지는 않고 속으로 모여 있음"
                    _gd = _gukse_gandu(_el, gans)
                    if _gd:
                        s += ". " + _gd
                    _iw = _gukse_ilwon(_el, ds, gans, "삼합")
                    if _iw:
                        s += ". " + _iw
                _hh = _gukse_hee(_el, yong)
                if _hh:
                    s += ". " + _hh
                dmg = _damage(mem)
                if dmg:
                    s += ". 다만 " + ", ".join(dmg) + "을 이루어 결속이 일부 흔들릴 수 있음"
                lines.append(s)
            elif len(have) == 2:
                if mem[1] in have:
                    _kind = "생지반합" if mem[0] in have else "고지반합"
                    _miss = [x for x in mem if x not in have][0]
                    _tail = (f"일지가 포함되어 있어 나머지 한 글자({_miss})가 운에서 오면 삼합이 완성됨" if brs[2] in have
                             else "일지가 들어 있지 않은 반합이라 운의 판단에는 쓰지 않는 참고 사항")
                    lines.append(f"[반합] {_pos(have)}이(가) {nm} 반합({_kind}, 가운데 글자 포함)을 이룸. 완성된 삼합보다 힘이 약한 합이며, {_tail}")
                else:
                    lines.append(f"[공합] {_pos(have)}은(는) {nm} 삼합의 양 끝 글자만 있어 합의 힘이 약함(멀리서 은근히 마음이 기우는 정도로 한 구절만, 합이 이루어졌다고 단정 금지)")
        for nm, mem in BANGHAP:
            have = [x for x in mem if x in brs]
            if len(have) == 3:
                s = f"[방합 완성] {_pos(mem)}이(가) 모여 {nm} 기운의 방합이 완성됨"
                if brs[1] == mem[1]:
                    s += ". 월지가 계절의 중심 글자라 계절의 힘이 강함"
                elif brs[1] in mem:
                    s += ". 월지가 포함되어 계절의 힘을 일부 얻음"
                _el = nm
                if gans and len(gans) >= 4:
                    _gs = [_to_hanja(g) for g in gans if g]
                    _shown = [g for g in _gs if _G_EL.get(g) == _el]
                    if _shown:
                        s += f". 같은 기운이 천간({'·'.join(_shown)})에도 드러나 힘이 매우 강함"
                    _gd = _gukse_gandu(_el, gans)
                    if _gd:
                        s += ". " + _gd
                    _iw = _gukse_ilwon(_el, ds, gans, "방합")
                    if _iw:
                        s += ". " + _iw
                _hh = _gukse_hee(_el, yong)
                if _hh:
                    s += ". " + _hh
                for _bf in _bang_flow(brs, mem, ds):
                    s += ". " + _bf
                lines.append(s)
            elif len(have) == 2:
                _miss = [x for x in mem if x not in have][0]
                if mem[1] in have:
                    _s2 = f"[방합 기세] {_pos(have)}이(가) {nm} 기운으로 뚜렷하게 쏠리는 기세를 보임(방합이 완성된 것은 아니며, 나머지 한 글자({_miss})가 운에서 오면 방합이 완성됨. 일지가 들어 있지 않아도 운의 영향을 받음)"
                    for _bf in _bang_flow(brs, mem, ds):
                        _s2 += ". " + _bf
                    lines.append(_s2)
                else:
                    lines.append(f"[방합 기세] {_pos(have)}은(는) {nm} 기운으로 약하게 기우는 정도의 기세(방합이 아님. 멀리서 은근히 마음이 기우는 정도로 한 구절만, 합이 이루어졌다고 단정 금지. 다만 가운데 글자({_miss})가 운에서 오면 방합이 완성되어 힘이 뚜렷해짐)")
        try:
            _sp = [(nm2[0], mem2[1] in brs) for nm2, mem2, rep2 in SAMHAP if len([x for x in mem2 if x in brs]) == 2]
            _bp = [(nm2, mem2[1] in brs) for nm2, mem2 in BANGHAP if len([x for x in mem2 if x in brs]) == 2]
            _n = 0
            for a, wa in _sp:
                for b, wb in _bp:
                    if a == b or _n >= 2 or not (wa or wb):
                        continue
                    if _EL_SAENG[a] == b or _EL_SAENG[b] == a:
                        lines.append(f"[국 혼재] 원국에 {a} 기운의 삼합 기세와 {b} 기운의 방합 기세가 함께 있음: 두 기운이 서로 돕는 구조라 운에서 어느 것이 이루어져도 힘을 얻는 편(단정 금지)")
                    else:
                        lines.append(f"[국 혼재] 원국에 {a} 기운의 삼합 기세와 {b} 기운의 방합 기세가 함께 있음: 두 기운이 서로 부딪쳐 운에 따라 어수선해지기 쉬운 편(흉하다고 단정하지 말 것)")
                    _n += 1
        except Exception:
            pass
        if not lines:
            return "지지에 삼합·방합과 관련된 모임은 사실문에 없음"
        return "[지지 삼합·방합 사실] " + " / ".join(lines)
    except Exception:
        return "지지 삼합·방합 정보 없음"


# ---- 육합 6쌍의 개별 특성(합충형해파 책 55~60쪽): 원국 성격 / 행운에서 그 글자가 올 때의 흐름 ----
_YUKHAP_TRAIT = {
    frozenset(('子', '丑')): ("생각이 깊고 관조적이라 행동하기 전에 오래 헤아리는 편이고, 실행으로 옮기는 힘은 약해지기 쉬움",
                              "새 일을 구상하고 기획하는 때라서, 하던 일을 갑자기 멈추게 될 수 있어 속도를 조절하면 좋음"),
    frozenset(('寅', '亥')): ("서로 도우며 함께 이루려는 마음이 강하고, 어딘가에 참여하려는 의욕이 큼",
                              "참여하고 봉사하며 사회활동으로 바빠지기 쉽고, 성공을 향해 달려가는 흐름"),
    frozenset(('卯', '戌')): ("행동으로 옮겨 결과를 확인하며 나아가는 편",
                              "분주해져 놓치는 것이 생기기 쉬우니 점검과 확인을 한 번 더 하면 좋음"),
    frozenset(('辰', '酉')): ("다정하고 관심이 많아 지나치면 과잉 친절이나 잔소리가 되기 쉬움",
                              "남의 일에 간여하다 갈등이 생기기 쉽고, 내가 준 도움을 크게 여겨 섭섭함이 커질 수 있음"),
    frozenset(('巳', '申')): ("지난 일을 돌아보는 마음이 커서 과거에 마음이 머물기 쉬움",
                              "회상·추억·그리움·아쉬움이 올라오기 쉽고, 시작은 좋은데 마무리가 아쉬울 수 있어 계약이나 시험은 마무리를 챙길 것"),
    frozenset(('午', '未')): ("자신이 최고라 여기거나 받는 데 익숙해, 현재 상태가 유지되기를 바라는 마음",
                              "현실을 바꾸기보다 안주하려는 마음이 커지고 사람들과 거리를 두기 쉬움"),
}

def _get_jiji_yukhap_core(yb, mb, db, hb):
    """지지 육합 사실문: 붙어 있는 두 지지(년-월, 월-일, 일-시)의 육합만 찾기, 강도, 쟁합, 흔들림, 삼합과 겹침"""
    try:
        names = ["년지", "월지", "일지", "시지"]
        brs = [_to_hanja(b) if b is not None else "-" for b in (yb, mb, db, hb)]
        YUK = {frozenset(('子', '丑')): "강", frozenset(('午', '未')): "강",
               frozenset(('寅', '亥')): "중", frozenset(('巳', '申')): "중",
               frozenset(('卯', '戌')): "약", frozenset(('辰', '酉')): "약"}
        STR_TXT = {"강": "서로 당기는 힘이 가장 센 쌍(책의 거리 모델 기준, 참고)",
                   "중": "서로 당기는 힘이 중간쯤인 쌍(책의 거리 모델 기준, 참고)",
                   "약": "서로 당기는 힘이 비교적 약한 쌍(책의 거리 모델 기준, 참고)"}
        CH = {'子':'午','午':'子','丑':'未','未':'丑','寅':'申','申':'寅','卯':'酉','酉':'卯','辰':'戌','戌':'辰','巳':'亥','亥':'巳'}
        HYUNG = [{'子','卯'}, {'寅','巳'}, {'巳','申'}, {'寅','申'}, {'丑','戌'}, {'戌','未'}, {'丑','未'}]
        HAE = [{'子','未'}, {'丑','午'}, {'寅','巳'}, {'卯','辰'}, {'申','亥'}, {'酉','戌'}]
        PA = [{'子','酉'}, {'丑','辰'}, {'寅','亥'}, {'卯','午'}, {'巳','申'}, {'戌','未'}]
        SAMHAP = [("목국", ('亥', '卯', '未')), ("화국", ('寅', '午', '戌')),
                  ("금국", ('巳', '酉', '丑')), ("수국", ('申', '子', '辰'))]

        pairs = []
        for i in range(4):
            for j in range(i + 1, 4):
                k = frozenset((brs[i], brs[j]))
                if brs[i] != brs[j] and k in YUK:
                    pairs.append((i, j, YUK[k]))
        if not pairs:
            return "지지에 육합을 이루는 글자 쌍은 사실문에 없음"
        def _hit(letter, own):
            out = []
            for i in range(4):
                if i in own or brs[i] in ("-", "?", ""):
                    continue
                o = brs[i]
                if CH.get(letter) == o:
                    out.append(f"{names[i]} {o}이(가) {letter}과 충")
                elif {letter, o} in HYUNG:
                    out.append(f"{names[i]} {o}이(가) {letter}과 형")
                elif {letter, o} in HAE:
                    out.append(f"{names[i]} {o}이(가) {letter}과 해")
                elif {letter, o} in PA:
                    out.append(f"{names[i]} {o}이(가) {letter}과 파")
            return out

        cnt = {}
        for i, j, _ in pairs:
            if j - i != 1:
                continue
            cnt[i] = cnt.get(i, 0) + 1
            cnt[j] = cnt.get(j, 0) + 1

        lines = []
        for i, j, s in pairs:
            adj = (j - i == 1)
            if adj:
                txt = f"[육합] {names[i]} {brs[i]}과(와) {names[j]} {brs[j]}이(가) 육합을 이룸"
                txt += "(바로 이웃함)"
            else:
                txt = f"[격합] {names[i]} {brs[i]}과(와) {names[j]} {brs[j]}이(가) 사이에 다른 글자를 두고 멀리서 육합을 이룸(떨어져 있어 당기는 힘은 약하게 작용함. 고객 글에는 '멀리서 은근히 당기는 정도'로 한 구절만, 합이 단단히 이루어졌다고 단정 금지)"
            txt += f". {STR_TXT[s]}"
            dmg = _hit(brs[i], (i, j)) + _hit(brs[j], (i, j))
            if frozenset((brs[i], brs[j])) in (frozenset(('寅', '亥')), frozenset(('巳', '申'))):
                dmg.append("이 쌍 자체가 합이면서 서로 파·형의 성질도 겸하는")
            if dmg:
                txt += ". 다만 " + ", ".join(dmg) + " 관계가 걸려 있어 합의 당김이 일부 흔들릴 수 있음"
            over = []
            for p in (i, j):
                partner = j if p == i else i
                for nm, mem in SAMHAP:
                    if brs[p] not in mem:
                        continue
                    for q in range(4):
                        if q in (p, partner) or brs[q] not in mem or brs[q] == brs[p]:
                            continue
                        if mem[1] in (brs[p], brs[q]):
                            over.append(f"{names[p]} {brs[p]}은(는) {names[q]} {brs[q]}과(와) {nm} 반합으로도 당겨짐")
            if over:
                txt += ". 또한 " + ", ".join(over) + "(한 글자가 두 방향으로 당겨지는 구조)"
            if adj and 2 in (i, j) and frozenset((brs[i], brs[j])) in _YUKHAP_TRAIT:
                txt += f". [성격] 일지가 든 합이라 본인의 마음 습관으로 나타남: {_YUKHAP_TRAIT[frozenset((brs[i], brs[j]))][0]}(고객 글에는 '육합'이나 글자 이름을 쓰지 말고 성격만 부드럽게 한 문장)"
            lines.append(txt)
        for p, c in cnt.items():
            if c >= 2:
                lines.append(f"[쟁합] {names[p]} {brs[p]}이(가) 둘 이상의 글자와 동시에 육합을 이룸: 한쪽으로 마음이 모이기 어렵고 여러 곳에 당겨지는 구조")
        lines.append("육합은 상대 힘을 줄이는 합이 아니라 서로 당겨 묶이는 합이며, 삼합처럼 오행이 바뀌는 것이 아니므로 합화로 단정하지 말 것")
        return "[지지 육합 사실] " + " / ".join(lines)
    except Exception:
        return "지지 육합 정보 없음"

# ── 지지충 (합충형해파 책 71~90쪽): 이웃한 충만 인정, 일지충·연지충 구분, 육충 개별 특성 ──
_CHUNG_TRAIT = {
    frozenset(('寅', '申')): ("겉으로는 반듯해도 속마음이 오락가락해 변덕이 생기기 쉽고, 긴장이 쌓이면 속이 불편해지기 쉬움. 이동·거처·직장 변화가 잦은 편",
                              "움직임과 변화의 기회가 오는 때. 서두르면 몸의 움직임과 이동길을 조심할 것. 변화를 잘 타면 오히려 기회가 되는 편", "발복"),
    frozenset(('巳', '亥')): ("생각과 감정이 엇갈려 마음이 들뜨거나 불안해지기 쉬움. 이동이 잦고 일이 한 번 뒤집히면 힘이 드는 편이나 잘 풀리면 뜻밖의 수확도 있음",
                              "이동·변화가 많아 지치기 쉬운 때라 지키는 편이 유리함. 심장을 살피고 무리하지 말고 쉬어 갈 것", "흉화"),
    frozenset(('子', '午')): ("의욕은 강한데 결과가 더디고 남의 간섭을 싫어함. 신중히 따져야 하는 구조이며 거처·일의 이동이 있는 편",
                              "신중하게 가려야 하는 때. 서두르면 재물이 새기 쉽고, 잘 가리면 오히려 기회가 열림", "발복"),
    frozenset(('卯', '酉')): ("자신을 멋지게 드러내고 싶어 한곳에 오래 머물기 힘들고 바쁜 편. 감정 기복과 사람 사이 신뢰가 흔들리는 것을 조심할 것",
                              "사람 관계의 신뢰를 점검할 때. 무리하지 말고 쉬어 갈 것", "흉화"),
    frozenset(('辰', '戌')): ("고집이 세고 속내를 잘 드러내지 않음. 시비·구설에 휘말리기 쉽고 업무 변동이 많은 편",
                              "말이 많아지고 따지기 쉬운 때. 구설·서류·시비 조심", "흉화"),
    frozenset(('丑', '未')): ("꼼꼼하고 인정이 많지만 호불호가 뚜렷하고 감정의 굴곡이 있음. 이것저것 손대지만 흥미 붙이기 어렵고 한번 정착하면 오래 머묾. 정신세계·교육·봉사에 관심",
                              "호흡기·소화기 관리. 子午 운이 오면 충이 풀려 숨통이 트이는 때", "발복"),
}
_CHUNG_TEND = {"발복": "충운에 변화가 기회·발복으로 이어지기도 하는 쌍", "흉화": "충운에 흉화가 더해지기 쉬운 쌍이라 조심이 필요"}

def get_jiji_chung_fact(yb, mb, db, hb):
    """지지 충 사실문: 이웃한 충만 인정(일지충=일-월·일-시, 연지충=년-월), 떨어진 충은 참고만, 육충 개별 성격"""
    try:
        names = ["년지", "월지", "일지", "시지"]
        brs = [_to_hanja(b) if b is not None else "-" for b in (yb, mb, db, hb)]
        CH = {'子':'午','午':'子','丑':'未','未':'丑','寅':'申','申':'寅','卯':'酉','酉':'卯','辰':'戌','戌':'辰','巳':'亥','亥':'巳'}
        YUK = {frozenset(p) for p in ("子丑", "午未", "寅亥", "巳申", "卯戌", "辰酉")}
        lines = []
        for i in range(4):
            for j in range(i + 1, 4):
                a, b = brs[i], brs[j]
                if a in ("-", "?", "") or b in ("-", "?", "") or CH.get(a) != b:
                    continue
                pr = frozenset((a, b))
                if j - i != 1:
                    lines.append(f"[격충] {names[i]} {a}과 {names[j]} {b}은 사이에 다른 글자를 두고 멀리서 충을 이룸(떨어져 있어 부딪힘은 약하게 작용함. 고객 글에는 '멀리서 은근히 부딪히는 기운' 정도로 한 구절만, 큰 변동이나 흉으로 단정 금지)")
                    continue
                weak = []
                for k in (i - 1, j + 1):
                    if 0 <= k < 4 and brs[k] not in ("-", "?", ""):
                        L = a if k == i - 1 else b
                        if frozenset((L, brs[k])) in YUK:
                            weak.append(f"{names[k]} {brs[k]}이(가) {L}과 육합")
                wtxt = (". 다만 " + ", ".join(weak) + "이라 충의 힘이 묶여 약해질 수 있음") if weak else ""
                if 2 in (i, j):
                    tr = _CHUNG_TRAIT.get(pr)
                    lines.append(f"[일지충] {names[i]} {a}과 {names[j]} {b}이 바로 이웃해 충을 이룸(일지가 든 충이라 십성의 흉화와 변동이 드러나기 쉬움)"
                                 + wtxt + (f". [성격] {tr[0]}. [경향] {_CHUNG_TEND[tr[2]]}(고객 글에는 '충'이라는 말과 글자 이름을 쓰지 말고 성격·경향만 한두 문장, 단정 금지)" if tr else ""))
                else:
                    lines.append(f"[연지충] {names[i]} {a}과 {names[j]} {b}이 바로 이웃해 충을 이룸: 초년·집안·윗사람과 관련해 마음의 부조화가 생기는 정도로만 보고, 운과 무관하며 본인 자신이 흔들리는 것처럼 풀지 말 것" + wtxt)
        if not lines:
            return "지지에 서로 충하는 글자 쌍은 사실문에 없음"
        lines.append("충은 서로 부딪히며 변화를 만드는 움직임이라 나쁜 일로만 단정하지 말 것. 일지-월지, 일지-시지, 연지-월지처럼 이웃한 충이 본격적인 충이고, [격충]으로 적힌 떨어진 쌍은 약하게 작용하는 기운으로 한 구절만 풀 것")
        return "[지지 충 사실] " + " / ".join(lines)
    except Exception:
        return "지지 충 정보 없음"

# ── 지지형 (합충형해파 책 92~108쪽): 삼형(인사신·축술미) 성격, 위치별 의미, 이웃한 자묘형·병존 자형 ──
_HYUNG_SETS = {"인사신": {'寅', '巳', '申'}, "축술미": {'丑', '戌', '未'}}
_HYUNG_PAIRS = {frozenset(p) for p in ("寅巳", "巳申", "寅申", "丑戌", "戌未", "丑未")}
_HYUNG_TRAIT = {
    "인사신": "일을 서둘러 결과를 얻으려 하고 자기 확신이 강해 융통성이 부족해 보일 수 있음. 제 것을 챙기는 데 마음이 급해지기 쉬움. 전문 영역이나 책임이 큰 일에서 힘을 내는 구조",
    "축술미": "자기만의 세계를 지키며 속내를 잘 드러내지 않고 이해타산을 따지는 편. 한번 틀어지면 고집으로 관계가 소원해지기 쉬움. 재물 성취에는 유리한 구조",
}
_HYUNG_POS = {(0, 1): "연지와 월지가 맺는 형: 어릴 적부터 윗사람·직장에서 스스로 길을 개척하려 애쓰는 시기(충이 겹치면 충의 부정이 먼저 드러남)",
              (1, 2): "월지와 일지가 맺는 형: 부모형제나 윗사람과 마찰이 있다가 풀리는 굴곡이 있는 시기",
              (2, 3): "일지와 시지가 맺는 형: 직장과 주거의 이동, 가정·자녀 일에 신경 쓸 일이 생기기 쉬운 시기"}
_JAHYUNG_TRAIT = {
    '辰': "이지적이고 혼자 있으려는 경향. 냉정해 보여 사람과 거리가 생기기 쉬움",
    '午': "주장이 강하고 다혈질이며 앞장서다 말이 화근이 되기 쉬움",
    '酉': "욱하고 예민하며 신경이 날카로워지기 쉬움",
    '亥': "의욕이 꺾이면 게으르고 비관적이 되며 시기심과 변덕이 생기기 쉬움",
}
_HYUNG_GUIDE = "사주 전체의 흐름과 균형에 따라 길흉이 크게 달라질 수 있으니 한쪽으로 단정하지 말 것"

def get_jiji_hyung_fact(yb, mb, db, hb, ds=None):
    """지지 형 사실문: 인사신·축술미(위치 무관, 위치별 의미), 이웃한 자묘형, 병존 자형(辰午酉亥)만 인정"""
    try:
        names = ["년지", "월지", "일지", "시지"]
        brs = [_to_hanja(b) if b is not None else "-" for b in (yb, mb, db, hb)]
        valid = lambda x: x not in ("-", "?", "")
        lines = []
        for nm, T in _HYUNG_SETS.items():
            have = [x for x in brs if x in T]
            hs = set(have)
            if len(hs) >= 2:
                lines.append(f"[{nm} 형 성격] 원국에 {'·'.join(sorted(hs, key=brs.index))}이(가) 있어 형이 성립(위치가 떨어져 있어도 작용): {_HYUNG_TRAIT[nm]}(고객 글에는 글자 이름 없이 성격만 한 문장)")
                if ds:
                    _gs = []
                    for x in sorted(hs, key=brs.index):
                        sp = _ss_plain(ds, x)
                        if sp and sp not in _gs:
                            _gs.append(sp)
                    if _gs:
                        lines.append("[형 십성] 형에 걸린 글자가 맡은 영역: " + ", ".join(_gs) + " — 그 영역에서 마찰·변동이 생기기 쉬우니 신중히(비겁=사람 관계·지나친 습관, 식상=건강·직업 변화·자녀, 재성=사업 기복·부부 조율·씀씀이, 관성=사고 주의·이동, 인성=어머니 건강·문서 계약 신중. 단정 금지, 고객 글에 십성 용어 금지)")
                for i in range(3):
                    a, b = brs[i], brs[i + 1]
                    if a in T and b in T and a != b:
                        lines.append(f"[형 위치] {names[i]} {a}과 {names[i + 1]} {b}이 이웃해 형을 이룸 — {_HYUNG_POS[(i, i + 1)]}")
        for i in range(4):
            for j in range(i + 1, 4):
                a, b = brs[i], brs[j]
                if not (valid(a) and valid(b)):
                    continue
                if frozenset((a, b)) == frozenset(('子', '卯')):
                    if j - i == 1:
                        lines.append(f"[자묘형] {names[i]} {a}과 {names[j]} {b}이 붙어 있어 형이 성립: 말투와 예의, 감정의 결이 어긋나 서운함이 쌓이기 쉽고 독자적으로 밀고 가려는 고집과 성취욕이 강한 편")
                    else:
                        lines.append(f"{names[i]} {a}과 {names[j]} {b}은 자묘형의 글자 쌍이나 떨어져 있어 형으로 보지 않고 참고만")
                elif a == b and a in _JAHYUNG_TRAIT:
                    if j - i == 1:
                        lines.append(f"[병존 자형] {names[i]} {a}과 {names[j]} {b}이 같은 글자로 붙어 있음: {_JAHYUNG_TRAIT[a]}(고객 글에는 글자 이름 없이 성격만 한 문장)")
                    else:
                        lines.append(f"{names[i]} {a}과 {names[j]} {b}은 같은 글자이나 떨어져 있어 자형으로 보지 않고 참고만")
        if not lines:
            return "지지에 형으로 볼 글자 쌍은 사실문에 없음"
        lines.append(_HYUNG_GUIDE)
        return "[지지 형 사실] " + " / ".join(lines)
    except Exception:
        return "지지 형 정보 없음"

# ── 지지해 (합충형해파 책 109~114쪽): 이웃한 해만 인정, 위치별 의미, 6쌍 성격, 방해받는 육합 상대의 십성 ──
_HAE_PAIRS = {frozenset(p) for p in ("寅巳", "卯辰", "申亥", "子未", "丑午", "酉戌")}
_YH_PARTNER = {'子': '丑', '丑': '子', '寅': '亥', '亥': '寅', '卯': '戌', '戌': '卯', '辰': '酉', '酉': '辰', '巳': '申', '申': '巳', '午': '未', '未': '午'}
_HAE_COMMON = "합으로 이어질 인연이 가로막혀 일이 늦어지고 막판에 포기하고 싶어지기 쉬운 어긋남. 충이나 형보다 약하지만 가볍게 볼 수 없음"
_HAE_TRAIT = {
    frozenset("寅巳"): "마무리가 어긋나기 쉽고 부모형제나 부부 사이 마음을 맞추는 데 노력이 필요함. 위장·인후·어깨를 살피는 것이 좋음",
    frozenset("卯辰"): "형제 사이 서운함이 생기기 쉽고 시작한 일의 끝맺음이 약하며 돈이 새기 쉬움. 위장·허리·간을 살피는 것이 좋음",
    frozenset("申亥"): "일이 늦어지다 성사가 흔들리기 쉽고 부모형제나 배우자와 마음을 맞추는 데 노력이 필요함. 대장·위장·폐를 살피는 것이 좋음",
    frozenset("子未"): "작은 오해와 서운함이 쌓이기 쉬움. 허리·신장·심장을 살피는 것이 좋음",
    frozenset("丑午"): "가까운 사이에 말다툼이 잦고 예민해지기 쉬움. 피부·심장·신경을 살피는 것이 좋음",
    frozenset("酉戌"): "매사 지연되기 쉽고 부모형제를 의심하는 마음이 생기기 쉬움. 간·대장·피부를 살피는 것이 좋음",
}
_HAE_POS = {(0, 1): "연지와 월지가 맺는 해: 성장기 남에게 기대려는 마음이 강해지기 쉽고, 이후의 운과 무관하게 그 시기의 어긋남으로만 봄",
            (1, 2): "월지와 일지가 맺는 해: 형제와 인연이 엷거나 배우자 기운이 약할 수 있음(여성은 더 신경 쓸 부분). 운에 따라 달라짐",
            (2, 3): "일지와 시지가 맺는 해: 배우자·자녀와의 정이 아쉽거나 노년의 외로움·건강을 미리 살피는 것이 좋음. 운에 따라 달라짐"}
_SS_GROUP = {"비견": "비겁", "겁재": "비겁", "식신": "식상", "상관": "식상", "편재": "재성", "정재": "재성",
             "편관": "관성", "정관": "관성", "편인": "인성", "정인": "인성"}
_SS_PLAIN = {"비겁": "형제·동료·경쟁자", "식상": "표현·재능", "재성": "재물·아버지",
             "관성": "직장·명예", "인성": "학업·문서·어머니"}
def _ss_plain(ds, ch):
    """일간(ds)과 지지 글자(ch)의 십성 묶음을 쉬운 말과 함께 돌려줌. 일간 없으면 빈 문자열."""
    try:
        if not ds:
            return ""
        g = _SS_GROUP.get(get_ss(ds, ch))
        return f"{g}({_SS_PLAIN[g]})" if g else ""
    except Exception:
        return ""

def get_jiji_hae_fact(yb, mb, db, hb, ds=None):
    """지지 해 사실문: 이웃한 해만 인정, 위치별 의미, 6쌍 성격, 방해받는 육합 상대(십성은 일간이 있을 때)"""
    try:
        names = ["년지", "월지", "일지", "시지"]
        brs = [_to_hanja(b) if b is not None else "-" for b in (yb, mb, db, hb)]
        valid = lambda x: x not in ("-", "?", "")
        lines = []
        for i in range(4):
            for j in range(i + 1, 4):
                a, b = brs[i], brs[j]
                if not (valid(a) and valid(b)) or frozenset((a, b)) not in _HAE_PAIRS:
                    continue
                if j - i != 1:
                    lines.append(f"{names[i]} {a}과 {names[j]} {b}은 해의 글자 쌍이나 떨어져 있어 해로 보지 않고 참고만")
                    continue
                pr = frozenset((a, b))
                tg = []
                for ch in (a, b):
                    pt = _YH_PARTNER.get(ch)
                    sp = _ss_plain(ds, pt)
                    tg.append(f"{ch}과 합할 {pt}" + (f"의 {sp}" if sp else ""))
                lines.append(f"[해] {names[i]} {a}과 {names[j]} {b}이 바로 이웃해 해를 이룸 — {_HAE_POS[(i, j)]}. [성격] {_HAE_TRAIT[pr]}. "
                             f"방해받는 인연: {' / '.join(tg)}(고객 글에는 '해'라는 말과 글자 이름을 쓰지 말고 성격·경향만 한두 문장, 단정 금지)")
        if not lines:
            return "지지에 해로 볼 글자 쌍은 사실문에 없음"
        lines.append(_HAE_COMMON + ". " + _HYUNG_GUIDE)
        return "[지지 해 사실] " + " / ".join(lines)
    except Exception:
        return "지지 해 정보 없음"

# ── 지지파 (합충형해파 책 119~126쪽): 육파 6쌍, 이웃한 파만 인정, 왕지 십성·협파 지지 ──
_PA_PAIRS = {frozenset(p) for p in ("丑辰", "寅亥", "申巳", "午卯", "酉子", "戌未")}
_PA_WANG = {frozenset("丑辰"): "酉子", frozenset("寅亥"): "午卯", frozenset("申巳"): "子酉",
            frozenset("午卯"): "午卯", frozenset("酉子"): "酉子", frozenset("戌未"): "午卯"}
_PA_HYEP = {frozenset("丑辰"): "寅卯", frozenset("寅亥"): "子丑", frozenset("申巳"): "午未",
            frozenset("午卯"): "辰巳", frozenset("酉子"): "戌亥", frozenset("戌未"): "申酉"}
_PA_COMMON = "하던 일이나 관계가 중간에 끊겼다가 새 국면으로 바뀌기 쉬운 흐름. 좋고 나쁨은 사주 전체 흐름에 따라 달라 한쪽으로 단정하지 말 것"
_PA_POS = {(0, 1): "연지와 월지가 맺는 파: 성장기와 청년기에 윗사람·집안 일이 중간에 바뀌기 쉬움. 운과 무관하게 그 시기의 일로만 봄",
           (1, 2): "월지와 일지가 맺는 파: 부모형제나 직장, 배우자와 관련해 하던 일이 한 번 끊겼다 이어지기 쉬움. 운에 따라 달라짐",
           (2, 3): "일지와 시지가 맺는 파: 배우자·자녀와 말년의 일이 중간에 바뀌기 쉬워 미리 살펴 두면 좋음. 운에 따라 달라짐"}
_PA_EXTRA = {frozenset("寅亥"): "합도 함께 이루어 평소에는 서로 끌리는 사이인데 파 글자가 운으로 올 때 인연이 갑자기 끊기기 쉬움",
             frozenset("申巳"): "합과 형도 함께 이루어 평소에는 서로 끌리지만 파 글자가 운으로 올 때 끊기기 쉽고 압박과 마찰이 따를 수 있음",
             frozenset("酉子"): "신경이 예민해지고 생각이 꼬리를 물기 쉬움",
             frozenset("戌未"): "압박과 마찰이 함께 따라올 수 있음"}


def _ss_list_plain(ds, letters):
    out = []
    for ch in letters:
        sp = _ss_plain(ds, ch)
        if sp and sp not in out:
            out.append(sp)
    return ", ".join(out)


def get_jiji_pa_fact(yb, mb, db, hb, ds=None):
    """지지 파 사실문: 이웃한 파만 인정, 위치별 의미, 왕지 십성·협파 지지(십성은 일간이 있을 때)"""
    try:
        names = ["년지", "월지", "일지", "시지"]
        brs = [_to_hanja(b) if b is not None else "-" for b in (yb, mb, db, hb)]
        valid = lambda x: x not in ("-", "?", "")
        lines = []
        for i in range(4):
            for j in range(i + 1, 4):
                a, b = brs[i], brs[j]
                if not (valid(a) and valid(b)) or frozenset((a, b)) not in _PA_PAIRS:
                    continue
                if j - i != 1:
                    lines.append(f"{names[i]} {a}과 {names[j]} {b}은 파의 글자 쌍이나 떨어져 있어 파로 보지 않고 참고만")
                    continue
                pr = frozenset((a, b))
                wj = _ss_list_plain(ds, _PA_WANG[pr])
                ex = _PA_EXTRA.get(pr)
                lines.append(f"[파] {names[i]} {a}과 {names[j]} {b}이 바로 이웃해 파를 이룸 — {_PA_POS[(i, j)]}. "
                             + (f"어긋나는 영역: {wj}. " if wj else "")
                             + (f"[특성] {ex}. " if ex else "")
                             + "(고객 글에는 '파'라는 말과 글자 이름을 쓰지 말고 흐름만 한두 문장, 단정 금지)")
        if not lines:
            return "지지에 파로 볼 글자 쌍은 사실문에 없음"
        lines.append(_PA_COMMON)
        return "[지지 파 사실] " + " / ".join(lines)
    except Exception:
        return "지지 파 정보 없음"


def get_jiji_yukhap_fact(yb, mb, db, hb, ds=None):
    """지지 육합 + 충 + 형 + 해 + 파 사실을 함께 돌려줍니다(ds=일간은 선택: 있으면 십성까지 풀이)."""
    return (_get_jiji_yukhap_core(yb, mb, db, hb) + " // " + get_jiji_chung_fact(yb, mb, db, hb) + " // "
            + get_jiji_hyung_fact(yb, mb, db, hb, ds) + " // " + get_jiji_hae_fact(yb, mb, db, hb, ds)
            + " // " + get_jiji_pa_fact(yb, mb, db, hb, ds))

def get_cheongan_chung_fact(ys, ms, ds, hs=None):
    """천간 충 사실문: 이웃한 충(일간충의 순충·역충, 연월충), 일간이 걸리는지, 합이 충을 받는지, 일간 주변의 극"""
    try:
        names = ["년간", "월간", "일간", "시간"]
        gans = [_to_hanja(g) if g is not None else "-" for g in (ys, ms, ds, hs)]
        _CH = [{'甲','庚'}, {'乙','辛'}, {'丙','壬'}, {'丁','癸'}]
        _HP = [{'甲','己'}, {'乙','庚'}, {'丙','辛'}, {'丁','壬'}, {'戊','癸'}]
        _OH = {'甲':'木','乙':'木','丙':'火','丁':'火','戊':'土','己':'土','庚':'金','辛':'金','壬':'水','癸':'水'}
        _GEUK = {('木','土'), ('土','水'), ('水','火'), ('火','金'), ('金','木')}

        def _lab(k):
            if k == 2 or gans[k] in ("-", "?", ""):
                return gans[k]
            try:
                return f"{gans[k]}, {get_ss(ds, gans[k])}"
            except Exception:
                return gans[k]

        chung, far_chung, hap = [], [], []
        for i in range(4):
            for j in range(i + 1, 4):
                s = {gans[i], gans[j]}
                if s in _CH:
                    (chung if j - i == 1 else far_chung).append((i, j))
                elif s in _HP and j - i == 1:
                    hap.append((i, j))

        lines = []
        for i, j in chung:
            if (i, j) == (0, 1):
                lines.append(f"[연월충] {names[i]}({_lab(i)})과 {names[j]}({_lab(j)})이 바로 이웃해 충을 이룸: 월간이 본인에게 하는 역할이 어긋나 마음에 부조화가 생기는 정도로만 보고, 본인 자신이 충에 걸린 것처럼 풀지 말 것. 운과도 무관함")
            else:
                lines.append(f"{names[i]}({_lab(i)})과 {names[j]}({_lab(j)})이 바로 이웃해 충을 이룸: 서로 밀어내며 변화를 만드는 움직임")
        _CH_HEALTH = {frozenset(('甲','庚')): "어깨·뼈·근육", frozenset(('乙','辛')): "머리·치아·허리",
                      frozenset(('丙','壬')): "심장·신장", frozenset(('丁','癸')): "배·방광·심장"}
        for i, j in chung:
            if 2 in (i, j):
                o = j if i == 2 else i
                _dir = "[순충] 상대가 본인을 눌러 오는 방향의 충이라 충격이 큰 편" if (_OH.get(gans[o]), _OH.get(gans[2])) in _GEUK else "[역충] 본인이 상대를 눌러 가는 방향의 충이라 충격이 작은 편"
                lines.append(f"일간({gans[2]})이 이웃한 {names[o]}({_lab(o)})과 충: 일간 자신이 충에 걸림 / {_dir}")
                _hm = _CH_HEALTH.get(frozenset((gans[2], gans[o])))
                if _hm:
                    lines.append(f"[충 건강 메모] {_hm} 불편이 생기기 쉬운 편(건강 풀이에서만, 병명 단정 금지)")
        for i, j in hap:
            for m in (i, j):
                for a, b in chung:
                    if m in (a, b) and (a, b) != (i, j):
                        o = b if a == m else a
                        if o not in (i, j):
                            lines.append(f"{names[i]}({gans[i]})과 {names[j]}({gans[j]})의 합이 {names[o]}({gans[o]})의 충을 받아 합의 힘이 흔들림")
        for i, j in far_chung:
            lines.append(f"[격충] {names[i]}({gans[i]})과 {names[j]}({gans[j]})은 사이에 다른 글자를 두고 멀리서 충의 글자 쌍을 이룸(떨어져 있어 부딪힘은 약하게 작용함. 고객 글에는 '멀리서 은근히 부딪히는 기운' 정도로 한 구절만, 단정 금지)")
        for o in (1, 3):
            s = {gans[2], gans[o]}
            if s in _CH or s in _HP or gans[o] in ("-", "?", ""):
                continue
            a, b = _OH.get(gans[2]), _OH.get(gans[o])
            if (a, b) in _GEUK:
                lines.append(f"일간({gans[2]})이 이웃한 {names[o]}({_lab(o)})을 극함")
            elif (b, a) in _GEUK:
                lines.append(f"일간({gans[2]})이 이웃한 {names[o]}({_lab(o)})에게 극을 받음")
        if not lines:
            return "천간에 이웃한 충이나 일간과 관련된 극은 사실문에 없음"
        _has_chung = any(("충" in x) and ("극함" not in x) and ("극을 받음" not in x) and ("충으로 보지 않고" not in x) for x in lines)
        if _has_chung:
            lines.append("충은 서로 밀어내며 변화를 만드는 움직임이라 흔들림이면서 동시에 변화의 계기가 되기도 하므로, 나쁜 일로만 단정하지 말 것")
        else:
            lines.append("위 내용은 충이 아니라 극(눌러서 다루는 관계)이므로, 마음이 여러 방향으로 흔들린다거나 변화의 계기가 된다는 식으로 풀지 말고, 일간이 그 기운을 직접 다루고 눌러 쓰는 모습으로만 풀 것")
        return "[천간 충 사실] " + " / ".join(lines)
    except Exception:
        return "천간 충 정보 없음"

def get_ji_rel_show(me, target):
    """표시용: get_ji_rel_set 결과의 '암합'에 합을 이룬 천간을 붙인다. 예) 암합(丁壬)"""
    base = get_ji_rel_set(me, target)
    if "암합" not in base:
        return base
    _hp = {frozenset(p) for p in ("甲己", "乙庚", "丙辛", "丁壬", "戊癸")}
    _order = "甲乙丙丁戊己庚辛壬癸"
    pairs = []
    for a in JIJANGGAN.get(_to_hanja(me), []):
        for b in JIJANGGAN.get(_to_hanja(target), []):
            if a in _order and b in _order and frozenset((a, b)) in _hp:
                p = "".join(sorted((a, b), key=_order.index))
                if p not in pairs:
                    pairs.append(p)
    return base.replace("암합", "암합(" + "·".join(pairs) + ")") if pairs else base

def get_ji_rel_set(me, target):
    me, target = _to_hanja(me), _to_hanja(target)
    if not me or not target or me == "?" or target == "?" or me == target: return "자형" if me == target and me in "辰午酉亥" else "-"
    s, r = {me, target}, []
    if s in [{'申','子'}, {'子','辰'}, {'寅','午'}, {'午','戌'}, {'亥','卯'}, {'卯','未'}, {'巳','酉'}, {'酉','丑'}]: r.append("반합")
    if s in [{'寅','卯'}, {'卯','辰'}, {'巳','午'}, {'午','未'}, {'申','酉'}, {'酉','戌'}, {'亥','子'}, {'子','丑'}]: r.append("방합(미완)")
    if s in [{'子','丑'}, {'寅','亥'}, {'卯','戌'}, {'辰','酉'}, {'巳','申'}, {'午','未'}]: r.append("육합")
    if frozenset((me, target)) in _AMHAP_PAIRS: r.append("암합")
    if s in [{'子','午'}, {'丑','未'}, {'寅','申'}, {'卯','酉'}, {'辰','戌'}, {'巳','亥'}]: r.append("충")
    if s in [{'寅','巳'}, {'巳','申'}, {'寅','申'}, {'丑','戌'}, {'戌','未'}, {'丑','未'}, {'子','卯'}]: r.append("형")
    if s in [{'子','未'}, {'丑','午'}, {'寅','巳'}, {'卯','辰'}, {'申','亥'}, {'酉','戌'}]: r.append("해")
    if s in [{'子','酉'}, {'丑','辰'}, {'寅','亥'}, {'卯','午'}, {'巳','申'}, {'未','戌'}]: r.append("파")
    if s in [{'丑','午'}, {'卯','申'}, {'辰','亥'}, {'巳','戌'}]: r.extend(["원진", "귀문"])
    elif s in [{'子','酉'}, {'寅','未'}]: r.append("귀문")
    elif s in [{'寅','酉'}, {'子','未'}]: r.append("원진")
    if s == {'戌','亥'}: r.append("천라")
    if s == {'辰','巳'}: r.append("지망")
    return ", ".join(list(dict.fromkeys(r))) if r else "-"

def get_ji_rel_cell(me, target, me_idx, ci):
    """표시용(합충형파해 표 한 칸): 이웃한 글자끼리는 모든 관계를 보여주고,
    떨어진 글자는 육합은 '격합', 충은 '격충'으로 약하게 표시하며 해·파·자형·자묘형은 숨깁니다.
    삼합 양끝(공합)과 방합 양끝(공협)도 약한 합으로 표시합니다. me_idx, ci는 [시, 일, 월, 년] 순서 번호(0~3)."""
    r = get_ji_rel_set(me, target)
    _s = {_to_hanja(me), _to_hanja(target)}
    _extra = []
    if _s in [{'亥','未'}, {'寅','戌'}, {'申','辰'}, {'巳','丑'}]:
        _extra.append("공합")
    if _s in [{'寅','辰'}, {'巳','未'}, {'申','戌'}, {'亥','丑'}]:
        _extra.append("공협")
    if r == "-" and not _extra:
        return "-"
    _items = [x.strip() for x in r.split(",")] if r != "-" else []
    adj = abs(me_idx - ci) == 1
    out = []
    for t in _items + _extra:
        if t == "방합(미완)":
            t = "방합(기세)"
        if not adj:
            if t == "육합":
                out.append("격합")
                continue
            if t == "충":
                out.append("격충")
                continue
            if t in ("해", "파", "자형"):
                continue
            if t in ("원진", "귀문", "천라", "지망"):
                out.append("격" + t)
                continue
            if t == "형" and {_to_hanja(me), _to_hanja(target)} == {'子', '卯'}:
                continue
            if t == "형":
                out.append("격형")
                continue
        out.append(t)
    return ", ".join(out) if out else "-"

def get_ji_rel_rows_html(jjis):
    ji_rel_rows = ""
    for l_idx, r_idx in enumerate([1, 2, 0, 3]):
        cells = "".join([f"<td style='border:1px solid #444;'>{get_ji_rel_set(jjis[r_idx], jjis[ci])}</td>" for ci in range(4)])
        lbl = f"<td rowspan='4' class='header-cell-main' style='border:1px solid #444 !important; background:#f5f5f5;'>합충형해파</td>" if l_idx==0 else ""
        ji_rel_rows += f"<tr>{lbl}{cells}</tr>"
    return ji_rel_rows

GOEGANG_ILJU = {'戊辰', '戊戌', '庚辰', '庚戌', '壬辰', '壬戌'}

BAEKHO_GANJI = {'甲辰', '乙未', '丙戌', '丁丑', '戊辰', '壬戌', '癸丑'}

def get_general_shinsal_filtered(idx, gans, jjis, gender="남성"):
    # 🚨 한자 변환(_to_hanja) 전에, 원본 값이 비어있는지 먼저 확인 (변환 후엔 "-"가 ""로 바뀌어 감지 불가)
    if gans[idx] in ["?", "-", " ", ""] or jjis[idx] in ["?", "-", " ", ""]:
        return []
 
    gans = [_to_hanja(g) for g in gans]
    jjis = [_to_hanja(j) for j in jjis]
    dc, mc, yc = gans[1], gans[2], gans[3]
    dj, mj, yj = jjis[1], jjis[2], jjis[3]
    cur_g, cur_j = gans[idx], jjis[idx]
    gj = cur_g + cur_j
    noble, ausp, evil = [], [], []
 
    if cur_j in {'甲':'未丑','乙':'申子','丙':'酉亥','丁':'酉亥','戊':'未丑','己':'申子','庚':'未丑','辛':'午寅','壬':'卯巳','癸':'卯巳'}.get(dc,""): noble.append("천을귀인")
    _WD = {'寅':'丙','午':'丙','戌':'丙','巳':'庚','酉':'庚','丑':'庚','申':'壬','子':'壬','辰':'壬','亥':'甲','卯':'甲','未':'甲'}
    if cur_g == _WD.get(mj, ""): noble.append("월덕귀인")
    _TG = {'甲':'子午','乙':'子午','丙':'卯酉','丁':'卯酉','戊':'辰戌丑未','己':'辰戌丑未','庚':'寅亥','辛':'寅亥','壬':'巳申','癸':'巳申'}.get(dc, "")
    if _TG and idx in (1, 3) and yj in _TG and dj in _TG: noble.append("태극귀인")
    if cur_j in {'甲':'寅','乙':'卯','丙':'巳','丁':'午','戊':'巳','己':'午','庚':'申','辛':'酉','壬':'亥','癸':'子'}.get(dc,""): noble.append("천록귀인")
    if cur_j in {'甲':'巳','乙':'午','丙':'申','戊':'申','丁':'酉','己':'酉','庚':'亥','辛':'子','壬':'寅','癸':'卯'}.get(dc,""): noble.append("문창귀인")
    if cur_j in {'甲':'亥','乙':'子','丙':'寅','戊':'寅','丁':'卯','己':'卯','庚':'巳','辛':'午','壬':'申','癸':'酉'}.get(dc,""): noble.append("문곡귀인")
    if cur_j in {'甲':'亥','乙':'午','丙':'寅','戊':'寅','丁':'酉','己':'酉','庚':'巳','辛':'子','壬':'申','癸':'卯'}.get(dc,""): noble.append("학당귀인")
    _BOK = {'甲':'寅','乙':'丑','丙':'子','丁':'酉','戊':'申','己':'未','庚':'午','辛':'巳','壬':'辰','癸':'卯'}
    if cur_g == dc and _BOK.get(dc) == cur_j: noble.append("복성귀인")
    if cur_j in {'甲':'巳','乙':'午','丙':'巳','丁':'午','戊':'申','己':'酉','庚':'亥','辛':'子','壬':'寅','癸':'卯'}.get(dc,""): noble.append("천주귀인")
 
    if cur_j in {'甲':'亥','乙':'戌','丙':'申','戊':'申','丁':'未','己':'未','庚':'巳','辛':'辰','壬':'寅','癸':'丑'}.get(dc,""): noble.append("암록")
    if cur_j in {'甲':'寅','乙':'卯','丙':'巳','丁':'午','戊':'巳','己':'午','庚':'申','辛':'酉','壬':'亥','癸':'子'}.get(dc,""): ausp.append("건록")
    if cur_j in {'甲':'辰','乙':'巳','丙':'未','戊':'未','丁':'申','己':'申','庚':'戌','辛':'亥','壬':'丑','癸':'寅'}.get(dc,""): ausp.append("금여록")
    if gj in ["甲寅", "丙辰", "戊辰", "庚辰", "壬戌"]: ausp.append("일덕")
    if gj in ["乙丑", "己巳", "癸酉"] and idx in [0, 1]: ausp.append("금신")

    if gj in ["甲辰","乙未","丙戌","丁丑","戊辰","壬戌","癸丑"]: evil.append("백호대살")
    if gj in ["庚辰","庚戌","壬辰","壬戌","戊辰","戊戌"]: evil.append("괴강살")
    if cur_j in {'甲':'卯','丙':'午','戊':'午','庚':'酉','壬':'子'}.get(dc,""): evil.append("양인살")
    if cur_j in {'甲':'酉','乙':'戌','丙':'子','丁':'丑','戊':'子','己':'丑','庚':'卯','辛':'辰','壬':'午','癸':'未'}.get(dc,""): evil.append("비인살")
    if dj == '寅' and cur_j in ['寅', '巳', '申']: evil.append("탕화살")
    if dj == '午' and cur_j in ['辰', '午', '丑']: evil.append("탕화살")
    if dj == '丑' and cur_j in ['午', '未', '戌']: evil.append("탕화살")
    # if gj in ["乙卯","乙巳","乙未","乙丑","乙酉","乙亥","丁巳","己卯","己巳","己未","己酉","己亥","己丑","辛巳","癸巳"]: evil.append("곡각살")
    if cur_g in ['甲', '辛'] and cur_j in ['卯', '午', '申', '未']: evil.append("현침살")
 
    if gj in ["甲寅", "乙卯", "丙午", "丁巳", "戊辰", "戊戌", "己未", "己丑", "庚申", "辛酉", "壬子", "癸亥"]: evil.append("간여지동")
    if gender == "여성" and gj in ["甲寅","乙巳","丁巳","戊申","辛亥"]: evil.append("고란살")
    if gj in ["甲午", "丙戌", "戊辰", "庚辰", "壬戌", "乙巳", "丁亥", "己亥", "辛巳", "癸亥"]: evil.append("의처의부")
    if idx == 1 and gj in ["甲子", "乙亥", "丙寅", "丁卯", "戊午", "己巳", "庚辰", "庚戌", "辛丑", "辛未", "壬申", "癸酉"]: evil.append("효신살")
 
    dohwa_map = {'寅':'卯', '午':'卯', '戌':'卯', '申':'酉', '子':'酉', '辰':'酉', '巳':'午', '酉':'午', '丑':'午', '亥':'子', '卯':'子', '未':'子'}
    if cur_j == dohwa_map.get(yj, "") or cur_j == dohwa_map.get(dj, ""): evil.append("도화살")
    if gj in ["甲子", "乙巳", "丁卯", "庚午", "辛亥", "癸酉"]: evil.append("나체도화")
    if cur_j == {'甲':'午','丙':'寅','丁':'未','戊':'辰','庚':'戌','辛':'酉','壬':'子'}.get(dc, ""): evil.append("홍염살")
    # if gj in ["甲寅", "乙卯", "丁未", "戊戌", "己未", "庚申", "辛酉", "癸丑"]: evil.append("음욕살")
    if gender == "남성" and gj in ["甲寅", "甲申", "丁丑", "戊申", "己丑", "辛未", "壬寅", "癸未"]: evil.append("남연살")
    if gender == "여성" and gj in ["乙丑", "丙申", "丁丑", "己未", "庚寅", "辛未", "壬寅", "壬申"]: evil.append("여연살")
 
    if dj in ['卯','酉','戌'] and cur_j in ['卯','酉','戌'] and (jjis.count('卯') + jjis.count('酉') + jjis.count('戌')) >= 2: evil.append("철쇄개금")
    if idx == 1 and gj in ["丙午", "丁未", "戊午", "戊子", "己未", "己丑"]: evil.append("육수살")
    _PD = ["甲子", "甲辰", "丙寅", "丙辰", "丙戌"]
    if idx in (0, 1) and (gans[0] + jjis[0]) in _PD and (gans[1] + jjis[1]) in _PD: evil.append("평두살")
    if idx == 1 and gj in ["甲辰", "丙申", "丁未", "戊寅", "庚戌", "癸丑"]: evil.append("철사관")
 
    if gj in ["甲子", "甲午", "己卯", "己酉"]: ausp.append("진신")
    if gj in ["丙子", "丙午", "辛卯", "辛酉"]: evil.append("교신")
    if gj in ["丁丑", "丁未", "壬辰", "壬戌"]: evil.append("퇴신")

    # 책 13번 구추방해: 일주 10개 (시주에 있으면 말년·자식에게 비슷하게 작용)
    if idx == 1 and gj in ["乙卯", "乙酉", "戊午", "戊子", "己卯", "己酉", "辛卯", "辛酉", "壬午", "壬子"]: evil.append("구추방해")
    # 책 38번 신병: 일주 3개, 일·시에 같이 있으면 흉이 배로 커짐
     
    # 🚨 흉살 우선순위: 백호/괴강/양인은 무조건 표시, 현침살은 중요도 낮춰 맨 뒤로
    MUST_SHOW_EVIL = ["백호대살", "괴강살", "양인살"]
    EVIL_PRIORITY = [
        "간여지동", "고란살", "구추방해", "신병", "탕화살", "비인살",
        "홍염살", "나체도화", "도화살",
        "의처의부", "남연살", "여연살", "음욕살",
        "십악대패살", "철쇄개금", "철사관", "곡각살", "육수살", "평두살",
        "현침살", "교신성", "교신", "퇴신", "복신",
    ]

    noble = list(dict.fromkeys(noble))
    ausp = list(dict.fromkeys(ausp))
    evil = list(dict.fromkeys(evil))

    good_pool = noble + ausp
    MAX_GOOD = 4
    shown_good = good_pool[:MAX_GOOD]

    # 흉살: 반드시 표시할 것 먼저, 그다음 우선순위 목록 순서
    must_evil = [e for e in MUST_SHOW_EVIL if e in evil]
    rest_evil = [e for e in evil if e not in MUST_SHOW_EVIL]
    rest_evil.sort(key=lambda x: EVIL_PRIORITY.index(x) if x in EVIL_PRIORITY else 999)
    ordered_evil = must_evil + rest_evil

    MAX_TOTAL = 7
    remain = max(2, MAX_TOTAL - len(shown_good))  # 흉살은 최소 3개 보장
    rest_slots = max(0, remain - len(must_evil))
    shown_evil = must_evil + rest_evil[:rest_slots]

    result = []
    for n in shown_good:
        result.append(f"<span style='color:#0D47A1;'>{n}</span>")
    for e in shown_evil:
        result.append(f"<span style='color:#C62828;'>{e}</span>")
    return result

def get_general_shinsal_for_ai(idx, gans, jjis, gender="남성"):
    """AI 풀이용 신살 목록: 택일 전용 신살(십악대패살)은 뺀다. (사주표 화면용은 get_general_shinsal_filtered 그대로)"""
    return [s for s in (get_general_shinsal_filtered(idx, gans, jjis, gender) or [])
            if "십악대패" not in re.sub(r"<[^>]+>", "", str(s))]

def get_jijanggan_full(dg, ji):
    dg, ji = _to_hanja(dg), _to_hanja(ji)
    if ji in ["?", "-", " "]: return "-"
    raw = JIJANGGAN.get(ji, ['-','-','-'])
    res = "<div style='display:flex; flex-direction:column; height:100%; min-height:65px; gap:2px; padding:2px 0; margin:0;'>"
    for j in raw:
        if j != '-':
            ss_label = get_ss(dg, j)[:2]
            color_key = get_color(j)
            bg = {'목':'#2E7D32','화':'#C62828','토':'#F9A825','금':'#9E9E9E','수':'#212121'}.get(color_key, '#888')
            tc = 'white' if color_key != '토' else 'black'
            res += f"<div style='flex-grow:1; display:flex; align-items:center; justify-content:center; background:{bg}; color:{tc}; width:95%; margin:0 auto; font-size:12px; font-weight:900; border-radius:3px;'>{j} ({ss_label})</div>"
        else:
            res += "<div style='flex-grow:1; display:flex; align-items:center; justify-content:center; background:#f9f9f9; width:95%; margin:0 auto; color:#bbb; border-radius:3px; border:1px dashed #ddd;'>-</div>"
    return res + "</div>"

def get_jijanggan_pure(ji):
    ji = _to_hanja(ji)
    if ji in ["?", "-", " "]: return "-"
    raw = JIJANGGAN.get(ji, ['-','-','-'])
    clean_list = [j for j in raw if j != '-']
    return "·".join(clean_list) if clean_list else "-"

def _gyukgook_core(ds, ys, ms, hs, mb):
    ds, ys, ms, hs, mb = _to_hanja(ds), _to_hanja(ys), _to_hanja(ms), _to_hanja(hs), _to_hanja(mb)
    jg = JIJANGGAN.get(mb, [])
    if not jg: return "알수없음격", "지장간 정보가 없습니다."
 
    # 건록격: 월지가 일간의 건록 / 양인격: 양간이 월지에서 제왕 (12운성 기준)
    _GEONROK = {'甲': '寅', '乙': '卯', '丙': '巳', '丁': '午', '戊': '巳', '己': '午', '庚': '申', '辛': '酉', '壬': '亥', '癸': '子'}
    _YANGIN = {'甲': '卯', '丙': '午', '戊': '午', '庚': '酉', '壬': '子'}
    if mb == _GEONROK.get(ds, ""):
        return "건록격", f"월지 {mb}가 일간 {ds}의 건록(建祿)에 해당하여 건록격으로 정합니다."
    if mb == _YANGIN.get(ds, ""):
        if ds == '戊':
            return "양인격", f"월지 {mb}가 일간 {ds}의 제왕(帝旺)에 해당하여 폭발적 에너지인 양인격으로 봅니다."
        return "양인격", "월지 겁재 및 제왕으로 폭발적 에너지인 양인격입니다."

    def safe_get_ss(day_gan, target_char):
        if not target_char or target_char == "?": return "무명"
        return get_ss(day_gan, target_char)
 
    if mb in ["子", "午", "卯", "酉"]:
        core_ss = safe_get_ss(ds, mb)
        if core_ss in ["비견", "겁재"]:
            return "월겁격", f"월지 {mb}가 일간 {ds}와 같은 기운이므로 월겁격으로 삼습니다."
        return core_ss + "격", f"월지 {mb}의 순수한 기운인 {core_ss}을 그대로 격으로 삼습니다."
 
    target_gans = [ys, ms, hs]
    main_qi = jg[-1]
 
    def is_valid_gyuk(char):
        return safe_get_ss(ds, char) not in ["비견", "겁재"]
 
    if main_qi in target_gans and is_valid_gyuk(main_qi):
        return safe_get_ss(ds, main_qi) + "격", f"월지 {mb}의 정기(본기)인 {main_qi}이 천간에 투출하여 {safe_get_ss(ds, main_qi)}격이 되었습니다."
    if len(jg) >= 2 and jg[1] in target_gans and is_valid_gyuk(jg[1]):
        return safe_get_ss(ds, jg[1]) + "격", f"월지 {mb}의 중기인 {jg[1]}이 천간에 투출하여 {safe_get_ss(ds, jg[1])}격이 되었습니다."
    if len(jg) >= 1 and jg[0] in target_gans and is_valid_gyuk(jg[0]) and not (mb in ("寅", "申") and jg[0] == "戊"):   # 책: 寅·申의 초기 戊土는 격으로 쓰지 않음
        return safe_get_ss(ds, jg[0]) + "격", f"월지 {mb}의 여기인 {jg[0]}이 천간에 투출하여 {safe_get_ss(ds, jg[0])}격이 되었습니다."
 
    fallback_ss = safe_get_ss(ds, main_qi)
    if fallback_ss in ["비견", "겁재"]:
        return "월겁격", f"월지 {mb}의 본기가 {fallback_ss}이므로 월겁격으로 정합니다."
 
    return fallback_ss + "격", f"월지 {mb}의 지장간(비겁 제외)이 투출하지 않아 정기(본기)인 {main_qi}를 기준으로 {fallback_ss}격으로 정합니다."

def get_gyukgook_detailed(ds, ys, ms, hs, mb, jjis=None, gans=None):
    """내격 격 판정(_gyukgook_core) + 책 규칙: 월주(월지·월간)가 충·합되면 격이 원칙적으로 성립하기 어렵다는 참고 문구를 덧붙임.
    jjis=[시지,일지,월지,년지], gans=[시간,일간,월간,년간]을 주면 점검하고, 주지 않으면 예전과 똑같이 동작합니다."""
    name, desc = _gyukgook_core(ds, ys, ms, hs, mb)
    notes = []
    try:
        if jjis and len(jjis) >= 4:
            _m = _to_hanja(jjis[2])
            for _nm, _x in (("시지", jjis[0]), ("일지", jjis[1]), ("년지", jjis[3])):
                _xh = _to_hanja(_x)
                if _xh and _xh != _m:
                    _p = frozenset((_m, _xh))
                    if _p in _UN_CHUNG: notes.append(f"월지({_m})가 {_nm}({_xh})와 충")
                    elif _p in _UN_HAP: notes.append(f"월지({_m})가 {_nm}({_xh})와 육합")
        if gans and len(gans) >= 4:
            _mg = _to_hanja(gans[2])
            for _nm, _x in (("시간", gans[0]), ("일간", gans[1]), ("년간", gans[3])):
                _xh = _to_hanja(_x)
                if _xh and _xh != _mg:
                    _p = frozenset((_mg, _xh))
                    if _p in _GAN_CHUNG: notes.append(f"월간({_mg})이 {_nm}({_xh})와 충")
                    elif _p in _GAN_HAP: notes.append(f"월간({_mg})이 {_nm}({_xh})와 합")
    except Exception:
        notes = []
    if notes:
        desc = desc + " 다만 " + ", ".join(notes) + "이라 월주가 충·합을 받아 원칙적으로는 격이 성립하기 어렵습니다(격 성립 곤란: 격에 따른 성격 판단은 비중을 낮춰 참고용으로만 볼 것)."
    return name, desc

def calculate_gongmang(ilgan, ilji):
    g = _to_hanja(ilgan)
    j = _to_hanja(ilji)
 
    gan_list = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
    ji_list = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
 
    if g not in gan_list or j not in ji_list: return "-"
 
    try:
        base = (ji_list.index(j) - gan_list.index(g) - 2) % 12
        gong1 = ji_list[base]
        gong2 = ji_list[(base + 1) % 12]
        return f"{gong1}{gong2}"
    except:
        return "-"


# ---- 1-D. 오행 상생상극 · 용신 ----

_OHAENG_CYCLE = ['목', '화', '토', '금', '수']  # 상생 순서: 목생화, 화생토, 토생금, 금생수, 수생목

def _oh_next(e):
    """e가 생(生)해주는 다음 오행 (e의 자식)"""
    return _OHAENG_CYCLE[(_OHAENG_CYCLE.index(e) + 1) % 5]

def _oh_prev(e):
    """e를 생(生)해주는 이전 오행 (e의 부모)"""
    return _OHAENG_CYCLE[(_OHAENG_CYCLE.index(e) - 1) % 5]

def _oh_controls(e):
    """e가 극(剋)하는 오행"""
    return _OHAENG_CYCLE[(_OHAENG_CYCLE.index(e) + 2) % 5]

def _oh_controlled_by(e):
    """e를 극(剋)하는 오행"""
    return _OHAENG_CYCLE[(_OHAENG_CYCLE.index(e) - 2) % 5]

_EARTH_JI = "辰戌丑未"
_DEUK_UNSUNG = ("장생", "관대", "건록", "제왕")

def _earth_rooted(ds, ji):
    """월지·일지가 土(辰戌丑未)일 때, 일간의 12운성이 장생·관대·건록·제왕이면 뿌리가 있는 것으로 봅니다."""
    h = _to_hanja(ji)
    if not h or h not in _EARTH_JI:
        return False
    return get_unsung(ds, ji) in _DEUK_UNSUNG

def _judge_strength(counts, mb, ds, db=None, mg=None):
    """신강/신약/중화 판정을 한 곳에 모은 도우미.
    - 일간 자신은 지원세력에서 뺀다(나머지 글자만 센다).
    - 월지가 일간을 도우면 득령 1점, 일지가 돕거나 빼가면 득지/실지 1점을 더한다(실령은 감점하지 않는다).
    - 월간(mg)을 주면, 월간이 월지 지장간의 뿌리와 이어질 때(투간) 투간 점수×0.5를 일간을 돕는 쪽/빼가는 쪽에 더한다.
    - 점수가 같으면 중화.
    반환: (판정, 가산 전 지원, 가산 전 소모, 최종 지원, 최종 소모, 득령 설명, 득지 설명)"""
    dm = get_color(ds)
    biguk, inseong = dm, _oh_prev(dm)
    siksang, jaeseong, gwanseong = _oh_next(dm), _oh_controls(dm), _oh_controlled_by(dm)

    support = max(0, counts.get(biguk, 0) - 1) + counts.get(inseong, 0)   # 일간 자신(1글자)은 제외
    drain = counts.get(siksang, 0) + counts.get(jaeseong, 0) + counts.get(gwanseong, 0)
    raw_support, raw_drain = support, drain

    deukryeong_note = ""
    mb_elem = get_color(mb)
    if mb_elem in (biguk, inseong):
        support += 1
        deukryeong_note = f"월지({mb})가 일간을 돕는 오행({mb_elem})이라 득령"
    elif _earth_rooted(ds, mb):
        support += 1
        deukryeong_note = f"월지({mb})는 土이지만 일간의 12운성이 {get_unsung(ds, mb)}이라 뿌리가 있어 득령"
    elif mb_elem in (siksang, jaeseong, gwanseong):
        deukryeong_note = f"월지({mb})가 일간의 기운을 빼가는 오행({mb_elem})이라 실령(실령은 점수에 가감하지 않음)"

    deukji_note = ""
    db_elem = get_color(db) if db else None
    if db_elem in (biguk, inseong):
        support += 1
        deukji_note = f"일지({db})가 일간을 돕는 오행({db_elem})이라 득지"
    elif db and _earth_rooted(ds, db):
        support += 1
        deukji_note = f"일지({db})는 土이지만 일간의 12운성이 {get_unsung(ds, db)}이라 뿌리가 있어 득지"
    elif db_elem in (siksang, jaeseong, gwanseong):
        drain += 1
        deukji_note = f"일지({db})가 일간의 기운을 빼가는 오행({db_elem})이라 실지"

    # 월간 가산: 월지와 함께 월간도 고려(월간이 월지의 지장간과 같으면 뿌리가 이어진 것으로 보고 투간 점수×0.5)
    if mg:
        try:
            _mgh, _mbh = _to_hanja(mg), _to_hanja_ji(mb)
            _t = _wolgan_tugan(_mgh, _mbh)
            _mo = get_color(_mgh)
            if _t > 0 and _mo:
                _add = round(0.5 * _t, 2)
                if _mo in (biguk, inseong):
                    support += _add
                    deukji_note += (" / " if deukji_note else "") + f"월간({_mgh})이 월지({_mbh})의 뿌리와 이어져 일간을 돕는 힘 +{_add}"
                elif _mo in (siksang, jaeseong, gwanseong):
                    drain += _add
                    deukji_note += (" / " if deukji_note else "") + f"월간({_mgh})이 월지({_mbh})의 뿌리와 이어져 일간의 기운을 빼가는 힘 +{_add}"
        except Exception:
            pass
    support, drain = round(support, 2), round(drain, 2)
    support = int(support) if support == int(support) else support
    drain = int(drain) if drain == int(drain) else drain

    if support > drain:
        strength = '신강'
    elif support < drain:
        strength = '신약'
    else:
        strength = '중화'
    return strength, raw_support, raw_drain, support, drain, deukryeong_note, deukji_note

def _yongshin_analysis_core(counts, mb, ds, db=None, mg=None):
    """억부(신강/신약)+조후(계절 한난)를 종합한 용신 판정, 희신/기신/구신/한신까지 자동 산출.
    억부용신과 조후용신이 다르고 조후 필요 오행이 희박(1개 이하)하며 계절도 극단적인 경우,
    두 용신이 상생 관계면 겸용 용신으로, 상극 관계면 조후 불균형을 '증상'으로만 짚고
    억부용신 단독 체제를 유지한다(조후 오행을 억지로 보강하면 용신을 해치는 모순을 방지)."""
    dm = get_color(ds)
    if not dm or dm not in _OHAENG_CYCLE:
        return "일간 오행을 판별할 수 없어 용신 분석을 생략합니다."

    biguk, inseong = dm, _oh_prev(dm)
    siksang, jaeseong, gwanseong = _oh_next(dm), _oh_controls(dm), _oh_controlled_by(dm)

    strength, raw_support, raw_drain, support, drain, deukryeong_note, deukji_note = _judge_strength(counts, mb, ds, db, mg)
    is_strong = (strength == '신강')
    eok_bu_candidates = [siksang, jaeseong, gwanseong] if is_strong else [inseong, biguk]
    eok_bu_yongshin = min(eok_bu_candidates, key=lambda e: counts.get(e, 0))

    winter, summer = {'亥', '子', '丑'}, {'巳', '午', '未'}
    johu_yongshin = '화' if mb in winter else ('수' if mb in summer else None)

    johu_bojo = None  # 조후 보충 기운: 용신이 아니라 '희신'으로 넣는 계절 한난 기운 (2026-12-04: 겸용 용신 폐지)

    # 조후 우선: 겨울(亥·子·丑)이면 火, 여름(巳·午·未)이면 水가 조후 필요 오행입니다.
    # 단, 壬癸(수) 일간이 겨울에, 丙丁(화) 일간이 여름에 태어나고 그 오행이 1개 이하일 때만 조후용신을 먼저 세웁니다.
    johu_first = bool(johu_yongshin) and (
        (dm == '수' and johu_yongshin == '화') or (dm == '화' and johu_yongshin == '수')
    ) and counts.get(johu_yongshin, 0) <= 1

    if johu_first:
        final_yongshin = johu_yongshin
        johu_cnt = counts.get(johu_yongshin, 0) - (1 if dm == johu_yongshin else 0)
        season_txt = '겨울' if johu_yongshin == '화' else '여름'
        role_txt = '얼어붙은 기운을 녹이는' if johu_yongshin == '화' else '타오르는 열기를 식히는'
        confidence_note = f"{season_txt}({mb}월)에 태어났고 조후 필요 오행({johu_yongshin})이 일간 자신을 빼면 {johu_cnt}개뿐이라 {role_txt} {johu_yongshin} 기운을 용신으로 먼저 세움(조후 우선)"
        if eok_bu_yongshin == johu_yongshin:
            confidence_note += f". 억부 판정({strength})으로 보아도 같은 오행({final_yongshin})이 용신이라 조후와 억부가 일치함"
        else:
            confidence_note += f". 억부 판정은 {strength}이지만 계절의 한난 균형이 더 급해 조후 오행을 용신으로 삼음"
        confidence_note += " (조후 기운이 지나치게 늘어나면 오히려 균형을 해치므로 적당한 정도가 좋음)"

    elif johu_yongshin and johu_yongshin == eok_bu_yongshin:
        final_yongshin = eok_bu_yongshin
        confidence_note = f"억부({strength})와 조후(계절) 판단이 일치하여 {final_yongshin} 용신 확정"
    elif johu_yongshin and counts.get(johu_yongshin, 0) <= 1:
        # 조후 필요 오행이 희박(1개 이하)하고 계절도 극단적인 경우 → 상생/상극으로 처리 분기
        is_friendly = (johu_yongshin == _oh_prev(eok_bu_yongshin)) or (eok_bu_yongshin == _oh_prev(johu_yongshin))

        if is_friendly:
            final_yongshin = eok_bu_yongshin
            johu_bojo = johu_yongshin
            confidence_note = (
                f"억부상 {eok_bu_yongshin}, 조후상 {johu_yongshin}이 모두 필요하고 두 기운이 상생 관계이므로, "
                f"용신은 억부의 {eok_bu_yongshin} 하나로 정하고 {johu_yongshin}은 희신(조후 보충)으로 함께 표기"
            )
        else:
            final_yongshin = eok_bu_yongshin
            confidence_note = (
                f"억부상 {strength}이므로 {eok_bu_yongshin}{'을' if eok_bu_yongshin in ('목', '금') else '를'} 용신으로 삼되, "
                f"조후상 필요한 {johu_yongshin}이 {eok_bu_yongshin}과 상극 관계라 억지로 보강할 수 없어, "
                f"조후 불균형({mb}월 한습/조열)으로 인한 현실적 애로는 별도의 증상으로만 짚고 보강 대상으로는 삼지 않음"
            )
    else:
        final_yongshin = eok_bu_yongshin
        confidence_note = f"억부상 {strength}이므로 {final_yongshin}{'을' if final_yongshin in ('목', '금') else '를'} 용신으로 삼음"
        if johu_yongshin:
            confidence_note += f" (계절상으로는 {johu_yongshin}도 보조적으로 필요)"

    if strength == '중화':
        confidence_note += " (신강·신약이 팽팽한 중화에 가까워 억부 용신의 확정도는 낮으므로 참고용으로 볼 것)"

    huishin, hanshin = _oh_prev(final_yongshin), _oh_next(final_yongshin)
    if is_strong and final_yongshin in (siksang, gwanseong):
        # 책(자평명리학): 신강 사주에서 식상 용신이면 재성이, 관성 용신이면 인성(관인상생)이 희신
        huishin, hanshin = _oh_next(final_yongshin), _oh_prev(final_yongshin)
    gishin = _oh_controlled_by(final_yongshin)
    gushin = _oh_prev(gishin)

    if johu_bojo:
        # 조후 보충 기운이 있을 때: 그 기운(계절의 한난을 맞추는 기운)이 희신이며, 기신으로는 삼지 않습니다.
        # 기신 = 용신을 극하는 오행(조후 기운과 겹치면 건너뜀) → 신약이면 일간을 극하거나 빼가는 오행, 신강이면 일간을 더 키우는 오행
        used = {final_yongshin, johu_bojo}
        huishin = johu_bojo
        g_cands = [_oh_controlled_by(final_yongshin)]
        if is_strong:
            g_cands += [_oh_prev(dm), dm]
        else:
            g_cands += [e for e in (_oh_controlled_by(dm), _oh_next(dm)) if e != dm]
        g_cands += list(_OHAENG_CYCLE)
        gishin = next(e for e in g_cands if e not in used)
        used.add(gishin)
        gushin = None
        hanshin = next((e for e in _OHAENG_CYCLE if e not in used), None)

    label = (
        f"[용신={final_yongshin}"
        + (f" / 희신(용신을 돕는 이로운 기운·조후 보충)={huishin}" if (huishin and johu_bojo)
           else (f" / 희신(용신을 돕는 이로운 기운)={huishin}" if huishin else ""))
        + f" / 기신(용신을 해치는 해로운 기운, 반드시 피해야 함)={gishin}"
        + (f" / 구신={gushin}" if gushin else "")
        + (f" / 한신={hanshin}" if hanshin else "")
        + "] "
    )
    position_notes = " / ".join(n for n in (deukryeong_note, deukji_note) if n)
    return (
        label +
        f"일간({ds}, {dm}) 자신을 뺀 나머지 글자 기준 지원세력(비겁+인성)={raw_support} vs 소모세력(식상+재성+관성)={raw_drain}이고, "
        f"여기에 위치 가산(월지가 돕거나 일지가 돕거나 빼가면 각 1점, 월간이 월지의 뿌리와 이어지면 그 정도에 따라 최대 0.5점)을 더한 최종 점수는 {support} vs {drain}로 {strength}입니다"
        f"{' (' + position_notes + ')' if position_notes else ''}. "
        f"{confidence_note}."
    )

def get_jonggyeok_note(counts, mb, ds):
    """책(자평명리학) 종격 조건에 해당할 '가능성'만 참고 문장으로 돌려줍니다(용신은 바꾸지 않음). 해당 없으면 빈 문자열."""
    try:
        dm = get_color(ds)
        if not dm or dm not in _OHAENG_CYCLE:
            return ""
        biguk, inseong = dm, _oh_prev(dm)
        siksang, jaeseong, gwanseong = _oh_next(dm), _oh_controls(dm), _oh_controlled_by(dm)
        n_b = max(0, counts.get(biguk, 0) - 1)
        n_i, n_s, n_j, n_g = counts.get(inseong, 0), counts.get(siksang, 0), counts.get(jaeseong, 0), counts.get(gwanseong, 0)
        mo = get_color(mb)
        name = grp = cond = yong = hui = None
        # 일행격(곡직·염상·가색·종혁·윤하): 일간과 같은 기운이 사주를 채우고 식상·재성·관성이 없음 → 책: 비겁이 용신, 인성이 희신
        if n_s == 0 and n_j == 0 and n_g == 0 and n_b >= 4:
            _il = {"목": "곡직", "화": "염상", "토": "가색", "금": "종혁", "수": "윤하"}.get(dm, "")
            return (f" [일행격 가능성(참고): 사주가 일간과 같은 기운({dm}) 한 가지로 거의 채워져 있고 식상·재성·관성이 원국에 없어 {_il}일행격에 해당할 가능성이 있음. "
                    f"책에서는 이런 사주를 억부·조후가 아니라 가장 센 {dm} 기운(비겁)을 중심으로, {inseong} 기운을 보조로 삼으므로 위 억부 판정과 방향이 크게 다를 수 있음"
                    f"(충·형·해·파가 없으면 격이 또렷해짐). 위 판정을 뒤집지 말고, 고객 글에는 '일행격'이나 '{_il}' 같은 이름을 쓰지 말며 "
                    f"'한 가지 기운이 사주 전체를 이끄는 사주로, 그 기운이 막히지 않고 이어질 때 힘을 얻는다' 정도로 한 구절만 조심스럽게 쓸 것(단정 금지).]")
        # 이행격: 사주가 상생 또는 상극 관계의 두 오행으로만 이루어지고 두 오행의 힘이 비슷함 → 책: 월지를 장악한 오행이 용신, 그 인성이 희신
        _present = [o for o in ("목", "화", "토", "금", "수") if counts.get(o, 0) > 0]
        if len(_present) == 2 and mo in _present and dm in _present:
            _a, _b = counts.get(_present[0], 0), counts.get(_present[1], 0)
            if min(_a, _b) >= 3 and abs(_a - _b) <= 2:
                _hui2 = _oh_prev(mo)
                return (f" [이행격 가능성(참고): 사주가 {_present[0]}·{_present[1]} 두 기운으로만 이루어지고 두 기운의 힘이 비슷하여 이행격에 해당할 가능성이 있음. "
                        f"책에서는 이런 사주를 억부·조후가 아니라 태어난 달을 장악한 {mo} 기운을 중심으로, {_hui2} 기운을 보조로 삼으므로 위 억부 판정과 방향이 다를 수 있음"
                        f"(두 기운 중 한쪽으로 힘이 쏠리면 종격처럼 달라질 수 있음). 위 판정을 뒤집지 말고, 고객 글에는 '이행격'이라는 말을 쓰지 말며 "
                        f"'두 가지 기운이 서로 팽팽하게 균형을 이루는 사주로, 한쪽으로 쏠리지 않게 균형을 잡는 것이 중요하다' 정도로 한 구절만 조심스럽게 쓸 것(단정 금지).]")
        if mo == biguk and n_s == 0 and n_j == 0 and n_g == 0:
            name, grp, cond, yong, hui = "종왕격"
        elif mo == inseong and n_s == 0 and n_j == 0:
            name, grp, cond, yong, hui = "종강격", "인성", "식상·재성이 원국에 없어", inseong, gwanseong
        elif mo == siksang and n_b == 0 and n_i == 0 and n_s >= 3:
            name, grp, cond, yong, hui = "종아격", "식상", "비겁·인성이 원국에 없고 식상이 많아", siksang, biguk
        elif mo == jaeseong and n_b == 0 and n_i == 0 and n_j >= 3:
            name, grp, cond, yong, hui = "종재격", "재성", "비겁·인성이 원국에 없고 재성이 많아", jaeseong, siksang
        elif mo == gwanseong and n_b == 0 and n_i == 0 and n_s == 0 and n_g >= 3:
            name, grp, cond, yong, hui = "종살격", "관성", "비겁·인성·식상이 원국에 없고 관성이 많아", gwanseong, jaeseong
        if not name:
            return ""
        return (f" [종격 가능성(참고): 월지({mb})가 {grp}이고 {cond} {name}에 해당할 가능성이 있음. "
                f"책에서는 이런 사주를 억부가 아니라 가장 센 {grp} 기운을 따르는 사주로 보아 중심 오행 {yong}, 보조 오행 {hui}(으)로 삼으므로 "
                f"위 억부 판정과 방향이 다를 수 있음. 위 판정을 뒤집지 말고, 고객 글에는 '종격'이라는 말을 쓰지 말며 "
                f"'운이 들어오는 방향에 따라 흐름이 크게 달라지기 쉬운 사주' 정도로 한 구절만 조심스럽게 쓸 것(단정 금지).]")
    except Exception:
        return ""

def get_yongshin_realness_note(base, gans, jjis):
    """용신 오행이 원국에 실제로 있는지(천간·지지·지지 속) 없는지(빌려 쓰는 기운)를 참고 문장으로 돌려줍니다.
    용신 오행 자체는 바꾸지 않습니다. gans/jjis = [시,일,월,년]. 정보가 없으면 빈 문자열."""
    try:
        if not gans or not jjis or len(gans) < 4 or len(jjis) < 4:
            return ""
        yong = get_yongshin_elements(base).get("용신")
        if not yong:
            return ""
        gs = [_to_hanja(g) for g in gans]
        js = [_to_hanja_ji(j) for j in jjis]
        in_gan = [g for g in gs if g and g not in ("?", "-", " ") and get_color(g) == yong]
        in_ji = [j for j in js if j and j not in ("?", "-", " ") and get_color(j) == yong]
        in_hid = [c for j in js for c in JIJANGGAN.get(j, []) if c != "-" and get_color(c) == yong]
        if in_gan:
            kind, txt = "원국에 있음(천간에 드러남)", f"필요한 기운({yong})이 사주 천간에 드러나 있어 타고난 힘으로 스스로 꺼내 쓸 수 있는 기운으로 서술"
        elif in_ji:
            kind, txt = "원국에 있음(지지에 있음)", f"필요한 기운({yong})이 사주 지지에 있어 타고난 바탕은 있으나 겉으로 드러나려면 계기나 운의 도움이 필요한 기운으로 서술"
        elif in_hid:
            kind, txt = "원국에 있음(지지 속에 숨음, 약함)", f"필요한 기운({yong})이 지지 속에 숨어 있어 씨앗은 있으나 아직 힘이 약한 기운으로, 운에서 같은 기운이 들어올 때 살아난다고 서술"
        else:
            kind, txt = "원국에 없음(빌려 쓰는 기운)", f"필요한 기운({yong})이 사주 안에 전혀 없어 타고난 힘으로는 갖추지 못한 기운이므로, '이미 갖고 있다'고 쓰지 말고 환경·사람·시기(운)에서 채워 가야 하는 기운으로 서술"
        return f" [용신 실재 여부(참고): {kind}. {txt}. 용신 오행 판정은 바꾸지 말고 서술 방식만 이에 맞출 것. 풀이 본문에는 '진용', '가용', '원국에 있음/없음' 같은 분류 이름을 쓰지 말고 일상어로만 풀어 쓸 것.]"
    except Exception:
        return ""

def get_yongshin_hapchung_note(base, gans, jjis):
    """책(자평명리학): 용신이 합·충되거나 합화하면 용신을 취하기 어렵다. 원국에서 용신 오행 글자(일간 제외 천간, 지지)가
    다른 글자와 합·충하는 경우를 참고 문장으로 돌려줍니다(용신 오행은 바꾸지 않음, 합화 여부는 따지지 않음).
    gans=[시간,일간,월간,년간], jjis=[시지,일지,월지,년지]. 해당 없으면 빈 문자열."""
    try:
        if not gans or not jjis or len(gans) < 4 or len(jjis) < 4:
            return ""
        yong = get_yongshin_elements(base).get("용신")
        if not yong:
            return ""
        gs = [_to_hanja(g) for g in gans]
        js = [_to_hanja_ji(j) for j in jjis]
        gn = ["시간", "일간", "월간", "년간"]
        jn = ["시지", "일지", "월지", "년지"]
        bad = ("?", "-", " ", "")
        hits = []
        for i in (0, 2, 3):                       # 천간의 용신 글자(일간은 제외)
            x = gs[i]
            if x in bad or get_color(x) != yong:
                continue
            for k in range(4):
                y = gs[k]
                if abs(k - i) != 1 or y in bad:      # 천간 합·충은 바로 이웃한 글자끼리만 인정(앱 규칙)
                    continue
                p = frozenset((x, y))
                if p in _GAN_CHUNG:
                    hits.append(f"{gn[i]} {x}↔{gn[k]} {y} 충")
                elif p in _GAN_HAP:
                    hits.append(f"{gn[i]} {x}↔{gn[k]} {y} 합")
        for i in range(4):                        # 지지의 용신 글자
            x = js[i]
            if x in bad or get_color(x) != yong:
                continue
            for k in range(4):
                y = js[k]
                if k == i or y in bad or y == x:
                    continue
                p = frozenset((x, y))
                if p in _UN_CHUNG:
                    hits.append(f"{jn[i]} {x}↔{jn[k]} {y} 충")
                elif p in _UN_HAP:
                    hits.append(f"{jn[i]} {x}↔{jn[k]} {y} 육합")
        hits = list(dict.fromkeys(hits))
        if not hits:
            return ""
        return (" [용신 합충 점검(참고): 필요한 기운(" + yong + ")의 글자에 " + ", ".join(hits[:4]) +
                ". 책에서는 이렇게 합·충을 받으면 그 기운을 온전히 쓰기 어렵다고 보므로, 타고난 상태에서는 이 기운이 흔들리거나 묶이기 쉽고 "
                "합·충이 풀리는 시기에 힘을 얻는다는 정도로만 조심스럽게 서술(단정 금지, 합화 여부는 따지지 않았음). 용신 오행 판정은 바꾸지 말 것.]")
    except Exception:
        return ""

def get_yongshin_fit_note(base, counts, mb, ds, db=None, mg=None):
    """책(자평명리학) 진용/가용: 용신이 일간의 힘의 구조에서 정석(진용)에 맞는 십성인지, 정석이 없거나 약해 어쩔 수 없이 쓰는
    차선(가용)인지를 참고 문장으로 돌려줍니다. 용신 오행은 바꾸지 않습니다. 중화이거나 판단이 어려우면 빈 문자열.
    정석: 신강 인성多→식상·재성 / 신강 비겁多→식상·재성·관성 / 신강 혼재→재성(식상) / 신약→인성·비겁"""
    try:
        yong = get_yongshin_elements(base).get("용신")
        dm = get_color(ds)
        if not yong or not dm or dm not in _OHAENG_CYCLE:
            return ""
        strength = _judge_strength(counts, mb, ds, db, mg)[0]
        if strength == "중화":
            return ""
        bi, ins = dm, _oh_prev(dm)
        sik, jae, gwan = _oh_next(dm), _oh_controls(dm), _oh_controlled_by(dm)
        nm = {bi: "비겁", ins: "인성", sik: "식상", jae: "재성", gwan: "관성"}
        n = {"비겁": max(0, counts.get(bi, 0) - 1), "인성": counts.get(ins, 0), "식상": counts.get(sik, 0),
             "재성": counts.get(jae, 0), "관성": counts.get(gwan, 0)}
        yg = nm.get(yong)
        if not yg:
            return ""
        kind, want = None, ""
        if strength == "신강":
            if n["인성"] > n["비겁"]:
                want = "식상이나 재성"
                kind = "정석" if yg in ("식상", "재성") else "차선"
            elif n["비겁"] > n["인성"]:
                want = "식상·재성·관성 중 필요한 기운"
                kind = "정석" if yg in ("식상", "재성", "관성") else "차선"
            else:
                want = "재성(또는 식상)"
                kind = "정석" if yg in ("재성", "식상") else "차선"
        else:
            # 신약: 식상·재성·관성이 많으면 인성·비겁이 정석(식재·재관이 함께 많으면 인성과 비겁이 우선순위)
            want = "인성이나 비겁"
            kind = "정석" if yg in ("인성", "비겁") else "차선"
        if kind == "정석":
            return (f" [용신 적합도(참고): 이 사주의 힘의 구조에서 고전이 권하는 정석에 맞는 기운({yong}, {yg})을 필요한 기운으로 삼았음. "
                    f"일간이 진정 필요로 하는 기운이라 운의 흐름이 원만하게 이어지기 쉽다고 서술. 풀이 본문에는 '진용', '가용', '정석' 같은 분류 이름을 쓰지 말고 일상어로만 풀 것.]")
        return (f" [용신 적합도(참고): 이 사주의 힘의 구조에서 고전이 권하는 정석은 {want}인데, 지금 쓰는 필요한 기운({yong}, {yg})은 "
                f"정석 기운이 사주에 없거나 약해서 차선으로 삼은 것임. 이 기운도 도움은 되지만 '꼭 맞는 정답'처럼 강조하지 말고, "
                f"정석 기운이 들어오는 시기에 더 편안해진다는 정도로 조심스럽게 서술하되, 차선이라고 나쁘다는 식(이분법)으로 쓰지 말 것. "
                f"풀이 본문에는 '진용', '가용', '정석', '차선' 같은 분류 이름을 쓰지 말고 일상어로만 풀 것.]")
    except Exception:
        return ""

def get_hapwha_note(counts, mb, ds, gans, db=None):
    """책(자평명리학) 합화격: 일간이 바로 이웃한 월간 또는 시간과 합하고, 합화한 오행이 월지를 잡고, 합화 오행을 극하는 오행이 없을 때의 '가능성'.
    갑기→토, 을경→금, 병신→수, 정임→목, 무계→화. 쟁합(양쪽에서 합)이면 제외. 용신 오행은 바꾸지 않음. gans=[시간,일간,월간,년간]."""
    try:
        if not gans or len(gans) < 4:
            return ""
        _hw = {frozenset("甲己"): "토", frozenset("乙庚"): "금", frozenset("丙辛"): "수", frozenset("丁壬"): "목", frozenset("戊癸"): "화"}
        gs = [_to_hanja(g) for g in gans]
        dm = gs[1]
        cands = []
        for k in (0, 2):                          # 시간·월간(일간 바로 옆)
            p = frozenset((dm, gs[k]))
            if gs[k] and p in _hw:
                cands.append((k, _hw[p]))
        if not cands:                             # 곁에 합하는 천간이 없으면 제외 (양쪽 모두 같은 합 상대인 경우는 책 예시(庚乙庚)처럼 인정)
            return ""
        k, oh = cands[0]
        _npt = len(cands)                         # 합 상대 천간의 개수(1 또는 2)
        if get_color(mb) != oh:                   # 합화한 오행이 월지를 잡아야 함
            return ""
        # 득세: 합화 오행이 사주(간지 8글자)에서 3개 이상이면서 가장 많거나 공동 최다
        if counts.get(oh, 0) < 3 or counts.get(oh, 0) < max(counts.get(o, 0) for o in ("목", "화", "토", "금", "수")):
            return ""
        killer = _oh_controlled_by(oh)            # 합화 오행을 극하는 오행 (합하는 두 천간은 제외하고 셈)
        dmo = get_color(dm)
        pto = get_color(gs[k])
        n_kill = counts.get(killer, 0) - (1 if dmo == killer else 0) - (_npt if pto == killer else 0)
        if n_kill > 0:
            return ""
        if db and get_color(db) in (dmo, _oh_prev(dmo)):   # 합이불화(가화): 일지가 일간을 돕는 뿌리면 제외
            return ""
        hui = _oh_prev(oh)
        return (f" [합화격 가능성(참고): 일간({dm})이 바로 옆 {'월간' if k == 2 else '시간'}({gs[k]})과 합하고, 합해서 생기는 {oh} 기운이 태어난 달을 잡고 있으며 그 기운을 극하는 기운이 없어 합화격에 해당할 가능성이 있음. "
                f"책에서는 이런 사주를 합해서 생긴 {oh} 기운을 중심으로, {hui} 기운을 보조로 삼으므로 위 억부 판정과 방향이 다를 수 있음"
                f"(합이 풀리거나 합화 기운을 치는 운이 오면 흔들릴 수 있음). 위 판정을 뒤집지 말고, 고객 글에는 '합화격'이나 '합화'라는 말을 쓰지 말며 "
                f"'타고난 성향이 어떤 인연이나 환경을 만나 다른 모습으로 바뀌기 쉬운 사주' 정도로 한 구절만 조심스럽게 쓸 것(단정 금지).]")
    except Exception:
        return ""

_SPECIAL_WORDING = {
    "합화격": ("'합화격', '합화'", "타고난 성향이 어떤 인연이나 환경을 만나 다른 모습으로 바뀌기 쉬운 사주"),
    "일행격": ("'일행격', '곡직', '염상', '가색', '종혁', '윤하'", "한 가지 기운이 사주 전체를 이끄는 사주로, 그 기운이 막히지 않고 이어질 때 힘을 얻는다"),
    "이행격": ("'이행격'", "두 가지 기운이 서로 팽팽하게 균형을 이루는 사주로, 한쪽으로 쏠리지 않게 균형을 잡는 것이 중요하다"),
    "종격": ("'종격', '종왕', '종강', '종아', '종재', '종살'", "운이 들어오는 방향에 따라 흐름이 크게 달라지기 쉬운 사주"),
}

def _special_pick(note, ds, mb):
    """특수 구조 참고 문장(note)에서 책 기준 (종류, 용신, 희신)을 뽑음. 책: 합화격=합화 오행, 일행격=일간 오행(비겁), 이행격=월지를 장악한 오행, 종격=따르는 기운. 희신은 모두 용신의 인성."""
    try:
        dm = get_color(ds)
        if note.startswith(" [합화격"):
            m = re.search(r"합해서 생기는 ([목화토금수]) 기운", note)
            if not m:
                return None
            y = m.group(1)
            h = _oh_prev(y)
            d = _to_hanja(ds)
            if (d == "辛" and y == "수") or (d == "壬" and y == "목"):   # 책: 합화 오행이 식상인 신금·임수 일간은 재성을 희신으로 취용
                h = _oh_next(y)
            return "합화격", y, h
        if note.startswith(" [일행격"):
            return "일행격", dm, _oh_prev(dm)
        if note.startswith(" [이행격"):
            y = get_color(mb)
            return "이행격", y, _oh_prev(y)
        if note.startswith(" [종격"):
            m = re.search(r"중심 오행 ([목화토금수]), 보조 오행 ([목화토금수])", note)
            if not m:
                return None
            return "종격", m.group(1), m.group(2)
    except Exception:
        return None
    return None

def _special_apply(base, note, ds, mb):
    """억부 판정(base)의 용신 표기를 책 기준 용신·희신으로 바꾸고, 특수 구조 안내 문장을 붙임. 실패하면 예전처럼 base+note."""
    pick = _special_pick(note, ds, mb)
    if not pick or "] " not in base:
        return base + note
    kind, y, h = pick
    g = _oh_controlled_by(y)
    gu = _oh_prev(g)
    han = next((e for e in _OHAENG_CYCLE if e not in {y, h, g, gu}), None)
    label = (f"[용신={y} (책 기준 특수 구조)"
             f" / 희신(용신을 돕는 이로운 기운)={h}"
             f" / 기신(용신을 해치는 해로운 기운, 반드시 피해야 함)={g}"
             f" / 구신={gu}" + (f" / 한신={han}" if han else "") + "] ")
    body = base.split("] ", 1)[1].split(". ")[0] + ". "      # 억부 점수 설명 첫 문장만 남김(억부 용신 결론 문장은 뺌)
    names, phrase = _SPECIAL_WORDING[kind]
    msg = (f"[특수 구조 반영(참고): 이 사주는 책에서 억부·조후가 아니라 따로 용신을 잡는 특수 구조에 해당할 가능성이 있어 용신·희신을 위 표기대로 정했음. "
           f"위 억부 점수와 방향이 달라도 위 표기를 따르고, 억부 기준 용신은 다시 꺼내지 말 것. "
           f"고객 글에는 {names} 같은 이름을 쓰지 말며 '{phrase}' 정도로 한 구절만 조심스럽게 쓸 것(단정 금지).]")
    return label + body + msg

def _has_hidden_root(ds, jjis):
    """일간의 뿌리: 지지 속 지장간(중기·정기)에 일간과 같은 오행(비겁) 또는 일간을 생하는 오행(인성)이 있으면 True"""
    if not jjis:
        return False
    dm = get_color(ds)
    ok = {dm, _oh_prev(dm)}
    for j in jjis:
        for st in JIJANGGAN.get(_to_hanja(j), [])[1:]:
            if st != '-' and get_color(st) in ok:
                return True
    return False

# 지지 속 숨은 기운(지장간) 힘 비율: 자평명리학 월률분야 사령 일수 (flow_chart.SAYOUNG와 같은 값)
_JJG_DAYS = {
    '子': [('壬', 10), ('癸', 20)], '丑': [('癸', 9), ('辛', 3), ('己', 18)],
    '寅': [('戊', 7), ('丙', 7), ('甲', 16)], '卯': [('甲', 10), ('乙', 20)],
    '辰': [('乙', 9), ('癸', 3), ('戊', 18)], '巳': [('戊', 7), ('庚', 7), ('丙', 16)],
    '午': [('丙', 10), ('己', 10), ('丁', 10)], '未': [('丁', 9), ('乙', 3), ('己', 18)],
    '申': [('戊', 7), ('壬', 7), ('庚', 16)], '酉': [('庚', 10), ('辛', 20)],
    '戌': [('辛', 9), ('丁', 3), ('戊', 18)], '亥': [('戊', 7), ('甲', 7), ('壬', 16)],
}

def get_hidden_oheng_note(yong_text, counts, jjis):
    """용신·희신 오행이 겉으로 드러난 여덟 글자에 하나도 없을 때, 지장간(지지 속 숨은 기운)에 있는지 알려 주는 참고 문장.
    판정(용신 계산)은 바꾸지 않고 설명만 덧붙입니다. 해당 없으면 빈 문자열."""
    try:
        if not jjis or not counts:
            return ""
        el = get_yongshin_elements(yong_text)
        out = []
        for key in ("용신", "희신"):
            o = el.get(key)
            if not o or counts.get(o, 0) != 0:
                continue
            hid = []   # (지지, 숨은 천간, 그 지지 안에서의 비율%)
            for j in jjis:
                jh = _to_hanja_ji(j)
                parts = _JJG_DAYS.get(jh)
                if not parts:
                    continue
                tot = float(sum(d for _, d in parts))
                for st, d in parts:
                    if get_color(st) == o:
                        hid.append((jh, st, round(100 * d / tot)))
            if hid:
                s = "·".join(f"{jh} 속 {st}({pc}%)" for jh, st, pc in hid)
                out.append(f"{key}인 {o} 기운은 겉으로 드러난 여덟 글자에는 없지만 지장간(지지 속에 숨은 기운)에 약하게 숨어 있음: {s}")
            else:
                out.append(f"{key}인 {o} 기운은 겉으로 드러난 여덟 글자에도, 지장간(지지 속에 숨은 기운)에도 없어 매우 부족함")
        return (" [참고(지장간 포함 확인): " + " / ".join(out)
                + ". 풀이 본문에는 '지장간', 한자 글자, 퍼센트 숫자를 쓰지 말고, 겉에 없지만 속에 있으면 \"겉으로는 보이지 않지만 속에 약하게 숨어 있어서\"처럼, 속에도 없으면 \"겉에도 속에도 없어서\"처럼 일상어로만 풀어 쓸 것. 숨어 있는 기운은 약해서 용신 역할을 충분히 하기 어렵다는 뜻으로 서술.]") if out else ""
    except Exception:
        return ""

def get_yongshin_analysis(counts, mb, ds, db=None, gans=None, jjis=None):
    """억부·조후 용신 판정(_yongshin_analysis_core) 뒤에 종격 가능성·진용/가용 참고 문장(해당할 때만)을 덧붙입니다.
    gans=[시간,일간,월간,년간], jjis=[시지,일지,월지,년지]를 주면 진용/가용도 점검하고, 주지 않으면 예전과 똑같이 동작합니다."""
    mg = gans[2] if gans and len(gans) >= 3 else None
    base = _yongshin_analysis_core(counts, mb, ds, db, mg)
    note = get_hapwha_note(counts, mb, ds, gans, db) or get_jonggyeok_note(counts, mb, ds)
    if note and note.startswith(" [종격") and any(k in note for k in ("종아격", "종재격", "종살격")) and _has_hidden_root(ds, jjis):
        note = ""   # 종아·종재·종살격은 일간에 뿌리가 없을 때만 성립: 지장간에 비겁·인성이 있으면 종격으로 보지 않음
    if note:
        # 종격·일행격 가능성이 붙은 사주는 내격(억부) 기준의 보조 문장(실재 여부·합충·적합도)이 서로 어긋나므로 붙이지 않음
        _sp = _special_apply(base, note, ds, mb)
        return _sp + get_hidden_oheng_note(_sp, counts, jjis)
    real = get_yongshin_realness_note(base, gans, jjis)
    if real:
        base = base + real
    hc = get_yongshin_hapchung_note(base, gans, jjis)
    if hc:
        base = base + hc
    fit = get_yongshin_fit_note(base, counts, mb, ds, db, mg)
    _res = base + fit if fit else base
    return _res + get_hidden_oheng_note(_res, counts, jjis)

def get_goshin_gwasook_ji(day_ji, gender):
    """일지 기준 방합 그룹으로 고신살(남명)/과숙살(여명) 지지를 산출.
    방합 그룹 바로 앞 지지 = 과숙, 방합 그룹 바로 뒤 지지 = 고신."""
    db_h = _to_hanja(day_ji)
    ji_order = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
    banghap_groups = [("寅", "卯", "辰"), ("巳", "午", "未"), ("申", "酉", "戌"), ("亥", "子", "丑")]
    for group in banghap_groups:
        if db_h in group:
            start_idx = ji_order.index(group[0])
            end_idx = ji_order.index(group[-1])
            gwasook_ji = ji_order[(start_idx - 1) % 12]
            gosin_ji = ji_order[(end_idx + 1) % 12]
            return (gosin_ji if gender == "남성" else gwasook_ji), ("고신" if gender == "남성" else "과숙")
    return None, None


# ---- 1-E. 대운 계산 ----

def get_daeun_su_accurate(utc_dt, order):
    try:
        sun = ephem.Sun()
        def get_lon(dt):
            _ed = ephem.Date(dt)
            sun.compute(dt, epoch=_ed)
            return math.degrees(ephem.Ecliptic(sun, epoch=_ed).lon) % 360.0
 
        start_lon = get_lon(utc_dt)
        jeol_lons = [315, 345, 15, 45, 75, 105, 135, 165, 195, 225, 255, 285]
 
        if order == 1:
            t_lon_unwrapped = min([l for l in jeol_lons if l > start_lon] + [l + 360 for l in jeol_lons if l <= start_lon])
        else:
            t_lon_unwrapped = max([l for l in jeol_lons if l <= start_lon] + [l - 360 for l in jeol_lons if l > start_lon])
 
        search_dt = utc_dt
        step = dt_mod.timedelta(minutes=10) if order == 1 else dt_mod.timedelta(minutes=-10)
 
        for _ in range(6000):
            search_dt += step
            curr_lon = get_lon(search_dt)
 
            if order == 1 and curr_lon < start_lon and (start_lon - curr_lon) > 180:
                curr_lon += 360
            elif order == -1 and curr_lon > start_lon and (curr_lon - start_lon) > 180:
                curr_lon -= 360
 
            if (order == 1 and curr_lon >= t_lon_unwrapped) or (order == -1 and curr_lon <= t_lon_unwrapped):
                break
 
        total_days = abs((search_dt - utc_dt).total_seconds()) / 86400.0
        d_su = int(round(total_days / 3.0))
 
        if d_su == 0: d_su = 1
        elif d_su > 10: d_su = 10
 
        return d_su
    except:
        return 1

def get_daeun_data_list(ms, mb, ds, yb, order_dir, calc_d, age, db=None, utc_dt=None):
    # calc_d 값이 전달되지 않았거나 태년 천문 시각(utc_dt)이 있는 경우 정확한 대운수 연산 적용
    if utc_dt is not None:
        calc_d = get_daeun_su_accurate(utc_dt, order_dir)
    elif not calc_d:
        calc_d = 1
 
    daewun_list = []
    c_idx = GAN.index(ms) % 10 if ms in GAN else 0
    j_idx = JI.index(mb) % 12 if mb in JI else 0
 
    yb_hanja = K2H_JI.get(yb, yb)
    db_hanja = K2H_JI.get(db, db) if db else ""
 
    for i in range(10):
        val = i * 10 + calc_d
        c_idx_calc = (c_idx + (i + 1) * order_dir) % 10
        j_idx_calc = (j_idx + (i + 1) * order_dir) % 12
 
        c_hangul = GAN[c_idx_calc]
        j_hangul = JI[j_idx_calc]
 
        c = K2H_GAN.get(c_hangul, c_hangul)
        j = K2H_JI.get(j_hangul, j_hangul)
 
        ss_gan = get_ss(ds, c_hangul) or get_ss(ds, c) or "-"
        ss_ji = get_ss(ds, j_hangul) or get_ss(ds, j) or "-"
 
        try:
            un_sung = get_unsung(ds, j) or get_unsung(ds, j_hangul) or "-"
        except Exception:
            un_sung = "-"
 
        y_shin = get_12_shinsal(yb_hanja, j)
        if not y_shin or y_shin == "-":
            y_shin = get_12_shinsal(yb, j_hangul)
 
        d_shin = get_12_shinsal(db_hanja, j) if db_hanja else "-"
        if not d_shin or d_shin == "-":
            d_shin = get_12_shinsal(db, j_hangul) if db else "-"
 
        daewun_list.append({
            "age_range": f"{val}~{val+9}세",
            "ss_gan": ss_gan,
            "c_hanja": c,
            "c_hangul": c_hangul,
            "j_hanja": j,
            "j_hangul": j_hangul,
            "ss_ji": ss_ji,
            "un_sung": un_sung,
            "y_shinsal": y_shin,
            "d_shinsal": d_shin,
            "shin_sal": y_shin,
            "is_current": (val <= age < val + 10),
            "is_first": (i == 0)
        })
    return daewun_list

def get_daeun_fact_string(daewun_data_list):
    fact_str = "\n"
    for dw in daewun_data_list:
        age_range = dw.get("age_range", "정보없음")
        ganji = f"{dw.get('c_hangul', '')}{dw.get('j_hangul', '')}"
        ss = f"{dw.get('ss_gan', '')}{dw.get('ss_ji', '')}"
        fact_str += f"- {age_range} 대운 ({ganji}): 주요 기운({ss})\n"
    return fact_str


# ---- 1-F. 신청서 입력 보조 · 나이/성별/혼인 지침 · 육친 규칙 ----

def auto_fill_user_ganji():
    st.session_state['app_running'] = False
 
    ry = st.session_state.get("u_ry_rev", "")
    rm = st.session_state.get("u_rm_rev", "")
    rd = st.session_state.get("u_rd_rev", "")
    rt = st.session_state.get("u_rt_rev", "")
 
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
 
    _ry = _extract(ry)
    _rm = _extract(rm)
    _rd = _extract(rd)
 
    if not _ry or _ry == "??" or not _rm or _rm == "??" or not _rd or _rd == "??":
        st.session_state.pop('rev_success_msg', None)
        st.session_state['rev_error_msg'] = "간지를 2글자씩 정확히 입력하세요."
        return
 
    ry_h = K2H_GAN.get(_ry[0], _ry[0]) + K2H_JI.get(_ry[1], _ry[1])
    rm_h = K2H_GAN.get(_rm[0], _rm[0]) + K2H_JI.get(_rm[1], _rm[1])
    rd_h = K2H_GAN.get(_rd[0], _rd[0]) + K2H_JI.get(_rd[1], _rd[1])
 
    klc_find = KoreanLunarCalendar()
 
    time_map = {
        '자': '00:30 ~ 01:29 (朝子)시', '子': '00:30 ~ 01:29 (朝子)시',
        '축': '01:30 ~ 03:29 (丑)시', '丑': '01:30 ~ 03:29 (丑)시',
        '인': '03:30 ~ 05:29 (寅)시', '寅': '03:30 ~ 05:29 (寅)시',
        '묘': '05:30 ~ 07:29 (卯)시', '卯': '05:30 ~ 07:29 (卯)시',
        '진': '07:30 ~ 09:29 (辰)시', '辰': '07:30 ~ 09:29 (辰)시',
        '사': '09:30 ~ 11:29 (巳)시', '巳': '09:30 ~ 11:29 (巳)시',
        '오': '11:30 ~ 13:29 (午)시', '午': '11:30 ~ 13:29 (午)시',
        '미': '13:30 ~ 15:29 (未)시', '未': '13:30 ~ 15:29 (未)시',
        '신': '15:30 ~ 17:29 (申)시', '申': '15:30 ~ 17:29 (申)시',
        '유': '17:30 ~ 19:29 (酉)시', '酉': '17:30 ~ 19:29 (酉)시',
        '술': '19:30 ~ 21:29 (戌)시', '戌': '19:30 ~ 21:29 (戌)시',
        '해': '21:30 ~ 23:29 (亥)시', '亥': '21:30 ~ 23:29 (亥)시'
    }
 
    matched_list = []
 
    # 🚨 1800년부터 2050년까지 싹 다 뒤져서 1997, 1937년 등 모든 연도를 수집합니다!
    for y in range(2050, 1800, -1):
        klc_find.setSolarDate(y, 7, 1)
        gj_y = klc_find.getChineseGapJaString().split()
        if gj_y and gj_y[0][:2] == ry_h:
            curr_dt = dt_mod.date(y+1, 2, 28)
            while curr_dt >= dt_mod.date(y, 1, 1):
                klc_find.setSolarDate(curr_dt.year, curr_dt.month, curr_dt.day)
                gj = klc_find.getChineseGapJaString().split()
                if len(gj) >= 3 and gj[0][:2] == ry_h and gj[1][:2] == rm_h and gj[2][:2] == rd_h:
                    rt_val = "시간 모름"
                    if rt:
                        clean_rt = rt.replace("시", "").strip()
                        if clean_rt:
                            ji_char = clean_rt[-1]
                            rt_h = K2H_JI.get(ji_char, ji_char)
                            rt_val = time_map.get(rt_h, "시간 모름")
 
                    is_leap_str = "윤달" if klc_find.isIntercalation else "평달"
                    display_str = f"양력 {curr_dt.year}년 {curr_dt.month}월 {curr_dt.day}일\n(음력 {klc_find.lunarYear}년 {klc_find.lunarMonth}월 {klc_find.lunarDay}일, {is_leap_str})"
 
                    matched_list.append({
                        "display": display_str,
                        "y": curr_dt.year,
                        "m": curr_dt.month,
                        "d": curr_dt.day,
                        "t": rt_val
                    })
                    break
                curr_dt -= dt_mod.timedelta(days=1)
 
    if not matched_list:
        st.session_state['rev_error_msg'] = "일치하는 날짜가 없습니다."
        st.session_state.pop('rev_success_msg', None)
        st.session_state.pop('u_matched_list', None)
    else:
        st.session_state.pop('rev_error_msg', None)
        st.session_state['u_matched_list'] = matched_list
        st.session_state['s_y'] = matched_list[0]['y']
        st.session_state['s_m'] = matched_list[0]['m']
        st.session_state['s_d'] = matched_list[0]['d']
        st.session_state['s_t'] = matched_list[0]['t']
 
        if len(matched_list) == 1:
            st.session_state['rev_success_msg'] = "✅ 자동입력 완료!"
        else:
            st.session_state['rev_success_msg'] = f"✅ {len(matched_list)}개의 날짜가 발견되었습니다. 아래에서 선택하세요."

def auto_fill_partner_ganji():
    st.session_state['app_running'] = False
 
    p_ry = st.session_state.get("p_ry_rev", "")
    p_rm = st.session_state.get("p_rm_rev", "")
    p_rd = st.session_state.get("p_rd_rev", "")
    p_rt = st.session_state.get("p_rt_rev", "")
 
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
 
    _p_ry = _extract(p_ry)
    _p_rm = _extract(p_rm)
    _p_rd = _extract(p_rd)
 
    if not _p_ry or _p_ry == "??" or not _p_rm or _p_rm == "??" or not _p_rd or _p_rd == "??":
        st.session_state.pop('rev_p_success_msg', None)
        st.session_state['rev_p_error_msg'] = "간지를 2글자씩 정확히 입력하세요."
        return
 
    p_ry_h = K2H_GAN.get(_p_ry[0], _p_ry[0]) + K2H_JI.get(_p_ry[1], _p_ry[1])
    p_rm_h = K2H_GAN.get(_p_rm[0], _p_rm[0]) + K2H_JI.get(_p_rm[1], _p_rm[1])
    p_rd_h = K2H_GAN.get(_p_rd[0], _p_rd[0]) + K2H_JI.get(_p_rd[1], _p_rd[1])
 
    klc_find = KoreanLunarCalendar()
 
    time_map = {
        '자': '00:30 ~ 01:29 (朝子)시', '子': '00:30 ~ 01:29 (朝子)시',
        '축': '01:30 ~ 03:29 (丑)시', '丑': '01:30 ~ 03:29 (丑)시',
        '인': '03:30 ~ 05:29 (寅)시', '寅': '03:30 ~ 05:29 (寅)시',
        '묘': '05:30 ~ 07:29 (卯)시', '卯': '05:30 ~ 07:29 (卯)시',
        '진': '07:30 ~ 09:29 (辰)시', '辰': '07:30 ~ 09:29 (辰)시',
        '사': '09:30 ~ 11:29 (巳)시', '巳': '09:30 ~ 11:29 (巳)시',
        '오': '11:30 ~ 13:29 (午)시', '午': '11:30 ~ 13:29 (午)시',
        '미': '13:30 ~ 15:29 (未)시', '未': '13:30 ~ 15:29 (未)시',
        '신': '15:30 ~ 17:29 (申)시', '申': '15:30 ~ 17:29 (申)시',
        '유': '17:30 ~ 19:29 (酉)시', '酉': '17:30 ~ 19:29 (酉)시',
        '술': '19:30 ~ 21:29 (戌)시', '戌': '19:30 ~ 21:29 (戌)시',
        '해': '21:30 ~ 23:29 (亥)시', '亥': '21:30 ~ 23:29 (亥)시'
    }
 
    matched_list = []
 
    for y in range(2050, 1800, -1):
        klc_find.setSolarDate(y, 7, 1)
        gj_y = klc_find.getChineseGapJaString().split()
        if gj_y and gj_y[0][:2] == p_ry_h:
            curr_dt = dt_mod.date(y+1, 2, 28)
            while curr_dt >= dt_mod.date(y, 1, 1):
                klc_find.setSolarDate(curr_dt.year, curr_dt.month, curr_dt.day)
                gj = klc_find.getChineseGapJaString().split()
                if len(gj) >= 3 and gj[0][:2] == p_ry_h and gj[1][:2] == p_rm_h and gj[2][:2] == p_rd_h:
                    rt_val = "시간 모름"
                    if p_rt:
                        clean_p_rt = p_rt.replace("시", "").strip()
                        if clean_p_rt:
                            ji_char_p = clean_p_rt[-1]
                            p_rt_h = K2H_JI.get(ji_char_p, ji_char_p)
                            rt_val = time_map.get(p_rt_h, "시간 모름")
 
                    is_leap_str = "윤달" if klc_find.isIntercalation else "평달"
                    display_str = f"양력 {curr_dt.year}년 {curr_dt.month}월 {curr_dt.day}일\n(음력 {klc_find.lunarYear}년 {klc_find.lunarMonth}월 {klc_find.lunarDay}일, {is_leap_str})"
 
                    matched_list.append({
                        "display": display_str,
                        "y": curr_dt.year,
                        "m": curr_dt.month,
                        "d": curr_dt.day,
                        "t": rt_val
                    })
                    break
                curr_dt -= dt_mod.timedelta(days=1)
 
    if not matched_list:
        st.session_state['rev_p_error_msg'] = "일치하는 날짜가 없습니다."
        st.session_state.pop('rev_p_success_msg', None)
        st.session_state.pop('p_matched_list', None)
    else:
        st.session_state.pop('rev_p_error_msg', None)
        st.session_state['p_matched_list'] = matched_list
        st.session_state['p_y_in'] = matched_list[0]['y']
        st.session_state['p_m_in'] = matched_list[0]['m']
        st.session_state['p_d_in'] = matched_list[0]['d']
        st.session_state['p_t_key'] = matched_list[0]['t']
 
        if len(matched_list) == 1:
            st.session_state['rev_p_success_msg'] = "✅ 자동입력 완료!"
        else:
            st.session_state['rev_p_success_msg'] = f"✅ {len(matched_list)}개의 날짜가 발견되었습니다. 아래에서 선택하세요."

def search_dates_by_ganji(ry_h, rm_h, rd_h, rt_ji=None, base_year=None):
    if base_year is None:
        base_year = dt_mod.datetime.now().year
 
    ry_h = _to_hanja(ry_h[:1]) + _to_hanja_ji(ry_h[1:]) if len(ry_h)>=2 else ry_h
    rm_h = _to_hanja(rm_h[:1]) + _to_hanja_ji(rm_h[1:]) if len(rm_h)>=2 else rm_h
    rd_h = _to_hanja(rd_h[:1]) + _to_hanja_ji(rd_h[1:]) if len(rd_h)>=2 else rd_h
 
    time_map = {
        '자': '00:30 ~ 01:29 (朝子)시', '子': '00:30 ~ 01:29 (朝子)시',
        '축': '01:30 ~ 03:29 (丑)시', '丑': '01:30 ~ 03:29 (丑)시',
        '인': '03:30 ~ 05:29 (寅)시', '寅': '03:30 ~ 05:29 (寅)시',
        '묘': '05:30 ~ 07:29 (卯)시', '卯': '05:30 ~ 07:29 (卯)시',
        '진': '07:30 ~ 09:29 (辰)시', '辰': '07:30 ~ 09:29 (辰)시',
        '사': '09:30 ~ 11:29 (巳)시', '巳': '09:30 ~ 11:29 (巳)시',
        '오': '11:30 ~ 13:29 (午)시', '午': '11:30 ~ 13:29 (午)시',
        '미': '13:30 ~ 15:29 (未)시', '未': '13:30 ~ 15:29 (未)시',
        '신': '15:30 ~ 17:29 (申)시', '申': '15:30 ~ 17:29 (申)시',
        '유': '17:30 ~ 19:29 (酉)시', '酉': '17:30 ~ 19:29 (酉)시',
        '술': '19:30 ~ 21:29 (戌)시', '戌': '19:30 ~ 21:29 (戌)시',
        '해': '21:30 ~ 23:29 (亥)시', '亥': '21:30 ~ 23:29 (亥)시'
    }
 
    target_time_str = time_map.get(rt_ji, "시간 모름") if rt_ji else "시간 모름"
    matched_results = []
    klc = KoreanLunarCalendar()
 
    ref_dt = dt_mod.date(1900, 1, 1)
    gan_list = ['甲','乙','丙','丁','戊','己','庚','辛','壬','癸']
    ji_list = ['子','丑','寅','卯','辰','巳','午','未','申','酉','戌','亥']
 
    target_d_idx = -1
    for idx in range(60):
        if (gan_list[idx % 10] + ji_list[idx % 12]) == rd_h:
            target_d_idx = idx
            break
 
    if target_d_idx == -1:
        return []
 
    start_date = dt_mod.date(1900, 1, 1)
    end_date = dt_mod.date(2050, 12, 31)
 
    offset = (target_d_idx - 10) % 60
    first_match = start_date + dt_mod.timedelta(days=offset)
 
    curr = first_match
    while curr <= end_date:
        y_p, m_p, _ = get_true_year_month_pillar(curr.year, curr.month, curr.day, 12, 0)
        if y_p == ry_h and m_p == rm_h:
            klc.setSolarDate(curr.year, curr.month, curr.day)
            s_sol_fmt = f"{curr.year}년 {curr.month:02d}월 {curr.day:02d}일"
            s_lun_fmt = f"{klc.lunarYear}년 {klc.lunarMonth:02d}월 {klc.lunarDay:02d}일"
            age_calc = base_year - curr.year + 1
 
            matched_results.append({
                "display": f"양력 {s_sol_fmt}\n(음력 {s_lun_fmt}, {age_calc}세)",
                "y": int(curr.year),
                "m": int(curr.month),
                "d": int(curr.day),
                "t": target_time_str
            })
        curr += dt_mod.timedelta(days=60)
 
    matched_results.sort(key=lambda item: abs(item["y"] - (base_year - 40)))
 
    return matched_results

def get_opposite_gender(gender): return "여성" if gender == "남성" else "남성"

def update_partner_gender(): st.session_state["f_g"] = get_opposite_gender(st.session_state.get("u_g", "남성"))

def update_user_gender(): st.session_state["u_g"] = get_opposite_gender(st.session_state.get("f_g", "여성"))

def get_cheoneul_wonguk_fact(day_gan, jjis):
    """천을귀인 두 글자 가운데 이 사주(원국)에 실제로 있는 글자와 그 위치를 알려 주는 사실문.
    day_gan = 일간 한자, jjis = [시지, 일지, 월지, 년지] 순서의 지지 글자 목록."""
    _map = {'甲': '丑未', '乙': '子申', '丙': '酉亥', '丁': '酉亥', '戊': '丑未', '己': '子申', '庚': '丑未', '辛': '寅午', '壬': '卯巳', '癸': '卯巳'}
    _ddi = {'子': '쥐띠', '丑': '소띠', '寅': '호랑이띠', '卯': '토끼띠', '辰': '용띠', '巳': '뱀띠', '午': '말띠', '未': '양띠', '申': '원숭이띠', '酉': '닭띠', '戌': '개띠', '亥': '돼지띠'}
    _when = ["말년기", "중장년기", "청년기", "성장기"]          # jjis 순서(시지·일지·월지·년지)와 같음
    _where = ["시지", "일지", "월지", "년지"]
    pair = _map.get(day_gan)
    if not pair:
        return "천을귀인 자료 없음"
    have, miss = [], []
    for ch in pair:
        spots = [i for i, j in enumerate(jjis) if j == ch]
        if spots:
            have.append(f"{ch}({_ddi[ch]})는 " + ", ".join(f"{_when[i]}({_where[i]})" for i in spots) + "에 있음")
        else:
            miss.append(f"{ch}({_ddi[ch]})")
    head = f"천을귀인 글자는 {pair[0]}({_ddi[pair[0]]})와 {pair[1]}({_ddi[pair[1]]})입니다. "
    if have and miss:
        return head + "사주 안에 있는 글자: " + "; ".join(have) + ". 사주 안에 없는 글자: " + ", ".join(miss) + "."
    if have:
        return head + "두 글자 모두 사주 안에 있음: " + "; ".join(have) + "."
    return head + "두 글자 모두 사주 여덟 글자에 없음(운에서 그 띠를 만날 때 도움을 받는 구조)."


def get_age_prompt(age):
    """나이별 풀이 방향 + 나이별 말투 지시를 합쳐서 돌려줍니다."""
    return _get_age_prompt_base(age) + "\n" + get_age_tone_prompt(age)


def get_age_tone_prompt(age):
    common = (
        "[말투 지시 - 공통 규칙의 말투 안내보다 이 지시를 따르십시오] "
        "존댓말을 지키되 딱딱한 합니다체로 굳히지 말고 해요체를 중심으로 자연스럽게 쓰십시오. "
        "높임은 손님이 하는 행동(하시는, 챙기시면)에만 쓰고, 일·운·변화·기운 같은 사물에는 쓰지 마십시오"
        "(예: '변화가 있으실 거예요'는 틀리고 '변화가 있을 거예요'가 맞습니다). "
        "'~해요'만 이어지지 않도록 '~예요', '~거든요', '~답니다'를 섞고, 반말은 쓰지 마십시오. "
    )
    if age < 30:
        tone = "10~20대 말투: 친구처럼 편하게, 짧은 문장과 구어체로 쓰되 존댓말은 유지하십시오. (예: 올해는 일에서 변화가 좀 있을 거예요. 흐름이 바뀌는 해거든요.)"
    elif age < 40:
        tone = "30대 말투: 자연스럽고 담백하게, 군더더기 없이 쓰십시오. (예: 올해는 일에서 변화가 생겨요. 새로 맡는 일이 늘 수 있어요.)"
    elif age < 50:
        tone = "40대 말투: 차분하고 정중한 현대적 겸손체로 쓰십시오. (예: 올해는 하시는 일에서 변화가 있을 거예요.)"
    else:
        tone = "50대 이상 말투: 공손하고 따뜻하게, 쉬운 말과 짧은 문장으로 쓰십시오. (예: 올해는 하시는 일에 변화가 있어요. 서두르지 않으셔도 괜찮아요.)"
    return common + tone


def _get_age_prompt_base(age):
    if age < 20:
        return (
            f"신청자는 청소년기(10대, 현재 {age}세)입니다. "
            "학업 진학운과 부모 형제운을 최우선으로 상세히 분석하고 재물 사업운은 축소하십시오. "
            "관심사는 진학·학업과 친구·연애이므로 그 이야기를 중심으로 풀고, 결혼·자녀·말년 이야기는 꺼내지 않고 '먼 앞날과 진로'로 풀어 주십시오. "
            "문장 끝은 '~해요', '~이에요' 같은 해요체로 부드럽게 써 주십시오."
        )
    elif age < 25:
        return (
            f"신청자는 청년 초기(20대 초반, 현재 {age}세)로 대학생이거나 입시·취업을 준비하는 시기입니다. "
            "관심사는 진학·학업·취업 준비와 연애이므로 그 이야기를 중심으로 풀어 주십시오. "
            "결혼·자녀·말년 이야기는 꺼내지 않고 '먼 앞날과 진로·계획'으로 풀며, 재물 사업운은 축소하십시오. "
            "고리타분한 명리 용어를 버리고 2030 청년들이 공감할 수 있는 세련된 어휘로 통변하십시오. "
            "문장 끝은 '~해요', '~이에요' 같은 해요체로 부드럽게 써 주십시오."
        )
    elif age < 35:
        return (
            f"신청자는 청년기(20대 중후반~30대 초중반, 현재 {age}세) MZ세대입니다. "
            "고리타분한 명리 용어를 버리고 직업은 '스타트업, 프리랜서, 워라밸, 이직, 퍼스널 브랜딩', "
            "연애는 '소개팅, 썸, 연인 간의 소통, 결혼 준비' 등 2030 청년들이 100% 공감할 수 있는 "
            "세련되고 트렌디한 어휘로 통변하십시오. 신청자가 미혼이면 '말년'이라는 말은 쓰지 않고 '먼 앞날과 가정 계획'으로, 자녀는 '미래의 가정과 자녀 계획'으로 부드럽게 풀어 주십시오. 문장 끝은 '~해요', '~이에요' 같은 해요체로 부드럽게 써 주십시오."
        )
    elif age < 40:
        return (
            f"신청자는 청년기(20~30대, 현재 {age}세) MZ세대입니다. "
            "고리타분한 명리 용어를 버리고 직업은 '스타트업, 프리랜서, 워라밸, 퍼스널 브랜딩', "
            "연애는 '소개팅, 썸, 연인 간의 소통' 등 2030 청년들이 100% 공감할 수 있는 "
            "세련되고 트렌디한 어휘로 통변하십시오. 문장 끝은 '~해요', '~이에요' 같은 해요체로 부드럽게 써 주십시오."
        )
    elif age < 60:
        return (
            f"신청자는 중장년기(40~50대, 현재 {age}세)입니다. "
            "재성운과 관직 명예운에 집중하여 현실적인 자산 관리와 사회적 성취를 중심으로 서술하십시오."
        )
    else:
        return (
            f"신청자는 노년기(60대 이상, 현재 {age}세)입니다. "
            "건강운 및 심리적 평안, 노후 자산 안정을 최우선으로 깊이 다루십시오. "
            "육친(배우자, 자녀)을 통변할 때는 단순한 십성의 강약 공식을 그대로 적용하지 말고, "
            "오랜 세월 함께한 관계 속에서 감정 표현이 무언적으로 깊어지거나, "
            "기대와 현실의 누적된 간극이 심리적 상처로 남아있을 수 있다는 식으로, "
            "시간의 깊이와 관계의 구조화라는 차원을 반드시 함께 고려하여 서술하십시오. "
            "어투는 연세에 걸맞게 차분하고 존중하는 존댓말로 하되, "
            "'패가망신', '폭군', '초토화', '절대 자중'처럼 불안이나 거부감을 주는 센 단어는 그대로 옮기지 말고 "
            "'마음을 가라앉히고 천천히 움직이시면 좋겠어요'처럼 순화하십시오. "
            "명리 키워드(학업원만, 당선, 신분상승 등)가 노년의 삶과 맞지 않으면 그대로 쓰지 말고 "
            "건강, 평안, 가족, 살림, 자산 관리 같은 현재 삶의 언어로 풀어 쓰십시오."
        )

def get_gender_prompt(gender):
    if gender == "여성": return "여성 내담자(여명)이므로 육친 적용 시 관성(官星)을 배우자/남편으로, 식상(食傷)을 자식으로 엄격히 적용하십시오."
    else: return "남성 내담자(남명)이므로 육친 적용 시 재성(財星)을 배우자/아내로, 관성(官星)을 자식으로 엄격히 적용하십시오."

def get_marital_prompt(gender, marital):
    if marital == "기혼": return f"현재 기혼 상태이므로 {'남편' if gender == '여성' else '아내'}과의 실질적인 가내 평안, 정서적 유대, 부부 관계 유지 전략에 집중하여 통변하십시오."
    elif marital == "돌싱": return "현재 이혼/사별(돌싱) 상태이므로 과거 인연에 대한 성찰과 함께 새로운 재혼 및 운명적 재기 인연에 집중하여 통변하십시오. 이혼인지 사별인지는 알 수 없으니 '이혼'이나 '사별'로 단정하지 말고 '지난 인연'이라고 표현하십시오."
    elif marital == "미혼": return f"현재 미혼 상태이므로 {'미래의 남편' if gender == '여성' else '미래의 아내'}이 될 인연의 도래 시기와 연애/결혼 준비 전략에 집중하여 통변하십시오."
    else: return "혼인 상태가 분명하지 않으므로 결혼 여부를 단정하지 말고, '배우자 인연'이라는 중립적인 표현으로 인연의 흐름과 관계 운을 통변하십시오."

def get_yukchin_rule(gender, marital):
    if gender == '남성':
        return (
            f"\n🚨 [육친 통변 특수부대 절대 규칙 (남성용)]:\n"
            f"- 본 내담자는 남성(현재 상태: {marital})입니다. 아래의 명리학적 육친 생극제화 및 대체 규칙을 100% 엄수하십시오.\n"
            f"1. 👨‍👩‍👦 [핵심 가족]:\n"
            f"   - 아내(부인) = 정재 (정재가 없으면 편재로 대체)\n"
            f"   - 애인(여친) = 편재 (편재가 없으면 정재로 대체)\n"
            f"   - 자녀 = 관성(정관/편관) 🚨(경고: 남명에서 '식상'을 자녀로 풀이하는 즉시 치명적 오류로 간주함!)\n"
            f"2. 👵👴 [부모 및 조부모]:\n"
            f"   - 아버지 = 편재 (없으면 정재) / 어머니 = 정인 (없으면 편인)\n"
            f"   - 조부(할아버지) = 편인 / 조모(할머니) = 상관\n"
            f"3. 🏠 [처가 및 형제]:\n"
            f"   - {'장모(처가) = 식상 (아내를 생하는 기운)' if marital == '기혼' else '장모·처가 이야기는 쓰지 않음(기혼이 아님). 식상은 표현·재능으로만 풀 것'}\n"
            f"   - 동성 형제(형/남동생) = 비견 / 이성 형제(누나/여동생) = 겁재\n"
            f"4. 🚨 [상태별 호칭 맞춤형 타겟팅]: 내담자의 현재 혼인 상태({marital})를 반드시 반영하십시오.\n"
            f"   - 기혼: '현재 아내/배우자'로 칭할 것.\n"
            f"   - 미혼: '미래의 인연'으로 칭할 것.\n"
            f"   - 선택 없음(밝히지 않음): 혼인 여부를 짐작하지 말고 '배우자 인연'처럼 중립적으로 칭할 것.\n"
            f"   - 🚨돌싱(이혼/사별): '과거의 인연(전처)'에 대한 성찰이나 '새로운 인연(재혼운)'으로 변환하여 카운슬링할 것.\n"
        )
    else:
        return (
            f"\n🚨 [육친 통변 특수부대 절대 규칙 (여성용)]:\n"
            f"- 본 내담자는 여성(현재 상태: {marital})입니다. 아래의 명리학적 육친 생극제화 및 대체 규칙을 100% 엄수하십시오.\n"
            f"1. 👩‍❤️‍👨 [핵심 가족]:\n"
            f"   - 남편 = 정관 (정관이 없으면 편관으로 대체)\n"
            f"   - 애인(남친) = 편관 (편관이 없으면 정관으로 대체)\n"
            f"   - 자녀 = 식상(식신/상관) 🚨(경고: 여명에서 '관성'을 자녀로 풀이하는 즉시 치명적 오류로 간주함!)\n"
            f"2. 👵👴 [부모 및 조부모]:\n"
            f"   - 아버지 = 편재 (없으면 정재) / 어머니 = 정인 (없으면 편인)\n"
            f"   - 조부(외할아버지) = 편인 / 조모(외할머니) = 상관\n"
            f"3. 🏠 [시댁 및 자매]:\n"
            f"   - {'시어머니(시댁) = 재성 (남편을 생하는 기운)' if marital == '기혼' else '시어머니·시댁 이야기는 쓰지 않음(기혼이 아님). 재성은 재물로만 풀 것'}\n"
            f"   - 동성 형제(언니/여동생) = 비견 / 이성 형제(오빠/남동생) = 겁재\n"
            f"4. 🚨 [상태별 호칭 맞춤형 타겟팅]: 내담자의 현재 혼인 상태({marital})를 반드시 반영하십시오.\n"
            f"   - 기혼: '현재 남편/배우자'로 칭할 것.\n"
            f"   - 미혼: '미래의 인연'으로 칭할 것.\n"
            f"   - 선택 없음(밝히지 않음): 혼인 여부를 짐작하지 말고 '배우자 인연'처럼 중립적으로 칭할 것.\n"
            f"   - 🚨돌싱(이혼/사별): '과거의 인연(전 남편)'에 대한 성찰이나 '새로운 인연(재혼운)'으로 변환하여 카운슬링할 것.\n"
        )


# ==============================================================================
# PART 2. [1-x 개인 사주] 1-1 종합 · 1-2 올해 · 1-3 이달 · 1-4 이번주/일운
# ==============================================================================


# ---- 2-A. 체용(體用) 폭포수 : 대운 → 세운 → 월운 → 일운 (전/후반기 천간·지지 반영) ----

CHE_YONG_MATRIX_TEXT = """- 체(비겁)+용(비겁): 식상발흥, 직무개척, 건강호조, 출산운, 처가와 유정
- 체(비겁)+용(식상): 업무원만, 진취력, 건강호조, 원행(遠行), 발표, 여행
- 체(비겁)+용(재성): 손재, 소비, 이성난, 가정불화, 부친반목
- 체(비겁)+용(관성): 설화, 관재, 가족불화, 직장문제, 공명심
- 체(비겁)+용(인성): 의식주안정, 스카우트, 계약, 학업순성, 합격, 가정화목
- 체(식상)+용(비겁): 사업원만, 결과만족, 명진(名振), 의기투합, 긍정심
- 체(식상)+용(식상): 재성발흥, 재적성취, 이성운, 가정원만, 재물입고, 환대
- 체(식상)+용(재성): 이재순성, 사업원만, 인연, 가족화목, 건강, 횡재
- 체(식상)+용(관성): 건강악화, 직업불안, 직주이동, 관재, 설화, 가족불화
- 체(식상)+용(인성): 직업불안, 건강문제, 계약파기, 학문불안, 의식주 불안
- 체(재성)+용(비겁): 일득삼재, 손재, 부부갈등, 과소비, 업무지연
- 체(재성)+용(식상): 여행, 결과만족, 횡재수, 가정화목, 득자운
- 체(재성)+용(재성): 관성발흥, 직업운 상승, 이성운 순성, 가정원만
- 체(재성)+용(관성): 신분상승, 출마, 천거, 장기출장, 가정화목, 이성운
- 체(재성)+용(인성): 매사불성, 소비지출, 가족불화, 계약파기, 손재, 흉사
- 체(관성)+용(비겁): 업무지연, 관재, 설화, 다툼, 허언, 선민의식
- 체(관성)+용(식상): 명예훼손, 직업이동, 질책, 가족불화, 이성난
- 체(관성)+용(재성): 사업운 원만, 이성운 순성, 가정원만, 취업, 명예
- 체(관성)+용(관성): 인성발흥, 승진승급, 계약성사, 자식운 원만
- 체(관성)+용(인성): 합격, 승진, 계약, 스카우트, 의식주 안정, 당선
- 체(인성)+용(비겁): 건강호조, 학업원만, 신분상승, 당선, 명예, 안정
- 체(인성)+용(식상): 불안정, 계약파기, 학업불성, 구설, 육친흉사, 자식불효
- 체(인성)+용(재성): 지출, 탈재, 파재, 사기수, 손재, 분주다망, 시성종패
- 체(인성)+용(관성): 업무원활, 학업성취, 승진승급, 영전, 합격, 포상
- 체(인성)+용(인성): 비겁발흥, 명예, 명진, 칭찬, 주체성 확립, 학문성취"""

def get_group_ss(ss_name):
    if not ss_name or ss_name == "-": return "비겁"
    if ss_name in ["비견", "겁재"]: return "비겁"
    if ss_name in ["식신", "상관"]: return "식상"
    if ss_name in ["편재", "정재"]: return "재성"
    if ss_name in ["편관", "정관"]: return "관성"
    if ss_name in ["편인", "정인"]: return "인성"
    return "비겁"

def get_execution_yong(upper_group, lower_group):
    matrix = {
        '비겁': {'비겁':'비겁', '식상':'식상', '재성':'재성', '관성':'관성', '인성':'인성'},
        '식상': {'비겁':'인성', '식상':'비겁', '재성':'식상', '관성':'재성', '인성':'관성'},
        '재성': {'비겁':'관성', '식상':'인성', '재성':'비겁', '관성':'식상', '인성':'재성'},
        '관성': {'비겁':'재성', '식상':'관성', '재성':'인성', '관성':'비겁', '인성':'식상'},
        '인성': {'비겁':'식상', '식상':'재성', '재성':'관성', '관성':'인성', '인성':'비겁'}
    }
    return matrix.get(upper_group, {}).get(lower_group, '비겁')

def get_matrix_keyword(che_group, yong_group):
    target_str = f"- 체({che_group})+용({yong_group}):"
    for line in CHE_YONG_MATRIX_TEXT.splitlines():
        if line.startswith(target_str):
            return line.split(":", 1)[1].strip()
    return "변화 감지"

def get_dw_fact_str(dw_che, dw_yong, dw_kw):
    return f"체운(무대): {dw_che} / 용운(사건): {dw_yong} ➔ 도출 키워드: {dw_kw}"

# ---- 대운 체(體) 흐름 사실문 (신청자·상대방 공통 — app.py가 불러다 씁니다) ----
_CHE_GEN = {'비겁': '식상', '식상': '재성', '재성': '관성', '관성': '인성', '인성': '비겁'}
_CHE_CTRL = {'비겁': '재성', '식상': '관성', '재성': '인성', '관성': '비겁', '인성': '식상'}

def get_che_relation(a, b):
    """전반기 체(a)에서 후반기 체(b)로 이어지는 관계: 동기·순생·역생·순극·역극"""
    if a == b: return "동기"
    if _CHE_GEN.get(a) == b: return "순생"
    if _CHE_GEN.get(b) == a: return "역생"
    if _CHE_CTRL.get(a) == b: return "순극"
    if _CHE_CTRL.get(b) == a: return "역극"
    return "관계없음"

def get_daewun_che_flow_str(dw_list, dir_name=""):
    """대운 목록 → AI에게 넘기는 '대운 체 흐름' 사실문. 방향(순행·역행)을 주지 않으면 대운 천간이 +1씩 가는지로 직접 판정합니다."""
    if not dw_list:
        return "대운 체 흐름 정보 없음"
    if not dir_name:
        try:
            gi = [GAN.index(d['c_hangul']) for d in dw_list[:2]]
            dir_name = "순행" if (gi[1] - gi[0]) % 10 == 1 else "역행"
        except Exception:
            dir_name = ""
    cur = next((i for i, d in enumerate(dw_list) if d.get('is_current')), 0)
    parts = []
    for i, d in enumerate(dw_list):
        c1, c2 = get_group_ss(d['ss_gan']), get_group_ss(d['ss_ji'])
        mark = " [미래대운]" if i > cur else ""
        parts.append(f"{d['age_range']}({d['c_hanja']}{d['j_hanja']}): 전반기체({c1})/후반기체({c2}) / 전환관계({get_che_relation(c1, c2)}) / 대운 지지 12운성({d['un_sung']}){mark}")
    head = f"[대운 방향: {dir_name} — 대운 천간의 십성이 {'인성에서 비겁, 식상, 재성, 관성' if dir_name == '순행' else '관성에서 재성, 식상, 비겁, 인성'} 순서로 이어짐] " if dir_name else ""
    return head + " / ".join(parts)


try:
    from flow_chart import GROUP_LABEL as _DW_STAGE_NAME   # 다섯 기운 이름은 flow_chart.py 한 곳만 고칩니다
except Exception:
    _DW_STAGE_NAME = {"비겁": "동료·경쟁", "식상": "표현·행동", "재성": "재물·실행", "관성": "책임·직장", "인성": "배움·문서"}


def get_daewun_heading_str(dw_list):
    """대운 목록 → 1-1 풀이의 대운 소제목 완성 문구. 번호·나이·간지·전후반 무대를 앱이 정해 AI가 옮겨 쓰기만 하게 합니다."""
    if not dw_list:
        return "대운 소제목 정보 없음"
    rows = []
    last = len(dw_list) - 1
    _cur_i = next((k for k, x in enumerate(dw_list) if x.get('is_current')), 0)
    for i, d in enumerate(dw_list):
        try:
            a, b = str(d['age_range']).replace('세', '').split('~')
            age = f"{int(a)}세~{int(b)}세"
        except Exception:
            age = str(d.get('age_range', ''))
        n1 = _DW_STAGE_NAME.get(get_group_ss(d['ss_gan']), "동료·경쟁")
        n2 = _DW_STAGE_NAME.get(get_group_ss(d['ss_ji']), "동료·경쟁")
        _fin = (ord(n2[-1]) - 0xAC00) % 28
        _ro = "로" if _fin in (0, 8) else "으로"
        tail = f"{n1}에서 {n2}{_ro}" if n1 != n2 else f"내내 {n1}"
        mark = ""
        if i == last:
            mark = "   ← 이 대운은 소제목과 풀이를 쓰지 않습니다"
        elif d.get('is_current'):
            mark = "   ← 현재 대운"
        rows.append(f"({i + 1}) {age} ({d['c_hanja']}{d['j_hanja']}대운), {tail}{mark}")
    return "\n".join(rows)


def get_couple_daewun_overlap_str(m_info, f_info, base_year=None, max_segments=4):
    """남명·여명의 대운이 '실제 달력 연도' 기준으로 겹치는 구간(올해부터)을 사실문으로 만듭니다.
    두 사람의 나이가 다르므로 나이 숫자가 아니라 (양력 출생년 + 나이 - 1) 연도로 비교합니다.
    m_info / f_info = {'birth_year': 양력 출생년, 'dw': 대운 목록}"""
    base_year = base_year or dt_mod.date.today().year

    def _spans(info):
        out = []
        by = int(info['birth_year'])
        for d in info.get('dw', []):
            a, b = str(d['age_range']).split('~')
            s0, e0 = int(a), int(b.replace('세', ''))
            out.append((by + s0 - 1, by + e0 - 1, d))
        return out

    def _tag(d):
        c1, c2 = get_group_ss(d['ss_gan']), get_group_ss(d['ss_ji'])
        return (f"{d['c_hanja']}{d['j_hanja']}대운({d['age_range']}, 전반기체 {c1}/후반기체 {c2}, "
                f"전환관계 {get_che_relation(c1, c2)}, 12운성 {d['un_sung']})")

    try:
        ms, fs = _spans(m_info), _spans(f_info)
    except Exception:
        return "대운 교차 정보 없음"
    segs = []
    for a1, a2, md in ms:
        for b1, b2, fd in fs:
            s, e = max(a1, b1), min(a2, b2)
            if s <= e and e >= base_year:
                segs.append((s, e, md, fd))
    segs.sort(key=lambda x: x[0])
    lines = []
    for s, e, md, fd in segs[:max_segments]:
        when = "현재 진행" if s <= base_year else "앞으로 올 구간"
        lines.append(f"[{when}] {s}년~{e}년: 남명 {_tag(md)} / 여명 {_tag(fd)}")
    if not lines:
        return "대운 교차 정보 없음"
    return f"(달력 연도 기준, 올해 {base_year}년) " + " / ".join(lines)


def get_daewun_wave_compare(m_info, f_info, m_yong_text, f_yong_text, start_age=20, end_age=89):
    """두 사람의 대운을 달력 연도로 겹쳐 20~80대 인생 전체의 '파도 높이'를 비교합니다.
    파도 높이 = 십성·용신(45%) + 대운 지지 12운성(30%) + 대운 지지 12신살(25%).
    반환: (0~10점, AI 용 사실문). 비교할 연도가 모자라면 (None, 안내문)."""
    EL = {}
    for chars, el in (("甲乙寅卯", "목"), ("丙丁巳午", "화"), ("戊己辰戌丑未", "토"), ("庚辛申酉", "금"), ("壬癸亥子", "수")):
        for ch in chars:
            EL[ch] = el
    SS_Q = {'정인': 1.0, '식신': 1.0, '정재': 1.0, '편재': 1.0, '정관': 1.0, '비견': 0.6,
            '편인': 0.4, '편관': 0.4, '상관': 0.35, '겁재': 0.35}
    UN_P = {'건록': 1.0, '제왕': 1.0, '관대': 0.8, '장생': 0.8, '목욕': 0.5, '쇠': 0.5, '양': 0.5,
            '병': 0.3, '태': 0.3, '사': 0.1, '묘': 0.1, '절': 0.1}
    SHIN_P = {'장성살': 1.0, '반안살': 0.9, '지살': 0.6, '역마살': 0.6, '화개살': 0.6, '년살': 0.55,
              '망신살': 0.35, '육해살': 0.3, '월살': 0.3, '천살': 0.25, '재살': 0.2, '겁살': 0.2}

    def _shin(d):
        vals = []
        for key in ('y_shinsal', 'd_shinsal'):
            txt = str(d.get(key, ''))
            for name, p in SHIN_P.items():
                if name in txt:
                    vals.append(p)
                    break
        return sum(vals) / len(vals) if vals else 0.5

    def _waves(info, yong_text):
        ye = get_yongshin_elements(yong_text)
        good = {ye[k] for k in ("용신", "희신", "겸용") if k in ye}
        bad = {ye[k] for k in ("기신", "구신") if k in ye}
        has_y = bool(good or bad)
        by = int(info['birth_year'])
        wv = {}
        for d in info.get('dw', []):
            s0 = int(str(d['age_range']).split('~')[0])
            un = UN_P.get(d.get('un_sung'), 0.5)
            sh = _shin(d)
            for k in range(10):
                age = s0 + k
                if age < start_age or age > end_age:
                    continue
                first = k < 5      # 대운 앞 5년 = 천간, 뒤 5년 = 지지
                ss = SS_Q.get(d['ss_gan'] if first else d['ss_ji'], 0.6)
                if has_y:
                    el = EL.get(d['c_hanja'] if first else d['j_hanja'])
                    yo = 1.0 if el in good else (0.0 if el in bad else 0.5)
                    a = 0.5 * ss + 0.5 * yo
                else:
                    a = ss
                h = 0.45 * a + 0.30 * un + 0.25 * sh
                wv[by + age - 1] = max(-1.0, min(1.0, (h - 0.55) / 0.3))   # -1(바닥) ~ +1(꼭대기)
        return wv

    try:
        mw, fw = _waves(m_info, m_yong_text), _waves(f_info, f_yong_text)
    except Exception:
        return None, "대운 물결 비교 정보 없음"
    years = sorted(set(mw) & set(fw))
    if len(years) < 10:
        return None, "대운 물결 비교 정보 없음"

    def _pair(a, b):
        bonus = 0.5 * min(abs(a), abs(b)) if a * b < 0 else 0.0   # 한쪽이 높을 때 다른 쪽이 낮으면 받쳐 주는 가점
        return a + b + bonus

    avg = sum(_pair(mw[y], fw[y]) for y in years) / len(years)
    score = max(0.0, min(10.0, 6.8 + 3.0 * avg))

    def _lab(v):
        return "높음" if v > 0.25 else ("낮음" if v < -0.25 else "보통")

    both_high = sum(1 for y in years if _lab(mw[y]) == "높음" and _lab(fw[y]) == "높음")
    comp = sum(1 for y in years if {_lab(mw[y]), _lab(fw[y])} == {"높음", "낮음"})
    both_low = sum(1 for y in years if _lab(mw[y]) == "낮음" and _lab(fw[y]) == "낮음")

    blocks, prev_m, prev_f = [], None, None
    for i in range(0, len(years), 5):
        ys = years[i:i + 5]
        ma = sum(mw[y] for y in ys) / len(ys)
        fa = sum(fw[y] for y in ys) / len(ys)
        ml_lab, fl_lab = _lab(ma), _lab(fa)

        def _trend(cur, prev):
            if prev is None: return "시작"
            return "오름세" if cur - prev > 0.15 else ("내림세" if cur - prev < -0.15 else "비슷")
        mt, ft = _trend(ma, prev_m), _trend(fa, prev_f)
        prev_m, prev_f = ma, fa
        if ml_lab == "높음" and fl_lab == "높음": rel = "함께 높은 파도(동행)"
        elif ml_lab == "낮음" and fl_lab == "낮음": rel = "함께 낮은 파도(서로 의지가 필요)"
        elif {ml_lab, fl_lab} == {"높음", "낮음"}: rel = "높은 기운이 낮은 기운을 받쳐 주는 번갈아 보완"
        else: rel = "무난한 시기"
        blocks.append(f"{ys[0]}~{ys[-1]}년: 남명 {ml_lab}({mt}) / 여명 {fl_lab}({ft}) → {rel}")
    head = (f"(만 {start_age}~{end_age}세, 달력 연도 {years[0]}~{years[-1]}년 {len(years)}년 비교, "
            f"파도 높이=십성·용신+12운성+12신살) 함께 높은 해 {both_high}년 / 번갈아 보완하는 해 {comp}년 / 함께 낮은 해 {both_low}년 // ")
    return round(score, 1), head + " / ".join(blocks)

def _is_daewun_first_half(age, dw_start_age):
    """대운 진입 후 0~4년차(전반기,천간) / 5~9년차(후반기,지지) 판정"""
    year_in_dw = age - dw_start_age
    return 0 <= year_in_dw <= 4

def _is_sewun_first_half(target_dt):
    y = target_dt.year
    naive_dt = target_dt.replace(tzinfo=None) if target_dt.tzinfo else target_dt
    try:
        ipchun = _true_term_day(y, 2)   # 그해 실제 입춘 날짜
        ipchu = _true_term_day(y, 8)    # 그해 실제 입추 날짜
    except Exception:
        ipchun, ipchu = 4, 7
    return dt_mod.datetime(y, 2, ipchun) <= naive_dt < dt_mod.datetime(y, 8, ipchu)

def _is_wolun_first_half(target_dt):
    """그 날짜가 속한 월주의 절입일부터 15일 안이면 전반기(천간), 아니면 후반기(지지)"""
    naive_dt = target_dt.replace(tzinfo=None) if target_dt.tzinfo else target_dt
    _, p_now, _ = get_true_year_month_pillar(naive_dt.year, naive_dt.month, naive_dt.day, 12, 0)
    start = naive_dt.date()
    for _ in range(40):
        prev = start - dt_mod.timedelta(days=1)
        _, p_prev, _ = get_true_year_month_pillar(prev.year, prev.month, prev.day, 12, 0)
        if p_prev != p_now:
            break
        start = prev
    return (naive_dt.date() - start).days < 15

def _is_ilun_first_half(hour, minute):
    """조자시(00:30)~오시 끝(13:29)이면 전반기(천간), 미시(13:30)~야자시면 후반기(지지)"""
    total_min = hour * 60 + minute
    return 30 <= total_min < 810

def get_woonse_analysis_facts(ds, db, dw_g_cur, dw_j_cur, sewun_g, sewun_j, wolun_g, wolun_j, ilun_g, ilun_j,
                                age=None, dw_start_age=None, target_dt=None, hour=None, minute=None):
    """
    폭포수 체용 분석 (전/후반기 분리 반영판)
    - 각 레벨(대운/세운/월운/일운)을 천간(전반기)/지지(후반기)로 분리 계산
    - 지금이 어느 반기인지 판정하여, 그 반기의 체(體) 값을 다음 단계 실행분석에 연결
    """
    ilju_lower_group = get_group_ss(get_ss(ds, db))
 
    # 1. 대운 — 천간(전반)/지지(후반) 체 각각 계산
    dw_che_1 = get_group_ss(get_ss(ds, dw_g_cur))   # 전반기(천간)
    dw_che_2 = get_group_ss(get_ss(ds, dw_j_cur))   # 후반기(지지)
    dw_is_first = _is_daewun_first_half(age, dw_start_age) if (age is not None and dw_start_age is not None) else True
    dw_che_active = dw_che_1 if dw_is_first else dw_che_2
 
    # 2. 세운 — 천간(전반)/지지(후반) 체 각각 계산, 세운의 실행은 대운의 '활성 체'와 대조
    sewun_che_1 = get_group_ss(get_ss(ds, sewun_g))
    sewun_che_2 = get_group_ss(get_ss(ds, sewun_j))
    sewun_is_first = _is_sewun_first_half(target_dt) if target_dt else True
    sewun_che_active = sewun_che_1 if sewun_is_first else sewun_che_2
    s_yong = get_execution_yong(sewun_che_active, ilju_lower_group)
    sewun_kw = get_matrix_keyword(dw_che_active, s_yong)
 
    # 3. 월운 — 천간(전반)/지지(후반) 체 각각 계산, 월운의 실행은 세운의 '활성 체'와 대조
    wolun_che_1 = get_group_ss(get_ss(ds, wolun_g))
    wolun_che_2 = get_group_ss(get_ss(ds, wolun_j))
    wolun_is_first = _is_wolun_first_half(target_dt) if target_dt else True
    wolun_che_active = wolun_che_1 if wolun_is_first else wolun_che_2
    w_yong = get_execution_yong(wolun_che_active, ilju_lower_group)
    wolun_kw = get_matrix_keyword(sewun_che_active, w_yong)
 
    # 4. 일운 — 천간(전반)/지지(후반) 체 각각 계산, 일운의 실행은 월운의 '활성 체'와 대조
    ilun_che_1 = get_group_ss(get_ss(ds, ilun_g))
    ilun_che_2 = get_group_ss(get_ss(ds, ilun_j))
    ilun_is_first = _is_ilun_first_half(hour, minute) if (hour is not None and minute is not None) else True
    ilun_che_active = ilun_che_1 if ilun_is_first else ilun_che_2
    i_yong = get_execution_yong(ilun_che_active, ilju_lower_group)
    ilun_kw = get_matrix_keyword(wolun_che_active, i_yong)
    # (추가) 하루의 전반기(천간)·후반기(지지) 키워드를 둘 다 계산
    ilun_kw_1 = get_matrix_keyword(wolun_che_active, get_execution_yong(ilun_che_1, ilju_lower_group))
    ilun_kw_2 = get_matrix_keyword(wolun_che_active, get_execution_yong(ilun_che_2, ilju_lower_group))
 
    woonse_fact_str = f"""
- [대운 체(전반기/천간): {dw_che_1}] / [대운 체(후반기/지지): {dw_che_2}] / 현재 활성: {dw_che_active} ({'전반기' if dw_is_first else '후반기'})
- [세운 체(전반기/천간): {sewun_che_1}] / [세운 체(후반기/지지): {sewun_che_2}] / 현재 활성: {sewun_che_active} + 실행({s_yong}) ➔ 키워드: [{sewun_kw}]
- [월운 체(전반기/천간): {wolun_che_1}] / [월운 체(후반기/지지): {wolun_che_2}] / 현재 활성: {wolun_che_active} + 실행({w_yong}) ➔ 키워드: [{wolun_kw}]
- [일운 체(전반기/천간): {ilun_che_1}] / [일운 체(후반기/지지): {ilun_che_2}] / 현재 활성: {ilun_che_active} + 실행({i_yong}) ➔ 키워드: [{ilun_kw}]
- [일운 하루 흐름] 전반기(00:30~13:29, 천간) 키워드: [{ilun_kw_1}] / 후반기(13:30~다음날 00:29, 지지) 키워드: [{ilun_kw_2}]
"""
    return {
        "dw_che": dw_che_active, "dw_che_1": dw_che_1, "dw_che_2": dw_che_2,
        "sewun_che": sewun_che_active, "sewun_yong": s_yong, "sewun_kw": sewun_kw,
        "wolun_che": wolun_che_active, "wolun_yong": w_yong, "wolun_kw": wolun_kw,
        "ilun_che": ilun_che_active, "ilun_yong": i_yong, "ilun_kw": ilun_kw,
        "ilun_kw_first": ilun_kw_1, "ilun_kw_second": ilun_kw_2,
        "woonse_fact_str": woonse_fact_str.strip()
    }

# ---- 2-B. [1-4] 이번 주 일운 · 주간 달력 ----

def get_weekly_calendar_data(target_date, ds_hanja, yb=None, db=None):
    """지정된 날짜가 속한 한 주(일~토)의 일별 간지/십성/12운성 데이터 생성"""
    target_dt = dt_mod.datetime(target_date.year, target_date.month, target_date.day)
    start_sun = target_dt - dt_mod.timedelta(days=(target_dt.weekday() + 1) % 7)
    weekday_kr = ['일', '월', '화', '수', '목', '금', '토']
    result = []
    for i in range(7):
        curr = start_sun + dt_mod.timedelta(days=i)
        _, _, d_pillar = get_ganji_from_date(curr.year, curr.month, curr.day)
        d_gan, d_ji = d_pillar[0], d_pillar[1]
        result.append({
            "day_num": curr.day,
            "weekday_kr": weekday_kr[i],
            "gan": d_gan,
            "ji": d_ji,
            "ss_gan": get_ss(ds_hanja, d_gan),
            "ss_ji": get_ss(ds_hanja, d_ji),
            "unsung": get_unsung(ds_hanja, d_ji),
            "y_shinsal": get_12_shinsal(yb, d_ji) if yb else "-",
            "d_shinsal": get_12_shinsal(db, d_ji) if db else "-",
            "is_today": (curr.date() == target_dt.date())
        })
    return result

def get_weekly_daily_facts(ds, db, yb, year, month, day):
    target_dt = dt_mod.datetime(year, month, day)
    _, _, d_pillar = get_ganji_from_date(target_dt.year, target_dt.month, target_dt.day)
    i_gan, i_ji = d_pillar[0], d_pillar[1]
 
    day_wunseong = get_unsung(ds, i_ji)
    day_12shinsal = get_dual_12_shinsal(yb, db, i_ji)
 
    ilju_lower_group = get_group_ss(get_ss(ds, db))
    i_gan_group = get_group_ss(get_ss(ds, i_gan))
 
    m_che_first = i_gan_group
    am_yong = get_execution_yong(i_gan_group, ilju_lower_group)
    m_che_second = get_group_ss(get_ss(ds, i_ji))
    pm_yong = get_execution_yong(m_che_second, ilju_lower_group)
 
    weekly_ganji = []
    start_sun = target_dt - dt_mod.timedelta(days=(target_dt.weekday() + 1) % 7)
    for i in range(7):
        curr = start_sun + dt_mod.timedelta(days=i)
        _, _, dp = get_ganji_from_date(curr.year, curr.month, curr.day)
        weekly_ganji.append(f"{dp[0]}{dp[1]}")
 
    return {
        "m_che_first": m_che_first, "am_yong": am_yong,
        "m_che_second": m_che_second, "pm_yong": pm_yong,
        "day_wunseong": day_wunseong, "day_12shinsal": day_12shinsal,
        "weekly_ganji_list": ", ".join(weekly_ganji)
    }


# ---- 2-C. 신살 전/후반기 재해석 · 오행 결핍 보충 ----

SHINSAL_PHASE_REINTERPRET = {
    "나체도화": {
        "후반기": "노년기·기혼 상태에서는 성적 매력의 과시가 아니라, 심미안과 문화적 감수성으로 승화되어 발현되는 경향이 있음",
    },
    "고란살": {
        "후반기": "젊은 시절의 '자녀 복 약함'이라는 숙명적 해석보다는, 노년기에는 정신적 자산과 개인적 유산을 스스로 구축하는 자립성으로 재해석될 수 있음",
    },
}

def get_shinsal_phase_note(shinsal_name, is_first_half):
    """특정 신살이, 지금 활성화된 반기(전반기/후반기)에 따라 재해석 문구를 갖고 있으면 반환. 없으면 빈 문자열."""
    phase_key = "전반기" if is_first_half else "후반기"
    entry = SHINSAL_PHASE_REINTERPRET.get(shinsal_name, {})
    return entry.get(phase_key, "")

def get_dynamic_shinsal_fact_str(idx, gans, jjis, gender, is_daewun_first_half):
    """신살 목록을 계산하고, 반기별 재해석 문구가 있으면 함께 붙여서 텍스트로 반환 (연구용 4-1/4-2 전용)"""
    raw_list = get_general_shinsal_for_ai(idx, gans, jjis, gender)
    if not raw_list:
        return "특이 신살 없음"
    lines = []
    for item in raw_list:
        clean_name = re.sub(r'<[^>]+>', '', str(item))
        note = get_shinsal_phase_note(clean_name, is_daewun_first_half)
        if note:
            lines.append(f"- {clean_name}: (현재 대운 {'전반기' if is_daewun_first_half else '후반기'} 활성 → {note})")
        else:
            lines.append(f"- {clean_name}")
    return "\n".join(lines)

def _shinsal_base_names(idx, gans, jjis, gender):
    """신살 목록 → {이름: 원문} (괄호·설명 앞의 이름만 뽑아 중복 제거)"""
    names = {}
    for item in get_general_shinsal_for_ai(idx, gans, jjis, gender) or []:
        clean = re.sub(r'<[^>]+>', '', str(item)).strip()
        base = re.split(r'[\(\[:：]', clean)[0].strip()
        if base and base not in names:
            names[base] = clean
    return names

def get_couple_shinsal_compare_str(m_gans, m_jjis, f_gans, f_jjis, idx=1):
    """남명·여명의 신살 이름을 비교해 '공통 / 남명에만 / 여명에만'을 사실문으로 돌려줍니다."""
    try:
        m = _shinsal_base_names(idx, m_gans, m_jjis, "남성")
        f = _shinsal_base_names(idx, f_gans, f_jjis, "여성")
    except Exception:
        return "신살 비교 정보 없음"
    if not m and not f:
        return "비교할 신살 없음"
    common = [k for k in m if k in f]
    only_m = [k for k in m if k not in f]
    only_f = [k for k in f if k not in m]
    return (f"공통 신살: {', '.join(common) or '없음'} / 남명에만 있는 신살: {', '.join(only_m) or '없음'} / "
            f"여명에만 있는 신살: {', '.join(only_f) or '없음'}")

def get_couple_pillars_fact_str(m_gans, m_jjis, f_gans, f_jjis):
    """남명·여명의 네 기둥(년·월·일·시)을 위치 순서까지 고정한 사실문으로 돌려줍니다.
    목록 순서: 0=시, 1=일, 2=월, 3=년 (앱 전체 공통). 비어 있는 기둥은 '미상'으로 표시합니다."""
    def _one(g, j):
        def _p(i):
            try:
                a = str(g[i]).strip() if g[i] else ""
                b = str(j[i]).strip() if j[i] else ""
            except Exception:
                return "미상"
            return f"{a}{b}" if (a and b) else "미상"
        return f"년주 {_p(3)} / 월주 {_p(2)} / 일주 {_p(1)} / 시주 {_p(0)}"
    try:
        return f"남명 원국({_one(m_gans, m_jjis)}) / 여명 원국({_one(f_gans, f_jjis)})"
    except Exception:
        return "원국 정보 없음"

def get_couple_ji_rel_facts(m_jjis, f_jjis):
    """남명·여명 지지끼리의 관계(일지·년지·월지·시지) 사실문. 목록 순서: 0=시, 1=일, 2=월, 3=년 (앱 전체 공통)."""
    MEAN = {"충": "서로 부딪힘", "형": "서로 어긋나 틀어짐", "원진": "끌리면서도 서운함이 쌓이는 어긋남(애증)", "귀문": "마음이 예민해져 생각이 꼬이기 쉬움",
            "파": "서로 깨지듯 흔들림", "해": "서로 엇나감", "육합": "서로 당겨 묶임", "반합": "서로 당겨 힘을 모음",
            "방합": "같은 기운으로 이어짐", "방합(미완)": "같은 기운으로 이어짐", "암합": "속으로 은근히 끌림",
            "공합": "가운데 글자가 빠져 있어 힘이 약하게 이어짐", "공협": "가운데 글자가 빠져 있어 힘이 약하게 이어짐",
            "자형": "같은 글자라 스스로 부딪힘", "천라": "답답하게 얽힘", "지망": "답답하게 얽힘"}

    def _rel(a, b):
        a, b = _to_hanja_ji(a), _to_hanja_ji(b)
        if not a or not b or a not in JI or b not in JI:
            return "미상"
        rel = get_ji_rel_set(a, b)
        if rel == "-":
            return f"{a}–{b}: 특별한 합충 없이 무난함"
        tags = [t.strip() for t in rel.split(",")]
        return f"{a}–{b}: " + "·".join(tags) + "[" + " / ".join(MEAN.get(t, t) for t in tags) + "]"

    try:
        _ms = {_to_hanja_ji(x) for x in m_jjis if _to_hanja_ji(x) in JI}
        _fs = {_to_hanja_ji(x) for x in f_jjis if _to_hanja_ji(x) in JI}
        _done = []
        for _kind, _trios in (("삼합", _SAMHAP_TRIOS), ("방합", _BANGHAP_TRIOS)):
            for _t in _trios:
                if _t <= (_ms | _fs) and not _t <= _ms and not _t <= _fs:
                    _done.append(f"{''.join(sorted(_t, key=JI.index))} {_kind} 완성")
        _extra = (" / 두 분 지지를 합쳐 세 글자가 모두 모인 합: " + ", ".join(_done)) if _done else ""
        return (f"일지끼리(내면의 유대감) {_rel(m_jjis[1], f_jjis[1])} / 년지끼리(띠 겉궁합) {_rel(m_jjis[3], f_jjis[3])} / "
                f"월지끼리 {_rel(m_jjis[2], f_jjis[2])} / 시지끼리 {_rel(m_jjis[0], f_jjis[0])}" + _extra)
    except Exception:
        return "지지 관계 정보 없음"

def get_ohang_deficiency_supply_str(counts, level_phase_data, jjis=None):
    """
    원국에 결핍된 오행이, 대운/세운/월운/일운 각 단계의 '현재 활성화된 반기'에서 실제로 공급되고 있는지 정밀 판정.
    level_phase_data: [(레벨이름, 천간문자, 지지문자, 지금이_전반기인가_bool), ...]
    예: [("대운", dw_g_cur, dw_j_cur, _is_daewun_first_half(age, dw_start_age)), ...]
    """
    missing = [oh for oh, c in counts.items() if c == 0]
    if not missing:
        return "원국에 오행 결핍 없음 (모든 오행 보유)"
 
    lines = []
    for oh in missing:
        active_hits = []   # 지금 활성화된 반기에서 실제로 발동 중
        latent_hits = []   # 아직 비활성 반기에 잠재만 되어 있음
        for level_name, gan_char, ji_char, is_first_half in level_phase_data:
            active_char = gan_char if is_first_half else ji_char
            latent_char = ji_char if is_first_half else gan_char
            phase_label = "전반기(천간)" if is_first_half else "후반기(지지)"
            latent_phase_label = "후반기(지지)" if is_first_half else "전반기(천간)"
            if active_char and get_color(active_char) == oh:
                active_hits.append(f"{level_name} {phase_label}")
            if latent_char and get_color(latent_char) == oh:
                latent_hits.append(f"{level_name} {latent_phase_label}")
 
        if active_hits:
            lines.append(f"- 원국에 없는 {oh} 기운이 현재 {', '.join(dict.fromkeys(active_hits))}에서 실질적으로 활성화되어 발동 중임")
        elif latent_hits:
            lines.append(f"- 원국에 없는 {oh} 기운이 {', '.join(dict.fromkeys(latent_hits))}에 존재하나, 아직 활성화되지 않은 반기라 잠재된 상태이며 향후 그 반기가 도래하면 발동될 것")
        else:
            lines.append(f"- 원국에 없는 {oh} 기운이 현재 대운·세운·월운·일운 어디에도 없어 여전히 결핍 상태임")
        if jjis:
            _hid = []
            for _nm, _c in zip(["시지", "일지", "월지", "년지"], jjis):
                _h = _to_hanja(_c) if _c else ""
                for _g in JIJANGGAN.get(_h, []):
                    if _g != '-' and get_color(_g) == oh:
                        _hid.append(f"{_nm}({_h}) 속 {_g}")
            if _hid:
                lines[-1] += f" (참고: 겉으로 드러난 글자에는 없지만 지장간 속에 약하게 숨어 있음 — {', '.join(dict.fromkeys(_hid))}. '전혀 없다'고 쓰지 말고 '겉으로는 없고 속에만 숨어 있다'로 쓸 것)"
    return "\n".join(lines)


# ---- 2-D. 묘고(墓庫) 입고/개고 · 삼형 동적 발동 ----

def check_samhyung_facts(jjis, dw_j=None, sewun_j=None, wolun_j=None, ilun_j=None):
    jjis_h = [_to_hanja(j) for j in jjis if j not in ["?", "-", " "]]
    results = []
 
    in_set = {'寅', '巳', '申'}
    sul_set = {'丑', '戌', '未'}
 
    won_in_present = in_set.intersection(set(jjis_h))
    won_sul_present = sul_set.intersection(set(jjis_h))
 
    if len(won_in_present) == 3:
        results.append("🔥 [원국 인사신(寅巳申) 삼형살 완성] 세 글자가 서로 얽혀 긴장과 압박이 높고, 일·관계에서 갑작스러운 변동이나 부딪힘이 생기기 쉬운 구조(무은지형: 도와준 일이 서운함으로 돌아오기 쉬운 형). 사건·질병을 단정하지 말 것.")
    elif len(won_in_present) == 2:
        missing = list(in_set - won_in_present)[0]
        results.append(f"⚠️ [원국 인사신(寅巳申) 가형(假刑) 상태] 원국에 {','.join(won_in_present)} 보유 중. 운에서 '{missing}'이 들어올 때 삼형살이 완성되니 갑작스러운 변동과 부딪힘에 유의.")
 
    if len(won_sul_present) == 3:
        results.append("🔥 [원국 축술미(丑戌未) 삼형살 완성] 원국에 이미 갖춰진 바탕으로, 그해 운의 글자와는 별개로 평소 깔려 있음(재물·건강·인간관계의 재편 및 정교한 조정 에너지가 내재됨). 운의 글자가 丑·戌·未일 때만 다시 흔들림.")
    elif len(won_sul_present) == 2:
        missing = list(sul_set - won_sul_present)[0]
        results.append(f"⚠️ [원국 축술미(丑戌未) 가형(假刑) 상태] 원국에 {','.join(won_sul_present)} 보유 중. 운에서 '{missing}'이 들어올 때 삼형살이 완성되니 재물·건강 조정 주의 요망.")
 
    hangun_list = []
    if dw_j and dw_j not in ["?", "-", " "]: hangun_list.append(("대운", _to_hanja(dw_j)))
    if sewun_j and sewun_j not in ["?", "-", " "]: hangun_list.append(("세운", _to_hanja(sewun_j)))
    if wolun_j and wolun_j not in ["?", "-", " "]: hangun_list.append(("월운", _to_hanja(wolun_j)))
    if ilun_j and ilun_j not in ["?", "-", " "]:
        _il = str(ilun_j).strip()
        hangun_list.append(("일운", _to_hanja(_il[-1] if len(_il) > 1 else _il)))   # '己未'처럼 두 글자가 와도 지지만 사용
 
    for u_type, u_j in hangun_list:
        combined_set = set(jjis_h + [u_j])
        if len(won_in_present) == 2 and in_set.issubset(combined_set) and u_j in in_set:
            results.append(f"🚨 [{u_type}({u_j}) 인사신 삼형 완성] {u_type} 지지({u_j})가 기폭제가 되어 인사신 삼형살 발동!")
 
        if len(won_sul_present) == 2 and sul_set.issubset(combined_set) and u_j in sul_set:
            results.append(f"🚨 [{u_type}({u_j}) 축술미 삼형 완성] {u_type} 지지({u_j})가 기폭제가 되어 축술미 삼형살 발동!")

        if len(won_sul_present) == 3 and u_j in sul_set:
            results.append(f"🚨 [{u_type}({u_j}) 축술미 삼형 재발동] 원국에 삼형이 이미 갖춰진 상태에서 {u_type} 지지({u_j})가 같은 계열이라 삼형이 다시 크게 흔들림!")

    return " / ".join(results) if results else "(없음 — 글에 쓰지 말 것. 시간대 팩트에 적힌 것만 따름)"

_UN_CHUNG = {frozenset(p) for p in ["子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥"]}
_UN_HAP = {frozenset(p) for p in ["子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未"]}
_UN_HAE = {frozenset(p) for p in ["子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌"]}
_UN_PA = {frozenset(p) for p in ["子酉", "丑辰", "寅亥", "卯午", "巳申", "未戌"]}
_UN_SAMHAP = [("申子辰", "水"), ("亥卯未", "木"), ("寅午戌", "火"), ("巳酉丑", "金")]
_UN_BANGHAP = [("寅卯辰", "木"), ("巳午未", "火"), ("申酉戌", "金"), ("亥子丑", "水")]
_GAN_HAP = {frozenset(x) for x in ["甲己", "乙庚", "丙辛", "丁壬", "戊癸"]}
_GAN_CHUNG = {frozenset(x) for x in ["甲庚", "乙辛", "丙壬", "丁癸"]}

def get_unun_gan_relation_facts(gans, u_g, u_type="세운"):
    """운의 천간이 원국 천간(시간·일간·월간·년간)과 맺는 합, 일간과의 충. gans=[시간, 일간, 월간, 년간]."""
    u = _to_hanja(str(u_g).strip()[-1]) if u_g else ""
    if not u or u in ("?", "-", " "):
        return ""
    out = []
    # 책 기준 충거·쟁충·투충·충발: 원국 일간충(일간과 이웃한 월간·시간의 충)이 있는지 먼저 확인
    try:
        _hg = [(_to_hanja(g) if g else "") for g in gans]
        _dg = _hg[1]
        _pairs = []
        for _k in (0, 2):
            if _hg[_k] and frozenset((_dg, _hg[_k])) in _GAN_CHUNG:
                _pairs.append(_hg[_k])
        try:
            _ss_u = get_ss(_dg, u)
        except Exception:
            _ss_u = ""
        if _pairs:
            _letters = {_dg} | set(_pairs)
            if u == _dg:
                out.append(f"[쟁충·충발] {u_type} 천간({u})이 일간과 같은 글자로 와 원국 일간충이 다시 터짐: 본인이 앞장서다 스스로 어려움을 부르기 쉬운 때")
            elif u in _pairs:
                out.append(f"[투충·충발] {u_type} 천간({u})이 원국 일간충의 상대 글자와 같은 글자(일간 기준 {_ss_u})로 와 충이 다시 터짐: 남의 일이나 사람 때문에 어려움이 생기기 쉬운 때({_ss_u} 영역의 흉화)")
            else:
                _hap = any(frozenset((u, x)) in _GAN_HAP for x in _letters)
                _OHL = {'甲':'木','乙':'木','丙':'火','丁':'火','戊':'土','己':'土','庚':'金','辛':'金','壬':'水','癸':'水'}
                _GK = {('木','土'), ('土','水'), ('水','火'), ('火','金'), ('金','木')}
                _geuk = any((_OHL.get(u), _OHL.get(x)) in _GK for x in _letters)
                if _hap or _geuk:
                    out.append(f"[충거] {u_type} 천간({u})이 원국 일간충의 글자와 {'합' if _hap else '극'}으로 맞물려 충의 흉화가 잠시 멈춤: 일시적으로 숨통이 트이는 시기(같은 글자가 거듭 올 때 실제로 드러남)")
        elif frozenset((_dg, u)) in _GAN_CHUNG and _dg:
            _hot = "(목·화 일간은 더 조심)" if _dg in "甲乙丙丁" else ""
            out.append(f"[충발] 원국에는 일간충이 없는데 {u_type} 천간({u})이 일간을 충함: 마음이 어수선하고 {_ss_u} 영역(직장·재물·사람 문제 등)과 건강을 살펴야 할 때{_hot}")
    except Exception:
        pass
    for nm, g in zip(["시간", "일간", "월간", "년간"], gans):
        h = _to_hanja(g) if g else ""
        if not h or h in ("?", "-", " "):
            continue
        if h == u:
            out.append(f"{u_type} 천간({u})이 원국 {nm}({h})와 같은 글자로 겹침(복음)")
            continue
        pair = frozenset((u, h))
        if pair in _GAN_HAP: out.append(f"{u_type} 천간({u})이 원국 {nm}({h})와 합")
        if pair in _GAN_CHUNG:
            if nm == "일간": out.append(f"{u_type} 천간({u})이 일간({h})을 충")
            else: out.append(f"{u_type} 천간({u})이 원국 {nm}({h})를 충")
    return " / ".join(out)

def get_siksang_jae_fact(ds, gans, jjis):
    """식상생재(식신생재·상관생재) 팩트. gans=[시간,일간,월간,년간], jjis=[시지,일지,월지,년지]. 붙어 있는 글자끼리만 인정."""
    ds = _to_hanja(ds) if ds else ""
    g = [(_to_hanja(x) if x else "") for x in gans]
    j = [(_to_hanja(x) if x else "") for x in jjis]
    gn = ["시간", "일간", "월간", "년간"]
    jn = ["시지", "일지", "월지", "년지"]
    cells = {}
    for i in range(4):
        if i != 1 and g[i] and g[i] not in ("?", "-", " "):
            cells[("천", i)] = (gn[i], g[i])
        if j[i] and j[i] not in ("?", "-", " "):
            cells[("지", i)] = (jn[i], j[i])
    def grp(c):
        try:
            return _SS_GROUP.get(get_ss(ds, c))
        except Exception:
            return None
    links = []
    keys = list(cells.keys())
    for a in range(len(keys)):
        for b in range(a + 1, len(keys)):
            (ka, kb) = (keys[a], keys[b])
            adjacent = (ka[0] == kb[0] and abs(ka[1] - kb[1]) == 1) or (ka[0] != kb[0] and ka[1] == kb[1])
            if not adjacent:
                continue
            (na, ca), (nb, cb) = cells[ka], cells[kb]
            ga, gb = grp(ca), grp(cb)
            if ga == "식상" and gb == "재성":
                links.append(f"{na}({ca}, {get_ss(ds, ca)})이 {nb}({cb}, {get_ss(ds, cb)})을 낳음")
            elif ga == "재성" and gb == "식상":
                links.append(f"{nb}({cb}, {get_ss(ds, cb)})이 {na}({ca}, {get_ss(ds, ca)})을 낳음")
    if links:
        return "식상생재 있음(활동·재능·표현이 재물로 이어지는 길): " + " / ".join(links)
    return "식상생재 없음(붙어 있는 식상과 재성의 연결이 없음 — 글에 쓰지 말 것)"

def get_gan_rel_facts(gans):
    """천간 합·충·극 팩트(격합·제어 설명 포함). gans=[시간, 일간, 월간, 년간]."""
    _OH = {'甲':'木','乙':'木','丙':'火','丁':'火','戊':'土','己':'土','庚':'金','辛':'金','壬':'水','癸':'水'}
    _GK = {('木','土'), ('土','水'), ('水','火'), ('火','金'), ('金','木')}
    _HP = [{'甲','己'}, {'乙','庚'}, {'丙','辛'}, {'丁','壬'}, {'戊','癸'}]
    _CH = [{'甲','庚'}, {'乙','辛'}, {'丙','壬'}, {'丁','癸'}]
    def _geuk(a, b):
        return (_OH[a], _OH[b]) in _GK
    gans = [_to_hanja(g) if g else "" for g in gans]
    names = ["시간", "일간", "월간", "년간"]
    out = []
    for i in range(4):
        for j in range(i + 1, 4):
            a, b = gans[i], gans[j]
            if a not in _OH or b not in _OH:
                continue
            s = {a, b}
            nm = f"{names[i]}({a})-{names[j]}({b})"
            if j - i == 1:
                if s in _HP:
                    out.append(f"{nm} 붙어 있는 합")
                elif s in _CH:
                    out.append(f"{nm} 붙어 있는 충(천간끼리 정면으로 맞부딪침)")
                elif _geuk(a, b):
                    out.append(f"{nm} 붙어 있는 극: {names[i]}({a})이 {names[j]}({b})를 누름")
                elif _geuk(b, a):
                    out.append(f"{nm} 붙어 있는 극: {names[j]}({b})이 {names[i]}({a})를 누름")
            elif s in _HP:
                blk = [gans[k] for k in range(i + 1, j)
                       if gans[k] in _OH and any(_geuk(gans[k], m) for m in (a, b))]
                if blk:
                    out.append(f"{nm} 떨어진 격합이나, 사이의 {'·'.join(blk)}이 합하는 글자를 극하여 제어되어 합하지 못함")
                else:
                    out.append(f"{nm} 떨어진 격합(영향력이 약한 합. 합화·성합은 불가)")
    return " / ".join(out) if out else "겉으로 드러난 글자끼리 특이한 합·충·극 없음(이 경우 이 이야기는 글에 쓰지 않고 넘어감)"

def get_gan_wonguk_facts(gans):
    """원국 천간끼리의 합·충 팩트. gans=[시간, 일간, 월간, 년간]."""
    names = ["시간", "일간", "월간", "년간"]
    out = []
    for i in range(3):
        j = i + 1
        a = _to_hanja(gans[i]) if gans[i] else ""
        b = _to_hanja(gans[j]) if gans[j] else ""
        if not a or not b or a in ("?", "-", " ") or b in ("?", "-", " "):
            continue
        pair = frozenset((a, b))
        if pair in _GAN_HAP: out.append(f"{names[i]}({a})와 {names[j]}({b})가 붙어서 합")
        if pair in _GAN_CHUNG: out.append(f"{names[i]}({a})와 {names[j]}({b})가 붙어서 충")
    return " / ".join(out) if out else "원국 천간에 붙어 있는 합·충 없음(떨어진 격합·격충은 제외)"

# ── 왕신발·쇠자발 (책 74~75쪽): 일지충에서 세력이 센 쪽/약한 쪽에 따라 길흉이 달라지는 구조 ──
_WS_GAP = 2   # 세력 점수 차이가 이 값 이상일 때만 '왕쇠가 확연하다'고 보고 판정 (애매하면 풀이에 쓰지 않음)
_WS_JI_OH = {'子': '水', '丑': '土', '寅': '木', '卯': '木', '辰': '土', '巳': '火',
             '午': '火', '未': '土', '申': '金', '酉': '金', '戌': '土', '亥': '水'}
_WS_CHUNG = {frozenset(p) for p in ("子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥")}

def _wangsoe_score(L, nat, u, with_un):
    """지지 L의 세력 점수: 같은 오행 지지 수 + 월령(월지가 같은 오행) + 국세(삼합·방합) + 운의 글자(같은 오행일 때)"""
    oh = _WS_JI_OH.get(L)
    if not oh:
        return 0
    valid = [j for j in nat if j in _WS_JI_OH]
    s = sum(1 for j in valid if _WS_JI_OH[j] == oh)
    if with_un:
        s += 1
    if len(nat) > 2 and nat[2] in _WS_JI_OH and _WS_JI_OH[nat[2]] == oh:
        s += 1
    pool = set(valid) | {u}
    best = 0
    for trio, _ in list(_UN_SAMHAP) + list(_UN_BANGHAP):
        if L not in trio:
            continue
        have = pool & set(trio)
        if len(have) == 3:
            best = max(best, 2)
        elif trio[1] in have and len(have) == 2:   # 왕지가 들어 있는 두 글자(반합·방합 미완)만 인정
            best = max(best, 1)
    return s + best

def get_wangsoe_note(jjis, u_j, u_type="운"):
    """운의 글자가 일지충에 겹칠 때 일지가 쇠자발(약해서 흔들림)인지 왕신발(강해서 힘을 얻음)인지 사실문 한 줄로 돌려준다.
    jjis=[시지, 일지, 월지, 년지]. 왕쇠 차이가 작으면 빈 문자열."""
    try:
        nat = [_to_hanja(j) for j in jjis]
        if len(nat) < 4:
            return ""
        u = _to_hanja(str(u_j).strip()[-1])
        d = nat[1]
        if d not in _WS_JI_OH or u not in _WS_JI_OH:
            return ""
        outs = []
        matched = False
        for nm, x in (("월지", nat[2]), ("시지", nat[0])):
            if x in _WS_JI_OH and frozenset((d, x)) in _WS_CHUNG and u in (d, x):
                matched = True
                sd = _wangsoe_score(d, nat, u, u == d)
                sx = _wangsoe_score(x, nat, u, u == x)
                outs.append((nm, x, sd, sx, "원국 일지충에 같은 글자가 다시 들어옴"))
        if not matched and frozenset((d, u)) in _WS_CHUNG:
            sd = _wangsoe_score(d, nat, u, False)
            sx = _wangsoe_score(u, nat, u, True)
            outs.append((u_type, u, sd, sx, "운이 일지를 새로 충함"))
        notes = []
        for nm, x, sd, sx, why in outs:
            if sd - sx >= _WS_GAP:
                notes.append(f"{u_type}({u})이 일지({d})와 충을 이루는 때 — 일지의 세력이 상대({nm} {x})보다 확연히 강해 충을 받아도 오히려 힘이 드러나는 구조(왕신발, {why}). 좋다고 단정하지 말 것")
            elif sx - sd >= _WS_GAP:
                notes.append(f"{u_type}({u})이 일지({d})와 충을 이루는 때 — 일지의 세력이 상대({nm} {x})보다 확연히 약해 뽑혀 나가듯 흔들리기 쉬운 구조(쇠자발, {why}). 나쁘다고 단정하지 말 것")
        return " / ".join(notes)
    except Exception:
        return ""

def get_unun_relation_facts(jjis, u_j, u_type="일운", gans=None, u_g=None, yong=None):
    """운(대운/세운/월운/일운)의 지지가 원국 지지(시·일·월·년)와 맺는 충·합·해·파·복음을 팩트 문장으로 만듭니다."""
    names = ["시지", "일지", "월지", "년지"]
    u = _to_hanja(str(u_j).strip()[-1])
    nat = [_to_hanja(j) for j in jjis]
    out = []
    for nm, j in zip(names, nat):
        if j in ["?", "-", " "]:
            continue
        pair = frozenset((u, j))
        _ref = "" if nm == "일지" else "[참고: 일지와 맺은 관계 아님]"
        if u == j:
            if u in "辰午酉亥":
                out.append(f"{u_type}({u})이 원국 {nm}({j})와 같은 글자로 겹침(복음, 자형에도 해당)")
            else:
                out.append(f"{u_type}({u})이 원국 {nm}({j})와 같은 글자로 겹침(복음)")
            continue
        if pair in _UN_CHUNG: out.append(f"{u_type}({u})이 원국 {nm}({j})와 충{_ref}")
        if pair in _UN_HAP: out.append(f"{u_type}({u})이 원국 {nm}({j})와 육합{_ref}")
        if pair in _UN_HAE: out.append(f"{u_type}({u})이 원국 {nm}({j})와 해{_ref}")
        if pair in _UN_PA and not (nm == "일지" and pair in _UN_HAP): out.append(f"{u_type}({u})이 원국 {nm}({j})와 파{_ref}")
        if pair == frozenset("子卯"): out.append(f"{u_type}({u})이 원국 {nm}({j})와 자묘형{_ref}")
        if pair in {frozenset(p) for p in ("寅巳", "巳申", "丑戌", "戌未")}: out.append(f"{u_type}({u})이 원국 {nm}({j})와 형{_ref}")
    # 행운 육합 흐름(합충형해파 책 55~60쪽): 일지와 육합이 되거나, 원국 일지육합의 두 글자 중 하나가 운에 올 때(동착)
    try:
        _il = nat[1]
        _flow_done = False
        for _x in (nat[0], nat[2]):                                         # 일지육합: 일지와 시지 또는 월지
            _pr = frozenset((_il, _x))
            if _x not in ("?", "-", " ") and _il not in ("?", "-", " ") and _pr in _UN_HAP and u in _pr and _pr in _YUKHAP_TRAIT:
                out.append(f"[행운 흐름] {u_type}({u})이 원국 일지 육합({_il}·{_x})과 같은 글자로 와 합의 움직임이 다시 일어남: {_YUKHAP_TRAIT[_pr][1]}(고객 글에는 '육합'이라는 말을 쓰지 말고 흐름만 한 문장)")
                _flow_done = True
        _pr2 = frozenset((u, _il))
        if not _flow_done and _il not in ("?", "-", " ") and u != _il and _pr2 in _UN_HAP and _pr2 in _YUKHAP_TRAIT:
            out.append(f"[행운 흐름] {u_type}({u})이 일지({_il})와 육합을 이룸: {_YUKHAP_TRAIT[_pr2][1]}(고객 글에는 '육합'이라는 말을 쓰지 말고 흐름만 한 문장)")
    except Exception:
        pass
    # 책 기준 지지 충거·충발: 원국 일지충(일지와 이웃한 월지·시지의 충)이 있을 때 운의 글자로 판정 (행운 지지충은 일지만)
    try:
        _dd = nat[1]
        _ptn = [x for x in (nat[0], nat[2]) if x not in ("?", "-", " ") and _dd not in ("?", "-", " ") and frozenset((_dd, x)) in _UN_CHUNG]
        _HY = {frozenset(p) for p in ("子卯", "寅巳", "巳申", "寅申", "丑戌", "戌未", "丑未")}
        if _ptn:
            _lt = {_dd} | set(_ptn)
            _tr = _CHUNG_TRAIT.get(frozenset((_dd, _ptn[0])))
            if u in _lt:
                out.append(f"[충발] {u_type}({u})이 원국 일지충({_dd}·{_ptn[0]})과 같은 글자로 와 충이 다시 터짐" + (f": {_tr[1]}" if _tr else "") + "(고객 글에는 '충'이라는 말 없이 흐름만 한 문장)")
            else:
                _ck = [x for x in _lt if frozenset((u, x)) in _UN_HAP or frozenset((u, x)) in _UN_HAE or frozenset((u, x)) in _UN_PA]
                _hy = [x for x in _lt if frozenset((u, x)) in _HY]
                if _ck:
                    out.append(f"[충거] {u_type}({u})이 원국 일지충의 글자({'·'.join(_ck)})와 합·해·파로 맞물려 충의 흉화가 잠시 멈춤: 일시적으로 숨통이 트이는 시기(같은 글자가 거듭 올 때 실제로 드러남)")
                elif _hy:
                    out.append(f"[충발] {u_type}({u})이 원국 일지충의 글자({'·'.join(_hy)})와 형으로 부딪혀 충이 강해짐" + (f": {_tr[1]}" if _tr else "") + "(고객 글에는 '충'·'형'이라는 말 없이 흐름만 한 문장)")
        elif nat[1] not in ("?", "-", " ") and frozenset((u, nat[1])) in _UN_CHUNG:
            _tr = _CHUNG_TRAIT.get(frozenset((u, nat[1])))
            out.append(f"[충발] 원국에는 일지충이 없는데 {u_type}({u})이 일지({nat[1]})를 충해 일지충이 만들어짐" + (f": {_tr[1]}" if _tr else "") + "(고객 글에는 '충'이라는 말 없이 흐름만 한 문장)")
    except Exception:
        pass
    # 책 기준 형거·형발·일지 자묘형·일지 자형 행운 (합충형해파 책 94~107쪽)
    try:
        _NO = ("?", "-", " ")
        _have_all = [x for x in nat if x not in _NO]
        for _nm, _T in _HYUNG_SETS.items():
            _hv = set(_have_all) & _T
            if len(_hv) < 2:
                continue
            _flow = "고집과 마찰, 구설이 커지기 쉬운 때. 전문 영역이나 시험·승진에서는 기회가 되기도 함"
            if u in _T:
                out.append(f"[형발] {u_type}({u})이 원국 형({'·'.join(sorted(_hv))})과 같은 계열의 글자로 와 형이 강해짐: {_flow}(고객 글에는 '형'이라는 말 없이 흐름만 한 문장. {_HYUNG_GUIDE})")
            else:
                _chn = [x for x in _hv if frozenset((u, x)) in _UN_CHUNG]
                _ck = [x for x in _hv if frozenset((u, x)) in _UN_HAP or frozenset((u, x)) in _UN_HAE or frozenset((u, x)) in _UN_PA]
                if _chn:
                    out.append(f"[형발] {u_type}({u})이 원국 형의 글자({'·'.join(_chn)})를 충해 형이 가중됨: {_flow}(고객 글에는 '충'·'형'이라는 말 없이 흐름만 한 문장. {_HYUNG_GUIDE})")
                elif _ck:
                    out.append(f"[형거] {u_type}({u})이 원국 형의 글자({'·'.join(_ck)})와 합·해·파로 맞물려 형의 기능이 잠시 멈춤: 부담이 잠시 풀려 숨통이 트이는 때. 잠깐이라 단정하지 말 것({_HYUNG_GUIDE})")
        _dj = nat[1]
        if _dj not in _NO:
            if frozenset((u, _dj)) == frozenset(('子', '卯')):
                out.append(f"[형발] {u_type}({u})이 일지({_dj})와 자묘형을 이룸: 말투·예의·감정 때문에 서운함이 쌓이고 건강과 이성 문제를 살피기 쉬운 때(고객 글에는 '형'이라는 말 없이 흐름만 한 문장. {_HYUNG_GUIDE})")
            if u == _dj and u in _JAHYUNG_TRAIT:
                _sf = []
                for _x in (nat[0], nat[2]):
                    if _x in _NO or _x == _dj:
                        continue
                    _pp = frozenset((_dj, _x))
                    if _pp in _UN_CHUNG or _pp in _UN_HAE or _pp in _UN_PA or _pp in _HYUNG_PAIRS:
                        _sf.append(_x)
                _extra = f" 일지가 이웃한 {'·'.join(_sf)}와 충·형·해·파로 얽혀 있어 더 강해질 수 있음." if _sf else ""
                out.append(f"[자형 행운] {u_type}({u})이 일지와 같은 글자로 와 일지가 자형에 걸림: 믿던 사람이나 지인 때문에 손해를 보기 쉬운 때라 확인과 점검이 필요함.{_extra}(고객 글에는 '자형'이라는 말 없이 흐름만 한 문장. {_HYUNG_GUIDE})")
    except Exception:
        pass
    # 책 기준 해 행운(합충형해파 책 109~114쪽): 일지 기준만, 이웃한 일지 해만 인정
    try:
        _NO = ("?", "-", " ")
        _d = nat[1]
        _ds_g = None
        if gans and len(gans) > 1:
            _ds_g = gans[1]
        if _d not in _NO:
            _adj = [x for x in (nat[0], nat[2]) if x not in _NO and frozenset((_d, x)) in _HAE_PAIRS]
            _hp = [x for x in _HAE_PAIRS if _d in x]
            _hx = list(_hp[0] - {_d})[0] if _hp else None      # 일지와 해를 이루는 글자
            _HYK = {frozenset(p) for p in ("子卯", "寅巳", "巳申", "寅申", "丑戌", "戌未", "丑未")}
            if u == _hx:
                _tg = _YH_PARTNER.get(_d)
                _sp = _ss_plain(_ds_g, _tg)
                _how = "원국 일지 해가 드러남" if _adj else "일지와 해가 새로 만들어짐"
                out.append(f"[해발] {u_type}({u})이 일지({_d})와 해를 이룸({_how}): {_d}과 합할 {_tg}" + (f"의 {_sp}" if _sp else "") + " 인연이 어긋나기 쉬움 — 일이 늦어지고 막판에 포기하고 싶어지거나 가까운 사람과 서운함·다툼이 생기기 쉬운 때(고객 글에는 '해'라는 말 없이 흐름만 한 문장, 단정 금지)")
            elif _adj:
                if frozenset((u, _d)) in _UN_HAP:
                    out.append(f"[해거·합운] {u_type}({u})이 일지({_d})와 육합이 되어 일지 해의 기능이 잠시 멈추고 합의 길한 기운이 나옴: 막혔던 인연과 일이 풀려 시험·승진·직업에 좋은 소식이 오기 쉬운 때(고객 글에는 '해'·'합'이라는 말 없이 흐름만 한 문장. 잠깐이라 단정하지 말 것)")
                elif frozenset((u, _d)) in _UN_CHUNG or frozenset((u, _d)) in _HYK or frozenset((u, _d)) in _UN_PA:
                    _kind = "충" if frozenset((u, _d)) in _UN_CHUNG else ("형" if frozenset((u, _d)) in _HYK else "파")
                    out.append(f"[해거·{_kind}운] {u_type}({u})이 일지({_d})와 {_kind}의 관계라 일지 해의 기능은 잠시 멈추지만 그 운 본래의 변동과 흉화를 받음: 해의 어긋남보다 갑작스런 변화에 대비하는 때(고객 글에는 '해'·'{_kind}'(이)라는 말 없이 흐름만 한 문장)")
    except Exception:
        pass
    # 책 기준 파 행운(합충형해파 책 123~126쪽): 일지 기준만, 이웃한 일지 파만 원국파로 인정
    try:
        _NO = ("?", "-", " ")
        _d = nat[1]
        _ds_g = gans[1] if (gans and len(gans) > 1) else None
        if _d not in _NO:
            _PHYK = {frozenset(p) for p in ("子卯", "寅巳", "巳申", "寅申", "丑戌", "戌未", "丑未")}
            _padj = [x for x in (nat[0], nat[2]) if x not in _NO and frozenset((_d, x)) in _PA_PAIRS]
            _pp = [x for x in _PA_PAIRS if _d in x]
            _px = list(_pp[0] - {_d})[0] if _pp else None      # 일지와 파를 이루는 글자
            _hap = u != _d and frozenset((u, _d)) in _UN_HAP
            if _padj:
                _pr = frozenset((_d, _padj[0]))
                _wj = _ss_list_plain(_ds_g, _PA_WANG[_pr])
                _hy = _ss_list_plain(_ds_g, _PA_HYEP[_pr])
                if _hap:
                    out.append(f"[파거·합운] {u_type}({u})이 일지({_d})와 육합이 되어 일지 파의 기능이 잠시 멈춤: 끊기던 흐름이 잠시 이어지는 때(합운이 지나면 다시 살아나니 단정하지 말 것. 고객 글에는 '파'·'합'이라는 말 없이 흐름만 한 문장)")
                elif u in (_d, _padj[0]) and u != _d:
                    out.append(f"[파발] {u_type}({u})이 원국 일지 파({_d}·{_padj[0]})와 같은 글자로 와 파가 강하게 드러남: 하던 일이나 관계가 끊기고 바뀌기 쉬운 때" + (f". 어긋나는 영역: {_wj}" if _wj else "") + (f". 사이에 끼인 글자도 흔들림: {_hy}" if _hy else "") + f"(고객 글에는 '파'라는 말과 글자 이름 없이 흐름만 한두 문장. {_PA_COMMON})")
                elif frozenset((u, _d)) in _UN_CHUNG or frozenset((u, _d)) in _PHYK:
                    _kd = "충" if frozenset((u, _d)) in _UN_CHUNG else "형"
                    out.append(f"[파·{_kd}운] {u_type}({u})이 일지({_d})와 {_kd}의 관계라 일지 파의 변화에 더해 {_kd} 본래의 흉화까지 겹침" + (f". 어긋나는 영역: {_wj}" if _wj else "") + f": 끊기고 바뀌는 일에 갑작스런 변동이 겹치는 때(고객 글에는 '파'·'{_kd}'(이)라는 말 없이 흐름만 한 문장)")
                elif frozenset((u, _d)) in _UN_HAE:
                    out.append(f"[파거·해운] {u_type}({u})이 일지({_d})와 해를 이뤄 일지 파의 기능은 멈추고 해의 상대 글자와의 인연이 흔들림(앞의 [해발] 문장을 따름. 고객 글에는 '파'·'해'라는 말 없이 흐름만 한 문장)")
            elif _px is not None and u == _px:
                if _hap:
                    out.append(f"[파거·합운] {u_type}({u})이 일지({_d})와 파와 육합을 함께 이루지만 합이 앞서 파는 멈춤: 인연과 일이 이어지는 때(협파는 논하지 않음. 고객 글에는 '파'·'합'이라는 말 없이 흐름만 한 문장)")
                else:
                    _hp = [x for x in _PA_HYEP[frozenset((_d, u))] if x in nat]
                    if _hp:
                        _ht = _ss_list_plain(_ds_g, _hp)
                        out.append(f"[행운파] {u_type}({u})이 일지({_d})와 파를 새로 이룸: 원국에 사이에 끼인 글자({'·'.join(_hp)})가 있어 그 기운" + (f"({_ht})" if _ht else "") + " 일이 끊기고 바뀌기 쉬운 때(고객 글에는 '파'라는 말과 글자 이름 없이 흐름만 한 문장. " + _PA_COMMON + ")")
    except Exception:
        pass
    # 책 기준 생왕개지(합충형해파 책 77~83쪽): 일지가 생지·왕지일 때 충으로 일지 속 숨은 글자(생지=중기, 왕지=본기)가 터짐
    try:
        _NO = ("?", "-", " ")
        _dd = nat[1]
        if _dd in ("寅", "申", "巳", "亥", "子", "午", "卯", "酉") and gans and len(gans) > 3 and gans[1]:
            _dsg = _to_hanja(gans[1])
            _ptn = [x for x in (nat[0], nat[2]) if x not in _NO and frozenset((_dd, x)) in _UN_CHUNG]
            _hit = (u in _ptn) if _ptn else (frozenset((u, _dd)) in _UN_CHUNG)
            if _hit:
                _jj = JIJANGGAN.get(_dd, [])
                _ch = _jj[1] if _dd in ("寅", "申", "巳", "亥") else _jj[2]
                _part = "중기" if _dd in ("寅", "申", "巳", "亥") else "본기"
                _OHG = {'甲': 'a', '乙': 'a', '丙': 'b', '丁': 'b', '戊': 'c', '己': 'c', '庚': 'd', '辛': 'd', '壬': 'e', '癸': 'e'}
                _vis = [(n, _to_hanja(g)) for n, g in zip(("시간", "월간", "년간"), (gans[0], gans[2], gans[3])) if g and _to_hanja(g) in _OHG]
                _same = [(n, g) for n, g in _vis if _OHG[g] == _OHG[_ch]]
                _happ = [(n, g) for n, g in _vis + [("일간(본인)", _dsg)] if frozenset((_ch, g)) in _GAN_HAP]
                _a = _ss_plain(_dsg, _ch)
                _pre = "[암시] 대운이라 아직은 흐름만 암시하고 세운·월운에서 같은 글자가 겹칠 때 실제로 나타남. " if u_type == "대운" else ""
                _sub = []
                if _same:
                    _sub.append(f"[생왕개지·길복] 일지({_dd}) 속 {_part} {_ch}({_a})가 터지는데 천간에 같은 기운({'·'.join(n + g for n, g in _same)})이 드러나 있어 그 힘을 얻음: 좋은 소식이나 발전이 오기 쉬운 때")
                for n, g in _happ:
                    _b = _ss_plain(_dsg, g)
                    _tgt = "본인 마음이 묶여 마음과 선택이 흔들리기 쉬움" if n.startswith("일간") else f"{_b} 관련 일이 흔들리거나 어긋나기 쉬움"
                    _sub.append(f"[생왕개지·흉화] 일지({_dd}) 속 {_part} {_ch}({_a})가 터지며 천간 {n} {g}와 묶임: {_tgt}")
                if not _same and not _happ:
                    _sub.append(f"[생왕개지·흉화] 일지({_dd}) 속 {_part} {_ch}({_a})가 터지는데 천간에 받쳐 주는 같은 기운도 묶이는 기운도 없음: {_a} 관련 일이 흔들리기 쉬운 때")
                _tail = "(길복과 흉화가 함께 있으면 한쪽으로 단정하지 말 것. 고객 글에는 '충'·'합'·'개지'·'중기'·'본기'·'십성' 같은 말과 한자 없이 흐름만 한두 문장)" if len(_sub) > 1 else "(고객 글에는 '충'·'합'·'개지'·'중기'·'본기'·'십성' 같은 말과 한자 없이 흐름만 한 문장. 단정 금지)"
                out.append(f"{u_type}({u}) 기준 " + _pre + " / ".join(_sub) + _tail)
    except Exception:
        pass
    _ws = get_wangsoe_note(jjis, u, u_type)
    if _ws:
        out.append(_ws)
    nat_set = {j for j in nat if j not in ["?", "-", " "]}
    ilji = nat[1] if len(nat) > 1 else ""
    for trio, oh in _UN_SAMHAP:
        if u not in trio:
            continue
        others = set(trio) - {u}
        have = others & nat_set
        # 책 기준: 운에서 삼합·반합이 성립하려면 일지가 그 안에 들어가야 함
        if ilji not in trio or ilji == "?":
            continue
        if len(have) == 2:
            out.append(f"{u_type}({u})이 원국과 {trio} {oh}국 삼합 완성(일지 포함)")
        elif len(have) == 1 and list(have)[0] == ilji and (u == trio[1] or ilji == trio[1]):
            out.append(f"{u_type}({u})이 원국 일지({ilji})와 {oh}국 반합")
    for trio, oh in _UN_BANGHAP:
        if u in trio and (set(trio) - {u}) <= nat_set:
            out.append(f"{u_type}({u})이 원국과 {trio} {oh}국 방합 완성")
    # 책 기준 운의 삼합(생·왕·고)·국 전도: 새 문장은 천간 정보가 있는 본 풀이 호출에서만 덧붙임(월운·일운 점수 계산용 문장은 그대로 둠)
    try:
        if gans and len(gans) > 1 and ilji not in ("?", "-", " ", ""):
            _dsg2 = gans[1]

            def _hg(el_k):
                _h = _gukse_hee(el_k, yong)
                if not _h:
                    return ""
                return (" [희기·도움] 이 기운은 나에게 도움이 되는 기운이라 좋은 흐름이 더 힘을 얻음(고객 글에는 '용신'이라는 말 없이 '나에게 도움이 되는 기운'으로 풀 것)." if "도움" in _h
                        else " [희기·부담] 이 기운은 나에게 부담이 되는 기운이라 좋은 흐름이어도 부담이 따르고 흉한 흐름이면 더 조심(고객 글에는 '용신'이라는 말 없이 '부담이 되는 기운'으로 풀 것).")
            for trio, oh in _UN_SAMHAP:
                if u not in trio or ilji not in trio:
                    continue
                pres = [x for x in trio if x in nat_set]
                if len(pres) < 2:
                    continue
                _role = trio.index(u)                      # 0=생지 1=왕지 2=고지
                _area = _ss_plain(_dsg2, trio[1])
                _ar = f"{_area}" if _area else "그 기운"
                _end = "(고객 글에는 '삼합'·'반합'·'생지'·'왕지'·'고지'라는 말과 한자 없이 흐름만 한두 문장. 결과를 단정하지 말 것)"
                _pset = set(pres)
                _w = ""
                if len(pres) == 3:
                    if _role == 0:
                        _w = f"[국운·흉] {u_type}({u})이 원국에서 이미 모인 {oh}국의 첫 글자로 와 모인 기운의 흐름이 중도에 멈추기 쉬움: {_ar} 일이 중간에 끊기거나 지연되기 쉬운 때"
                    else:
                        _w = f"[국운·길] {u_type}({u})이 원국에서 이미 모인 {oh}국의 글자로 와 모인 기운이 힘을 더 얻음: {_ar} 일이 힘 있게 이어지는 때"
                elif _pset == {trio[0], trio[1]}:
                    if _role == 2:
                        _w = f"[국운·성립] {u_type}({u})이 와서 원국의 반합이 완성된 {oh}국으로 모임: {_ar} 기운이 크게 모여 길한 때"
                    elif _role == 0:
                        _w = f"[국운·흉] {u_type}({u})이 원국의 반합 첫 글자와 겹쳐 흐름이 중도에 멈추기 쉬움: {_ar} 일이 중간에 끊기거나 지연되기 쉬운 때"
                    else:
                        _w = f"[국운·길] {u_type}({u})이 원국의 반합 가운데 글자와 겹쳐 {oh} 기운이 힘을 얻음: {_ar} 일이 힘 있게 이어지는 때"
                elif _pset == {trio[1], trio[2]}:
                    if _role == 0:
                        _w = f"[국운·발흥] {u_type}({u})이 와서 {oh}국이 완성되며 가운데 기운이 다시 일어남: {_ar} 일이 새로 일어나고 크게 발전하는 때"
                    else:
                        _w = f"[국운·길] {u_type}({u})이 원국의 반합과 같은 {oh} 기운의 글자로 와 힘을 얻음: {_ar} 일이 힘 있게 이어지는 때"
                elif _pset == {trio[0], trio[2]} and _role == 1:
                    _w = f"[국운·성립] {u_type}({u})이 가운데 글자로 와서 원국의 양 끝 글자와 {oh}국으로 모임: {_ar} 기운이 크게 모여 길한 때"
                if _w:
                    out.append(_w + _hg(_EL_K[oh]) + _end)
            _wang_done = set()
            for lst in (_UN_SAMHAP, _UN_BANGHAP):
                for trio, oh in lst:
                    if not all(x in nat_set for x in trio) or trio[1] in _wang_done:
                        continue
                    _wj = trio[1]
                    _kk = "삼합" if lst is _UN_SAMHAP else "방합"
                    if frozenset((u, _wj)) in _UN_CHUNG:
                        out.append(f"[국 전도·충] 원국에 {_kk} {oh}국이 완성되어 있는데 {u_type}({u})이 그 중심 글자({_wj})를 충함: 뭉쳐 있던 힘이 흩어지고 방향이 바뀌는 때(고객 글에는 '충'·'삼합'·'방합' 없이 '한쪽으로 모였던 힘이 흩어지며 방향이 바뀌는 때' 정도로 한 문장)")
                        _wang_done.add(_wj)
                    elif u not in trio and frozenset((u, _wj)) in _UN_HAP:
                        out.append(f"[국 전도·합] 원국에 {_kk} {oh}국이 완성되어 있는데 {u_type}({u})이 그 중심 글자({_wj})와 합함: 뭉쳐 있던 힘이 다른 기운으로 묶여 방향이 바뀌는 때. 새로 묶이는 기운이 도와주는 기운이면 발복의 조짐(고객 글에는 '합'·'삼합'·'방합' 없이 '한 기운으로 모였던 힘이 다른 기운으로 묶이며 방향이 바뀌는 때' 정도로 한 문장, 단정 금지)")
                        _wang_done.add(_wj)
            # --- 진기·퇴기 사고 운, 방합 성립(희기), 일원신국 운, 혼재 운 ---
            _uel = _G_EL.get(_to_hanja(u_g)) if u_g else None
            _ubon = _G_EL.get((JIJANGGAN.get(u) or ['', '', ''])[2])
            _dme = _G_EL.get(_to_hanja(_dsg2))
            for trio, oh in _UN_BANGHAP:
                ok = _EL_K[oh]
                pres = [x for x in trio if x in nat_set]
                _good = len(set(pres)) == 3 or (len(set(pres)) >= 2 and trio[1] in pres)
                if _good and u == trio[2]:
                    out.append(f"[퇴기사고 운] {u_type}({u})이 원국 {ok} 기운(방합)의 끝 글자로 와 지금의 {ok} 기운이 마무리되고 {_SEASON_NEXT[ok]} 기운이 열리는 전환기: 스스로 길을 열어야 하는 때이며 자격·전문 분야로 방향을 잡으면 풀리기 쉬움(고객 글에는 '퇴기'·'사고'·'방합' 없이 '한 시절이 마무리되고 새 흐름이 열리는 전환기' 정도로 한두 문장, 단정 금지)")
                elif _good and u == _PREV_SAGO[ok]:
                    out.append(f"[진기사고 운] {u_type}({u})이 원국 {ok} 기운(방합) 바로 앞 계절의 끝 글자로 와 앞의 기운을 털고 {ok} 기운이 새로 일어나는 변화의 때: 새 분야로 방향을 바꾸면 발복하기 쉬움(고객 글에는 '진기'·'사고'·'방합' 없이 '묵은 흐름을 털고 새 길이 열리는 때' 정도로 한두 문장, 단정 금지)")
                if u in trio and (set(trio) - {u}) <= nat_set and yong:
                    _h = _hg(ok)
                    if _h:
                        _ar2 = _ss_plain(_dsg2, trio[1])
                        _ar2 = f"일간 기준 {_ar2}" if _ar2 else "일간 기준 뜻 없음"
                        out.append(f"[국운·방합성립] {u_type}({u})이 와서 {ok} 기운({_ar2})의 방합이 완성됨: 지지에 이 기운이 크게 모여 힘이 한꺼번에 쏠림.{_h}(고객 글에는 '방합'·'용신'이라는 말 없이 흐름만 한 문장, 단정 금지)")
                        if _dme == ok:
                            _bad2 = "[희기·부담]" in _h
                            _tail2 = "뜻대로 밀어붙일수록 재물이나 가까운 사람과 부딪치고 지출이 늘기 쉬움" if _bad2 else "쌓아 온 힘을 한꺼번에 펼칠 수 있는 때"
                            out.append(f"[일원신국·방합완성] 일간과 같은 {ok} 기운의 방합이 운에서 완성됨: 자기 기운(형제·동료·경쟁자 힘)이 지지 전체로 크게 넘치는 해. 자신감과 추진력이 한껏 오르고 고집·경쟁심도 커짐. {_tail2}(고객 글에는 '방합'·'비겁' 없이 '내 기운이 넘치는 해'로 쉽게, 단정 금지)")
            for kind, lst in (("삼합", _UN_SAMHAP), ("방합", _UN_BANGHAP)):
                for trio, oh in lst:
                    el = _EL_K[oh]
                    if not all(x in nat_set for x in trio) or _dme != el:
                        continue
                    sik, gwan = _EL_SAENG[el], _EL_GEUKED_BY[el]
                    _hs, _hgw, _hm = sik in (_uel, _ubon), gwan in (_uel, _ubon), el in (_uel, _ubon)
                    _m = ""
                    if _hs:
                        _m = "[일원신국·발복] 모인 기운을 풀어 주는 기운이 운에서 와 막혔던 힘이 풀리는 때: 발복하기 쉬움"
                    elif kind == "방합" and (_hgw or u == trio[0]):
                        _m = "[일원신국·흉화] 일간이 더 한쪽으로 쏠리거나 모인 기운을 거스르는 기운이 운에서 와 힘이 지나치게 몰리거나 부딪치기 쉬운 때"
                    elif kind == "방합" and u == trio[2]:
                        _m = "[일원신국·무익] 모인 기운이 쇠하는 때의 운이라 도움이 되지 않는 때"
                    elif kind == "삼합" and _hgw:
                        _m = "[일원신국·온전] 일간을 눌러 주는 기운이 운에서 와 직장·명예·배우자 역할이 온전해지는 때"
                    elif _hm:
                        _m = "[일원신국·공허] 일간과 같은 기운이 운에서 거듭 와 모든 것이 허무하게 느껴지기 쉬운 때"
                    if _m:
                        out.append(_m + "(고객 글에는 '삼합'·'방합'·'식상'·'관성' 같은 말과 한자 없이 흐름만 한 문장, 단정 금지)")
            for lst_c, lst_o in ((_UN_SAMHAP, _UN_BANGHAP), (_UN_BANGHAP, _UN_SAMHAP)):
                for trio, oh in lst_c:
                    if u not in trio or u in nat_set or not ((set(trio) - {u}) <= nat_set):
                        continue
                    el = _EL_K[oh]
                    for t2, oh2 in lst_o:
                        el2 = _EL_K[oh2]
                        _p2 = [x for x in t2 if x in nat_set]
                        if el2 == el or len(set(_p2)) != 2 or t2[1] not in _p2:
                            continue
                        if _EL_SAENG[el] == el2 or _EL_SAENG[el2] == el:
                            out.append(f"[국 혼재·운] {u_type}({u})이 와서 {el} 기운의 합이 이루어지는데 원국에 {el2} 기운의 합 기세도 섞여 있음: 두 기운이 서로 돕는 구조라 힘을 얻는 편(고객 글에는 합 용어 없이 한 문장, 단정 금지)")
                        else:
                            out.append(f"[국 혼재·운] {u_type}({u})이 와서 {el} 기운의 합이 이루어지는데 원국에 {el2} 기운의 합 기세도 섞여 있음: 두 기운이 서로 부딪쳐 어수선해지기 쉬운 때(흉하다고 단정하지 말 것. 고객 글에는 합 용어 없이 한 문장)")
    except Exception:
        pass
    ji_txt = " / ".join(dict.fromkeys(out)) if out else ""
    gan_txt = get_unun_gan_relation_facts(gans, u_g, u_type) if (gans and u_g) else ""
    ih_txt = _ih_un_facts(gans, jjis, u_g, u_type) if (gans and u_g) else ""
    parts = [t for t in (gan_txt, ih_txt, ji_txt) if t]
    return " / ".join(parts) if parts else f"{u_type}({u})과 원국 사이에 특이한 충·합 없음"

def get_jaeseong_fact(ds, gans, jjis, gender="여성", marital=""):
    """재성(정재·편재)이 원국에 있는지와 관련 육친(아버지·아내 등)을 팩트로 만듭니다.
    gans=[시간, 월간, 년간], jjis=[시지, 일지, 월지, 년지]. 천간과 지지 본기 기준."""
    dm = get_color(ds)
    if not dm or dm not in _OHAENG_CYCLE:
        return "일간을 알 수 없어 재성 판정을 생략합니다."
    names = list(zip(["시간", "월간", "년간"], gans)) + list(zip(["시지", "일지", "월지", "년지"], jjis))
    jae = []
    for nm, c in names:
        h = _to_hanja(c) if c else ""
        if not h or h in ("?", "-", " "):
            continue
        if get_ss(ds, h) in ("정재", "편재"):
            jae.append(f"{nm}({h}, {get_ss(ds, h)})")
    _wife = "아내" if marital == "기혼" else "이성 인연"
    rel = f"아버지(편재)·{_wife}(정재)" if str(gender).startswith("남") else "아버지(편재)·시어머니(정재)"
    if jae:
        _has_p = any("편재" in x for x in jae)
        _has_j = any("정재" in x for x in jae)
        if _has_p and not _has_j:
            rel = "아버지(편재)"
        elif _has_j and not _has_p:
            rel = f"{_wife}(정재)" if str(gender).startswith("남") else "시어머니(정재)"
        return f"재성(정재·편재)이 원국에 있음: {', '.join(jae)} — 재물(수입·재산을 만드는 힘)과 관련 육친({rel}). 괄호에 적힌 정재·편재 구분대로 해당하는 육친만 말하고, 아버지와 아내를 한 문장에 섞어 쓰지 말 것"
    # 겉(천간·지지 본기)에는 없지만 지장간 속에 숨어 있는지 확인
    hidden = []
    _role = ["초기의 아주 약한 기운", "중기의 약한 기운", "본기"]
    for nm, c in zip(["시지", "일지", "월지", "년지"], jjis):
        h = _to_hanja(c) if c else ""
        for idx, g in enumerate(JIJANGGAN.get(h, [])):
            if g != '-' and get_ss(ds, g) in ("정재", "편재"):
                hidden.append(f"{nm}({h}) 속 {g}({get_ss(ds, g)}, {_role[idx]})")
    if hidden:
        return (f"재성(정재·편재)이 겉으로는 드러나 있지 않고 지장간 속에 희미하게 숨어 있음: {', '.join(hidden)} — "
                f"모두 초기·중기의 약한 기운이라 재물의 힘이 크지 않음. 재물(수입·재산을 쌓는 기반)과 관련 육친({rel})의 인연은 겉으로는 약하게 보이고 속에는 희미하게 잠재해 있어, "
                f"스스로 활동으로 끌어내야 하고 운에서 재성이 들어올 때 비로소 또렷해질 수 있음. 숨은 재성의 힘을 크게 풀거나 재물 유형(유통형 등)을 단정하지 말 것")
    return (f"재성(정재·편재)이 원국에 전혀 없음 — 재물(수입·재산을 쌓는 기반)과 관련 육친({rel})의 인연이 모두 원국에서는 약하게 시작함. "
            f"운에서 재성이 들어올 때 재물 문제와 그 육친 문제가 함께 부각될 수 있음")

def get_inseong_fact(ds, gans, jjis):
    GAN_EL = {'甲':'木','乙':'木','丙':'火','丁':'火','戊':'土','己':'土','庚':'金','辛':'金','壬':'水','癸':'水'}
    YANG = set('甲丙戊庚壬')
    PRODUCER = {'木':'水','火':'木','土':'火','金':'土','水':'金'}
    HIDDEN = {'子':'壬癸','丑':'癸辛己','寅':'戊丙甲','卯':'甲乙','辰':'乙癸戊','巳':'戊庚丙',
              '午':'丙己丁','未':'丁乙己','申':'己壬庚','酉':'庚辛','戌':'辛丁戊','亥':'戊甲壬'}
    GAN_NM = ["시간", "일간", "월간", "년간"]
    JI_NM = ["시지", "일지", "월지", "년지"]
    if ds not in GAN_EL:
        return ""
    ins_el = PRODUCER[GAN_EL[ds]]
    def kind(g):
        return "편인" if ((g in YANG) == (ds in YANG)) else "정인"
    shown, hidden = [], []
    for i, g in enumerate(gans):
        if i != 1 and g in GAN_EL and GAN_EL[g] == ins_el:
            shown.append(f"{GAN_NM[i]} {g}({kind(g)})")
    for i, j in enumerate(jjis):
        for g in HIDDEN.get(j, ""):
            if GAN_EL[g] == ins_el:
                hidden.append(f"{JI_NM[i]} {j} 속 {g}({kind(g)})")
    if shown:
        return (f"문서·계약의 기운(인성, {ins_el})이 원국 천간에 드러나 있음: {', '.join(shown)}"
                + (f" / 지지 속에도 있음: {', '.join(hidden)}" if hidden else ""))
    if hidden:
        return (f"문서·계약의 기운(인성, {ins_el})이 천간에는 없고 지지 속에 숨어 있음: {', '.join(hidden)} "
                f"— 운에서 {ins_el} 글자가 들어올 때 문서·계약 기운이 활발해짐(창고가 열리는지는 별도의 창고 사실문 기준)")
    return (f"문서·계약의 기운(인성, {ins_el})이 원국에 전혀 없음 — 문서·자격·계약의 기반이 약하게 시작하며, "
            f"운에서 {ins_el} 글자가 들어올 때만 문서 기운이 생김")

def get_dosik_fact(ds, gans, jjis):
    """도식(효신탈식): 편인이 식신을 극해 식신의 기운이 눌리는 구조를 팩트로 만듭니다.
    gans=[시간, 월간, 년간], jjis=[시지, 일지, 월지, 년지] (일간 자신은 제외). 천간과 지지 본기의 십성 기준."""
    dm = get_color(ds)
    if not dm or dm not in _OHAENG_CYCLE:
        return "일간을 알 수 없어 도식 판정을 생략합니다."
    names = list(zip(["시간", "월간", "년간"], gans)) + list(zip(["시지", "일지", "월지", "년지"], jjis))
    pyeonin, siksin, jae = [], [], []
    for nm, c in names:
        h = _to_hanja(c) if c else ""
        if not h or h in ("?", "-", " "):
            continue
        ss = get_ss(ds, h)
        if ss == "편인": pyeonin.append(f"{nm}({h})")
        elif ss == "식신": siksin.append(f"{nm}({h})")
        elif ss in ("정재", "편재"): jae.append(f"{nm}({h})")
    if not pyeonin or not siksin:
        return f"도식(편인이 식신을 극하는 구조) 해당 없음: 원국에 편인 {'있음' if pyeonin else '없음'}, 식신 {'있음' if siksin else '없음'}"
    base = f"편인 {', '.join(pyeonin)} / 식신 {', '.join(siksin)}: 편인이 식신을 극하는 도식(효신탈식) 구조가 있어 식신의 표현력·활동성·자식 관련 기운이 눌릴 수 있음"
    if jae:
        return f"{base}. 다만 편인을 제압하는 재성이 원국에 있어({', '.join(jae)}) 도식이 풀릴 여지가 있음"
    return f"{base}. 편인을 제압하는 재성이 원국에 없어 도식이 풀리지 않고 그대로 작동함"

def get_text_year_relation_facts(text, jjis, birth_year=None, daewun_list=None, max_years=12, gans=None):
    """타 감명서 원문에 나온 연도(2019 등)와 간지년(己亥년 등)의 세운 지지가 원국 지지와 맺는
    충·합·삼합·방합 팩트를 만듭니다. jjis는 [시지, 일지, 월지, 년지] 순서.
    birth_year와 daewun_list(age_range·c_hanja·j_hanja)가 있으면 그 해의 나이와 대운도 함께 적습니다."""
    txt = str(text or "")
    years = []
    for m in re.finditer(r"(?<![\d,])(19\d{2}|20\d{2}|21\d{2})(?![\d,])(?!\s?(?:만|원|명|개|배|%|살|세|세기))", txt):
        y = int(m.group(1))
        if y not in years:
            years.append(y)
    lines, seen_gj = [], set()
    for y in years[:max_years]:
        base = (y - 1984) % 60
        gan = _to_hanja(GAN[base % 10]); ji = _to_hanja(JI[base % 12])
        seen_gj.add(gan + ji)
        head = f"{y}년({gan}{ji})"
        dw_rel = []
        if birth_year:
            try:
                age = y - int(birth_year) + 1
            except Exception:
                age = None
            if age and age > 0:
                head += f" {age}세"
                for dw in (daewun_list or []):
                    try:
                        a, b = [int(x) for x in re.findall(r"\d+", dw["age_range"])[:2]]
                    except Exception:
                        continue
                    if a <= age <= b:
                        head += f", {dw['c_hanja']}{dw['j_hanja']}대운"
                        dw_ji = _to_hanja(str(dw['j_hanja']).strip()[-1])
                        pair = frozenset((dw_ji, ji))
                        dw_gan = _to_hanja(str(dw['c_hanja']).strip()[-1])
                        found = []
                        if dw_ji == ji: found.append("같은 글자로 겹침(복음)")
                        if pair in _UN_CHUNG: found.append("충")
                        if pair in _UN_HAP: found.append("육합")
                        if pair in _UN_HAE: found.append("해")
                        if pair in _UN_PA: found.append("파")
                        if found:
                            dw_rel.append(f"세운 지지({ji})가 그 해 대운 지지({dw_ji})와 " + " · ".join(found))
                        gfound = []
                        gpair = frozenset((dw_gan, gan))
                        if dw_gan == gan: gfound.append("같은 글자로 겹침(복음)")
                        if gpair in _GAN_HAP: gfound.append("합")
                        if gpair in _GAN_CHUNG: gfound.append("충")
                        if gfound:
                            dw_rel.append(f"세운 천간({gan})이 그 해 대운 천간({dw_gan})과 " + " · ".join(gfound))
                        break
        lines.append(f"{head}: " + " / ".join(dw_rel + [get_unun_relation_facts(jjis, ji, "세운", gans, gan)]))
    for m in re.finditer(r"([甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥])\s?년", txt):
        gj = m.group(1)
        if gj in seen_gj or len(seen_gj) >= max_years:
            continue
        seen_gj.add(gj)
        lines.append(f"{gj}년(원문 표기): " + get_unun_relation_facts(jjis, gj[1], "세운", gans, gj[0]))
    return " / ".join(lines) if lines else "원문에 연도 표기 없음"

def get_yongshin_elements(yongshin_text):
    """get_yongshin_analysis가 만든 문장에서 용신·희신·기신·구신·한신(·겸용) 오행을 뽑아 사전으로 돌려줍니다."""
    out = {}
    txt = str(yongshin_text or "")
    for key, pat in [("용신", r"용신=([목화토금수])"),
                     ("희신", r"희신\([^)]*\)=([목화토금수])"),
                     ("기신", r"기신\([^)]*\)=([목화토금수])"),
                     ("구신", r"구신=([목화토금수])"),
                     ("한신", r"한신=([목화토금수])"),
                     ("겸용", r"겸용:([목화토금수])"),
                     ("조후희신", r"희신\([^)]*조후 보충[^)]*\)=([목화토금수])")]:
        m = re.search(pat, txt)
        if m:
            out[key] = m.group(1)
    if out.get("조후희신") and not out.get("겸용"):
        out["겸용"] = out["조후희신"]   # 작명 등 옛 부품이 '겸용' 항목으로 읽어도 되도록 같은 값을 넣어 둠(용신이 아니라 조후 보충 희신)
    return out

def get_unun_yongshin_status(yongshin_text, wolun_g, wolun_j, ilun_g, ilun_j):
    """이번 달(월운)·오늘(일운)의 천간·지지 오행이 용신·희신·겸용(도움) / 기신·구신(부담) / 그 외(중립) 중 무엇인지 사실문으로 돌려줍니다."""
    yong = get_yongshin_elements(yongshin_text)
    if not yong:
        return "월운·일운의 용신 관계 정보 없음"
    good = [yong.get(k) for k in ("용신", "희신", "겸용") if yong.get(k)]
    bad = [yong.get(k) for k in ("기신", "구신") if yong.get(k)]

    def tag(ch):
        oh = get_color(ch)
        if oh in good:
            return f"{ch}({oh}) 도움이 되는 기운"
        if oh in bad:
            return f"{ch}({oh}) 부담이 되는 기운"
        return f"{ch}({oh}) 중립"

    def cnt(a, b):
        sc = 0
        for ch in (a, b):
            oh = get_color(ch)
            sc += 1 if oh in good else (-1 if oh in bad else 0)
        return sc

    def verdict(sc):
        return "도움이 되는 편" if sc > 0 else ("부담이 되는 편" if sc < 0 else "도움과 부담이 엇비슷하거나 중립")

    w_sc, i_sc = cnt(wolun_g, wolun_j), cnt(ilun_g, ilun_j)
    return (f"[월운·일운 용신 관계 사실] 이번 달 월운 {wolun_g}{wolun_j}: 천간 {tag(wolun_g)}, 지지 {tag(wolun_j)} → 전체 {verdict(w_sc)}. "
            f"오늘 일운 {ilun_g}{ilun_j}: 천간 {tag(ilun_g)}, 지지 {tag(ilun_j)} → 전체 {verdict(i_sc)}. "
            "도움 기운이 겹치면 좋은 키워드를 그대로 살려 쓰고, 부담 기운이 겹치면 좋은 키워드도 '기회는 오지만 무리하면 부담이 따를 수 있다'는 조건부로 서술할 것.")

def _gan_rel_score(gans, u_gan, u_label):
    """운(월운·일진)의 천간이 원국 천간(시간·일간·월간·년간) 어느 글자와든 맺는 합·충을 점수와 짧은 메모로 돌려줍니다.
    합 +1 / 충: 일간 -2(무겁게), 그 밖의 글자 -1. 합화·합거로 단정하지 않고 사실만 적습니다."""
    u = _to_hanja(str(u_gan).strip()[-1]) if u_gan else ""
    if not gans or not u or u in ("?", "-", " "):
        return 0, [], False
    sc, notes, severe = 0, [], False
    for nm, g in zip(["시간", "일간", "월간", "년간"], gans):
        h = _to_hanja(g) if g else ""
        if not h or h in ("?", "-", " ") or h == u:
            continue
        pair = frozenset((u, h))
        if pair in _GAN_HAP:
            sc += 1; notes.append(f"{u_label}({u})이 원국 {nm}({h})와 합")
        if pair in _GAN_CHUNG:
            if nm == "일간":
                sc -= 2; severe = True
            else:
                sc -= 1
            notes.append(f"{u_label}({u})이 원국 {nm}({h})와 충")
    return sc, notes, severe

def _bokeum_score(jjis, gans, u_gan, u_ji):
    """운(월운·일진)의 글자가 원국과 겹치는 정도를 점수로 만듭니다.
    복음: 일지 -2(무겁게), 시·월·년지 -1 / 천지동복음(간지 전체가 한 기둥과 같음): 일주 -3(무겁게), 그 밖 -2 (복음 점수를 대신함)
    쌍복음(원국 두 곳 이상과 같은 글자): -1 추가, 일지가 포함되면 무겁게 / 자형(辰午酉亥): -1 추가
    jjis=[시지, 일지, 월지, 년지], gans=[시간, 일간, 월간, 년간]."""
    ji = _to_hanja(str(u_ji).strip()[-1]) if u_ji else ""
    gan = _to_hanja(str(u_gan).strip()[-1]) if u_gan else ""
    if not ji or ji in ("?", "-", " "):
        return 0, [], False
    names = ["시", "일", "월", "년"]
    hits = []        # 같은 지지가 있는 기둥 번호
    best = None      # (점수, 메모, 무겁게 여부)
    for i, nm in enumerate(names):
        j = _to_hanja(jjis[i]) if jjis[i] else ""
        if j != ji:
            continue
        hits.append(i)
        g = _to_hanja(gans[i]) if (gans and gans[i]) else ""
        if gan and g == gan:      # 천지동복음
            cand = (3 if nm == "일" else 2, f"원국 {nm}주와 간지가 똑같이 겹침(천지동복음)", nm == "일")
        else:                     # 복음
            cand = (2 if nm == "일" else 1, f"원국 {nm}지({j})와 같은 글자(복음)", nm == "일")
        if best is None or cand[0] > best[0]:
            best = cand
    if best is None:
        return 0, [], False
    sc, notes, severe = -best[0], [best[1]], best[2]
    if len(hits) >= 2:            # 쌍복음
        sc -= 1; notes.append("원국 두 곳 이상과 같은 글자(쌍복음)")
        if 1 in hits: severe = True
    if ji in "辰午酉亥":          # 자형
        sc -= 1; notes.append("같은 글자가 겹치는 자형")
    return sc, notes, severe

# ---- 택일 점수용 도우미: 궁위(위치)별 가중치 · 원진/귀문 · 천라지망 · 월덕귀인 ----
_GUNGWI_W = {"일지": 1.5, "월지": 1.0, "시지": 0.5, "년지": 0.5}   # 일지가 가장 무겁고 시지·년지가 가장 가볍습니다

def _gungwi_pick(rel, pattern, base):
    """운 관계 사실문(rel)에서 '원국 ○지(글자)와 <관계>'를 찾아, 기본 점수(base)에 위치별 가중치를 곱한 값 중
    가장 큰 하나만 돌려줍니다(여러 위치가 겹쳐도 한 번만 셈). 반환: (점수 0 이상, [(위치, 글자), ...]).
    위치 표시가 없는 문장만 있으면 가중치 1로 셉니다."""
    hits = re.findall(r"원국 (시지|일지|월지|년지)\(([^)]*)\)와 " + pattern, rel)
    if hits:
        return base * max(_GUNGWI_W[n] for n, _ in hits), hits
    if re.search(r"와 " + pattern, rel):
        return base * 1.0, []
    return 0, []

def _gungwi_note(label, hits):
    return ("원국 " + "·".join(f"{n}({c})" for n, c in hits) + "와 " + label) if hits else ("원국과 " + label)

def _wonjin_gwimun_score(jjis, u_ji):
    """운의 지지가 원국 지지와 맺는 원진·귀문 감점. 원진 -1.5, 귀문 -1(둘이 겹치면 -2.5)에 위치별 가중치를 곱한 최댓값 하나.
    반환: (점수 0 이상, 메모 또는 '')"""
    best = (0, "")
    for nm, j in zip(("시지", "일지", "월지", "년지"), jjis):
        jj = _to_hanja(j) if j else ""
        if not jj or jj in ("?", "-", " "):
            continue
        r = get_ji_rel_set(u_ji, jj)
        kinds = [k for k in ("원진", "귀문") if k in r]
        if kinds:
            val = sum({"원진": 1.5, "귀문": 1.0}[k] for k in kinds) * _GUNGWI_W[nm]
            if val > best[0]:
                best = (val, f"원국 {nm}({jj})와 " + "·".join(kinds))
    return best

def _ramang_score(jjis, u_ji):
    """천라지망(책: 일지 기준 술해진사). 일지와 운 지지가 戌亥(천라) 또는 辰巳(지망)이면 -3, 주의일."""
    dj = _to_hanja(jjis[1]) if len(jjis) > 1 and jjis[1] else ""
    p = frozenset((dj, _to_hanja(u_ji)))
    if p == frozenset("戌亥"): return 3, "일지와 운이 천라(戌亥)를 이룸"
    if p == frozenset("辰巳"): return 3, "일지와 운이 지망(辰巳)을 이룸"
    return 0, ""

def _woldeok_bonus(jjis, u_gan):
    """월덕귀인(원국 월지 기준 천간)이 운의 천간으로 들어오면 +1."""
    mj = _to_hanja(jjis[2]) if len(jjis) > 2 and jjis[2] else ""
    return 1 if (u_gan and _WOLDEOK_MAP.get(mj) == _to_hanja(u_gan)) else 0

def get_year_month_facts(year, ds, db, ys, yb, jjis, cheon_eul_str, dw_j, yong=None, today=None, gans=None):
    """해당 연도 12개월의 월운 간지가 원국·세운과 맺는 충·파·해·삼형·공망·합·천을귀인과
    용신 오행을 따져 '기운이 도와주는 달'과 '서두르지 말 달'로 나눕니다.
    jjis는 [시지, 일지, 월지, 년지] 순서, dw_j는 현재 대운 지지입니다."""
    yong = yong or {}
    h2k = {"木": "목", "火": "화", "土": "토", "金": "금", "水": "수"}

    def oh_score(oh):
        if oh and oh in (yong.get("용신"), yong.get("희신"), yong.get("겸용")):
            return 1
        if oh and oh in (yong.get("기신"), yong.get("구신")):
            return -1
        return 0

    # 전실공망: 원국 지지에 이미 있는 글자는 행운(월운)에서 공망으로 보지 않음
    _won_ji = {_to_hanja(x) for x in jjis}
    gm_day = "".join(c for c in str(calculate_gongmang(ds, db)) if c != "-" and c not in _won_ji)
    guiin = [c for c in str(cheon_eul_str) if c in "子丑寅卯辰巳午未申酉戌亥"]
    sewun_raw = JI[(year - 1984) % 12]
    sj = _to_hanja(sewun_raw)
    good, bad = [], []
    cut = (today.year, today.month) if (today is not None and today.year == year) else None
    for tm in range(1, 13):
        try:
            _, m_p, _ = get_true_year_month_pillar(year, tm, 15, 12, 0)
        except Exception:
            continue
        gan, ji = _to_hanja(m_p[0]), _to_hanja(m_p[1])
        rel = get_unun_relation_facts(jjis, ji, "월운")
        sam = check_samhyung_facts(jjis, dw_j, sewun_j=sewun_raw, wolun_j=ji)
        score, notes, severe = 0, [], False
        _v, _h = _gungwi_pick(rel, "충", 2)
        if _v:
            score -= _v; notes.append(_gungwi_note("충", _h))
            if re.search(r"(일지|월지)\([^)]*\)와 충", rel):
                severe = True
        _v, _h = _gungwi_pick(rel, "(?:자묘)?형", 2)
        if _v:
            score -= _v; notes.append(_gungwi_note("형", _h))
            if re.search(r"(일지|월지)\([^)]*\)와 (?:자묘)?형", rel):
                severe = True
        for _kw in ("파", "해"):
            _v, _h = _gungwi_pick(rel, _kw, 1)
            if _v: score -= _v; notes.append(_gungwi_note(_kw, _h))
        _v, _msg = _wonjin_gwimun_score(jjis, ji)
        if _v: score -= _v; notes.append(_msg)
        _v, _msg = _ramang_score(jjis, ji)
        if _v: score -= _v; notes.append(_msg); severe = True
        _bs, _bn, _bsev = _bokeum_score(jjis, gans, gan, ji)
        score += _bs; notes.extend(_bn); severe = severe or _bsev
        if any(("월운(" in seg and "삼형 완성" in seg) for seg in re.split(r"\s*/\s*|\n", str(sam))):
            score -= 3; notes.append("삼형 완성"); severe = True
        if ji in gm_day:
            if ("와 충" in rel) or ("와 형" in rel) or ("자묘형" in rel) or ("육합" in rel):
                notes.append("일 기준 공망이나 원국과 충·형·합으로 풀림(해공)")
            else:
                score -= 2; notes.append("일 기준 공망"); severe = True
        _v, _h = _gungwi_pick(rel, "육합", 2)
        if _v:
            score += _v; notes.append(_gungwi_note("육합", _h))
        m = re.search(r"([木火土金水])국 삼합 완성", rel)
        if m:
            oh = h2k[m.group(1)]; score += oh_score(oh) * 2; notes.append(f"{oh}국 삼합 완성")
        else:
            m = re.search(r"([木火土金水])국 반합", rel)
            if m:
                oh = h2k[m.group(1)]; score += oh_score(oh); notes.append(f"{oh}국 반합")
        m = re.search(r"([木火土金水])국 방합 완성", rel)
        if m:
            oh = h2k[m.group(1)]; score += oh_score(oh) * 2; notes.append(f"{oh}국 방합 완성")
        pair = frozenset((ji, sj))
        if ji != sj:
            if pair in _UN_CHUNG: score -= 1; notes.append("세운과 충")
            elif pair in _UN_HAP: score += 1; notes.append("세운과 육합")
        if ji in guiin: score += 2; notes.append("천을귀인")
        if _woldeok_bonus(jjis, gan): score += 1; notes.append("월덕귀인")
        if gans:
            _gs, _gn, _gsev = _gan_rel_score(gans, gan, "월운 천간")
            score += _gs; notes.extend(_gn); severe = severe or _gsev
        e = oh_score(get_color(gan)) + oh_score(get_color(ji))
        if e > 0: score += e; notes.append("월운 오행이 이로움")
        elif e < 0: score += e; notes.append("월운 오행이 해로움")
        if not notes:
            continue
        tag = f"{tm}월 {gan}{ji}월: " + ", ".join(notes)
        if cut and (year, tm) < cut:
            tag += " [이미 지난 달]"
        if severe:
            bad.append((score, tm, tag))
        elif score >= 2:
            good.append((score, tm, tag))
    good = sorted(sorted(good, key=lambda x: (-x[0], x[1]))[:4], key=lambda x: x[1])
    bad = bad[:5]
    return (f"[{year}년 월별 팩트]\n[기운이 도와주는 달] " + (" / ".join(t for _, _, t in good) if good else "뚜렷한 달 없음")
            + "\n[서두르지 말 달] " + (" / ".join(t for _, _, t in bad) if bad else "뚜렷한 달 없음"))

def get_time_block_relation_facts(jjis, wolun_j=None, ilun_j=None, now=None):
    blocks = [("오전(05:30~11:29)", "卯辰巳"), ("오후(11:30~17:29)", "午未申"), ("저녁(17:30~23:29)", "酉戌亥")]
    _CLK = {"卯": "오전 5시 30분~7시 30분", "辰": "오전 7시 30분~9시 30분", "巳": "오전 9시 30분~11시 30분", "午": "11시 30분~오후 1시 30분", "未": "오후 1시 30분~3시 30분",
            "申": "오후 3시 30분~5시 30분", "酉": "오후 5시 30분~7시 30분", "戌": "오후 7시 30분~9시 30분", "亥": "오후 9시 30분~11시 30분"}
    _END = {"卯": 7*60+29, "辰": 9*60+29, "巳": 11*60+29, "午": 13*60+29, "未": 15*60+29,
            "申": 17*60+29, "酉": 19*60+29, "戌": 21*60+29, "亥": 23*60+29}
    _now_min = (now.hour * 60 + now.minute) if now is not None else None
    _SUL = {"丑", "戌", "未"}
    _base = {_to_hanja(x) for x in jjis} | {_to_hanja(x) for x in (wolun_j, ilun_j) if x}
    lines = []
    if _now_min is not None:
        lines.append(f"[지금 시각: {now.hour:02d}:{now.minute:02d} — '(이미 지난 시간)'이 붙은 시간대는 과거형으로만 짧게 말하고, 행동 권유는 지금 이후의 시간대에만 할 것]")
    for title, brs in blocks:
        parts = []
        for b in brs:
            tag = "(이미 지난 시간) " if (_now_min is not None and _now_min > _END[b]) else ""
            rel = get_unun_relation_facts(jjis, b, _CLK[b])
            if "특이한 충·합 없음" not in rel:
                parts.append(" / ".join(tag + s for s in rel.split(" / ")))
            if b in _SUL and _SUL <= (_base | {b}) and not (_SUL <= _base):
                _tg = ["일지"] if _to_hanja(jjis[1]) in _SUL else [n for n, x in (("월지", jjis[2]), ("시지", jjis[0])) if _to_hanja(x) in _SUL]
                parts.append(tag + f"{_CLK[b]}: 이 시간대의 글자({b})가 더해져 원국 및 그달·그날의 글자와 함께 축술미 삼형 완성 — " + ("·".join(_tg) if _tg else "원국") + " 쌓아 둔 기운이 움직이는 시간(입고·개고는 그날의 날짜별 설명을 따름)")
        lines.append(f"[{title}] " + (" / ".join(parts) if parts else "원국과 특이한 충·합·형 없음"))
    return "\n".join(lines)

def get_month_week_flow_str(year, month, ds, db, today=None):
    """한 달(절입일~다음 절입일 전날)을 달력의 주(일~토) 단위로 나누고, 주 안에서 월 전반기/후반기(절입 후 15일)의
    경계와 절입일에서 다시 나누어, 구간마다 일운 키워드(폭포수: 체=그 날이 속한 월 반기의 월운 체, 용=그 날의 일운)를 센다."""
    ilju_lower_group = get_group_ss(get_ss(ds, db))
    term_day, _ = _get_term_day(year, month)
    start = dt_mod.date(year, month, term_day)
    if month < 12:
        nxt = dt_mod.date(year, month + 1, _get_term_day(year, month + 1)[0])
    else:
        nxt = dt_mod.date(year + 1, 1, _get_term_day(year + 1, 1)[0])
    end = nxt - dt_mod.timedelta(days=1)
    wd_kr = ['월', '화', '수', '목', '금', '토', '일']
    days = []
    d = start
    while d <= end:
        half = 0 if (d - start).days < 15 else 1                      # 0=월 전반기(천간), 1=월 후반기(지지)
        _, m_p, _ = get_true_year_month_pillar(d.year, d.month, d.day, 12, 0)
        w_gan, w_ji = _to_hanja(m_p[0]), _to_hanja(m_p[1])
        che = get_group_ss(get_ss(ds, w_gan if half == 0 else w_ji))
        _, _, d_p = get_ganji_from_date(d.year, d.month, d.day)
        i_gan, i_ji = _to_hanja(d_p[0]), _to_hanja(d_p[1])
        kws = []
        for g in (get_group_ss(get_ss(ds, i_gan)), get_group_ss(get_ss(ds, i_ji))):
            kw = get_matrix_keyword(che, get_execution_yong(g, ilju_lower_group))
            kws += [x.strip() for x in kw.split(",") if x.strip()]
        days.append({"date": d, "half": half, "kws": kws})
        d += dt_mod.timedelta(days=1)
    blocks, cur = [], []
    for x in days:
        if cur:
            p = cur[-1]
            new_week = (x["date"].weekday() == 6)                      # 일요일이면 새 주
            if new_week or x["half"] != p["half"]:
                blocks.append(cur); cur = []
        cur.append(x)
    if cur: blocks.append(cur)
    lines = []
    for b in blocks:
        a, z = b[0]["date"], b[-1]["date"]
        cnt = {}
        for x in b:
            for k in x["kws"]:
                cnt[k] = cnt.get(k, 0) + 1
        top = sorted(cnt.items(), key=lambda t: (-t[1], t[0]))[:5]
        rng = f"{a.month}/{a.day}~{z.month}/{z.day}" if a != z else f"{a.month}/{a.day}"
        tag = "월 전반기" if b[0]["half"] == 0 else "월 후반기"
        past = " [이미 지난 구간]" if (today is not None and z < today) else ""
        lines.append(f"{tag}({rng}, {wd_kr[a.weekday()]}~{wd_kr[z.weekday()]}, {len(b)}일)[일운 키워드: " + ", ".join(f"{k}({n})" for k, n in top) + f"]{past}")
    return (f"[{year}년 {month}월 주별 흐름 - 달은 절입일부터 시작하고 월 전반기는 절입일부터 15일입니다. 주는 일요일에 시작하며, 월 전반기·후반기 경계와 절입일에서 나뉩니다. "
            "괄호 숫자는 그 구간에서 키워드가 나온 횟수입니다] " + " // ".join(lines))


def get_week_day_kw_str(target_date, ds, db, today=None):
    """선택한 날이 든 한 주(일~토)의 날마다 일운 키워드(폭포수: 체=그 날이 속한 월 반기의 월운 체, 용=그 날의 일운)를 만든다.
    하루의 천간(전반기)과 지지(후반기) 키워드를 따로 적고, 그 날이 월 전반기/후반기 어디에 드는지도 적는다."""
    ilju_lower_group = get_group_ss(get_ss(ds, db))
    wd_kr = ['월', '화', '수', '목', '금', '토', '일']
    s0 = target_date - dt_mod.timedelta(days=(target_date.weekday() + 1) % 7)
    lines = []
    for i in range(7):
        d = s0 + dt_mod.timedelta(days=i)
        y, m = d.year, d.month
        if d.day < _get_term_day(y, m)[0]:
            y, m = (y - 1, 12) if m == 1 else (y, m - 1)
        start = dt_mod.date(y, m, _get_term_day(y, m)[0])
        half = 0 if (d - start).days < 15 else 1
        _, m_p, _ = get_true_year_month_pillar(d.year, d.month, d.day, 12, 0)
        w_gan, w_ji = _to_hanja(m_p[0]), _to_hanja(m_p[1])
        che = get_group_ss(get_ss(ds, w_gan if half == 0 else w_ji))
        _, _, d_p = get_ganji_from_date(d.year, d.month, d.day)
        i_gan, i_ji = _to_hanja(d_p[0]), _to_hanja(d_p[1])
        k1 = get_matrix_keyword(che, get_execution_yong(get_group_ss(get_ss(ds, i_gan)), ilju_lower_group))
        k2 = get_matrix_keyword(che, get_execution_yong(get_group_ss(get_ss(ds, i_ji)), ilju_lower_group))
        tag = "월 전반기" if half == 0 else "월 후반기"
        past = " [이미 지난 날]" if (today is not None and d < today) else ""
        lines.append(f"{d.month}/{d.day}({wd_kr[d.weekday()]}) {i_gan}{i_ji}일, {tag}: 하루 앞쪽 키워드[{k1}] / 하루 뒤쪽 키워드[{k2}]{past}")
    return ("[이번 주 요일별 일운 키워드 - 달은 절입일부터 시작하고 월 전반기는 절입일부터 15일입니다. 하루의 앞쪽은 그날 천간, 뒤쪽은 그날 지지가 이끕니다] "
            + " // ".join(lines))


def get_year_wolun_che_flow_str(year, ds, db, today=None):
    """올해 1~12월 월운의 체용(폭포수) 키워드를 월별로 계산"""
    ilju_lower_group = get_group_ss(get_ss(ds, db))
    try:
        _ipchun = _true_term_day(year, 2)   # 그해 실제 입춘 날짜
        _ipchu = _true_term_day(year, 8)    # 그해 실제 입추 날짜
    except Exception:
        _ipchun, _ipchu = 4, 7
    lines = []
    for tm in range(1, 13):
        try:
            term_day, _ = _get_term_day(year, tm)
            _, m_p, _ = get_true_year_month_pillar(year, tm, term_day + 3, 12, 0)
            w_gan, w_ji = _to_hanja(m_p[0]), _to_hanja(m_p[1])
            che_1 = get_group_ss(get_ss(ds, w_gan))
            che_2 = get_group_ss(get_ss(ds, w_ji))
            # 이 달의 실제 양력 날짜 구간(절입일 기준): 전반기=절입일부터 15일, 후반기=그 뒤 다음 절입일 전날까지
            _start = dt_mod.date(year, tm, term_day)
            if tm < 12:
                _next = dt_mod.date(year, tm + 1, _get_term_day(year, tm + 1)[0])
            else:
                _next = dt_mod.date(year + 1, 1, _get_term_day(year + 1, 1)[0])
            _e1 = _start + dt_mod.timedelta(days=14)
            _s2 = _start + dt_mod.timedelta(days=15)
            _e2 = _next - dt_mod.timedelta(days=1)
            _rng = {
                "전반기": f"{_start.month}월 {_start.day}일~{_e1.month}월 {_e1.day}일",
                "후반기": f"{_s2.month}월 {_s2.day}일~{_e2.month}월 {_e2.day}일",
            }
            parts = []
            for label, che, offs in (("전반기", che_1, 3), ("후반기", che_2, 17)):
                dt0 = dt_mod.datetime(year, tm, min(term_day + offs, 28))
                sy = year if dt0 >= dt_mod.datetime(year, 2, _ipchun) else year - 1
                sbase = (sy - 1984) % 60
                sg, sj = _to_hanja(GAN[sbase % 10]), _to_hanja(JI[sbase % 12])
                s_first = (sy == year) and (dt_mod.datetime(sy, 2, _ipchun) <= dt0 < dt_mod.datetime(sy, 8, _ipchu))
                s_che = get_group_ss(get_ss(ds, sg if s_first else sj))
                yong = get_execution_yong(che, ilju_lower_group)
                parts.append(f"{label}({_rng[label]})[체({che})→{get_matrix_keyword(s_che, yong)}]")
            tag = f"{tm}월 {w_gan}{w_ji}월: " + " / ".join(parts)
            if tm == 1:
                tag += " (전년도 세운 말기)"
            if today is not None and today.year == year and tm < today.month:
                tag += " [이미 지난 달]"
            lines.append(tag)
        except Exception:
            continue
    return (f"[{year}년 월운 체용 흐름 - 각 달은 양력 1일이 아니라 절입일부터 시작합니다. 달의 전반기는 절입일부터 15일, 후반기는 그 뒤 다음 절입일 전날까지이며, 양력 월초 며칠은 전달의 후반기에 속합니다] " + " // ".join(lines)) if lines else "월운 체용 정보 없음"


def get_yeonin_wolun_flow_str(year0, ds, db, gender, today=None, span=10, max_years=3):
    """이성 인연의 별(여성: 정관·편관 / 남성: 정재·편재)이 들어오거나 일지와 합이 되는 해를 고르고,
    그 해의 해당 달(월운)까지 사실문으로 만든다"""
    try:
        g = str(gender).strip().lower()
        is_f = g.startswith("여") or g in ("f", "female")
        star = ("정관", "편관") if is_f else ("정재", "편재")
        hap_map = {'子': '丑', '丑': '子', '寅': '亥', '亥': '寅', '卯': '戌', '戌': '卯',
                   '辰': '酉', '酉': '辰', '巳': '申', '申': '巳', '午': '未', '未': '午'}
        ilji = _to_hanja(db)
        hap = hap_map.get(ilji)
        picks = []
        for y in range(year0, year0 + span):
            sbase = (y - 1984) % 60
            sg, sj = _to_hanja(GAN[sbase % 10]), _to_hanja(JI[sbase % 12])
            why = []
            if get_ss(ds, sg) in star:
                why.append(f"세운 앞부분(2월 초~8월 초)에 이성 인연의 별({get_ss(ds, sg)}) 기운이 들어옴")
            if get_ss(ds, sj) in star:
                why.append(f"세운 뒷부분(8월 초~다음 해 2월 초)에 이성 인연의 별({get_ss(ds, sj)}) 기운이 들어옴")
            if hap and sj == hap:
                why.append(f"세운 뒷부분(8월 초~다음 해 2월 초)에 배우자궁({ilji})와 합이 되는 글자({sj})가 들어옴")
            if why:
                picks.append((y, sg, sj, why))
        picks = picks[:max_years]
        if not picks:
            return "앞으로 10년 안에 이성 인연의 별이 들어오거나 배우자궁과 합이 되는 해는 사실문에 없음"
        out = []
        for y, sg, sj, why in picks:
            months = []
            for tm in range(1, 13):
                if today is not None and today.year == y and tm < today.month:
                    continue
                try:
                    term_day, _ = _get_term_day(y, tm)
                    _, m_p, _ = get_true_year_month_pillar(y, tm, term_day + 3, 12, 0)
                    w_gan, w_ji = _to_hanja(m_p[0]), _to_hanja(m_p[1])
                    mw = []
                    if get_ss(ds, w_gan) in star:
                        mw.append(f"월 앞부분에 이성 인연의 별({get_ss(ds, w_gan)})")
                    if get_ss(ds, w_ji) in star:
                        mw.append(f"월 뒷부분에 이성 인연의 별({get_ss(ds, w_ji)})")
                    if hap and w_ji == hap:
                        mw.append(f"월 뒷부분에 배우자궁({ilji})와 합")
                    if mw:
                        months.append(f"{tm}월 {w_gan}{w_ji}월({', '.join(mw)})")
                except Exception:
                    continue
            mtxt = " / ".join(months) if months else "이 해에는 따로 짚을 달 없음"
            out.append(f"{y}년 {sg}{sj}년: {' + '.join(why)} | 인연의 기운이 움직이는 달: {mtxt}")
        return "인연 후보 해와 월운 자료: " + " // ".join(out)
    except Exception:
        return "인연 후보 해 정보 없음"

_WEEKDAY_KR = ["월", "화", "수", "목", "금", "토", "일"]

def get_period_day_facts(start_date, days, ds, db, ys, yb, jjis, cheon_eul_str, yong=None, today=None, gans=None, keep_past=False):
    """날짜별 일진이 원국과 맺는 충·합·삼형·공망·천을귀인과 용신 오행을 따져
    '기운이 도와주는 날'과 '서두르지 말 날'로 나눕니다. jjis는 [시지, 일지, 월지, 년지] 순서."""
    yong = yong or {}
    if today is not None and today > start_date + dt_mod.timedelta(days=days - 1):
        return "[이미 지난 구간이라 날짜별 팩트를 생략함 — 이 구간은 지나온 흐름으로 과거형으로만 짧게 말하고 개별 날짜는 짚지 말 것]"
    h2k = {"木": "목", "火": "화", "土": "토", "金": "금", "水": "수"}
    def oh_score(oh):
        if oh and oh in (yong.get("용신"), yong.get("희신"), yong.get("겸용")):
            return 1
        if oh and oh in (yong.get("기신"), yong.get("구신")):
            return -1
        return 0

    # 전실공망: 원국 지지에 이미 있는 글자는 행운(일운)에서 공망으로 보지 않음
    _won_ji = {_to_hanja(x) for x in jjis}
    gm_day = "".join(c for c in str(calculate_gongmang(ds, db)) if c != "-" and c not in _won_ji)
    guiin = [c for c in str(cheon_eul_str) if c in "子丑寅卯辰巳午未申酉戌亥"]

    good, bad, mild, calm, weak = [], [], [], [], []
    _PROD = {"목": "수", "화": "목", "토": "화", "금": "토", "수": "금"}
    doc_el = _PROD.get(get_color(ds))
    doc_days = []
    grp_days = {"재성": [], "관성": [], "식상": [], "비겁": []}   # 인성은 doc_days 가 맡음
    cut = today if (today is not None and start_date <= today <= start_date + dt_mod.timedelta(days=days - 1)) else None
    for i in range(days):
        d = start_date + dt_mod.timedelta(days=i)
        if cut and d < cut and not keep_past:
            continue
        _, _wol, pil = get_ganji_from_date(d.year, d.month, d.day)
        gan, ji = _to_hanja(pil[0]), _to_hanja(pil[1])
        rel = get_unun_relation_facts(jjis, ji, "일운")
        sam = check_samhyung_facts(jjis, ilun_j=ji)
        score, notes, severe = 0, [], False
        _v, _h = _gungwi_pick(rel, "충", 2)
        if _v:
            score -= _v; notes.append(_gungwi_note("충", _h))
            if re.search(r"(일지|월지)\([^)]*\)와 충", rel):
                severe = True                      # 일지·월지 충은 무겁게 본다
        if "왕신발" in rel:
            notes.append("일지의 세력이 강해 충을 받아도 힘이 드러나는 구조(왕신발)")
        elif "쇠자발" in rel:
            notes.append("일지의 세력이 약해 충에 뽑혀 나가듯 흔들리기 쉬운 구조(쇠자발)")
        _v, _h = _gungwi_pick(rel, "(?:자묘)?형", 2)
        if _v:
            score -= _v; notes.append(_gungwi_note("형", _h))
            if re.search(r"(일지|월지)\([^)]*\)와 (?:자묘)?형", rel):
                severe = True                      # 일지·월지 형은 무겁게 본다
        for _kw in ("파", "해"):
            _v, _h = _gungwi_pick(rel, _kw, 1)
            if _v: score -= _v; notes.append(_gungwi_note(_kw, _h))
        _v, _msg = _wonjin_gwimun_score(jjis, ji)
        if _v: score -= _v; notes.append(_msg)
        _v, _msg = _ramang_score(jjis, ji)
        if _v: score -= _v; notes.append(_msg); severe = True
        _bs, _bn, _bsev = _bokeum_score(jjis, gans, gan, ji)
        score += _bs; notes.extend(_bn); severe = severe or _bsev
        _sam_done = ("일운(" in sam and "삼형 완성" in sam)
        if _sam_done: score -= 3; notes.append("삼형 완성"); severe = True
        _wj = _to_hanja(_wol[1]) if len(str(_wol)) > 1 else ""
        _SUL = {"丑", "戌", "未"}
        _base = {_to_hanja(x) for x in jjis}
        if ji in _SUL and _SUL <= (_base | {_wj, ji}) and not (_SUL <= (_base | {_wj})):
            _tg = ["일지"] if _to_hanja(jjis[1]) in _SUL else [n for n, x in (("월지", jjis[2]), ("시지", jjis[0])) if _to_hanja(x) in _SUL]
            _gset = {_to_hanja(g) for g in (gans or [])}
            _pos = {"시지": 0, "일지": 1, "월지": 2, "년지": 3}
            _det = []
            for _n in (_tg if gans else []):
                _bj = _to_hanja(jjis[_pos[_n]])
                _jg = [g for g in JIJANGGAN.get(_bj, []) if g != "-"]
                _ent = [f"{g}({get_ss(ds, g)})" for g in _jg if g in _gset]
                _opn = [f"{g}({get_ss(ds, g)})" for g in _jg if g not in _gset]
                _part = []
                if _ent: _part.append("천간에 이미 드러난 " + "·".join(_ent) + "은 한동안 가려지고 묶이는 입고")
                if _opn: _part.append("천간에 없던 " + "·".join(_opn) + "은 숨은 기운이 드러나는 개고")
                _det.append(f"{_n} {_bj}에 쌓인 기운: " + ", ".join(_part))
            if not _sam_done: score -= 3          # 위에서 이미 -3을 깎았으면 중복해서 깎지 않음(인사신과 같은 -3)
            _who = f"월운({_wj})·일진({ji})" if _wj in _SUL else f"일진({ji})"
            notes.append(f"{_who}이 원국과 모여 축술미 삼형 완성 — " + (" / ".join(_det) if _det else "원국 창고가 움직이는 날")); severe = True
        if ji in gm_day:
            if ("와 충" in rel) or ("와 형" in rel) or ("자묘형" in rel) or ("육합" in rel):
                notes.append("일 기준 공망이나 원국과 충·형·합으로 풀림(해공)")
            else:
                score -= 2; notes.append("일 기준 공망"); severe = True
        _v, _h = _gungwi_pick(rel, "육합", 2)
        if _v: score += _v; notes.append(_gungwi_note("육합", _h))
        m = re.search(r"([木火土金水])국 삼합 완성", rel)
        if m:
            oh = h2k[m.group(1)]; score += oh_score(oh) * 2; notes.append(f"{oh}국 삼합 완성")
        else:
            m = re.search(r"([木火土金水])국 반합", rel)
            if m:
                oh = h2k[m.group(1)]; score += oh_score(oh); notes.append(f"{oh}국 반합")
        m = re.search(r"([木火土金水])국 방합 완성", rel)
        if m:
            oh = h2k[m.group(1)]; score += oh_score(oh) * 2; notes.append(f"{oh}국 방합 완성")
        if ji in guiin: score += 2; notes.append("천을귀인")
        if _woldeok_bonus(jjis, gan): score += 1; notes.append("월덕귀인")
        if gans:
            _gs, _gn, _gsev = _gan_rel_score(gans, gan, "일진 천간")
            if _gs > 0 and score < 0: _gs = 0   # 천간 합이 충·형·파의 감점을 덮어 주의일이 사라지지 않도록, 합 가산은 건너뜀
            score += _gs; notes.extend(_gn); severe = severe or _gsev
        e = oh_score(get_color(gan)) + oh_score(get_color(ji))
        if e > 0: score += e; notes.append("일진 오행이 이로움")
        elif e < 0: score += e; notes.append("일진 오행이 해로움")
        if doc_el and get_color(gan) == doc_el:
            _kind = "편인" if ((gan in "甲丙戊庚壬") == (ds in "甲丙戊庚壬")) else "정인"
            doc_days.append(f"{d.month}/{d.day}({_WEEKDAY_KR[d.weekday()]}) {gan}{ji}일 {gan}({_kind})" + (" — " + ", ".join(notes) if notes else " — 다른 충·합 특이사항 없음"))
        _grp = get_group_ss(get_ss(ds, gan))
        if _grp in grp_days:
            grp_days[_grp].append(f"{d.month}/{d.day}({_WEEKDAY_KR[d.weekday()]}) {gan}{ji}일 {gan}({get_ss(ds, gan)})" + (" — " + ", ".join(notes) if notes else " — 다른 충·합 특이사항 없음"))
        if not notes:
            calm.append(f"{d.month}/{d.day}({_WEEKDAY_KR[d.weekday()]}) {gan}{ji}일")
            continue
        tag = f"{d.month}/{d.day}({_WEEKDAY_KR[d.weekday()]}) {gan}{ji}일: " + ", ".join(notes)
        if severe or score <= -3:
            bad.append((score - (10 if re.search(r"원국 일지\([^)]*\)와 충", rel) else 0), i, tag))   # 일지 충은 점수와 상관없이 맨 앞(특히 조심할 날)
        elif score >= 2:
            good.append((score, i, tag))
        elif score >= 1:
            mild.append((score, i, tag))
        else:
            weak.append((score, i, tag))
    good = sorted(sorted(good, key=lambda x: (-x[0], x[1]))[:5], key=lambda x: x[1])
    _bad_rank = sorted(bad, key=lambda x: (x[0], x[1]))      # 점수가 낮은(무거운) 날부터
    heavy = sorted(_bad_rank[:5], key=lambda x: x[1])         # 특히 조심할 날 최대 5일
    light = sorted(_bad_rank[5:] + weak, key=lambda x: x[1])  # 가볍게 살필 날(나머지 + 점수가 애매한 날)
    mild = mild[:4]
    calm = calm[:5]
    _grp_lines = "".join(
        f"\n[{k}({v}) 기운이 천간으로 들어오는 날] " + (" / ".join(grp_days[k]) if grp_days[k] else "없음")
        for k, v in (("재성", "재물·결실"), ("관성", "직장·책임"), ("식상", "표현·활동"), ("비겁", "동료·경쟁")))
    _today_line = (f"[오늘 기준일: {today.month}/{today.day}({_WEEKDAY_KR[today.weekday()]}) — 이 날짜보다 앞선 날만 이미 지난 날이고, 오늘과 그 이후의 날은 지금이거나 앞으로 올 날]\n" if today is not None else "")
    return (_today_line + "[기운이 도와주는 날] " + (" / ".join(t for _, _, t in good) if good else "뚜렷한 날 없음")
            + "\n[무난히 움직일 수 있는 날] " + (" / ".join(t for _, _, t in mild) if mild else "없음")
            + "\n[특별한 충돌 없이 무난한 날] " + (" / ".join(calm) if calm else "없음")
            + "\n[서두르지 말 날] " + (" / ".join(t for _, _, t in heavy) if heavy else "뚜렷한 날 없음")
            + "\n[그 밖에 가볍게 살필 날] " + (" / ".join(t for _, _, t in light) if light else "없음")
            + _grp_lines
            + "\n[문서 기운(인성) 글자가 천간으로 들어오는 날] " + (" / ".join(doc_days) if doc_days else "없음"))

def get_half_period_day_facts(period_str, ds, db, ys, yb, jjis, cheon_eul_str, yong=None, today=None, gans=None):
    """'2026년 10월 23일 ~ 2026년 11월 06일' 같은 문장에서 시작일·끝일을 읽어,
    그 기간의 날짜별 충·삼형·공망·합 팩트를 만듭니다. (월운 상반기/후반기용)"""
    found = re.findall(r'(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일', str(period_str))
    if len(found) < 2:
        return "[날짜 범위를 확인할 수 없음]"
    try:
        s = dt_mod.date(*map(int, found[0]))
        e = dt_mod.date(*map(int, found[1]))
    except ValueError:
        return "[날짜 범위를 확인할 수 없음]"
    days = (e - s).days + 1
    if days < 1 or days > 40:
        return "[날짜 범위를 확인할 수 없음]"
    return get_period_day_facts(s, days, ds, db, ys, yb, jjis, cheon_eul_str, yong=yong, today=today, gans=gans)

def get_wolun_month_day_facts(first_half, second_half, ds, db, ys, yb, jjis, cheon_eul_str, yong=None, today=None, gans=None):
    """월운 상반기·후반기 문장에서 절입일(시작)과 다음 절입 전날(끝)을 읽어,
    절기 기준 한 달 전체의 날짜별 팩트를 만듭니다. (달력 날짜가 아니라 절기월 기준)"""
    f1 = re.findall(r'(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일', str(first_half))
    f2 = re.findall(r'(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일', str(second_half))
    if not f1 or not f2:
        return "[날짜 범위를 확인할 수 없음]"
    try:
        s = dt_mod.date(*map(int, f1[0]))
        e = dt_mod.date(*map(int, f2[-1]))
    except ValueError:
        return "[날짜 범위를 확인할 수 없음]"
    days = (e - s).days + 1
    if days < 1 or days > 40:
        return "[날짜 범위를 확인할 수 없음]"
    return get_period_day_facts(s, days, ds, db, ys, yb, jjis, cheon_eul_str, yong=yong, today=today, gans=gans)

def check_vault_status(base_gans, base_jjis, attacker_ji):
    base_gans = [_to_hanja(g) for g in base_gans]
    base_jjis = [_to_hanja(j) for j in base_jjis]
    attacker_ji = _to_hanja(attacker_ji)
 
    vaults = ['辰', '戌', '丑', '未']
    clash_map = {'辰':'戌', '戌':'辰', '丑':'未', '未':'丑'}
    hyung_sets = [{'丑','戌'}, {'戌','未'}, {'丑','未'}]
    core_gans = {'辰':['壬','癸'], '戌':['丙','丁'], '丑':['庚','辛'], '未':['甲','乙']}
 
    results = []
    for i, ji in enumerate(base_jjis):
        if i == 3:      # 연지는 개고·입고 판정에서 제외 (책 기준)
            continue
        if ji in vaults:
            if clash_map.get(ji) == attacker_ji or {ji, attacker_ji} in hyung_sets:
                targets = core_gans.get(ji, [])
                is_trapped = any(g in targets for g in base_gans)
                if is_trapped:
                    trapped_chars = [g for g in targets if g in base_gans]
                    results.append(f"🚨 [입고(入庫) 주의] {ji} 무덤이 열려 천간의 {','.join(trapped_chars)} 기운이 수렴됩니다.")
                else:
                    results.append(f"💎 [개고(開庫) 발현] {ji} 금고가 열려 지장간의 숨은 보물이 세상에 드러납니다.")
    return results

# ==============================================================================
# 🆕 [책 4. 기타 간명법] 병약신(病藥神) · 상관견관(傷官見官) 팩트 (ver 88.7)
#   - 위치: check_vault_status 함수 바로 아래
#   - gans, jjis 순서는 엔진 공통: [시, 일, 월, 년]
#   - haeng_list: 행운(대운·세운 등) [(이름, 천간, 지지), ...]  없으면 원국만 봄
# ==============================================================================
_BYEONGYAK_TABLE = [
    # (오행, 국세 묶음들, 병 오행, 극을 받는 천간, 약신 천간, 약신 오행)
    ("목", [{'亥', '卯', '未'}, {'寅', '卯', '辰'}], "토", ['戊', '己'], '庚', "금"),
    ("화", [{'寅', '午', '戌'}, {'巳', '午', '未'}], "금", ['庚', '辛'], '壬', "수"),
    ("토", [{'辰', '戌', '丑', '未'}],               "수", ['壬', '癸'], '甲', "목"),
    ("금", [{'巳', '酉', '丑'}, {'申', '酉', '戌'}], "목", ['甲', '乙'], '丁', "화"),
    ("수", [{'申', '子', '辰'}, {'亥', '子', '丑'}], "화", ['丙', '丁'], '戊', "토"),
]
_PALACE4 = ["시주", "일주", "월주", "년주"]
_PALACE_MEAN = {"시주": "말년기·자녀", "일주": "본인·배우자", "월주": "부모·직장·사회", "년주": "조상·성장기"}
 
def get_byeongyaksin_facts(gans, jjis, ds, haeng_list=None):
    """책 '병약신': 지지에 국세(합국)가 이루어지면 그 오행이 천간의 극제천간을 친다(병).
    병을 풀어 주는 약신이 천간·지장간·행운에 있으면 흉이 줄고, 없으면 병중무구."""
    try:
        gs = [_to_hanja(g) for g in gans]
        js = [_to_hanja(j) for j in jjis]
        ds = _to_hanja(ds)
        base_js = {j for j in js if j not in ("?", "-", " ")}
        base_gs = [g for g in gs if g not in ("?", "-", " ")]
        haeng_list = haeng_list or []
        lines = []
        for (oh, sets, byung_oh, gje, yak, yak_oh) in _BYEONGYAK_TABLE:
            for st in sets:
                nm = "·".join(sorted(st, key=lambda x: JI.index(x)))
                if st <= base_js:
                    when = "원국"
                    add_g, add_j = [], []
                else:
                    when = None
                    for (hn, hg, hj) in haeng_list:
                        hj = _to_hanja(hj); hg = _to_hanja(hg)
                        if st <= (base_js | {hj}) and hj in st:
                            when = hn; add_g, add_j = [hg], [hj]; break
                    if when is None:
                        continue
                # 극을 받는 천간 (일간은 체신이라 대상에서 제외: 시·월·년 천간만)
                hit = []
                for i in (0, 2, 3):
                    g = gs[i]
                    if g in gje:
                        hit.append(f"{_PALACE4[i]} {g}({get_ss(ds, g)}, {_PALACE_MEAN[_PALACE4[i]]})")
                head = f"[{when} {oh}({nm}) 국세]"
                if not hit:
                    continue   # 극을 받는 천간이 없으면 병이 아니므로 글감에 넣지 않음
                # 약신 찾기: 원국 천간(일간 포함) + 원국 지장간 + 행운 간지
                where = []
                for i, g in enumerate(gs):
                    if g == yak: where.append(f"{_PALACE4[i]} 천간")
                for i, j in enumerate(js):
                    if j in JIJANGGAN and yak in JIJANGGAN[j]: where.append(f"{_PALACE4[i]} 지장간")
                for hg in add_g:
                    if hg == yak: where.append(f"{when} 천간")
                for hj in add_j:
                    if hj in JIJANGGAN and yak in JIJANGGAN[hj]: where.append(f"{when} 지장간")
                for (hn, hg, hj) in haeng_list:
                    if hn != when and (_to_hanja(hg) == yak or yak in JIJANGGAN.get(_to_hanja(hj), [])):
                        where.append(f"{hn}")
                where = list(dict.fromkeys(where))
                if where:
                    lines.append(f"{head} {oh} 기운이 {byung_oh} 기운을 치는 병: " + ", ".join(hit)
                                 + f" / 약신 {yak}({yak_oh})이 {', '.join(where)}에 있어 흉화를 면하거나 크게 줄어듦")
                else:
                    lines.append(f"{head} {oh} 기운이 {byung_oh} 기운을 치는 병: " + ", ".join(hit)
                                 + f" / 약신 {yak}({yak_oh})이 원국·행운 어디에도 없어 병중무구(병은 있는데 풀어 줄 약이 없음) — 해당 십성과 육친, 그리고 {byung_oh}에 해당하는 몸의 기운을 조심할 것")
        return "\n".join(lines) if lines else "병약신 해당 없음(지지에 완성된 국세가 없음)"
    except Exception as e:
        return "병약신 해당 없음"
 
# 상관견관: 지지 본기는 책 도표 기준(부음포양: 子壬 亥癸 午丙 巳丁)
_BONGI_BOOK = {'子':'壬','丑':'己','寅':'甲','卯':'乙','辰':'戊','巳':'丁','午':'丙','未':'己','申':'庚','酉':'辛','戌':'戊','亥':'癸'}
 
def is_sanggwan_gyeongwan_pillar(ds, g, j):
    """간지 한 기둥이 상관견관인가: 천간과 지지 본기가 (상관, 정관) 한 쌍을 이룸 (책 도표 24개)"""
    ds, g, j = _to_hanja(ds), _to_hanja(g), _to_hanja(j)
    if g in ("?", "-", " ") or j not in _BONGI_BOOK: return False
    return {get_ss(ds, g), get_ss(ds, _BONGI_BOOK[j])} == {"상관", "정관"}
 
def get_sanggwan_gyeongwan_facts(gans, jjis, ds, gender, haeng_list=None):
    """책 '상관견관': 상관이 정관을 극하는 구조. 천간·지지 한 기둥이 도표에 해당하면 구조 성립,
    지지 지장간 속에 상관과 정관이 함께 있으면 '형태'. 행운 간지도 같은 방식으로 봄."""
    try:
        gs = [_to_hanja(g) for g in gans]
        js = [_to_hanja(j) for j in jjis]
        ds = _to_hanja(ds)
        lines = []
        for i in range(4):
            g, j = gs[i], js[i]
            if g in ("?", "-", " ") or j in ("?", "-", " "): continue
            if is_sanggwan_gyeongwan_pillar(ds, g, j):
                lines.append(f"[원국 상관견관 성립] {_PALACE4[i]} {g}{j}: 천간 {g}({get_ss(ds, g)})과 지지 {j}의 기운 {_BONGI_BOOK[j]}({get_ss(ds, _BONGI_BOOK[j])})이 한 기둥에서 만남 — {_PALACE_MEAN[_PALACE4[i]]}와 관련")
            else:
                jg = [x for x in JIJANGGAN.get(j, []) if x != "-"]
                sg = [x for x in jg if get_ss(ds, x) == "상관"]
                gw = [x for x in jg if get_ss(ds, x) == "정관"]
                if sg and gw:
                    lines.append(f"[원국 상관견관 형태] {_PALACE4[i]} {j}의 지장간 속에 상관({sg[0]})과 정관({gw[0]})이 함께 들어 있음 — {_PALACE_MEAN[_PALACE4[i]]}와 관련(속으로 품은 형태라 구조 성립보다 약함)")
        for (hn, hg, hj) in (haeng_list or []):
            if is_sanggwan_gyeongwan_pillar(ds, hg, hj):
                lines.append(f"[{hn} 상관견관] {hn} 간지 {_to_hanja(hg)}{_to_hanja(hj)}가 상관견관 기둥 — 그 시기에 구조가 건드려짐")
        if not lines:
            return "상관견관 해당 없음"
        # 관살태과면 상관이 오히려 병을 제거 (책: 관살태과에는 상관이 제거기병)
        gw_cnt = sum(1 for k in range(4) if k != 1 and gs[k] not in ("?", "-", " ") and get_ss(ds, gs[k]) in ("정관", "편관"))
        gw_cnt += sum(1 for j in js if j in _BONGI_BOOK and get_ss(ds, _BONGI_BOOK[j]) in ("정관", "편관"))
        if gw_cnt >= 4:
            lines.append("※ 관성(정관·편관)이 매우 많은 사주라 상관이 오히려 관성의 지나친 압박을 덜어 주는 역할도 함 — 흉하다고만 단정하지 말 것")
        if gender == "여성":
            lines.append("※ 여명의 상관견관 풀이 방향: 배우자 인연이 흔들리거나 혼인·자녀 인연의 시기가 어긋나기 쉬우므로 서로 존중하는 대화로 보완")
        else:
            lines.append("※ 남명의 상관견관 풀이 방향: 직장·직업을 옮기거나 일터가 자주 바뀌기 쉬우므로 한 분야를 오래 다지는 것이 보완")
        return "\n".join(lines)
    except Exception:
        return "상관견관 해당 없음"

# ==============================================================================
# 🆕 [책 4-1) 개고설] 합반(合絆) 경고 (ver 88.8)
#   - 위치: get_sanggwan_gyeongwan_facts 함수 바로 아래 (또는 get_hang_un_vaults_str 위)
#   - 창고(辰戌丑未)가 충·형으로 열릴 때, 창고 속 글자가 천간(일간 포함)과 천간합으로 묶여 있으면 경고
#   - gans, jjis 순서: [시, 일, 월, 년]  /  haeng_list: [(이름, 천간, 지지), ...]
# ==============================================================================
_CHEONGAN_HAP = {'甲': '己', '己': '甲', '乙': '庚', '庚': '乙', '丙': '辛', '辛': '丙', '丁': '壬', '壬': '丁', '戊': '癸', '癸': '戊'}
_VAULT_CLASH = {'辰': '戌', '戌': '辰', '丑': '未', '未': '丑'}
_VAULT_HYUNG = {'丑', '戌', '未'}
_GAN_PALACE = ["시간", "일간", "월간", "년간"]
 
def _vault_opens(vj, oj):
    """창고 글자 vj 가 지지 oj 와 충 또는 형으로 부딪치는가 → '충' / '형' / ''"""
    if _VAULT_CLASH.get(vj) == oj: return "충"
    if vj in _VAULT_HYUNG and oj in _VAULT_HYUNG and oj != vj: return "형"
    return ""
 
def _yukchin_of(gender, ss, marital=""):
    if ss in ("비견", "겁재"): return "형제·동료"
    if ss in ("정인", "편인"): return "어머니·학업"
    _m = (marital == "기혼")
    if ss in ("식신", "상관"): return "자녀·표현" if gender == "여성" else ("표현·장모" if _m else "표현·재능")
    if ss in ("정재", "편재"): return "아버지·재물" if gender == "여성" else ("아내·재물" if _m else "재물·이성 인연")
    if ss in ("정관", "편관"): return ("남편·직장" if _m else "직장·이성 인연") if gender == "여성" else "자녀·직장"
    return "해당 육친"
 
def get_hapban_warning_facts(gans, jjis, ds, gender, haeng_list=None, marital=""):
    """창고가 열릴 때(충·형) 창고 속 글자가 천간과 합으로 묶여 있으면(합반) 육친·처신 경고 팩트를 만듭니다."""
    try:
        gs = [_to_hanja(g) for g in gans]
        js = [_to_hanja_ji(j) for j in jjis]
        ds = _to_hanja(ds)
        PAL = ["시주", "일주", "월주", "년주"]
        lines = []
 
        found = []   # (tag, 부딪힌 설명, 창고 글자, 십성, 천간 글자, 천간 위치, 창고 이름)
 
        def _pair_lines(tag, vault_label, vj, how_text):
            for x in [c for c in JIJANGGAN.get(vj, []) if c != "-"]:
                partner = _CHEONGAN_HAP.get(x)
                for p in range(4):
                    if gs[p] not in ("?", "-", " ") and gs[p] == partner:
                        found.append((tag, how_text, x, get_ss(ds, x), partner, "일간" if p == 1 else _GAN_PALACE[p], vault_label))
 
        # ① 원국 안에서 이미 열려 있는 창고
        for i, vj in enumerate(js):
            if vj not in _VAULT_CLASH: continue
            for k, oj in enumerate(js):
                if k == i or oj in ("?", "-", " ", ""): continue
                how = _vault_opens(vj, oj)
                if how:
                    _pair_lines("원국", f"{PAL[i]}", vj, f"{PAL[k]} {oj}({how})에 부딪혀")
                    break
        # ② 행운(대운·세운)이 원국 창고를 열 때 / 행운 자신이 창고일 때 원국 지지가 열 때
        for (hn, hg, hj) in (haeng_list or []):
            hj = _to_hanja_ji(hj)
            for i, vj in enumerate(js):
                if vj in _VAULT_CLASH:
                    how = _vault_opens(vj, hj)
                    if how:
                        _pair_lines(hn, f"원국 {PAL[i]}", vj, f"{hn} {hj}({how})에 부딪혀")
            if hj in _VAULT_CLASH:
                for k, oj in enumerate(js):
                    how = _vault_opens(hj, oj) if oj not in ("?", "-", " ", "") else ""
                    if how:
                        _pair_lines(hn, f"{hn}", hj, f"원국 {PAL[k]} {oj}({how})에 부딪혀")
                        break
        # 같은 내용은 한 줄로 합치기 (같은 부딪힘·같은 창고 속 글자·같은 천간 글자)
        merged = {}
        for (tag, how_text, x, ss, partner, who, vlabel) in found:
            key = (tag, how_text, x, ss, partner)
            d = merged.setdefault(key, {"vl": [], "who": []})
            if vlabel not in d["vl"]: d["vl"].append(vlabel)
            if who not in d["who"]: d["who"].append(who)
        for (tag, how_text, x, ss, partner), d in merged.items():
            lines.append(f"[합반 경고·{tag}] {'·'.join(d['vl'])} 창고가 {how_text} 열리는데, 창고 속 {x}({ss})이 {'·'.join(d['who'])} {partner}과 합으로 묶여 있음 — {_yukchin_of(gender, ss, marital)} 인연이 흔들리거나 처신에 어려움이 생기기 쉬움")
        lines = list(dict.fromkeys(lines))
        return "\n".join(lines) if lines else "합반 경고 해당 없음"
    except Exception:
        return "합반 경고 해당 없음"

# ==============================================================================
# 🆕 [책 4-3) 상관의 작용] 상관상진 · 파료상관 팩트 (ver 88.8)
#   - 위치: get_hapban_warning_facts 함수 바로 아래
#   - 신강·신약은 엔진의 _judge_strength 를 그대로 사용 (중화는 판단하지 않음)
#   - 십성은 원국 천간 3개(시·월·년, 일간 제외) + 지지 본기 4개(책 도표 기준)로 센다
#   - gans, jjis 순서: [시, 일, 월, 년] / haeng_list: [(이름, 천간, 지지), ...]
# ==============================================================================
def _ten_god_slots(ds, gs, js):
    slots = []
    for i in (0, 2, 3):
        if gs[i] not in ("?", "-", " ", ""):
            slots.append(get_ss(ds, gs[i]))
    for j in js:
        if j in _BONGI_BOOK:
            slots.append(get_ss(ds, _BONGI_BOOK[j]))
    return slots
 
def _haeng_ten_gods(ds, hg, hj):
    out = []
    hg, hj = _to_hanja(hg), _to_hanja_ji(hj)
    if hg and hg not in ("?", "-", " "):
        out.append(get_ss(ds, hg))
    if hj in _BONGI_BOOK:
        out.append(get_ss(ds, _BONGI_BOOK[hj]))
    return out
 
def get_sangjin_paryo_facts(gans, jjis, ds, gender, haeng_list=None):
    """상관상진(신약 + 상관 많음 + 관성 없음) / 파료상관(신강 + 상관 있음 + 인성이 눌러 막음) 팩트"""
    try:
        gs = [_to_hanja(g) for g in gans]
        js = [_to_hanja_ji(j) for j in jjis]
        ds = _to_hanja(ds)
        counts = {'목': 0, '화': 0, '토': 0, '금': 0, '수': 0}
        for c in gs + js:
            oh = get_color(c)
            if oh in counts: counts[oh] += 1
        mb, db = js[2], js[1]
        strength = _judge_strength(counts, mb, ds, db, gs[2])[0]
        if strength == "중화":
            return "상관상진·파료상관 해당 없음(일간의 강약이 팽팽해 판단하지 않음)"
        slots = _ten_god_slots(ds, gs, js)
        sang = slots.count("상관")
        siksang = sang + slots.count("식신")
        gwan = slots.count("정관") + slots.count("편관")
        inseong = slots.count("정인") + slots.count("편인")
        haeng = list(haeng_list or [])
        lines = []
 
        # ① 상관상진: 신약 + 상관 많음 + 관성 없음
        if strength == "신약" and sang >= 1 and siksang >= 2 and gwan == 0:
            lines.append(f"[상관상진 구조] 일간이 약한데 상관·식상이 많고(상관 {sang}개·식상 합 {siksang}개) 겉으로 드러난 관성(천간·지지 본기)이 하나도 없음 — 상관의 기운을 눌러 주는 인성·비겁 운에 크게 풀리는 구조")
            for (hn, hg, hj) in haeng:
                tg = _haeng_ten_gods(ds, hg, hj)
                if any(t in ("정관", "편관") for t in tg):
                    lines.append(f"[상관상진 {hn}] {hn}에 관성이 들어와 정돈된 구조가 흔들리기 쉬운 시기(관성 운을 만나면 길한 구조가 흉으로 바뀌기 쉬움)")
                elif any(t in ("정인", "편인", "비견", "겁재") for t in tg):
                    lines.append(f"[상관상진 {hn}] {hn}이 인성·비겁 운이라 상관의 기운이 정리되고 힘이 붙는 시기")
                elif any(t in ("식신", "상관") for t in tg):
                    lines.append(f"[상관상진 {hn}] {hn}이 식상 운이라 약한 일간의 기운이 더 빠지기 쉬운 시기")
 
        # ② 파료상관: 신강 + 상관 있음 + 인성이 상관을 눌러 막음
        if strength == "신강" and sang >= 1:
            if inseong >= 3:
                lines.append(f"[파료상관 구조] 일간이 강해 상관(재능·표현)을 써야 하는데 인성이 {inseong}개로 많아 상관의 길이 눌려 막히기 쉬운 구조")
            for (hn, hg, hj) in haeng:
                tg = _haeng_ten_gods(ds, hg, hj)
                if any(t in ("정인", "편인") for t in tg):
                    lines.append(f"[파료상관 {hn}] {hn}이 인성 운이라 상관의 길이 눌려 재능과 표현이 막히기 쉬운 시기")
 
        return "\n".join(lines) if lines else "상관상진·파료상관 해당 없음"
    except Exception:
        return "상관상진·파료상관 해당 없음"
 
def get_hang_un_vaults_str(dw_j, base_gans, base_jjis):
    dw_j = _to_hanja(dw_j)
    if dw_j not in ['辰', '戌', '丑', '未']:
        return "창고 역할을 하는 대운이 아니므로 대운 자체의 입고/개고(창고에 갇히거나 열리는) 작용은 없음"
 
    base_gans = [_to_hanja(g) for g in base_gans if g not in ["?", "-", " "]]
    base_jjis = [_to_hanja(j) for j in base_jjis if j not in ["?", "-", " "]]
 
    vault_info = {
        '辰': ('水庫(수고)', ['壬', '癸'], '戌'),
        '戌': ('火庫(화고)', ['丙', '丁'], '辰'),
        '丑': ('金庫(금고)', ['庚', '辛'], '未'),
        '未': ('木庫(목고)', ['甲', '乙'], '丑')
    }
 
    vault_name, target_gans, clash_partner = vault_info[dw_j]
    trapped_gans = [g for g in target_gans if g in base_gans]
 
    _wj = base_jjis[1:]   # 연지 제외 (책: 연지는 개고·입고 판정에서 빠짐)
    is_clashed = clash_partner in _wj
    is_hyung = False
    if dw_j in ['丑', '戌', '未']:
        is_hyung = any(j in ['丑', '戌', '未'] and j != dw_j and j != clash_partner for j in _wj)

    details = []
    if is_clashed or is_hyung:
        trigger_type = "충(沖)" if is_clashed else "형(刑)"
        if trapped_gans:
            details.append(f"🚨 원국 천간의 {','.join(trapped_gans)} 기운이 대운 {dw_j}({vault_name})의 {trigger_type} 작용으로 입고(入庫)될 조짐 (대운은 방향만 암시하고, 실제로 열리는 때는 세운이 겹칠 때)")
        else:
            details.append(f"💎 원국 지지와의 {trigger_type} 작용으로 대운 {dw_j}({vault_name}) 창고가 열릴(開庫) 조짐이며 지장간 보물이 드러나는 흐름 (대운은 방향만 암시하고, 실제로 열리는 때는 세운이 겹칠 때)")
    else:
        details.append(f"📦 대운 {dw_j}({vault_name}) 환경만 조성되었고 충·형이 없어 입고도 개고도 일어나지 않음")

    return f"[{dw_j}대운 - {vault_name}] " + " / ".join(details)

def get_won_guk_vaults_str(jjis):
    _nm = ["태어난 시", "태어난 날", "태어난 달", "태어난 해"]
    _items = []
    for _n, _j in zip(_nm, jjis):
        _h = _to_hanja(_j) if _j not in ["?", "-", " ", None, ""] else ""
        if _h in ['辰', '戌', '丑', '未']:
            _items.append(f"{_n}의 글자 {_h}" + ("(열림 판정에서는 제외)" if _n == "태어난 해" else ""))
    if not _items:
        return "원국 내 진술축미(묘고) 글자 없음 (특수 입고 작용 미미함)"
    return f"원국 곳간 글자: {', '.join(_items)} (강력한 입고 및 개고 잠재력 내재)"

# ---- 2-E. [1-1] 종합 · 좌법/인종법 · 일주 마스터 DB 연동 ----

def get_universal_analysis(ds, mb, db, gans, jjis):
    db_h = _to_hanja(db)
    ds_h = _to_hanja(ds)
    if not db_h or not ds_h: return []
 
    ilji_unsung_base = get_unsung(ds_h, db_h)
    ilji_palace = f"{ilji_unsung_base}궁" if ilji_unsung_base != "-" else "자좌"
    jg_list = JIJANGGAN.get(db_h, [])
    results = []
 
    for qi in jg_list:
        if qi == '-': continue
        ss = get_ss(ds_h, qi)
        qi_unsung = get_unsung(qi, db_h)
        results.append(f"[겉성격/좌법] 일지 {db_h} {ilji_palace}(宮) 환경 무대: 지장간 속 {qi}({ss})는 {qi_unsung}좌(坐)하여, 사회적 표상에서 {ss}의 기운이 {qi_unsung}의 주도적 파동으로 강렬하게 발현됨")
 
    all_gans = ['甲','乙','丙','丁','戊','己','庚','辛','壬','癸']
    present_chars = [_to_hanja(c) for c in gans + jjis if _to_hanja(c) in all_gans]
    missing_gans = [g for g in all_gans if g not in present_chars]
 
    for m in missing_gans:
        ss = get_ss(ds_h, m)
        m_unsung = get_unsung(m, db_h)
        results.append(f"[속마음/인종법] 일지 {db_h} {ilji_palace}(宮) 속 무의식: 원국에 숨겨진 {m}({ss})를 인종하면 {m_unsung}종(從)에 해당하여, 내면 깊은 곳에 {ss}에 대한 {m_unsung}적 정신적/현실적 결핍과 갈망이 작용함")
    return results

def get_ilju_master_prompt_context(user_ilju_key, choyeon_db, gender=None):
    ilju_full_db = choyeon_db.get("ilju_full_master", {})
    ilju_master_data = ilju_full_db.get(user_ilju_key, {})
 
    if not ilju_master_data:
        return ""
 
    # 🚨 "family" 필드에 남명/여명 설명이 한 문장에 섞여 있는 경우, 신청자 성별에 맞는 부분만 추출
    family_raw = ilju_master_data.get('family', '')
    family_filtered = family_raw
    if gender and "남명" in family_raw and "여명" in family_raw:
        m_match = re.search(r'남명\s*[:：]\s*(.*?)(?=여명\s*[:：]|$)', family_raw)
        f_match = re.search(r'여명\s*[:：]\s*(.*)$', family_raw)
        m_part = m_match.group(1).strip() if m_match else ""
        f_part = f_match.group(1).strip() if f_match else ""
        if gender == "남성" and m_part:
            family_filtered = f"남명: {m_part}"
        elif gender == "여성" and f_part:
            family_filtered = f"여명: {f_part}"
 
    return f"""
🎯 [초연 시공명리의 뼈때리는 팩트폭격 - {user_ilju_key}일주 전용 마스터 비기]
- 물상 및 성향 요약: {ilju_master_data.get('summary', '')}
- 심리적 관점: {ilju_master_data.get('psychology', '')}
- 육친적 관점: {family_filtered}
- 사회적 관점: {ilju_master_data.get('society', '')}
- 지장간 좌법(座法) 분석: {ilju_master_data.get('jijanggan_zaBeob', '')}
- 인종법(引從法) 숨겨진 내면: {ilju_master_data.get('injong_beob', '')}
- 신살, 변곡점, 건강, 과숙/고신, 도망역: {ilju_master_data.get('shinsal_warnings', '')}
- 💥 뼈때리는 팩트폭격 핵심 비기: {ilju_master_data.get('choyeon_secret', '')}
 
🚨 [일주 확인]: 이 신청자의 일주는 '{user_ilju_key}'입니다. 이 줄은 오류를 막기 위한 확인용일 뿐, 일주를 글에 자주 말하라는 뜻이 아닙니다. 풀이는 운과 합충형해파 사실문을 중심으로 쓰고, 일주 이름은 꼭 필요할 때만 한두 번 쓰되 반드시 '{user_ilju_key}'로 쓰십시오. 세운·월운·일운의 간지를 '일주'라고 부르지 마십시오. 일주 자료에 나오는 인비식, 지장간, 장생지, 12신살 이름(장성살·년살 등)과 'DB 키워드'(업무원활, 지출손재 같은 말)는 고객 글에 그대로 쓰지 마십시오.
🚨 [통변 절대 규칙]: 위 박사님의 '초연 시공명리의 뼈때리는 팩트폭격'에 담긴 통찰을 사주풀이 에세이에 녹여내어 깊이 있게 풀이하십시오. 
단, 지장간 좌법·인종법 용어(예: 왕좌왕궁, 록좌왕궁, 대좌대궁처럼 '○좌○궁'으로 쓴 표기)는 해설용 자료이므로 본문에 그대로 쓰지 말고 일상어로 풀어 쓰며, 지장간 속 글자를 세운·월운·일운의 천간과 혼동하지 마십시오. 
'패가망신', '폭군', '초토화'처럼 불안이나 거부감을 주는 센 표현은 신청자의 연령과 상황에 맞게 순화하십시오.
신살·귀인의 이름은 이 신청자의 신살 자료에 적힌 것만 쓰고, 이 일주 자료에만 있고 신살 자료에 없는 이름은 글에 쓰지 않습니다.
"""

def get_ilju_extra_context(user_ilju_key, choyeon_db, gender=None, allowed_shinsal=None):
    """일주 심화 자료(직업·연애/결혼·육친·학업/부모덕·일지 운성·운별 예고·신살별 풀이)를 성별에 맞게 묶어 돌려준다."""
    d = choyeon_db.get("ilju_full_master", {}).get(user_ilju_key, {})
    if not d or "career" not in d:
        return ""
    is_m = (gender == "남성")
    is_f = (gender == "여성")
    sx = "남명" if is_m else ("여명" if is_f else "")

    def pick(block, keys_common, key_m, key_f):
        out = []
        for k in keys_common:
            v = block.get(k, "")
            if v: out.append(f"{k}: {v}")
        if not is_f and block.get(key_m): out.append(f"{key_m}: {block.get(key_m)}")
        if not is_m and block.get(key_f): out.append(f"{key_f}: {block.get(key_f)}")
        return " / ".join(out)

    c = d.get("career", {}); l = d.get("love_style", {}); f = d.get("family_detail", {})
    s = d.get("study_parents", {}); u = d.get("ilji_unsung", {}); r = d.get("run_events", {})
    sd = d.get("shinsal_detail", {})
    ch = f"방향: {c.get('방향','')} / 성공방식: {c.get('성공방식','')} / 주의: {c.get('주의','')} / 열쇠: {c.get('열쇠','')}"
    lv = pick({k: v for k, v in l.items() if k in ("본인", "결혼시기", "주의", "남명", "여명")}, ["본인", "결혼시기", "주의"], "남명", "여명")
    fm = []
    if f.get("부모"): fm.append(f"부모: {f['부모']}")
    if f.get("형제"): fm.append(f"형제: {f['형제']}")
    if not is_f and f.get("자식_남명"): fm.append(f"자식(남명): {f['자식_남명']}")
    if not is_m and f.get("자식_여명"): fm.append(f"자식(여명): {f['자식_여명']}")
    rv = pick(r, ["길운", "조심운", "건강"], "남명", "여명")
    sdt = " / ".join(f"{k}: {v}" for k, v in sd.items() if allowed_shinsal is None or re.sub(r"\(.*?\)", "", k) in str(allowed_shinsal))
    return f"""
📚 [일주 심화 자료 - {user_ilju_key}일주 · {sx or '성별 미상'} 기준]
- 직업: {ch}
- 연애·결혼: {lv}
- 육친: {' / '.join(fm)}
- 학업·부모덕: 학업: {s.get('학업','')} / 부모덕: {s.get('부모덕','')}
- 일지의 기운({u.get('운성','')}): {u.get('뜻','')}
- 운별 예고: {rv}
- 신살별 풀이: {sdt}
🚨 [심화 자료 사용 규칙] 위 자료는 해설용입니다. 한자 지지 글자(子·午 등)와 '○운' 표기, 신살·귀인·12운성 이름은 고객 글에 그대로 쓰지 말고 일상어로 풀어 쓰십시오. '운별 예고'는 그 지지가 실제 대운·세운 간지의 지지와 일치할 때만 쓰고 일치하지 않으면 쓰지 마십시오. 길흉을 단정하지 말고 '~하기 쉽다', '~할 수 있다'로 부드럽게 쓰십시오. 🚨 이 심화 자료는 보조 양념입니다. 체용(폭포수) 흐름·12신살 팩트·합충형해파 팩트·용신 판정과 내용이 다르거나 어긋나면 그쪽 팩트를 따르고 이 자료는 쓰지 마십시오. 같은 운을 같은 말로 두 번 풀지 말고, 이 자료에서는 한 구절만 덧붙이십시오.
"""

# ---- 2-F. 시공명리 특수 파동 진단 (삼자조합 · 시공간 왜곡 · 우주중력 · 재물/연애 패턴 공통 재료) ----

def analyze_saju_facts_advanced(saju_data, current_dw, current_sewun):
    is_bokgeum = ((saju_data.get('day_ji') == saju_data.get('hour_ji')) or (saju_data.get('year_ji') == saju_data.get('month_ji')))
 
    vaults = ['辰', '戌', '丑', '未']
    has_vault = any(v in [saju_data.get('year_ji'), saju_data.get('month_ji'), saju_data.get('day_ji'), saju_data.get('hour_ji')] for v in vaults)
 
    advanced_flags = {
        "bokgeum_active": is_bokgeum,
        "vault_active": has_vault,
        "warning_message": "⚠️ [시공간 경고]: 복음 및 묘고 합화 파동에 따른 에너지 고갈 또는 신체 임계점 주의" if (is_bokgeum and has_vault) else "정상 시공간 흐름"
    }
 
    return None, None, advanced_flags

def analyze_spacetime_distortion_and_fukim(bazi_dict):
    branches = [bazi_dict.get('year_j'), bazi_dict.get('month_j'), bazi_dict.get('day_j'), bazi_dict.get('time_j')]
 
    results = {"distortion_score": 0, "fact_summary_text": []}
 
    wonjin_map = [('辰', '亥'), ('巳', '戌'), ('寅', '未'), ('子', '未'), ('丑', '午'), ('卯', '申')]
    for b1, b2 in wonjin_map:
        if (b1 in branches) and (b2 in branches):
            results["fact_summary_text"].append(f"[{b1}·{b2} 원진귀문 감지]: 시공간 파동의 꼬임 및 감정 정체.")
 
    results["summary_output"] = "\n".join(results["fact_summary_text"]) if results["fact_summary_text"] else "정순한 흐름."
    return results

def analyze_jijanggan_spacetime_dynamics(bazi_dict):
    branches = [bazi_dict.get('year_j'), bazi_dict.get('month_j'), bazi_dict.get('day_j'), bazi_dict.get('time_j')]
    results = {"fact_summary_text": []}
 
    if ('子' in branches) and ('丑' in branches):
        results["fact_summary_text"].append("[子·丑 탕화 파동 감지]: 가스/화재 사고 및 답답한 심리적 압박 주의.")
    if ('卯' in branches) and ('戌' in branches):
        results["fact_summary_text"].append("[卯·戌 합 파동 감지]: 아궁이 물상 및 희생/유흥 관련 파동.")
    if ('辰' in branches) and ('酉' in branches):
        results["fact_summary_text"].append("[辰·酉 합 파동 감지]: 자산 뻥튀기 대발 및 관재구설 주의.")
    if ('巳' in branches) and ('申' in branches):
        results["fact_summary_text"].append("[巳·申 합형 파동 감지]: 기계, 촬영 장비 물상 및 교통사고 리스크.")
 
    results["summary_output"] = "\n".join(results["fact_summary_text"]) if results["fact_summary_text"] else "특이 지장간 파동 없음."
    return results

def analyze_cosmic_gravity_and_samhyeong_patterns(bazi_dict):
    stems = [bazi_dict.get('year_g'), bazi_dict.get('month_g'), bazi_dict.get('day_g'), bazi_dict.get('time_g')]
    branches = [bazi_dict.get('year_j'), bazi_dict.get('month_j'), bazi_dict.get('day_j'), bazi_dict.get('time_j')]
 
    results = {"fact_summary_text": []}
    has_ding = ('丁' in stems) or ('午' in branches) or ('未' in branches)
    has_gui = ('癸' in stems) or ('子' in branches)
 
    if has_ding and has_gui:
        results["fact_summary_text"].append("[丁·癸 중력/척력 조절 파동 감지]: 고도의 이성적 조율 능력 및 사법/기획적 적성.")
 
    earth_count = sum(1 for b in branches if b in ['辰', '戌', '丑', '未'])
    if earth_count >= 2:
        results["fact_summary_text"].append(f"[토(土) 영역 확장 파동]: 부동산/토지 집착 및 영역 확장 욕구.")
 
    samhyeong_set = {'寅', '巳', '申'}
    if len(samhyeong_set.intersection(set(branches))) >= 2:
        results["fact_summary_text"].append("[寅巳申 형/충 파동 감지]: 수술, 교통사고, 관재구설 리스크 주의.")
 
    results["summary_output"] = "\n".join(results["fact_summary_text"]) if results["fact_summary_text"] else "시공간 특이 파동 없음."
    return results


# ==============================================================================
# PART 3. [2-x 테마별 상담] 2-1 재물 · 2-2 연애 · 2-3 진학 · 2-4 직업 · 2-5 건강 · 2-6 이사 · 2-7 개업
# ==============================================================================

# ---- 3-A. [2-1 재물운] ----

def get_jaeda_sinyak_fact(counts, mb, ds, db=None, mg=None):
    """재물 감당력 사실문: 신강·신약 + 재성 개수 → 재다신약/신약재약/신강재약/신강재왕 등 유형과 비겁탈재 여부."""
    dm = get_color(ds)
    if not dm or dm not in _OHAENG_CYCLE:
        return "일간 오행을 알 수 없어 재물 감당력 판정을 생략합니다."
    strength, raw_support, raw_drain, support, drain, _n1, _n2 = _judge_strength(counts, mb, ds, db, mg)
    jae = _oh_controls(dm)
    jae_cnt = counts.get(jae, 0)
    bigeop = max(0, counts.get(dm, 0) - 1)
    inseong = counts.get(_oh_prev(dm), 0)
    siksang = counts.get(_oh_next(dm), 0)
    if jae_cnt >= 3:
        jae_lv = "많음"
    elif jae_cnt == 2:
        jae_lv = "보통"
    else:
        jae_lv = "약함"
    if jae_cnt == 0:
        kind = f"재성 없음({strength}) - 재물을 직접 쥐는 기운이 원국에 없어 활동·관계로 재물을 만드는 구조"
    elif jae_lv == "많음" and strength == "신약":
        kind = "재다신약 - 재물 기운은 많으나 일간의 힘이 모자라 감당하기 벅찬 구조(무리한 확장 주의, 인성·비겁 보강이 도움)"
    elif jae_lv == "많음" and strength == "신강":
        kind = "신강재왕 - 재물 기운도 많고 일간도 힘이 있어 재물을 감당할 수 있는 구조"
    elif jae_lv == "많음":
        kind = "재성 많음, 중화 - 재물 기운과 일간의 힘이 팽팽한 구조"
    elif strength == "신강":
        kind = "신강재약 - 일간의 힘은 충분하나 재물 기운이 약해, 식상(재능·활동)으로 재물을 만들어야 하는 구조"
    elif strength == "신약":
        kind = "신약재약 - 재물 기운도 약하고 일간의 힘도 모자라, 무리한 확장보다 힘을 채우며 지키는 편이 맞는 구조"
    else:
        kind = "재성 약함, 중화 - 재물 기운은 약하나 일간의 힘은 균형을 이룬 구조"
    notes = []
    if bigeop > jae_cnt:
        notes.append(f"비겁({bigeop}개)이 재성({jae_cnt}개)보다 많아 재물을 나누거나 새기 쉬운 구조(비겁탈재 경향)")
    if siksang >= 1 and jae_cnt >= 1:
        notes.append("식상이 있어 버는 재능이 재물로 이어지는 길이 있음")
    return (f"[재물 감당력] 일간({ds}, {dm}) {strength}(지원 {support} vs 소모 {drain}), "
            f"재성({jae}) {jae_cnt}개({jae_lv}), 비겁 {bigeop}개, 인성 {inseong}개, 식상 {siksang}개 → 유형: {kind}"
            + (" / " + " / ".join(notes) if notes else ""))

def get_jaeseong_status_fact_str(ds_hanja, gans, jjis, yb, year_gongmang_sipseong, day_gongmang_sipseong, curr_samjae):
    """재물운 종합 팩트: 재성(정재·편재)의 궁위, 십이운성, 십이신살, 공망, 삼재 여부를 한 번에 산출."""
    palace_names = {0: "시주", 1: "일주", 2: "월주", 3: "년주"}
    parts = []
    for idx in range(4):
        g, j = gans[idx], jjis[idx]
        for label, char in [("천간", g), ("지지", j)]:
            ss = get_ss(ds_hanja, char)
            if ss in ("정재", "편재"):
                unsung = get_unsung(ds_hanja, j)
                shinsal = get_12_shinsal(yb, j)
                parts.append(f"{palace_names[idx]}({label} {char}, {ss}): 십이운성={unsung}, 십이신살={shinsal}")

    result = " / ".join(parts) if parts else "원국에 재성(정재·편재) 없음"

    gongmang_notes = []
    if day_gongmang_sipseong in ("정재", "편재"):
        gongmang_notes.append("일지공망이 재성 공망")
    if gongmang_notes:
        result += " / " + ", ".join(gongmang_notes)

    result += f" / 삼재 여부: {curr_samjae}"
    return result

def get_vault_timing_fact_str(ds, jjis, gans, curr_year, dw_j, sewun_j, wolun_j, gender="남성", dw_by_year=None, birth_year=None, lifetime=False, life_from_age=20, life_to_age=80):
    """창고(辰戌丑未) 개고·입고 사실문 — 안태옥 박사 이론(일지 기준, 삼형은 연지 제외).
    jjis=[년지,월지,일지,시지], gans=[년간,월간,일간,시간]"""
    # 한글로 넘어와도 한자로 맞춤 (천간과 지지는 한글 '신'이 겹치므로 따로 변환)
    _G = {'갑': '甲', '을': '乙', '병': '丙', '정': '丁', '무': '戊',
          '기': '己', '경': '庚', '신': '辛', '임': '壬', '계': '癸'}
    _J = {'자': '子', '축': '丑', '인': '寅', '묘': '卯', '진': '辰', '사': '巳',
          '오': '午', '미': '未', '신': '申', '유': '酉', '술': '戌', '해': '亥'}
    _g = lambda x: _G.get(x, x)
    _j = lambda x: _J.get(x, x)
    ds = _g(ds)
    gans = [_g(x) for x in gans]
    jjis = [_j(x) for x in jjis]
    dw_j, sewun_j, wolun_j = _j(dw_j), _j(sewun_j), _j(wolun_j)
    yj, mj, dj, hj = (list(jjis) + ['-'] * 4)[:4]

    VNAME = {'辰': '水庫', '戌': '火庫', '丑': '金庫', '未': '木庫'}
    JJG = {'辰': ['乙', '癸', '戊'], '戌': ['辛', '丁', '戊'],
           '丑': ['癸', '辛', '己'], '未': ['丁', '乙', '己']}
    EL = {'甲': '木', '乙': '木', '丙': '火', '丁': '火', '戊': '土',
          '己': '土', '庚': '金', '辛': '金', '壬': '水', '癸': '水'}
    CHUNG = {'辰': '戌', '戌': '辰', '丑': '未', '未': '丑'}
    HYUNG = {'丑': ['戌', '未'], '戌': ['丑', '未'], '未': ['丑', '戌']}
    SAMHYUNG = {'丑', '戌', '未'}
    MONTH_OF = {'寅': '양력 2월', '卯': '양력 3월', '辰': '양력 4월', '巳': '양력 5월',
                '午': '양력 6월', '未': '양력 7월', '申': '양력 8월', '酉': '양력 9월',
                '戌': '양력 10월', '亥': '양력 11월', '子': '양력 12월', '丑': '양력 1월'}

    def _yuk(grp):
        m = {'비겁': '형제·동료', '식상': '재능·표현', '재성': '재물', '관성': '직장·명예', '인성': '어머니·학업'}
        if gender == "남성":
            m['재성'] = '재물·아내'
            m['관성'] = '직장·명예·자식'
        else:
            m['재성'] = '재물·아버지'
            m['관성'] = '직장·명예·남편'
            m['식상'] = '재능·자식'
        return m.get(grp, grp)

    # 대상 선정(책 기준): 충은 일지 확실·월지/시지 약하게(연지 제외), 형(삼형)은 일지가 축술미면 일지, 아니면 월지·시지(연지 제외)
    targets = {}
    for p, b in (('일지', dj), ('월지', mj), ('시지', hj)):
        if b in VNAME:
            targets.setdefault((p, b), set()).add('충')
    if dj in HYUNG:
        targets.setdefault(('일지', dj), set()).add('형')
    else:
        for p, b in (('월지', mj), ('시지', hj)):
            if b in HYUNG:
                targets.setdefault((p, b), set()).add('형')

    head = "[창고 개고·입고 시기 — 일지 창고는 확실, 월지·시지 창고는 약하게 참고, 연지는 제외]"
    foot = ("※원칙: 충·형이 없으면 입고도 개고도 일어나지 않음. 대운은 방향을 암시하고 세운·월운이 겹칠 때 실행됨. "
            "천간에 이미 드러난 기운은 열릴 때 창고로 들어가고(입고, 불리), 천간에 없이 숨은 기운은 열릴 때 밖으로 나옴(개고). "
            "재성 창고의 개고는 대체로 길하고, 그 밖의 육친 창고의 입고·입묘는 흉화를 암시함.")
    if not targets:
        why = "일지·월지·시지에 창고(辰戌丑未)가 없어 개고·입고는 해당 없음."
        return head + "\n" + why

    lines = []
    year_map = {}
    for (pos, b), modes in targets.items():
        enter, out = [], []
        for s in JJG[b]:
            ss = get_ss(ds, s)
            tag = f"{s}({ss}·{_yuk(get_group_ss(ss))})"
            if any(EL.get(x) == EL[s] for x in gans):
                enter.append(tag)
            else:
                out.append(tag)

        strength = "확실" if (pos == '일지' or modes == {'형'}) else ("충은 약하게(참고만), 삼형은 확실" if '형' in modes else "약하게(참고만)")
        _others = [v for k, v in (('일지', dj), ('월지', mj), ('시지', hj)) if k != pos]

        opens = []
        if '충' in modes:
            opens.append(f"{CHUNG[b]}(충)")
        if '형' in modes:
            opens.append("丑·戌·未 세 글자가 모두 갖춰져 삼형이 완성될 때")
        if '충' in modes:
            tend = "辰戌충은 흉화가 가중되는 경향" if b in ('辰', '戌') else "丑未충은 발복이 상승하는 경향"
        else:
            tend = "충이 아니라 삼형 조건이며, 세 글자 중 하나만으로는 열리지 않음"

        won = ""
        if '충' in modes and CHUNG[b] in _others:
            won = f" 원국에 이미 {CHUNG[b]}가 있어 원국지지충 상태이며 해당 글자가 다시 들어오는 운에 충발함."
        if '형' in modes and SAMHYUNG <= set(jjis):
            won += " 원국에 이미 丑·戌·未 세 글자가 모두 있어 삼형이 갖춰진 상태이며, 이 창고와 다른 글자(丑·戌·未)가 행운에서 들어올 때마다 창고가 다시 흔들려 열림."

        hits = []
        _y0, _y1 = curr_year, curr_year + 9
        if lifetime and dw_by_year:
            _y0, _y1 = min(dw_by_year), max(dw_by_year)
            if birth_year:
                _y0 = max(_y0, birth_year + life_from_age - 1)
                _y1 = min(_y1, birth_year + life_to_age - 1)
        for y in range(_y0, _y1 + 1):
            br = _j(JI[(y - 1984) % 12])
            why = None
            if '충' in modes and br == CHUNG[b]:
                why = f"{b}{br}충"
            elif '형' in modes and br in HYUNG[b] and SAMHYUNG <= (set(jjis) | {_j((dw_by_year or {}).get(y, dw_j)), br}):
                why = "축술미 삼형 성립"
            if why:
                hits.append(f"{y}년({str(y - birth_year + 1) + '세, ' if (lifetime and birth_year) else ''}{'지난 해, ' if y < curr_year else ''}{br}, {why}, 절기상 {br}월 즉 {MONTH_OF[br]} 무렵에 실행)")
                year_map.setdefault((y, br), []).append(f"{pos} {b}")

        now = []
        for nm, v in (("현재 대운", dw_j), ("올해 세운", sewun_j), ("이번 달 월운", wolun_j)):
            if '충' in modes and v == CHUNG[b]:
                now.append(f"{nm} {v}: {b}{v}충")
            elif '형' in modes and v in HYUNG[b] and SAMHYUNG <= (set(jjis) | {dw_j, sewun_j, v}):
                now.append(f"{nm} {v}: 축술미 삼형 성립")

        lines.append(
            f"- {pos} {b}({VNAME[b]}, 판정방식: {'·'.join(sorted(modes))}, 강도: {strength}): "
            f"창고 안 지장간 중 천간에 이미 드러난 기운(열리면 입고) = {', '.join(enter) if enter else '없음'} / "
            f"천간에 없이 숨어 있는 기운(열리면 개고) = {', '.join(out) if out else '없음'}. "
            f"여는 글자: {', '.join(opens)} ({tend}).{won} "
            f"{'평생 열리는 해(지난 해 포함)' if lifetime else '앞으로 10년 중 열리는 해'}: {'; '.join(hits) if hits else '없음'}. "
            f"지금 상태: {', '.join(now) if now else '해당 없음'}"
        )
    summ = []
    for (y, br), ps in sorted(year_map.items()):
        summ.append(f"{y}년({br}): " + (f"{ps[0]} 창고 하나만 열림" if len(ps) == 1 else " 와 ".join(ps) + " 두 창고가 함께 열림"))
    ysum = ("\n[연도별 정리 — 이 정리에 적히지 않은 창고는 그 해에 열리지 않음] " + " / ".join(summ)) if summ else ""
    return head + "\n" + "\n".join(lines) + ysum + "\n" + foot

def analyze_super_wealth_patterns(bazi_dict):
    yg, yj = bazi_dict.get('year_g'), bazi_dict.get('year_j')
    mg, mj = bazi_dict.get('month_g'), bazi_dict.get('month_j')
    dg, dj = bazi_dict.get('day_g'), bazi_dict.get('day_j')
    hg, hj = bazi_dict.get('time_g'), bazi_dict.get('time_j')
 
    stems = [yg, mg, dg, hg]
    branches = [yj, mj, dj, hj]
 
    results = {
        "yi_bing_geng_flag": False,
        "ding_xin_ren_flag": False,
        "you_chou_chen_flag": False,
        "myogo_treasure_flag": False,
        "wealth_power_score": 0,
        "fact_summary_text": []
    }
 
    has_yi = ('乙' in stems) or ('卯' in branches) or ('辰' in branches) or ('未' in branches)
    has_bing = ('丙' in stems) or ('巳' in branches) or ('午' in branches)
    has_geng = ('庚' in stems) or ('申' in branches)
 
    if has_yi and has_bing and has_geng:
        results["yi_bing_geng_flag"] = True
        results["wealth_power_score"] += 35
        results["fact_summary_text"].append("[乙·丙·庚 삼자조합 감지]: 대형 사업/거부 파동.")
 
    has_ding = ('丁' in stems) or ('午' in branches) or ('未' in branches)
    has_xin = ('辛' in stems) or ('酉' in branches)
    has_ren = ('壬' in stems) or ('亥' in branches) or ('子' in branches)
 
    if has_ding and has_xin and has_ren:
        results["ding_xin_ren_flag"] = True
        results["wealth_power_score"] += 40
        results["fact_summary_text"].append("[丁·辛·壬 삼자조합 감지]: 자산 가열 후 단기 대발/돈벼락 파동.")
 
    if ('酉' in branches) and ('丑' in branches) and ('辰' in branches):
        results["you_chou_chen_flag"] = True
        results["wealth_power_score"] += 25
        results["fact_summary_text"].append("[酉·丑·辰 삼자조합 감지]: 한탕/부동산 재개발 뻥튀기 파동.")
 
    earth_count = sum(1 for b in branches if b in ['辰', '戌', '丑', '未'])
    if earth_count >= 2:
        results["myogo_treasure_flag"] = True
        results["wealth_power_score"] += (earth_count * 10)
        _vault_info = {
            '辰': ('水庫', '癸', '戌(辰戌충)'),
            '戌': ('火庫', '丁', '辰(辰戌충)·丑 또는 未(형)'),
            '丑': ('金庫', '辛', '未(丑未충)·戌(형)'),
            '未': ('木庫', '乙', '丑(丑未충)·戌(형)'),
        }
        _pos_names = ['년지', '월지', '일지', '시지']
        _vault_desc = []
        for _i, _b in enumerate(branches):
            if _b in _vault_info:
                _vname, _rep_gan, _trigger = _vault_info[_b]
                _grp = get_group_ss(get_ss(dg, _rep_gan)) if dg else "-"
                _vault_desc.append(f"{_pos_names[_i]} {_b}({_vname}, 일간 기준 {_grp}의 창고)")
        results["fact_summary_text"].append(
            f"[창고 글자 {earth_count}개 보유]: " + " / ".join(_vault_desc) +
            ". (창고가 열리거나 갇히는 판정과 시기는 별도의 '창고 개고·입고' 사실문에서만 확인할 것)"
        )
 
    results["summary_output"] = "\n".join(results["fact_summary_text"]) if results["fact_summary_text"] else "일반 재물 흐름."
    return results

def analyze_zishui_jiapja_and_gapwood_patterns(bazi_dict):
    yg, yj = bazi_dict.get('year_g'), bazi_dict.get('year_j')
    mg, mj = bazi_dict.get('month_g'), bazi_dict.get('month_j')
    dg, dj = bazi_dict.get('day_g'), bazi_dict.get('day_j')
    hg, hj = bazi_dict.get('time_g'), bazi_dict.get('time_j')
 
    stems = [yg, mg, dg, hg]
    branches = [yj, mj, dj, hj]
 
    results = {"special_risk_score": 0, "fact_summary_text": []}
 
    if ('子' in branches) and ('酉' in branches):
        results["fact_summary_text"].append("[酉·子 破 파동 감지]: 씨종자 가치 변질 및 한탕주의 리스크.")
    if ('子' in branches) and ('卯' in branches):
        results["fact_summary_text"].append("[子·卯 刑 파동 감지]: 성적 강박, 자궁/비뇨기 질환 주의.")
    if ('子' in branches) and ('丑' in branches) and ('卯' in branches):
        results["fact_summary_text"].append("[지지 夾字(협자) 비틀림 감지]: 卯木 생기 강제 압박 및 신체 정체.")
 
    has_gap = ('甲' in stems) or ('寅' in branches)
    has_ren = ('壬' in stems) or ('亥' in branches)
    has_bing = ('丙' in stems) or ('巳' in branches)
    has_gui = ('癸' in stems) or ('子' in branches)
    has_mu = ('戊' in stems) or ('辰' in branches) or ('戌' in branches)
 
    if has_gap and has_ren and has_bing:
        results["fact_summary_text"].append("[壬·甲·丙 삼자조합 감지]: 대기만성형 거부 및 고위공직 파동.")
    if has_gap and has_gui and has_mu:
        results["fact_summary_text"].append("[癸·甲·戊 삼자조합 감지]: 폭력, 구타, 수술, 관재구설 주의.")
 
    results["summary_output"] = "\n".join(results["fact_summary_text"]) if results["fact_summary_text"] else "특이 파동 없음."
    return results


# ---- 3-B. [2-2 연애운] (3-1 궁합과 공용) ----

def analyze_love_and_marriage_patterns(bazi_dict):
    yg, yj = bazi_dict.get('year_g'), bazi_dict.get('year_j')
    mg, mj = bazi_dict.get('month_g'), bazi_dict.get('month_j')
    dg, dj = bazi_dict.get('day_g'), bazi_dict.get('day_j')
    hg, hj = bazi_dict.get('time_g'), bazi_dict.get('time_j')
 
    branches = [yj, mj, dj, hj]
    results = {"love_risk_score": 0, "fact_summary_text": []}
 
    if branches.count(dj) >= 2:
        results["fact_summary_text"].append(f"[쌍복음(雙伏吟) 경고]: 배우자 궁({dj}) 중첩으로 애정 불안정 및 이별 리스크.")
    if ('酉' in branches) and ('子' in branches) and ('丑' in branches):
        results["fact_summary_text"].append("[酉·子·丑 삼자조합 감지]: 한탕주의, 강압적 인연 및 정서적 폭발 주의.")
    if ('子' in branches) and ('卯' in branches) and ('辰' in branches):
        results["fact_summary_text"].append("[子·卯·辰 삼자조합 감지]: 불임, 자궁 질환, 자식 인연 박약 파동.")
    if ('卯' in branches) and ('戌' in branches):
        results["fact_summary_text"].append("[卯·戌 합(合) 파동 감지]: 서로 끌리는 합이 있어 인연이 가까워지기 쉬운 구조. 상대의 나이나 혼인 상태 등은 사주만으로 단정하지 말 것.")
    if dj == '戌':
        results["fact_summary_text"].append("[일지 戌土 배우자궁 감지]: 배우자궁이 불의 기운을 갈무리하는 마감의 땅이라, 부부 사이에 열정이 겉으로 드러나기보다 안으로 갈무리되어 표현이 조심스럽거나 서로 온도 차가 생기기 쉬운 구조. 배우자의 건강·성 기능 등은 사주만으로 단정하지 말 것.")
 
    results["summary_output"] = "\n".join(results["fact_summary_text"]) if results["fact_summary_text"] else "특이 애정 리스크 없음."
    return results


_SAMHAP_TRIOS = [{'亥','卯','未'}, {'寅','午','戌'}, {'申','子','辰'}, {'巳','酉','丑'}]
_BANGHAP_TRIOS = [{'寅','卯','辰'}, {'巳','午','未'}, {'申','酉','戌'}, {'亥','子','丑'}]

def _has_complete_hap(jj, dj):
    """한 사람의 지지 네 글자 안에서 삼합·방합이 세 글자 모두 모였고, 그 안에 일지(dj)가 들어 있으면 True"""
    s = set(jj)
    for trio in _SAMHAP_TRIOS + _BANGHAP_TRIOS:
        if trio <= s and dj in trio:
            return True
    return False

def get_spouse_extra_flags(g, j, gender):
    """각자 사주의 배우자궁 그릇에 영향을 주는 추가 요소(복음·卯戌합·재성/관성 부재와 쏠림).
    g, j 는 [년, 월, 일, 시] 순서. 반환: [(감점, 사실문), ...] — 점수와 풀이 글이 같은 기준을 씁니다."""
    out = []
    try:
        jj = [_to_hanja_ji(x) for x in j]
        dj = jj[2] if len(jj) > 2 else ""
        if dj and dj in JI and jj.count(dj) >= 2:
            out.append((1, f"배우자궁({dj})과 같은 글자가 사주 안에서 반복되어(복음) 인연이 겹치고 불안정해지기 쉬움"))
        if '卯' in jj and '戌' in jj:
            out.append((0.5, "사주 안에 卯와 戌이 함께 있어 서로 끌리는 합 파동이 있음(상대의 나이나 혼인 상태 등은 사주만으로 단정하지 말 것)"))
        chars = [c for c in (list(g) + list(j)) if c and str(c).strip() not in ("", "?", "-")]
        if len(chars) >= 8:   # 여덟 글자가 모두 있을 때만 판단
            dg = _to_hanja(g[2])
            cnt = {'비겁': 0, '식상': 0, '재성': 0, '관성': 0, '인성': 0}
            for c in chars:
                grp = get_group_ss(get_ss(dg, _to_hanja(c)))
                if grp in cnt:
                    cnt[grp] += 1
            if gender == "남성":
                if cnt['재성'] == 0: out.append((1, "사주에 재성(아내별)이 보이지 않아 배우자 인연을 붙잡기 어려운 구조"))
                if cnt['비겁'] >= 4: out.append((1, "비겁이 4개 이상 몰려 경쟁·분산의 기운이 강해 배우자와 재물을 두고 다툼 소지"))
            else:
                if cnt['관성'] == 0: out.append((1, "사주에 관성(남편별)이 보이지 않아 배우자 인연을 붙잡기 어려운 구조"))
                if cnt['관성'] >= 4: out.append((1, "관성이 4개 이상 몰려 부담과 압박을 크게 느끼기 쉬운 구조"))
                if cnt['식상'] >= 4: out.append((1, "식상이 4개 이상 몰려 주관이 강해 남편별을 누르기 쉬운 구조"))
    except Exception:
        pass
    return out


def get_spouse_palace_facts(ds, gans, jjis, gender):
    """
    배우자궁(일지)의 안정성 팩트 문자열을 만듭니다. (gans, jjis 는 [시, 일, 월, 년] 순서)
    - 일지와 월지·년지·시지의 합충형파해, 일지의 십성(배우자별 유무), 일지 공망, 고신·과숙을 종합합니다.
    - 결과는 AI 에게 전달하는 '팩트'이며, 문장 안의 전문 용어는 AI 가 일상어로 풀어 쓰게 되어 있습니다.
    """
    ds = _to_hanja(ds)
    gans = [_to_hanja(g) for g in gans]
    jjis = [_to_hanja_ji(j) for j in jjis]
    if len(jjis) < 4 or not jjis[1] or jjis[1] not in JI:
        return "배우자궁 판정에 필요한 일지 정보가 부족함"
    dj = jjis[1]
    others = [("월지", jjis[2]), ("년지", jjis[3]), ("시지", jjis[0])]
    bad, good = [], []
    for nm, j in others:
        if not j or j not in JI:
            continue
        rel = get_ji_rel_set(dj, j)
        if rel == "-":
            continue
        tags = [x.strip() for x in rel.split(",")]
        neg = [t for t in tags if t in ("충", "형", "원진", "파", "해", "귀문")]
        pos = [t for t in tags if t in ("육합", "반합", "방합", "방합(미완)")]
        _MEAN = {"충": "서로 부딪힘", "형": "서로 어긋나 틀어짐", "원진": "끌리면서도 서운함이 쌓이는 어긋남(애증)", "귀문": "마음이 예민해져 생각이 꼬이기 쉬움",
                 "파": "서로 깨지듯 흔들림", "해": "서로 엇나감", "육합": "서로 당겨 묶임", "반합": "서로 당겨 힘을 모음", "방합": "같은 기운으로 이어짐", "방합(미완)": "같은 기운으로 이어짐"}
        if neg: bad.append(f"일지({dj})–{nm}({j}): {'·'.join(neg)}[{' / '.join(_MEAN[t] for t in neg)}]")
        if pos: good.append(f"일지({dj})–{nm}({j}): {'·'.join(pos)}[{' / '.join(_MEAN[t] for t in pos)}]")

    is_male = (gender == "남성")
    ss = get_ss(ds, dj)
    if is_male:
        if ss in ("정재", "편재"): good.append(f"배우자궁에 아내별({ss})이 있어 인연이 직접적임")
        elif ss in ("비견", "겁재"): bad.append(f"배우자궁에 경쟁·분산의 기운({ss})이 앉아 재물·배우자 문제로 다툼 소지")
    else:
        if ss in ("정관", "편관"): good.append(f"배우자궁에 남편별({ss})이 있어 인연이 직접적임")
        elif ss in ("상관", "식신"): bad.append(f"배우자궁에 남편별을 누르는 기운({ss})이 앉아 주관이 강해질 수 있음")

    # 고신·과숙
    try:
        gg_ji, gg_label = get_goshin_gwasook_ji(dj, gender)
        if gg_ji and gg_ji in jjis and gg_ji != dj:
            bad.append(f"{gg_label}({gg_ji})이 원국에 있어 외로움을 느끼기 쉬운 기운")
    except Exception:
        pass

    # 복음·卯戌합·십성 쏠림/부재 (점수와 같은 기준)
    try:
        for _pen, _txt in get_spouse_extra_flags([gans[3], gans[2], gans[1], gans[0]], [jjis[3], jjis[2], jjis[1], jjis[0]], gender):
            bad.append(_txt)
    except Exception:
        pass
    if not bad and not good:
        return "배우자궁(일지)이 다른 지지와 특별한 합충 없이 비교적 안정적인 흐름"

    parts = []
    if bad: parts.append("흔들릴 수 있는 요소: " + "; ".join(bad))
    if good: parts.append("받쳐주는 요소: " + "; ".join(good))
    verdict = "배우자궁이 흔들리기 쉬운 구조" if len(bad) >= 2 else ("배우자궁에 약간의 주의가 필요한 구조" if bad else "배우자궁이 비교적 안정적인 구조")
    return f"[{verdict}] " + " / ".join(parts)
def get_love_shinsal_risk_facts(gans, jjis, gender):
    """연애·이성 문제와 관련된 신살(홍염·음욕·도화·간여지동·고란 등)이 어느 기둥에 있는지 AI 용 팩트 문자열로 만듭니다.
    gans, jjis : [시, 일, 월, 년] 순서"""
    LOVE = ["홍염살", "음욕살", "도화살", "나체도화", "간여지동", "고란살", "의처의부", "남연살", "여연살", "비인살", "원진", "귀문"]
    pillar_names = ["시주", "일주", "월주", "년주"]
    found = []
    gans = [_to_hanja(g) for g in gans]
    jjis = [_to_hanja_ji(j) for j in jjis]
    try:
        for i in range(4):
            tags = [re.sub(r"<[^>]+>", "", x).strip() for x in get_general_shinsal_filtered(i, gans, jjis, gender)]
            hit = [t for t in tags if any(k in t for k in LOVE)]
            if hit:
                found.append(f"{pillar_names[i]}: " + ", ".join(dict.fromkeys(hit)))
    except Exception:
        return "연애 관련 신살 판정 정보 없음"
    if not found:
        return "연애·이성 문제와 관련해 특별히 두드러진 신살 없음"
    return "연애 관련 신살 분포 — " + " / ".join(found)


# ---- 3-C. [2-3 진학운] [2-4 직업운] : 전용 계산 함수 없음 (PART 1·2 공통 함수 사용) ----


# ---- 3-D. [2-5 건강운] 침식 4D · 종양 · 인지기능 · 식상 과다 ----

def analyze_health_erosion_4d(saju_data, daewun_list, sewun_10_list, curr_year):
    won_guk_ji = saju_data.get('ji', [])
    current_dw_ji = saju_data.get('current_dw_ji', '')
    current_sewun_ji = saju_data.get('current_sewun_ji', '')
 
    has_dry_earth = any(ji in won_guk_ji for ji in ['未', '戌'])
    has_water = any(ji in won_guk_ji for ji in ['亥', '子'])
    if has_dry_earth and has_water:
        fact_1_wonguk = "원국 내 조열한 흙(未·戌)이 생명수(亥·子)를 곁에서 말리는 구조적 취약성 내재."
    else:
        fact_1_wonguk = "원국 자체의 수기(水氣) 고갈 위험은 적으나, 대운/세운의 흐름에 따른 대비 필요."
 
    danger_dw_periods = []
    for idx, dw in enumerate(daewun_list):
        dw_ji = dw.get('j_hangul', '')
        if dw_ji in ['未', '戌', '午', '巳']:
            if idx < 3: period = "초년"
            elif idx < 6: period = "중년"
            else: period = "말년"
            dw_gan = dw.get('c_hangul', '')
            danger_dw_periods.append(f"{period}({dw_gan}{dw_ji}대운)")
 
    if danger_dw_periods:
        periods_str = ", ".join(list(dict.fromkeys(danger_dw_periods)))
        fact_2_daewun = f"생애 주기 중 {periods_str} 시기에 열기가 가중되며 선천적 조토극수 파동이 크게 증폭되는 거시적 변곡점 형성."
    else:
        fact_2_daewun = "평생 대운의 궤적에서 극심한 한난조습의 쏠림은 방어되고 있는 평온한 흐름."
 
    danger_years = []
    for sewun in sewun_10_list:
        year = sewun.get('year')
        sw_ji = sewun.get('ji', '')
        combined_ji = won_guk_ji + [current_dw_ji, sw_ji]
        if '未' in combined_ji and '戌' in combined_ji:
            danger_years.append(f"{year}년")
 
    if danger_years:
        fact_3_10years = f"현재 대운 내에서 향후 {', '.join(danger_years)}에 수기(水氣)가 심각하게 고갈 및 협자 압박이 가중되는 최대 주의 구간 도래."
    else:
        fact_3_10years = "향후 10년 내에 치명적인 조토극수 및 협자 압박 변곡점은 감지되지 않음."
 
    combined_curr = won_guk_ji + [current_dw_ji, current_sewun_ji]
    if '未' in combined_curr or '戌' in combined_curr or '午' in combined_curr:
        fact_4_current = f"당장 올해({curr_year}년)는 조열한 기운이 가세하여 만성 피로와 대사/신경계 무리가 현실화되기 쉬운 시점. 즉각적인 섭생 관리 요망."
    else:
        fact_4_current = f"올해({curr_year}년)는 조토극수 침식 파동의 직접적인 타격권에서 한 걸음 비껴가 있는 회복과 유지의 구간."
 
    return f"[1. 선천 원국]: {fact_1_wonguk}\n[2. 평생 궤적]: {fact_2_daewun}\n[3. 향후 10년]: {fact_3_10years}\n[4. 당장 올해]: {fact_4_current}"

def analyze_tumor_risk_facts(gans, jjis, daewun_list, sewun_10_list, curr_year, current_dw_j):
    """
    gans, jjis: [시(hour), 일(day), 월(month), 년(year)] 순서의 4글자 리스트.
    종괴(積聚)/암 관련 명리 파동을 4단계(원국/평생궤적/10년/올해)로 판정.
    """
    gans_h = [_to_hanja(g) for g in gans]
    jjis_h = [_to_hanja(j) for j in jjis]

    ilju = f"{gans_h[1]}{jjis_h[1]}"   # 일간+일지 (index 1 = 일)
    all_ganji = [f"{g}{j}" for g, j in zip(gans_h, jjis_h)]

    has_goegang = ilju in GOEGANG_ILJU
    has_baekho = any(gj in BAEKHO_GANJI for gj in all_ganji)

    if has_goegang or has_baekho:
        names = [n for n, flag in [("괴강살", has_goegang), ("백호대살", has_baekho)] if flag]
        fact_1 = f"원국에 {'·'.join(names)}이 존재하여, 응어리진 기운이 신체 특정 부위에 정체·축적되기 쉬운 체질적 취약성 내재."
    else:
        fact_1 = "원국 자체에 강한 응어리(종괴) 파동은 없으나, 대운/세운의 묘고 입고 흐름은 정기적으로 점검할 필요."

    danger_dw_periods = []
    for idx, dw in enumerate(daewun_list):
        dw_ji_h = _to_hanja(dw.get('j_hangul', ''))
        if any('입고' in v for v in check_vault_status(gans_h, jjis_h, dw_ji_h)):
            period = "초년" if idx < 3 else ("중년" if idx < 6 else "말년")
            danger_dw_periods.append(f"{period}({dw.get('c_hangul','')}{dw.get('j_hangul','')}대운)")

    if danger_dw_periods:
        fact_2 = f"생애 주기 중 {', '.join(dict.fromkeys(danger_dw_periods))} 시기에 묘고가 풀리지 않고 뭉치는 흐름이 반복되니, 이 시기 정기 건강검진이 특히 중요."
    else:
        fact_2 = "평생 대운의 궤적에서 묘고가 계속 입고만 되는 정체 흐름은 뚜렷하지 않은 안정적 구간."

    danger_years = []
    for sewun in sewun_10_list:
        sw_ji_h = _to_hanja(sewun.get('ji', ''))
        if any('입고' in v for v in check_vault_status(gans_h, jjis_h, sw_ji_h)):
            danger_years.append(f"{sewun.get('year')}년")

    if danger_years:
        fact_3 = f"현재 대운 내에서 향후 {', '.join(danger_years)}에 묘고 입고가 겹치니 이 시기 정밀 검진을 권장."
    else:
        fact_3 = "향후 10년 내에 뚜렷한 묘고 입고·정체 변곡점은 감지되지 않음."

    curr_dw_ji_h = _to_hanja(current_dw_j) if current_dw_j else ''
    is_danger_now = curr_dw_ji_h and any('입고' in v for v in check_vault_status(gans_h, jjis_h, curr_dw_ji_h))
    fact_4 = (f"당장 올해({curr_year}년)는 묘고 입고 기운이 작용해 몸 안에 정체된 것이 쌓이기 쉬운 시점. 정기 검진과 순환 관리 요망."
              if is_danger_now else f"올해({curr_year}년)는 묘고 입고로 인한 정체 파동에서 비교적 자유로운 구간.")

    return f"[1. 선천 원국]: {fact_1}\n[2. 평생 궤적]: {fact_2}\n[3. 향후 10년]: {fact_3}\n[4. 당장 올해]: {fact_4}"

def analyze_cognitive_decline_facts(won_guk_ji, daewun_list, sewun_10_list, curr_year, age):
    """
    水氣(전통적으로 뇌수·정신을 상징)의 고갈 여부를, 특히 말년(대략 60세 이후) 시기에 집중하여 판정.
    """
    has_water = any(ji in won_guk_ji for ji in ['亥', '子'])
    fact_1 = ("원국에 수기(水氣)가 있어 정신적 균형을 지탱하는 바탕은 갖추어져 있으나, 대운의 흐름에 따라 기복이 있을 수 있음."
              if has_water else
              "원국에 수기(水氣)를 담당하는 글자가 없어, 나이가 들수록 총명함과 정신적 균형을 지켜주는 기운이 상대적으로 약한 편.")

    danger_dw_periods = []
    for idx, dw in enumerate(daewun_list):
        if idx >= 6 and dw.get('j_hangul', '') in ['未', '戌', '午', '巳']:
            danger_dw_periods.append(f"말년({dw.get('c_hangul','')}{dw.get('j_hangul','')}대운)")

    if danger_dw_periods and age >= 55:
        fact_2 = f"{', '.join(dict.fromkeys(danger_dw_periods))} 시기에 수기가 메마르는 흐름이 겹쳐, 이 시기 인지기능과 기억력 관리에 더욱 신경 써야 할 구간."
    else:
        fact_2 = "말년 대운의 궤적에서 뚜렷한 수기 고갈 변곡점은 아직 감지되지 않음."

    danger_years = [f"{sw.get('year')}년" for sw in sewun_10_list if sw.get('ji', '') in ['未', '戌']]
    fact_3 = (f"향후 10년 중 {', '.join(danger_years)}에 수기 고갈이 가중되는 구간이 있어, 이 무렵 인지건강 검진을 권장."
              if danger_years and age >= 60 else
              "향후 10년 내에 인지기능과 직결되는 뚜렷한 수기 고갈 변곡점은 감지되지 않음.")

    fact_4 = (f"올해({curr_year}년) 기준, 신청자의 나이({age}세)를 고려할 때 인지건강에 특별히 더 신경 써야 할 민감한 시기이니 꾸준한 두뇌 활동과 정서적 안정이 중요."
              if age >= 65 else
              f"올해({curr_year}년)는 예방적 관리 차원에서 꾸준한 생활 습관을 유지하면 충분한 시기.")

    return f"[1. 선천 원국]: {fact_1}\n[2. 평생 궤적]: {fact_2}\n[3. 향후 10년]: {fact_3}\n[4. 당장 올해]: {fact_4}"

def analyze_siksang_drain_facts(counts, mb, ds, daewun_list, sewun_10_list, curr_year, current_dw_j, age, db=None, mg=None):
    """
    일간이 신약(身弱)한 상태에서 식상(食傷) 대운·세운이 겹쳐 들어와 기운이 과도하게 빠지는(설기) 시기를 판정.
    고령자는 원기 회복력이 약해 이 설기 효과가 더 크게 체감되므로 나이에 따라 경고 수위를 달리한다.
    """
    dm = get_color(ds)
    if not dm or dm not in _OHAENG_CYCLE:
        return "일간 오행을 판별할 수 없어 식상 설기 분석을 생략합니다."

    biguk, inseong = dm, _oh_prev(dm)
    siksang, jaeseong, gwanseong = _oh_next(dm), _oh_controls(dm), _oh_controlled_by(dm)

    strength = _judge_strength(counts, mb, ds, db, mg)[0]
    is_weak = (strength != '신강')   # 신약·중화는 약한 쪽으로 봄(예전의 동점=약함과 같은 방식)

    if not is_weak:
        return ("[1. 선천 원국]: 일간이 신강(身强)하여 식상운이 겹쳐도 오히려 기운을 잘 발산시키는 흐름이니 크게 걱정할 필요 없음.\n"
                "[2. 평생 궤적]: 신강한 원국이라 식상 대운이 겹치는 시기라도 건강상 큰 소모 위험은 낮음.\n"
                "[3. 향후 10년]: 신강한 바탕 위에서 식상운이 오히려 활력으로 작용할 가능성이 높음.\n"
                f"[4. 당장 올해]: 올해({curr_year}년)도 기운이 과도하게 빠질 걱정은 적은 편.")

    fact_1 = "일간이 신약(身弱)한 원국이라, 식상운이 겹쳐 들어올 때 기운이 과도하게 빠져나가는 설기(泄氣)에 취약한 체질."

    danger_dw_periods = []
    for idx, dw in enumerate(daewun_list):
        dw_ji = dw.get('j_hangul', '')
        if get_color(dw_ji) == siksang:
            period = "초년" if idx < 3 else ("중년" if idx < 6 else "말년")
            danger_dw_periods.append(f"{period}({dw.get('c_hangul','')}{dw_ji}대운)")
    fact_2 = (f"생애 주기 중 {', '.join(dict.fromkeys(danger_dw_periods))} 시기에 식상 대운이 들어와 기운 소모가 커지는 흐름이 반복됨."
              if danger_dw_periods else "평생 대운의 궤적에서 식상운이 두드러지게 겹치는 시기는 뚜렷하지 않음.")

    curr_dw_is_siksang = get_color(current_dw_j) == siksang if current_dw_j else False
    danger_years = []
    for sewun in sewun_10_list:
        sw_ji = sewun.get('ji', '')
        if get_color(sw_ji) == siksang:
            tag = "(대운까지 겹침)" if curr_dw_is_siksang else ""
            danger_years.append(f"{sewun.get('year')}년{tag}")
    fact_3 = (f"현재 대운 내에서 향후 {', '.join(danger_years)}에 식상 기운이 가중되니 체력 관리가 중요."
              if danger_years else "향후 10년 내에 식상운이 두드러지게 겹치는 변곡점은 감지되지 않음.")

    is_danger_now = curr_dw_is_siksang or any(get_color(sw.get('ji', '')) == siksang and sw.get('year') == curr_year for sw in sewun_10_list)
    if is_danger_now:
        if age >= 65:
            age_note = " 특히 연세가 있으신 만큼 원기 회복력이 젊을 때보다 약해 이 흐름이 평소보다 크게 체감될 수 있으니, 무리한 활동을 삼가고 충분한 휴식이 꼭 필요."
        elif age >= 50:
            age_note = " 중년 이후이신 만큼 평소보다 체력 관리에 조금 더 신경 쓰시는 게 좋음."
        else:
            age_note = ""
        fact_4 = f"올해({curr_year}년)는 식상 기운이 강하게 작용해 기운이 빠지기 쉬운 시점.{age_note}"
    else:
        fact_4 = f"올해({curr_year}년)는 식상운의 직접적인 소모 파동에서 비교적 자유로운 구간."

    return f"[1. 선천 원국]: {fact_1}\n[2. 평생 궤적]: {fact_2}\n[3. 향후 10년]: {fact_3}\n[4. 당장 올해]: {fact_4}"

def get_gwandasinyak_fact(counts, mb, ds, gender="여성", db=None, mg=None):
    """관다신약 사실문(자평명리학 14부 육친궁합 4). 배우자 사실문 뒤에 이어 붙이는 용도.
    여명이면서 관성이 3개 이상이고 일간이 신약일 때만 ' || ...' 한 구절을 돌려주고, 그 외에는 빈 문자열."""
    if not (gender and str(gender).startswith("여")):
        return ""
    dm = get_color(ds)
    if not dm or dm not in _OHAENG_CYCLE:
        return ""
    if _judge_strength(counts, mb, ds, db, mg)[0] != "신약":
        return ""
    gw = _oh_controlled_by(dm)
    gw_cnt = counts.get(gw, 0)
    if gw_cnt < 3:
        return ""
    return (f" || 남편별(관성, {gw}) {gw_cnt}개에 일간이 신약(관다신약): 연애 인연은 빠르게 오는 편이나 배우자 인연이 "
            f"매끄럽지 않기 쉽고, 남성이 많은 곳에서 일하거나 기상이 남자 못지않게 높은 경우가 많음. "
            f"일찍부터 {gw} 기운의 일이나 바깥 활동으로 자기 입지를 세우는 것이 도움이 되고, 관성이 뒤섞여 있으면 "
            f"몸이 상하기 쉽고 마음이 소극적·수동적으로 기울 수 있으니 건강과 마음 관리를 함께 짚을 것(단정하지 말고 조심스럽게)")

def get_weak_health_fact(counts, mb, ds, gender="남성", db=None, mg=None):
    """건강운용: 일간이 약하면서 재성·관성·식상 중 한 기운이 많아 힘이 밖으로 새는 구조일 때만 한 줄을 돌려준다.
    (자평명리학 13부 재다신약 병증 사례, 14부 관다신약 근거. 질병명·요양·사망은 쓰지 않는다.)"""
    dm = get_color(ds)
    if not dm or dm not in _OHAENG_CYCLE:
        return ""
    strength = _judge_strength(counts, mb, ds, db, mg)[0]
    if strength != "신약":
        return ""
    cand = (("재성", _oh_controls(dm)), ("관성", _oh_controlled_by(dm)), ("식상", _oh_next(dm)))
    best = max(cand, key=lambda x: counts.get(x[1], 0))
    kind, oh = best
    n = counts.get(oh, 0)
    if n < 4:      # 힘이 새는 기운이 4개 이상일 때만(전체 사주의 약 11%)
        return ""
    help_ = f"{dm}(비겁)·{_oh_prev(dm)}(인성)"
    clash = _oh_controlled_by(dm)
    return (f"[약한 구조 건강 사실] 일간 신약인데 {kind}({oh}) {n}개로 힘이 밖으로 새기 쉬운 구조 → "
            f"몸의 기운이 쉽게 소모되는 체질로 보고 평소 체력·컨디션 관리가 중요함. "
            f"일간을 충극하는 {clash} 기운의 운이 올 때는 특히 무리하지 말고 쉬어 갈 것, "
            f"{help_} 기운의 운에서는 기운이 회복됨. 질병명·치료·요양 같은 단정은 쓰지 말 것")


# ---- 3-E. [2-6 이사 택일] [2-7 개업 택일] ----

def get_best_moving_opening_days(start_date, end_date, user_gans, user_jjis, purpose, avoid_jis=None):
    import datetime as dt_mod
 
    day_gan = user_gans[1]
    day_ji = user_jjis[1]
 
    best_days = []
    curr_date = start_date
 
    while curr_date <= end_date:
        try:
            y_p, m_p, d_p = get_ganji_from_date(curr_date.year, curr_date.month, curr_date.day)
            d_gan, d_ji = d_p[0], d_p[1]
        except Exception:
            curr_date += dt_mod.timedelta(days=1)
            continue
 
        if avoid_jis and any("충" in get_ji_rel_set(pj, d_ji) for pj in avoid_jis):
            curr_date += dt_mod.timedelta(days=1)
            continue

        if d_p in _SIPAK_DAEPAE:   # 십악대패일은 이사·개업 후보에서 제외
            curr_date += dt_mod.timedelta(days=1)
            continue

        score = 70.0

        if d_p in _SIPAK_DAEPAE:   # 십악대패일은 이사·개업 후보에서 제외
            curr_date += dt_mod.timedelta(days=1)
            continue

        score = 70.0
 
        rel = get_ji_rel_set(day_ji, d_ji)
        if "충" in rel: score -= 20
        if "원진" in rel or "귀문" in rel: score -= 15
        if "형" in rel: score -= 10
        if "파" in rel or "해" in rel: score -= 5
 
        if purpose == "이사":
            if "육합" in rel: score += 15
            if "방합" in rel or "반합" in rel: score += 10
 
            if day_ji == '寅' and d_ji in ['寅', '巳', '申']: score -= 10
            if day_ji == '午' and d_ji in ['辰', '午', '丑']: score -= 10
            if day_ji == '丑' and d_ji in ['午', '未', '戌']: score -= 10
 
        else:
            day_ss = get_ss(day_gan, d_gan)
            day_ji_ss = get_ss(day_gan, d_ji)
            ss_group_g = get_group_ss(day_ss)
            ss_group_j = get_group_ss(day_ji_ss)
 
            if ss_group_g in ["재성", "식상"]: score += 10
            if ss_group_j in ["재성", "식상"]: score += 10
 
            if ss_group_g == "비겁" or ss_group_j == "비겁": score -= 10
 
            combined_gans = set(user_gans + [d_gan])
            if {'丁', '辛', '壬'}.issubset(combined_gans): score += 20
            if {'乙', '丙', '庚'}.issubset(combined_gans): score += 20
 
            combined_jjis = set(user_jjis + [d_ji])
            if {'酉', '丑', '辰'}.issubset(combined_jjis): score += 15
 
        best_days.append({
            'date': curr_date.strftime("%Y-%m-%d"),
            'ganji': d_p,
            'score': score
        })
        curr_date += dt_mod.timedelta(days=1)
 
    best_days.sort(key=lambda x: x['score'], reverse=True)
    return best_days[:3]


def get_avoid_days_facts(start_date, end_date, user_gans, user_jjis):
    """이사·개업 택일에서 손님 글에 근거와 함께 알려 줄 '피해야 할 날' 자료를 만듭니다. (점수 계산과는 별개의 안내용)
    ① 십악대패일(책: 출산·이사·혼인 택일에 절대 피할 일진) ② 신청자 일지와 충이 되는 날.
    user_gans, user_jjis는 [시, 일, 월, 년] 순서."""
    import datetime as dt_mod
    day_ji = user_jjis[1]
    sipak, chung = [], []
    cur = start_date
    while cur <= end_date:
        try:
            _, _, d_p = get_ganji_from_date(cur.year, cur.month, cur.day)
            d_ji = d_p[1]
        except Exception:
            cur += dt_mod.timedelta(days=1)
            continue
        label = f"{cur.month}월 {cur.day}일({d_p[0]}{d_ji}일)"
        if d_p in _SIPAK_DAEPAE:
            sipak.append(label)
        if "충" in get_ji_rel_set(day_ji, d_ji):
            chung.append(label)
        cur += dt_mod.timedelta(days=1)
    out = []
    if sipak:
        out.append("[피해야 할 날 - 십악대패일(모든 일이 어긋나기 쉬워 이사·개업을 절대 피하는 날)] " + ", ".join(sipak))
    if chung:
        out.append("[피해야 할 날 - 신청자 일지와 충이 되는 날(마음이 어수선하고 마찰이 생기기 쉬움)] " + ", ".join(chung))
    return "\n".join(out)


def get_sonupnun_days(start_date, end_date):
    import datetime as dt_mod
    out = []
    klc = KoreanLunarCalendar()
    cur = start_date
    while cur <= end_date:
        try:
            if klc.setSolarDate(cur.year, cur.month, cur.day) and klc.lunarDay % 10 in (9, 0):
                out.append(f"{cur.month}월 {cur.day}일(음력 {klc.lunarMonth}월 {klc.lunarDay}일)")
        except Exception:
            pass
        cur += dt_mod.timedelta(days=1)
    return out


def get_partner_clash_days(start_date, end_date, avoid_jis):
    import datetime as dt_mod
    out = []
    if not avoid_jis:
        return out
    curr = start_date
    while curr <= end_date:
        try:
            _, _, d_p = get_ganji_from_date(curr.year, curr.month, curr.day)
            d_gan, d_ji = d_p[0], d_p[1]
        except Exception:
            curr += dt_mod.timedelta(days=1)
            continue
        hit = [pj for pj in avoid_jis if "충" in get_ji_rel_set(pj, d_ji)]
        if hit:
            out.append(f"{curr.month}월 {curr.day}일 {d_gan}{d_ji}일")
        curr += dt_mod.timedelta(days=1)
    return out


# ==============================================================================
# PART 4. [3-x 궁합 · 택일] 3-1 궁합 · 3-2 결혼 택일 · 3-3 출산 택일
# ==============================================================================


# ---- 4-A. [3-1 궁합] 점수 산출 엔진 ----

def _couple_yong_supply(gans, jjis):
    """[궁합] 한 사람의 용신·희신 오행(good)과 기신·구신 오행(bad). gans/jjis는 [년,월,일,시] 순서. 판정 불가면 None"""
    try:
        g = [x for x in gans]; j = [x for x in jjis]
        gg = [g[3], g[2], g[1], g[0]]; jj = [j[3], j[2], j[1], j[0]]      # → [시,일,월,년]
        cnt = {'목': 0, '화': 0, '토': 0, '금': 0, '수': 0}
        for c in gg + jj:
            o = get_color(c)
            if o in cnt: cnt[o] += 1
        el = get_yongshin_elements(get_yongshin_analysis(cnt, jj[2], gg[1], jj[1], gans=gg, jjis=jj))
        good = [el[k] for k in ('용신', '희신', '겸용') if el.get(k)]
        bad = [el[k] for k in ('기신', '구신') if el.get(k)]
        return (good, bad) if (good or bad) else None
    except Exception:
        return None


def _couple_oh_amount(gans, jjis):
    """[궁합] 한 사람 사주의 오행별 양. 천간 글자 1점, 지지는 지장간까지 풀어서 정기 1점·중기·여기 0.5점씩"""
    amt = {'목': 0.0, '화': 0.0, '토': 0.0, '금': 0.0, '수': 0.0}
    for c in gans:
        o = get_color(c)
        if o in amt: amt[o] += 1.0
    for b in jjis:
        stems = JIJANGGAN.get(_to_hanja(b), [])
        for k, st in enumerate(stems):          # [여기, 중기, 정기]
            if st and st != '-':
                o = get_color(st)
                if o in amt: amt[o] += (1.0 if k == 2 else 0.5)
    return amt


def _couple_supply_ratio(need, other_amt):
    """need=(good,bad). 상대 사주에 내 좋은 오행이 많고 나쁜 오행이 적을수록 1에 가까움(0.5=중간)"""
    good, bad = need
    a = sum(other_amt.get(e, 0) for e in good)
    b = sum(other_amt.get(e, 0) for e in bad)
    return 0.5 if (a + b) == 0 else a / (a + b)


class UniversalPrintableGunghap:
    def __init__(self, applicant, partner_name, male, female, m_dw_ji=None, f_dw_ji=None, dw_wave=None):
        self.app = applicant
        self.p_name = partner_name
        self.m_dw_ji = m_dw_ji
        self.f_dw_ji = f_dw_ji
        self.dw_wave = dw_wave   # 20~80대 대운 물결 비교 점수(0~10). 없으면 현재 대운 지지 비교로 대신함

        male = [m if m and len(m) >= 2 else "  " for m in (list(male) + ["  ", "  ", "  ", "  "])][:4]
        female = [f if f and len(f) >= 2 else "  " for f in (list(female) + ["  ", "  ", "  ", "  "])][:4]
 
        self.m_g = [male[3][0], male[2][0], male[1][0], male[0][0]]
        self.m_j = [male[3][1], male[2][1], male[1][1], male[0][1]]
        self.f_g = [female[3][0], female[2][0], female[1][0], female[0][0]]
        self.f_j = [female[3][1], female[2][1], female[1][1], female[0][1]]
        self.logic_flags, self.details = {}, []
 
    def get_ji_rel(self, j1, j2):
        j1, j2 = _to_hanja(j1), _to_hanja(j2)
        if not j1 or not j2 or j1=="?" or j2=="?": return "무"
        s = {j1, j2}
        if s in [{'子','丑'}, {'寅','亥'}, {'卯','戌'}, {'辰','酉'}, {'巳','申'}, {'午','未'}]: return "육합"
        if s in [{'寅','卯'}, {'卯','辰'}, {'巳','午'}, {'午','未'}, {'申','酉'}, {'酉','戌'}, {'亥','子'}, {'子','丑'}]: return "방합"
        if s in [{'申','子'}, {'子','辰'}, {'寅','午'}, {'午','戌'}, {'亥','卯'}, {'卯','未'}, {'巳','酉'}, {'酉','丑'}]: return "반합"
        if s in [{'亥','未'}, {'寅','戌'}, {'申','辰'}, {'巳','丑'}]: return "공합"
        if s in [{'寅','辰'}, {'巳','未'}, {'申','戌'}, {'亥','丑'}]: return "공협"
        if s in [{'子','午'}, {'丑','未'}, {'寅','申'}, {'卯','酉'}, {'辰','戌'}, {'巳','亥'}]: return "충"
        if s in [{'子','未'}, {'丑','午'}, {'寅','酉'}, {'卯','申'}, {'辰','亥'}, {'巳','戌'}]: return "원진"
        if s in [{'寅','巳'}, {'巳','申'}, {'寅','申'}, {'丑','戌'}, {'戌','未'}, {'丑','未'}, {'子','卯'}]: return "형"
        if s in [{'子','酉'}, {'丑','辰'}, {'寅','亥'}, {'卯','午'}, {'巳','申'}, {'未','戌'}]: return "파"
        if s in [{'子','未'}, {'丑','午'}, {'寅','巳'}, {'卯','辰'}, {'申','亥'}, {'酉','戌'}]: return "해"
        return "무"
 
    def get_spouse_palace_score(self, g, j, gender):
        """각자의 배우자궁(일지) 안정도를 0~10점으로 계산합니다. g, j 는 [년, 월, 일, 시] 순서"""
        jj = [_to_hanja_ji(x) for x in j]
        dj = jj[2]
        if not dj or dj not in JI:
            return 7   # 일지를 모를 때는 보통 점수
        score, plus = 10, 0
        for k in (1, 0, 3):   # 월지, 년지, 시지와의 관계
            oj = jj[k]
            if not oj or oj not in JI:
                continue
            rel = get_ji_rel_set(dj, oj)
            if rel == "-":
                continue
            for t in [x.strip() for x in rel.split(",")]:
                if t == "충": score -= 3
                elif t == "형": score -= 2
                elif t in ("원진", "귀문", "파", "해"): score -= 1
            # 합 가점: 육합 +1, 반합·방합(왕지 포함 두 글자) +0.5 (공합·공협은 가점 없음)
            _lab = self.get_ji_rel(dj, oj)
            if _lab == "육합": plus += 1
            elif _lab in ("반합", "방합"): plus += 0.5
        # 일지가 삼합·방합 완성(세 글자 모두)에 들어 있으면 +1
        if _has_complete_hap(jj, dj): plus += 1
        # 일지의 십성 (남: 재성 좋음/비겁 나쁨, 여: 관성 좋음/식상 나쁨)
        try:
            ss = get_ss(_to_hanja(g[2]), dj)
            if gender == "남성":
                if ss in ("정재", "편재"): plus += 1
                elif ss in ("비견", "겁재"): score -= 1
            else:
                if ss in ("정관", "편관"): plus += 1
                elif ss in ("상관", "식신"): score -= 1
        except Exception:
            pass
        # 고신·과숙이 원국에 있으면 -1
        try:
            gg_ji, _gg_label = get_goshin_gwasook_ji(dj, gender)
            if gg_ji and gg_ji in jj and gg_ji != dj:
                score -= 1
        except Exception:
            pass
        for _pen, _txt in get_spouse_extra_flags(g, j, gender):
            score -= _pen       # 복음 -1, 卯戌합 -0.5, 재성/관성 부재·쏠림 각 -1
        score += min(2, plus)   # 합·좋은 십성의 가점은 최대 +2
        return max(0, min(10, score))

    def count_elements(self, gans, jjis):
        counts = {'목':0, '화':0, '토':0, '금':0, '수':0}
        for char in gans + jjis:
            c = _to_hanja(char)
            if not c: continue   # 빈 기둥(시주 모름 등)은 세지 않음
            if c in "甲乙寅卯": counts['목'] += 1
            elif c in "丙丁巳午": counts['화'] += 1
            elif c in "戊己辰戌丑未": counts['토'] += 1
            elif c in "庚辛申酉": counts['금'] += 1
            elif c in "壬癸亥子": counts['수'] += 1
        return counts
 
    def get_johoo_harmony(self, m_ilgan, m_ec, f_ec):
        score = 0
        if m_ilgan in "丙丁":
            if f_ec['수'] >= 2: score += 5
        elif m_ilgan in "壬癸":
            if f_ec['화'] >= 2: score += 5
        return score
 
    def run_universal_logic(self):
        m_g, m_j, f_g, f_j = self.m_g, self.m_j, self.f_g, self.f_j
 
        # 🌟 삼합·방합 완성: 남명·여명 지지 8글자를 합쳐 세 글자가 모두 모였는지 확인 (한 분 혼자 완성된 합은 제외)
        _mset = {x for x in (_to_hanja(c) for c in m_j) if x and x != "?"}
        _fset = {x for x in (_to_hanja(c) for c in f_j) if x and x != "?"}
        _ilji2 = {_to_hanja(m_j[2]), _to_hanja(f_j[2])}
        _cplt_any, _cplt_ilji = False, False
        for _trio in _SAMHAP_TRIOS + _BANGHAP_TRIOS:
            if _trio <= (_mset | _fset) and not _trio <= _mset and not _trio <= _fset:
                _cplt_any = True
                if _ilji2 <= _trio: _cplt_ilji = True   # 두 분의 일지가 모두 그 합에 들어 있음

        # 🌟 삼합·방합 완성: 남명·여명 지지 8글자를 합쳐 세 글자가 모두 모였는지 확인 (한 분 혼자 완성된 합은 제외)
        _mset = {x for x in (_to_hanja(c) for c in m_j) if x and x != "?"}
        _fset = {x for x in (_to_hanja(c) for c in f_j) if x and x != "?"}
        _ilji2 = {_to_hanja(m_j[2]), _to_hanja(f_j[2])}
        _cplt_any, _cplt_ilji = False, False
        for _trio in _SAMHAP_TRIOS + _BANGHAP_TRIOS:
            if _trio <= (_mset | _fset) and not _trio <= _mset and not _trio <= _fset:
                _cplt_any = True
                if _ilji2 <= _trio: _cplt_ilji = True   # 두 분의 일지가 모두 그 합에 들어 있음

        il_rel = self.get_ji_rel(m_j[2], f_j[2])
        if il_rel == "육합": s1 = 25
        elif il_rel in ["방합", "반합"]: s1 = 21
        elif il_rel in ["공합", "공협"]: s1 = 18
        elif il_rel == "무": s1 = 17
        elif il_rel in ["파", "해"]: s1 = 12
        elif il_rel in ["형", "원진"]: s1 = 8
        elif il_rel == "충": s1 = 5
        else: s1 = 17
        if _cplt_ilji: s1 = 25   # 두 분의 일지가 삼합·방합 완성에 함께 들어 있으면 육합급
        p1 = int((s1 / 25) * 100)
 
        # 🌟 환경 조화 15점 = 년지(띠 겉궁합) 5 + 월지 5 + 시지 5 — 남명과 여명의 같은 글자끼리 비교
        _pos5 = {"육합": 5, "방합": 4, "반합": 4, "공합": 3.2, "공협": 3.2, "무": 3, "파": 2, "해": 2, "형": 1, "원진": 1, "충": 0}
        n_rel, w_rel, si_rel = self.get_ji_rel(m_j[0], f_j[0]), self.get_ji_rel(m_j[1], f_j[1]), self.get_ji_rel(m_j[3], f_j[3])
        s2 = _pos5.get(n_rel, 3) + _pos5.get(w_rel, 3) + _pos5.get(si_rel, 3)
        if _cplt_any and not _cplt_ilji: s2 += 2   # 일지가 아닌 글자로 삼합·방합이 완성되면 +2 (15점 만점 안에서)
        s2 = min(15, s2)
        p2 = int(round((s2 / 15) * 100))
 
        m_ec, f_ec = self.count_elements(m_g, m_j), self.count_elements(f_g, f_j)
        s3 = 5
        for e in ['목','화','토','금','수']:
            if m_ec[e] == 0 and f_ec[e] >= 2: s3 += 2
            if f_ec[e] == 0 and m_ec[e] >= 2: s3 += 2
            if m_ec[e] >= 4 and f_ec[e] >= 4: s3 -= 2
        s3 = max(0, min(10, s3))
        # 🌟 기운 상호보완: 서로의 용신·희신 오행을 상대 사주(지장간 포함)가 얼마나 채워 주는지로 계산 (판정 불가면 위 옛 방식 유지)
        try:
            _m_need, _f_need = _couple_yong_supply(m_g, m_j), _couple_yong_supply(f_g, f_j)
            if _m_need and _f_need:
                _r_m = _couple_supply_ratio(_m_need, _couple_oh_amount(f_g, f_j))   # 여명이 남명 용신을 채워 주는 정도
                _r_f = _couple_supply_ratio(_f_need, _couple_oh_amount(m_g, m_j))   # 남명이 여명 용신을 채워 주는 정도
                s3 = max(0, min(10, round(10 * (_r_m + _r_f) / 2)))
        except Exception:
            pass
        p3 = int((s3 / 10) * 100)
 
        s4 = 10
        RISK_SHINSAL = ["간여지동", "고란살", "구추방해", "백호대살", "신병", "음욕", "의처의부", "홍염", "괴강살", "양인살"]

        def _day_pillar_evil(g, j, gender):
            # get_general_shinsal_filtered는 [시,일,월,년] 순서를 요구하므로 변환
            reordered_g = [g[3], g[2], g[1], g[0]]
            reordered_j = [j[3], j[2], j[1], j[0]]
            return get_general_shinsal_filtered(1, reordered_g, reordered_j, gender)

        m_evil = _day_pillar_evil(m_g, m_j, "남성")
        f_evil = _day_pillar_evil(f_g, f_j, "여성")
        def _risk_hit_count(evil, extra):
            hit = [f for f in RISK_SHINSAL + [extra] if any(f in x for x in evil)]
            if "음양차착" in hit and "음양" in hit:
                hit.remove("음양")   # 음양차착 안에 '음양'이 들어 있어 두 번 세어지는 것을 막음
            return len(hit)
        s4 -= _risk_hit_count(m_evil, "남연살")
        s4 -= _risk_hit_count(f_evil, "여연살")

        # 음양 극단 치우침 (8글자 중 양/음 어느 한쪽으로 7개 이상 쏠림)
        _yang_chars = set("甲丙戊庚壬子寅辰午申戌")
        def _eum_yang_extreme(g, j):
            all_chars = [c for c in (_to_hanja(x) for x in (g + j)) if c]
            if len(all_chars) < 8:
                return False   # 여덟 글자가 모두 있을 때만 쏠림을 판단
            yang_cnt = sum(1 for c in all_chars if c in _yang_chars)
            return yang_cnt >= 7 or yang_cnt <= 1
        if _eum_yang_extreme(m_g, m_j): s4 -= 1
        if _eum_yang_extreme(f_g, f_j): s4 -= 1

        # 관살혼잡(여성) / 재성혼잡(남성)
        def _has_honjap(day_gan, chars, type_a, type_b):
            ss_list = [get_ss(day_gan, c) for c in chars]
            return (type_a in ss_list) and (type_b in ss_list)
        if _has_honjap(m_g[2], m_g + m_j, "정재", "편재"): s4 -= 1   # 남성 재성혼잡
        if _has_honjap(f_g[2], f_g + f_j, "정관", "편관"): s4 -= 1   # 여성 관살혼잡

        # 비겁·식상 폭주(브레이크 없음): 비겁+식상 5개 이상인데 관성·인성이 0개
        def _ss_count(day_gan, chars, ss_names):
            return sum(1 for c in chars if get_ss(day_gan, c) in ss_names)
        BIGYEOP_SIKSANG = ['비견', '겁재', '식신', '상관']
        GWAN_IN = ['정관', '편관', '편인', '정인']
        if _ss_count(m_g[2], m_g + m_j, BIGYEOP_SIKSANG) >= 5 and _ss_count(m_g[2], m_g + m_j, GWAN_IN) == 0: s4 -= 1
        if _ss_count(f_g[2], f_g + f_j, BIGYEOP_SIKSANG) >= 5 and _ss_count(f_g[2], f_g + f_j, GWAN_IN) == 0: s4 -= 1

        s4 = max(0, min(10, s4))
        p4 = int((s4 / 10) * 100)

        # 🌟 대운 기상도 조화: 두 사람의 현재 대운 지지 관계를 실제로 판정
        if self.m_dw_ji and self.f_dw_ji:
            dw_rel = self.get_ji_rel(self.m_dw_ji, self.f_dw_ji)
            if dw_rel == "육합": s5 = 10
            elif dw_rel in ["방합", "반합"]: s5 = 8
            elif dw_rel == "무": s5 = 6
            elif dw_rel in ["파", "해"]: s5 = 4
            elif dw_rel in ["형", "원진"]: s5 = 2
            elif dw_rel == "충": s5 = 1
            else: s5 = 6
        else:
            s5 = 6
        if self.dw_wave is not None:
            s5 = float(self.dw_wave)   # 20~80대 인생 물결 비교 점수로 대체
        p5 = int(round((s5 / 10) * 100))

        # 🌟 각자의 배우자궁 점수 (두 분 점수의 합, 20점 만점)
        m_sp = self.get_spouse_palace_score(m_g, m_j, "남성")
        f_sp = self.get_spouse_palace_score(f_g, f_j, "여성")
        s0 = m_sp + f_sp
        p0 = int(round(s0 / 20 * 100))

        # 기본 15 + 배우자궁 20 + 일지 25 + 환경 15 + 보완 10 + 특수 기운 5 + 대운 10 = 100
        BASE = 20
        sub_total = BASE + s0 + s1 + s2 + s3 + (s4 * 0.5) + s5
        self.final_score = max(40, min(100, int(sub_total)))

        if self.final_score >= 90: self.grade = "천생연분 (최고의 인연)"
        elif self.final_score >= 85: self.grade = "상생연분 (함께하면 좋은 인연)"
        elif self.final_score >= 80: self.grade = "동행연분 (편안하고 안정적인 인연)"
        elif self.final_score >= 70: self.grade = "보완연분 (서로를 채워주는 인연)"
        elif self.final_score >= 60: self.grade = "성장연분 (이해하며 맞춰가는 인연)"
        else: self.grade = "조율연분 (인내와 배려가 필요한 인연)"

        self.details = [
            {"label": "사주팔자 분석", "pct": p0, "color": "#e67e22"},
            {"label": "내면의 유대감", "pct": p1, "color": "#9b59b6"},
            {"label": "환경 조화", "pct": p2, "color": "#2ecc71"},
            {"label": "기운 상호보완", "pct": p3, "color": "#3498db"},
            {"label": "인생 흐름의 조화", "pct": p5, "color": "#8e44ad"},
            {"label": "특수 기운", "pct": p4, "color": "#f1c40f"}
        ]


def get_gunghap_harmony_facts(gh_engine):
    """궁합 점수 엔진의 6대 조화도(%)와 종합점수를 AI 용 팩트 문자열로 만듭니다. (harmony_index_facts)"""
    try:
        det = " / ".join(f"{d['label']} {d['pct']}%" for d in gh_engine.details)
        return f"궁합 종합 {gh_engine.final_score}점({gh_engine.grade}) — 조화도: {det}"
    except Exception:
        return "궁합 조화도 산출 정보 없음"


def get_gunghap_risk_facts(gh_engine):
    """두 사람 각자의 일주 흉살, 음양 치우침, 재성·관살 혼잡, 비겁·식상 폭주를 AI 용 팩트 문자열로 만듭니다. (shinsal_risk_facts)"""
    try:
        RISK = ["간여지동", "고란살", "구추방해", "백호대살", "신병", "음욕살", "의처의부", "홍염살", "괴강살", "양인살", "남연살", "여연살"]
        def _tags(g, j, gender):
            g = [_to_hanja(x) for x in g]
            j = [_to_hanja_ji(x) for x in j]
            lst = get_general_shinsal_filtered(1, [g[3], g[2], g[1], g[0]], [j[3], j[2], j[1], j[0]], gender)
            return [re.sub(r"<[^>]+>", "", x).strip() for x in lst]
        def _person(label, g, j, gender):
            g = [_to_hanja(x) for x in g]
            j = [_to_hanja_ji(x) for x in j]
            items = []
            ev = _tags(g, j, gender)
            hit = [t for t in ev if any(r[:2] in t for r in RISK)]
            if hit: items.append("일주의 주의 신살 — " + ", ".join(dict.fromkeys(hit)))
            yang = set("甲丙戊庚壬子寅辰午申戌")
            chars = [_to_hanja(c) for c in (g + j)]
            yc = sum(1 for c in chars if c in yang)
            if yc >= 7: items.append("양의 기운이 지나치게 치우침")
            elif yc <= 1: items.append("음의 기운이 지나치게 치우침")
            ss_list = [get_ss(g[2], c) for c in (g + j)]
            if gender == "남성" and "정재" in ss_list and "편재" in ss_list: items.append("재성 혼잡(정재·편재가 함께 있음)")
            if gender == "여성" and "정관" in ss_list and "편관" in ss_list: items.append("관살 혼잡(정관·편관이 함께 있음)")
            grp = [get_group_ss(s) for s in ss_list]
            if sum(1 for x in grp if x in ("비겁", "식상")) >= 5 and not any(x in ("관성", "인성") for x in grp):
                items.append("비겁·식상이 지나치게 많고 관성·인성의 브레이크가 없음")
            return f"{label}: " + ("; ".join(items) if items else "특별히 두드러진 위험 신살 없음")
        m = _person(f"남명({gh_engine.app})", gh_engine.m_g, gh_engine.m_j, "남성")
        f = _person(f"여명({gh_engine.p_name})", gh_engine.f_g, gh_engine.f_j, "여성")
        return m + " || " + f
    except Exception as e:
        return "신살 위험 요소 산출 정보 없음"


# ---- 4-B. [3-2 결혼 택일] : 전용 계산 함수 없음 (주간 달력 get_weekly_calendar_data 사용) ----


# ---- 4-C. [3-3 출산 택일] 아기 완성 사주 채점 → 추천일 TOP5 → AI 팩트 문자열 ----

# ── 합궁·분만 시기 의학 기준 (필요하면 이 숫자만 바꾸면 됩니다) ──
_FERTILE_DAYS_BEFORE_OVULATION = 5    # 정자는 몸 안에서 보통 3일·최대 5일 생존 → 배란 5일 전부터 임신 가능 (Wilcox 등, NEJM 1995: 임신은 배란일로 끝나는 6일 안에서만 발생, 확률 5일 전 10% → 배란 당일 33%)
_FERTILE_DAYS_AFTER_OVULATION = 1     # 난자는 배란 후 12~24시간 생존 + 달력 계산의 오차 여유 → 가임기간 = 배란 5일 전 ~ 배란 다음 날(7일)
_DELIVERY_AFTER_OVULATION_MIN = 259   # 임신 39주 0일 (배란일 + 259일) : 계획 분만(제왕절개·유도)은 보통 39주 이후
_DELIVERY_AFTER_OVULATION_MAX = 273   # 임신 41주 0일 (배란일 + 273일)

_DELIVERY_TIME_SLOTS = [
    {'time_str': '00:30 ~ 01:29 (조자)시', 'ji': '子', 'hm': (1, 0),  'daytime': False},
    {'time_str': '01:30 ~ 03:29 (축)시',   'ji': '丑', 'hm': (2, 30), 'daytime': False},
    {'time_str': '03:30 ~ 05:29 (인)시',   'ji': '寅', 'hm': (4, 30), 'daytime': False},
    {'time_str': '05:30 ~ 07:29 (묘)시',   'ji': '卯', 'hm': (6, 30), 'daytime': False},
    {'time_str': '07:30 ~ 09:29 (진)시',   'ji': '辰', 'hm': (8, 30), 'daytime': False},
    {'time_str': '09:30 ~ 11:29 (사)시',   'ji': '巳', 'hm': (10, 30), 'daytime': True},
    {'time_str': '11:30 ~ 13:29 (오)시',   'ji': '午', 'hm': (12, 30), 'daytime': True},
    {'time_str': '13:30 ~ 15:29 (미)시',   'ji': '未', 'hm': (14, 30), 'daytime': True},
    {'time_str': '15:30 ~ 17:29 (신)시',   'ji': '申', 'hm': (16, 30), 'daytime': True},
    {'time_str': '17:30 ~ 19:29 (유)시',   'ji': '酉', 'hm': (18, 30), 'daytime': False},
    {'time_str': '19:30 ~ 21:29 (술)시',   'ji': '戌', 'hm': (20, 30), 'daytime': False},
    {'time_str': '21:30 ~ 23:29 (해)시',   'ji': '亥', 'hm': (22, 30), 'daytime': False},
]

# 지지 관계 가감점 표 (일지끼리 / 띠끼리 / 시지·월지 대 부모 일지)
_REL_SCORE_ILJI = {'충': -8, '형': -5, '원진': -4, '파': -2, '해': -2, '자형': -2, '육합': 5, '반합': 3, '방합': 1.5}

_REL_SCORE_TTI  = {'충': -6, '형': -3, '원진': -3, '파': -1.5, '해': -1.5, '자형': -1, '육합': 4, '반합': 3, '방합': 1}

_REL_SCORE_SIJI = {'충': -4, '형': -3, '원진': -2, '파': -1, '해': -1, '자형': -1, '육합': 3, '반합': 2, '방합': 1}

_REL_SCORE_WOLJI = {'충': -4, '형': -2, '원진': -1.5, '파': -1, '해': -1, '자형': -1, '육합': 2, '반합': 1.5, '방합': 0.5}

# 아기 사주 내부 지지끼리 (충·형이 크게 감점)
_REL_SCORE_INNER = {'충': -7, '형': -4, '원진': -3, '파': -2, '해': -2, '자형': -1.5, '귀문': -1, '육합': 4, '반합': 3, '방합': 1.5, '암합': 1}

# 출산 시점 부모의 대운 지지 ↔ 아기 일지·월지
_REL_SCORE_DW = {'충': -5, '형': -3, '원진': -2, '파': -1, '해': -1, '자형': -1, '육합': 3, '반합': 2, '방합': 1}

_CHEONEUL_MAP = {'甲':'未丑','乙':'申子','丙':'酉亥','丁':'酉亥','戊':'未丑','己':'申子','庚':'未丑','辛':'午寅','壬':'卯巳','癸':'卯巳'}

_MUNCHANG_MAP = {'甲':'巳','乙':'午','丙':'申','丁':'酉','戊':'申','己':'酉','庚':'亥','辛':'子','壬':'寅','癸':'卯'}

_GEONROK_MAP  = {'甲':'寅','乙':'卯','丙':'巳','丁':'午','戊':'巳','己':'午','庚':'申','辛':'酉','壬':'亥','癸':'子'}

_SIPAK_DAEPAE = ["甲辰", "乙巳", "丙申", "丁亥", "戊戌", "己丑", "庚辰", "辛巳", "壬申", "癸亥"]
_GWIMUN_PAIRS = {frozenset(p) for p in ('子酉', '丑午', '寅未', '卯申', '辰亥', '巳戌')}   # 귀문관살
_AMHAP_PAIRS = {frozenset(p) for p in ('戌子', '午亥', '丑寅', '未寅', '申卯', '子巳', '巳酉')}   # 책(자평명리학) 지지 암합 7쌍
_INNER_PAIR_W = {(0, 1): 0.6, (0, 2): 0.8, (0, 3): 0.5, (1, 2): 1.0, (1, 3): 0.7, (2, 3): 0.9}   # 쌍별 비중 (월-일이 가장 큼)
_INNER_PAIR_NM = {(0, 1): '년지와 월지', (0, 2): '년지와 일지', (0, 3): '년지와 시지', (1, 2): '월지와 일지', (1, 3): '월지와 시지', (2, 3): '일지와 시지'}

def _delivery_hour_pillar(day_gan, hour_ji):
    """일간과 시지로 시주(時柱) 간지를 만듭니다. (갑기일=갑자시 시작 ... 오둔법)"""
    start_idx = {"甲":0, "己":0, "乙":2, "庚":2, "丙":4, "辛":4, "丁":6, "壬":6, "戊":8, "癸":8}.get(day_gan, 0)
    return GAN[(start_idx + JI.index(hour_ji)) % 10] + hour_ji

def _delivery_rel_tags(a, b):
    """두 지지의 관계를 태그 리스트로 반환 (같은 글자는 'same')"""
    a, b = _to_hanja(a), _to_hanja(b)
    if not a or not b: return []
    if a == b:
        return ['자형'] if a in "辰午酉亥" else ['same']
    r = get_ji_rel_set(a, b)
    return [] if r == "-" else [x.strip().replace("방합(미완)", "방합") for x in r.split(",")]

def _delivery_rel_effect(a, b, table, same_bonus=1.0):
    tags = _delivery_rel_tags(a, b)
    eff = 0.0
    for t in tags:
        if t == 'same': eff += same_bonus
        else: eff += table.get(t, 0.0)
    return eff, tags

def _delivery_count_oh(chars):
    cnt = {'목': 0, '화': 0, '토': 0, '금': 0, '수': 0}
    for c in chars:
        o = get_color(c)
        if o in cnt: cnt[o] += 1
    return cnt

def _delivery_parent_info(pack):
    """부모 한 명의 [시주, 일주, 월주, 년주] 리스트에서 필요한 지지·오행 정보를 뽑습니다."""
    pack = [str(p).strip() if p else "" for p in (list(pack) + ["", "", "", ""])[:4]]
    def ji(i): return pack[i][1] if len(pack[i]) >= 2 and pack[i][1] in JI else ""
    def gan(i): return pack[i][0] if len(pack[i]) >= 2 and pack[i][0] in GAN else ""
    chars = [c for c in ([gan(i) for i in range(4)] + [ji(i) for i in range(4)]) if c]
    return {
        'hour_ji': ji(0), 'day_ji': ji(1), 'month_ji': ji(2), 'year_ji': ji(3),
        'cnt': _delivery_count_oh(chars),
    }

# ── 출산택일 배점표 (합계 100점) : 일간을 기준으로 7글자를 궁위별로 평가합니다 ──
# 글자 7개(일지>월지>시지>월간>년지>시간>년간) 70 + 오행·조후·공망 10 + 대운 흐름 10 + 부모 조화 10(보조)
# 박사님이 숫자만 바꾸시면 됩니다 (아래 12개를 모두 더해 100이 되게 맞추세요)
_W_ILJI, _W_WOLJI, _W_SIJI = 30, 15, 9              # 지지 3개
_W_WOLGAN, _W_NYEONJI, _W_SIGAN, _W_NYEONGAN = 6, 5, 3, 2   # 월간 / 년지 / 시간 / 년간
_W_OHAENG, _W_JOHU, _W_GONGMANG = 4, 4, 2          # 오행 균형 / 조후(8글자 한난 균형) / 공망(해공 반영)
_W_DAEWUN = 10                                      # 대운 흐름
_W_PARENT = 10                                      # 부모와의 조화(보조 기준)

_UNSUNG_POWER = {'건록': 1.0, '제왕': 1.0, '관대': 0.8, '장생': 0.8, '목욕': 0.5, '쇠': 0.5, '양': 0.5,
                 '병': 0.3, '태': 0.3, '사': 0.1, '묘': 0.1, '절': 0.1}
_SS_GROUP = {'비견': '비겁', '겁재': '비겁', '식신': '식상', '상관': '식상', '편재': '재성', '정재': '재성',
             '편관': '관성', '정관': '관성', '편인': '인성', '정인': '인성'}
_SS_SUNYONG = ('정인', '식신', '정재', '편재', '정관')          # 財官印食 = 순용(자평진전)
_SS_JEHWA = {'편관': ('식신', '편인', '정인'), '상관': ('정인', '편인', '정재', '편재'), '겁재': ('정관', '편관'),
             '편인': ('편재',)}                                  # 殺傷梟刃 = 역용, 제화(다스림)되는 조건
_SS_QUALITY = {'정인': 1.0, '식신': 1.0, '정재': 1.0, '편재': 1.0, '정관': 1.0, '비견': 0.6,
               '편인': 0.4, '편관': 0.4, '상관': 0.35, '겁재': 0.35}   # 각 궁위에 놓인 십성의 길흉(일반 기준)
_SHIN12_SCORE = {'장성살': 1.0, '반안살': 1.0, '화개살': 0.7, '지살': 0.6, '역마살': 0.6, '년살': 0.5,
                 '천살': 0.4, '월살': 0.3, '육해살': 0.3, '망신살': 0.2, '겁살': 0.2, '재살': 0.2}   # 12신살의 길흉(기본값)
_YANGIN_MAP = {'甲': '卯', '丙': '午', '戊': '午', '庚': '酉', '壬': '子'}
_WOLDEOK_MAP = {'寅': '丙', '午': '丙', '戌': '丙', '申': '壬', '子': '壬', '辰': '壬', '亥': '甲', '卯': '甲', '未': '甲', '巳': '庚', '酉': '庚', '丑': '庚'}
# 월간(60월령) 적합도 규칙 — 계절별 월간 오행의 한난값
_WOLGAN_WINTER = {'화': 1.0, '토': 0.8, '목': 0.5, '금': 0.2, '수': 0.2}    # 동절기(해자축인월)
_WOLGAN_SUMMER = {'수': 1.0, '금': 0.7, '토': 0.4, '목': 0.3, '화': 0.0}   # 하절기(사오미월)
_OH_TEMP = {'화': 2, '목': 1, '토': 0, '금': -1, '수': -2}                         # 조후: 오행별 온도
_SAMHAP_GROUPS = ('申子辰', '亥卯未', '寅午戌', '巳酉丑')
_GONGMANG_BASE = {'월지': 1.2, '시지': 0.5, '년지': 0.3}                     # 공망이 걸린 곳별 감점(합 2.0 = 공망 만점)
_HAEGONG_FACTOR = {'충': 0.0, '삼합': 0.0, '육합': 0.5}                      # 해공 시 남는 감점 비율 (0 = 완전 해공)


def _delivery_clamp01(x):
    return max(0.0, min(1.0, x))


def _jo(word, with_batchim, without_batchim):
    """단어 끝 글자에 받침이 있으면 첫 번째, 없으면 두 번째 조사를 붙여 돌려줍니다. 예) _jo('편재', '이', '가') → '편재가'"""
    c = str(word)[-1:]
    has = bool(c) and '가' <= c <= '힣' and (ord(c) - 0xAC00) % 28 != 0
    return f"{word}{with_batchim if has else without_batchim}"


def _wolgan_tugan(mg, mj):
    """월간이 월지 지장간과 얼마나 같은가(투간): 본기 1.0·중기 0.8·여기 0.6, 음양만 다른 같은 오행 0.6·0.5·0.4"""
    j = JIJANGGAN.get(mj, [])
    pos = []
    if j:
        pos.append(('본', j[-1]))
        if len(j) == 3: pos.append(('중', j[1]))
        if len(j) > 1: pos.append(('여', j[0]))
    for k, v in pos:
        if mg == v: return {'본': 1.0, '중': 0.8, '여': 0.6}[k]
    best = 0.0
    for k, v in pos:
        if v != '-' and get_color(mg) == get_color(v): best = max(best, {'본': 0.6, '중': 0.5, '여': 0.4}[k])
    return best


def _wolgan_fit(mg, mj):
    """월간의 월령 적합도(0~1). 동절기는 따뜻한 월간(火·土)이나 근원 투간, 하절기는 서늘한 월간(水·金)이나 근원 투간이 좋음"""
    t = _wolgan_tugan(mg, mj); o = get_color(mg)
    if mj in '亥子丑寅': return max(_WOLGAN_WINTER.get(o, 0.5), 0.9 * t)
    if mj in '巳午未': return max(_WOLGAN_SUMMER.get(o, 0.5), t)
    return 0.6 + 0.4 * t


def _delivery_shin12(*bases_and_target):
    """12신살 길흉 점수(0~1)와 이름. 인자: (기준지지1, [기준지지2, ...], 대상지지) — 기준이 둘이면 평균."""
    *bases, target = bases_and_target
    vals, names = [], []
    for b in bases:
        try:
            nm = get_12_shinsal(b, target)
        except Exception:
            continue
        vals.append(_SHIN12_SCORE.get(nm, 0.5)); names.append(nm)
    return (sum(vals) / len(vals) if vals else 0.5), names


def _delivery_gui(dm, j, label, extra_pos=0.0):
    """한 지지(j)의 귀인·일반신살 점수(0~1)와 설명. (가점: 천을·문창·건록·학당 / 감점: 양인) ※ 공망은 별도 항목에서 봅니다"""
    pos, neg, good, warn = float(extra_pos), 0.0, [], []
    if j in _CHEONEUL_MAP.get(dm, ""): pos += 2; good.append(f"{label}에 천을귀인(귀인의 도움을 받는 기운)이 있음")
    if j == _MUNCHANG_MAP.get(dm): pos += 2; good.append(f"{label}에 문창귀인(총명함과 학업 성취를 돕는 기운)이 있음")
    if j == _GEONROK_MAP.get(dm): pos += 2; good.append(f"{label}에 건록(스스로 서는 든든한 힘)이 있음")
    if get_unsung(dm, j) == '장생': pos += 2; good.append(f"{label}에 학당귀인(배움과 지혜를 돕는 기운)이 있음")
    if j == _YANGIN_MAP.get(dm): neg += 2; warn.append(f"{label}에 양인(기운이 지나치게 강하고 날카로운 기운)이 있음")
    return _delivery_clamp01(0.5 + (pos - neg) / 6.0), good, warn


def _delivery_rel_frac(a, b):
    """두 지지의 충합 점수(0~1)와 설명 태그"""
    t = _delivery_rel_tags(a, b)
    if '충' in t: return 0.0, 'chung'
    if any(x in t for x in ('육합', '반합')): return 1.0, 'hap'
    if any(x in t for x in ('형', '원진', '해', '파')): return 0.3, 'bad'
    if '방합' in t: return 0.85, ''
    if 'same' in t: return 0.6, ''
    if '자형' in t: return 0.5, ''
    return 0.7, ''


def _delivery_gongmang(dm, dj, yj, mj, hj):
    """일주 기준 공망 점수(0~1)와 설명. 공망 지지가 충·합으로 풀리면(해공) 감점을 줄입니다."""
    gm = calculate_gongmang(dm, dj)
    good, warn = [], []
    if not gm or gm == "-":
        return 1.0, good, warn
    jis = {'년지': yj, '월지': mj, '일지': dj, '시지': hj}
    pen = 0.0
    for nm in ('월지', '시지', '년지'):
        x = jis[nm]
        if x not in gm:
            continue
        others = [v for k, v in jis.items() if k != nm]
        factor = 1.0
        if any('충' in _delivery_rel_tags(x, o) for o in others):
            factor = _HAEGONG_FACTOR['충']
        else:
            if any('육합' in _delivery_rel_tags(x, o) for o in others):
                factor = min(factor, _HAEGONG_FACTOR['육합'])
            for grp in _SAMHAP_GROUPS:
                if x in grp and all(c in others for c in grp if c != x):
                    factor = min(factor, _HAEGONG_FACTOR['삼합'])
        pen += _GONGMANG_BASE[nm] * factor
        if factor == 0.0: good.append(f"{nm}의 공망(비어 있는 기운)이 충·합으로 채워짐(해공)")
        elif factor < 1.0: warn.append(f"{nm}에 공망(비어 있는 기운)이 걸렸으나 합으로 일부 풀림")
        else: warn.append(f"{nm}에 공망(비어 있는 기운)이 걸림")
    return _delivery_clamp01(1.0 - pen / sum(_GONGMANG_BASE.values())), good, warn

def _delivery_inner_rel(jis):
    """아기 사주 지지 4개(년·월·일·시) 6쌍의 관계를 점수로 돌려줍니다. (월-일, 일-시 쌍의 합 가점은 일지 점수에 이미 있어 감점만 반영)"""
    pts, good, warn = 0.0, [], []
    for (i, j), w in _INNER_PAIR_W.items():
        a, b = jis[i], jis[j]
        tags = [t for t in _delivery_rel_tags(a, b) if t not in ('귀문', '암합')]
        pr = frozenset((a, b))
        if pr in _GWIMUN_PAIRS: tags.append('귀문')
        if pr in _AMHAP_PAIRS: tags.append('암합')
        e = 0.0
        for t in tags:
            e += -1.0 if t == 'same' else _REL_SCORE_INNER.get(t, 0.0)
        if (i, j) in ((1, 2), (2, 3)):
            e = min(e, 0.0)
        pts += e * w
        bad = [t for t in ('충', '형', '원진', '귀문', '파', '해') if t in tags]
        if bad: warn.append(f"{_INNER_PAIR_NM[(i, j)]} 사이에 {'·'.join(bad)} 관계가 있어 마찰의 기운이 있음")
        elif 'same' in tags: warn.append(f"{_INNER_PAIR_NM[(i, j)]}가 같은 글자({a})로 겹쳐 기운이 쏠림")
    return max(-12.0, min(3.0, pts)), good, warn

def _score_baby_chart(y_p, m_p, d_p, h_p, male_pack, female_pack, parent_dw=None):
    """아기 완성 사주(년·월·일·시)를 100점 만점으로 채점합니다. 일간을 기준으로 7글자를 궁위별로 평가합니다.
    반환: {'total': 합계, 'parts': {항목: 점수}, 'good': [...], 'warn': [...]}"""
    good, warn = [], []
    gans = [y_p[0], m_p[0], d_p[0], h_p[0]]
    jis = [y_p[1], m_p[1], d_p[1], h_p[1]]          # 년·월·일·시
    dm = d_p[0]
    yg, mg, hg = gans[0], gans[1], gans[3]
    yj, mj, dj, hj = jis
    cnt = _delivery_count_oh(gans + jis)

    # ═════════ 일지 (원안 35점 기준 세부 배점을 _W_ILJI 로 환산) ═════════
    un_d = get_unsung(dm, dj); zwa = _UNSUNG_POWER.get(un_d, 0.5)
    if zwa >= 0.8: good.append(f"일주의 일지에서 일간이 든든히 뿌리내림({un_d})")
    elif zwa <= 0.1: warn.append(f"일주의 일지에서 일간의 뿌리가 약함({un_d})")
    ss_d = get_ss(dm, dj); ilji_ss = _SS_QUALITY.get(ss_d, 0.5)
    if ilji_ss >= 1.0: good.append(f"일지에 {_jo(ss_d, '이', '가')} 있어 배우자궁이 안정적")
    elif ilji_ss <= 0.4: warn.append(f"일지에 {_jo(ss_d, '이', '가')} 있어 배우자궁에 주의가 필요함")
    sh_d, sh_names = _delivery_shin12(yj, dj)
    if sh_names and sh_names[0] in ('장성살', '반안살'): good.append(f"일지에 {sh_names[0]}(든든하고 안정된 기운)이 있음")
    elif sh_names and sh_names[0] in ('망신살', '겁살', '재살'): warn.append(f"일지에 {sh_names[0]}(구설이나 손실에 유의할 기운)이 있음")
    gui_d, g1, w1 = _delivery_gui(dm, dj, "일지"); good += g1; warn += w1
    flag = 1.0
    if d_p in _SIPAK_DAEPAE: flag = 0.0; warn.append("십악대패일에 해당하여 이 날은 피하는 것이 좋음")
    elif d_p in BAEKHO_GANJI: flag = 0.4; warn.append("백호대살 일주로 기운이 매우 거셈")
    elif d_p in GOEGANG_ILJU: flag = 0.5; warn.append("괴강 일주로 기운이 지나치게 강함")
    md, kmd = _delivery_rel_frac(mj, dj)
    if kmd == 'chung': warn.append("월지와 일지가 서로 충돌함")
    elif kmd == 'hap': good.append("월지와 일지가 서로 합하여 화합함")
    elif kmd == 'bad': warn.append("월지와 일지 사이에 마찰의 기운이 있음")
    dh, kdh = _delivery_rel_frac(dj, hj)
    if kdh == 'chung': warn.append("일지와 시지가 서로 충돌함")
    elif kdh == 'hap': good.append("일지와 시지가 서로 합하여 화합함")
    p_ilji = (_W_ILJI / 35.0) * (11 * zwa + 9 * ilji_ss + 7 * 4 / 9 * sh_d + 7 * 5 / 9 * gui_d + 3 * flag + 3.5 * md + 1.5 * dh)

    # ═════════ 월지 (원안 17점 기준) ═════════
    un_m = get_unsung(dm, mj); deuk = _UNSUNG_POWER.get(un_m, 0.5)
    if deuk >= 0.8: good.append(f"월령(태어난 달)에서 일간이 힘을 얻는 득령({un_m})")
    elif deuk <= 0.1: warn.append(f"월령(태어난 달)에서 일간의 힘이 약한 상태({un_m})")
    ss_m = get_ss(dm, mj)
    others_ss = [get_ss(dm, c) for c in (yg, mg, hg, yj, dj, hj)]
    if ss_m in _SS_SUNYONG:
        gyeok = 1.0; good.append(f"월지가 {_jo(ss_m, '이라', '라')} 격이 순하게 풀리는 순용격")
    elif ss_m == '비견':
        gyeok = 0.6
    elif ss_m in _SS_JEHWA:
        if any(x in others_ss for x in _SS_JEHWA[ss_m]):
            gyeok = 0.75; good.append(f"월지 {ss_m}의 거친 기운을 다스리는 짝(제화)이 사주 안에 있음")
        else:
            gyeok = 0.25; warn.append(f"월지 {ss_m}의 거친 기운을 다스릴 짝(제화)이 사주 안에 없음")
    else:
        gyeok = 0.5
    if ss_m in [get_ss(dm, g) for g in (yg, mg, hg)]:
        gyeok = min(1.0, gyeok + 0.1)       # 월지의 십성이 천간에 드러남(투출)
    sh_m, _n = _delivery_shin12(yj, dj, mj)
    gui_m, g2, w2 = _delivery_gui(dm, mj, "월지", extra_pos=2.0 if _WOLDEOK_MAP.get(mj) in gans else 0.0)
    if _WOLDEOK_MAP.get(mj) in gans: good.append("월덕귀인(조상의 덕과 복을 받는 기운)이 천간에 드러남")
    good += g2; warn += w2
    p_wolji = (_W_WOLJI / 17.0) * (7 * deuk + 7 * gyeok + 1.5 * sh_m + 1.5 * gui_m)

    # ═════════ 시지 (원안 10점 기준) ═════════
    un_h = get_unsung(dm, hj); pw_h = _UNSUNG_POWER.get(un_h, 0.5)
    if pw_h >= 0.8: good.append(f"시주(자녀궁·말년)에서 일간이 힘을 얻음({un_h})")
    q_hj = _SS_QUALITY.get(get_ss(dm, hj), 0.5)
    sh_h, _n = _delivery_shin12(yj, dj, hj)
    gui_h, g3, w3 = _delivery_gui(dm, hj, "시지"); good += g3; warn += w3
    p_siji = (_W_SIJI / 10.0) * (4 * pw_h + 4 * q_hj + 1 * sh_h + 1 * gui_h)

    # ═════════ 월간 (월령 적합 4 + 십성 2) ═════════
    fit_m = _wolgan_fit(mg, mj)
    q_mg = _SS_QUALITY.get(get_ss(dm, mg), 0.5)
    if fit_m >= 0.9: good.append(f"월간 {mg}이 월령({mj}월)에 꼭 맞는 기운(계절의 한난을 맞추거나 월지의 뿌리가 드러남)")
    elif fit_m <= 0.25: warn.append(f"월간 {mg}이 월령({mj}월)의 계절과 잘 맞지 않음")
    p_wolgan = (_W_WOLGAN / 6.0) * (4 * fit_m + 2 * q_mg)

    # ═════════ 년지 · 시간 · 년간 ═════════
    pw_y = _UNSUNG_POWER.get(get_unsung(dm, yj), 0.5)
    q_yj = _SS_QUALITY.get(get_ss(dm, yj), 0.5)
    gui_y, g4, w4 = _delivery_gui(dm, yj, "년지"); good += g4; warn += w4
    p_nyeonji = (_W_NYEONJI / 6.0) * (2 * pw_y + 2 * q_yj + 2 * gui_y)
    q_hg = _SS_QUALITY.get(get_ss(dm, hg), 0.5)
    root_h = _UNSUNG_POWER.get(get_unsung(hg, hj), 0.5)
    p_sigan = (_W_SIGAN / 4.0) * (2 * q_hg + 2 * root_h)
    q_yg = _SS_QUALITY.get(get_ss(dm, yg), 0.5)
    root_y = _UNSUNG_POWER.get(get_unsung(yg, yj), 0.5)
    p_nyeongan = (_W_NYEONGAN / 2.0) * (1 * q_yg + 1 * root_y)

    # ═════════ 오행 균형 · 조후(8글자 한난 균형) · 공망(해공) ═════════
    missing = sum(1 for v in cnt.values() if v == 0)
    bal = {0: 1.0, 1: 0.7, 2: 0.4}.get(missing, 0.1)
    mx = max(cnt.values())
    if mx >= 5: bal *= 0.4; warn.append("한 가지 오행이 5개 이상으로 지나치게 쏠림")
    elif mx == 4: bal *= 0.7
    if missing == 0: good.append("오행이 빠짐없이 고르게 갖춰짐")
    elif missing >= 3: warn.append("오행이 3가지 이상 비어 있어 한쪽으로 치우침")
    p_oh = _W_OHAENG * 0.5 * bal
    T = sum(_OH_TEMP.get(get_color(c), 0) for c in gans + jis)
    joh = _delivery_clamp01(1.0 - abs(T) / 8.0)
    if abs(T) <= 2: good.append("사주 전체의 차고 더움이 고르게 균형을 이룸")
    elif T <= -6: warn.append("사주 전체가 지나치게 차갑게 치우침")
    elif T >= 6: warn.append("사주 전체가 지나치게 뜨겁게 치우침")
    p_joh = _W_JOHU * 0.5 * joh
    gm_frac, g5, w5 = _delivery_gongmang(dm, dj, yj, mj, hj); good += g5; warn += w5
    p_gm = _W_GONGMANG * gm_frac

    # ═════════ 신강신약(4점): 월지>일지>시지·월간>년지·시간>년간 힘 배점, 신약이면 인성 받침 우대 ═════════
    _W7 = [(yg, 0.8), (mg, 1.2), (hg, 1.0), (yj, 1.0), (mj, 3.0), (dj, 1.5), (hj, 1.2)]
    _tot7 = sum(w for _c, w in _W7)
    _help7 = sum(w for c, w in _W7 if get_ss(dm, c) in ('비견', '겁재', '정인', '편인'))
    _in7 = sum(w for c, w in _W7 if get_ss(dm, c) in ('정인', '편인'))
    ratio = _help7 / _tot7
    in_share = _in7 / _tot7
    bal_s = max(0.0, 1.0 - abs(ratio - 0.5) / 0.5)
    if ratio >= 0.55:
        gangyak = '신강'; g_s = bal_s
        if ratio >= 0.70: warn.append("일간의 힘이 지나치게 강해 기운이 넘침(극신강)")
    elif ratio <= 0.45:
        gangyak = '신약'; g_s = 0.5 * bal_s + 0.5 * _delivery_clamp01(in_share / 0.25)
        if in_share >= 0.2: good.append("일간이 다소 여리지만 인성(어머니 같은 보살핌의 기운)이 든든히 받쳐 줌")
        else: warn.append("일간이 여린데 받쳐 줄 인성(보살핌의 기운)이 부족함")
    else:
        gangyak = '중화'; g_s = 1.0
        good.append("일간의 힘이 지나치지도 모자라지도 않은 중화")
    p_gy = 4.0 * g_s

    # ═════════ 부모와의 조화 (보조) ═════════
    parents = [('아버지', _delivery_parent_info(male_pack)), ('어머니', _delivery_parent_info(female_pack))]
    par_sum = 0.0
    for who, p in parents:
        if p['day_ji']:
            eff, tags = _delivery_rel_effect(dj, p['day_ji'], _REL_SCORE_ILJI, same_bonus=1.0)
            par_sum += eff
            if '충' in tags: warn.append(f"아기 일지가 {who} 일지와 충돌함")
            elif '육합' in tags or '반합' in tags: good.append(f"아기 일지가 {who} 일지와 합하여 정이 깊음")
            par_sum += _delivery_rel_effect(hj, p['day_ji'], _REL_SCORE_SIJI)[0]
            par_sum += _delivery_rel_effect(mj, p['day_ji'], _REL_SCORE_WOLJI)[0]
        if p['year_ji']:
            eff, tags = _delivery_rel_effect(yj, p['year_ji'], _REL_SCORE_TTI, same_bonus=0.5)
            par_sum += eff
            if '충' in tags: warn.append(f"아기 띠가 {who} 띠와 서로 충돌함")
            elif '육합' in tags or '반합' in tags: good.append(f"아기 띠가 {who} 띠와 잘 어울림")
    par_sum = max(-25.0, min(16.0, par_sum))
    lack_w = {k: 0 for k in cnt}; excess_w = {k: 0 for k in cnt}
    for _who, p in parents:
        for k, v in p['cnt'].items():
            if v == 0: lack_w[k] += 1
            if v >= 4: excess_w[k] += 1
    fill = 0.0
    for k in cnt:
        if lack_w[k] and cnt[k] >= 1: fill += 2.0 * lack_w[k]; good.append(f"부모에게 부족한 {k}(오행) 기운을 채워줌")
        if excess_w[k] and cnt[k] >= 3: fill -= 2.0 * excess_w[k]; warn.append(f"부모에게 이미 넘치는 {k}(오행) 기운이 더 쌓임")
    fill = max(-4.0, min(6.0, fill))
    dw_sum = 0.0
    for who, dji in (parent_dw or {}).items():
        if not dji: continue
        e1, t1 = _delivery_rel_effect(dj, dji, _REL_SCORE_DW, same_bonus=0.5)
        e2, _t2 = _delivery_rel_effect(mj, dji, _REL_SCORE_DW, same_bonus=0.0)
        dw_sum += e1 + 0.5 * e2
        if '충' in t1: warn.append(f"출산 시점 {who}의 대운({dji})이 아기 일지와 충돌함")
        elif '육합' in t1 or '반합' in t1: good.append(f"출산 시점 {who}의 대운({dji})이 아기 일지와 합하여 힘이 됨")
    dw_sum = max(-10.0, min(6.0, dw_sum))
    p_par = _W_PARENT * _delivery_clamp01(0.6 + (par_sum + fill + dw_sum) / 40.0)

    parts = {'일지': round(p_ilji, 1), '월지': round(p_wolji, 1), '시지': round(p_siji, 1), '월간': round(p_wolgan, 1),
             '년지': round(p_nyeonji, 1), '시간': round(p_sigan, 1), '년간': round(p_nyeongan, 1),
             '오행': round(p_oh, 1), '조후': round(p_joh, 1), '공망': round(p_gm, 1), '부모조화': round(p_par, 1)}

    # ═════════ 복음(같은 간지 기둥이 겹침) 감점: 겹친 쌍마다 -3점, 최대 -6점 ═════════
    _p4 = [y_p, m_p, d_p, h_p]
    _pairs = sum(1 for i in range(4) for j in range(i + 1, 4) if _p4[i] == _p4[j])
    fukeum = -min(_pairs, 2) * 3.0
    if _pairs:
        _dup = [p for p in dict.fromkeys(_p4) if _p4.count(p) >= 2]
        warn.append(f"{', '.join(_dup)} 같은 기둥이 겹쳐(복음) 기운이 한쪽으로 쏠리고 답답해질 수 있음")
    parts['복음'] = fukeum
    parts['신강신약'] = round(p_gy, 1)
    total = round(p_ilji + p_wolji + p_siji + p_wolgan + p_nyeonji + p_sigan + p_nyeongan + p_oh + p_joh + p_gm + p_par + p_gy + fukeum, 1)

    # ═════════ 지지 6쌍 관계(원진·귀문·암합 등) + 월주·시주의 백호·괴강 ═════════
    inner_pts, g_in, w_in = _delivery_inner_rel(jis)
    sin_pen, w_sin = 0.0, []
    for _nm, _pp in (('월주', m_p), ('시주', h_p)):
        if _pp in BAEKHO_GANJI: sin_pen -= 1.0; w_sin.append(f"{_nm}가 백호대살({_pp})로 기운이 매우 거셈")
        elif _pp in GOEGANG_ILJU: sin_pen -= 1.0; w_sin.append(f"{_nm}가 괴강({_pp})으로 기운이 지나치게 강함")
    parts['지지관계'] = round(inner_pts, 1)
    parts['신살'] = round(sin_pen, 1)
    total = round(total + inner_pts + sin_pen, 1)
    good += g_in
    warn[0:0] = w_in + w_sin      # 심각한 유의점이 AI에게 먼저 전달되도록 맨 앞에 넣음
    return {'total': total, 'parts': parts, 'gangyak': gangyak, 'good': list(dict.fromkeys(good)), 'warn': list(dict.fromkeys(warn))}

def evaluate_baby_chart(y_p, m_p, d_p, h_p, male_pack, female_pack, parent_dw=None):
    """(예전 호출 방식 호환) 합계 점수와 장점·유의점 목록만 돌려줍니다."""
    r = _score_baby_chart(y_p, m_p, d_p, h_p, male_pack, female_pack, parent_dw)
    return r['total'], r['good'], r['warn']

def _delivery_slot_charts(delivery_date):
    """해당 날짜의 12개 시간대별 아기 사주(년·월·일·시)를 만듭니다. (년·월주는 절기 기준)"""
    _, _, d_p = get_ganji_from_date(delivery_date.year, delivery_date.month, delivery_date.day)
    if not d_p or d_p[0] == "?":
        return []
    charts = []
    for slot in _DELIVERY_TIME_SLOTS:
        hh, mm = slot['hm']
        y_p, m_p, _lon = get_true_year_month_pillar(delivery_date.year, delivery_date.month, delivery_date.day, hh, mm)
        h_p = _delivery_hour_pillar(d_p[0], slot['ji'])
        charts.append((slot, y_p, m_p, d_p, h_p))
    return charts

def _delivery_parent_dw_at(parent_dw_info, delivery_dt):
    """출산일(세는 나이 기준) 시점의 부모 각자의 대운을 찾습니다.
    parent_dw_info = {'아버지': {'birth_year': 1993, 'dw': [{'age_range': '6~15세', 'c_hanja': '丁', 'j_hanja': '巳'}, ...]}, '어머니': {...}}"""
    out = {}
    for who, info in (parent_dw_info or {}).items():
        try:
            age = delivery_dt.year - int(info['birth_year']) + 1
            for dw in info['dw']:
                start = int(str(dw['age_range']).split('~')[0])
                if start <= age < start + 10:
                    out[who] = {'ji': dw['j_hanja'], 'gz': dw['c_hanja'] + dw['j_hanja'], 'age': age, 'range': dw['age_range']}
                    break
        except Exception:
            continue
    return out


def get_all_time_scores_for_date(delivery_date, male_pack, female_pack, parent_dw=None):
    """한 날짜의 12개 시간대를 각각 완성 사주로 채점하여 높은 순으로 반환합니다."""
    evaluated = []
    for slot, y_p, m_p, d_p, h_p in _delivery_slot_charts(delivery_date):
        _r = _score_baby_chart(y_p, m_p, d_p, h_p, male_pack, female_pack, parent_dw)
        sc, good, warn = _r['total'], _r['good'], _r['warn']
        evaluated.append({
            'time_str': slot['time_str'], 'ji': slot['ji'], 'score': sc, 'daytime': slot['daytime'], 'parts': _r['parts'],
            'pillars': f"{y_p}년 {m_p}월 {d_p}일 {h_p}시", 'time_pillar': h_p, 'year_pillar': y_p,
            'chart': (y_p, m_p, d_p, h_p), 'hm': slot['hm'],
            'good': good, 'warn': warn,
        })
    evaluated.sort(key=lambda x: x['score'], reverse=True)
    return evaluated

# ── 병원 진료시간표 (분 단위, 월=0 … 일=6) : 기본값은 청주 모태안여성병원 기준 ──
HOSPITAL_HOURS_DEFAULT = {'hours': {0: (540, 1080), 1: (540, 1080), 2: (540, 1080), 3: (540, 1080), 4: (540, 1080),
                                    5: (510, 870), 6: (540, 780)}, 'holiday_open': False}
HOSPITAL_HOURS_24H = {'hours': {w: (0, 1440) for w in range(7)}, 'holiday_open': True}
_SURGERY_LAST_BEFORE_CLOSE = 60   # 수술은 진료 마감 60분 전까지 시작 가능
_SURGERY_MIN_OVERLAP = 45         # 시진이 병원 시간과 45분 이상 겹쳐야 '수술 가능'
_SIJIN_RANGE = {'子': ((-30, 90), (1410, 1530)), '丑': ((90, 210),), '寅': ((210, 330),), '卯': ((330, 450),),
                '辰': ((450, 570),), '巳': ((570, 690),), '午': ((690, 810),), '未': ((810, 930),),
                '申': ((930, 1050),), '酉': ((1050, 1170),), '戌': ((1170, 1290),), '亥': ((1290, 1410),)}
_KR_HOL_CACHE = {}


def _is_kr_holiday(d):
    """대한민국 공휴일(대체공휴일 포함) 여부. holidays 패키지가 없으면 False"""
    try:
        import holidays
        if d.year not in _KR_HOL_CACHE:
            _KR_HOL_CACHE[d.year] = holidays.KR(years=d.year)
        return d in _KR_HOL_CACHE[d.year]
    except Exception:
        return False

def _surgery_ji_for_date(d, hospital_hours, allowed_ji):
    """병원 요일별 진료시간과 공휴일을 반영해 그 날짜에 수술이 가능한 시진 글자들을 돌려줍니다(없으면 빈 글자)."""
    if _is_kr_holiday(d) and not hospital_hours.get('holiday_open'):
        return ""
    h = hospital_hours['hours'].get(d.weekday())
    if not h:
        return ""
    op, cl = h
    last = cl - _SURGERY_LAST_BEFORE_CLOSE if cl < 1440 else cl
    return "".join(j for j, rs in _SIJIN_RANGE.items()
                   if j in allowed_ji and sum(max(0, min(e, last) - max(s, op)) for s, e in rs) >= _SURGERY_MIN_OVERLAP)

def get_optimized_delivery_days(start_date, end_date, male_pack, female_pack, last_period_date=None, period_cycle=30, top_n=5, min_gap_days=21, parent_dw_info=None, baby_gender='미정', delivery_mode='미정', csection_ji='巳午未申', hospital_hours=None):
    """
    출산 희망 기간(start_date~end_date) 안에서 명리적으로 가장 좋은 출산일·시간 TOP N을 찾습니다.
    - male_pack / female_pack : [시주, 일주, 월주, 년주] 순서의 간지 리스트 (예: ["壬子","戊寅","庚申","癸酉"])
    - last_period_date / period_cycle : 마지막 생리 시작일과 주기가 있으면, 배란 예정일에서 계산한
      현실적인 출산 가능 범위(임신 39주 0일~41주 0일, 계획 분만 기준)에 드는 날짜만 후보로 삼고 합궁 가임기간도 계산합니다.
      (생리 시작일을 1일차로 세고, 배란 예정일 = 다음 생리 시작 14일 전. 주기를 더할 때마다 달력상 생리 시작일이 조금씩 앞당겨지는 것도 자동으로 반영됩니다.)
    - 날짜 순위는 (전체 최고 시간대 점수 + 낮 시간대 최고 점수)의 평균으로 정합니다. (제왕절개 가능 시간 반영)
    """
    if (end_date - start_date).days <= 30:   # 이미 임신 중이라 탐색 기간이 짧으면 후보 사이 간격을 좁힘
        min_gap_days = min(min_gap_days, 2)
    today = dt_mod.date.today()
    cycle = int(period_cycle) if period_cycle else 30
    windows = []   # (출산 가능 시작일, 출산 가능 종료일, 배란예정일, 그 주기의 생리 시작일)
    if last_period_date:
        k = 0
        while k < 40:
            cyc_start = last_period_date + dt_mod.timedelta(days=k * cycle)
            ovul = cyc_start + dt_mod.timedelta(days=cycle - 14)
            if ovul >= today:   # 이미 지나간 배란기는 제외
                windows.append((ovul + dt_mod.timedelta(days=_DELIVERY_AFTER_OVULATION_MIN),
                                ovul + dt_mod.timedelta(days=_DELIVERY_AFTER_OVULATION_MAX), ovul, cyc_start))
            if ovul + dt_mod.timedelta(days=_DELIVERY_AFTER_OVULATION_MIN) > end_date:
                break
            k += 1
 
    candidates = []
    cur = start_date
    while cur <= end_date:
        ovul, cyc_start = None, None
        if windows:
            for w_s, w_e, o, c_s in windows:
                if w_s <= cur <= w_e:
                    ovul, cyc_start = o, c_s; break
            if ovul is None:
                cur += dt_mod.timedelta(days=1); continue
        else:
            ovul = cur - dt_mod.timedelta(days=266)
 
        pdw = _delivery_parent_dw_at(parent_dw_info, cur)
        slots = get_all_time_scores_for_date(cur, male_pack, female_pack, {w: v['ji'] for w, v in pdw.items()})
        if not slots:
            cur += dt_mod.timedelta(days=1); continue
        best_any = slots[0]
        _ok_ji = csection_ji if hospital_hours is None else _surgery_ji_for_date(cur, hospital_hours, csection_ji)
        day_slots = [s for s in slots if s['ji'] in _ok_ji]
        cs_closed = (hospital_hours is not None and not day_slots)   # 그 날은 수술 가능한 시간이 없음(휴진일 등)
        if cs_closed and delivery_mode == '제왕절개':
            cur += dt_mod.timedelta(days=1); continue
        best_day = day_slots[0] if day_slots else best_any
        main_slot = best_day if delivery_mode == '제왕절개' else best_any   # 제왕절개면 수술 가능 시간 안의 최고 시각이 대표
        if delivery_mode == '제왕절개':
            rank_score = round(best_day['score'], 1)
        elif delivery_mode == '자연·유도분만':
            rank_score = round(best_any['score'], 1)
        else:
            rank_score = round(best_any['score'] if cs_closed else (best_any['score'] + best_day['score']) / 2.0, 1)
 
        y_p = main_slot['year_pillar']
        candidates.append({
            'date': cur.strftime("%Y-%m-%d"),
            'delivery_dt': cur,
            'weekday_kr': ['월', '화', '수', '목', '금', '토', '일'][cur.weekday()],
            'score': rank_score,
            'four_pillars': main_slot['pillars'],
            'best_time': {'time_str': main_slot['time_str'], 'time_pillar': main_slot['time_pillar'], 'ji': main_slot['ji'], 'score': main_slot['score']},
            'best_any_time': {'time_str': best_any['time_str'], 'time_pillar': best_any['time_pillar'], 'ji': best_any['ji'], 'score': best_any['score'], 'pillars': best_any['pillars'],
                              'good': best_any['good'], 'warn': best_any['warn']},
            'delivery_mode': delivery_mode,
            'cs_closed': cs_closed,
            'best_day_time': {'time_str': best_day['time_str'], 'time_pillar': best_day['time_pillar'], 'ji': best_day['ji'], 'score': best_day['score'], 'pillars': best_day['pillars'],
                              'good': best_day['good'], 'warn': best_day['warn'], 'parts': best_day.get('parts', {}),
                              'same_as_best': (best_day is best_any), 'score_gap': round(best_any['score'] - best_day['score'], 1)},
            'good': main_slot['good'], 'warn': main_slot['warn'],
            'conception_date': (ovul - dt_mod.timedelta(days=1)).strftime("%Y-%m-%d"),   # 합궁 최적일 = 배란 예정 전날
            'conception_start': (ovul - dt_mod.timedelta(days=_FERTILE_DAYS_BEFORE_OVULATION)).strftime("%Y-%m-%d"),
            'conception_end': (ovul + dt_mod.timedelta(days=_FERTILE_DAYS_AFTER_OVULATION)).strftime("%Y-%m-%d"),   # 가임기간 끝 = 배란 다음 날
            'ovulation_date': ovul.strftime("%Y-%m-%d"),
            'cycle_start': cyc_start.strftime("%Y-%m-%d") if cyc_start else None,            # 임신이 시작되는 주기의 생리 시작일
            'period_end': (cyc_start + dt_mod.timedelta(days=6)).strftime("%Y-%m-%d") if cyc_start else None,  # 생리 약 1주일(7일간)
            'next_period': (cyc_start + dt_mod.timedelta(days=cycle)).strftime("%Y-%m-%d") if cyc_start else None,  # 그 주기의 다음 생리 예정일
            'daeun_dir': ({'남아': '순행', '여아': '역행'} if y_p[0] in "甲丙戊庚壬" else {'남아': '역행', '여아': '순행'}),
            'all_time_slots': slots,
            'parent_dw': pdw,
        })
        cur += dt_mod.timedelta(days=1)
 
    # ── 2단계: 1차 점수 상위 후보에만 아기 대운 흐름(5점)을 더해 최종 순위를 정함 ──
    def _apply_flow(item):
        sb = next((x for x in item['all_time_slots'] if x['time_str'] == item['best_time']['time_str']), None)
        if not sb:
            return False
        flows = {}
        for g, key in (('남아', '남성'), ('여아', '여성')):
            bd = get_baby_daewun_info(sb['chart'], item['delivery_dt'], sb['hm'], key)
            sc_, steps_ = _daewun_flow_score(bd['list'], direction=bd['dir'], yong=_baby_yong(sb['chart']))
            flows[g] = {'score': sc_, 'steps': steps_, 'info': bd}
        use = [g for g in ('남아', '여아') if baby_gender in ('미정', g)] or ['남아', '여아']
        flow_pts = round(sum(flows[g]['score'] for g in use) / len(use), 2)
        item['score_stage1'] = item['score']
        item['flow'] = flows
        item['flow_pts'] = flow_pts
        item['score'] = round(item['score'] + flow_pts, 1)
        return True

    candidates.sort(key=lambda x: x['score'], reverse=True)
    head = [c for c in candidates[:30] if _apply_flow(c)]
    head.sort(key=lambda x: x['score'], reverse=True)
    picked = []
    for item in head:
        if not any(abs((item['delivery_dt'] - s['delivery_dt']).days) < min_gap_days for s in picked):
            picked.append(item)
            if len(picked) >= top_n:
                break
    if len(picked) < top_n:       # 상위 30개가 한 시기에 몰려 5개를 못 채우면, 다음 후보들에서 이어서 채움
        for item in candidates[30:150]:
            if any(abs((item['delivery_dt'] - s['delivery_dt']).days) < min_gap_days for s in picked):
                continue
            if _apply_flow(item):
                picked.append(item)
                if len(picked) >= top_n:
                    break
        picked.sort(key=lambda x: x['score'], reverse=True)
    # 뽑힌 날짜에만 아기 대운표 데이터(남아·여아)를 계산해 붙임
    for item in picked:
        slot_best = next((x for x in item['all_time_slots'] if x['time_str'] == item['best_time']['time_str']), None)
        if slot_best:
            item['chart'] = slot_best['chart']
            item['baby_daewun'] = {g: item['flow'][g]['info'] for g in ('남아', '여아')}
            item['score_detail'] = dict(slot_best.get('parts', {}), 대운흐름=item.get('flow_pts', 0.0))
            item['first_samjae'] = get_baby_first_samjae_text(item['delivery_dt'].year, slot_best['chart'][0][1])
    for item in picked:                      # 순위 결정이 끝난 뒤에 표시용 점수로 환산
        item['score_raw'] = item['score']
        disp, top = _score_display(item['score'])
        item['score'] = disp
        item['top_pct'] = top
    return picked

# ── 대운 흐름: 나이대별로 어떤 십성(그룹)의 대운이 어울리는가 (0~1, 박사님이 숫자만 고치시면 됩니다) ──
# 예) 10대는 학업의 인성, 30~50대 활동기에는 식상·재성·관성(식재관·식재·재관), 20대에는 인비식 구조 등을 높게 봅니다.
_DAEWUN_AGE_PREF = {
    15: {'인성': 1.0, '비겁': 0.7, '관성': 0.5, '식상': 0.4, '재성': 0.2},     # 10대
    25: {'식상': 0.9, '비겁': 0.8, '인성': 0.7, '재성': 0.6, '관성': 0.6},     # 20대
    35: {'식상': 1.0, '재성': 1.0, '관성': 0.8, '비겁': 0.6, '인성': 0.5},     # 30대 (활동기)
    45: {'재성': 1.0, '관성': 1.0, '식상': 0.8, '인성': 0.6, '비겁': 0.5},     # 40대 (활동기)
    55: {'관성': 1.0, '재성': 0.9, '인성': 0.8, '식상': 0.7, '비겁': 0.5},     # 50대
}

# 역행 대운 아기용 나이대별 표 — 처음엔 순행 표와 같은 숫자입니다. 박사님이 역행 인생 곡선에 맞게 고치시면 됩니다.
_DAEWUN_AGE_PREF_REV = {k: dict(v) for k, v in _DAEWUN_AGE_PREF.items()}
_DAEWUN_AGE_PREF_REV[15]['관성'] = 0.8   # 역행: 10대 관성도 괜찮다 (박사님 기준)
_REV_FLOW_FACTOR = 1.0   # 역행의 '상생 흐름 구조' 가점 비율 (1.0 = 순행과 같음, 0.5 = 절반)
_DAEWUN_UNSUNG_W = 0.2   # 대운 지지 12운성이 점수에 미치는 비율 (0 = 반영 안 함, 0.2 = 운성이 약하면 최대 약 20% 감점)
_YONG_UP, _GISIN_DOWN = 1.15, 0.85   # 대운 오행이 용신·희신이면 ×1.15, 기신·구신이면 ×0.85 (중화·용신 불분명이면 ×1.0) — 박사님이 숫자만 고치시면 됩니다

_DAEWUN_AGE_WEIGHT = {15: 0.15, 25: 0.20, 35: 0.25, 45: 0.25, 55: 0.15}       # 나이대별 비중 (합 1.0)
_DAEWUN_CYCLE = ('인성', '비겁', '식상', '재성', '관성')                          # 일간 기준 상생의 순환
_DAEWUN_SHORT = {'인성': '인', '비겁': '비', '식상': '식', '재성': '재', '관성': '관'}

_SCORE_DISPLAY = "both"     # "both" = 원점수 + 상위 % 함께 표시 / "percentile" = 백분위로 환산해 표시 / "raw" = 원점수만 표시
_SCORE_REF_Q = [50.54, 56.20, 57.45, 58.17, 58.78, 59.38, 59.76, 60.24, 60.63, 60.97, 61.25, 61.46, 61.67, 61.91, 62.16, 62.35, 62.58, 62.82, 63.14, 63.34, 63.59, 63.82, 64.02, 64.19, 64.39, 64.55, 64.70, 64.88, 65.00, 65.16, 65.31, 65.46, 65.61, 65.76, 65.92, 66.09, 66.19, 66.34, 66.51, 66.64, 66.80, 66.95, 67.10, 67.20, 67.33, 67.44, 67.55, 67.69, 67.83, 67.99, 68.14, 68.25, 68.35, 68.50, 68.63, 68.78, 68.94, 69.05, 69.15, 69.31, 69.46, 69.63, 69.75, 69.85, 70.01, 70.13, 70.22, 70.39, 70.53, 70.68, 70.83, 70.96, 71.09, 71.19, 71.41, 71.61, 71.76, 71.95, 72.16, 72.36, 72.56, 72.80, 73.06, 73.23, 73.45, 73.65, 73.98, 74.23, 74.51, 74.88, 75.11, 75.42, 75.88, 76.19, 76.69, 77.22, 77.87, 78.50, 79.91, 81.16, 85.93]   # 10년치 날짜 2,700개(부모·대운 무작위)의 일 단위 원점수 분포 (0~100 백분위)


def _score_display(raw):
    """원점수를 '전체 출생 시각 중 몇 %에 해당하는가'로 환산한 표시 점수와 상위 %를 돌려줍니다. (순위 정렬에는 쓰지 않음)"""
    q = _SCORE_REF_Q
    if _SCORE_DISPLAY not in ("percentile", "both") or not q or len(q) < 3:
        return raw, None
    if raw <= q[0]: p = 0.0
    elif raw >= q[-1]: p = 100.0
    else:
        k = max(i for i in range(len(q) - 1) if q[i] <= raw)
        span = q[k + 1] - q[k]
        p = k + ((raw - q[k]) / span if span > 0 else 0.0)
    if _SCORE_DISPLAY == "both":
        return raw, round(100.0 - p, 1)
    return round(p, 1), round(100.0 - p, 1)


def _baby_yong(chart):
    """아기 완성 사주 chart=(년주,월주,일주,시주)의 용신·기신 오행. 중화이거나 용신이 불분명하면 None(곱셈 없음)."""
    try:
        y_p, m_p, d_p, h_p = chart
        gans = [h_p[0], d_p[0], m_p[0], y_p[0]]
        jjis = [h_p[1], d_p[1], m_p[1], y_p[1]]
        counts = _delivery_count_oh(gans + jjis)
        mb, ds, db = m_p[1], d_p[0], d_p[1]
        if _judge_strength(counts, mb, ds, db, m_p[0])[0] == '중화':
            return None
        el = get_yongshin_elements(get_yongshin_analysis(counts, mb, ds, db, gans, jjis))
        good = [el[k] for k in ('용신', '희신', '겸용') if el.get(k)]
        bad = [el[k] for k in ('기신', '구신') if el.get(k)]
        return {'good': good, 'bad': bad} if (good or bad) else None
    except Exception:
        return None


def _yong_factor(ch, yong):
    oh = get_color(ch)
    if oh in yong.get('good', ()):
        return _YONG_UP
    if oh in yong.get('bad', ()):
        return _GISIN_DOWN
    return 1.0


def _daewun_flow_score(dw_list, chart=None, direction='순행', yong=None):
    """아기 대운(10~50대)이 나이대별로 얼마나 알맞은 십성(일간 기준)으로 흐르는지 0~_W_DAEWUN점으로 채점합니다.
    각 대운은 천간 0.6 + 지지 0.4 비율로 보며, 상생으로 이어지는 3단계 이상 구조(식재관·인비식·비식재 등)가 나타나면 가점하고 설명에 알려줍니다. 구조는 순행·역행 어느 방향이든 같게 인정합니다.
    반환: (점수, 시기별 설명 목록)"""
    def seg_at(age):
        for dw in dw_list:
            try:
                s0 = int(str(dw['age_range']).split('~')[0])
            except Exception:
                continue
            if s0 <= age < s0 + 10:
                return dw
        return None

    total, steps, seq = 0.0, [], []
    _prefs = _DAEWUN_AGE_PREF_REV if direction == '역행' else _DAEWUN_AGE_PREF
    for age, pref in _prefs.items():
        seg = seg_at(age)
        if not seg:
            total += _DAEWUN_AGE_WEIGHT[age] * 0.5
            continue
        gg, jg = _SS_GROUP.get(seg['ss_gan']), _SS_GROUP.get(seg['ss_ji'])
        _un = seg.get('un_sung', '')
        _unf = (1 - _DAEWUN_UNSUNG_W) + _DAEWUN_UNSUNG_W * _UNSUNG_POWER.get(_un, 0.5)   # 12운성(힘의 크기)
        q = 0.5 * pref.get(gg, 0.5) + 0.5 * pref.get(jg, 0.5) * _unf   # 폭포수: 전반기(천간) 5년 + 후반기(지지) 5년, 운성은 후반기에만 반영
        if yong:   # 용신·기신 반영: 천간 0.5 + 지지 0.5 비율로 곱함
            q *= 0.5 * _yong_factor(seg['c_hanja'], yong) + 0.5 * _yong_factor(seg['j_hanja'], yong)
        total += _DAEWUN_AGE_WEIGHT[age] * q
        seq.append((age, gg))
        label = "매우 알맞음" if q >= 0.85 else ("알맞음" if q >= 0.65 else ("보통" if q >= 0.45 else "아쉬운 편"))
        steps.append(f"{age // 10 * 10}대 {seg['c_hanja']}{seg['j_hanja']}({gg}/{jg}, 운성 {_un}) {label}")
    # 상생으로 이어지는 구조 찾기 — 같은 십성이 이어지는 것은 한 단계로 보고, 인→비→식→재→관 순서로 한 방향으로 이어지면 구조로 인정
    # 시간 순서가 거꾸로(관→재→식→비→인)여도 같은 구조로 인정합니다 (순행·역행은 방향일 뿐 길흉이 아니므로)
    def _distinct(run):
        out = []
        for _, g in run:
            if g and (not out or out[-1] != g):
                out.append(g)
        return out

    def _scan(step):
        best, best_n, i = [], 1, 0
        while i < len(seq):
            run, j = [seq[i]], i + 1
            while j < len(seq):
                prev_g, cur_g = run[-1][1], seq[j][1]
                nxt = _DAEWUN_CYCLE[(_DAEWUN_CYCLE.index(prev_g) + step) % 5] if prev_g in _DAEWUN_CYCLE else None
                if cur_g == prev_g or cur_g == nxt:
                    run.append(seq[j]); j += 1
                else:
                    break
            if len(_distinct(run)) > best_n:
                best, best_n = run, len(_distinct(run))
            i = max(j, i + 1)
        return best, best_n

    fwd, n_f = _scan(+1)
    rev, n_r = _scan(-1)
    best, best_n, reverse = (fwd, n_f, False) if n_f >= n_r else (rev, n_r, True)
    bonus = 0.0
    if best:
        names = [_DAEWUN_SHORT[g] for g in _distinct(best)]      # 시간 순서 그대로 표시
        label = "".join(names) + (" (역행: 거슬러 올라가는 흐름)" if reverse else " (순행: 순탄하게 이어지는 흐름)")
        steps.insert(0, f"흐름 구조: {label} ({best[0][0] // 10 * 10}대~{best[-1][0] // 10 * 10}대에 상생으로 이어짐)")
        if best_n >= 3:                                   # 인비식·식재관·비식재 등 3단계 이상 상생 구조는 가점 (단계당 5%, 최대 20%)
            bonus = min(0.2, 0.05 * (best_n - 1)) * (_REV_FLOW_FACTOR if reverse else 1.0)
    return round(min(1.0, total + bonus) * _W_DAEWUN, 2), steps

def get_baby_daewun_info(chart, delivery_dt, hm, gender):
    """아기 완성 사주 chart=(년주, 월주, 일주, 시주)로 성별(gender='남성'/'여성')별 대운표 데이터를 만듭니다.
    반환: {'dir': '순행'/'역행', 'calc_d': 대운수, 'list': [대운 10개 정보]} (list 형식은 html_views.generate_daewun_layout 과 동일)"""
    y_p, m_p, d_p, _h_p = chart
    ys, yb, ms, mb, ds, db = y_p[0], y_p[1], m_p[0], m_p[1], d_p[0], d_p[1]
    order_dir = 1 if (GAN.index(ys) % 2 == 0) == (gender == '남성') else -1
    base_dt = dt_mod.datetime(delivery_dt.year, delivery_dt.month, delivery_dt.day, hm[0], hm[1])
    adj_mins = get_total_time_adjustment(base_dt)
    utc_dt = base_dt - dt_mod.timedelta(hours=9) + dt_mod.timedelta(minutes=adj_mins)
    calc_d = get_daeun_su_accurate(utc_dt, order_dir)
    c_idx, j_idx = GAN.index(ms), JI.index(mb)
    items = []
    for i in range(10):
        c = GAN[(c_idx + (i + 1) * order_dir) % 10]
        j = JI[(j_idx + (i + 1) * order_dir) % 12]
        val = i * 10 + calc_d
        items.append({
            "age_range": f"{val}~{val + 9}세", "ss_gan": get_ss(ds, c), "c_hanja": c, "c_hangul": c,
            "j_hanja": j, "j_hangul": j, "ss_ji": get_ss(ds, j), "un_sung": get_unsung(ds, j),
            "y_shinsal": get_12_shinsal(yb, j), "d_shinsal": get_12_shinsal(db, j),
            "is_current": False, "is_first": (i == 0),
        })
    return {'dir': "순행" if order_dir == 1 else "역행", 'calc_d': calc_d, 'list': items}


def get_baby_first_samjae_text(birth_year, year_ji):
    """아기가 태어난 다음 해부터 처음 만나는 삼재(3년)의 연도를 알려줍니다. 예) '2036~2038년'"""
    for k in range(1, 13):
        y = birth_year + k
        if get_samjae(year_ji, JI[(y - 1984) % 60 % 12]) != "해당 없음":
            return f"{y}~{y + 2}년"
    return "해당 없음"


def get_earliest_delivery_start(last_period_date, period_cycle=30, today=None):
    """마지막 생리 시작일과 주기로, 앞으로 올 가장 가까운 배란기에 임신했을 때의 가장 이른 출산 가능일(임신 39주 0일)을 돌려줍니다.
    신혼부부·임신을 준비하는 부부의 '탐색 시작일' 기본값으로 쓰입니다."""
    today = today or dt_mod.date.today()
    cycle = int(period_cycle) if period_cycle else 30
    for k in range(0, 40):
        ovul = last_period_date + dt_mod.timedelta(days=k * cycle + cycle - 14)
        if ovul >= today:                      # 이미 지나간 배란기는 제외 (get_optimized_delivery_days 와 같은 기준)
            return ovul + dt_mod.timedelta(days=_DELIVERY_AFTER_OVULATION_MIN)
    return today


def _delivery_conception_text(d):
    """가임기간(임신 가능성이 높은 시기)을 '그 달 생리 시작 예상 → 배란 예정 → 가임기간 → 다음 생리 예정일' 순서로 연도까지 풀어씁니다."""
    def ymd(s):
        return f"{int(s[:4])}년 {int(s[5:7])}월 {int(s[8:10])}일"
    base = (f"가임기간 {ymd(d['conception_start'])} ~ {ymd(d['conception_end'])} (배란 예정일 {ymd(d['ovulation_date'])}, "
            f"임신 가능성이 가장 높은 날 {ymd(d['conception_date'])})")
    if d.get('cycle_start'):
        nxt = f", 다음 생리 예정일 {ymd(d['next_period'])}의 약 2주 전" if d.get('next_period') else ""
        base = (f"그 주기의 생리 시작 예상 {ymd(d['cycle_start'])}(약 1주일간 {ymd(d['cycle_start'])}~{ymd(d['period_end'])}) → ") + base + nxt
    return base

def _pick_good(lst, n=4):
    """장점 목록에서 앞 n개를 고르되, 태어난 달(월령) 관련 장점이 있으면 반드시 포함"""
    lst = list(lst or [])
    key = [x for x in lst if '월령' in x][:1]
    rest = [x for x in lst if x not in key]
    return (key + rest)[:n] if key else lst[:n]

def get_baby_12shinsal_line(chart):
    """아기 완성 사주의 12신살 한 줄. 일지 기준(주)으로 년지·월지·시지를, 년지 기준(보조)으로 일지를 봅니다.
    chart = [년주, 월주, 일주, 시주]. 십성·기둥별 풀이는 아기에게 맞지 않아 신살의 '뜻'만 넣습니다."""
    try:
        yj, mj, dj, hj = [_to_hanja_ji(c[1]) for c in chart]
    except Exception:
        return ""
    parts = []
    for n, j in (("년지", yj), ("월지", mj), ("시지", hj)):
        nm = get_12_shinsal(dj, j)
        d = _S12_BOOK.get(nm)
        if d:
            parts.append(f"{n}({j}) '{nm}': {d['뜻']}")
    if not parts:
        return ""
    ny = get_12_shinsal(yj, dj)
    dy = _S12_BOOK.get(ny)
    tail = f" / (보조) 년지 기준으로 본 일지({dj})는 '{ny}': {dy['뜻']}" if dy else ""
    return "아기 12신살(일지 기준, 주): " + " / ".join(parts) + tail



_SINSAL_DICT = {
    '천을귀인': '어려울 때 도와주는 귀인이 나타나기 쉬운 기운',
    '월덕귀인': '마음이 반듯하고 인덕이 있어 일이 순하게 풀리는 기운',
    '태극귀인': '받쳐 주는 사람이 많고 말년에 복이 모이기 쉬운 기운',
    '천록귀인': '먹고사는 걱정이 덜하고 시험·취업에 힘이 되는 기운',
    '건록': '스스로 서는 힘이 튼튼해 자수성가하기 쉬운 기운',
    '문창귀인': '총명하고 공부와 글에 재능이 있는 기운',
    '문곡귀인': '예술·창작과 감성에 재능이 있는 기운',
    '학당귀인': '배운 것을 직업으로 살려 쓰는 힘이 있는 기운',
    '복성귀인': '복이 따르고 큰 조직에서 능력을 펴기 쉬운 기운',
    '천주귀인': '먹을 복과 재물 복이 트이기 쉬운 기운',
    '암록': '겉으로 드러나지 않게 복과 재물이 따르는 기운',
    '금여록': '배우자 덕이 있고 품위와 귀티가 나는 기운',
    '일덕': '인정스럽고 마음이 너그러워 일이 순탄한 기운',
    '금신': '총명하고 강직해 어려움을 헤쳐 나가는 기운',
    '진신': '좋아하는 일에 집중하고 눈치가 빠르며 얽매이기 싫어하는 기운',
    '간여지동': '독립심과 자기주장이 강해 배우자와 의견이 부딪히기 쉬운 기운',
    '고란살': '혼자 감당하는 기운이 강해 외로움을 일과 사회활동으로 풀면 좋은 기운',
    '백호대살': '기운이 거세 크게 성공하거나 크게 흔들리는 굴곡이 있고 평상심을 지키면 힘이 되는 기운',
    '괴강살': '카리스마와 리더십이 강하고 고집도 함께 센 기운',
    '양인살': '목표의식과 의지가 강한 대신 지나치면 부딪히기 쉬운 기운',
    '비인살': '시작은 잘하나 끈기가 약해지기 쉬운 기운',
    '탕화살': '욱하고 터지기 쉬워 불·뜨거운 것·약물 사고에 조심할 기운',
    '곡각살': '손발·다리를 살피며 조심할 기운',
    '현침살': '말과 글이 날카롭고 예민해 구설에 조심하되 정밀한 기술·예능에 재능이 있는 기운',
    '효신살': '어머니와 인연이 엷거나 마음이 엇갈리기 쉬운 기운',
    '도화살': '사람을 끄는 매력과 사교성이 있는 기운',
    '나체도화': '매력과 끼가 넘쳐 분위기에 흔들리기 쉬운 기운',
    '홍염살': '이성에게 묘한 매력이 있고 분위기를 잘 맞추는 기운',
    '음욕살': '이성에 대한 호기심과 에너지가 강한 기운',
    '의처의부': '배우자에 대한 마음이 깊어 집착과 의심으로 번지기 쉬운 기운',
    '철쇄개금': '남의 막힌 일을 풀어 주는 해결사·상담가의 기운',
    '철사관': '스스로를 볶듯 예민하고 자존심이 강해 마음 건강을 살필 기운',
    '육수살': '머리 회전이 빠르고 셈에 밝으나 서두르면 후회하기 쉬운 기운',
    '교신성': '자기 방식을 지키며 상황을 살피는 기운',
    '교신': '앞날이 불확실해 상황을 살피며 자기 뜻대로 하려는 기운',
    '퇴신': '일을 잘 벌이고 돋보이려다 곧 후회하기 쉬워 멈출 때를 아는 것이 중요한 기운',
    '복신': '때를 기다리며 엎드려 있는 시기라 서두르면 후회하기 쉬운 기운(복을 부르는 신이 아님)',
    '구추방해': '이성 인연이 복잡하게 얽히기 쉬워 사람을 신중히 고르면 좋고,  몸 관리와 사고 조심이 필요한 기운',
    '신병': '예민하고 감수성이 깊어 몸과 마음의 컨디션을 자주 살피면 좋은 기운',
    '남연살': '이성에게 인기가 있고 마음이 흔들리기 쉬워 배우자와의 신뢰와 솔직한 대화가 중요한 기운',
    '여연살': '정이 깊고 인연이 많아 감정이 앞서기 쉬우니 배우자와 서로 마음을 터놓는 것이 중요한 기운',
}
def build_shinsal_dict_str(text):
    """이번 자료(text) 안에 실제로 나온 신살·귀인만 골라 '이름=뜻' 줄로 만들어 줍니다. (긴 이름부터 찾아 '교신'과 '교신성'이 섞이지 않게 함)"""
    t = str(text or "")
    found, masked = set(), t
    for n in sorted(_SINSAL_DICT, key=len, reverse=True):
        if n in masked:
            found.add(n)
            masked = masked.replace(n, "\0")
    if not found:
        return "(이번 자료에 나온 신살·귀인이 없습니다. 신살·귀인의 이름과 뜻은 쓰지 마십시오.)"
    return "\n".join(f"- {n}={_SINSAL_DICT[n]}" for n in _SINSAL_DICT if n in found)



_BABY_SS_MEAN = {
    '비견': "스스로 서려는 마음과 또래·형제와 나란히 가는 기질",
    '겁재': "승부욕과 의리, 친구·형제와 나누고 겨루는 기질",
    '식신': "느긋한 표현력과 손재주, 먹을 복과 낙천적인 기질",
    '상관': "재치와 말솜씨, 틀을 깨는 창의력과 고집스러운 반항기",
    '편재': "활동적이고 사교적이며 넓게 어울리는 기질(육친으로는 아버지)",
    '정재': "알뜰하고 꼼꼼하며 성실하게 쌓아 가는 기질",
    '편관': "책임감과 도전정신, 규율 속에서 단련되는 기질(압박을 느끼기 쉬움)",
    '정관': "예의 바르고 반듯하며 질서를 지키는 기질",
    '편인': "독특한 발상과 직관, 예체능·기술 재능(어머니 곁이 다소 허전할 수 있음)",
    '정인': "배움을 좋아하고 어머니의 보살핌을 잘 받는 안정된 기질(육친으로는 어머니)",
}
_BABY_UN_MEAN = {
    '장생': "순조롭게 시작하고 배움이 빠른 힘",
    '목욕': "감수성과 호기심이 크고 들뜨기 쉬운 힘",
    '관대': "자신감과 패기로 세상에 나서려는 힘",
    '건록': "스스로 일어서는 든든한 자립의 힘",
    '제왕': "기세가 가장 강해 앞장서지만 고집도 센 힘",
    '쇠': "차분하고 원숙하게 물러서서 살피는 힘",
    '병': "섬세하고 예민해 마음을 살펴 줘야 하는 힘",
    '사': "겉으로 드러내기보다 안으로 몰입하는 힘",
    '묘': "속 깊이 간직하고 저장하는 내성적인 힘",
    '절': "한 번 끊고 새로 시작하는 독립적이고 기복 있는 힘",
    '태': "새 가능성을 품고 변화를 받아들이는 힘",
    '양': "보살핌 속에서 천천히 자라는 의지하는 힘",
}

def get_sipsung_dist_fact(chart):
    """1-1 원국 십성 분포 사실문 (일간 기준). 강한 힘·약한 힘·없는 힘과 월지 십성·12운성."""
    try:
        dg = _to_hanja(chart[2][0])
        cols = [("년", chart[0]), ("월", chart[1]), ("일", chart[2]), ("시", chart[3])]
    except Exception:
        return ""
    if not dg:
        return ""
    grp = {"비겁": 0, "식상": 0, "재성": 0, "관성": 0, "인성": 0}
    for nm, (g, j) in cols:
        try:
            gh, jh = _to_hanja(g), _to_hanja_ji(j)
        except Exception:
            continue
        for who, ch in (("천", gh), ("지", jh)):
            if nm == "일" and who == "천":
                continue
            if not ch or ch in ("-", "?"):
                continue
            s = get_ss(dg, ch)
            k = _s12_ss_group(s) if s and s != "-" else None
            if k:
                grp[k] += 1
    if sum(grp.values()) == 0:
        return ""
    strong = [k for k, v in sorted(grp.items(), key=lambda x: -x[1]) if v >= 2][:2]
    none = [k for k, v in grp.items() if v == 0]
    weak = [k for k, v in grp.items() if v == 1]
    out = "원국 십성 분포(일간 기준, 겉 글자와 속 글자 합산): " + " · ".join(f"{k} {v}개" for k, v in grp.items())
    out += " / 강한 힘: " + (", ".join(strong) if strong else "뚜렷하게 치우친 힘 없음")
    out += " / 약한 힘(1개): " + (", ".join(weak) if weak else "없음")
    out += " / 전혀 없는 힘: " + (", ".join(none) if none else "없음")
    try:
        mj = _to_hanja_ji(chart[1][1])
        ms = get_ss(dg, mj)
        mu = get_unsung(dg, mj)
        out += f" / 월지(태어난 달의 글자, 사회·부모형제) 십성: {ms}" + (f", 12운성: {mu}" if mu and mu != "-" else "")
    except Exception:
        pass
    return out

def get_baby_sipsung_unsung_line(chart):
    """아기 완성 사주의 십성·12운성 줄 (일간 기준). 일지=속마음, 월지=부모·사회 환경, 시지=표현 방식과 말년, 년=집안 배경."""
    try:
        dg = _to_hanja(chart[2][0])
        cols = [("년", chart[0]), ("월", chart[1]), ("일", chart[2]), ("시", chart[3])]
    except Exception:
        return ""
    if not dg:
        return ""
    ss_all, parts = [], []
    for nm, (g, j) in cols:
        gh, jh = _to_hanja(g), _to_hanja_ji(j)
        sg = "" if nm == "일" else get_ss(dg, gh)
        sj = get_ss(dg, jh)
        un = get_unsung(dg, jh)
        if sg and sg != "-": ss_all.append(sg)
        if sj and sj != "-": ss_all.append(sj)
        seg = f"{nm}주: "
        if sg and sg != "-": seg += f"천간 {sg}, "
        seg += f"지지 {sj}"
        if un and un != "-": seg += f"·12운성 {un}"
        parts.append(seg)
    grp = {"비겁": 0, "식상": 0, "재성": 0, "관성": 0, "인성": 0}
    for x in ss_all:
        k = _s12_ss_group(x)
        if k: grp[k] += 1
    mom, dad = grp["인성"], ss_all.count("편재")
    out = ["아기 십성·12운성(일간 기준): " + " / ".join(parts)]
    out.append("   └ 십성 분포: " + " · ".join(f"{k} {v}개" for k, v in grp.items())
               + f" / 육친 별: 어머니(인성) {mom}개, 아버지(편재) {dad}개, 형제·또래(비겁) {grp['비겁']}개")
    exp = []
    for nm, label, (g, j) in (("일", "일지(아이의 속마음)", chart[2]), ("월", "월지(부모·사회 환경)", chart[1]), ("시", "시지(표현 방식과 말년)", chart[3])):
        jh = _to_hanja_ji(j); sj = get_ss(dg, jh); un = get_unsung(dg, jh)
        t = f"{label}: " + (f"십성 {sj}={_BABY_SS_MEAN.get(sj, '')}" if sj in _BABY_SS_MEAN else "")
        if un in _BABY_UN_MEAN:
            t += f" / 12운성 {un}={_BABY_UN_MEAN[un]}"
        exp.append(t)
    out.append("   └ 위치별 뜻: " + " | ".join(exp))
    return "\n".join(out)


def get_delivery_facts_str(best_days, baby_gender='미정'):
    """AI에게 넘길 '엔진이 계산한 출산 추천일' 팩트 문자열을 만듭니다. (이 목록 밖의 날짜는 쓰지 못하게 하기 위함)"""
    if not best_days:
        return "(희망 기간 안에서 조건에 맞는 출산 추천일을 찾지 못했습니다. 기간 또는 마지막 생리일 입력을 다시 확인해 주세요.)"
    lines = []
    for i, d in enumerate(best_days, 1):
        dt = d['delivery_dt']
        _gs = [x for x in ('남아', '여아') if baby_gender in ('미정', x)] or ['남아', '여아']
        lines.append(
            f"[{i}순위] {dt.year}년 {dt.month}월 {dt.day}일({d['weekday_kr']}) / 종합 {d['score']}점{(' (전체 출생 시각 중 상위 ' + str(d['top_pct']) + '%)') if d.get('top_pct') is not None else ''} / "
            f"자연분만 추천 {d['best_any_time']['time_str']} (완성 명식 {d['best_any_time']['pillars']}) / "
            f"제왕절개 추천 {d['best_day_time']['time_str']} (완성 명식 {d['best_day_time']['pillars']}) / "
            f"{_delivery_conception_text(d)} / "
            f"아기 대운 방향: {', '.join(x + ' ' + d['daeun_dir'][x] for x in _gs)} / "
            f"장점: {'; '.join(_pick_good(d['good'], 4)) if d['good'] else '특이 장점 없음'} / "
            f"유의점: {'; '.join(d['warn'][:3]) if d['warn'] else '특이 유의점 없음'}"
        )
        _bn, _bd = d.get('best_any_time'), d.get('best_day_time')
        lines.append(f"   └ 손님이 고른 분만 방식: {d.get('delivery_mode', '미정')} (위 '장점'·'유의점'은 {'제왕절개 추천' if d.get('delivery_mode') == '제왕절개' else '자연분만 추천'} 시각 기준)")
        if _bn and _bd:
            if _bd.get('same_as_best'):
                lines.append(f"   └ 시각 비교: 자연분만 추천 시각과 제왕절개 추천 시각이 같은 {_bn['time_str']}입니다.")
            else:
                lines.append(f"   └ 시각 비교: 자연분만 추천 {_bn['time_str']}(시주 {_bn['time_pillar']}, 원점수 {_bn['score']}) / 제왕절개 추천 {_bd['time_str']}(시주 {_bd['time_pillar']}, 원점수 {_bd['score']}) / 원점수 차이 {_bd['score_gap']}점")
                lines.append(f"   └ 자연분만 추천 시각의 장점: {'; '.join(_pick_good(_bn.get('good', []), 3)) or '특이 장점 없음'} / 유의점: {'; '.join(_bn.get('warn', [])[:3]) or '특이 유의점 없음'}")
                lines.append(f"   └ 제왕절개 추천 시각의 장점: {'; '.join(_pick_good(_bd.get('good', []), 3)) or '특이 장점 없음'} / 유의점: {'; '.join(_bd.get('warn', [])[:3]) or '특이 유의점 없음'}")
        if d.get('score_detail'):
            sd = d['score_detail']
            lines.append(f"   └ 점수 구성(만점): 일지 {sd.get('일지', 0)}/{_W_ILJI} · 월지 {sd.get('월지', 0)}/{_W_WOLJI} · 시지 {sd.get('시지', 0)}/{_W_SIJI} · 월간 {sd.get('월간', 0)}/{_W_WOLGAN} · "
                         f"년지 {sd.get('년지', 0)}/{_W_NYEONJI} · 시간 {sd.get('시간', 0)}/{_W_SIGAN} · 년간 {sd.get('년간', 0)}/{_W_NYEONGAN} · 오행 {sd.get('오행', 0)}/{_W_OHAENG} · "
                         f"조후 {sd.get('조후', 0)}/{_W_JOHU} · 공망 {sd.get('공망', 0)}/{_W_GONGMANG} · 대운흐름 {sd.get('대운흐름', 0)}/{_W_DAEWUN} · 부모조화 {sd.get('부모조화', 0)}/{_W_PARENT}")
        if d.get('chart'):
            _s12_line = get_baby_12shinsal_line(d['chart'])
            if _s12_line:
                lines.append("   └ " + _s12_line)
        if d.get('chart'):
            _ss_line = get_baby_sipsung_unsung_line(d['chart'])
            if _ss_line:
                lines.append("   └ " + _ss_line)
        if d.get('flow'):
            for g in _gs:
                f_ = d['flow'][g]
                lines.append(f"   └ {g} 대운 흐름 점수 {f_['score']}/{_W_DAEWUN}: " + "; ".join(f_['steps']))
        if d.get('baby_daewun') and d.get('chart'):
            import sys as _sys, flow_chart as _fc
            _ch = d['chart']
            for g in _gs:
                _t = _fc.yong_stage_text(_sys.modules[__name__], _ch[2][0], [_ch[3][0], _ch[2][0], _ch[1][0], _ch[0][0]],
                                         [_ch[3][1], _ch[2][1], _ch[1][1], _ch[0][1]], dt.year, d['baby_daewun'][g]['list'])
                if _t:
                    lines.append(f"   └ {g} 용신 흐름(나이대별): {_t}")
        if d.get('parent_dw'):
            lines.append("   └ 출산 시점 부모 대운: " + " / ".join(f"{w} {v['age']}세 (대운 {v['range']} {v['gz']})" for w, v in d['parent_dw'].items()))
        if d.get('baby_daewun'):
            for g in _gs:
                bd = d['baby_daewun'][g]
                seq = ", ".join(f"{x['age_range']} {x['c_hanja']}{x['j_hanja']}({x['ss_gan']}/{x['ss_ji']}, {x['un_sung']})" for x in bd['list'][:8])
                lines.append(f"   └ {g} 대운({bd['dir']}, 대운수 {bd['calc_d']}): {seq}")
    return "\n".join(lines)

# ─────────────────────────────────────────────────────────────
# 4-1 타 감명서 비교: 원문에 문장 번호 붙이기 / 보고서에서 번호 지우고 미대조 문장 찾기
# ─────────────────────────────────────────────────────────────
def 원문_번호붙이기(text):
    """타 감명서 원문을 문장 단위로 잘라 [원1], [원2]… 번호를 붙인다. (번호 붙인 글, 문장 개수)를 돌려준다."""
    t = (text or "").strip()
    if not t or t.startswith("(실제 제출된 외부 원문 없음"):
        return text, 0
    조각 = []
    for line in t.splitlines():
        line = line.strip()
        if not line:
            continue
        for s in re.split(r"(?<=[.!?。])\s+", line):
            s = s.strip(" -•·")
            if len(s) >= 3:
                조각.append(s)
    return "\n".join(f"[원{i}] {s}" for i, s in enumerate(조각, 1)), len(조각)

def 원문_번호_정리(ai_text, total):
    """보고서에서 (원3, 원4) 표시를 지우고, 한 번도 인용되지 않은 원문 번호 목록을 돌려준다."""
    pat = re.compile(r"\s*\(원\d+(?:\s*[~\-–]\s*원?\d+)?(?:\s*,\s*원\d+(?:\s*[~\-–]\s*원?\d+)?)*\)")
    cited = set()
    for m in pat.finditer(ai_text):
        for a, b in re.findall(r"원(\d+)(?:\s*[~\-–]\s*원?(\d+))?", m.group()):
            lo = int(a); hi = int(b) if b else lo
            if lo <= hi <= lo + 60:
                cited.update(range(lo, hi + 1))
    missing = [i for i in range(1, total + 1) if i not in cited]
    return pat.sub("", ai_text), missing
