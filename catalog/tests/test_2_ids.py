"""ID 검사 — 매핑의 형식 · 중복, catalog 테스트 주석과의 어긋남."""

from django.test import SimpleTestCase

from catalog.tests import ids

HEAD = "| 기능 ID | 기능 | 코드 | 테스트 | 번호 |\n|---|---|---|---|---|\n"
LABEL = "catalog.tests.test_x.T.test_a"
ROW = f"| F-CATALOG-001 | 가 | a.py | T-CATALOG-001-FUNC-001 → `{LABEL}` | R1 |\n"
EMPTY_ROW = "| F-PRICING-001 | 나 | b.py |  | P1 |\n"


def source(comment):
    return {"catalog.tests.test_x": f"class T:\n    # 기능: 가 {comment}\n    def test_a(self):\n        pass\n"}


GOOD = source("· F-CATALOG-001 · T-CATALOG-001-FUNC-001")


class CatalogIdTest(SimpleTestCase):
    def test_map_format_and_duplicates(self):
        self.assertEqual(ids.format_problems(ids.read_map()), [])

    def test_comments_match_map(self):
        self.assertEqual(ids.match_problems(ids.read_map(), ids.test_sources("catalog"), "catalog"), [])

    # 검사기가 틀린 표본을 정말 잡는지 확인한다
    def test_checker_catches_bad_format_and_duplicates(self):
        self.assertEqual(ids.format_problems(HEAD + ROW + EMPTY_ROW), [])
        second = f"<br>T-CATALOG-001-FUNC-002 → `{LABEL}_b` | R1 |"
        self.assertEqual(ids.format_problems(HEAD + ROW.replace(" | R1 |", second)), [], "한 칸에 테스트 둘")
        for bad in (ROW + ROW, ROW.replace("F-CATALOG-001", "F-CATALOG-1"), ROW.replace("-FUNC-", "-ETC-"),
                    ROW.replace("T-CATALOG-001", "T-CATALOG-002"), ROW.replace(" → ", " ")):
            with self.subTest(row=bad):
                self.assertTrue(ids.format_problems(HEAD + bad))

    def test_checker_catches_mismatch(self):
        self.assertEqual(ids.match_problems(HEAD + ROW, GOOD, "catalog"), [])
        for sources in ({}, source(""), source("· F-CATALOG-001 · T-CATALOG-001-FUNC-002")):
            with self.subTest(sources=sources):
                self.assertTrue(ids.match_problems(HEAD + ROW, sources, "catalog"))
        self.assertTrue(ids.match_problems(HEAD + EMPTY_ROW, GOOD, "catalog"), "매핑에 없는 테스트")

    def test_checker_skips_rows_without_tests(self):
        planned = source("· F-PRICING-001 · T-PRICING-001-FUNC-001")
        self.assertEqual(ids.match_problems(HEAD + EMPTY_ROW, planned, "catalog"), [])
