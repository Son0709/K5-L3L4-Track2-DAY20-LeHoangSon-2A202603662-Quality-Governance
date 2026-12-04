from lib.types import BatchAction, RuleResult, RuleSpec


def summarize_rule(rule: RuleSpec, eligible_count: int, bad_ids: list[str]) -> RuleResult:
    # Chuẩn hóa danh sách ID: loại trùng và sắp xếp.
    normalized_bad_ids = sorted(set(bad_ids))
    bad_count = len(normalized_bad_ids)

    if bad_count > eligible_count:
        raise ValueError("Số ID lỗi phân biệt vượt số đơn vị đủ điều kiện")

    # Không có dữ liệu để đánh giá.
    if eligible_count == 0:
        return RuleResult(
            rule_id=rule.rule_id,
            eligible_count=eligible_count,
            bad_ids=normalized_bad_ids,
            pass_rate=None,
            outcome="NO_DATA",
            severity=rule.severity,
            action="WARN" if rule.severity == "WARN" else "HOLD",
        )

    pass_count = eligible_count - bad_count
    pass_rate = pass_count / eligible_count

    # So sánh bằng số nguyên để tránh sai số float ở ngưỡng.
    passed = pass_count * 100 >= rule.threshold * eligible_count

    if passed:
        outcome = "PASS"
        action = "PASS"
    else:
        outcome = "FAIL"
        action = rule.action

    return RuleResult(
        rule_id=rule.rule_id,
        eligible_count=eligible_count,
        bad_ids=normalized_bad_ids,
        pass_rate=pass_rate,
        outcome=outcome,
        severity=rule.severity,
        action=action,
    )


def decide_action(results: list[RuleResult]) -> BatchAction:
    # Mức độ nghiêm trọng tăng dần.
    priority = {
        "PASS": 0,
        "WARN": 1,
        "QUARANTINE": 2,
        "HOLD": 3,
    }

    if not results:
        return "PASS"

    return max(results, key=lambda result: priority[result.action]).action
