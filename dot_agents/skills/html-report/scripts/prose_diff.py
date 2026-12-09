#!/usr/bin/env python3
"""文章の修正前後から、変わった箇所だけを HTML の断片にして出す。

    python3 prose_diff.py <修正前の全文> <修正後の全文> [--only 2,5] [--list]

左右に並べた修正前後は、読み手が目で照合することになる。手で抜き出した差分は、挙げた箇所で全部かを
読み手が確かめられない。そこで全文 2 つから機械的に作り、1 本の文章として見せる。

- 変わらない文はそのまま、消す文は <del>、足す文は <ins> で囲む
- 似ている行の組は、行の中を文の単位で比べる。その中でよく似た文の組だけ、語の単位で強調する。
  似ていない文を文の中で継ぎはぎにすると、「足しません」が「進みません」に変わるような意味の逆転が、
  小さな修正に見えてしまう
- 変更箇所ごとに、直近の Markdown の見出しをラベルにする
- 空行や末尾の改行だけの違いは数えない

標準出力に template.html の .chg 部品（<details class="fold"> の中に置く）を、標準エラーに件数を出す。
--list は変更箇所の一覧（番号・種類・見出し・増減の字数）だけを出す。--only は番号で絞る。
"""
import argparse
import difflib
import html
import re
import sys
from collections import namedtuple

Hunk = namedtuple("Hunk", "number heading kind body added removed")

# これより似ていない行の組は、行の中を比べず、消す行と足す行を並べる
LINE_MIN = 0.45
# これより似ていない文の組は、文の中を強調せず、消す文と足す文を並べる
SENTENCE_MIN = 0.65

SENTENCE = re.compile(r"[^。]*。|[^。]+$")
TOKEN = re.compile(r"`[^`\n]*`|[A-Za-z0-9_./:=-]+|\s+|.", re.S)
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
CHIP = {"追加": "good", "削除": "bad", "書き換え": "off"}


def similarity(x, y):
    return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio()


def wrap(tag, text):
    return f"<{tag}>{html.escape(text)}</{tag}>" if text else ""


def opcodes(xs, ys):
    return difflib.SequenceMatcher(None, xs, ys, autojunk=False).get_opcodes()


def align(xs, ys, minimum):
    """書き換えられた並びを、似ている組（類似度が minimum 以上）が最も多くなるように対応づける。"""
    m, n = len(xs), len(ys)
    score = [[similarity(x, y) for y in ys] for x in xs]
    best = [[0.0] * (n + 1) for _ in range(m + 1)]
    for i in range(m - 1, -1, -1):
        for j in range(n - 1, -1, -1):
            pair = score[i][j] + best[i + 1][j + 1] if score[i][j] >= minimum else -1.0
            best[i][j] = max(pair, best[i + 1][j], best[i][j + 1])
    out, i, j = [], 0, 0
    while i < m or j < n:
        paired = i < m and j < n and score[i][j] >= minimum
        if paired and best[i][j] == score[i][j] + best[i + 1][j + 1]:
            out.append((xs[i], ys[j]))
            i, j = i + 1, j + 1
        elif i < m and (j == n or best[i][j] == best[i + 1][j]):
            out.append((xs[i], None))
            i += 1
        else:
            out.append((None, ys[j]))
            j += 1
    return out


def replaced(xs, ys, minimum, pair_diff):
    """書き換えられた並びを、消すもの・足すもの・似ている組の差分に分けて順に返す。"""
    parts, pending = [], []
    # 消すものは、対になる足すものの直前にまとめて出す（交互に並ぶと読みにくい）
    for x, y in align(xs, ys, minimum):
        if y is None:
            pending.append(wrap("del", x))
            continue
        parts.extend(pending)
        pending = []
        parts.append(wrap("ins", y) if x is None else pair_diff(x, y))
    return parts + pending


def word_diff(before, after):
    """よく似た 2 文の違いを、語の単位で強調する。"""
    a, b = TOKEN.findall(before), TOKEN.findall(after)
    ops = opcodes(a, b)
    merged = []
    for i, (tag, i1, i2, j1, j2) in enumerate(ops):
        # 変更に挟まれた 1〜2 文字の一致を残すと、強調が細切れになって読めない
        short_equal = tag == "equal" and 0 < i < len(ops) - 1 and len("".join(a[i1:i2]).strip()) <= 2
        tag = "equal" if tag == "equal" and not short_equal else "replace"
        if merged and merged[-1][0] == tag == "replace":
            merged[-1][1] += a[i1:i2]
            merged[-1][2] += b[j1:j2]
        else:
            merged.append([tag, a[i1:i2], b[j1:j2]])
    parts = []
    for tag, removed, added in merged:
        if tag == "equal":
            parts.append(html.escape("".join(removed)))
        else:
            parts.append(wrap("del", "".join(removed)) + wrap("ins", "".join(added)))
    return "".join(parts)


def sentence_diff(before, after):
    """似ている 2 行を文の単位で比べ、よく似た文の組だけ文の中を強調する。"""
    xs, ys = SENTENCE.findall(before), SENTENCE.findall(after)
    parts = []
    for tag, i1, i2, j1, j2 in opcodes(xs, ys):
        if tag == "equal":
            parts.append(html.escape("".join(xs[i1:i2])))
        else:
            parts.extend(replaced(xs[i1:i2], ys[j1:j2], SENTENCE_MIN, word_diff))
    return "".join(parts)


def line_diff(xs, ys):
    """変更箇所の行の並びを比べる。改行は行の区切りとしてだけ扱い、消す・足すの対象にしない。"""
    lines = []
    for tag, i1, i2, j1, j2 in opcodes(xs, ys):
        if tag == "equal":
            lines.extend(html.escape(x) for x in xs[i1:i2])
        else:
            lines.extend(replaced(xs[i1:i2], ys[j1:j2], LINE_MIN, sentence_diff))
    body = "\n".join(lines).strip("\n")
    # 続けて消す文・足す文は 1 つの範囲にまとめる
    return body.replace("</del><del>", "").replace("</ins><ins>", "")


def headings_by_line(lines):
    """各行について、その行までで最も近い見出しを返す。コードの囲みの中の # は見出しにしない。"""
    out, current, fence = [], "", False
    for line in lines:
        if FENCE.match(line):
            fence = not fence
        elif not fence:
            m = HEADING.match(line)
            if m:
                current = m.group(1)
        out.append(current)
    return out


def first_content_line(lines, start, end):
    for k in range(start, end):
        if lines[k].strip():
            return k
    return None


def changed_ranges(xs, ys):
    """変わった行の範囲を返す。空行だけを挟んで続く変更は 1 か所にまとめる。"""
    ranges = []
    absorbed = None
    for tag, i1, i2, j1, j2 in opcodes(xs, ys):
        if tag == "equal":
            blank_gap = ranges and not "".join(xs[i1:i2]).strip()
            absorbed = (i2, j2) if blank_gap else None
            continue
        if ranges and absorbed == (i1, j1):
            ranges[-1][1], ranges[-1][3] = i2, j2
        else:
            ranges.append([i1, i2, j1, j2])
        absorbed = None
    return ranges


def text_len(body, tag):
    return sum(len(html.unescape(t)) for t in re.findall(rf"<{tag}>(.*?)</{tag}>", body, re.S))


def hunks(before, after):
    """修正前後の全文から、変更箇所の一覧を作る。空行や末尾の改行だけの違いは数えない。"""
    xs, ys = before.splitlines(), after.splitlines()
    head_x, head_y = headings_by_line(xs), headings_by_line(ys)
    out = []
    for i1, i2, j1, j2 in changed_ranges(xs, ys):
        at_old, at_new = first_content_line(xs, i1, i2), first_content_line(ys, j1, j2)
        if at_old is None and at_new is None:
            continue
        kind = "追加" if at_old is None else "削除" if at_new is None else "書き換え"
        heading = head_y[at_new] if at_new is not None else head_x[at_old]
        body = line_diff(xs[i1:i2], ys[j1:j2])
        out.append(Hunk(len(out) + 1, heading, kind, body, text_len(body, "ins"), text_len(body, "del")))
    return out


def render(hunk):
    heading = html.escape(hunk.heading) if hunk.heading else "（見出しの前）"
    return (
        f'<div class="chg"><p class="chg-h"><span class="num">{hunk.number}</span>'
        f"<strong>{heading}</strong>"
        f'<span class="chip {CHIP[hunk.kind]}">{hunk.kind}</span></p>'
        f'<pre class="wrap diff"><code>{hunk.body}</code></pre></div>'
    )


def main():
    parser = argparse.ArgumentParser(description="文章の修正前後から、変わった箇所だけを HTML の断片にして出す")
    parser.add_argument("before", help="修正前の全文のファイル")
    parser.add_argument("after", help="修正後の全文のファイル")
    parser.add_argument("--only", help="出す変更箇所の番号（カンマ区切り）。--list で番号を確かめる")
    parser.add_argument("--list", action="store_true", help="変更箇所の一覧だけを出す")
    args = parser.parse_args()

    with open(args.before, encoding="utf-8") as f:
        before = f.read()
    with open(args.after, encoding="utf-8") as f:
        after = f.read()
    found = hunks(before, after)
    counts = {kind: sum(1 for h in found if h.kind == kind) for kind in CHIP}
    print(
        f"変更箇所 {len(found)} 件（追加 {counts['追加']}、削除 {counts['削除']}、書き換え {counts['書き換え']}）",
        file=sys.stderr,
    )
    if args.only:
        wanted = {int(n) for n in args.only.split(",") if n.strip()}
        missing = sorted(wanted - {h.number for h in found})
        if missing:
            sys.exit(f"--only の番号 {missing} はありません。--list で番号を確かめてください")
        found = [h for h in found if h.number in wanted]
    for h in found:
        if args.list:
            print(f"{h.number}\t{h.kind}\t{h.heading or '（見出しの前）'}\t+{h.added} -{h.removed}")
        else:
            print(render(h))


if __name__ == "__main__":
    main()
