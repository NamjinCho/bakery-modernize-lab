"""ID 검사 공통 로직 — 매핑(notes/FEATURE_MAP.md)과 테스트 바로 위 주석의 ID가 맞는지 본다.

ID 규칙은 CLAUDE.md 「ID 규칙」. 함수는 모두 「문제 한 줄」의 목록을 돌려준다(비면 통과).
"""

import ast
import re
from pathlib import Path

from django.conf import settings

DOMAINS = "CATALOG|PRICING|PICKUP|COMMON"
NUMBER = r"(?!000)\d{3}"
FEATURE_ID = re.compile(rf"F-({DOMAINS})-({NUMBER})")
TEST_ID = re.compile(rf"T-({DOMAINS})-({NUMBER})-(FUNC|REG|INT|PERF)-{NUMBER}")
ANY_ID = re.compile(r"\b[FT]-[A-Z]+-\d+(?:-[A-Z]+-\d+)?")  # 형식이 틀린 ID도 잡으려고 넓게 찾는다
ENTRY = re.compile(r"(\S+)\s*→\s*`([^`]+)`")
APPS = ("catalog", "reservations")


def read_map():
    return (Path(settings.BASE_DIR) / "notes" / "FEATURE_MAP.md").read_text(encoding="utf-8")


def test_sources(app):
    """{테스트 모듈 이름: 글자}. ID 검사 파일(test_*_ids.py)은 대조하지 않는다."""
    folder = Path(settings.BASE_DIR) / app / "tests"
    return {
        f"{app}.tests.{file.stem}": file.read_text(encoding="utf-8")
        for file in sorted(folder.glob("test_*.py"))
        if not file.stem.endswith("_ids")
    }


def parse_map(text):
    """[(기능 ID, [(테스트 ID, 라벨)], 테스트 칸 글자)]"""
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells[0] == "기능 ID" or all(set(cell) <= set("-: ") for cell in cells):
            continue
        cell = cells[3] if len(cells) == 5 else "?"  # 칸 수가 틀린 행은 형식 오류로 걸리게 한다
        entries = [m.groups() for part in cell.split("<br>") if (m := ENTRY.fullmatch(part.strip()))]
        rows.append((cells[0], entries, cell))
    return rows


def parse_tests(sources):
    """{테스트 라벨: 바로 위 주석에 적힌 ID 목록}"""
    found = {}
    for module, text in sources.items():
        lines = text.splitlines()
        for node in ast.parse(text).body:
            if not isinstance(node, ast.ClassDef):
                continue
            for item in node.body:
                if not (isinstance(item, ast.FunctionDef) and item.name.startswith("test_")):
                    continue
                index = min([item.lineno, *(d.lineno for d in item.decorator_list)]) - 2
                comments = []
                while index >= 0 and lines[index].strip().startswith("#"):
                    comments.append(lines[index])
                    index -= 1
                found[f"{module}.{node.name}.{item.name}"] = ANY_ID.findall(" ".join(reversed(comments)))
    return found


def duplicates(values):
    return sorted({value for value in values if values.count(value) > 1})


def format_problems(map_text):
    """매핑 자체의 형식과 중복."""
    rows = parse_map(map_text)
    if not rows:
        return ["매핑에 행이 없다"]
    problems = []
    for feature, entries, cell in rows:
        match = FEATURE_ID.fullmatch(feature)
        if not match:
            problems.append(f"기능 ID 형식: {feature}")
        if cell and len(entries) != len(cell.split("<br>")):
            problems.append(f"{feature}: 테스트 칸을 「ID → `라벨`」로 읽을 수 없다")
        for test, label in entries:
            test_match = TEST_ID.fullmatch(test)
            if not test_match:
                problems.append(f"테스트 ID 형식: {test}")
            elif match and test_match.groups()[:2] != match.groups():
                problems.append(f"{feature} 행의 {test}: DOMAIN · 번호가 기능 ID와 다르다")
            if label.split(".")[0] not in APPS:
                problems.append(f"{test}: 라벨이 앱 이름으로 시작하지 않는다({label})")
    problems += [f"기능 ID 중복: {x}" for x in duplicates([row[0] for row in rows])]
    problems += [f"테스트 ID 중복: {x}" for x in duplicates([t for row in rows for t, _ in row[1]])]
    problems += [f"매핑의 라벨 중복: {x}" for x in duplicates([label for row in rows for _, label in row[1]])]
    return problems


def match_problems(map_text, sources, app):
    """한 앱에서 매핑과 테스트 주석이 어긋나는 곳. 테스트 칸이 빈 기능은 건너뛴다."""
    rows = parse_map(map_text)
    empty = {feature for feature, _, cell in rows if not cell}
    mapped = {
        label: (feature, test)
        for feature, entries, _ in rows
        for test, label in entries
        if label.split(".")[0] == app
    }
    tests = parse_tests(sources)
    problems = [f"매핑에는 있는데 테스트가 없다: {label}" for label in mapped if label not in tests]
    comment_ids = []
    for label, ids in tests.items():
        features = [i for i in ids if i.startswith("F-")]
        test_ids = [i for i in ids if i.startswith("T-")]
        comment_ids += test_ids
        if features and all(f in empty for f in features):
            continue
        if len(features) != 1 or len(test_ids) != 1:
            problems.append(f"주석에 기능 ID와 테스트 ID가 하나씩 있어야 한다: {label}")
        elif not (FEATURE_ID.fullmatch(features[0]) and TEST_ID.fullmatch(test_ids[0])):
            problems.append(f"주석의 ID 형식: {label} ({features[0]} · {test_ids[0]})")
        elif label not in mapped:
            problems.append(f"주석에는 있는데 매핑에 없다: {label} ({test_ids[0]})")
        elif mapped[label] != (features[0], test_ids[0]):
            problems.append(f"ID가 다르다: {label} — 매핑 {' · '.join(mapped[label])} / 주석 {features[0]} · {test_ids[0]}")
    problems += [f"주석의 테스트 ID 중복: {x}" for x in duplicates(comment_ids)]
    return problems
