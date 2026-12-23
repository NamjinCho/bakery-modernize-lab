"""상품 카탈로그: 종류 · 재료 · 매장 · 상품 · 재고 · 리뷰."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import models
from django.db.models import Count, OuterRef, Subquery, Sum


class Category(models.Model):
    """상품 종류(케이크, 식빵 ...). display_order 순서로 목록에 나온다."""

    name = models.CharField(max_length=50)
    slug = models.SlugField(unique=True)
    display_order = models.PositiveIntegerField()

    class Meta:
        ordering = ["display_order"]

    def __str__(self):
        return self.name


class Ingredient(models.Model):
    name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.name


class Store(models.Model):
    """매장. is_open=False는 휴업 중인 매장(재고가 있어도 팔 수 없다)."""

    name = models.CharField(max_length=50, unique=True)
    is_open = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    price = models.PositiveIntegerField(help_text="정가(원)")
    is_active = models.BooleanField(default=True, help_text="False면 판매 중지")
    ingredients = models.ManyToManyField(Ingredient, related_name="products", blank=True)

    def __str__(self):
        return self.name

    @staticmethod
    def with_list_values(queryset):
        """목록 화면용: 종류 · 재료를 한꺼번에 읽고, 재고 합계와 리뷰 합/수를 상품마다 붙인다(상품 수와 무관한 쿼리 수).

        재고와 리뷰를 한 JOIN으로 합치면 행이 서로 곱해져 값이 부풀려지므로 각각 따로 Subquery로 계산한다.
        아래 속성(stock_total · rating_summary)은 이 값이 붙어 있으면 그것을 쓰고, 없으면(상세 화면) 직접 조회한다.
        """
        open_stocks = (
            Stock.objects.filter(product=OuterRef("pk"), store__is_open=True)
            .values("product")
            .annotate(total=Sum("quantity"))
            .values("total")
        )
        visible_reviews = Review.objects.filter(product=OuterRef("pk"), is_hidden=False).values("product")
        return (
            queryset.select_related("category")
            .prefetch_related("ingredients")
            .annotate(
                open_stock_total=Subquery(open_stocks),
                visible_rating_total=Subquery(visible_reviews.annotate(total=Sum("rating")).values("total")),
                visible_rating_count=Subquery(visible_reviews.annotate(count=Count("id")).values("count")),
            )
        )

    @property
    def ingredient_names(self):
        """재료 이름을 가나다순으로 최대 3개, 나머지는 '외 N개'로 줄인다. (요구사항 R3)"""
        names = sorted(i.name for i in self.ingredients.all())
        if len(names) <= 3:
            return ", ".join(names)
        return f"{', '.join(names[:3])} 외 {len(names) - 3}개"

    @property
    def stock_total(self):
        """영업 중인 매장의 재고만 더한다. 휴업 매장 재고는 팔 수 없으므로 빼야 한다. (요구사항 R4)"""
        if hasattr(self, "open_stock_total"):
            return self.open_stock_total or 0
        total = self.stocks.filter(store__is_open=True).aggregate(total=Sum("quantity"))["total"]
        return total or 0

    @property
    def rating_summary(self):
        """숨김 리뷰를 뺀 평균 별점을 소수 첫째 자리까지(둘째 자리에서 반올림) 보여 준다. (요구사항 R5)"""
        if hasattr(self, "visible_rating_count"):
            total, count = self.visible_rating_total, self.visible_rating_count
        else:
            agg = self.reviews.filter(is_hidden=False).aggregate(total=Sum("rating"), count=Count("id"))
            total, count = agg["total"], agg["count"]
        if not count:
            return "리뷰 없음"
        average = (Decimal(total) / Decimal(count)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return f"{average} ({count})"


class Stock(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="stocks")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="stocks")
    quantity = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["store", "product"], name="unique_stock_per_store")]


class Review(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(help_text="1~5")
    body = models.CharField(max_length=200, blank=True)
    is_hidden = models.BooleanField(default=False, help_text="True면 운영자가 숨긴 리뷰(평균에서 뺀다)")


class Order(models.Model):
    """주문. 회원 등급과 주문 금액(원)을 저장한다."""

    tier = models.CharField(max_length=10, help_text="주문할 때의 회원 등급(basic/gold)")
    total = models.PositiveIntegerField(help_text="주문 금액(원)")
    created_at = models.DateTimeField(auto_now_add=True)


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="order_lines")
    quantity = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField(help_text="주문할 때 적용한 단가(원)")
    line_total = models.PositiveIntegerField()
