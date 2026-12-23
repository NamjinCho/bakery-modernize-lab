"""문제 3 픽업 예약 — 회귀 테스트(고치기 전후 모두 통과). 기대값은 docs/rules-3.md 규칙으로 계산한 값이다.

지금 = 2026-12-01(화) 14:00 서울. 본점 08:00~20:00, 월요일 휴무, 호두 깜빠뉴 하루 한도 12개.
픽업 날짜는 화~토요일만 쓴다(월 · 일요일의 휴무 판단은 재현 테스트가 맡는다).
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"
DONE = "예약 완료"
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


def outcome(shown, saved):
    """(화면 문구, 저장된 예약 · 알림 수)"""
    return shown, {"reservations": saved, "notifications": saved}


class PickupFeatureTest(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        bread = make_category("식빵·하드빵", "bread")
        product = make_product("호두 깜빠뉴", bread, price=4350, slug=SLUG)
        DailyCapacity.objects.create(store=self.store, product=product, daily_limit=12)

    def book(self, date, time, quantity):
        """지금을 고정하고 예약을 보낸다. 접수 문구는 확인 번호를 떼고 「예약 완료」로 돌려준다."""
        with frozen_now(NOW):
            result = reserve(self.client, self.store, SLUG, quantity, date, time)
        return DONE if result["ok"] else result["message"], saved_counts()

    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    def test_ok_accepts_and_saves(self):
        rows = [("2026-12-02", "11:00", 2, DONE, 1)]  # Given
        for date, time, quantity, expected, saved in rows:
            with self.subTest(date=date, time=time, quantity=quantity):
                Reservation.objects.all().delete()
                seen = self.book(date, time, quantity)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then

    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    def test_rp2_business_hours(self):
        rows = [  # Given
            ("2026-12-02", "19:30", 2, DONE, 1),
            ("2026-12-02", "19:31", 2, MSG_HOURS, 0),
            ("2026-12-02", "08:00", 2, DONE, 1),
            ("2026-12-02", "07:59", 2, MSG_HOURS, 0),
        ]
        for date, time, quantity, expected, saved in rows:
            with self.subTest(time=time):
                Reservation.objects.all().delete()
                seen = self.book(date, time, quantity)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then

    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    def test_rp3_lead_time(self):
        rows = [  # Given
            ("2026-12-01", "16:00", 2, DONE, 1),
            ("2026-12-01", "15:59", 2, MSG_LEAD, 0),
        ]
        for date, time, quantity, expected, saved in rows:
            with self.subTest(time=time):
                Reservation.objects.all().delete()
                seen = self.book(date, time, quantity)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then

    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    def test_rp4_max_days(self):
        rows = [  # Given
            ("2026-12-08", "11:00", 2, DONE, 1),  # 7일째
            ("2026-12-09", "11:00", 2, MSG_DAYS, 0),  # 8일째
        ]
        for date, time, quantity, expected, saved in rows:
            with self.subTest(date=date):
                Reservation.objects.all().delete()
                seen = self.book(date, time, quantity)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then

    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    def test_rp5_quantity(self):
        rows = [  # Given
            ("2026-12-02", "11:00", 1, DONE, 1),
            ("2026-12-02", "11:00", 10, DONE, 1),
            ("2026-12-02", "11:00", 0, MSG_QUANTITY, 0),
            ("2026-12-02", "11:00", 11, MSG_QUANTITY, 0),
        ]
        for date, time, quantity, expected, saved in rows:
            with self.subTest(quantity=quantity):
                Reservation.objects.all().delete()
                seen = self.book(date, time, quantity)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then

    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    def test_rp6_daily_limit_same_time(self):
        for quantity, expected, saved in [(2, DONE, 2), (3, MSG_OVER, 1)]:  # Given
            with self.subTest(quantity=quantity):
                Reservation.objects.all().delete()
                self.assertEqual(self.book("2026-12-02", "11:00", 10), outcome(DONE, 1))
                seen = self.book("2026-12-02", "11:00", quantity)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then

    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    def test_prio_first_message_only(self):
        rows = [("2026-12-09", "07:59", 11, MSG_QUANTITY, 0)]  # Given: 수량 · 8일째 · 영업시간을 함께 어김
        for date, time, quantity, expected, saved in rows:
            with self.subTest(date=date, time=time, quantity=quantity):
                Reservation.objects.all().delete()
                seen = self.book(date, time, quantity)  # When
                self.assertEqual(seen, outcome(expected, saved))  # Then
