"""문제 2 회원가 — 재현 테스트(고치기 전 실패가 정상, 고친 뒤 통과)."""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import follow_report, source_report


class MemberPriceProblemTest(TestCase):
    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    def test_c1_cart_price_matches_detail(self):
        make_product("호두 깜빠뉴", make_category("식빵", "bread"), price=4350, slug="walnut-campagne")  # Given
        seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")  # When
        self.assertEqual(  # Then
            (seen["cart_unit"], seen["cart_total"]), (seen["detail"], seen["order_total"]),
            f"장바구니 단가 {seen['cart_unit']} / 상세 {seen['detail']}, 합계 {seen['cart_total']} / 주문 {seen['order_total']}",
        )

    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    def test_g1_screens_follow_setting(self):
        make_product("호두 깜빠뉴", make_category("식빵", "bread"), price=4350, slug="walnut-campagne")  # Given
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")  # When
        report = follow_report(seen)  # Then
        behind = {name: value for name, (ok, value) in report.items() if not ok}
        self.assertEqual(behind, {}, f"15%를 따르지 않는 화면: {behind}")

    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    def test_g2_single_setting_source(self):
        expected = (1, 0)  # Given
        found = source_report()  # When
        counts = (len(found["setting_reads"]), len(found["literals"]))  # Then
        self.assertEqual(counts, expected, f"설정 참조 {counts[0]}곳, 하드코딩 {counts[1]}곳")
