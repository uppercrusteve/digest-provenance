import datetime
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import provlint

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(os.path.dirname(HERE), "fixtures")
TODAY = datetime.date(2026, 11, 29)


def read(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return fh.read()


def codes(findings):
    return [f.code for f in findings]


class Base(unittest.TestCase):
    def setUp(self):
        self.raw = provlint.load_raw_index(os.path.join(FIX, "raw.json"))

    def run_lint(self, name, **kw):
        kw.setdefault("today", TODAY)
        return provlint.lint(read(name), self.raw, **kw)


class TestClean(Base):
    def test_good_digest_has_no_errors(self):
        f = self.run_lint("good.md")
        self.assertEqual([x for x in f if x.severity == "error"], [], f)

    def test_relative_date_within_window(self):
        f = self.run_lint("good.md", window=0)
        self.assertNotIn("PROV003", codes(f))


class TestCitations(Base):
    def test_missing_citation(self):
        f = self.run_lint("mixed.md")
        hit = [x for x in f if "没有可解析的 owner/repo" in x.message]
        self.assertEqual(len(hit), 2, codes(f))
        self.assertTrue(any("没有任何仓库" in x.snippet for x in hit))
        self.assertTrue(any("编的" in x.snippet for x in hit))

    def test_unknown_repo_counts_as_missing(self):
        f = self.run_lint("mixed.md")
        hit = [x for x in f if "编的" in x.snippet or "mvanhorn/not-a-real-repo" in x.snippet]
        self.assertEqual([x.code for x in hit], ["PROV001"])

    def test_fenced_block_ignored(self):
        f = self.run_lint("mixed.md")
        self.assertNotIn("nobody/inside-fence", [x.snippet for x in f])

    def test_url_form_accepted(self):
        f = self.run_lint("mixed.md")
        url_line = [x for x in f if "网址形式" in x.snippet]
        self.assertEqual(url_line, [])

    def test_path_noise_not_a_citation(self):
        text = "## 可借鉴模式\n\n- 按 bin/lib/evals/docs 四层切，抓于 2026-11-29\n"
        f = provlint.lint(text, None, TODAY, sections=("可借鉴模式",))
        self.assertEqual(codes(f), ["PROV001"])

    def test_bare_owner_repo_without_raw(self):
        text = "## 可借鉴模式\n\n- 参考 wshobson/agents，抓于 2026-11-29\n"
        f = provlint.lint(text, None, TODAY, sections=("可借鉴模式",))
        self.assertEqual([x for x in f if x.code == "PROV001"], [])


class TestDates(Base):
    def test_missing_date(self):
        f = self.run_lint("mixed.md")
        hit = [x for x in f if "没有抓取日期" in x.message]
        self.assertEqual(len(hit), 1, codes(f))

    def test_stale_date(self):
        f = self.run_lint("mixed.md")
        stale = [x for x in f if "2026-11-01" in x.message]
        self.assertEqual([x.code for x in stale], ["PROV003"])

    def test_future_date_flagged(self):
        text = "## 可借鉴模式\n\n- 参考 wshobson/agents，抓于 2026-12-05\n"
        f = provlint.lint(text, self.raw, TODAY, sections=("可借鉴模式",))
        self.assertEqual(codes(f), ["PROV003"])

    def test_window_boundary_inclusive(self):
        text = "## 可借鉴模式\n\n- 参考 wshobson/agents，抓于 2026-11-22\n"
        f = provlint.lint(text, self.raw, TODAY, window=7, sections=("可借鉴模式",))
        self.assertNotIn("PROV003", codes(f))

    def test_capture_mismatch_is_warn(self):
        f = self.run_lint("mixed.md")
        hit = [x for x in f if x.code == "PROV004"]
        self.assertEqual(len(hit), 1, codes(f))
        self.assertEqual(hit[0].severity, "warn")

    def test_wrong_day_date_warns(self):
        text = "## 可借鉴模式\n\n- 参考 wshobson/agents，抓于 2026-11-25\n"
        f = provlint.lint(text, self.raw, TODAY, sections=("可借鉴模式",))
        self.assertEqual(codes(f), ["PROV004"])


class TestSections(Base):
    def test_missing_section_reported(self):
        f = self.run_lint("missing_section.md")
        zeros = [x for x in f if x.line == 0]
        self.assertEqual({x.message for x in zeros}, {"缺少小节「反模式与坑」", "缺少小节「转化机会」"})

    def test_custom_sections(self):
        text = "## 别的小节\n\n- 没有出处\n"
        f = provlint.lint(text, None, TODAY, sections=("别的小节",))
        self.assertEqual(codes(f), ["PROV001", "PROV002"])


class TestCli(Base):
    def cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = provlint.main(argv)
        return rc, buf.getvalue()

    def test_clean_exits_zero(self):
        rc, out = self.cli([os.path.join(FIX, "good.md"), "--raw", os.path.join(FIX, "raw.json"),
                            "--today", "2026-11-29"])
        self.assertEqual(rc, 0, out)

    def test_violations_exit_one(self):
        rc, out = self.cli([os.path.join(FIX, "mixed.md"), "--raw", os.path.join(FIX, "raw.json"),
                            "--today", "2026-11-29"])
        self.assertEqual(rc, 1)
        self.assertIn("PROV001", out)

    def test_missing_file_exit_two(self):
        rc, _ = self.cli([os.path.join(FIX, "nope.md")])
        self.assertEqual(rc, 2)

    def test_bad_today_exit_two(self):
        rc, _ = self.cli([os.path.join(FIX, "good.md"), "--today", "29-11-2026"])
        self.assertEqual(rc, 2)

    def test_json_output_parses(self):
        rc, out = self.cli([os.path.join(FIX, "mixed.md"), "--raw", os.path.join(FIX, "raw.json"),
                            "--today", "2026-11-29", "--json"])
        self.assertEqual(rc, 1)
        data = json.loads(out)
        self.assertTrue(any(d["code"] == "PROV001" for d in data))
        self.assertTrue(all(d["severity"] in ("error", "warn") for d in data))

    def test_summary_counts(self):
        _, out = self.cli([os.path.join(FIX, "mixed.md"), "--raw", os.path.join(FIX, "raw.json"),
                           "--today", "2026-11-29"])
        self.assertIn("error", out)
        self.assertIn("warn", out)


if __name__ == "__main__":
    unittest.main()
