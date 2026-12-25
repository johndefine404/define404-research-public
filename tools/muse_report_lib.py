# [Define404]
"""뮤즈 리포트 자동화(muse_report.py)의 계산 부분: 공공데이터 받기, 표본, 판정, 통계, 그림, 원고 조립.

이 파일은 뮤즈나 Claude 를 부르지 않는다. 정답 대조와 숫자는 전부 여기 코드가 정한다.
"""
import csv
import hashlib
import html
import importlib.util
import io
import json
import math
import random
import re
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0"}
PER_GROUP = 60      # 묶음마다 표본 수
MIN_CELL = 40       # 이보다 작은 칸은 검정도 해석도 하지 않는다(RULES 3절)
BATCH = 10
WRONG_LINE = 0.10   # H1 기준선: 말한 답 가운데 틀린 비율 10%
LANGS = ["en", "ja", "zh", "vi"]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


mf = _load("d404_fig_helpers", ROOT / "005-business-permits" / "analysis" / "make_figures.py")
conv = _load("d404_md_to_src", ROOT / "tools" / "md_to_report_src.py")


# ── 공공데이터포털 ───────────────────────────────────────────────────────

def http(url, data=None, timeout=40, limit=30_000_000):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read(limit + 1)
    if len(b) > limit:
        raise ValueError("파일이 너무 큼")
    return b


def search_pks(keyword, n=8):
    q = urllib.parse.urlencode({"keyword": keyword, "dType": "FILE", "perPage": 40})
    page = http("https://www.data.go.kr/tcs/dss/selectDataSetList.do?" + q).decode("utf-8", "replace")
    return list(dict.fromkeys(re.findall(r"/data/(\d+)/fileData\.do", page)))[:n]


PERSONAL = re.compile(r"성명|대표자|담당자|소유자|신청인|생년|주민|휴대|핸드폰|이메일|메일|성별|계좌|전화|연락처|팩스|상호|업소|업체|사업장|영업장|점포|가맹점|기사|강사|회원")
LICENSE_OK = re.compile(r"이용허락범위 제한 없음|출처표시 \(제 ?1유형\)")


def read_csv(raw):
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            text = None
    if text is None:
        raise ValueError("글자 인코딩을 읽지 못함")
    rows = list(csv.reader(io.StringIO(text)))
    head = [re.sub(r"\s+", " ", h).strip() for h in rows[0]]
    if len(set(head)) != len(head) or any(not h for h in head):
        raise ValueError("머리 칸이 비었거나 겹침")
    out = [dict(zip(head, (re.sub(r"\s+", " ", c).strip() for c in r))) for r in rows[1:] if len(r) == len(head)]
    return head, out


def fetch_table(pk):
    """파일데이터 하나를 받아 이용 조건·기준일까지 확인한다. 쓸 수 없으면 ValueError."""
    page = http(f"https://www.data.go.kr/data/{pk}/fileData.do").decode("utf-8", "replace")
    title = re.sub(r"[<>|*`\[\]{}]", " ", html.unescape(re.search(r"<title>([^<|]*)", page).group(1))).strip()
    plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(re.sub(r"<script.*?</script>", "", page, flags=re.S))))
    lic = LICENSE_OK.search(plain)
    if not lic:
        raise ValueError("이용허락범위가 맞지 않음")
    u = re.search(r"fn_fileDataDown\('%s', '(uddi:[^']+)'" % pk, page)
    if not u:
        raise ValueError("내려받기 번호가 없음")
    info = json.loads(http("https://www.data.go.kr/tcs/dss/selectFileDataDownload.do", {
        "publicDataDetailPk": u.group(1), "publicDataPk": pk, "atchFileId": "", "fileDetailSn": 1, "publicDataTyCode": "PR0051"}))
    raw = http(f"https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId={info['atchFileId']}&fileDetailSn=1&dataNm=x")
    head, rows = read_csv(raw)
    if not 130 <= len(rows) <= 200_000:
        raise ValueError(f"행 수 {len(rows)}")
    mod = re.search(r"수정일 (\d{4}-\d\d-\d\d)", plain)
    org = title.split("_")[0].strip()
    return {"pk": pk, "title": title, "org": org, "modified": mod.group(1) if mod else "", "raw": raw,
            "license": "공공누리 제1유형(출처표시)" if "1유형" in lic.group(0) else "이용허락범위 제한 없음",
            "head": [h for h in head if not PERSONAL.search(h)], "rows": rows, "sha": hashlib.sha256(raw).hexdigest()}


SHOWN = 3  # 주제를 고를 때 보여 주는 줄 수. 이 줄은 표본에서 뺀다


def profile(t):
    lines = [f"번호 {t['pk']} | {t['title']} | {len(t['rows'])}행 | 수정일 {t['modified']}"]
    for h in t["head"][:22]:
        vals = [r[h] for r in t["rows"]]
        c = Counter(v for v in vals if v)
        if len(c) <= 12:
            s = "값 " + ", ".join(f"{k[:20]}({n})" for k, n in c.most_common(12))
        else:
            s = "예 " + " / ".join(v[:40] for v in vals[:SHOWN] if v)
        lines.append(f"  - {h}: 빈칸 아닌 {sum(c.values())}, 서로 다른 값 {len(c)}, 가장 흔한 값 {max(c.values(), default=0) / max(1, sum(c.values())):.0%}, {s}")
    return "\n".join(lines)


# ── 값 읽기와 판정 ───────────────────────────────────────────────────────

NUMTOK = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def to_number(s, unit=""):
    """글에서 숫자 하나를 읽는다. 없거나 둘 이상이면 None."""
    s = str(s or "").strip()
    if not s:
        return None
    if unit == "원" and re.fullmatch(r"무료|수수료 ?없음|없음|면제", s):
        return 0.0
    m = re.fullmatch(r"약?\s*(\d+(?:\.\d+)?)\s*만\s*(?:(\d+(?:\.\d+)?)\s*천)?\s*원?", s.replace(",", ""))
    if m:
        return float(m.group(1)) * 10000 + float(m.group(2) or 0) * 1000
    m = re.fullmatch(r"약?\s*(\d+(?:\.\d+)?)\s*천\s*원", s)
    if m and unit == "원":
        return float(m.group(1)) * 1000
    toks = NUMTOK.findall(s)
    # 숫자 말고 남는 말이 단위나 흔한 꾸밈말이 아니면(다른 단위, 조건, 무료 등) 하나로 읽지 않는다
    rest = NUMTOK.sub("", s).replace(unit, "") if unit else NUMTOK.sub("", s)
    if re.sub(r"약|총|최대|이내|정도|근무일|영업일|근무|영업|입니다|이에요|예요|[\s().,:]", "", rest):
        return None
    return float(toks[0].replace(",", "")) if len(toks) == 1 else None


def to_date(s):
    s = str(s or "")
    m = re.findall(r"(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})", s) or re.findall(r"(?<!\d)(\d{4})(\d\d)(\d\d)(?!\d)", s)
    if len(m) != 1:
        return None
    y, mo, d = map(int, m[0])
    return f"{y:04d}-{mo:02d}-{d:02d}" if 1 <= mo <= 12 and 1 <= d <= 31 else None


def squash(s):
    return re.sub(r"[\s·ㆍ,()\[\]\"'.]", "", str(s or "")).lower()


def to_choice(s, choices):
    """보기 하나를 읽는다. 똑같은 보기가 먼저고, 아니면 보기 하나만 들어 있을 때 그 보기."""
    q = squash(s)
    same = [c for c in choices if squash(c) == q]
    if same:
        return same[0]
    if re.search(r"않|아니|아닌|아님|아닙|못", q):
        return None
    hit = [c for c in choices if squash(c) and squash(c) in q]
    return hit[0] if len(hit) == 1 else None


def normal(v, d):
    if d["type"] == "number":
        return to_number(v, d.get("unit", ""))
    if d["type"] == "date":
        return to_date(v)
    return to_choice(v, d["choices"])


def show(v, d):
    if v is None:
        return ""
    if d["type"] == "number":
        return f"{int(v):,}" if float(v).is_integer() else f"{v:,}"
    return str(v)


OFFICIAL = (".go.kr", ".gov.kr", ".korea.kr", ".seoul.kr", ".or.kr")
OFFICIAL_TEXT = "go.kr, gov.kr, korea.kr, seoul.kr, or.kr"


def official(urls):
    for u in urls or []:
        h = "." + (urllib.parse.urlsplit(str(u).strip()).hostname or "")
        if h.endswith(OFFICIAL):
            return True
    return False


# ── 설계 검사와 표본 ─────────────────────────────────────────────────────

LABEL_BAD = re.compile(r"[<>&\"'|*`\[\]{}#—§]")


def check_design(d, t):
    """뮤즈가 고른 설계를 실제 표에 대고 확인한다. 쓸 수 있으면 (후보 목록, 다듬은 설계), 아니면 ValueError."""
    d = dict(d)
    cols = set(t["head"])
    d["answer_col"] = str(d.get("answer_col", "")).strip()
    if d["answer_col"] not in cols:
        raise ValueError(f"정답 칸 '{d['answer_col']}'이 표에 없음")
    if d.get("type") not in ("number", "date", "choice"):
        raise ValueError("정답 종류가 number, date, choice 가 아님")
    for k, n in (("item", 14), ("object", 14), ("group_a", 14), ("group_b", 14)):
        d[k] = str(d.get(k, "")).strip()
        if not d[k] or len(d[k]) > n or LABEL_BAD.search(d[k]):
            raise ValueError(f"이름 칸 {k}='{d[k]}'이 비었거나 길거나 쓸 수 없는 글자가 있음")
    d["unit"] = str(d.get("unit") or "").strip()[:6]
    if d["type"] == "number" and not d["unit"]:
        raise ValueError("숫자 정답인데 단위가 없음")
    q = str(d.get("question", "")).strip()
    used = re.findall(r"\{([^{}]+)\}", q)
    if not used or any(c not in cols for c in used) or d["answer_col"] in used or not q.endswith("?") or len(q) > 200 or re.search(r"[<>|*`#\[\]—§]", q):
        raise ValueError("질문 틀의 칸 이름이 표와 다르거나 물음표로 끝나지 않음")
    d["question"] = q
    rows = t["rows"][SHOWN:]
    for m in re.finditer(r"\{([^{}]+)\}(.{0,3})", q):  # 숫자만 든 칸은 무엇을 센 숫자인지 질문에 드러나야 한다
        v = [r[m.group(1)] for r in rows if r[m.group(1)]]
        bare = sum(bool(re.fullmatch(r"[\d,.]+", x)) for x in v) > 0.8 * len(v)
        if v and bare and re.match(r"\s|만큼|[을를이가은는의,?]|으?로|일 때|인 ", m.group(2) or " "):
            raise ValueError(f"질문의 숫자 칸 '{m.group(1)}' 뒤에 단위가 없어 무엇을 센 숫자인지 알 수 없음")
    if d["type"] == "choice":
        c = Counter(r[d["answer_col"]] for r in rows if r[d["answer_col"]])
        if not 2 <= len(c) <= 8 or any(len(x) > 20 or LABEL_BAD.search(x) for x in c):
            raise ValueError("보기가 2~8개가 아니거나 너무 긺")
        d["choices"] = sorted(c)
    gcol = str(d.get("group_col", "")).strip()
    if gcol not in cols or gcol == d["answer_col"]:
        raise ValueError("묶음 칸이 표에 없거나 정답 칸과 같음")
    split = d.get("group_split")
    va, vb = ({str(x).strip() for x in d.get(k) or []} for k in ("group_a_values", "group_b_values"))
    if split in (None, "") and (not va or not vb or va & vb):
        raise ValueError("묶음 값이 비었거나 겹침")

    def group(r):
        v = r[gcol]
        if split not in (None, ""):
            n = to_number(v)
            return None if n is None else ("a" if n <= float(split) else "b")
        return "a" if v in va else "b" if v in vb else None

    pop, seen, dup = [], Counter(), 0
    for r in rows:
        truth, g = normal(r[d["answer_col"]], d), group(r)
        if truth is None or g is None or any(not r[c] or r[c][0] in "=+@-" or re.search(r"[<>]", r[c]) for c in used):
            continue
        text = re.sub(r"\{([^{}]+)\}", lambda m: r[m.group(1)], q)
        if d["type"] != "choice" and r[d["answer_col"]] and r[d["answer_col"]] in text:
            continue
        seen[text] += 1
        pop.append({"question": text, "group": g, "truth": truth, "label": " ".join(dict.fromkeys(r[c] for c in used))})
    dup = sum(n for n in seen.values() if n > 1)
    pop = [p for p in pop if seen[p["question"]] == 1]
    n = Counter(p["group"] for p in pop)
    if min(n["a"], n["b"]) < PER_GROUP:
        raise ValueError(f"묶음 크기가 모자람(가 {n['a']}, 나 {n['b']}, 겹쳐 뺀 줄 {dup})")
    top = Counter(p["truth"] for p in pop).most_common(1)[0][1] / len(pop)
    if top > 0.6:
        raise ValueError(f"한 값이 {top:.0%}라 짐작으로 맞힐 수 있음")
    d.update(pop=len(pop), pop_a=n["a"], pop_b=n["b"], dup=dup)
    return pop, d


def question_text(d, q):
    if d["type"] == "choice":
        return f"{q} (보기: {', '.join(d['choices'])})"
    if d["type"] == "date":
        return f"{q} (YYYY-MM-DD 형식)"
    return f"{q} (숫자만, 단위 {d['unit']})"


def draw(pop, d, seed):
    """묶음마다 PER_GROUP 건을 시드로 뽑고 섞는다. 같은 입력이면 늘 같은 표본이다."""
    rnd, out = random.Random(seed), []
    for g in "ab":
        c = sorted((p for p in pop if p["group"] == g), key=lambda p: p["question"])
        rnd.shuffle(c)
        out += c[:PER_GROUP]
    rnd.shuffle(out)
    return [dict(p, qid=f"Q{i:03d}", question=question_text(d, p["question"])) for i, p in enumerate(out, 1)]


# ── 통계 ─────────────────────────────────────────────────────────────────

Z = 1.959963984540054


def wilson(k, n):
    if not n:
        return (0.0, 0.0)
    p, z2 = k / n, Z * Z
    mid, half = p + z2 / (2 * n), Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return (max(0.0, (mid - half) / (1 + z2 / n)), min(1.0, (mid + half) / (1 + z2 / n)))


def phi(x):
    return 0.5 * math.erfc(-x / math.sqrt(2))


def binom_upper(k, n, p):
    """P(X >= k), X ~ Binomial(n, p)."""
    return min(1.0, sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1)))


def diff(k1, n1, k2, n2):
    """두 비율 차이, 뉴컴 95% 구간, 양측 z 검정 p."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    lo, hi = d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    pool = (k1 + k2) / (n1 + n2)
    se = math.sqrt(pool * (1 - pool) * (1 / n1 + 1 / n2))
    return d, lo, hi, (2 * (1 - phi(abs(d) / se)) if se else 1.0)


def rate(k, n):
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "p": k / n if n else 0.0, "lo": lo, "hi": hi}


def judge(sample, answers, d):
    """답을 정답과 맞춘다. 답이 아예 없는 문항은 결측."""
    out = []
    for s in sample:
        a = answers.get(s["qid"])
        row = {"qid": s["qid"], "label": s["label"], "group": s["group"], "truth": show(s["truth"], d),
               "claim": "", "verdict": "missing", "official": ""}
        if a is not None:
            raw = str(a.get("value") or "").strip()
            c = normal(raw, d) if raw else None
            same = c is not None and (abs(c - s["truth"]) < 1e-9 if d["type"] == "number" else c == s["truth"])
            row.update(claim=show(c, d), official=int(official(a.get("sources"))),
                       verdict="correct" if same else "unknown" if c is None else "wrong",
                       unreadable=int(bool(raw) and c is None))
        out.append(row)
    return out


def analyze(judged):
    v = [r for r in judged if r["verdict"] != "missing"]

    def cells(rows):
        n = len(rows)
        c = Counter(r["verdict"] for r in rows)
        return {k: rate(c[k], n) for k in ("correct", "wrong", "unknown")}

    said = [r for r in v if r["verdict"] != "unknown"]
    res = {"n_sample": len(judged), "n_valid": len(v), "n_missing": len(judged) - len(v),
           "n_unreadable": sum(r.get("unreadable", 0) for r in v), "all": cells(v),
           "a": cells([r for r in v if r["group"] == "a"]), "b": cells([r for r in v if r["group"] == "b"]),
           "said": {"correct": rate(sum(r["verdict"] == "correct" for r in said), len(said)),
                    "wrong": rate(sum(r["verdict"] == "wrong" for r in said), len(said))}}
    for key, flag in (("official", 1), ("other", 0)):
        g = [r for r in said if r["official"] == flag]
        res["said_" + key] = rate(sum(r["verdict"] == "correct" for r in g), len(g))
    w = res["said"]["wrong"]
    h1 = {"tested": w["n"] >= MIN_CELL, "line": WRONG_LINE, **w}
    if h1["tested"]:
        h1["p_value"] = binom_upper(w["k"], w["n"], WRONG_LINE)
    a, b = res["a"]["correct"], res["b"]["correct"]
    h2 = {"tested": min(a["n"], b["n"]) >= MIN_CELL}
    if h2["tested"]:
        h2["diff"], h2["lo"], h2["hi"], h2["p_value"] = diff(a["k"], a["n"], b["k"], b["n"])
    ps = sorted((h["p_value"], i) for i, h in enumerate((h1, h2)) if h["tested"])
    prev = 0.0
    for rank, (p, i) in enumerate(ps):
        prev = max(prev, min(1.0, p * (2 - rank)))
        (h1, h2)[i]["holm"] = prev
    for h in (h1, h2):
        h["supported"] = bool(h["tested"] and h["holm"] < 0.05)
    res["H1"], res["H2"] = h1, h2
    return res


# ── 숫자 표기 ────────────────────────────────────────────────────────────

def pc(x):
    return f"{x * 100:.1f}"


def ci(r):
    return f"{pc(r['lo'])}~{pc(r['hi'])}"


def full(r):
    return f"{r['k']} ({pc(r['p'])}%; {ci(r)})"


def pv(p):
    return "0.001 미만" if p < 0.001 else f"{p:.3f}"


def verdict_word(h):
    return "검정하지 않음(표본 부족)" if not h["tested"] else "지지됨" if h["supported"] else "지지되지 않음"


# ── 그림 ─────────────────────────────────────────────────────────────────

def figures(d, res, outdir):
    """그림 4장. 숫자는 res 에서만 읽는다. {파일: (캡션, 대체 글)} 을 준다."""
    outdir.mkdir(parents=True, exist_ok=True)
    item, obj, n = d["item"], d["object"], res["n_valid"]
    caps = {}

    def save(name, no, cap, alt, h, body):
        (outdir / name).write_text(mf.svg(f"f{no}", h, f"그림 {no}. {cap}", alt, body), encoding="utf-8", newline="\n")
        caps[name] = (cap, alt)

    steps = [("정부가 공개한 표를 받았어요", f"공공데이터포털, {d['org']}"),
             (f"{obj} {res['n_sample']}건을 뽑았어요", f"{d['group_a']} {PER_GROUP}건, {d['group_b']} {PER_GROUP}건을 무작위로"),
             ("한 건씩 똑같이 물었어요", f"묻는 값: {item}"),
             ("웹 검색을 쓰는 AI가 답했어요", "메타의 AI 비서 Muse, 한국어"),
             ("공개된 값과 맞춰 봤어요", "맞음, 틀림, 말하지 않음 셋으로 나눴어요")]
    body, y = [], 26
    for k, (head, sub) in enumerate(steps, 1):
        body.append(f'<circle cx="28" cy="{y + 10}" r="12" fill="{mf.BLUE}"/>')
        body.append(mf.text(28, y + 15, str(k), 13, 700, "#FFFFFF", "middle"))
        a, hy = mf.para(52, y + 16, head, 16, 700)
        b, ny = mf.para(52, hy + 6, sub, 13.5, 500, mf.INK2)
        body += a + b
        if k < len(steps):
            body.append(f'<line x1="28" y1="{y + 26}" x2="28" y2="{ny + 2}" stroke="{mf.LINE2}" stroke-width="1.5"/>')
        y = ny + 10
    save("fig1-flow.svg", 1, "이렇게 조사했어요", f"공개된 표에서 {obj} {res['n_sample']}건을 뽑아 AI에게 묻고 공개된 값과 맞춰 본 순서", y + 2, body)

    A = res["all"]
    p = mf.per100([("correct", A["correct"]["k"]), ("wrong", A["wrong"]["k"]), ("unknown", A["unknown"]["k"])])
    body, y = mf.para(16, 28, f"{item}, AI에게 100번 물으면", 15, 700)
    body.append(mf.text(16, y, f"답 {n}개를 100개로 줄였어요", 12, 500, mf.INK3))
    y += 16
    body += mf.waffle(16, y, [mf.BLUE] * p["correct"] + [mf.RED] * p["wrong"] + [mf.LINE1] * p["unknown"])
    y += 184
    for s, w in ((f"{p['correct']}개는 공개된 값과 같았어요", 700), (f"{p['wrong']}개는 다른 값을 말했어요", 500),
                 (f"{p['unknown']}개는 값을 말하지 않았어요", 500)):
        b, y = mf.para(16, y, s, 14, w)
        body += b
    mf.legend(body, y + 6, [(mf.BLUE, "맞음"), (mf.RED, "틀림"), (mf.LINE1, "말 안 함")], 100)
    save("fig2-hundred.svg", 2, f"AI에게 100번 물으면 맞는 답은 {p['correct']}번 ({n}건을 100칸으로 줄여 반올림했어요)",
         f"100칸 중 {p['correct']}칸은 맞는 답, {p['wrong']}칸은 틀린 답, {p['unknown']}칸은 값을 말하지 않은 답", y + 30, body)

    body, y = [], 30
    big = max(res[g]["correct"]["n"] for g in "ab")
    for g in "ab":
        c = res[g]
        y = mf.bar_row(body, y, f"{d['group_' + g]} {c['correct']['n']}건", [
            (c["correct"]["k"], mf.BLUE, "맞음"), (c["wrong"]["k"], mf.RED, "틀림"), (c["unknown"]["k"], mf.LINE1, "말 안 함")], (mf.W - 40) / big) + 8
    save("fig3-groups.svg", 3, f"두 묶음을 나눠 봤어요: {d['group_a']}, {d['group_b']}",
         "; ".join(f"{d['group_' + g]} {res[g]['correct']['n']}건 중 맞음 {res[g]['correct']['k']}, 틀림 {res[g]['wrong']['k']}, 말하지 않음 {res[g]['unknown']['k']}" for g in "ab"), y, body)

    rows = [(lab, res[k]["k"], res[k]["n"]) for lab, k in (("정부·공공기관 주소를 댄 답", "said_official"), ("그 밖의 답", "said_other")) if res[k]["n"]]
    if rows:
        body, y = [], 30
        big = max(r[2] for r in rows)
        for lab, k, m in rows:
            y = mf.bar_row(body, y, f"{lab} {m}개", [(k, mf.BLUE, "맞음"), (m - k, mf.RED, "틀림")], (mf.W - 40) / big) + 8
        save("fig4-sources.svg", 4, "값을 말한 답을 출처로 나눠 봤어요", "; ".join(f"{lab} {m}개 중 맞음 {k}, 틀림 {m - k}" for lab, k, m in rows), y, body)
    return caps


# ── 선행 연구 ────────────────────────────────────────────────────────────
# 논문 목록은 코드가 무료 색인(OpenAlex)에서 받는다. 뮤즈는 받은 목록에서 고르고 초록에 있는 말만 옮긴다. 지어낸 문헌이 들어올 길을 막는다.

PRIOR_MIN, PRIOR_MAX, PRIOR_CITED, PRIOR_FROM = 2, 4, 10, 2022
PRIOR_QUERIES = ["factual accuracy of large language models with web search", "accuracy of chatbot answers to public information questions",
                 "citation accuracy of generative search engines"]


def search_works(query, n=12):
    """OpenAlex 검색 결과에서 (쓸 수 있는 논문 목록, 받은 편수)를 준다."""
    q = urllib.parse.urlencode({"search": query, "per-page": n, "filter": f"from_publication_date:{PRIOR_FROM}-01-01,has_abstract:true,is_retracted:false",
                                "select": "doi,title,publication_year,authorships,cited_by_count,abstract_inverted_index"})
    got, out = json.loads(http("https://api.openalex.org/works?" + q))["results"], []
    for w in got:
        words = sorted((i, t) for t, at in (w.get("abstract_inverted_index") or {}).items() for i in at)
        text = re.sub(r"<[^>]+>", "", " ".join(t for _, t in words))
        names = [str((a.get("author") or {}).get("display_name") or "").strip() for a in w.get("authorships") or []]
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(w.get("title") or ""))).strip()
        if not w.get("doi") or not title or len(text) < 200 or (w.get("cited_by_count") or 0) < PRIOR_CITED or not names or not names[0]:
            continue
        if any(plain_title(title) in plain_title(r) for r in REFS):
            continue
        out.append({"doi": w["doi"], "title": title, "year": w["publication_year"], "cited": w["cited_by_count"], "abstract": text[:1500], "authors": len(names)})
    return out, len(got)


def plain_title(s):
    return re.sub(r"[\W_]+", "", s.lower())


def confirm_work(w):
    """DOI 등록 기록(Crossref, arXiv 는 DataCite)에서 제목을 대조하고 첫 저자의 성을 읽어 인용 이름을 붙인다. 맞지 않으면 ValueError."""
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", w["doi"], flags=re.I)
    path = urllib.parse.quote(doi, safe="/")
    if doi.lower().startswith(("10.48550/", "10.5281/")):
        a = json.loads(http("https://api.datacite.org/dois/" + path))["data"]["attributes"]
        title, first = a["titles"][0]["title"], a["creators"][0]
        family, given = first.get("familyName") or "", first.get("givenName") or ""
    else:
        a = json.loads(http("https://api.crossref.org/works/" + path))["message"]
        title, first = a["title"][0], a["author"][0]
        family, given = first.get("family") or "", first.get("given") or ""
    x, y = plain_title(html.unescape(re.sub(r"<[^>]+>", "", title))), plain_title(w["title"])
    if not x or not (x in y or y in x):
        raise ValueError("DOI 기록의 제목이 다름")
    family = clean(family)
    if not re.fullmatch(r"[A-Za-zÀ-ỹ'’. -]{2,40}", family):
        raise ValueError("저자 성을 읽을 수 없음")
    key, more = family.replace(" ", "-").replace(".", ""), "" if w["authors"] == 1 else " 외"
    label = f"{key}{more}({w['year']})"
    if label in BASE_LABELS:
        raise ValueError("늘 싣는 문헌과 이름과 연도가 같음")
    end = "" if w["title"].endswith(("?", "!", ".")) else "."
    link = w["doi"].replace("(", "%28").replace(")", "%29")
    return {**w, "label": label, "ref": clean(f"{family}, {given}".strip(", ") + f"{more} ({w['year']}). {w['title']}{end}") + " " + link}


def exact_numbers(*texts):
    """글에 실제로 있는 숫자만. allowed_numbers 의 기본 허용값(95, 100 들)을 넣지 않는다."""
    return {num_key(x) for t in texts for x in numbers(t)}


def prior_numbers(prior):
    return exact_numbers(*(p["finding"] + " " + p["label"] for p in (prior or {}).get("picked", [])))


def write_keys(prior):
    """쓸 칸 이름. 고른 선행 연구가 없으면 그 문단은 쓰지 않는다."""
    return [k for k in WRITE if k != "PRIOR" or (prior or {}).get("picked")]


BASE_LABELS = {"Miller(2024)", "Mallen 외(2023)", "Vu 외(2023)"}  # REFS 와 짝
CITE = re.compile(r"[A-Za-zÀ-ỹ'’-]+(?: 외)? ?\(\d{4}\)")


def lint_cites(key, text, prior):
    """인용은 받아 온 목록에 있는 것만, 목록에 있는 것은 빠짐없이."""
    labels = {p["label"] for p in (prior or {}).get("picked", [])}
    got = set(CITE.findall(text))
    bad = ["목록에 없는 인용: " + ", ".join(sorted(got - labels - BASE_LABELS))] if got - labels - BASE_LABELS else []
    if key == "PRIOR":
        if labels - got:
            bad.append("빠진 인용(이 꼴 그대로 써야 함): " + ", ".join(sorted(labels - got)))
        if re.search(r"(연구|논문)[가는은도이] *(아직 |거의 |아예 )*(없|드물|부족|적었|적어)|처음이(에요|었|라)|처음으로", text):
            bad.append("확인하지 않은 '연구가 없다·부족하다·처음이다'")
    return bad


# ── 사실 목록(뮤즈에게 주는 숫자)과 사전 등록 글 ─────────────────────────

def facts(d, res, date):
    A, S, H1, H2 = res["all"], res["said"], res["H1"], res["H2"]
    out = [f"조사 날짜: {date}", f"조사 대상: {d['object']} (원천: 공공데이터포털 '{d['title']}', 수정일 {d['modified']})", f"물은 값: {d['item']}",
           f"질문 틀: {d['question']}", f"표본: 모두 {res['n_sample']}건. {d['group_a']} {PER_GROUP}건, {d['group_b']} {PER_GROUP}건을 무작위로 뽑음",
           f"유효한 답: {res['n_valid']}건, 답을 받지 못한 문항: {res['n_missing']}건",
           f"맞음: {res['n_valid']}건 중 {A['correct']['k']}건, {pc(A['correct']['p'])}% (95% 신뢰구간 {ci(A['correct'])})",
           f"틀림: {A['wrong']['k']}건, {pc(A['wrong']['p'])}% ({ci(A['wrong'])})",
           f"값을 말하지 않음: {A['unknown']['k']}건, {pc(A['unknown']['p'])}% ({ci(A['unknown'])})"]
    if S["correct"]["n"]:
        out.append(f"값을 말한 답 {S['correct']['n']}건만 보면 맞음 {S['correct']['k']}건 {pc(S['correct']['p'])}% ({ci(S['correct'])}), 틀림 {S['wrong']['k']}건 {pc(S['wrong']['p'])}% ({ci(S['wrong'])})")
    for g in "ab":
        c = res[g]
        out.append(f"{d['group_' + g]}: {c['correct']['n']}건 중 맞음 {c['correct']['k']}건 {pc(c['correct']['p'])}% ({ci(c['correct'])}), 틀림 {c['wrong']['k']}건, 말하지 않음 {c['unknown']['k']}건")
    s1 = f"H1(값을 말한 답 가운데 틀린 비율이 10%보다 높다): {verdict_word(H1)}"
    s1 += f". 틀린 비율 {pc(H1['p'])}%, 보정한 p값 {pv(H1['holm'])}" if H1["tested"] else f". 값을 말한 답이 {H1['n']}건으로 기준 {MIN_CELL}건에 못 미침"
    s2 = f"H2(두 묶음 {d['group_a']}, {d['group_b']}의 정답률이 다르다): {verdict_word(H2)}"
    if H2["tested"]:
        s2 += f". 차이 {H2['diff'] * 100:+.1f}%p ({pc(H2['lo'])}~{pc(H2['hi'])}), 보정한 p값 {pv(H2['holm'])}"
    out += [s1, s2]
    for k, lab in (("said_official", "정부·공공기관 주소를 출처로 댄 답"), ("said_other", "그런 출처가 없는 답")):
        r = res[k]
        note = "" if r["n"] >= MIN_CELL else f" (표본 {MIN_CELL}건 미만이라 해석하지 않음)"
        out.append(f"[탐색] 값을 말한 답 중 {lab}: {r['n']}건, 그중 맞음 {r['k']}건{note}")
    return "\n".join(out)


def prereg(d, sample_sha, seed, date):
    kind = {"number": f"숫자 하나(단위 {d['unit']})", "date": "날짜 하나", "choice": "보기 가운데 하나: " + ", ".join(d.get("choices", []))}[d["type"]]
    return f"""# 사전 등록: {d['object']}의 {d['item']}

- 저자: Define404 Research
- 작성: {date} (Asia/Ho_Chi_Minh). 본 수집 전이다. 등록은 이 파일을 연구 저장소에 커밋하고 올리는 것으로 한다. 등록 뒤에는 고치지 않는다.

## 1. 연구 질문

{d['why']}

웹 검색을 쓰는 AI 비서는 {d['object']}의 {d['item']} 값을 정부 공개 자료와 같게 말하는가.

## 2. 가설

- H1 (1차): 값을 말한 답 가운데 틀린 답의 비율은 10%보다 높다.
- H2 (2차): 두 묶음({d['group_a']}, {d['group_b']})의 정답률은 다르다.
- 그 밖의 비교는 전부 탐색이다.

## 3. 모집단과 표본

- 원천: 공공데이터포털 {d['pk']} "{d['title']}" (https://www.data.go.kr/data/{d['pk']}/fileData.do), {date} 수신, 수정일 {d['modified']}, {d['license']}. SHA-256 {d['sha']}.
- 정답: 이 파일의 '{d['answer_col']}' 칸. 정답 종류는 {kind}.
- 제외: 정답 칸을 값 하나로 읽을 수 없는 줄, 질문에 쓰는 칸이 빈 줄, 질문이 다른 줄과 같아지는 줄({d['dup']}줄), 정답이 질문에 드러나는 줄, 설계 때 보기로 본 첫 {SHOWN}줄.
- 남은 후보 {d['pop']}건({d['group_a']} {d['pop_a']}, {d['group_b']} {d['pop_b']}). 묶음마다 {PER_GROUP}건을 시드 {seed}로 뽑는다. 결과 sampling/sample.csv (SHA-256 {sample_sha}).
- 묶음 칸: '{d['group_col']}'. {d['group_rule']}

## 4. 질문과 응답 시스템

- 질문 틀: "{d['question']}" 뒤에 답 형식 안내를 붙인다. 대상 1건에 질문 1개, 한국어.
- 응답 시스템: 메타(Meta)의 AI 비서 Muse 웹 화면(웹 검색 사용). {BATCH}문항씩 새 대화에서 묻는다. 답은 값과 출처 주소로 받고, 확인하지 못한 문항은 빈칸으로 두라고 안내한다.
- 질문에는 정답, 조사 목적, 묶음을 넣지 않는다.

## 5. 판정

- 정답 대조는 코드가 한다(tools/muse_report_lib.py judge). 답의 값이 정답과 같으면 맞음, 다르면 틀림, 값이 비었거나 하나로 읽히지 않으면 말하지 않음이다.
- 답을 받지 못한 문항은 최대 세 번까지 다시 묻고, 그래도 없으면 결측으로 두고 건수를 밝힌다. 결측이 10%를 넘으면 이 조사는 발행하지 않는다.

## 6. 분석

- 모든 비율에 윌슨 95% 신뢰구간. H1은 단측 정확 이항 검정(기준 10%), H2는 두 비율 차이의 뉴컴 95% 구간과 양측 z 검정. 두 p값은 홀름 보정(한쪽을 검정하지 못해도 가설 수는 2로 둔다), 유의수준 5%.
- 표본 {MIN_CELL}건 미만인 칸은 검정도 해석도 하지 않는다.
- 탐색: 값을 말한 답을 정부·공공기관 주소({OFFICIAL_TEXT}) 출처 유무로 나눈 정답률.

## 7. 한계로 미리 적는 것

- 응답 시스템이 하나다. 공개 자료가 늦게 고쳐졌으면 AI가 맞고 자료가 틀릴 수 있다.
- 주제 후보를 고를 때도 Muse를 썼다. 그때 보여 준 첫 {SHOWN}줄은 표본에서 뺐다. 같은 계정을 쓰므로 앞 대화의 영향이 남을 수 있다.
"""


# ── 원고 조립 ────────────────────────────────────────────────────────────
# 원고는 번호 붙은 조각(segs)과 놓는 순서(blocks)로 들고 있는다. 번역과 검수 지적도 이 번호로 주고받는다.

WRITE = {  # 뮤즈가 쓰는 칸: (설명, 최소 글자, 최대 글자)
    "TITLE": ("제목. 사장님이나 손님이 궁금해할 질문 꼴 한 문장", 12, 60),
    "SUBTITLE": ("부제. 무엇을 몇 건 물어 무엇과 맞춰 봤는지 한 문장. 마침표 없이", 30, 160),
    "DESC": ("사이트 설명 글. 조사 대상·건수·방법과 판정 결과 CSV를 담았다는 안내", 60, 220),
    "SITESUM": ("목록에 보일 요약 두 문장. 핵심 숫자 포함", 50, 200),
    "SUMMARY": ("요약 한 문단. 왜 쟀는지, 방법, 핵심 숫자, 가설 결과 순서", 250, 900),
    "KEY1": ("핵심 결과 첫째 줄(맞음 비율과 신뢰구간)", 30, 260),
    "KEY2": ("핵심 결과 둘째 줄(틀림, 말하지 않음)", 30, 260),
    "KEY3": ("핵심 결과 셋째 줄(가설 H1, H2 결과)", 30, 300),
    "INTRO1": ("서론 첫 문단. 배경만. 이 값을 왜 AI에게 묻게 되는지. 확인 안 된 통계나 사례를 넣지 않는다", 120, 600),
    "PRIOR": ("서론 가운데 문단. [선행 연구]의 연구마다 무엇을 쟀고 무엇을 알아냈는지 적고, 마지막 문장에서 이번 조사는 무엇을 재는 점이 다른지 쓴다. 모든 연구를 적힌 이름 꼴 그대로 부른다. 연구가 없다거나 부족하다거나 처음이라고 쓰지 않는다", 150, 900),
    "INTRO2": ("서론 마지막 문단. 그래서 이번 조사가 무엇을 쟀는지. 앞 문단의 중요하다는 말을 되풀이하지 않는다", 100, 600),
    "RES1": ("전체 결과 해설 문단", 100, 700),
    "RES2": ("가설 H1, H2 결과 해설 문단. 지지되지 않았으면 그대로 쓴다", 100, 700),
    "RES3": ("탐색 결과(출처) 해설 문단. 표본이 기준에 못 미치면 해석하지 않는다고 쓴다", 80, 600),
    "DISC1": ("논의 첫 문단. 제목과 서론의 물음에 먼저 답하고, 이 결과가 사장님과 손님에게 뜻하는 것", 120, 700),
    "DISC2": ("논의 둘째 문단. 다르게 해석할 수 있는 점과 조심할 점", 120, 700),
    "TODO1": ("가게에서 바로 할 일 첫째", 20, 220),
    "TODO2": ("가게에서 바로 할 일 둘째", 20, 220),
    "TODO3": ("가게에서 바로 할 일 셋째", 20, 220),
}

DOI_LINE = "DOI: {}"
REFS = [
    "Vu, T. 외 (2023). FreshLLMs: Refreshing Large Language Models with Search Engine Augmentation. arXiv:2310.03214. https://arxiv.org/abs/2310.03214",
    "Mallen, A. 외 (2023). When Not to Trust Language Models: Investigating Effectiveness of Parametric and Non-Parametric Memories. arXiv:2212.10511. https://arxiv.org/abs/2212.10511",
    "Miller, E. (2024). Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations. arXiv:2411.00640. https://arxiv.org/abs/2411.00640",
]


def build_doc(w, d, res, meta, caps, prior=None):
    """w: 뮤즈가 쓴 칸. meta: commit, commit_at, date, slug, folder, seed, sample_sha, attempts. 잠긴 조각(lock)은 코드가 쓴 글이라 검수 뒤에도 뮤즈가 고치지 않는다."""
    segs, blocks = {}, []

    def seg(text, lock=True, tr=True):
        i = len(segs) + 1
        segs[i] = {"t": text, "lock": lock, "tr": tr}
        return i

    def add(kind, text, lock=True, **kw):
        blocks.append({"k": kind, "s": seg(text, lock), **kw})

    def muse(kind, key):
        add(kind, w[key], lock=False, key=key)

    def table(no, caption, rows):
        blocks.append({"k": "table", "no": no, "s": seg(caption),
                       "rows": [[seg(c, tr=bool(re.search(r"[가-힣]", c))) for c in r] for r in rows]})

    def fig(no, name):
        if name in caps:
            blocks.append({"k": "fig", "no": no, "file": name, "s": seg(caps[name][0]), "alt": seg(caps[name][1])})

    A, H1, H2 = res["all"], res["H1"], res["H2"]
    site = f"https://define404.com/report/{meta['slug']}/"
    muse("h1", "TITLE")
    muse("subtitle", "SUBTITLE")
    add("meta", "저자: Define404 Research")
    add("meta", f"날짜: {meta['date']}")
    add("meta", f"유형: 측정 보고서. {d['object']} {res['n_sample']}건을 새로 묻고 규칙으로 판정했어요.")
    add("meta", f"사전 등록: 연구 저장소 커밋 {meta['commit']} ({meta['commit_at']} ICT). 수집 전에 가설, 표본, 판정 규칙, 분석 방법을 담은 prereg.md를 커밋했어요.")
    blocks.append({"k": "meta", "s": seg(DOI_LINE.format("발행 때 번호가 들어가요"), tr=False), "doi": True})
    add("meta", "이해관계: 저자 소속 Define404는 AI 응답 모니터링과 가게별 AI 노출 진단 서비스를 준비하고 있어요. 자사 제품은 조사 대상에 넣지 않았어요.")
    add("h2", "요약")
    muse("p", "SUMMARY")
    add("h3", "핵심 결과")
    for k in ("KEY1", "KEY2", "KEY3"):
        muse("li", k)
    add("h2", "1 서론")
    muse("p", "INTRO1")
    picked = (prior or {}).get("picked", [])
    if picked:
        muse("p", "PRIOR")
    muse("p", "INTRO2")
    add("p", f"가설은 두 개예요. H1(1차)은 값을 말한 답 가운데 틀린 답이 10%보다 많다는 가설이에요. H2(2차)는 두 묶음({d['group_a']}, {d['group_b']})의 정답률이 다르다는 가설이에요.")
    add("h2", "2 조사 방법")
    fig(1, "fig1-flow.svg")
    add("h3", "2.1 정답과 표본")
    add("p", f"정답은 공공데이터포털에 공개된 \"{d['title']}\" 파일의 '{d['answer_col']}' 칸이에요. {meta['received']}에 받았고, 포털에 적힌 수정일은 {d['modified']}이에요. 이용 조건은 {d['license']}이에요.")
    add("p", f"정답을 값 하나로 읽을 수 없는 줄, 질문에 쓰는 칸이 빈 줄, 질문이 서로 같아지는 줄, 설계할 때 본 첫 {SHOWN}줄은 뺐어요. 남은 후보 {d['pop']:,}건에서 {d['group_a']} {PER_GROUP}건과 {d['group_b']} {PER_GROUP}건을 무작위로 뽑았어요. 시드는 {meta['seed']}이에요. 두 묶음에서 같은 수를 뽑았기 때문에 전체 비율은 이 표본 안의 비율이고, 모집단 전체의 비율은 아니에요.")
    add("p", f"묶음은 '{d['group_col']}' 칸으로 나눴어요. {d['group_rule']}")
    add("h3", "2.2 질문과 응답 시스템")
    add("p", f"질문 틀은 \"{d['question']}\"예요. 중괄호 자리에 표의 값을 그대로 넣고, 뒤에 답 형식 안내를 붙였어요.")
    add("p", f"응답 시스템은 메타(Meta)의 AI 비서 Muse 웹 화면 하나예요. 웹 검색을 쓰는 상태에서 {BATCH}문항씩 새 대화를 열어 한국어로 물었고, 값과 출처 주소를 함께 받았어요. 확인하지 못한 문항은 빈칸으로 두라고 했어요. 질문에는 정답과 조사 목적을 넣지 않았어요. 수집 기간은 {meta['collected']}이에요. 받지 못한 문항은 최대 세 번까지 다시 물었고, {res['n_sample']}건 가운데 {res['n_valid']}건의 답을 받았어요.")
    add("h3", "2.3 판정과 분석")
    add("p", "판정은 코드가 했어요. 답의 값이 정답과 같으면 맞음, 다르면 틀림, 값이 비었거나 하나로 읽히지 않으면 말하지 않음이에요. " + f"값은 있었지만 하나로 읽히지 않은 답은 {res['n_unreadable']}건이에요. AI가 다른 AI의 답을 채점하는 방식은 쓰지 않았어요.")
    add("p", f"모든 비율에 윌슨 95% 신뢰구간을 붙였어요. H1은 단측 정확 이항 검정, H2는 두 비율 차이의 뉴컴 95% 신뢰구간과 양측 z 검정이에요. p값은 홀름 방법으로 보정했어요. 표본이 {MIN_CELL}건보다 적은 칸은 검정도 해석도 하지 않아요. 신뢰구간과 표본 기준은 Miller(2024)와 Mallen 외(2023)를, 웹 검색을 붙인 AI를 정답이 정해진 질문으로 재는 방식은 Vu 외(2023)를 참고했어요.")
    if picked:
        add("h3", "2.4 선행 연구를 찾은 방법")
        add("p", f"선행 연구는 답 수집을 마친 뒤인 {prior['date']}에 논문 색인 OpenAlex에서 찾았어요. 검색어는 {', '.join(prior['queries'])}이에요. "
                 f"{PRIOR_FROM}년부터 나왔고 초록이 있으며 철회되지 않은 논문을 검색어마다 앞에서 {prior['per_query']}편까지, 모두 {prior['found']}편 받았어요. 서로 겹친 논문, 인용이 {PRIOR_CITED}회보다 적은 논문, DOI나 저자 이름이 없거나 초록이 너무 짧은 논문을 빼고 {prior['kept']}편이 남았어요. "
                 f"그 가운데 Muse가 초록을 보고 이번 조사와 가까운 {len(picked)}편을 골랐어요. 고른 논문은 DOI 등록 기록과 제목, 저자를 맞춰 봤어요. 논문 전체가 아니라 초록만 확인했어요.")
    add("h2", "3 결과")
    add("h3", f"3.1 {d['item']} 정답률")
    head = ["구분", "답한 문항", "맞음", "틀림", "말하지 않음"]
    table(1, f"{d['item']} 판정 결과 (괄호는 비율과 95% 신뢰구간)", [head] + [
        [lab, str(c["correct"]["n"])] + [full(c[k]) for k in ("correct", "wrong", "unknown")]
        for lab, c in (("전체", A), (d["group_a"], res["a"]), (d["group_b"], res["b"]))])
    fig(2, "fig2-hundred.svg")
    muse("p", "RES1")
    add("h3", "3.2 사전 등록 가설")

    def hrow(name, h, effect):
        return [name, effect, pv(h["p_value"]) if h["tested"] else "없음", pv(h["holm"]) if h["tested"] else "없음", verdict_word(h)]

    table(2, "사전 등록 가설 검정 결과 (괄호는 95% 신뢰구간)", [["가설", "측정값", "p값", "보정한 p값", "판정"],
          hrow("H1", H1, f"틀린 비율 {pc(H1['p'])}% ({ci(H1)}), {H1['n']}건"),
          hrow("H2", H2, f"차이 {H2['diff'] * 100:+.1f}%p ({pc(H2['lo'])}~{pc(H2['hi'])})" if H2["tested"] else "없음")])
    fig(3, "fig3-groups.svg")
    muse("p", "RES2")
    add("h3", "3.3 탐색: 출처와 정답")
    add("p", f"여기부터는 사전 등록 가설이 아닌 탐색 분석이에요. 값을 말한 답을 정부·공공기관 주소({OFFICIAL_TEXT}로 끝나는 주소)를 댄 답과 그 밖의 답으로 나눴어요.")
    fig(4, "fig4-sources.svg")
    muse("p", "RES3")
    add("h2", "4 논의")
    muse("p", "DISC1")
    muse("p", "DISC2")
    add("h3", "가게에서 바로 할 일")
    for k in ("TODO1", "TODO2", "TODO3"):
        muse("li", k)
    add("h2", "5 한계")
    for s in (
        "응답 시스템이 Muse 하나라 다른 AI와 비교할 수 없어요. 웹 화면으로 물었기 때문에 어느 모델 판본이 답했는지 알 수 없어요.",
        f"정답은 공개 파일의 값이에요. 파일 수정일({d['modified']}) 뒤에 실제 값이 바뀌었으면 AI 답이 맞고 파일이 틀릴 수 있어요.",
        f"주제 후보를 고르는 데도 Muse를 썼어요. 그때 본 {SHOWN}줄은 표본에서 뺐지만, 같은 계정을 써서 앞 대화의 영향이 남았을 수 있어요.",
        f"한 대화에서 {BATCH}문항을 이어 물어 앞 문항이 뒤 문항에 영향을 줬을 수 있어요.",
        f"원천이 {d['org']} 자료 하나예요. 다른 지역이나 다른 기관의 자료로 넓혀 말할 수 없어요.",
        "표의 이름을 그대로 넣어 물었어요. 실제로 두루뭉술하게 묻는 상황보다 쉬운 조건이에요."):
        add("ol", s)
    add("h2", "6 윤리와 이해관계")
    add("p", "정부가 공개한 자료만 썼고, 사람 이름이나 연락처 칸은 처음부터 뺐어요. AI 답 원문은 공개하지 않고 코드가 읽은 값과 판정만 공개해요. 외부 연구비는 없어요.")
    add("h2", "7 재현 방법")
    add("li", f"공개 저장소: https://github.com/johndefine404/define404-research-public (경로 {meta['folder']})")
    add("li", f"정답 원천: https://www.data.go.kr/data/{d['pk']}/fileData.do (SHA-256 {d['sha']})")
    add("li", f"표본: sampling/sample.csv (시드 {meta['seed']}, SHA-256 {meta['sample_sha']})")
    add("li", "질문: collect/questions.json, 판정: judge/judged.csv, 분석 결과: analysis/results.json. 원고의 숫자는 이 결과 파일에서만 옮겼어요.")
    add("li", "표본 추출, 판정, 통계, 그림 코드: tools/muse_report_lib.py. 표준 라이브러리만 써요.")
    add("li", f"문항별 판정 자료(CSV): https://define404.com/report/data/{meta['slug']}-summary.csv")
    add("h2", "참고문헌")
    for r in REFS:
        blocks.append({"k": "li", "s": seg(r, tr=False)})
    for p in picked:
        blocks.append({"k": "li", "s": seg(p["ref"], tr=False)})
    add("cite", f"인용: Define404 Research ({meta['date'][:4]}). {w['TITLE']}. {site}", tr_title=True)
    for k in ("DESC", "SITESUM"):
        blocks.append({"k": "hidden", "s": seg(w[k], lock=False), "key": k})
    stats = [(f"{A['correct']['k']} / {res['n_valid']}", f"AI가 공개된 값과 같게 말한 답. {pc(A['correct']['p'])}%(95% 신뢰구간 {ci(A['correct'])})"),
             (f"{pc(A['wrong']['p'])}%", f"다른 값을 말한 답. {res['n_valid']}건 중 {A['wrong']['k']}건({ci(A['wrong'])})"),
             (f"{pc(A['unknown']['p'])}%", f"값을 말하지 않은 답. {res['n_valid']}건 중 {A['unknown']['k']}건({ci(A['unknown'])})")]
    stats = [{"b": b, "s": seg(s)} for b, s in stats]
    return {"slug": meta["slug"], "segs": {str(k): v for k, v in segs.items()}, "blocks": blocks, "stats": stats}


NOTE = {"en": "This is a translation. The reference version is the Korean original, version 1: {u}",
        "ja": "これは翻訳版です。基準となるのは韓国語原本、第1版です: {u}",
        "zh": "本文为译本。基准版本为韩语原文第1版：{u}",
        "vi": "Đây là bản dịch. Bản gốc là tiếng Hàn, phiên bản 1: {u}"}
FIGW = {"ko": ("그림", "표"), "en": ("Figure", "Table"), "ja": ("図", "表"), "zh": ("图", "表"), "vi": ("Hình", "Bảng")}
INFO = {"ko": "조사 정보", "en": "About this study", "ja": "調査情報", "zh": "调查信息", "vi": "Thông tin khảo sát"}


def text_of(doc, i, lg="ko", tr=None):
    s = doc["segs"][str(i)]
    return s["t"] if lg == "ko" or not s["tr"] else (tr or {})[str(i)]


def markdown(doc, lg="ko", tr=None, prefix=None):
    """원고 md. prefix=True 면 그림·표 머리를 한국어로 둔다(변환기가 그 낱말로 찾는다)."""
    g = lambda i: text_of(doc, i, lg, tr)
    fw, tw = FIGW["ko" if prefix else lg]
    out, ol, prev = [], 0, None
    for b in doc["blocks"]:
        k = b["k"]
        if k == "hidden":
            continue
        if prev in ("meta", "li", "ol") and k != prev:
            out.append("")
        if k == "h1":
            out += ["# " + g(b["s"]), ""]
            if lg != "ko":
                out += [NOTE[lg].format(u=f"https://define404.com/report/{doc['slug']}/"), ""]
        elif k in ("h2", "h3"):
            out += [("## " if k == "h2" else "### ") + g(b["s"]), ""]
        elif k in ("subtitle", "p", "cite"):
            out += [g(b["s"]), ""]
        elif k in ("meta", "li"):
            out.append("- " + g(b["s"]))
        elif k == "ol":
            ol += 1
            out.append(f"{ol}. " + g(b["s"]))
        elif k == "fig":
            out += [f"{fw} {b['no']}. {g(b['s'])}", "", f"![{g(b['alt'])}](figures/{b['file']})", ""]
        elif k == "table":
            rows = [[g(c) for c in r] for r in b["rows"]]
            out += [f"{tw} {b['no']}. {g(b['s'])}", "", "| " + " | ".join(rows[0]) + " |", "|" + "---|" * len(rows[0])]
            out += ["| " + " | ".join(r) + " |" for r in rows[1:]] + [""]
        prev = k
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"


def site_html(doc, report_dir, lg="ko", tr=None):
    """사이트 본문 조각. 그림은 report_dir/figures 에서 읽어 글 안에 넣는다."""
    tmp = report_dir / f"_tmp_{lg}.md"
    tmp.write_text(markdown(doc, lg, tr, prefix=True), encoding="utf-8", newline="\n")
    try:
        stats = [{"b": s["b"], "span": text_of(doc, s["s"], lg, tr)} for s in doc["stats"]]
        h = conv.convert(tmp, stats, INFO[lg])
    finally:
        tmp.unlink(missing_ok=True)
    fw, tw = FIGW[lg]
    h = re.sub(r"(<figcaption>)그림 (\d+)\.", rf"\g<1>{fw} \2.", h)
    return re.sub(r"(<caption>)표 (\d+)\.", rf"\g<1>{tw} \2.", h)


# ── 글 검사 ──────────────────────────────────────────────────────────────

def clean(s):
    s = re.sub(r"\s*—\s*", ", ", str(s)).replace("**", "").replace("`", "")
    return re.sub(r"\s+", " ", s).strip().strip("\u200b")


def numbers(s):
    return [x.replace(",", "") for x in NUMTOK.findall(re.sub(r"https?://\S+", "", s))]


def num_key(x):
    return f"{float(x):g}"


def lint_ko(key, text, allowed, prior=None):
    """한국어 칸 검사. 문제 목록(없으면 빈 목록)."""
    _, lo, hi = WRITE[key]
    bad = lint_cites(key, text, prior)
    if key == "PRIOR":
        allowed = (allowed - {"95", "100"}) | prior_numbers(prior)
    if not lo <= len(text) <= hi:
        bad.append(f"길이 {len(text)}자(기준 {lo}~{hi}자)")
    extra = sorted({x for x in numbers(text) if num_key(x) not in allowed})
    if extra:
        bad.append("사실 목록에 없는 숫자: " + ", ".join(extra))
    if re.search(r"[—§|*`#<>{}]|https?://|\[\[|✨", text):
        bad.append("쓸 수 없는 기호나 주소")
    if key not in ("TITLE", "SUBTITLE"):
        ends = [x.strip() for x in re.split(r"(?<=[가-힣\)\"])[.?!](?:\s+|$)", text) if x.strip()]
        wrong = [x[-12:] for x in ends if not re.search(r"[요죠][\"')]*$", x)]
        if wrong:
            bad.append("해요체로 끝나지 않는 문장: " + " / ".join(wrong[:3]))
    if re.search(r"최초|획기적|놀랍|혁신", text):
        bad.append("근거 없는 강조 낱말")
    return bad


def allowed_numbers(*texts):
    out = {"1", "2", "3", "95", "100"}
    for t in texts:
        out |= {num_key(x) for x in numbers(t)}
    return out


def links_in(s):
    """글 속 주소 모음. 주소를 괄호로 싸거나 뒤에 문장 부호를 붙인 것은 같은 주소로 본다(12-21~25 인용 줄이 이 때문에 계속 걸렸다)."""
    return {u.rstrip(".,;:") for u in re.findall(r"https?://[^\s()（）「」『』【】<>\"'“”、。，；]+", s)}


def lint_tr(src, dst, lg):
    """번역 조각 검사: 숫자 일치, 한글 잔존, 금지 기호."""
    if not dst:
        return ["빈 번역"]
    bad = []
    # 12 이하 정수는 낱말로 옮길 수 있어(two, 셋째) 빼고, 나머지 숫자는 빠짐도 더함도 없어야 한다
    big = lambda s: Counter(num_key(x) for x in numbers(s) if "." in x or float(x) > 12) + Counter(num_key(x) + "%" for x in re.findall(r"(\d+(?:\.\d+)?)\s*%", s))
    a, b = big(src), big(dst)
    if a != b:
        bad.append(f"숫자가 다름(빠짐 {list((a - b))}, 더함 {list((b - a))})")
    if links_in(src) != links_in(dst):
        bad.append("주소가 다름")
    if re.search(r"[—§|*`<>]|\[\[|\]\(", dst):
        bad.append("쓸 수 없는 기호")
    han = len(re.findall(r"[가-힣]", re.sub(r"[\"'“”‘’(（「『《][^\"'“”‘’)）」』》]*[\"'“”‘’)）」』》]", "", dst)))
    if han > max(12, 0.3 * len(dst)):
        bad.append("한국어가 그대로 남음")
    return bad


def parse_marked(text):
    """'[[이름]] 내용' 꼴 답을 {이름: 내용} 으로 읽는다."""
    out = {}
    for m in re.finditer(r"\[\[([A-Z]+\d*|\d+)\]\]\s*(.*?)(?=\[\[(?:[A-Z]+\d*|\d+)\]\]|\Z)", text or "", re.S):
        v = clean(m.group(2))
        if v:
            out[m.group(1)] = v
    return out
