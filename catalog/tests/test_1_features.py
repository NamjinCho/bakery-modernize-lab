"""문제 1 상품 목록 — 회귀 테스트(고치기 전후 모두 통과). 기대값은 docs/rules-1.md 규칙으로 계산한 값이다."""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows

LIST = "/products/"
RATING_HEAD = re.compile(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", re.S)


def detail_rating(client, product):
    found = RATING_HEAD.search(client.get(f"/products/{product.slug}/").content.decode("utf-8"))
    return " ".join(found.group(1).split()) if found else None


class ProductListFeatureTest(TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)
        self.bread = make_category("식빵", "bread", display_order=2)
        self.open1 = make_store("본점")
        self.open2 = make_store("강남점")
        self.closed = make_store("수원점", is_open=False)

    def rows(self, url=LIST):
        return by_name(read_rows(self.client.get(url).content))

    # 기능: 판매 중인 상품만 목록에 보인다 (R1) · F-CATALOG-001 · T-CATALOG-001-FUNC-001
    def test_r1_only_active_products(self):
        for i in range(5):
            make_product(f"판매 상품 {i}", self.cake)
        make_product("판매 중지 상품", self.cake, is_active=False)
        listed = names(read_rows(self.client.get(LIST).content))
        self.assertEqual(len(listed), 5, f"판매 중 5개 + 중지 1개 → 5줄이어야 하는데 {len(listed)}줄")
        self.assertNotIn("판매 중지 상품", listed)

    # 기능: 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다 (R2) · F-CATALOG-002 · T-CATALOG-002-FUNC-001
    def test_r2_category_then_name_order(self):
        make_product("우유 식빵", self.bread)
        make_product("호두 롤", self.cake)
        make_product("녹차 롤", self.cake)
        self.assertEqual(names(read_rows(self.client.get(LIST).content)), ["녹차 롤", "호두 롤", "우유 식빵"])

    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-001
    def test_r3_ingredients_three_exactly(self):
        make_product("재료3", self.cake, ingredients=["버터", "밀가루", "달걀"])
        self.assertEqual(self.rows()["재료3"]["ingredients"], "달걀, 밀가루, 버터")

    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-002
    def test_r3_ingredients_four_and_five(self):
        make_product("재료4", self.cake, ingredients=["호두", "버터", "밀가루", "달걀"])
        make_product("재료5", self.cake, ingredients=["호두", "버터", "밀가루", "설탕", "달걀"])
        rows = self.rows()
        self.assertEqual(rows["재료4"]["ingredients"], "달걀, 밀가루, 버터 외 1개")
        self.assertEqual(rows["재료5"]["ingredients"], "달걀, 밀가루, 버터 외 2개")

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-001
    def test_r4_stock_open_stores_only(self):
        make_product("재고0", self.cake, stocks=[(self.open1, 0)])
        make_product("재고1", self.cake, stocks=[(self.open1, 1)])
        make_product("재고7", self.cake, stocks=[(self.open1, 3), (self.open2, 4), (self.closed, 10)])
        make_product("휴업만", self.cake, stocks=[(self.closed, 5)])
        rows = self.rows()
        self.assertEqual(rows["재고0"]["stock"], "품절")
        self.assertEqual(rows["재고1"]["stock"], "1개")
        self.assertEqual(rows["재고7"]["stock"], "7개", "3 + 4 (휴업 10 제외) = 7개")
        self.assertEqual(rows["휴업만"]["stock"], "품절")

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-002
    def test_r4_stock_not_inflated_by_reviews(self):
        make_product("리뷰많음", self.cake, stocks=[(self.open1, 3), (self.open2, 4)], reviews=[4, 4, 5, 4, (1, True)])
        row = self.rows()["리뷰많음"]
        self.assertEqual(row["stock"], "7개", "리뷰 5행과 곱해지면 안 된다: 3 + 4 = 7개")
        self.assertEqual(row["rating"], "4.3 (4)", "재고 2행과 곱해지면 안 된다: 리뷰 수 4")

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-001
    def test_r5_rating_in_list(self):
        make_product("반올림", self.cake, reviews=[4, 4, 5, 4, (1, True)])
        make_product("그대로", self.cake, reviews=[4, 4, 4, 5, 4, (1, True)])
        make_product("없음", self.cake)
        make_product("숨김만", self.cake, reviews=[(5, True)])
        make_product("하나", self.cake, reviews=[5])
        rows = self.rows()
        self.assertEqual(rows["반올림"]["rating"], "4.3 (4)", "17/4 = 4.25 → 5 이상 올림 4.3")
        self.assertEqual(rows["그대로"]["rating"], "4.2 (5)", "21/5 = 4.2")
        self.assertEqual(rows["없음"]["rating"], "리뷰 없음")
        self.assertEqual(rows["숨김만"]["rating"], "리뷰 없음")
        self.assertEqual(rows["하나"]["rating"], "5.0 (1)")

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-002
    def test_r5_rating_in_detail(self):
        rated = make_product("반올림", self.cake, reviews=[4, 4, 5, 4, (1, True)])
        empty = make_product("없음", self.cake)
        self.assertEqual(detail_rating(self.client, rated), "4.3 (4)")
        self.assertEqual(detail_rating(self.client, empty), "리뷰 없음")
        self.assertEqual(self.rows()["반올림"]["rating"], detail_rating(self.client, rated), "목록과 상세가 같아야 한다")

    # 기능: 상품명을 누르면 그 상품의 상세 화면으로 간다 (R6) · F-CATALOG-006 · T-CATALOG-006-FUNC-001
    def test_r6_name_links_to_detail(self):
        make_product("링크", self.cake, slug="cake-001")
        row = self.rows()["링크"]
        self.assertEqual(row["href"], "/products/cake-001/")
        self.assertEqual(self.client.get(row["href"]).status_code, 200)

    # 기능: 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다 (R7) · F-CATALOG-007 · T-CATALOG-007-FUNC-001
    def test_r7_changes_show_on_next_request(self):
        product = make_product("변경", self.cake, stocks=[(self.open1, 3), (self.open2, 4)], reviews=[4])
        row = self.rows()["변경"]
        self.assertEqual((row["stock"], row["rating"]), ("7개", "4.0 (1)"))
        Stock.objects.filter(product=product, store=self.open1).update(quantity=8)
        Review.objects.create(product=product, rating=2)
        row = self.rows()["변경"]
        self.assertEqual(row["stock"], "12개", "본점 3 → 8: 8 + 4 = 12개")
        self.assertEqual(row["rating"], "3.0 (2)", "(4 + 2) / 2 = 3.0")
