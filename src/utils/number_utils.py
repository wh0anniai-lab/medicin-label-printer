"""총수량 계산과 숫자 표시 포맷.

부동소수점 오차를 피하기 위해 Decimal 로 계산한다.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional


def parse_decimal(value: object) -> Optional[Decimal]:
    """문자열/숫자를 Decimal 로. 실패하면 None."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def parse_positive_int(value: object) -> Optional[int]:
    """양의 정수만 허용. 아니면 None."""
    text = str(value).strip() if value is not None else ""
    if not text.isdigit():
        return None
    number = int(text)
    return number if number > 0 else None


def daily_dose_count_from_usage_code(usage_code: object) -> Optional[int]:
    """용법코드의 첫 문자로 1일 복용 횟수를 결정한다 (v0.2 §15~16).

    앞뒤 공백을 제거한 뒤 **첫 번째 문자 1개**만 검사한다.
    문자열 전체를 숫자로 변환하지 않는다.

    >>> daily_dose_count_from_usage_code("3TA")
    3
    >>> daily_dose_count_from_usage_code(" 2PC ")
    2
    >>> daily_dose_count_from_usage_code("PRN") is None
    True

    첫 문자가 숫자가 아니거나 0 이면 자동 결정할 수 없으므로 None 을 돌려준다.
    (호출한 쪽에서 사용자에게 직접 입력을 받아야 한다.)
    """
    if usage_code is None:
        return None
    text = str(usage_code).strip()
    if not text:
        return None
    first = text[0]
    if not (first.isascii() and first.isdigit()):
        return None
    value = int(first)
    return value if value > 0 else None


def calc_total_quantity(days: object, dose_per_time: object, daily_dose_count: object):
    """총수량 = 총 복용 일수 x 1일 복용 횟수 x 1회 복용량 (v0.2 §20).

    1일 복용 횟수는 선택된 용법의 용법코드에서 결정되며 고정값이 아니다.
    계산이 불가능하면 None 을 돌려준다 (예외를 던지지 않는다).
    """
    d = parse_decimal(days)
    q = parse_decimal(dose_per_time)
    n = parse_decimal(daily_dose_count)
    if d is None or q is None or n is None:
        return None
    if d <= 0 or q <= 0 or n <= 0:
        return None
    return d * n * q


def format_number(value: object) -> str:
    """정수는 소수점 없이, 소수는 불필요한 0 을 제거해서 표시한다.

    210.0 -> '210',  22.50 -> '22.5',  4.5 -> '4.5'
    """
    number = parse_decimal(value)
    if number is None:
        return ""
    normalized = number.normalize()
    # normalize() 는 큰 정수를 1E+3 형태로 만들 수 있어 지수표기를 되돌린다.
    sign, digits, exponent = normalized.as_tuple()
    if isinstance(exponent, int) and exponent > 0:
        normalized = normalized.quantize(Decimal(1))
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"
