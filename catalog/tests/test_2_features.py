"""문제 2 회원가 — 회귀 테스트(고치기 전후 모두 통과). 기대값은 docs/rules-2.md 규칙으로 계산한 값이다.

골드 4,350원의 장바구니 단가는 이번에 고칠 문제라 여기서 확인하지 않는다(test_2_problem.py의 C1).
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from catalog.tests.pages import read_rows
from catalog.tests.pricing_flow import screen_prices, set_tier


class MemberPriceFeatureTest(TestCase):
    def setUp(self):
        self.category = make_category("식빵", "bread")

    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    def test_p1_basic_tier_sees_list_price(self):
        rows = [  # Given
            ("일반 4,350원", 4350, 2, "basic",
             {"list": "4,350원", "detail": "4,350원", "cart_unit": "4,350원", "order_unit": "4,350원", "banner": ""}),
            ("골드 4,350원", 4350, 2, "gold", {"list": "3,910원", "detail": "3,910원", "order_unit": "3,910원"}),
            ("일반 2,995원 3개", 2995, 3, "basic",
             {"list": "2,995원", "detail": "2,995원", "cart_unit": "2,995원", "cart_line": "8,985원",
              "cart_total": "8,985원", "order_unit": "2,995원", "order_total": "8,985원", "banner": ""}),
        ]
        for label, price, quantity, tier, expected in rows:
            with self.subTest(label):
                slug = make_product(label, self.category, price=price).slug
                seen = screen_prices(self.client, slug, quantity=quantity, tier=tier)  # When
                listing = read_rows(self.client.get("/products/").content)
                self.assertEqual({key: seen[key] for key in expected}, expected)  # Then
                if tier == "basic":
                    self.assertFalse(any("member_price" in row for row in listing), "일반 등급 목록에 회원가 칸이 있다")

    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-001
    def test_p2_gold_member_price(self):
        rows = [  # Given
            (4350, {"list": "3,910원", "detail": "3,910원", "order_unit": "3,910원"}),
            (5000, {"list": "4,500원", "detail": "4,500원", "cart_unit": "4,500원", "order_unit": "4,500원"}),
        ]
        for price, expected in rows:
            with self.subTest(price=price):
                slug = make_product(f"빵 {price}", self.category, price=price).slug
                seen = screen_prices(self.client, slug, tier="gold")  # When
                self.assertEqual({key: seen[key] for key in expected}, expected)  # Then

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    def test_p3_line_and_total(self):
        campagne = make_product("빵 4350", self.category, price=4350).slug  # Given
        plain = make_product("빵 5000", self.category, price=5000).slug
        set_tier(self.client, "gold")
        rows = [
            ("2개 한 줄", {campagne: 2}, {campagne: "7,820원"}, "7,820원"),
            ("두 상품", {campagne: 2, plain: 1}, {campagne: "7,820원", plain: "4,500원"}, "12,320원"),
        ]
        for label, cart, lines, total in rows:
            with self.subTest(label):
                self.client.post("/cart/clear/")
                for slug, quantity in cart.items():
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                cart_page = self.client.get("/cart/")  # When
                order_page = self.client.post("/order/", follow=True)
                # read_rows는 data-product 행을 읽으므로 장바구니 · 주문 표의 data-line 행을 그 이름으로 바꿔 넘긴다
                cart_rows = read_rows(cart_page.content.decode("utf-8").replace("<tr data-line=", "<tr data-product="))  # Then
                order_rows = read_rows(order_page.content.decode("utf-8").replace("<tr data-line=", "<tr data-product="))
                self.assertEqual(len(cart_rows), len(cart))
                cart_total = 0
                for row in cart_rows:
                    unit_price = int(row["unit_price"].replace(",", "").removesuffix("원"))
                    line_total = unit_price * cart[row["slug"]]
                    self.assertEqual(row["line_total"], f"{line_total:,}원", "장바구니 줄 금액")
                    cart_total += line_total
                self.assertContains(cart_page, f'<strong id="cart-total">{cart_total:,}원</strong>', html=True)
                self.assertEqual({row["slug"]: row["line_total"] for row in order_rows}, lines, "주문 줄 금액")
                self.assertContains(order_page, f'<strong id="order-total">{total}</strong>', html=True)

    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    def test_p4_banner_rate(self):
        rows = [(10, "골드 회원 10% 할인")]  # Given
        slug = make_product("빵 4350", self.category, price=4350).slug
        set_tier(self.client, "gold")
        for rate, expected in rows:
            with self.subTest(rate=rate):
                self.client.post(f"/cart/add/{slug}/", {"quantity": 1})
                order_page = self.client.post("/order/", follow=True)  # When
                pages = {"주문 완료": order_page}
                for url in ["/", "/products/", f"/products/{slug}/", "/cart/", "/reservations/new/"]:
                    pages[url] = self.client.get(url)
                for name, page in pages.items():  # Then
                    self.assertContains(page, f'<span class="banner" id="member-banner">{expected}</span>',
                                        count=1, html=True, msg_prefix=name)
