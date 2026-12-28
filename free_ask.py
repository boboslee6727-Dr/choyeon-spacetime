# ==============================================================================
# 🗓️ 무료 사주 맛보기 - '질문형' 풀이 5가지 (문서·계약 / 이사 / 시험·면접 / 만남·고백 / 돈 들어올 때)
#   - free_story.py 가 불러 씁니다. (이 파일은 free_story.py 를 불러오지 않습니다)
#   - 손님이 고른 질문의 '기간'에 맞춰(새해·올해 / 앞으로 한 달 / 이번 주) 달과 날짜의 기운을 판정합니다.
#   - 순서: 결론 → 내 기운 → 기간의 흐름 → 오늘·내일 → 기운이 맞는 날 → (정식 풀이 안내는 free_story 가 붙임)
#   - 날짜는 장담하지 않고 '기운이 맞는 날'로만 말합니다. 말투는 해요체(40세 이상은 free_taste 가 합니다체로 바꿈)
# ==============================================================================
import datetime as _dt
import engine

GAN_KR = dict(zip("甲乙丙丁戊己庚辛壬癸", "갑을병정무기경신임계"))
JI_KR = dict(zip("子丑寅卯辰巳午未申酉戌亥", "자축인묘진사오미신유술해"))
_WD = "월화수목금토일"

_SS_GROUP = {"비견": "비겁", "겁재": "비겁", "식신": "식상", "상관": "식상", "편재": "재성", "정재": "재성",
             "편관": "관성", "정관": "관성", "편인": "인성", "정인": "인성"}
_CHUNG = {"子": "午", "午": "子", "丑": "未", "未": "丑", "寅": "申", "申": "寅", "卯": "酉", "酉": "卯",
          "辰": "戌", "戌": "辰", "巳": "亥", "亥": "巳"}
_HAP6 = {"子": "丑", "丑": "子", "寅": "亥", "亥": "寅", "卯": "戌", "戌": "卯", "辰": "酉", "酉": "辰", "巳": "申", "申": "巳", "午": "未", "未": "午"}
_HYUNG = {("子", "卯"), ("卯", "子"), ("寅", "巳"), ("巳", "寅"), ("巳", "申"), ("申", "巳"), ("寅", "申"), ("申", "寅"),
          ("丑", "戌"), ("戌", "丑"), ("戌", "未"), ("未", "戌"), ("丑", "未"), ("未", "丑"),
          ("辰", "辰"), ("午", "午"), ("酉", "酉"), ("亥", "亥")}

# 다섯 기운을 일상의 말로
_GP = {"비겁": "동료와 자립의 힘", "식상": "표현과 재능의 힘", "재성": "재물과 현실의 힘",
       "관성": "책임과 직장의 힘", "인성": "배움과 문서의 힘"}
_GP_DO = {"비겁": "내 편이 되어 주는 사람과 스스로 서는 힘", "식상": "말하고 움직이고 드러내는 힘",
          "재성": "돈과 일을 현실로 만드는 힘", "관성": "약속과 책임을 맺는 힘", "인성": "문서와 배움, 안정을 쥐는 힘"}

# 질문 칩 (열쇠 = 화면에 보이는 이름의 바탕, 12월에는 '올해'가 '새해'로 바뀝니다)
ASK_CHIPS = ["올해 문서·계약", "이사해도 될까?", "시험·면접 운", "이번 주 만남·고백", "올해 돈 들어올 때"]
YEAR_CHIPS = {"올해 문서·계약", "올해 돈 들어올 때"}

ASK_LABEL = {"올해 문서·계약": "새해 문서·계약", "올해 돈 들어올 때": "새해 돈 들어올 때"}
ASK_TITLE = {
    "올해 문서·계약": "새해 문서·계약, 될까요?", "이사해도 될까?": "이사해도 될까요?",
    "시험·면접 운": "시험·면접, 잘 풀릴까요?", "이번 주 만남·고백": "이번 주 만남·고백, 괜찮을까요?",
    "올해 돈 들어올 때": "새해 돈은 언제 들어올까요?",
}
# 연결 상품 (코드, 이름)
ASK_PRODUCT = {
    "올해 문서·계약": ("1-3", "이번 달 운세 풀이"), "이사해도 될까?": ("2-6", "이사 택일"),
    "시험·면접 운": ("2-3", "진학운 풀이"), "이번 주 만남·고백": ("2-2", "연애운 풀이"),
    "올해 돈 들어올 때": ("2-1", "재물운 풀이"),
}
_TOPIC = {
    "올해 문서·계약": dict(noun="문서와 계약", short="문서·계약", main="인성", w={"인성": 2, "관성": 1}, span="year"),
    "이사해도 될까?": dict(noun="이사", short="이사", main="인성", w={"인성": 2, "비겁": 1}, span="month"),
    "시험·면접 운": dict(noun="시험과 면접", short="시험·면접", main="인성", w={"인성": 2, "관성": 2}, span="month"),
    "이번 주 만남·고백": dict(noun="만남과 고백", short="만남·고백", main=None, w=None, span="week"),
    "올해 돈 들어올 때": dict(noun="돈이 들어오는 일", short="재물", main="재성", w={"재성": 2, "식상": 1}, span="year"),
}
ASK_CLOSE = {
    "올해 문서·계약": ["도장은 기운이 맞는 날에 찍고, 찍기 전에 내용을 한 번 더 읽는 것이 가장 좋은 방패예요.",
                  "좋은 날을 골랐다면 그다음은 꼼꼼함이에요. 서두르지 않는 마음이 좋은 계약을 만들어요."],
    "이사해도 될까?": ["새 집은 짐보다 마음이 먼저 들어가는 곳이에요. 설레는 마음으로 날을 골라 보세요.",
                  "이사는 기운이 맞는 날에 하고, 첫날은 조용히 새 집과 인사하며 보내 보세요."],
    "시험·면접 운": ["기운은 준비한 사람에게 힘을 보태 줘요. 전날에는 일찍 쉬고 아침을 가볍게 시작해 보세요.",
                "좋은 날이 오기 전까지는 준비가 가장 큰 운이에요. 지금 할 수 있는 만큼이면 충분해요."],
    "이번 주 만남·고백": ["마음은 진심으로 전할 때 가장 잘 닿아요. 날은 거들 뿐이고, 용기를 내는 쪽은 언제나 나예요.",
                     "서두르지 않아도 괜찮아요. 편안한 마음일 때 가장 나다운 모습이 전해져요."],
    "올해 돈 들어올 때": ["돈은 들어오는 때와 지키는 때가 달라요. 들어오는 달에는 담고, 조심하는 달에는 지키는 데 힘써 보세요.",
                     "기운이 좋은 달을 알았다면 그 달을 위해 지금부터 작은 준비를 해 두세요."],
}


# ------------------------------------------------------------------------------
def year_word(today=None):
    t = today or _today()
    return "새해" if t.month == 12 else "올해"


def ask_label(key, today=None):
    if key in YEAR_CHIPS:
        return ASK_LABEL[key] if (today or _today()).month == 12 else key
    return key


def ask_title(key, today=None):
    t = ASK_TITLE.get(key, key)
    if key in YEAR_CHIPS and (today or _today()).month != 12:
        t = t.replace("새해", "올해")
    return t


def _today():
    try:
        from zoneinfo import ZoneInfo
        return _dt.datetime.now(ZoneInfo("Asia/Seoul")).date()
    except Exception:
        return _dt.date.today()


def _batchim(ch):
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0


def _jo(word, a, b):
    return a if word and _batchim(word[-1]) else b


def _gz(g, j):
    return f"{GAN_KR.get(g, g)}{JI_KR.get(j, j)}({g}{j})"


def _pick(seed, options, salt=0):
    return options[(seed + salt) % len(options)]


def _topic_weights(key, gender):
    t = dict(_TOPIC[key])
    if key == "이번 주 만남·고백":
        if gender == "남성":
            t["w"], t["main"] = {"재성": 2, "식상": 1}, "재성"
        else:
            t["w"], t["main"] = {"관성": 2, "식상": 1}, "관성"
    return t


def _score(F, w, gan, ji):
    """그 날(또는 그 달)의 간지가 내 사주와 이 주제에 얼마나 맞는지 점수와 이유를 돌려줍니다."""
    ds, db = F["ds"], F["db"]
    g_gan = _SS_GROUP.get(engine.get_ss(ds, gan))
    g_ji = _SS_GROUP.get(engine.get_ss(ds, ji))
    s = 2 * w.get(g_gan, 0) + w.get(g_ji, 0)
    yo = F.get("yong_oh")
    yong_hit = False
    try:
        if yo and engine.get_color(gan) == yo:
            s += 1; yong_hit = True
        if yo and engine.get_color(ji) == yo:
            s += 1; yong_hit = True
    except Exception:
        pass
    hap = _HAP6.get(db) == ji
    chung = _CHUNG.get(db) == ji
    hyung = (db, ji) in _HYUNG and not chung
    if hap:
        s += 2
    if chung:
        s -= 4
    if hyung:
        s -= 2
    return s, {"g_gan": g_gan, "g_ji": g_ji, "hap": hap, "chung": chung, "hyung": hyung, "yong": yong_hit}


def _grade(s, info):
    if info["chung"] or s <= 0:
        return "조심"
    if s >= 4:
        return "좋음"
    if s >= 2:
        return "무난"
    return "조심" if info["hyung"] else "보통"


def _reason(F, w, info, unit="날"):
    """그 날(달)의 성격을 '~한 날' 꼴 한 구절로 돌려줍니다."""
    db = F["db"]
    me = f"내 사주 속 **{JI_KR[db]}({db})**{_jo(JI_KR[db], '과', '와')}"
    if info["chung"]:
        return f"{me} 부딪혀 마음이 흔들리고 일이 어긋나기 쉬운 {unit}"
    gp = [g for g in (info["g_gan"], info["g_ji"]) if g in w]
    stems = []
    if gp:
        stems.append(f"{_GP[gp[0]]}이 들어오")
    if info["hap"]:
        stems.append(f"{me} 손을 잡")
    if not stems and info["yong"]:
        stems.append(f"나에게 힘이 되는 {F['yong_oh']} 기운이 들어오")
    core = "고 ".join(stems)
    if info["hyung"]:
        return (core + "지만 " if core else "") + f"서로 깎고 부딪히는 기운이 걸려 있는 {unit}"
    return (core + f"는 {unit}") if core else f"눈에 띄게 도와주지도 막지도 않는 평범한 {unit}"


def _day_line(F, w, d, noun, label_day=""):
    gan, ji = engine.get_ganji_from_date(d.year, d.month, d.day)[2]
    s, info = _score(F, w, gan, ji)
    gr = _grade(s, info)
    head = f"{label_day}{d.month}월 {d.day}일 **{_gz(gan, ji)}일**"
    why = _reason(F, w, info) + "이에요"
    tail = {"좋음": f"{noun}{_jo(noun, '을', '를')} 움직이기에 기운이 맞는 편이에요.",
            "무난": "크게 나쁘지 않지만 서두르기보다 차분히 가는 편이 좋아요.",
            "보통": "특별히 힘이 실리는 날은 아니라서 중요한 일은 다른 날로 미루어도 괜찮아요.",
            "조심": "중요한 일은 다른 날로 옮기는 편이 안전해요."}[gr]
    return f"{head}은 {why}. {tail}", gr, s


def _scan_days(F, w, start, n):
    out = []
    for i in range(n):
        d = start + _dt.timedelta(days=i)
        gan, ji = engine.get_ganji_from_date(d.year, d.month, d.day)[2]
        s, info = _score(F, w, gan, ji)
        out.append((d, gan, ji, s, info, _grade(s, info)))
    return out


def _fmt_day(d, gan, ji):
    return f"**{d.month}월 {d.day}일 {_WD[d.weekday()]}요일({GAN_KR[gan]}{JI_KR[ji]}일)**"


def _months(F, w, yr, m_from):
    out = []
    for m in range(m_from, 13):
        gan, ji = engine.get_ganji_from_date(yr, m, 15)[1]
        s, info = _score(F, w, gan, ji)
        out.append((m, gan, ji, s, info, _grade(s, info)))
    return out


def ask_story(key, F, today=None):
    """질문 하나의 풀이 → (문단 목록, 풀이 끝 안내 한 줄, 흐린 글 제목). 말투는 해요체."""
    today = today or _today()
    t = _topic_weights(key, F.get("gender", "여성"))
    w, noun, main, span = t["w"], t["noun"], t["main"], t["span"]
    seed = F["seed"]
    yw = year_word(today)
    ds, db = F["ds"], F["db"]
    paras = []

    # --- 날짜 훑기 --------------------------------------------------------
    n_days = 7 if span == "week" else 30
    days = _scan_days(F, w, today, n_days)
    best_day = max(days, key=lambda x: x[3])
    good_days = sorted([x for x in days if x[5] == "좋음"], key=lambda x: (-x[3], x[0]))[:2]
    if not good_days:
        good_days = sorted([x for x in days if x[5] == "무난"], key=lambda x: (-x[3], x[0]))[:1]
    bad_days = [x for x in days if x[4]["chung"]][:1]

    # --- 달 훑기 (새해·올해 질문) ---------------------------------------------
    months = []
    if span == "year":
        yr = F["year"] or today.year
        if yr < today.year:
            yr = today.year
        months = _months(F, w, yr, today.month if yr == today.year else 1)
    best_m = max(months, key=lambda x: x[3]) if months else None

    best = best_m[3] if months else best_day[3]
    tier = "열림" if best >= 4 else ("무난" if best >= 2 else "준비")

    # --- 1) 결론 --------------------------------------------------------------
    period_txt = {"year": f"{yw} ", "month": "앞으로 한 달 안에 ", "week": "이번 주에 "}[span]
    c = {
        "열림": [f"{period_txt}{noun}의 흐름은 열려 있는 편이에요. 기운이 맞는 때를 골라 움직이면 한결 순조로워요.",
               f"{period_txt}{noun}{_jo(noun, '은', '는')} 해 볼 만한 흐름이 들어와 있어요. 날만 잘 고르면 걱정을 덜 수 있어요."],
        "무난": [f"{period_txt}{noun}{_jo(noun, '은', '는')} 되는 흐름이지만, 날을 가려서 움직여야 탈이 없어요.",
               f"{period_txt}{noun}{_jo(noun, '은', '는')} 큰 걸림 없이 갈 수 있어요. 다만 기운이 약한 날은 피하는 것이 좋아요."],
        "준비": [f"{period_txt}{noun}{_jo(noun, '은', '는')} 서두르기보다 준비를 먼저 하는 편이 좋은 흐름이에요. 기운이 맞는 날이 올 때까지 차근차근 채워 가요.",
               f"{period_txt}{noun}{_jo(noun, '은', '는')} 아직 기운이 크게 실리지 않아요. 무리하지 말고 가까운 좋은 날을 기다려 보세요."],
    }[tier]
    paras.append(_pick(seed, c))

    # --- 2) 내 사주의 기운 -----------------------------------------------------
    cnt = len(F["grp"].get(main, [])) if main else 0
    yo = F.get("yong_oh")
    yong_txt = f" 나에게 힘이 되는 **{yo}** 기운이 들어오는 날도 함께 살폈어요." if yo else ""
    if key == "이번 주 만남·고백":
        who = "인연을 맺는 힘" if F.get("gender") == "남성" else "인연을 맺는 힘"
        base = f"내 사주에서 {noun}{_jo(noun, '을', '를')} 이끄는 힘은 **{_GP[main]}**이에요. 이 힘이 {_GP_DO[main]}이라서 만남과 마음을 전하는 일과 이어져요."
    else:
        base = f"내 사주에서 {noun}{_jo(noun, '을', '를')} 쥐는 힘은 **{_GP[main]}**이에요. 이 힘은 {_GP_DO[main]}이에요."
    if cnt == 0:
        mid = "타고난 사주에는 이 힘이 눈에 띄지 않아서, 이 기운이 들어오는 때에 힘을 받는 편이에요. 그래서 때와 날을 맞추는 것이 더 중요해요."
    elif cnt <= 2:
        mid = "타고난 사주에 이 힘이 알맞게 있어서, 기운이 들어오는 때에 힘이 잘 붙어요."
    else:
        mid = "타고난 사주에 이 힘이 넉넉해서, 오히려 너무 따지다가 때를 놓치지 않도록 날을 정해 두고 움직이면 좋아요."
    paras.append(base + " " + mid + yong_txt)

    # --- 3) 기간의 흐름 -------------------------------------------------------
    if span == "year":
        gm = sorted([x for x in months if x[5] == "좋음"], key=lambda x: (-x[3], x[0]))[:2]
        if not gm:
            gm = sorted([x for x in months if x[5] == "무난"], key=lambda x: (-x[3], x[0]))[:2]
        gm = sorted(gm, key=lambda x: x[0])
        bm = sorted([x for x in months if x[4]["chung"] or x[5] == "조심"], key=lambda x: (x[3], x[0]))[:1]
        seg = []
        if gm:
            names = f"**{gm[0][0]}월**" if len(gm) == 1 else f"**{gm[0][0]}월**과 **{gm[1][0]}월**"
            reason = _reason(F, w, gm[0][4], "달")
            seg.append(f"{yw}에는 {names}에 {noun}의 기운이 가장 잘 맞아요. 특히 {gm[0][0]}월은 {_gz(gm[0][1], gm[0][2])}월로, {reason}이에요.")
        else:
            seg.append(f"{yw}에는 {noun}의 기운이 눈에 띄게 실리는 달은 많지 않아요. 그런 해에는 달보다 날을 잘 고르는 것이 더 큰 힘이 돼요.")
        if bm:
            m_, g_, j_ = bm[0][0], bm[0][1], bm[0][2]
            seg.append(f"반대로 **{m_}월**은 {_gz(g_, j_)}월로, {_reason(F, w, bm[0][4], '달')}이에요. 큰 결정은 이 달을 피하면 좋아요.")
        seg.append("참고로 사주에서는 새해가 입춘(양력 2월 4일경)부터 시작해요. 그래서 달의 기운은 양력 달로 바꿔서 알려 드려요.")
        paras.append(" ".join(seg))
    else:
        gan, ji = engine.get_ganji_from_date(today.year, today.month, 15)[1]
        s, info = _score(F, w, gan, ji)
        gr = _grade(s, info)
        mood = {"좋음": f"{noun}에 힘이 실리는 달이에요", "무난": "큰 걸림은 없는 달이에요",
                "보통": f"{noun}에 특별히 힘이 실리는 달은 아니에요", "조심": "달 전체로는 조심이 필요해서 날을 골라 움직이는 것이 중요한 달이에요"}[gr]
        paras.append(f"지금 흐르는 이번 달은 **{_gz(gan, ji)}월**로, {_reason(F, w, info, '달')}이에요. 그래서 {mood}.")

    # --- 4) 오늘과 내일 -------------------------------------------------------
    l1, g1, _ = _day_line(F, w, today, noun, "오늘 ")
    l2, g2, _ = _day_line(F, w, today + _dt.timedelta(days=1), noun, "내일 ")
    paras.append(l1 + " " + l2)

    # --- 5) 기운이 맞는 날 -----------------------------------------------------
    if good_days:
        first = good_days[0]
        sent = f"{noun}{_jo(noun, '을', '를')} 움직이기에 기운이 맞는 날은 {_fmt_day(first[0], first[1], first[2])}이에요. {_reason(F, w, first[4])}이에요."
        if len(good_days) > 1:
            sec = good_days[1]
            sent += f" 일정이 맞지 않으면 {_fmt_day(sec[0], sec[1], sec[2])}도 괜찮아요."
        if bad_days:
            bd = bad_days[0]
            sent += f" 반대로 {_fmt_day(bd[0], bd[1], bd[2])}은 내 사주 속 **{JI_KR[db]}({db})**{_jo(JI_KR[db], '과', '와')} 부딪히는 날이니 중요한 일은 피해 주세요."
        paras.append(sent)
    else:
        sent = f"앞으로 {n_days}일 안에는 {noun}에 힘이 크게 실리는 날이 많지 않아요. 급하지 않다면 다음 달의 기운을 기다려 보세요."
        if bad_days:
            bd = bad_days[0]
            sent += f" 특히 {_fmt_day(bd[0], bd[1], bd[2])}은 내 사주 속 **{JI_KR[db]}({db})**{_jo(JI_KR[db], '과', '와')} 부딪히는 날이니 피해 주세요."
        paras.append(sent)
    paras.append("날짜는 하루의 기운만 본 것이에요. 시간과 방향, 상대의 사주까지 함께 맞추면 더 든든해져요.")

    code, label = ASK_PRODUCT[key]
    q = f"내 사주에 맞는 {t['short']} 날짜와 시간은 정식 풀이에서 이어서 풀어 드려요."
    lock = f"내 사주에 맞는 {t['short']} 날짜·시간"
    return paras, q, lock
