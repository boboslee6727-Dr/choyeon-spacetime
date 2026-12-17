# ==============================================================================
# 🗣️ 무료 풀이 '쉬운 말 먼저, 용어는 괄호로 한 번만' 바꾸기
#   - free_story.py 의 story() 맨 끝에서 불러 씁니다. (다른 파일은 불러오지 않습니다)
#   - 같은 풀이 안에서 용어가 처음 나올 때만 "쉬운말(용어)", 다시 나오면 쉬운 말만 씁니다.
# ==============================================================================
import re

def _has_b(ch):
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0

def _is_rieul(ch):
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 8

def _par(word, p):
    """word 마지막 글자에 맞는 조사로 고쳐 줍니다."""
    last = word[-1]
    b = _has_b(last)
    if p in ("은", "는"):
        return "은" if b else "는"
    if p in ("이", "가"):
        return "이" if b else "가"
    if p in ("을", "를"):
        return "을" if b else "를"
    if p in ("과", "와"):
        return "과" if b else "와"
    if p in ("으로", "로"):
        return "로" if (not b or _is_rieul(last)) else "으로"
    if p in ("이라", "라"):
        return "이라" if b else "라"
    if p in ("이에요", "예요"):
        return "이에요" if b else "예요"
    if p in ("이며", "며"):
        return "이며" if b else "며"
    if p in ("이고", "고"):
        return "이고" if b else "고"
    return p

# 용어: (처음 나올 때 쓰는 쉬운 말, 용어)  /  다시 나올 때는 쉬운 말만
_T = {
    "년주": "어린 시절 기둥", "월주": "청년기 기둥", "일주": "나의 기둥", "시주": "말년 기둥",
    "천간": "겉으로 드러난 기운", "지지": "속에 깔린 기운",
    "월지": "태어난 달의 아래 글자", "일지": "나의 기둥 아래 글자", "년지": "태어난 해의 아래 글자", "시지": "태어난 시간의 아래 글자",
    "월간": "태어난 달의 위 글자", "지장간": "속에 숨은 기운", "월령": "태어난 달의 계절 기운",
    "격국": "내 사주의 그릇", "신약": "힘이 약한 편", "신강": "힘이 센 편", "용신": "힘이 되는 기운",
    "십성": "열 가지 관계", "신살": "도움과 주의 신호", "십이운성": "인생 에너지 단계", "운성": "인생 에너지 단계",
    "12신살": "타고난 끼와 움직임", "궁위": "자리의 뜻", "일간": "나를 나타내는 글자",
    "비겁": "나와 같은 힘", "식상": "표현하는 힘", "재성": "재물의 힘", "관성": "나를 다스리는 힘", "인성": "나를 돕는 배움의 힘",
}
# 십성 열 가지: 'X의 기운' 으로 나올 때는 '쉬운말 기운(X)', 혼자 나올 때는 '쉬운말 힘(X)'
_SS = {
    "비견": "동료의", "겁재": "경쟁의", "식신": "재능의", "상관": "표현의",
    "편재": "큰 재물의", "정재": "꾸준한 재물의", "편관": "책임의", "정관": "명예·규칙의",
    "편인": "남다른 배움의", "정인": "보살핌의",
}
_SHORT = {"일간": "나의 글자"}   # 다시 나올 때 쓰는 짧은 말
_SEEN = None

_PARS = r"이라|인|이에요|예요|으로|에게|에서|에는|이며|이고|에|은|는|이|가|을|를|과|와|로|의|도|만|까지|부터|보다|처럼"
def _par_pat():
    return r"(?P<p>" + _PARS + r")?"

def _sub_term(text, term, plain, kind):
    """kind: 'noun' 이면 term → plain(term) / 'ss_ki' 는 별도"""
    pat = re.compile(r"(?<![가-힣(0-9])" + re.escape(term) + (r"(?P<k> 기운)?" if plain.endswith("기운") else "") + _par_pat() + r"(?![가-힣(])(?!(?:\*\*)?\x00)" + ("(?! ?를 받)" if term == "지지" else ""))
    def f(m):
        p = m.group("p") or ""
        if term in _SEEN:
            w = _SHORT.get(term, plain)
            return w + (_par(w, p) if p else "")
        _SEEN.add(term)
        w = plain
        return f"{w}({term})" + (_par(w, p) if p else "")
    return pat.sub(f, text)

def _plain_one(t):
    # 0) 굳어진 말 먼저
    t = t.replace("내 일간에게", "나에게").replace("일간인 나", "나").replace("내 사주의 격국", "내 사주의 그릇(격국)")
    if "내 사주의 그릇(격국)" in t:
        _SEEN.add("격국")
    # 1) 십성 'X의 기운'
    for k, v in _SS.items():
        def f_ki(m, k=k, v=v):
            if k in _SEEN:
                return f"{v} 기운"
            _SEEN.add(k)
            return f"{v} 기운({k})"
        t = re.sub(r"(?<![가-힣(])" + k + r"의 기운(?!(?:\*\*)?\x00)", f_ki, t)
        def f_alone(m, k=k, v=v):
            p = m.group("p") or ""
            w = v + " 힘"
            if k in _SEEN:
                return w + (_par(w, p) if p else "")
            _SEEN.add(k)
            return f"{w}({k})" + (_par(w, p) if p else "")
        t = re.sub(r"(?<![가-힣(])" + k + r"(?P<p>" + _PARS + r")?(?![가-힣(])(?!(?:\*\*)?\x00)", f_alone, t)
    # 2) 일반 용어 (긴 말부터)
    for term in sorted(_T, key=len, reverse=True):
        t = _sub_term(t, term, _T[term], "noun")
    return t

_PAREN = re.compile(r"\([^()]*\)")
_HANJA_IL = re.compile(r"(?P<h>[가-힣]\([\u4e00-\u9fff]+\)) 일간(?=" + _PARS + r"|[^가-힣]|$)")

_GRP = ("비겁", "식상", "재성", "관성", "인성")
_GRP_RE = re.compile(r"(?P<t>" + "|".join(_GRP) + r")(?P<b>\*\*)?\((?P<c>[^()]*)\)")
_LIST_RE = re.compile(r"^(?:%s)(?:·(?:%s))*$" % ("|".join(_GRP), "|".join(_GRP)))

def _grp(m):
    k = m.group("t")
    b = m.group("b") or ""
    if k in _SEEN:
        return _T[k] + b
    _SEEN.add(k)
    return _T[k] + "(" + k + ")" + b

def _plain_text(t):
    t = _GRP_RE.sub(_grp, t)
    t = _HANJA_IL.sub(lambda m: m.group('h') + '이라는 일간', t)
    box = []
    def mask(m):
        g = m.group(0)
        if _LIST_RE.match(g[1:-1]):
            g = "(" + "·".join(_T[x] for x in g[1:-1].split("·")) + ")"
        box.append(g)
        return "\x00%d\x00" % (len(box) - 1)
    t = _PAREN.sub(mask, t)
    t = _plain_one(t)
    t = re.sub("\x00(\\d+)\x00", lambda m: box[int(m.group(1))], t)
    return t.replace("내 나의 ", "나의 ").replace("내 나를 ", "나를 ")

def plain_paras(paras):
    global _SEEN
    _SEEN = set()
    return [_plain_text(p) for p in paras]
