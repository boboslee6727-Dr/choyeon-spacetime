# ==============================================================================
# page_fit.py (ver 90.53) - 감명서의 쪽 끝 여백을 AI 통변 길이로 맞추는 도우미
#   1) 감명서 HTML을 PDF와 똑같이 그려 보고, 쪽 끝이 비었거나 몇 줄이 다음 쪽으로 넘친 곳을 찾는다.
#   2) 그 대목의 본문 문단만 AI에게 '몇 자 더/덜' 다시 쓰게 한다. (다른 글은 건드리지 않음)
#   3) 다시 그려 보고, 맞을 때까지(최대 max_rounds번) 되풀이한다. 실패하면 가장 나은 판을 쓴다.
# 어떤 오류가 나도 원래 HTML을 그대로 돌려주므로 감명서는 절대 망가지지 않는다.
# ==============================================================================
import re, io, json
from concurrent.futures import ThreadPoolExecutor

# 손님 글에 나오면 안 되는 전문용어: 다시 쓴 글에 (원문에 없던) 이런 말이 새로 생기면 버린다
_FORBID = ("비겁", "식상", "재성", "관성", "인성", "십성", "자형", "간여지동", "신강", "신약")

LAST_LOG = []   # 화면에 보여 줄 작업 기록 (앱이 읽어 감)

_PARA_RE = re.compile(r"<p\b([^>]*)\bclass=(['\"])ai-body-p\2([^>]*)>(.*?)</p>", re.S)

PREP_JS = """
() => {
  const BAR = 'table, svg, img, [style*="break-before: page"], [style*="page-break-before: always"], .report-page, .vip-inset-frame';
  let barrier = 0; const runs = {}; const order = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (el.matches('p.ai-body-p')) {
      if (el.getAttribute('data-fit') === null || el.closest('table')) continue;
      if (!(barrier in runs)) { runs[barrier] = []; order.push(barrier); }
      runs[barrier].push(el);
    } else if (el.matches(BAR) && !el.closest('p.ai-body-p')) {
      barrier++;
    }
  }
  const mk = (t) => { const s = document.createElement('span'); s.className = '__fit';
    s.setAttribute('style', 'display:inline-block;width:0;height:0;overflow:visible;font-size:3px;line-height:0;color:#fff;white-space:nowrap');
    s.textContent = t; return s; };
  const out = [];
  order.forEach((b, i) => {
    const ps = runs[b];
    let chars = 0, lines = 0, lhpx = 0;
    const info = [];
    ps.forEach(p => {
      const cs = getComputedStyle(p); const lh = parseFloat(cs.lineHeight) || (parseFloat(cs.fontSize) * 1.8);
      const n = (p.textContent || '').replace(/\\s+/g, ' ').trim().length;
      const l = Math.max(1, Math.round(p.getBoundingClientRect().height / lh));
      chars += n; lines += l; lhpx = lh;
      info.push({pid: parseInt(p.getAttribute('data-fit')), chars: n, lines: l});
    });
    ps[0].insertBefore(mk('ZZS' + i + 'ZZ'), ps[0].firstChild);
    ps[ps.length - 1].appendChild(mk('ZZE' + i + 'ZZ'));
    out.push({run: i, paras: info, cpl: chars / Math.max(1, lines), lhpt: lhpx * 0.75});
  });
  return out;
}
"""


def _tag_paragraphs(result_html):
    """모든 본문 문단(p.ai-body-p)에 data-fit 번호를 단다."""
    cnt = [0]
    def sub(m):
        k = cnt[0]; cnt[0] += 1
        return f"<p{m.group(1)}data-fit=\"{k}\" class={m.group(2)}ai-body-p{m.group(2)}{m.group(3)}>{m.group(4)}</p>"
    return _PARA_RE.sub(sub, result_html), cnt[0]


def _plain_text(inner):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", inner)).strip()


def _ends_ok(inner):
    """문단이 문장 끝(마침표 등)으로 끝나는지: 글이 중간에 끊겼는지 검사"""
    t = _plain_text(inner)
    return bool(t) and bool(re.search(r"[.!?。…”’\"'\)」』다요까]$", t))


def _norm_tag(t):
    t = re.sub(r"\s+", " ", t.strip().lower())
    t = t.replace(" />", ">").replace("/>", ">").replace(" >", ">")
    return t.replace("\"", "'")


def _plain_len(inner):
    return len(re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", inner)).strip())


def _pdf_marks(pdf_bytes):
    """PDF에서 표식(ZZS/ZZE)의 (쪽, 위에서 잰 y)와 각 쪽의 맨 위·맨 아래 글줄 위치를 읽는다. (PyMuPDF 사용)"""
    import pymupdf
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    marks, tops, bots = {}, [], []
    for pi, pg in enumerate(doc):
        ys = []
        for w in pg.get_text("words"):
            m = re.fullmatch(r"ZZ([SE])(\d+)ZZ", w[4].strip())
            if m:
                marks[(m.group(1), int(m.group(2)))] = (pi, w[3])
            elif re.search(r"ZZ[SE]\d+ZZ", w[4]):
                m2 = re.search(r"ZZ([SE])(\d+)ZZ", w[4])
                marks[(m2.group(1), int(m2.group(2)))] = (pi, w[3])
            else:
                ys.append(w[3])
        tops.append(min(ys) if ys else None)
        bots.append(max(ys) if ys else None)
    return marks, tops, bots, len(doc)


def _orphans(runs, marks, tops, bots, npages, B):
    """글 몇 줄만 홀로 다음 쪽에 넘어간 '외톨이 쪽'(또는 낙관만 있는 마지막 쪽)을 찾아,
    앞 쪽의 가장 긴 본문 대목을 그만큼 줄이라는 일감을 만든다."""
    if not runs:
        return [], set()
    lh = runs[0]["lhpt"] or 14.0
    byrun = {r["run"]: r for r in runs}
    out, skip = [], set()
    for k in range(2, npages):
        if tops[k] is None:
            ext = 0.0
        else:
            ext = (bots[k] - tops[k]) / lh + 1
        if ext > 14:
            continue
        if tops[k - 1] is None or bots[k - 1] is None or (B - bots[k - 1]) > 4 * lh:
            continue                      # 앞 쪽이 가득 차지 않았으면 넘침이 아님
        starters = [r["run"] for r in runs if marks.get(("S", r["run"])) and marks[("S", r["run"])][0] == k]
        orphan_runs = [i for i in starters
                       if marks.get(("E", i)) and marks[("E", i)][0] == k
                       and (marks[("S", i)][1] - tops[k]) < 2.5 * lh]
        stamp_only = (k == npages - 1 and not starters)
        if not orphan_runs and not stamp_only:
            continue
        need = (max(ext, 9.0) if stamp_only else ext) + 1.5
        cands = [r for r in runs if marks.get(("E", r["run"])) and marks[("E", r["run"])][0] == k - 1
                 and sum(p["chars"] for p in r["paras"]) >= 200]
        if not cands:
            continue
        r = max(cands, key=lambda x: sum(p["chars"] for p in x["paras"]))
        out.append({"run": r["run"], "lines": -need, "blank": 0, "miss": need})
        skip.update(orphan_runs)
        skip.add(r["run"])
    return out, skip


def _analyze(runs, marks, tops, bots, npages, tol_lines=2.5):
    """쪽 끝이 비었거나 넘친 대목 목록: [{run, lines(+늘리기/-줄이기)}]"""
    full_bots = [b for i, b in enumerate(bots) if b is not None and i < npages - 1]
    B = max(full_bots) if full_bots else max(b for b in bots if b is not None)
    todo, misfit = [], 0.0
    orph, skip = _orphans(runs, marks, tops, bots, npages, B)
    for t in orph:
        todo.append(t)
        misfit += t["miss"]
    for r in runs:
        i = r["run"]
        if i in skip:
            continue
        s, e = marks.get(("S", i)), marks.get(("E", i))
        if not s or not e:
            continue
        nxt = marks.get(("S", i + 1))
        page_end = (nxt is None) or (nxt[0] > e[0])
        if not page_end:
            continue
        lh = r["lhpt"]
        blank = (B - e[1]) / lh                       # 쪽 아래에 더 들어갈 수 있는 줄 수
        if blank <= tol_lines:
            continue
        spill = ((e[1] - (tops[e[0]] or e[1])) / lh) + 1   # 마지막 쪽에 넘쳐 있는 줄 수
        can_shrink = s[0] < e[0] and spill < blank and spill <= 14
        if can_shrink:
            todo.append({"run": i, "lines": -(spill + 2.0), "blank": blank})
            misfit += spill
        else:
            todo.append({"run": i, "lines": blank - 1.5, "blank": blank})
            misfit += blank
    return todo, misfit


# 줄 간격을 조금씩 좁혀 보는 단계: (줄 간격, 문단 아래 여백 px)
_SQ_LEVELS = [(1.85, 12), (1.75, 10), (1.65, 9), (1.55, 8)]


def _squeeze(html, pids, level):
    lh, mb = _SQ_LEVELS[level]
    for pid in pids:
        pat = re.compile(r'(<p\b[^>]*data-fit="%d"[^>]*>)' % pid)
        def fix(m, lh=lh, mb=mb):
            tag = m.group(1)
            tag = re.sub(r'line-height:\s*[\d.]+', 'line-height: %s' % lh, tag, count=1)
            tag = re.sub(r'margin-bottom:\s*\d+px', 'margin-bottom: %dpx' % mb, tag, count=1)
            return tag
        html = pat.sub(fix, html, count=1)
    return html


def _plan(runs, todo, max_growth=1.0, min_shrink=0.5, orig=None, floor=0.75):
    """대목마다 어느 문단을 몇 자로 다시 쓸지 정한다: {pid: (target_chars, 'longer'|'shorter')}"""
    byrun = {r["run"]: r for r in runs}
    plan = {}
    for t in todo:
        r = byrun[t["run"]]
        total = sum(p["chars"] for p in r["paras"])
        delta = int(round(t["lines"] * r["cpl"]))
        if delta == 0:
            continue
        if delta > 0:
            delta = min(delta, int(total * max_growth))
        else:
            delta = -min(-delta, int(total * (1 - min_shrink)))
        for p in r["paras"]:
            share = int(round(delta * p["chars"] / max(1, total)))
            tgt = p["chars"] + share
            if share < 0 and orig and p["pid"] in orig:
                tgt = max(tgt, int(orig[p["pid"]] * floor))   # 원래 길이의 75% 밑으로는 안 줄임
                share = tgt - p["chars"]
            if abs(share) >= 12 and tgt >= 40:
                plan[p["pid"]] = (tgt, "longer" if share > 0 else "shorter")
    return plan


def make_claude_rewriter(client, model, max_tokens=4000):
    """anthropic 클라이언트로 문단 길이만 다시 맞추는 함수를 만든다."""
    def rewrite(inner_html, target_chars, direction):
        cur = _plain_len(inner_html)
        how = ("의미와 말투는 그대로 두고 쉬운 설명·생활 속 예·실천 방법을 보태어 늘리십시오. 새로운 사실이나 운세 주장은 만들지 마십시오."
               if direction == "longer" else
               "핵심만 남기고 덜 중요한 설명을 덜어 내어 줄이십시오. 사실과 말투는 바꾸지 마십시오.")
        prompt = (f"아래는 사주 감명서의 한 문단(HTML 조각)입니다. 지금 글자 수는 약 {cur}자입니다.\n"
                  f"이 문단을 약 {target_chars}자(±8%)가 되도록 다시 쓰십시오. {how}\n"
                  "규칙: ① <span ...>···</span> 같은 HTML 태그와 그 안의 글자는 그대로 보존 ② 문단은 하나로 ③ 제목·번호·머리말 금지 "
                  "④ 존댓말 유지 ⑤ 비겁·식상·재성·관성·인성·십성·자형 같은 전문용어는 쓰지 말고 쉬운 말만 사용 "
                  "⑥ 다시 쓴 문단 본문만 출력(설명·따옴표·코드블록 금지)\n\n" + inner_html)
        msg = client.messages.create(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
        if getattr(msg, "stop_reason", "") == "max_tokens":
            raise ValueError("답이 길이 제한에서 잘림")
        out = "".join(getattr(b, "text", "") for b in msg.content).strip()
        out = re.sub(r"^```(?:html)?\s*|\s*```$", "", out).strip()
        return out
    return rewrite


def _apply(result_html, plan, rewrite_fn, log):
    paras = {}
    for m in re.finditer(r"<p\b[^>]*data-fit=\"(\d+)\"[^>]*>(.*?)</p>", result_html, re.S):
        paras[int(m.group(1))] = m.group(2)
    def work(item):
        pid, (tgt, direc) = item
        if not _ends_ok(paras[pid]):
            log(f"[page_fit] 문단 {pid}: 원문이 이미 문장 중간에서 끊겨 있음 (끝: …{_plain_text(paras[pid])[-12:]})")
        try:
            new = rewrite_fn(paras[pid], tgt, direc)
        except Exception as ex:
            log(f"[page_fit] 문단 {pid} 다시쓰기 실패: {ex}")
            return pid, None
        if not new:
            return pid, None
        # 태그 모양이 같아야 받아들인다 + 글자 수가 현재와 목표 사이에 와야 한다
        ta = sorted(_norm_tag(t) for t in re.findall(r"<[^>]+>", new))
        tb = sorted(_norm_tag(t) for t in re.findall(r"<[^>]+>", paras[pid]))
        if ta != tb:
            log(f"[page_fit] 문단 {pid}: 태그가 달라져 버림 (원문 {len(tb)}개 → 새글 {len(ta)}개)")
            return pid, None
        if not _ends_ok(new):
            log(f"[page_fit] 문단 {pid}: 문장이 끊겨 버림 (끝: …{_plain_text(new)[-10:]})")
            return pid, None
        for w in _FORBID:
            if w in new and w not in paras[pid]:
                log(f"[page_fit] 문단 {pid}: 금지 용어({w})가 생겨 버림")
                return pid, None
        cur, nl = _plain_len(paras[pid]), _plain_len(new)
        if (direc == "longer" and nl <= cur) or (direc == "shorter" and nl >= cur) or nl < 20:
            return pid, None
        return pid, new
    with ThreadPoolExecutor(max_workers=5) as ex:
        results = list(ex.map(work, plan.items()))
    changed = 0
    html = result_html
    for pid, new in results:
        if new is None:
            continue
        pat = re.compile(r"(<p\b[^>]*data-fit=\"%d\"[^>]*>)(.*?)(</p>)" % pid, re.S)
        html, n = pat.subn(lambda m: m.group(1) + new + m.group(3), html, count=1)
        changed += n
    return html, changed


def fit_html(result_html, build_full_html, rewrite_fn, max_rounds=4, log=print, tol_lines=2.5):
    """감명서 HTML(result_html)을 쪽에 맞게 고쳐 돌려준다. build_full_html(html)->완성 HTML(PDF 만들 때와 같은 것)."""
    _orig_log = log
    def log(msg):
        LAST_LOG.append(str(msg)); _orig_log(msg)
    LAST_LOG.clear()
    try:
        from playwright.sync_api import sync_playwright
        tagged, n = _tag_paragraphs(result_html)
        if n == 0:
            return result_html
        best_html, best_mis = tagged, None
        cur = tagged
        orig_len = {int(m.group(1)): _plain_len(m.group(2))
                    for m in re.finditer(r"<p\b[^>]*data-fit=\"(\d+)\"[^>]*>(.*?)</p>", tagged, re.S)}
        sq = {}                                    # 문단 번호 -> 지금 줄 간격 단계
        with sync_playwright() as p:
            br = p.chromium.launch()
            for rnd in range(max_rounds + 1):
                pg = br.new_page(viewport={"width": 794, "height": 1123})
                pg.set_content(build_full_html(cur), wait_until="networkidle")
                pg.evaluate("document.fonts.ready")
                pg.wait_for_timeout(300)
                pg.emulate_media(media="print")
                runs = pg.evaluate(PREP_JS)
                pdf = pg.pdf(format="A4", print_background=True, margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
                pg.close()
                marks, tops, bots, npages = _pdf_marks(pdf)
                todo, mis = _analyze(runs, marks, tops, bots, npages, tol_lines)
                log(f"[page_fit] {rnd}회차: {npages}쪽, 손볼 대목 {len(todo)}곳, 어긋남 합계 {mis:.1f}줄")
                score = (npages, mis)          # 쪽 수가 적은 판을 먼저, 같으면 어긋남이 적은 판
                if best_mis is None or score < best_mis:
                    best_html, best_mis = cur, score
                if not todo or rnd == max_rounds:
                    break
                # 줄여야 하는 대목은 글을 깎기 전에 줄 간격부터 좁혀 본다
                byrun = {r["run"]: r for r in runs}
                rest, sq_done = [], False
                for t in todo:
                    if t["lines"] < 0:
                        pids = [p["pid"] for p in byrun[t["run"]]["paras"]]
                        lvl = max(sq.get(x, 0) for x in pids)
                        if lvl < len(_SQ_LEVELS) - 1:
                            for x in pids:
                                sq[x] = lvl + 1
                            cur = _squeeze(cur, pids, lvl + 1)
                            sq_done = True
                            log(f"[page_fit] 대목 {t['run']}: 줄 간격을 {_SQ_LEVELS[lvl + 1][0]}로 좁힘 (글은 그대로)")
                            continue
                    rest.append(t)
                changed = 0
                if rest:
                    plan = _plan(runs, rest, orig=orig_len)
                    if plan:
                        cur, changed = _apply(cur, plan, rewrite_fn, log)
                if not sq_done and not changed:
                    break
            br.close()
        return re.sub(r"\sdata-fit=\"\d+\"", "", best_html)
    except Exception as ex:
        log(f"[page_fit] 쪽 맞춤 실패(원본 그대로 사용): {type(ex).__name__}: {ex}")
        return result_html
