# 문제 2 회원가 — 원인 분석

## 결론

장바구니만 끝자리를 반올림한다(3,915 → 3,920). 상세 · 목록 · 주문은 버린다(3,915 → 3,910). 계산이 네 곳에 흩어져 있고, 그중 장바구니 · 주문 · 배너는 설정을 따르지 않는다.

## 코드 따라가기

| 화면 | URL → 뷰 → 템플릿 | 계산 · 조회 (파일:줄) | 4,350원 골드 |
|---|---|---|---|
| 목록 | `catalog/urls.py:9` → `views.product_list` → `product_list.html` | `product_list.html:22` → `templatetags/member.py:16-18` 설정 읽기, 정수 계산, 버림 | 3,910원 |
| 상세 | `catalog/urls.py:10` → `shop_views.product_detail` → `product_detail.html` | `shop_views.py:17-19` 설정 읽기, 정수 계산, 버림 | 3,910원 |
| 담기 | `catalog/urls.py:13` → `shop_views.cart_add` | `shop_views.py:47-49` 세션에 수량만 저장(금액 저장 없음) | - |
| 장바구니 | `catalog/urls.py:12` → `shop_views.cart_view` → `cart.html` | `shop_views.py:70` 0.9 직접, 10원 단위 반올림. `:73` 줄 금액, `:74` 합계 | 3,920원 / 7,840원 |
| 주문 | `catalog/urls.py:15` → `shop_views.order_create` | `shop_views.py:92` 0.9 직접, 버림. `:95-99` 저장 | 3,910원 / 7,820원 |
| 주문 완료 | `catalog/urls.py:16` → `shop_views.order_complete` → `order_complete.html` | 저장된 값을 보여 주기만 함(`shop_views.py:105-106`) | 3,910원 / 7,820원 |
| 배너 | `base.html:57` → `header_extra.html` | `header_extra.html:11` 「10%」 직접 | 골드 회원 10% 할인 |

금액 표시는 모두 `templatetags/bakery_format.py:won`이며 쉼표와 「원」만 붙인다.

## 두 금액이 나오는 계산

장바구니(`shop_views.py:70`)

1. 4,350 × 0.9 = 3915.0 (실수)
2. `Decimal(3915.0)` = 3915
3. `quantize(Decimal("1E1"), ROUND_HALF_UP)`: 391.5 → 392 → 3,920
4. 2개: 3,920 × 2 = 7,840

상세(`shop_views.py:17-19`)

1. 할인율 10 (`settings.py:69`)
2. 4,350 × (100 − 10) = 391,500
3. // 100 = 3,915
4. 3,915 − (3,915 % 10) = 3,910

## 후보 거르기

| 후보 | 코드대로 계산한 값 | 3,920원 설명 | 판정 |
|---|---|---|---|
| 장바구니의 10원 단위 반올림(`shop_views.py:70`) | 3,920 / 7,840 | 설명함 | 원인 |
| 주문의 0.9 계산(`shop_views.py:92`) | 3,910 / 7,820 | 못 함 | 금액 원인 아님(설정을 안 따르는 문제는 있음) |
| 상세 계산(`shop_views.py:17-19`) | 3,910 | 못 함 | 규칙대로 |
| 목록 필터(`member.py:16-18`) | 3,910 | 못 함 | 골드는 규칙대로 |
| 설정값이 다름(`settings.py:69`) | gold 10 | 못 함 | 제외 |
| 세션에 옛 금액이 남음(`shop_views.py:47-49`) | 수량만 저장 | 못 함 | 제외 |
| 표시 필터 `won` | 값을 바꾸지 않음 | 못 함 | 제외 |

위 계산은 코드를 손으로 따라간 것이다. 두 금액은 검증 기준 「재현」 표의 측정값과 같다.

## 할인율을 15%로 바꿀 때 지금 고쳐야 하는 곳: 4곳

1. `bakery/settings.py:69`
2. `catalog/shop_views.py:70`
3. `catalog/shop_views.py:92`
4. `templates/partials/header_extra.html:11`

설정 참조는 지금 2곳(`shop_views.py:17`, `member.py:16`), 하드코딩은 3곳(`shop_views.py:70`, `:92`, `header_extra.html:11`)이다.

## 방법 비교

| 항목 | A. `templatetags/member.py`를 한 곳으로 (추천) | B. 새 `catalog/pricing.py` |
|---|---|---|
| 장바구니 단가 / 합계 | 3,910 / 7,820 | 같음 |
| 15%로 바꿀 곳 | 1 | 1 |
| 설정 참조 / 하드코딩 | 1 / 0 | 1 / 0 |
| 화면 구성 · 형식 | 그대로 | 그대로 |
| 제약 1~4 | 지킴 | 지킴 |
| 바꾸는 파일 | 4 | 5 (새 파일 포함) |
| 단점 | 뷰와 컨텍스트 프로세서가 템플릿 태그 모듈을 import | 파일이 하나 늘어남 |

각 화면의 0.9와 「10%」만 설정값으로 바꾸는 방식은 버림 규칙이 뷰에 남아 제약 2를 어기므로 뺐다.

## 고칠 때 주의

- 지금 `member_price`는 일반 등급에도 10원 미만 버림을 한다. 장바구니 · 주문에 그대로 쓰면 끝자리가 있는 정가(예: 4,355원)가 4,350원이 되어 P1을 어긴다. 일반 등급은 정가를 그대로 돌려줘야 한다.
- `product_detail`의 지역 변수 `member_price`(`shop_views.py:19`)와 import한 함수 이름이 겹치면 `UnboundLocalError`가 난다.
- 컨텍스트 프로세서는 모든 화면에서 실행되므로, 수정 뒤 `member.py`도 공용 파일이 된다.
- 이미 저장된 주문 금액은 바뀌지 않는다(주문 완료 화면은 저장값을 보여 준다).

## 범위

- 수정 파일: `catalog/templatetags/member.py`, `catalog/shop_views.py`, `catalog/context_processors.py`, `templates/partials/header_extra.html`
- 건드리지 않을 파일: `bakery/settings.py`, `catalog/views.py`, `catalog/models.py`, `templates/catalog/`, `catalog/templatetags/bakery_format.py`, `reservations/`, `templates/reservations/`, `templates/base.html`, `templates/partials/nav_extra.html`, seed, `bakery/diagnostics.py`, `docs/`, `harness/`의 `.py`, 제공 테스트 도구
- 함께 영향받는 화면: 머리글을 쓰는 모든 화면(홈 · 목록 · 상세 · 장바구니 · 주문 완료 · 픽업 예약 · 예약 완료)

## 영향을 받는 기능

| 기능 | 번호 | 체크리스트(`keep-2.md`) |
|---|---|---|
| 일반 등급은 모든 화면에서 정가 | P1 | 있음 |
| 골드 회원가(목록 · 상세 · 장바구니 · 주문) | P2 | 없음 |
| 줄 금액과 합계, 주문 저장 금액 | P3 | 없음 |
| 헤더 배너 할인율(일반 등급에는 배너 없음) | P4 | 없음 |
| 머리글의 회원 등급 선택 | 새 기능 | 없음 |
| 머리글의 장바구니 개수 | 새 기능 | 없음 |
| 장바구니 제목의 회원 등급 | 새 기능 | 없음 |
| 모든 화면이 열림 | 새 기능(매핑의 F-COMMON-001) | 없음 |
