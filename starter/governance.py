import re

from lib.types import (AccessRequest, Classification, Decision, GatewayConnection,
                       PiiSpan, PiiType, Principal)
from lib.vn_codes import PROVINCE_CODES

# Mẫu email cấp sẵn theo POLICY.
_EMAIL = r"[A-Za-z0-9!#$%&'*+/=?^_\x60{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_\x60{|}~-]+)*@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.[A-Za-z]{2,63}"

# Tiền tố 0 hoặc +84, theo sau 9 chữ số; chữ số đầu phải là số di động hợp lệ.
# Mỗi khoảng giữa hai thành phần có thể có tối đa một dấu cách, chấm hoặc gạch ngang.
_PHONE = r"(?:0|\+84)[ .-]?[35789](?:[ .-]?\d){8}"

# Chuẩn hóa mã tỉnh về chuỗi 3 chữ số để kiểm tra đúng tiền tố CCCD.
_PROVINCE_PREFIX = "|".join(
    re.escape(str(code).zfill(3)) for code in sorted(PROVINCE_CODES, key=lambda x: str(x))
)
_NATIONAL_ID = rf"(?:{_PROVINCE_PREFIX})\d{{9}}"

# Lookarounds áp dụng theo quy tắc biên của POLICY. Các nhánh được gộp
# trong một regex named-group để re.finditer trả các span không chồng lấp.
_PII_SPANS = re.compile(
    rf"(?<![\w.@])(?P<EMAIL>{_EMAIL})(?![\w@-])"
    rf"|(?<![\w.+-])(?P<PHONE>{_PHONE})(?![\w]|[ .-]\d)"
    rf"|(?<![\w.-])(?P<NATIONAL_ID>{_NATIONAL_ID})(?![\w]|-\d)"
)

# Câu lệnh cố định của PEP. Vùng được truyền bằng parameter, không ghép chuỗi SQL.
_QUERY = ("SELECT order_id, region, order_status, amount_vnd, masked_email, delivery_note "
          "FROM serving.orders_agent WHERE region = ? ORDER BY order_id")


def detect_pii(value: str | None) -> PiiType | None:
    """Nhận diện PII khi toàn bộ giá trị (sau strip) khớp một định dạng."""
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate:
        return None

    if re.fullmatch(_EMAIL, candidate):
        return "EMAIL"
    if re.fullmatch(_PHONE, candidate):
        return "PHONE"
    if re.fullmatch(_NATIONAL_ID, candidate):
        return "NATIONAL_ID"
    return None


def find_pii_spans(text: str) -> list[PiiSpan]:
    """Tìm các span PII độc lập; start inclusive, end exclusive."""
    if not isinstance(text, str) or not text:
        return []

    spans: list[PiiSpan] = []
    for match in _PII_SPANS.finditer(text):
        pii_type = next(name for name, value in match.groupdict().items() if value is not None)
        spans.append(PiiSpan(match.start(), match.end(), pii_type))
    return spans


def classify_columns(samples: dict[str, list[str | None]],
                     threshold: float = 0.8) -> dict[str, Classification]:
    """Phân loại theo tỷ lệ mẫu không trống được detector nhận diện."""
    if not 0 <= threshold <= 1:
        raise ValueError("threshold phải nằm trong khoảng từ 0 đến 1")

    result: dict[str, Classification] = {}
    for column, values in samples.items():
        usable = [value for value in values if isinstance(value, str) and value.strip()]
        if not usable:
            result[column] = "restricted"
            continue
        recognized = sum(detect_pii(value) is not None for value in usable)
        result[column] = "restricted" if recognized / len(usable) >= threshold else "internal"
    return result


def decide(principal: Principal | None, request: AccessRequest) -> Decision:
    """PDP: chỉ agent được read resource orders_agent trong đúng vùng registry."""
    # Không tin principal_id do request tự khai; principal phải là bản ghi registry
    # tương ứng. Mọi trường hợp không xác thực được đều fail closed.
    if principal is None or principal.principal_id != request.principal_id:
        return Decision(False, "UNKNOWN_PRINCIPAL", None)

    if principal.role != "agent":
        return Decision(False, "ROLE_DENIED", None)

    if request.action != "read":
        return Decision(False, "ACTION_DENIED", None)

    if request.resource != "orders_agent":
        return Decision(False, "RESOURCE_DENIED", None)

    # Vùng request phải tồn tại và trùng chính xác vùng trong registry.
    # Decision.region luôn lấy từ principal tin cậy, không lấy từ request.
    if not principal.region or not request.region or request.region != principal.region:
        return Decision(False, "REGION_DENIED", None)

    return Decision(True, "ALLOW_REGION", principal.region)


def read_orders(con: GatewayConnection, decision: Decision) -> list[dict]:
    """PEP: deny/thiếu vùng không truy vấn; allow dùng vùng tin cậy trong Decision."""
    if not decision.allow or not decision.region:
        return []

    cursor = con.execute(_QUERY, [decision.region])
    columns = [description[0] for description in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]
