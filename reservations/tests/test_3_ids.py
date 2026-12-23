"""ID 검사 — reservations 테스트 주석과 매핑의 어긋남(형식 · 중복은 catalog.tests.test_2_ids가 매핑 전체를 본다)."""

from django.test import SimpleTestCase

from catalog.tests import ids


class ReservationIdTest(SimpleTestCase):
    def test_comments_match_map(self):
        self.assertEqual(ids.match_problems(ids.read_map(), ids.test_sources("reservations"), "reservations"), [])
