# 문제 1 원인 분석 — 상품 목록이 점점 느려진다

근거: `notes/problems.md` 요청 1 · `harness/CONTRACT-1.md` 「재현」 표(`harness/results/1/measure-repro.json`) · `docs/request-1.md` · `docs/rules-1.md`
이 분석에서는 코드를 고치지 않았다.

## 1. 요청 주소에서 코드 따라가기

| 순서 | 위치 | 하는 일 | 쿼리 |
|---|---|---|---|
| 주소 | `catalog/urls.py:9` | `/products/` → `views.product_list` | — |
| 뷰 | `catalog/views.py:29` | 판매 중 상품을 `category__display_order, name` 순으로 고른다(지연 평가) | 목록 1번 |
| 뷰 | `catalog/views.py:33` | `?category=` 가 있으면 종류를 1번 조회 | 종류 선택 시 1번 |
| 뷰 | `catalog/views.py:9-13,37` | 종류 필터(`category_nav`) | 1번 |
| 템플릿 | `templates/catalog/product_list.html:20` | `product.category.name` — `select_related` 없음 | **상품마다 1번** |
| 템플릿 | `templates/catalog/product_list.html:23` → `catalog/models.py:54` | `ingredient_names` 가 `self.ingredients.order_by("name")` 실행 | **상품마다 1번** |
| 템플릿 | `templates/catalog/product_list.html:24` → `catalog/models.py:62` | `stock_total` 이 영업 매장 재고를 aggregate | **상품마다 1번** |
| 템플릿 | `templates/catalog/product_list.html:27`(두 번 호출) → `catalog/models.py:68` | `rating_summary` 가 숨김 제외 리뷰를 aggregate — `if` 비교와 출력에서 **두 번** 불린다 | **상품마다 2번** |

## 2. 원인 후보를 잰 숫자로 거르기

코드대로 세면 쿼리 = 고정 + 5 × 상품 수.

| 목록 | 고정 쿼리 | 상품 수 | 계산 | 잰 값 | 같나 |
|---|---|---|---|---|---|
| 케이크 | 3 (목록 · 종류 선택 · 종류 필터) | 20 | 3 + 20 × 5 = 103 | 103 | 같다 |
| 식빵·하드빵 | 3 | 120 | 3 + 120 × 5 = 603 | 603 | 같다 |
| 전체 | 2 (종류 선택 없음) | 600 | 2 + 600 × 5 = 3,002 | 3,002 | 같다 |

- 디버그 바의 「쿼리 패턴별로 보기」에서 별점 쿼리가 40번(케이크 20개 × 2)인 것도 `product_list.html:27` 의 두 번 호출과 맞는다.
- 다른 후보(인덱스 부족, 정렬 비용, 회원가 필터)는 쿼리 수가 상품 수에 비례하는 현상을 설명하지 못한다 → 원인에서 뺀다.
- **원인: N+1 조회.** 목록 템플릿이 상품마다 종류 · 재료 · 재고 · 별점(2번)을 따로 조회한다.

## 3. 고칠 방법 두 가지 비교

| | A. 목록을 만들 때 한꺼번에 가져오고, 모델 속성이 그 값을 쓴다 | B. 뷰에서 칸 값을 모두 계산해 dict로 넘기고 템플릿이 그것만 쓴다 |
|---|---|---|
| 방법 | 뷰: `select_related("category")` · `prefetch_related("ingredients")` · 재고 합계와 리뷰 합/수를 **Subquery 주석**으로 붙인다. 모델: 속성이 주석/미리 가져온 값이 있으면 그것을 쓰고, 없으면(상세 화면) 지금처럼 조회한다. 템플릿: 별점을 `with`로 한 번만 부른다 | 뷰에서 상품별 재료 · 재고 · 별점 문자열을 만들어 넘기고, 템플릿이 모델 속성 대신 그 값을 쓴다 |
| 쿼리 수 | 상품 수와 무관(목록 1 + 재료 1 + 고정 2~3) | 같다 |
| 화면 값 | R3~R5 계산 규칙이 모델 한 곳에 그대로 남는다 | R3~R5 계산이 뷰에 하나 더 생겨 모델(상세 화면)과 두 군데로 갈라진다 — 규칙이 어긋날 위험 |
| 바꾸는 파일 | 3개(`catalog/views.py` · `catalog/models.py` · `templates/catalog/product_list.html`) | 2~3개(뷰 · 템플릿, 반올림 함수를 공유하려면 모델도) |
| 제약 | 페이지 나누기 · 캐시 없음 → 제약 1 · 2 지킴, R7 그대로 | 같다 |

- 재고와 리뷰를 한 쿼리에서 JOIN해 `Sum`/`Count` 하면 행이 서로 곱해져 값이 부풀려진다(재고 합 × 리뷰 수). 그래서 A는 **각각 Subquery**로 붙인다.
- **추천: A.** 규칙 계산이 한 곳(모델)에 남아 상세 화면과 목록이 같은 코드로 계산되고, 화면 값이 바뀌지 않는다.

## 4. 범위

- 수정 파일: `catalog/views.py` · `catalog/models.py` · `templates/catalog/product_list.html`
- 건드리지 않을 파일: `catalog/shop_views.py`(상세 · 회원가 — 요청 2), `templates/catalog/product_detail.html`, `catalog/templatetags/*`(회원가 필터 — 요청 2), `reservations/*`(요청 3), `catalog/seeding.py`, `bakery/diagnostics.py`, `docs/`, `harness/*.py`, 제공 테스트 도구
- 함께 영향받는 화면: 상품 상세 `/products/<slug>/` — `templates/catalog/product_detail.html:21` 이 같은 `Product.rating_summary` 를 쓴다(상세는 주석이 없으므로 기존 조회 경로를 탄다).

## 5. 영향을 받는 기능

| 바꿀 코드 | 영향을 받는 기능 | 근거 |
|---|---|---|
| `catalog/models.py:Product.ingredient_names` | 상품 목록의 「주요 재료」 칸 (R3) | `product_list.html:23` |
| `catalog/models.py:Product.stock_total` | 상품 목록의 「재고」 칸과 「품절」 표시 (R4) | `product_list.html:24-25` |
| `catalog/models.py:Product.rating_summary` | 상품 목록의 「평균 별점」 칸 (R5) | `product_list.html:27` |
| `catalog/models.py:Product.rating_summary` | 상품 상세의 리뷰 머리에 보이는 별점 (R5) | `product_detail.html:21` |
| `catalog/views.py:product_list` | 목록에 나오는 상품(판매 중지 제외) (R1) | `views.py:29` |
| `catalog/views.py:product_list` | 목록의 정렬 순서 (R2) | `views.py:29` |
| `catalog/views.py:product_list` | 재고 · 리뷰 변경이 다음 요청에 바로 보임 (R7) | `views.py:27-40`(캐시 없이 요청마다 조회) |
| `templates/catalog/product_list.html` | 상품명 링크 → 상세 화면 (R6) | `product_list.html:19` |

- 체크리스트(`notes/keep-1.md`)에는 지금 예시 한 줄(품절)만 있다 → 위 기능 모두, 특히 **상품 상세의 별점**을 체크리스트에 더해야 한다.
