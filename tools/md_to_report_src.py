#!/usr/bin/env python3
# [Define404] 기준본 원고(md)를 사이트 report-src 조각(html)으로 옮긴다.
# 사용: python3 tools/md_to_report_src.py <원고.md> <출력.html> [--stats stats.json]
# 원고 구조(고정): # 제목 / (번역 안내) / 부제 문단 / 머리 목록 / ## 요약 / ### 핵심 결과 / 본문. --label 로 "조사 정보" 머리를 언어별로 바꾼다.
# 그림은 "그림 N. 캡션" 줄 + ![대체 글](figures/x.svg) 줄을 <figure class="ar-fig">(SVG 직접 삽입)로 바꾼다.
# 표는 "표 N. 캡션" 줄 + 마크다운 표를 <div class="ar-table"><table><caption>으로 바꾼다.
# stats.json: [{"b": "54 / 200", "span": "설명"}, ...] 3개. 요약 문단 바로 뒤에 ar-stats로 넣는다.
import html
import json
import re
import sys
from pathlib import Path


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" rel="noopener">\1</a>', s)
    s = re.sub(r"(?<![\"'>=])(https?://[^\s<)]+[^\s<).,])", r'<a href="\1" rel="noopener">\1</a>', s)
    return s


def cell_breaks(s):
    """표 칸: 휴대폰 폭에서 숫자 중간이 아니라 범위 기호(~)와 쌍반점 뒤에서 줄이 바뀌게 한다(7호부터)."""
    return re.sub(r"(?<=\d)~(?=-?\d)", "~<wbr>", s).replace("; ", ";<wbr> ")


def svg_inline(path):
    t = Path(path).read_text(encoding="utf-8")
    return t.replace(' xmlns="http://www.w3.org/2000/svg"', "").strip()


def convert(md_path, stats=None, info_label="조사 정보"):
    md_path = Path(md_path)
    lines = md_path.read_text(encoding="utf-8").splitlines()
    out, i = [], 0
    # 머리: 제목, (번역본이면 번역 안내 문단), 부제, 머리 목록
    assert lines[0].startswith("# ")
    i = 1
    paras = []
    while i < len(lines) and not lines[i].startswith("- "):
        if lines[i].strip():
            paras.append(lines[i].strip())
        i += 1
    note = paras[0] if len(paras) > 1 else None
    subtitle = paras[-1]
    meta = []
    while i < len(lines) and not lines[i].startswith("## "):
        if lines[i].startswith("- "):
            meta.append(lines[i][2:].strip())
        i += 1
    # 요약: 첫 ## 아래 문단, 그다음 ### 가 핵심 결과
    i += 1
    summary = []
    while not lines[i].startswith("### "):
        if lines[i].strip():
            summary.append(lines[i].strip())
        i += 1
    key_head = lines[i][4:].strip()
    i += 1
    if note:
        out.append(f'<p class="ar-note">{inline(note)}</p>')
    out.append(f'<p class="ar-lead">{inline(" ".join(summary))}</p>\n')
    if stats:
        out.append('<div class="ar-stats">')
        for s in stats:
            out.append(f'  <div class="ar-stat"><b>{html.escape(s["b"])}</b><span>{inline(s["span"])}</span></div>')
        out.append("</div>\n")
    out.append(f"<h2>{html.escape(info_label)}</h2>")
    out.append(f"<p>{inline(subtitle)}</p>")
    out.append('<ul class="ar-dots">')
    for m in meta:
        out.append(f"  <li>{inline(m)}</li>")
    out.append("</ul>\n")
    out.append(f"<h2>{inline(key_head)}</h2>")
    # 본문
    body = lines[i:]
    j = 0
    pending_fig = None
    pending_tab = None

    def flush_list(items, ordered):
        tag = "ol" if ordered else "ul"
        out.append(f'<{tag} class="ar-dots">')
        for it in items:
            out.append(f"  <li>{inline(it)}</li>")
        out.append(f"</{tag}>")

    while j < len(body):
        ln = body[j]
        s = ln.strip()
        if not s or s.startswith("<!--"):
            j += 1
            continue
        if s.startswith("### "):
            out.append(f"<h3>{inline(s[4:])}</h3>")
            j += 1
            continue
        if s.startswith("## "):
            out.append(f"\n<h2>{inline(s[3:])}</h2>")
            j += 1
            continue
        if re.match(r"^그림 \d+\. ", s):
            pending_fig = s
            j += 1
            continue
        if re.match(r"^표 \d+\. ", s):
            pending_tab = s
            j += 1
            continue
        m = re.match(r"^!\[[^\]]*\]\(([^)]+\.svg)\)$", s)
        if m:
            svg = svg_inline(md_path.parent / m.group(1))
            out.append(f'<figure class="ar-fig">\n{svg}\n<figcaption>{inline(pending_fig or "")}</figcaption>\n</figure>')
            pending_fig = None
            j += 1
            continue
        if s.startswith("|"):
            rows = []
            while j < len(body) and body[j].strip().startswith("|"):
                rows.append([c.strip() for c in body[j].strip().strip("|").split("|")])
                j += 1
            head, data = rows[0], [r for r in rows[2:]]
            out.append('<div class="ar-table">\n<table>')
            if pending_tab:
                out.append(f"  <caption>{inline(pending_tab)}</caption>")
            out.append("  <thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead>")
            out.append("  <tbody>")
            for r in data:
                out.append("    <tr>" + "".join(f"<td>{cell_breaks(inline(c))}</td>" for c in r) + "</tr>")
            out.append("  </tbody>\n</table>\n</div>")
            pending_tab = None
            continue
        if re.match(r"^(- |\d+\. )", s):
            ordered = bool(re.match(r"^\d+\. ", s))
            items = []
            while j < len(body) and re.match(r"^(- |\d+\. )", body[j].strip()):
                items.append(re.sub(r"^(- |\d+\. )", "", body[j].strip()))
                j += 1
            flush_list(items, ordered)
            continue
        out.append(f"<p>{inline(s)}</p>")
        j += 1
    return "\n".join(out) + "\n"


def main():
    md, dst = sys.argv[1], sys.argv[2]
    stats = None
    label = sys.argv[sys.argv.index("--label") + 1] if "--label" in sys.argv else "조사 정보"
    if "--stats" in sys.argv:
        stats = json.loads(Path(sys.argv[sys.argv.index("--stats") + 1]).read_text(encoding="utf-8"))
    Path(dst).write_text(convert(md, stats, label), encoding="utf-8")
    print("wrote", dst)


if __name__ == "__main__":
    main()
