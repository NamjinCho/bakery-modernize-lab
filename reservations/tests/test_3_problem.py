"""문제 3 픽업 예약 — 재현 테스트(고치기 전에는 실패가 정상). 기대값은 docs/rules-3.md 규칙으로 계산한 값이다.

지금 = 2026-12-01(화) 14:00 서울. 본점 08:00~20:00, 월요일 휴무, 호두 깜빠뉴 하루 한도 12개.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"
DONE = "예약 완료"
MSG_CLOSED = "선택한 날(월요일)은 본점 휴무일입니다."
MSG_CLOSED_GANGNAM = "선택한 날(일요일)은 강남점 휴무일입니다."
MSG_CLOSED_PANGYO = "선택한 날(화요일)은 판교점 휴무일입니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


def outcome(shown, saved):
    """(화면 문구, 저장된 예약 · 알림 수)"""
    return shown, {"reservations": saved, "notifications": saved}


class PickupProblemTest(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        bread = make_category("식빵·하드빵", "bread")
        product = make_product("호두 깜빠뉴", bread, price=4350, slug=SLUG)
        DailyCapacity.objects.create(store=self.store, product=product, daily_limit=12)

    def book(self, store, date, time, quantity):
        """지금을 고정하고 예약을 보낸다. 접수 문구는 확인 번호를 떼고 「예약 완료」로 돌려준다."""
        with frozen_now(NOW):
            result = reserve(self.client, store, SLUG, quantity, date, time)
        return DONE if result["ok"] else result["message"], saved_counts()

    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    def test_c1_closed_weekday(self):
        gangnam = make_pickup_store("강남점", opens=9, closes=21, closed_weekday=6)  # Given: 일요일 휴무
        pangyo = make_pickup_store("판교점", opens=10, closes=20, closed_weekday=1)  # 화요일 휴무
        rows = [
            (self.store, "2026-12-07", MSG_CLOSED, 0),  # 월
            (self.store, "2026-12-06", DONE, 1),  # 일
            (gangnam, "2026-12-06", MSG_CLOSED_GANGNAM, 0),  # 일
            (gangnam, "2026-12-05", DONE, 1),  # 토
            (pangyo, "2026-12-08", MSG_CLOSED_PANGYO, 0),  # 화
            (pangyo, "2026-12-07", DONE, 1),  # 월
        ]
        for store, date, expected, saved in rows:
            with self.subTest(store=store.name, date=date):
                Reservation.objects.all().delete()
                seen = self.book(store, date, "11:00", 2)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then

    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    def test_c2_daily_limit_whole_day(self):
        rows = [  # Given: (먼저 있던 10개의 날짜 · 시각, 12-02 12:00의 수량, 결과, 끝난 뒤 저장 수)
            ("2026-12-02", "11:00", 3, MSG_OVER, 1),
            ("2026-12-02", "11:00", 2, DONE, 2),
            ("2026-12-02", "08:00", 3, MSG_OVER, 1),  # UTC로는 12-01
            ("2026-12-02", "08:00", 2, DONE, 2),
            ("2026-12-03", "11:00", 10, DONE, 2),  # 다른 날의 예약은 세지 않는다
        ]
        for prior_date, prior_time, quantity, expected, saved in rows:
            with self.subTest(prior=f"{prior_date} {prior_time}", quantity=quantity):
                Reservation.objects.all().delete()
                self.assertEqual(self.book(self.store, prior_date, prior_time, 10), outcome(DONE, 1))
                seen = self.book(self.store, "2026-12-02", "12:00", quantity)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then
