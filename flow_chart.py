# -*- coding: utf-8 -*- ver 90.65
"""
flow_chart.py  —  [ 십성의 흐름 ] 그래프 (새 파일)
- 대운(천간·지지 십성 × 일간 기준 12운성) + 세운(같은 방식)을 원국 위에 더해
  해마다 비겁·식상·재성·관성·인성 힘을 구해 부드러운 곡선으로 그립니다.
- 추가 설치 없음(순수 파이썬 + SVG). 화면과 PDF 모두 같은 모양으로 나옵니다.
- 기존 대운표·세운표·월운표는 건드리지 않습니다.
"""
import math
import re

GROUPS = ["비겁", "식상", "재성", "관성", "인성"]
# 앱 사주표의 오행색과 동일 (html_views .color-목/화/토/금/수)
EL_COLOR = {"목": "#2E7D32", "화": "#C62828", "토": "#F9A825", "금": "#9E9E9E", "수": "#212121"}
EL_HANJA = {"목": "木", "화": "火", "토": "土", "금": "金", "수": "水"}
# 그림 범례에 쓰는 기운의 뜻: 두 가지씩 (육친 관계는 AI 풀이 글에서만 말함)
GROUP_LABEL = {"비겁": "동료·경쟁", "식상": "표현·행동", "재성": "재물·실행", "관성": "책임·직장", "인성": "배움·문서"}

# 12운성 점수표 (박사님 확정, 0~100)
SCORE12 = {"장생": 70, "목욕": 50, "관대": 80, "건록": 90, "제왕": 100, "쇠": 55,
           "병": 30, "사": 15, "묘": 25, "절": 10, "태": 30, "양": 40}
COEF_UNIT = 1.5      # 점수 100 = 1.5배
W_DAEWUN = 10.0      # 대운 천간/지지 기본 힘
W_SEWUN = 4.0        # 세운 천간/지지 기본 힘
W_CHAR = 10.0        # 원국 글자 하나의 힘
W_WOLJI = 15.0       # 월지(월령)는 1.5배
YONG_MIN = 0.5        # 용신 오행이 들어오는 대운·세운 글자는 12운성으로 깎여도 최소 이 배율은 인정 (2026-12-17)
_YO_CACHE = {}       # 사주별 용신 오행 계산 결과 보관
SCALE_CHARS = 85.0   # 8자 기준 고정 눈금 (원국 합계 85점 = 평균 100)
BLANK = ("-", "?", " ", "", None)


def _coef(un):
    return SCORE12.get(un, 60) / 100.0 * COEF_UNIT


def _grp(engine, ds, ch):
    if ch in BLANK:
        return None
    ss = engine.get_ss(ds, ch)
    if not ss or ss == "-":
        return None
    return engine.get_group_ss(ss)


def _add(v, g, w):
    if g in v:
        v[g] += w


# 지지 속 천간의 힘 나누기: 자평명리학 월률분야 사령 일수 (초기·중기·본기)
SAYOUNG = {
    '子': [('壬', 10), ('癸', 20)], '丑': [('癸', 9), ('辛', 3), ('己', 18)],
    '寅': [('戊', 7), ('丙', 7), ('甲', 16)], '卯': [('甲', 10), ('乙', 20)],
    '辰': [('乙', 9), ('癸', 3), ('戊', 18)], '巳': [('戊', 7), ('庚', 7), ('丙', 16)],
    '午': [('丙', 10), ('己', 10), ('丁', 10)], '未': [('丁', 9), ('乙', 3), ('己', 18)],
    '申': [('戊', 7), ('壬', 7), ('庚', 16)], '酉': [('庚', 10), ('辛', 20)],
    '戌': [('辛', 9), ('丁', 3), ('戊', 18)], '亥': [('戊', 7), ('甲', 7), ('壬', 16)],
}


def _add_ji(v, engine, ds, ji, w):
    """지지 하나의 힘 w를 지장간 일수 비율대로 나누어 더함"""
    parts = SAYOUNG.get(ji)
    if not parts:
        return
    tot = float(sum(d for _, d in parts))
    for st, d in parts:
        _add(v, _grp(engine, ds, st), w * d / tot)


def _group_elements(engine, ds):
    """일간 기준 각 십성 그룹의 오행(한글: 목화토금수)"""
    dm = engine.get_color(ds)
    m = {"비겁": dm, "식상": engine._oh_next(dm), "재성": engine._oh_controls(dm),
         "관성": engine._oh_controlled_by(dm), "인성": engine._oh_prev(dm)}
    return m   # {그룹: 오행(한글)}


def _life_last_year(daewun_list, birth_year, max_age=100):
    """그림 가로축의 끝 해: 9번째 대운이 끝나는 해 + 3년 (최대 100세). 대운이 9개 미만이면 100세까지"""
    by = int(birth_year)
    last = by + int(max_age) - 1
    ends = []
    for dw in daewun_list or []:
        m = re.match(r"\s*(\d+)", str(dw.get("age_range", "")))
        if m:
            ends.append(by + int(m.group(1)) - 1 + 9)
    if len(ends) >= 9:
        last = min(last, ends[8] + 3)
    return last


def compute_series(engine, ds, gans, jjis, birth_year, daewun_list, y_from, y_to):
    """해마다 5그룹 점수. 반환: {연도: {그룹: 점수}} (8자 기준 눈금)"""
    scale = 100.0 / (SCALE_CHARS / 5.0)
    base = {g: 0.0 for g in GROUPS}
    for ch in gans:
        _add(base, _grp(engine, ds, ch), W_CHAR)
    for i, ch in enumerate(jjis):
        _add_ji(base, engine, ds, ch, W_WOLJI if i == 2 else W_CHAR)   # [시,일,월,년] 중 월지

    # 대운 구간: 시작 연도 = 출생년 + 대운수 - 1 (앱의 나이 계산과 동일)
    periods = []
    for dw in daewun_list or []:
        m = re.match(r"\s*(\d+)", str(dw.get("age_range", "")))
        if not m:
            continue
        st_y = int(birth_year) + int(m.group(1)) - 1
        periods.append((st_y, st_y + 9, dw))

    _key = (ds, tuple(gans), tuple(jjis))
    if _key not in _YO_CACHE:
        _YO_CACHE[_key] = _yong_oh(engine, ds, gans, jjis)
    ys_el = _YO_CACHE[_key]
    _els = _group_elements(engine, ds)

    def _cy(c, elem):
        """용신 오행이 들어오는 글자는 12운성(절·묘 등)으로 힘이 깎여도 최소 YONG_MIN배는 인정"""
        return max(c, YONG_MIN) if (elem and elem in ys_el) else c

    out = {}
    for y in range(y_from, y_to + 1):
        v = dict(base)
        for st_y, en_y, dw in periods:
            if st_y <= y <= en_y:
                c = _coef(dw.get("un_sung"))
                _gg = engine.get_group_ss(dw.get("ss_gan"))
                _add(v, _gg, W_DAEWUN * _cy(c, _els.get(_gg)))
                _dj = dw.get("j_hanja")
                _add_ji(v, engine, ds, _dj, W_DAEWUN * _cy(c, engine.get_color(SAYOUNG[_dj][-1][0]) if _dj in SAYOUNG else None))
        sg, sj = engine.GAN[(y - 4) % 10], engine.JI[(y - 4) % 12]
        c = _coef(engine.get_unsung(ds, sj))
        _add(v, _grp(engine, ds, sg), W_SEWUN * _cy(c, engine.get_color(sg)))
        _add_ji(v, engine, ds, sj, W_SEWUN * _cy(c, engine.get_color(SAYOUNG[sj][-1][0])))
        out[y] = {g: v[g] * scale for g in GROUPS}
    return out, periods


def _smooth(vals, sigma=1.0, radius=3):
    ker = [math.exp(-(k * k) / (2 * sigma * sigma)) for k in range(-radius, radius + 1)]
    n = len(vals)
    res = []
    for i in range(n):
        s = w = 0.0
        for k, kv in zip(range(-radius, radius + 1), ker):
            j = min(max(i + k, 0), n - 1)
            s += vals[j] * kv
            w += kv
        res.append(s / w)
    return res


def _path(pts, ymin, ymax):
    """점들을 부드러운 곡선(Catmull-Rom → 베지어)으로 잇는 SVG path"""
    if len(pts) < 2:
        return ""
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i > 0 else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0)
        c1y = min(max(c1[1], ymin), ymax)
        c2y = min(max(c2[1], ymin), ymax)
        d += f" C{c1[0]:.1f},{c1y:.1f} {c2[0]:.1f},{c2y:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def _yong_oh(engine, ds, gans, jjis):
    """이 사주의 용신 오행(한글) 목록 — 계산이 안 되면 빈 목록(그림은 그대로 나옵니다)"""
    try:
        cnt = {k: 0 for k in "목화토금수"}
        for c in list(gans) + list(jjis):
            o = engine.get_color(c)
            if o in cnt:
                cnt[o] += 1
        el = engine.get_yongshin_elements(engine.get_yongshin_analysis(cnt, jjis[2], ds, jjis[1], gans=gans, jjis=jjis))
        return [x for x in (el.get("용신"),) if x]   # 용신은 하나만(⭐ 하나). 조후 보충은 희신이라 별표를 달지 않음
    except Exception:
        return []


def _own_line(x0, x1, y, color):
    """용신 자신의 평균(그림에 보이는 구간 전체의 평균)을 나타내는 가는 점선"""
    return (f"<line x1='{x0:.1f}' x2='{x1:.1f}' y1='{y:.1f}' y2='{y:.1f}' stroke='{color}' "
            f"stroke-width='1.2' stroke-dasharray='2,3' stroke-linecap='round'/>")


def _band(xs, vg, va, Y, strong=15):
    """용신 선과 '용신 자신의 평균선' 사이 칠하기: 위 = 초록(평소보다 도움), 아래 = 분홍(평소보다 약함), 차이가 strong 이상이면 진하게"""
    d = {}

    def poly(p, gap):
        k = (gap > 0, abs(gap) >= strong)
        d[k] = d.get(k, "") + "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in p) + "Z "

    for i in range(len(xs) - 1):
        d0, d1 = vg[i] - va[i], vg[i + 1] - va[i + 1]
        a0, a1 = (xs[i], Y(vg[i])), (xs[i + 1], Y(vg[i + 1]))
        b0, b1 = (xs[i], Y(va[i])), (xs[i + 1], Y(va[i + 1]))
        if d0 * d1 < 0:
            t = d0 / (d0 - d1)
            c = (xs[i] + t * (xs[i + 1] - xs[i]), Y(va[i] + t * (va[i + 1] - va[i])))
            poly([a0, b0, c], d0 / 2)
            poly([c, a1, b1], d1 / 2)
        else:
            poly([a0, a1, b1, b0], (d0 + d1) / 2)
    return [f"<path d='{v}' fill='{'#43A047' if up else '#E91E63'}' fill-opacity='{(0.38 if up else 0.28) if strong else (0.2 if up else 0.16)}'/>"
            for (up, strong), v in d.items()]

YONG_LEVELS = ((50, "평소보다 필요한 기운이 아주 풍성하게 들어오는 시기"), (20, "평소보다 도움이 되는 기운이 잘 들어오는 시기"),
               (-20, "평소와 비슷한 고른 흐름의 시기"), (-50, "평소보다 도움이 되는 기운이 조금 적은 시기"),
               (None, "평소보다 필요한 기운이 많이 적어 보완이 필요한 시기"))

def yong_stage_text(engine, ds, gans, jjis, by, daewun_list):
    """나이대(10~60대)별로 용신 기운이 평균 대비 얼마나 들어오는지를 순화한 말로 돌려줍니다 (풀이용 팩트, 계산이 안 되면 빈 글)"""
    try:
        ys = _yong_oh(engine, ds, gans, jjis)
        els = _group_elements(engine, ds)
        grp = [g for g in GROUPS if els[g] in ys]
        if not grp:
            return ""
        data = compute_series(engine, ds, gans, jjis, by, daewun_list, by + 9, by + 68)[0]
        out = []
        # 기준: 다섯 기운 전체 평균이 아니라 '용신 자신의 평소 수준'(10~69세 평균) — 그림의 가는 점선과 같은 기준
        own = sum(sum(data[by + k][g] for g in grp) / len(grp) for k in range(9, 69)) / 60.0
        for a in range(10, 70, 10):
            gaps = [sum(data[by + k][g] for g in grp) / len(grp) - own for k in range(a - 1, a + 9)]
            gap = sum(gaps) / len(gaps)
            out.append(f"{a}대 " + next(t for lim, t in YONG_LEVELS if lim is None or gap >= lim))
        return "; ".join(out)
    except Exception:
        return ""


# ============================================================
# 풀이용 글감: 그림의 '도움이 되는 기운(용신) 선'이 평소보다 센 때·약한 때 (그림과 같은 계산·같은 기준)
# ============================================================
EL_PLAIN = {"목": "나무", "화": "불", "토": "땅", "금": "쇠", "수": "물"}
_COL_NAME = {"목": "초록색", "화": "빨간색", "토": "노란색", "금": "회색", "수": "검은색"}
_TIER_TXT = {2: "평소보다 뚜렷하게 강한 때", 1: "평소보다 조금 강한 때", 0: "평소와 비슷한 때",
             -1: "평소보다 조금 약한 때", -2: "평소보다 뚜렷하게 약한 때"}


def _tier(x, strong=15.0, mild=5.0):
    if x >= strong: return 2
    if x >= mild: return 1
    if x <= -strong: return -2
    if x <= -mild: return -1
    return 0


def _jo(w):
    """조사 은/는 (받침 있으면 은)"""
    c = w[-1]
    return "은" if 0xAC00 <= ord(c) <= 0xD7A3 and (ord(c) - 0xAC00) % 28 else "는"


def _gibok_fact(unit, scope, labels, vals, avg5, cur_i, g, el):
    """vals = 도움이 되는 기운 선(그림에 그려진 값), avg5 = 보라 점선 값. 같은 구간의 평균을 '평소 수준'으로 삼음"""
    n = len(vals)
    own = sum(vals) / n
    gaps = [v - own for v in vals]
    lvl = own - sum(avg5) / len(avg5)
    name = f"{GROUP_LABEL[g]}의 기운({EL_PLAIN.get(el, el)})"
    if lvl <= -10:
        base = "다섯 기운의 평균보다 낮은 편이라 원래 부족한 기운"
    elif lvl >= 10:
        base = "다섯 기운의 평균보다 높은 편이라 비교적 넉넉한 기운"
    else:
        base = "다섯 기운의 평균과 비슷한 수준"
    buckets = {2: [], 1: [], -1: [], -2: []}
    for lab, x in zip(labels, gaps):
        tr = _tier(x)
        if tr:
            buckets[tr].append(lab)
    def j(k):
        return ", ".join(buckets[k]) if buckets[k] else "없음"
    hi = labels[max(range(n), key=lambda i: gaps[i])]
    lo = labels[min(range(n), key=lambda i: gaps[i])]
    cur = ""
    if cur_i is not None and 0 <= cur_i < n:
        vs = "다섯 기운의 평균보다 낮은 편" if vals[cur_i] < avg5[cur_i] - 5 else (
            "다섯 기운의 평균보다 높은 편" if vals[cur_i] > avg5[cur_i] + 5 else "다섯 기운의 평균과 비슷한 편")
        _tr = _tier(gaps[cur_i])
        if _tr > 0 and vs.startswith("다섯 기운의 평균보다 낮은"):
            vs = "여전히 " + vs
        cur = f" 지금 {labels[cur_i]}{_jo(labels[cur_i].split('(')[0])} 이 기운이 {_TIER_TXT[_tr]}이고, 다섯 기운의 평균과 견주면 {vs}입니다."
    flat = ""
    if max(gaps) - min(gaps) < 10:
        flat = f" 이 구간에서 이 기운의 오르내림은 거의 없이 고른 흐름이니, 센 {unit}과 약한 {unit}을 억지로 만들어 말하지 말고 '큰 기복 없이 고른 흐름'이라고 풀이하십시오."
    return (f"[도움이 되는 기운의 흐름(그림과 같은 기준, {scope}): 이 분께 도움이 되는 기운은 '{name}'이고, "
            f"그림에서 이 기운의 선은 ★ 표시가 붙은 {_COL_NAME.get(el, '')} 선이고, 평소 수준은 {base}입니다. "
            f"평소보다 뚜렷하게 강한 {unit}: {j(2)} / 조금 강한 {unit}: {j(1)} / 조금 약한 {unit}: {j(-1)} / 뚜렷하게 약한 {unit}: {j(-2)}. "
            f"가장 강한 {unit}{_jo(unit)} {hi}, 가장 약한 {unit}{_jo(unit)} {lo}입니다.{flat}{cur}]")


def _extra_fact(engine, ds, gans, jjis, g, el, els, unit, scope, labels, vals5):
    """1-2·1-3·1-4용 덧붙임 글감: 타고난 순위(많은 순서)·도움이 되는 기운의 순위와 글자 위치·다른 기운의 큰 변화. vals5 = {기운: 구간별 값 목록}"""
    out = ""
    try:
        _nat = {gr: 0.0 for gr in GROUPS}
        for _ch in gans:
            _add(_nat, _grp(engine, ds, _ch), W_CHAR)
        for _i, _ch in enumerate(jjis):
            _add_ji(_nat, engine, ds, _ch, W_WOLJI if _i == 2 else W_CHAR)
        _sc = 100.0 / (SCALE_CHARS / 5.0)
        _NW = {2: "매우 많음", 1: "많은 편", 0: "보통", -1: "적은 편", -2: "매우 적음"}
        _it = sorted(((_nat[gr] * _sc, gr) for gr in GROUPS), key=lambda t: -t[0])
        _nt = [f"{gr}({GROUP_LABEL[gr]}) {_NW[_tier(v - 100.0, 50.0, 20.0)]}" for v, gr in _it]
        _rk = [t[1] for t in _it].index(g) + 1
        _rk_txt = "가장 많은" if _rk == 1 else ("가장 적은" if _rk == len(_it) else f"{_rk}번째로 많은")
        _pn = ("태어난 시간", "태어난 날", "태어난 달", "태어난 해")
        _pos = [f"{n}의 글자 {c}" for n, c in list(zip(_pn, gans)) + list(zip(_pn, jjis)) if engine.get_color(c) == el]
        _pos_txt = ", ".join(_pos) if _pos else "사주 여덟 글자의 겉에는 없음(풀이에서 이 기운이 겉에 없다고 말하지 말고 '속에 약하게 있다'는 다른 자료가 있을 때만 그렇게 말함)"
        out += (" 타고난 출발점(태어날 때, 사주 여덟 글자만으로 본 다섯 기운, 많은 순서): " + " > ".join(_nt)
                + f" — 도움이 되는 기운({GROUP_LABEL[g]})은 이 중 {_rk_txt} 기운이고, 이 기운의 글자는 {_pos_txt}.")
    except Exception:
        pass
    try:
        _sw = []
        for gr in GROUPS:
            if gr == g or gr not in vals5:
                continue
            v = list(vals5[gr])
            _hi = max(range(len(v)), key=lambda i: v[i])
            _lo = min(range(len(v)), key=lambda i: v[i])
            _sw.append((max(v) - min(v), gr, labels[_hi], labels[_lo]))
        _sw.sort(key=lambda t: -t[0])
        _big = [t for t in _sw if t[0] >= 12][:2]
        if _big:
            out += (f" 다른 기운의 큰 변화(그림과 같은 기준, {scope}): " + " / ".join(
                f"{gr}({GROUP_LABEL[gr]})은 {a}에 가장 높고 {b}에 가장 낮음" for _w, gr, a, b in _big) + ".")
        else:
            out += f" 다른 기운은 {scope} 큰 오르내림 없이 고른 흐름입니다(억지로 변화를 만들어 말하지 말 것)."
    except Exception:
        pass
    return out


def yong_flow_fact(engine, ds, gans, jjis, by, daewun_list, mode, curr_year, curr_month=None, target_date=None, weekly_days_data=None):
    """mode: 'life'(1-1 나이대별) / 'daewun'(1-2 현재 대운 10년) / 'month'(1-3 올해 월별) / 'week'(1-4 이번 주). 계산이 안 되면 빈 글."""
    try:
        by = int(by)
        ys_el = _yong_oh(engine, ds, gans, jjis)
        els = _group_elements(engine, ds)
        gg = [g for g in GROUPS if els[g] in ys_el]
        if not gg:
            return ""
        g = gg[0]
        el = els[g]
        if mode == "life":
            # 그림(1~100세)과 같은 기준: 앞뒤 4년을 더해 계산하고 부드럽게 이은 값으로 나이대·대운별 기복을 구함
            _pad = 4
            _ly = _life_last_year(daewun_list, by)   # 그림 가로축의 끝 해(9대운 조금 넘게까지)
            _yrs = list(range(by - _pad, by + 99 + _pad + 1))
            _data, _periods = compute_series(engine, ds, gans, jjis, by, daewun_list, _yrs[0], _yrs[-1])
            _sm = {gr: _smooth([_data[y][gr] for y in _yrs]) for gr in GROUPS}
            def _val(yr):
                return _sm[g][yr - _yrs[0]]
            def _avg5(yr):
                return sum(_sm[gr][yr - _yrs[0]] for gr in GROUPS) / 5.0
            labels, vals, avg5 = [], [], []
            for a in range(10, 100, 10):
                _ys = range(by + a - 1, by + a + 9)
                labels.append(f"{a}대")
                vals.append(sum(_val(y) for y in _ys) / 10.0)
                avg5.append(sum(_avg5(y) for y in _ys) / 10.0)
            cur_age = curr_year - by + 1
            cur_i = min(max(cur_age // 10 - 1, 0), 8) if 10 <= cur_age < 100 else None
            base_txt = _gibok_fact("나이대", "나이대별", labels, vals, avg5, cur_i, g, el)
            try:
                _ag = list(range(1, 101))
                _yv = [_val(by + _a - 1) for _a in _ag]
                _pk = [(_yv[i], _ag[i]) for i in range(1, 99) if _yv[i] >= _yv[i - 1] and _yv[i] > _yv[i + 1]]
                _pk.sort(key=lambda t: -t[0])
                _top = []
                for _v, _a in _pk:
                    if all(abs(_a - _b) >= 5 for _b in _top):
                        _top.append(_a)
                    if len(_top) == 2:
                        break
                if _top:
                    _s = ", ".join(f"{_a}세" for _a in _top)
                    _k = "가장 강한 나이대는 "
                    _i0 = base_txt.find(_k)
                    if _i0 >= 0:
                        _j0 = base_txt.find(",", _i0)
                        if _j0 > _i0:
                            base_txt = base_txt[:_i0] + f"가장 강한 때는 정점 {_s} 무렵" + base_txt[_j0:]
                    base_txt = base_txt[:-1] + f" 그림에서 이 기운이 가장 높이 오르는 정점: {_s} 무렵(앞의 것이 가장 높음). '가장 강한 때'는 나이대 평균이 아니라 이 정점 나이로 말해 주십시오.]"
            except Exception:
                pass
            own = sum(vals) / len(vals)
            dw_lines = []
            _dwm = []
            for _st, _en, _dw in _periods:
                if _st < by or _st > _ly:
                    continue
                _e = min(_en, _ly)
                _ys = list(range(_st, _e + 1))
                _m = sum(_val(y) for y in _ys) / len(_ys)
                _pk = max(_ys, key=_val)
                _gj = f"{_dw.get('c_hanja', '')}{_dw.get('j_hanja', '')}"
                dw_lines.append(f"{_dw.get('age_range', '')} {_gj}대운: {_TIER_TXT[_tier(_m - own)]}(이 대운에서 가장 센 때는 {_pk - by + 1}세 무렵)")
                _dwm.append((_m, f"{_dw.get('age_range', '')} {_gj}대운"))
            if dw_lines:
                base_txt = base_txt[:-1] + " 대운별 기복(그림과 같은 기준, 그림 끝까지): " + " / ".join(dw_lines) + "]"
            if len(_dwm) >= 2:
                _hi2 = max(_dwm, key=lambda t: t[0])
                _lo2 = min(_dwm, key=lambda t: t[0])
                base_txt = base_txt[:-1] + f" 대운 단위로 비교한 가장 좋은 때(평소선 위 면적이 가장 큰 대운): {_hi2[1]}, 가장 약한 때: {_lo2[1]}. 이 기운이 '가장 강한 때'를 말할 때는 이 대운과 앞의 정점 나이로 말해 주십시오.]"
            # 타고난 출발점: 사주 여덟 글자만으로 본 다섯 기운의 많고 적음 (평균 100 기준)
            try:
                _nat = {gr: 0.0 for gr in GROUPS}
                for _ch in gans:
                    _add(_nat, _grp(engine, ds, _ch), W_CHAR)
                for _i, _ch in enumerate(jjis):
                    _add_ji(_nat, engine, ds, _ch, W_WOLJI if _i == 2 else W_CHAR)
                _sc = 100.0 / (SCALE_CHARS / 5.0)
                _NW = {2: "매우 많음", 1: "많은 편", 0: "보통", -1: "적은 편", -2: "매우 적음"}
                _nt_items = []
                for gr in GROUPS:
                    _nv = _nat[gr] * _sc
                    _nt_items.append((_nv, gr, _NW[_tier(_nv - 100.0, 50.0, 20.0)]))
                _nt_items.sort(key=lambda t: -t[0])
                _nt = [f"{gr}({GROUP_LABEL[gr]}) {w}" for _v, gr, w in _nt_items]
                _rk = [t[1] for t in _nt_items].index(g) + 1
                _rk_txt = "가장 많은" if _rk == 1 else ("가장 적은" if _rk == len(_nt_items) else f"{_rk}번째로 많은")
                _pos = []
                for _pn, _ch in list(zip(("태어난 시간", "태어난 날", "태어난 달", "태어난 해"), gans)) + list(zip(("태어난 시간", "태어난 날", "태어난 달", "태어난 해"), jjis)):
                    if engine.get_color(_ch) == el:
                        _pos.append(f"{_pn}의 글자 {_ch}")
                _pos_txt = ", ".join(_pos) if _pos else "사주 여덟 글자의 겉에는 없음(풀이에서 이 기운이 겉에 없다고 말하지 말고 '속에 약하게 있다'는 다른 자료가 있을 때만 그렇게 말함)"
                base_txt = (base_txt[:-1] + " 타고난 출발점(태어날 때, 사주 여덟 글자만으로 본 다섯 기운, 많은 순서): " + " > ".join(_nt)
                            + f" — 도움이 되는 기운({GROUP_LABEL[g]})은 이 중 {_rk_txt} 기운이고, 이 기운의 글자는 {_pos_txt}. "
                            + "사람마다 출발점이 다르고, 이후 흐르는 시간(대운·세운)이 바뀌면서 다섯 기운의 크기가 달라집니다.]")
            except Exception:
                pass
            # 다섯 기운 각각이 어느 대운에서 평소보다 강하고 약한지 (각 기운 자신의 그림 전체 평균과 견줌)
            _own5 = {gr: sum(_sm[gr][y - _yrs[0]] for y in range(by, _ly + 1)) / float(_ly - by + 1) for gr in GROUPS}
            _MEAN = {"비겁": "동료·친구·자립심", "식상": "표현·재능·활동", "재성": "재물·실행", "관성": "직장·책임·명예", "인성": "배움·문서·남에게 받는 도움"}
            _SH = {2: "뚜렷하게 강함", 1: "조금 강함", -1: "조금 약함", -2: "뚜렷하게 약함"}
            dw5 = []
            for _st, _en, _dw in _periods:
                if _st < by or _st > _ly:
                    continue
                _ys = list(range(_st, min(_en, _ly) + 1))
                _gj = f"{_dw.get('c_hanja', '')}{_dw.get('j_hanja', '')}"
                _items = []
                for gr in GROUPS:
                    _mm = sum(_sm[gr][y - _yrs[0]] for y in _ys) / len(_ys)
                    _tt = _tier(_mm - _own5[gr])
                    if _tt != 0:
                        _items.append((abs(_mm - _own5[gr]), f"{gr}({_MEAN[gr]}) {_SH[_tt]}"))
                _items.sort(key=lambda t: -t[0])
                dw5.append(f"{_dw.get('age_range', '')} {_gj}대운: " + (", ".join(t[1] for t in _items) if _items else "다섯 기운이 모두 평소와 비슷함"))
            if dw5:
                base_txt = base_txt[:-1] + " 다섯 기운별 대운 기복(각 기운 자신의 평소와 견줌): " + " / ".join(dw5) + "]"
            try:
                _cnt = {k: 0 for k in "목화토금수"}
                for _c in list(gans) + list(jjis):
                    _o = engine.get_color(_c)
                    if _o in _cnt:
                        _cnt[_o] += 1
                _el = engine.get_yongshin_elements(engine.get_yongshin_analysis(_cnt, jjis[2], ds, jjis[1], gans=gans, jjis=jjis))
                _og = {v: k for k, v in els.items()}
                def _nm(_o):
                    _gr = _og.get(_o)
                    return f"{GROUP_LABEL[_gr]}의 기운({EL_PLAIN.get(_o, _o)}, 그림에서 {_COL_NAME.get(_o, '')} 선)" if _gr else ""
                _role = []
                for _k, _t in (("희신", "도움이 되는 기운을 키워 주는 이로운 기운"), ("기신", "부담이 되는 기운"), ("구신", "부담이 되는 기운"), ("한신", "보통인 기운")):
                    if _el.get(_k) and _nm(_el[_k]):
                        _role.append(f"{_t}: {_nm(_el[_k])}")
                if _role:
                    base_txt = base_txt[:-1] + " 기운의 역할(그림의 다섯 기운): 도움이 되는 기운: " + _nm(el) + " / " + " / ".join(_role) + "]"
            except Exception:
                pass
            return base_txt
        if mode == "daewun":
            y0, y1 = by, by
            for _st, _en, _dw in compute_series(engine, ds, gans, jjis, by, daewun_list, by, by)[1]:
                if _st <= curr_year <= _en:
                    y0, y1 = max(_st, by), _en
                    break
            pad = 4
            data = compute_series(engine, ds, gans, jjis, by, daewun_list, y0 - pad, y1 + pad)[0]
            yrs = list(range(y0 - pad, y1 + pad + 1))
            sm = {gr: _smooth([data[y][gr] for y in yrs]) for gr in GROUPS}
            sl = slice(pad, len(yrs) - pad)
            vals = sm[g][sl]
            avg5 = [sum(sm[gr][i] for gr in GROUPS) / 5.0 for i in range(len(yrs))][sl]
            labels = [f"{y}년({y - by + 1}세)" for y in yrs[sl]]
            cur_i = (curr_year - y0) if y0 <= curr_year <= y1 else None
            _t = _gibok_fact("해", "현재 대운 10년", labels, vals, avg5, cur_i, g, el)
            return (_t[:-1] + _extra_fact(engine, ds, gans, jjis, g, el, els, "해", "현재 대운 10년", labels, {gr: sm[gr][sl] for gr in GROUPS}) + "]") if _t else _t
        if mode == "month":
            base = compute_series(engine, ds, gans, jjis, by, daewun_list, curr_year, curr_year)[0][curr_year]
            scale = 100.0 / (SCALE_CHARS / 5.0)
            months = []
            for m in range(1, 13):
                try:
                    _, mp, _ = engine.get_true_year_month_pillar(curr_year, m, 15, 12, 0)
                    mg, mj = mp[0], mp[1]
                except Exception:
                    mg, mj = "甲", "子"
                v = dict(base)
                c = _coef(engine.get_unsung(ds, mj))
                _add(v, _grp(engine, ds, mg), W_WOLUN * c * scale)
                _add_ji(v, engine, ds, mj, W_WOLUN * c * scale)
                months.append(v)
            sm = {gr: _smooth([v[gr] for v in months], sigma=0.5, radius=1) for gr in GROUPS}
            vals = sm[g]
            avg5 = [sum(sm[gr][i] for gr in GROUPS) / 5.0 for i in range(12)]
            labels = [f"{m}월" for m in range(1, 13)]
            _t = _gibok_fact("달", f"{curr_year}년 월별", labels, vals, avg5, (curr_month or 1) - 1, g, el)
            return (_t[:-1] + _extra_fact(engine, ds, gans, jjis, g, el, els, "달", f"{curr_year}년 월별", labels, sm) + "]") if _t else _t
        if mode == "week":
            import datetime as _dt
            scale = 100.0 / (SCALE_CHARS / 5.0)
            tdt = _dt.datetime(target_date.year, target_date.month, target_date.day)
            start = tdt - _dt.timedelta(days=(tdt.weekday() + 1) % 7)
            cache, days = {}, []
            wk_kr = ["일", "월", "화", "수", "목", "금", "토"]
            for i in range(7):
                d = start + _dt.timedelta(days=i)
                if d.year not in cache:
                    cache[d.year] = compute_series(engine, ds, gans, jjis, by, daewun_list, d.year, d.year)[0][d.year]
                v = dict(cache[d.year])
                try:
                    _, mp, _ = engine.get_true_year_month_pillar(d.year, d.month, d.day, 12, 0)
                    mg, mj = mp[0], mp[1]
                    c = _coef(engine.get_unsung(ds, mj))
                    _add(v, _grp(engine, ds, mg), W_WOLUN * c * scale)
                    _add_ji(v, engine, ds, mj, W_WOLUN * c * scale)
                except Exception:
                    pass
                wd = (weekly_days_data[i] if weekly_days_data and i < len(weekly_days_data) else {}) or {}
                ig, ij = wd.get("gan"), wd.get("ji")
                if ig and ij:
                    c = _coef(engine.get_unsung(ds, ij))
                    _add(v, _grp(engine, ds, ig), W_ILUN * c * scale)
                    _add_ji(v, engine, ds, ij, W_ILUN * c * scale)
                days.append((d, v))
            sm = {gr: _smooth([x[1][gr] for x in days], sigma=0.5, radius=1) for gr in GROUPS}
            vals = sm[g]
            avg5 = [sum(sm[gr][i] for gr in GROUPS) / 5.0 for i in range(7)]
            labels = [f"{d.month}월 {d.day}일({wk_kr[i]})" for i, (d, _) in enumerate(days)]
            cur_i = next((i for i, (d, _) in enumerate(days) if d.date() == tdt.date()), None)
            _t = _gibok_fact("날", "이번 주", labels, vals, avg5, cur_i, g, el)
            return (_t[:-1] + _extra_fact(engine, ds, gans, jjis, g, el, els, "날", "이번 주", labels, sm) + "]") if _t else _t
    except Exception:
        return ""
    return ""

def _legend(els, COL, ys, extra="", explain=True):
    """그림 위 범례: 다섯 기운 이름을 한 줄로(폰에서는 글자 크기가 화면 폭에 맞춰 줄어듦). 용신 오행에는 이름 뒤에 ★"""
    h = "<div style='white-space:nowrap;'>" + "".join(
        f"<span style='margin:0 min(8px,1cqw); white-space:nowrap; font-size:min(13px,2.6cqw); font-weight:700; color:{COL[g] if els[g] != '토' else '#B07800'};'>"
        f"<span style='display:inline-block; width:min(10px,2.3cqw); height:min(10px,2.3cqw); background:{COL[g]}; margin-right:3px;'></span>"
        f"{EL_HANJA.get(els[g], '')} {GROUP_LABEL.get(g, g)}{'<span style=color:#7B1FA2;font-size:min(17px,3.9cqw);font-weight:900> ★</span>' if els[g] in ys else ''}</span>"
        for g in GROUPS) + "</div>"
    if ys and explain:
        h += f"<div style='font-size:{11 if extra else 12}px; color:#333; margin-top:3px; white-space:normal; letter-spacing:-0.3px; padding:0 6px; line-height:1.5;'>{FLOW_GUIDE_TEXT}{(' · ' + extra) if extra else ''}</div>"
    elif extra:
        h += f"<div style='font-size:11px; color:#333; margin-top:3px;'>{extra}</div>"
    return h

# 그림 설명(범례 아래 두 줄): 그림 안이 아니라 풀이 글 맨 앞에 놓습니다
FLOW_GUIDE_TEXT = ("※ 색깔 선은 다섯 기운의 변화이고, 보라색 별(<span style='color:#7B1FA2; font-size:15px; font-weight:900;'>★</span>)이 붙은 선은 나를 도와주는 기운(용신)입니다.<br>"
                   "※ 보라색 굵은 점선은 다섯 기운의 평균값, 가는 점선은 용신 운의 평균값입니다. 용신 운이 평균값보다 높으면 초록, 낮으면 분홍색입니다.")

def build_flow_html(engine, ds, gans, jjis, birth_year, daewun_list, curr_year,
                    title="[ 다섯 기운의 흐름 ]", max_age=100, mode="life", width=760, focus=None, sub=None, contra=None, height=430):
    """대운표 아래에 붙일 HTML(SVG 포함). 문제가 생기면 빈 문자열을 돌려줘서 화면이 깨지지 않게 합니다."""
    try:
        by = int(birth_year)
        y0 = by                      # 1세
        y1 = by + int(max_age) - 1   # 100세
        if mode == "life":
            y1 = min(y1, _life_last_year(daewun_list, by, max_age))   # 9대운 조금 넘게까지만 표시
        if mode == "daewun":         # 현재 대운 10년만 크게 (1-2 올해 운세용)
            for _st, _en, _dw in compute_series(engine, ds, gans, jjis, by, daewun_list, by, by)[1]:
                if _st <= curr_year <= _en:
                    y0, y1 = max(_st, by), _en
                    break
        els = _group_elements(engine, ds)
        pad = 4
        data, periods = compute_series(engine, ds, gans, jjis, by, daewun_list, y0 - pad, y1 + pad)
        ys = list(range(y0 - pad, y1 + pad + 1))
        sm = {g: _smooth([data[y][g] for y in ys]) for g in GROUPS}
        idx0, idx1 = pad, len(ys) - 1 - pad

        vmax = max(max(sm[g][idx0:idx1 + 1]) for g in GROUPS)
        ymax_v = max(250, int(math.ceil(vmax * 1.08 / 50.0)) * 50)

        W, H = width, height
        L, R, T, B = 40, 16, 16, 104
        pw, ph = W - L - R, H - T - B

        def X(y):
            return L + pw * (y - y0) / float(max(1, y1 - y0))

        def Y(v):
            return T + ph * (1 - min(max(v, 0), ymax_v) / float(ymax_v))

        s = [f"<svg viewBox='0 0 {W} {H}' width='100%' xmlns='http://www.w3.org/2000/svg' "
             f"style='display:block; font-family:\"Noto Sans CJK KR\",\"Malgun Gothic\",sans-serif;'>"]
        COL = {g: EL_COLOR.get(els[g], "#555") for g in GROUPS}
        s.append(f"<rect x='{L}' y='{T}' width='{pw}' height='{ph}' fill='#FFFDF0' stroke='#cfc8b8'/>")
        # 가로 눈금
        step = 50 if ymax_v <= 300 else 100
        for gv in range(0, ymax_v + 1, step):
            yy = Y(gv)
            s.append(f"<line x1='{L}' x2='{L + pw}' y1='{yy:.1f}' y2='{yy:.1f}' stroke='#ececec' stroke-width='1'/>")
            s.append(f"<text x='{L - 6}' y='{yy + 4:.1f}' font-size='11.5' fill='#444' text-anchor='end'>{gv}</text>")
        # 평균 곡선: 그 해 다섯 기운의 평균 (사주+대운+세운에 따라 굴곡)
        _avg = [sum(sm[g][i] for g in GROUPS) / 5.0 for i in range(idx0, idx1 + 1)]
        _ys = _yong_oh(engine, ds, gans, jjis)
        for g in GROUPS:
            if els[g] in _ys:
                _vg = sm[g][idx0:idx1 + 1]
                _own = [sum(_vg) / len(_vg)] * len(_vg)          # 용신 자신의 평균
                s += _band([X(ys[i]) for i in range(idx0, idx1 + 1)], _vg, _own, Y)
                s.append(_own_line(L, L + pw, Y(_own[0]), COL[g]))
        _apts = [(X(ys[idx0 + k]), Y(_avg[k])) for k in range(len(_avg))]
        s.append(f"<path d='{_path(_apts, T, T + ph)}' fill='none' stroke='#7B1FA2' stroke-width='2.2' stroke-dasharray='5,4' stroke-linecap='round'/>")
        # 대운 경계
        for st_y, en_y, dw in periods:
            if y0 < st_y <= y1:
                s.append(f"<line x1='{X(st_y):.1f}' x2='{X(st_y):.1f}' y1='{T}' y2='{T + ph + 82}' stroke='#8a8372' stroke-width='1'/>")
        # 선
        for g in GROUPS:
            pts = [(X(ys[i]), Y(sm[g][i])) for i in range(idx0, idx1 + 1)]
            _main = (not focus) or (g in focus)
            _sub = bool(sub) and (g in sub)
            _w = 2.6 if not focus else (4.2 if _main else 3.0 if _sub else 1.6)
            _con = bool(contra) and (g in contra)
            if _con: _w = 3.4
            _op = 1 if (_main or _sub or _con) else 0.3
            _da = " stroke-dasharray='10,6'" if _con else ""
            s.append(f"<path d='{_path(pts, T, T + ph)}' fill='none' stroke='{COL[g]}' stroke-width='{_w}' opacity='{_op}'{_da} stroke-linecap='round' stroke-linejoin='round'/>")
        # 올해 선
        if y0 <= curr_year <= y1:
            cx = X(curr_year)
            s.append(f"<line x1='{cx:.1f}' x2='{cx:.1f}' y1='{T}' y2='{T + ph}' stroke='#E0A800' stroke-width='2.4'/>")
            lab_x = cx + 5 if cx < L + pw - 70 else cx - 5
            anc = "start" if cx < L + pw - 70 else "end"
            s.append(f"<text x='{lab_x:.1f}' y='{T + 14}' font-size='12' font-weight='700' fill='#8a6a00' text-anchor='{anc}'>올해 {curr_year}</text>")
        # 가로축 글자: 대운이 바뀌는 곳마다 나이와 연도 (1세 시작점도 표시)
        if mode == "daewun":
            for yy_ in range(y0, y1 + 1):
                _cur = (yy_ == curr_year)
                s.append(f"<text x='{X(yy_):.1f}' y='{T + ph + 16}' font-size='{12 if _cur else 11}' font-weight='{900 if _cur else 700}' fill='{'#8a6a00' if _cur else '#333'}' text-anchor='middle'>{yy_}</text>")
                s.append(f"<text x='{X(yy_):.1f}' y='{T + ph + 29}' font-size='10.5' fill='#555' text-anchor='middle'>{yy_ - by + 1}세</text>")
                if _cur:
                    _g, _j = engine.GAN[(yy_ - 4) % 10], engine.JI[(yy_ - 4) % 12]
                    _hk = dict(zip('甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥', list('갑을병정무기경신임계자축인묘진사오미신유술해')))
                    s.append(f"<text x='{X(yy_):.1f}' y='{T + ph + 43}' font-size='12' font-weight='900' fill='#8a6a00' text-anchor='middle'>{_hk.get(_g, _g)}{_hk.get(_j, _j)}</text>")
        else:
            s.append(f"<text x='{X(y0):.1f}' y='{T + ph + 16}' font-size='10.5' fill='#555' text-anchor='middle'>1세</text>")
            s.append(f"<text x='{X(y0):.1f}' y='{T + ph + 29}' font-size='10.5' fill='#555' text-anchor='middle'>{y0}</text>")
        for st_y, en_y, dw in periods:
            if mode != "daewun" and y0 < st_y <= y1:
                s.append(f"<text x='{X(st_y):.1f}' y='{T + ph + 16}' font-size='10.5' fill='#333' font-weight='700' text-anchor='middle'>{st_y - by + 1}세</text>")
                s.append(f"<text x='{X(st_y):.1f}' y='{T + ph + 29}' font-size='10.5' fill='#555' text-anchor='middle'>{st_y}</text>")
        # 대운 간지 (구간 가운데)
        for st_y, en_y, dw in periods:
            a, b = max(st_y, y0), min(en_y + 1, y1)
            if b - a >= 4 and (mode != "daewun" or a <= curr_year <= b):
                mid = (X(a) + X(b)) / 2.0
                cur = st_y <= curr_year <= en_y
                s.append(f"<text x='{mid:.1f}' y='{T + ph + 62}' font-size='{16 if cur else 13}' font-weight='{900 if cur else 600}' "
                         f"fill='{'#3E2723' if cur else '#8a7a5a'}' text-anchor='middle'>{dw.get('c_hanja', '')}{dw.get('j_hanja', '')}<tspan font-size='{11 if cur else 9.5}' font-weight='600'>대운</tspan></text>")
                s.append(f"<text x='{mid:.1f}' y='{T + ph + 77}' font-size='9' fill='#999' text-anchor='middle'>{st_y - by + 1}~{en_y - by + 1}세</text>")
                s.append(f"<text x='{mid:.1f}' y='{T + ph + 90}' font-size='9' fill='#999' text-anchor='middle'>{st_y}~{en_y}년</text>")
        s.append("</svg>")

        legend = _legend(els, COL, _ys, "┅ 점선 = 방해가 되는 기운" if (contra and _ys) else "", explain=False)
        if contra and not _ys:
            legend += "<span style='margin:0 8px; white-space:nowrap; font-size:12px; color:#555;'>┅ 점선 = 방해가 되는 기운</span>"

        cur_vals = ""
        if y0 <= curr_year <= y1:
            i = ys.index(curr_year)
            cur_vals = (f"<div style='text-align:center; font-size:min(13px,2.9cqw); white-space:nowrap; color:#3E2723; margin-top:4px;'>"
                        f"<b>{curr_year}년 · {curr_year - by + 1}세</b> &nbsp; "
                        + " &nbsp; ".join(f"<span style='color:{COL[g] if els[g] != "토" else "#B07800"}; font-weight:700;'>{GROUP_LABEL.get(g, g)} {int(round(data[curr_year][g]))}</span>" for g in GROUPS)
                        + "</div>")
        no_hs = (gans and gans[0] in BLANK) or (jjis and jjis[0] in BLANK)
        note = ("<div style='text-align:center; font-size:min(11px,2.8cqw); white-space:nowrap; color:#888; margin-top:3px;'>"
                "※ 각 기운의 세기 = 타고난 사주 + 10년 대운 + 1년 세운을 더한 값</div>")
        note2 = ("<div style='text-align:center; font-size:min(11px,2.5cqw); white-space:nowrap; color:#888; margin-top:3px;'>"
                 "※ 보라색 굵은 점선 = 다섯 기운의 평균값 &nbsp;&nbsp; ※ 가는 점선 = 용신의 평균값</div>" if _ys else
                 "<div style='text-align:center; font-size:min(11px,2.5cqw); white-space:nowrap; color:#888; margin-top:3px;'>※ 보라색 굵은 점선 = 다섯 기운의 평균값</div>")
        return (f"<div style='margin-top:12px; margin-bottom:10px; font-size:18px; font-weight:900; color:#1A237E;'>{title}</div>"
                f"<div style='width:{'100%' if width == 760 else str(width) + 'px'}; max-width:100%; margin:0 auto 8px auto; border:2px solid #3E2723; container-type:inline-size; background:white; padding:8px 6px 6px 6px; box-sizing:border-box; page-break-inside:avoid;'>"
                f"<div style='text-align:center; margin-bottom:2px;'>{legend}</div>{note}{''.join(s)}{cur_vals}{note2}</div>")
    except Exception:
        return ""


# ============================================================
# 1-3 월운용: 올해 1~12월 월별 그래프 (눈금 확대)
# ============================================================
W_WOLUN = 4.0   # 월운 천간/지지 기본 힘 (세운 4와 같은 크기로 보이도록, 눈금 확대로 변화를 살림)
MIN_SPAN = 80   # 눈금 확대 시 최소 세로 폭 (아주 작은 변화가 과장되지 않게)


def _zoom_axis(vmin, vmax):
    span = max(vmax - vmin, MIN_SPAN)
    mid = (vmax + vmin) / 2.0
    lo = max(0, int(math.floor((mid - span * 0.6) / 10.0)) * 10)
    hi = int(math.ceil((mid + span * 0.6) / 10.0)) * 10
    if hi - lo < MIN_SPAN:
        hi = lo + MIN_SPAN
    return lo, hi


def build_flow_month_html(engine, ds, gans, jjis, birth_year, daewun_list, curr_year, curr_month,
                          title="[ 십성의 흐름 · 올해 월별 ]"):
    try:
        by = int(birth_year)
        els = _group_elements(engine, ds)
        base = compute_series(engine, ds, gans, jjis, by, daewun_list, curr_year, curr_year)[0][curr_year]
        scale = 100.0 / (SCALE_CHARS / 5.0)
        months = []
        for m in range(1, 13):
            try:
                _, mp, _ = engine.get_true_year_month_pillar(curr_year, m, 15, 12, 0)
                mg, mj = mp[0], mp[1]
            except Exception:
                mg, mj = "甲", "子"
            v = dict(base)
            c = _coef(engine.get_unsung(ds, mj))
            _add(v, _grp(engine, ds, mg), W_WOLUN * c * scale)
            _add(v, _grp(engine, ds, mj), W_WOLUN * c * scale)
            months.append((m, mg, mj, v))
        # 올해 평균 대비 오르내림(변화량)으로 바꿔서 월별 차이가 또렷이 보이게 함
        avg = {g: sum(mv[3][g] for mv in months) / 12.0 for g in GROUPS}
        for _m in months:
            _m[3].update({g: _m[3][g] - avg[g] for g in GROUPS})
        mx = max(abs(mv[3][g]) for mv in months for g in GROUPS)
        half = max(20, int(math.ceil(mx * 1.15 / 10.0)) * 10)
        lo, hi = -half, half
        sm = {g: _smooth([mv[3][g] for mv in months], sigma=0.5, radius=1) for g in GROUPS}

        W, H = 760, 400
        L, R, T, B = 40, 16, 16, 74
        pw, ph = W - L - R, H - T - B

        def X(i):
            return L + pw * (i + 0.5) / 12.0

        def Y(v):
            return T + ph * (1 - (min(max(v, lo), hi) - lo) / float(hi - lo))

        COL = {g: EL_COLOR.get(els[g], "#555") for g in GROUPS}
        s = [f"<svg viewBox='0 0 {W} {H}' width='100%' xmlns='http://www.w3.org/2000/svg' "
             f"style='display:block; font-family:\"Noto Sans CJK KR\",\"Malgun Gothic\",sans-serif;'>"]
        s.append(f"<rect x='{L}' y='{T}' width='{pw}' height='{ph}' fill='#FFFDF0' stroke='#cfc8b8'/>")
        step = 5 if hi - lo <= 60 else 10
        for gv in range(lo, hi + 1, step):
            yy = Y(gv)
            s.append(f"<line x1='{L}' x2='{L + pw}' y1='{yy:.1f}' y2='{yy:.1f}' stroke='#ececec' stroke-width='1'/>")
            s.append(f"<text x='{L - 6}' y='{yy + 4:.1f}' font-size='11.5' fill='#444' text-anchor='end'>{gv}</text>")
        s.append(f"<line x1='{L}' x2='{L + pw}' y1='{Y(0):.1f}' y2='{Y(0):.1f}' stroke='#B8902F' stroke-width='1.2' stroke-dasharray='5,4'/>")
        for g in GROUPS:
            pts = [(X(i), Y(sm[g][i])) for i in range(12)]
            s.append(f"<path d='{_path(pts, T, T + ph)}' fill='none' stroke='{COL[g]}' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'/>")
            for i in range(12):
                s.append(f"<circle cx='{X(i):.1f}' cy='{Y(months[i][3][g]):.1f}' r='2.6' fill='{COL[g]}'/>")
        cx = X(curr_month - 1)
        s.append(f"<line x1='{cx:.1f}' x2='{cx:.1f}' y1='{T}' y2='{T + ph}' stroke='#E0A800' stroke-width='2.4'/>")
        anc = "start" if curr_month <= 9 else "end"
        s.append(f"<text x='{cx + (5 if anc == 'start' else -5):.1f}' y='{T + 14}' font-size='12' font-weight='700' fill='#8a6a00' text-anchor='{anc}'>이번 달 {curr_month}월</text>")
        for i, (m, mg, mj, v) in enumerate(months):
            cur = (m == curr_month)
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 17}' font-size='{12 if cur else 10.5}' font-weight='{900 if cur else 600}' fill='{'#8a6a00' if cur else '#444'}' text-anchor='middle'>{m}월</text>")
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 33}' font-size='{11 if cur else 9.5}' font-weight='{800 if cur else 500}' fill='{'#3E2723' if cur else '#8a7a5a'}' text-anchor='middle'>{mg}{mj}</text>")
        s.append("</svg>")
        legend = _legend(els, COL, _ys)
        cv = months[curr_month - 1][3]
        cur_vals = (f"<div style='text-align:center; font-size:min(13px,2.9cqw); white-space:nowrap; color:#3E2723; margin-top:4px;'><b>{curr_year}년 {curr_month}월</b> &nbsp; "
                    + " &nbsp; ".join(f"<span style='color:{COL[g] if els[g] != '토' else '#B07800'}; font-weight:700;'>{GROUP_LABEL.get(g, g)} {int(round(cv[g])):+d}</span>" for g in GROUPS) + "</div>")
        note = ("<div style='text-align:center; font-size:11px; color:#888; margin-top:3px;'>"
                "※ 타고난 사주 위에서 달마다 들어오는 기운에 따른 오르내림입니다. 점선 0 = 올해 평균, 위로 갈수록 그 달에 그 기운이 강해집니다.</div>")
        return (f"<div style='margin-top:12px; margin-bottom:10px; font-size:18px; font-weight:900; color:#1A237E;'>{title}</div>"
                f"<div style='width:100%; border:2px solid #3E2723; container-type:inline-size; background:white; margin-bottom:8px; padding:8px 6px 6px 6px; box-sizing:border-box; page-break-inside:avoid;'>"
                f"<div style='text-align:center; margin-bottom:4px;'>{legend}</div>{''.join(s)}{cur_vals}{note}</div>")
    except Exception:
        return ""


# ============================================================
# 1-2 올해 운세용: 현재 대운 10년, 10년 평균 대비 오르내림
# ============================================================
def build_flow_dev_year_html(engine, ds, gans, jjis, birth_year, daewun_list, curr_year,
                             title="[ 십성의 흐름 · 현재 대운 10년 ]"):
    try:
        by = int(birth_year)
        els = _group_elements(engine, ds)
        periods = compute_series(engine, ds, gans, jjis, by, daewun_list, by, by)[1]
        cur_p = None
        for st_y, en_y, dw in periods:
            if st_y <= curr_year <= en_y:
                cur_p = (max(st_y, by), en_y, dw)
                break
        if not cur_p:
            return ""
        y0, y1, dw = cur_p
        ys = list(range(y0, y1 + 1))
        data = compute_series(engine, ds, gans, jjis, by, daewun_list, y0, y1)[0]
        n = len(ys)
        avg = {g: sum(data[y][g] for y in ys) / float(n) for g in GROUPS}
        dev = {y: {g: data[y][g] - avg[g] for g in GROUPS} for y in ys}
        mx = max(abs(dev[y][g]) for y in ys for g in GROUPS)
        half = max(20, int(math.ceil(mx * 1.15 / 10.0)) * 10)
        lo, hi = -half, half
        sm = {g: _smooth([dev[y][g] for y in ys], sigma=0.5, radius=1) for g in GROUPS}

        W, H = 760, 430
        L, R, T, B = 40, 16, 16, 104
        pw, ph = W - L - R, H - T - B

        def X(i):
            return L + pw * (i + 0.5) / float(n)

        def Y(v):
            return T + ph * (1 - (min(max(v, lo), hi) - lo) / float(hi - lo))

        COL = {g: EL_COLOR.get(els[g], "#555") for g in GROUPS}
        s = [f"<svg viewBox='0 0 {W} {H}' width='100%' xmlns='http://www.w3.org/2000/svg' "
             f"style='display:block; font-family:\"Noto Sans CJK KR\",\"Malgun Gothic\",sans-serif;'>"]
        s.append(f"<rect x='{L}' y='{T}' width='{pw}' height='{ph}' fill='#FFFDF0' stroke='#cfc8b8'/>")
        step = 5 if hi - lo <= 60 else 10
        for gv in range(lo, hi + 1, step):
            yy = Y(gv)
            s.append(f"<line x1='{L}' x2='{L + pw}' y1='{yy:.1f}' y2='{yy:.1f}' stroke='#ececec' stroke-width='1'/>")
            s.append(f"<text x='{L - 6}' y='{yy + 4:.1f}' font-size='11.5' fill='#444' text-anchor='end'>{gv}</text>")
        s.append(f"<line x1='{L}' x2='{L + pw}' y1='{Y(0):.1f}' y2='{Y(0):.1f}' stroke='#B8902F' stroke-width='1.2' stroke-dasharray='5,4'/>")
        for g in GROUPS:
            pts = [(X(i), Y(sm[g][i])) for i in range(n)]
            s.append(f"<path d='{_path(pts, T, T + ph)}' fill='none' stroke='{COL[g]}' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'/>")
            for i, y in enumerate(ys):
                s.append(f"<circle cx='{X(i):.1f}' cy='{Y(dev[y][g]):.1f}' r='2.6' fill='{COL[g]}'/>")
        hk = dict(zip('甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥', list('갑을병정무기경신임계자축인묘진사오미신유술해')))
        for i, y in enumerate(ys):
            cur = (y == curr_year)
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 16}' font-size='{11.5 if cur else 10}' font-weight='{900 if cur else 500}' fill='{'#8a6a00' if cur else '#555'}' text-anchor='middle'>{y}</text>")
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 29}' font-size='10.5' fill='#555' text-anchor='middle'>{y - by + 1}세</text>")
            if cur:
                sg, sj = engine.GAN[(y - 4) % 10], engine.JI[(y - 4) % 12]
                s.append(f"<text x='{X(i):.1f}' y='{T + ph + 43}' font-size='12' font-weight='900' fill='#8a6a00' text-anchor='middle'>{hk.get(sg, sg)}{hk.get(sj, sj)}</text>")
        ci = ys.index(curr_year)
        cx = X(ci)
        s.append(f"<line x1='{cx:.1f}' x2='{cx:.1f}' y1='{T}' y2='{T + ph}' stroke='#E0A800' stroke-width='2.4'/>")
        anc = "start" if ci < n - 3 else "end"
        s.append(f"<text x='{cx + (5 if anc == 'start' else -5):.1f}' y='{T + 14}' font-size='12' font-weight='700' fill='#8a6a00' text-anchor='{anc}'>올해 {curr_year}</text>")
        mid = L + pw / 2.0
        s.append(f"<text x='{mid:.1f}' y='{T + ph + 62}' font-size='16' font-weight='900' fill='#3E2723' text-anchor='middle'>{dw.get('c_hanja', '')}{dw.get('j_hanja', '')}<tspan font-size='11' font-weight='600'>대운</tspan></text>")
        s.append(f"<text x='{mid:.1f}' y='{T + ph + 77}' font-size='9' fill='#999' text-anchor='middle'>{y0 - by + 1}~{y1 - by + 1}세</text>")
        s.append(f"<text x='{mid:.1f}' y='{T + ph + 90}' font-size='9' fill='#999' text-anchor='middle'>{y0}~{y1}년</text>")
        s.append("</svg>")
        legend = _legend(els, COL, _ys)
        cv = dev[curr_year]
        cur_vals = (f"<div style='text-align:center; font-size:min(13px,2.9cqw); white-space:nowrap; color:#3E2723; margin-top:4px;'><b>{curr_year}년 · {curr_year - by + 1}세</b> &nbsp; "
                    + " &nbsp; ".join(f"<span style='color:{COL[g] if els[g] != '토' else '#B07800'}; font-weight:700;'>{GROUP_LABEL.get(g, g)} {int(round(cv[g])):+d}</span>" for g in GROUPS) + "</div>")
        note = ("<div style='text-align:center; font-size:11px; color:#888; margin-top:3px;'>"
                "※ 타고난 사주와 지금의 큰 흐름 위에서, 해마다 들어오는 기운에 따른 오르내림입니다. 점선 0 = 10년 평균, 위로 갈수록 그 해에 그 기운이 강해집니다.</div>")
        return (f"<div style='margin-top:12px; margin-bottom:10px; font-size:18px; font-weight:900; color:#1A237E;'>{title}</div>"
                f"<div style='width:100%; border:2px solid #3E2723; container-type:inline-size; background:white; margin-bottom:8px; padding:8px 6px 6px 6px; box-sizing:border-box; page-break-inside:avoid;'>"
                f"<div style='text-align:center; margin-bottom:4px;'>{legend}</div>{''.join(s)}{cur_vals}{note}</div>")
    except Exception:
        return ""


# ============================================================
# 1-2 · 1-3 최종판: 1-1과 같은 절대값 눈금(0~300, 점선 100)으로 기간만 잘라서 보여줍니다.
# (위쪽에 있던 같은 이름의 옛 함수들은 이 아래 새 함수가 대신합니다)
# ============================================================
FLOW_WIDTH = 760   # 1-2, 1-3, 1-4 그림의 가로 폭 (760이면 페이지 폭에 꽉 차고 범례가 한 줄로 나옴. 숫자를 줄이면 더 좁고 가파르게 보임)


def build_flow_dev_year_html(engine, ds, gans, jjis, birth_year, daewun_list, curr_year,
                             title="[ 다섯 기운의 흐름 · 현재 대운 10년 ]"):
    return build_flow_html(engine, ds, gans, jjis, birth_year, daewun_list, curr_year,
                           title=title, mode="daewun", width=FLOW_WIDTH)


def build_flow_month_html(engine, ds, gans, jjis, birth_year, daewun_list, curr_year, curr_month,
                          title="[ 다섯 기운의 흐름 · 올해 월별 ]"):
    try:
        by = int(birth_year)
        els = _group_elements(engine, ds)
        base = compute_series(engine, ds, gans, jjis, by, daewun_list, curr_year, curr_year)[0][curr_year]
        scale = 100.0 / (SCALE_CHARS / 5.0)
        months = []
        for m in range(1, 13):
            try:
                _, mp, _ = engine.get_true_year_month_pillar(curr_year, m, 15, 12, 0)
                mg, mj = mp[0], mp[1]
            except Exception:
                mg, mj = "甲", "子"
            v = dict(base)
            c = _coef(engine.get_unsung(ds, mj))
            _add(v, _grp(engine, ds, mg), W_WOLUN * c * scale)
            _add_ji(v, engine, ds, mj, W_WOLUN * c * scale)
            months.append((m, mg, mj, v))
        sm = {g: _smooth([mv[3][g] for mv in months], sigma=0.5, radius=1) for g in GROUPS}
        vmax = max(max(sm[g]) for g in GROUPS)
        ymax_v = max(250, int(math.ceil(vmax * 1.08 / 50.0)) * 50)

        W, H = FLOW_WIDTH, 380
        L, R, T, B = 40, 16, 16, 58
        pw, ph = W - L - R, H - T - B

        def X(i):
            return L + pw * (i + 0.5) / 12.0

        def Y(v):
            return T + ph * (1 - min(max(v, 0), ymax_v) / float(ymax_v))

        COL = {g: EL_COLOR.get(els[g], "#555") for g in GROUPS}
        _hk = dict(zip('甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥', list('갑을병정무기경신임계자축인묘진사오미신유술해')))
        s = [f"<svg viewBox='0 0 {W} {H}' width='100%' xmlns='http://www.w3.org/2000/svg' "
             f"style='display:block; font-family:\"Noto Sans CJK KR\",\"Malgun Gothic\",sans-serif;'>"]
        s.append(f"<rect x='{L}' y='{T}' width='{pw}' height='{ph}' fill='#FFFDF0' stroke='#cfc8b8'/>")
        step = 50 if ymax_v <= 300 else 100
        for gv in range(0, ymax_v + 1, step):
            yy = Y(gv)
            s.append(f"<line x1='{L}' x2='{L + pw}' y1='{yy:.1f}' y2='{yy:.1f}' stroke='#ececec' stroke-width='1'/>")
            s.append(f"<text x='{L - 6}' y='{yy + 4:.1f}' font-size='11.5' fill='#444' text-anchor='end'>{gv}</text>")
        _avg = [sum(sm[g][i] for g in GROUPS) / 5.0 for i in range(12)]
        _ys = _yong_oh(engine, ds, gans, jjis)
        for g in GROUPS:
            if els[g] in _ys:
                _own = [sum(sm[g]) / len(sm[g])] * 12            # 용신 자신의 평균
                s += _band([X(i) for i in range(12)], sm[g], _own, Y)
                s.append(_own_line(L, L + pw, Y(_own[0]), COL[g]))
        s.append(f"<path d='{_path([(X(i), Y(_avg[i])) for i in range(12)], T, T + ph)}' fill='none' stroke='#7B1FA2' stroke-width='2.2' stroke-dasharray='5,4' stroke-linecap='round'/>")
        for g in GROUPS:
            pts = [(X(i), Y(sm[g][i])) for i in range(12)]
            s.append(f"<path d='{_path(pts, T, T + ph)}' fill='none' stroke='{COL[g]}' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'/>")
        for i, (m, mg, mj, v) in enumerate(months):
            cur = (m == curr_month)
            if cur:
                s.append(f"<line x1='{X(i):.1f}' x2='{X(i):.1f}' y1='{T}' y2='{T + ph}' stroke='#E0A800' stroke-width='2.4'/>")
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 16}' font-size='{12 if cur else 10.5}' font-weight='{900 if cur else 500}' fill='{'#8a6a00' if cur else '#555'}' text-anchor='middle'>{m}월</text>")
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 30}' font-size='{11 if cur else 9.5}' font-weight='{800 if cur else 500}' fill='{'#8a6a00' if cur else '#888'}' text-anchor='middle'>{_hk.get(mg, mg)}{_hk.get(mj, mj)}</text>")
        s.append("</svg>")

        legend = _legend(els, COL, _ys)
        cm = months[min(max(curr_month, 1), 12) - 1][3]
        cur_vals = (f"<div style='text-align:center; font-size:min(13px,2.9cqw); white-space:nowrap; color:#3E2723; margin-top:4px;'>"
                    f"<b>{curr_year}년 {curr_month}월</b> &nbsp; "
                    + " &nbsp; ".join(f"<span style='color:{COL[g] if els[g] != '토' else '#B07800'}; font-weight:700;'>{GROUP_LABEL.get(g, g)} {int(round(cm[g]))}</span>" for g in GROUPS)
                    + "</div>")
        note = ("<div style='text-align:center; font-size:11px; color:#888; margin-top:3px;'>"
                "※ 앞의 큰 그림과 같은 눈금입니다. 점수 = 타고난 사주 + 큰 흐름 + 올해의 흐름 + 달마다 들어오는 기운. 점선 100 = 기준선</div>")
        return (f"<div style='margin-top:12px; margin-bottom:10px; font-size:18px; font-weight:900; color:#1A237E;'>{title}</div>"
                f"<div style='width:{W}px; max-width:100%; margin:0 auto 8px auto; border:2px solid #3E2723; container-type:inline-size; background:white; padding:8px 6px 6px 6px; box-sizing:border-box; page-break-inside:avoid;'>"
                f"<div style='text-align:center; margin-bottom:4px;'>{legend}</div>{''.join(s)}{cur_vals}{note}</div>")
    except Exception:
        return ""


# ============================================================
# 1-4 최종판: 이번 주 7일(일~토) 그래프 — 1-1과 같은 절대값 눈금
# 값 = 타고난 사주 + 큰 흐름 + 올해 흐름 + 그 달의 기운 + 그날의 기운
# ============================================================
W_ILUN = 2.0    # 일진 천간/지지 기본 힘


def build_flow_week_html(engine, ds, gans, jjis, birth_year, daewun_list, target_date, weekly_days_data,
                         title="[ 다섯 기운의 흐름 · 이번 주 ]"):
    try:
        import datetime as _dt
        by = int(birth_year)
        els = _group_elements(engine, ds)
        scale = 100.0 / (SCALE_CHARS / 5.0)
        tdt = _dt.datetime(target_date.year, target_date.month, target_date.day)
        start = tdt - _dt.timedelta(days=(tdt.weekday() + 1) % 7)
        base_cache, days = {}, []
        for i in range(7):
            d = start + _dt.timedelta(days=i)
            if d.year not in base_cache:
                base_cache[d.year] = compute_series(engine, ds, gans, jjis, by, daewun_list, d.year, d.year)[0][d.year]
            v = dict(base_cache[d.year])
            try:
                _, mp, _ = engine.get_true_year_month_pillar(d.year, d.month, d.day, 12, 0)
                mg, mj = mp[0], mp[1]
                c = _coef(engine.get_unsung(ds, mj))
                _add(v, _grp(engine, ds, mg), W_WOLUN * c * scale)
                _add_ji(v, engine, ds, mj, W_WOLUN * c * scale)
            except Exception:
                pass
            wd = weekly_days_data[i] if i < len(weekly_days_data) else {}
            ig, ij = wd.get("gan"), wd.get("ji")
            if ig and ij:
                c = _coef(engine.get_unsung(ds, ij))
                _add(v, _grp(engine, ds, ig), W_ILUN * c * scale)
                _add_ji(v, engine, ds, ij, W_ILUN * c * scale)
            days.append((d, ig, ij, v, d.date() == tdt.date(), wd.get("weekday_kr", "")))
        sm = {g: _smooth([x[3][g] for x in days], sigma=0.5, radius=1) for g in GROUPS}
        vmax = max(max(sm[g]) for g in GROUPS)
        ymax_v = max(250, int(math.ceil(vmax * 1.08 / 50.0)) * 50)

        W, H = FLOW_WIDTH, 380
        L, R, T, B = 40, 16, 16, 62
        pw, ph = W - L - R, H - T - B

        def X(i):
            return L + pw * (i + 0.5) / 7.0

        def Y(v):
            return T + ph * (1 - min(max(v, 0), ymax_v) / float(ymax_v))

        COL = {g: EL_COLOR.get(els[g], "#555") for g in GROUPS}
        _hk = dict(zip('甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥', list('갑을병정무기경신임계자축인묘진사오미신유술해')))
        s = [f"<svg viewBox='0 0 {W} {H}' width='100%' xmlns='http://www.w3.org/2000/svg' "
             f"style='display:block; font-family:\"Noto Sans CJK KR\",\"Malgun Gothic\",sans-serif;'>"]
        s.append(f"<rect x='{L}' y='{T}' width='{pw}' height='{ph}' fill='#FFFDF0' stroke='#cfc8b8'/>")
        step = 50 if ymax_v <= 300 else 100
        for gv in range(0, ymax_v + 1, step):
            yy = Y(gv)
            s.append(f"<line x1='{L}' x2='{L + pw}' y1='{yy:.1f}' y2='{yy:.1f}' stroke='#ececec' stroke-width='1'/>")
            s.append(f"<text x='{L - 6}' y='{yy + 4:.1f}' font-size='11.5' fill='#444' text-anchor='end'>{gv}</text>")
        _avg = [sum(sm[g][i] for g in GROUPS) / 5.0 for i in range(7)]
        _ys = _yong_oh(engine, ds, gans, jjis)
        for g in GROUPS:
            if els[g] in _ys:
                _own = [sum(sm[g]) / len(sm[g])] * 7             # 용신 자신의 평균
                s += _band([X(i) for i in range(7)], sm[g], _own, Y)
                s.append(_own_line(L, L + pw, Y(_own[0]), COL[g]))
        s.append(f"<path d='{_path([(X(i), Y(_avg[i])) for i in range(7)], T, T + ph)}' fill='none' stroke='#7B1FA2' stroke-width='2.2' stroke-dasharray='5,4' stroke-linecap='round'/>")
        for g in GROUPS:
            pts = [(X(i), Y(sm[g][i])) for i in range(7)]
            s.append(f"<path d='{_path(pts, T, T + ph)}' fill='none' stroke='{COL[g]}' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'/>")
        for i, (d, ig, ij, v, is_t, wk) in enumerate(days):
            if is_t:
                s.append(f"<line x1='{X(i):.1f}' x2='{X(i):.1f}' y1='{T}' y2='{T + ph}' stroke='#E0A800' stroke-width='2.4'/>")
            fc = '#8a6a00' if is_t else '#555'
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 16}' font-size='{12 if is_t else 10.5}' font-weight='{900 if is_t else 500}' fill='{fc}' text-anchor='middle'>{wk}</text>")
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 29}' font-size='9.5' fill='{'#8a6a00' if is_t else '#888'}' text-anchor='middle'>{d.month}/{d.day}</text>")
            s.append(f"<text x='{X(i):.1f}' y='{T + ph + 43}' font-size='{11 if is_t else 9.5}' font-weight='{800 if is_t else 500}' fill='{fc}' text-anchor='middle'>{_hk.get(ig, ig or '')}{_hk.get(ij, ij or '')}</text>")
        s.append("</svg>")

        legend = _legend(els, COL, _ys)
        ti = next((k for k, x in enumerate(days) if x[4]), 0)
        cv = days[ti][3]
        cur_vals = (f"<div style='text-align:center; font-size:min(13px,2.9cqw); white-space:nowrap; color:#3E2723; margin-top:4px;'>"
                    f"<b>{days[ti][0].month}월 {days[ti][0].day}일</b> &nbsp; "
                    + " &nbsp; ".join(f"<span style='color:{COL[g] if els[g] != '토' else '#B07800'}; font-weight:700;'>{GROUP_LABEL.get(g, g)} {int(round(cv[g]))}</span>" for g in GROUPS)
                    + "</div>")
        note = ("<div style='text-align:center; font-size:11px; color:#888; margin-top:3px;'>"
                "※ 점수 = 사주 + 큰 흐름 + 올해·이달 흐름 + 그날의 기운 · 보라색 점선 = 다섯 기운의 평균 점수</div>")
        return (f"<div style='margin-top:12px; margin-bottom:10px; font-size:18px; font-weight:900; color:#1A237E;'>{title}</div>"
                f"<div style='width:{W}px; max-width:100%; margin:0 auto 8px auto; border:2px solid #3E2723; container-type:inline-size; background:white; padding:8px 6px 6px 6px; box-sizing:border-box; page-break-inside:avoid;'>"
                f"<div style='text-align:center; margin-bottom:4px;'>{legend}</div>{''.join(s)}{cur_vals}{note}</div>")
    except Exception:
        return ""


# ============================================================
# 3-1 궁합용: 남명 · 여명 십성 흐름 그림을 위아래로 (대운표 자리에 들어가는 작은 크기)
# m, f = {"ds":일간, "gans":[시,일,월,년], "jjis":[...], "by":출생년, "dw":대운목록, "name":이름}
# ============================================================
def build_flow_couple_html(engine, m, f, curr_year, height=300):
    out = []
    for tag, p in (("남명", m), ("여명", f)):
        h = build_flow_html(engine, p["ds"], p["gans"], p["jjis"], p["by"], p["dw"], curr_year,
                            title=f"[ {tag} · {p.get('name', '')} 님의 다섯 기운 흐름 ]", height=height)
        if not h:
            return ""
        out.append(h)
    return "".join(out)

# ============================================================
# [마무리 덮개] 모든 흐름 그림에 공통 적용 (파일 맨 끝에 두어야 함)
# ============================================================
_NOTE_FIX = (
    ("※ 점수 = 타고난 사주 + 10년마다 바뀌는 큰 흐름 + 해마다의 흐름을 합친 값입니다. 점선 100 = 기준선",
     "※ 기운의 세기 = 타고난 사주 + 큰 흐름 + 해마다의 흐름을 합친 값 &nbsp; ※ 보라색 점선 = 다섯 기운의 평균"),
    ("※ 앞의 큰 그림과 같은 눈금입니다. 점수 = 타고난 사주 + 큰 흐름 + 올해의 흐름 + 달마다 들어오는 기운. 점선 100 = 기준선",
     "※ 기운의 세기 = 사주 + 큰 흐름 + 올해 흐름 + 달의 기운 &nbsp; ※ 보라색 점선 = 다섯 기운의 평균"),
    ("※ 점수 = 사주 + 큰 흐름 + 올해·이달 흐름 + 그날의 기운 · 보라색 점선 = 다섯 기운의 평균 점수",
     "※ 기운의 세기 = 사주 + 큰 흐름 + 올해·이달 흐름 + 그날의 기운 &nbsp; ※ 보라색 점선 = 다섯 기운의 평균"),
)


def _finish(fn):
    def _w(*a, **k):
        h = fn(*a, **k)
        if not h:
            return h
        for _o, _n in _NOTE_FIX:
            h = h.replace(_o, _n)
        if "※ 색깔 선은 다섯 기운의 변화이고" in h:   # 위쪽 설명 한 줄에 '보라 점선 = 다섯 기운 평균'이 이미 있으면 아래쪽 설명에서는 뺌(중복 방지)
            h = h.replace(" &nbsp; ※ 보라색 점선 = 다섯 기운의 평균", " &nbsp; ※ 보라 점선은 이 기운의 평균값(기준선)입니다")
        return "<div style='break-inside:avoid; page-break-inside:avoid;'>" + h + "</div>"
    _w.__name__ = fn.__name__
    return _w


for _nm in ("build_flow_html", "build_flow_month_html", "build_flow_dev_year_html", "build_flow_week_html"):
    if _nm in globals():
        globals()[_nm] = _finish(globals()[_nm])
