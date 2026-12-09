"""prose_diff.py のテスト。

実行: python3 -m unittest discover -s <この skill の配置先>/scripts -p 'test_prose_diff.py'
"""
import html
import os
import re
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prose_diff  # noqa: E402


def bodies(before, after):
    return [h.body for h in prose_diff.hunks(before, after)]


class SentenceDiffTest(unittest.TestCase):
    def test_reversed_meaning_sentence_is_replaced_whole(self):
        # 文字が偶然一致するだけの文を文中で継ぎはぎにすると、意味が逆になったことが読み取れない
        before = "鍵は帰る前に受付へ返します。合鍵は作りません（決定済み）。\n"
        after = "鍵は帰る前に受付へ返します。合鍵ができて受け取りが済むまで、次の部屋へ移りません。\n"
        (body,) = bodies(before, after)
        self.assertIn("<del>合鍵は作りません（決定済み）。</del>", body)
        self.assertIn("<ins>合鍵ができて受け取りが済むまで、次の部屋へ移りません。</ins>", body)

    def test_small_edit_is_highlighted_inside_sentence(self):
        before = "材料は手順 1 で量ったものを使うので、手順 3 では量り直しません。\n"
        after = "材料は手順 1b で量ったものを使うので、手順 3 では量り直しません。\n"
        (body,) = bodies(before, after)
        self.assertIn("材料は手順 <del>1</del><ins>1b</ins> で量った", body)
        self.assertEqual(body.count("<del>"), 1)

    def test_unchanged_sentence_in_changed_paragraph_stays_plain(self):
        before = "部屋の予約は変わっていません。弁当は頼んでいません。\n"
        after = "部屋の予約は変わっていません。弁当は昨日のうちに注文して、もう届いています。\n"
        (body,) = bodies(before, after)
        self.assertTrue(body.startswith("部屋の予約は変わっていません。"))

    def test_text_added_at_line_end_stays_on_the_same_line(self):
        # 行末の改行を消す文字として扱うと、足した語句が次の行に落ちて別の項目に見える
        before = "- 棚に在庫が残っていない\n- 次の項目\n"
        after = "- 棚に在庫が残っていない（目視の確認。数え間違いが 2 件ありました）\n- 次の項目\n"
        (body,) = bodies(before, after)
        self.assertEqual(body, "- 棚に在庫が残っていない<ins>（目視の確認。数え間違いが 2 件ありました）</ins>")

    def test_text_removed_at_line_end_adds_no_blank_line(self):
        before = "- 棚に在庫が残っていない（目視の確認。数え間違いが 2 件ありました）\n- 次の項目\n"
        after = "- 棚に在庫が残っていない\n- 次の項目\n"
        (body,) = bodies(before, after)
        self.assertNotIn("\n", body)

    def test_unrelated_lines_are_shown_as_removed_then_added(self):
        before = "## 節\n\nls -la /var/log\n"
        after = "## 節\n\n記録は残していません。\n"
        (body,) = bodies(before, after)
        self.assertEqual(body, "<del>ls -la /var/log</del>\n<ins>記録は残していません。</ins>")

    def test_angle_brackets_are_escaped(self):
        before = "名前は <旧い名前> を使う。\n"
        after = "名前は <新しい名前> を使う。\n"
        (body,) = bodies(before, after)
        self.assertNotIn("<旧い名前>", body)
        self.assertIn("&lt;", body)


class HunkTest(unittest.TestCase):
    def test_no_change_gives_no_hunks(self):
        text = "# 題\n\n本文です。\n"
        self.assertEqual(prose_diff.hunks(text, text), [])

    def test_whitespace_only_change_gives_no_hunks(self):
        # 末尾の改行や空行の増減だけを「変更 1 件」と数えると、件数が本文の変更と合わなくなる
        self.assertEqual(prose_diff.hunks("# 題\n\n本文です。", "# 題\n\n\n本文です。\n\n"), [])

    def test_added_paragraph(self):
        before = "# 題\n\n本文です。\n"
        after = "# 題\n\n本文です。\n\n足した段落です。\n"
        (hunk,) = prose_diff.hunks(before, after)
        self.assertEqual(hunk.kind, "追加")
        self.assertIn("<ins>足した段落です。</ins>", hunk.body)
        self.assertNotIn("<del>", hunk.body)

    def test_removed_paragraph(self):
        before = "# 題\n\n本文です。\n\n消す段落です。\n"
        after = "# 題\n\n本文です。\n"
        (hunk,) = prose_diff.hunks(before, after)
        self.assertEqual(hunk.kind, "削除")
        self.assertIn("<del>消す段落です。</del>", hunk.body)
        self.assertNotIn("<ins>", hunk.body)

    def test_each_hunk_is_labeled_with_nearest_heading(self):
        before = "# 題\n\n## 準備\n\n- 道具をそろえる\n\n## 手順\n\n- 火を付ける\n"
        after = "# 題\n\n## 準備\n\n- 道具を机にそろえる\n\n## 手順\n\n- 火を弱火で付ける\n"
        self.assertEqual([h.heading for h in prose_diff.hunks(before, after)], ["準備", "手順"])

    def test_hash_inside_code_fence_is_not_a_heading(self):
        before = "## 手順\n\n```bash\n# 確かめる\nls\n```\n\n終わりです。\n"
        after = "## 手順\n\n```bash\n# 確かめる\nls\n```\n\n終わりました。\n"
        (hunk,) = prose_diff.hunks(before, after)
        self.assertEqual(hunk.heading, "手順")

    def test_changes_separated_only_by_blank_lines_are_one_hunk(self):
        before = "## 節\n\n一つ目の段落です。\n\n二つ目の段落です。\n"
        after = "## 節\n\n一つ目の段落を直しました。\n\n二つ目の段落も直しました。\n"
        self.assertEqual(len(prose_diff.hunks(before, after)), 1)


class CoverageTest(unittest.TestCase):
    def test_body_without_removed_text_equals_changed_lines_of_after(self):
        # 差分から消す文を除くと修正後の本文に戻る。戻らなければ、変更の取りこぼしか書き換えがある。
        # 消した行は空行として残るので、空行は比べない
        before = "# 題\n\n## 準備\n\n- 水を <1 杯> くむ\n- 道具をそろえる。布で拭く。\n- 皿を出す\n\n## 手順\n\n火を付ける。\n"
        after = "# 題\n\n## 準備\n\n- 道具を机にそろえる。布で拭く。乾かす。\n- 皿を 2 枚出す\n\n## 手順\n\n弱火で 10 分煮る。\n\n終わったら火を消す。\n"
        xs, ys = before.splitlines(), after.splitlines()
        ranges = prose_diff.changed_ranges(xs, ys)
        self.assertEqual(len(ranges), len(prose_diff.hunks(before, after)))
        for hunk, (_, _, j1, j2) in zip(prose_diff.hunks(before, after), ranges):
            kept = re.sub(r"<del>.*?</del>", "", hunk.body, flags=re.S)
            kept = html.unescape(re.sub(r"</?ins>", "", kept))
            self.assertEqual(
                [line for line in kept.split("\n") if line.strip()],
                [line for line in ys[j1:j2] if line.strip()],
            )


class CommandLineTest(unittest.TestCase):
    def run_cli(self, before, after, *args):
        with tempfile.TemporaryDirectory() as d:
            b, a = os.path.join(d, "before.md"), os.path.join(d, "after.md")
            with open(b, "w", encoding="utf-8") as f:
                f.write(before)
            with open(a, "w", encoding="utf-8") as f:
                f.write(after)
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prose_diff.py")
            return subprocess.run(
                [sys.executable, script, b, a, *args], capture_output=True, text=True, check=True
            )

    def test_prints_fragment_and_count(self):
        r = self.run_cli("## 節\n\n古い文です。\n", "## 節\n\n新しい文に差し替えました。\n")
        self.assertIn('<div class="chg">', r.stdout)
        self.assertIn("変更箇所 1 件", r.stderr)

    def test_only_selects_hunks_by_number(self):
        before = "## 準備\n\n- 道具をそろえる\n\n## 手順\n\n- 火を付ける\n"
        after = "## 準備\n\n- 道具を机にそろえる\n\n## 手順\n\n- 火を弱火で付ける\n"
        r = self.run_cli(before, after, "--only", "2")
        self.assertEqual(r.stdout.count('<div class="chg">'), 1)
        self.assertIn("手順", r.stdout)

    def test_list_prints_one_line_per_hunk(self):
        before = "## 準備\n\n- 道具をそろえる\n\n## 手順\n\n- 火を付ける\n"
        after = "## 準備\n\n- 道具を机にそろえる\n\n## 手順\n\n- 火を弱火で付ける\n"
        r = self.run_cli(before, after, "--list")
        self.assertEqual(len(r.stdout.strip().splitlines()), 2)
        self.assertNotIn("<div", r.stdout)


if __name__ == "__main__":
    unittest.main()
