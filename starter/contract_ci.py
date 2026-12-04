from typing import Literal

from lib.contracts import (contract_columns, contract_primary_key, enum, fixture_valid, logical_type,
                           migration_matches, valid_contract, version)
from lib.types import Approval, Change, CiResult, Contract, Migration, Ownership


def classify_changes(base: Contract, proposed: Contract) -> list[Change]:
    """So sánh hai hợp đồng và trả các thay đổi theo thứ tự ổn định."""
    old, new = contract_columns(base), contract_columns(proposed)
    changes: list[Change] = []

    for field in sorted(old.keys() - new.keys()):
        changes.append(Change(field, "REMOVE", "BREAKING", before=old[field]))

    for field in sorted(new.keys() - old.keys()):
        classification = "BREAKING" if new[field].get("required") else "COMPATIBLE"
        changes.append(Change(field, "ADD", classification, after=new[field]))

    # So sánh các cột chung theo thứ tự thuộc tính cố định.
    for field in sorted(old.keys() & new.keys()):
        old_col, new_col = old[field], new[field]

        old_type = logical_type(old_col)
        new_type = logical_type(new_col)
        if old_type != new_type:
            classification = (
                "COMPATIBLE"
                if old_type == "int" and new_type == "bigint"
                else "BREAKING"
            )
            changes.append(
                Change(field, "TYPE", classification, before=old_type, after=new_type)
            )

        old_required = bool(old_col.get("required", False))
        new_required = bool(new_col.get("required", False))
        if old_required != new_required:
            classification = (
                "BREAKING" if not old_required and new_required else "COMPATIBLE"
            )
            changes.append(
                Change(
                    field, "REQUIRED", classification,
                    before=old_required, after=new_required
                )
            )

        old_enum = enum(old_col)
        new_enum = enum(new_col)
        same_enum = (
            old_enum is None and new_enum is None
        ) or (
            old_enum is not None and new_enum is not None
            and set(old_enum) == set(new_enum)
        )
        if not same_enum:
            # None biểu thị không giới hạn miền: None -> enum là thu hẹp,
            # enum -> None là mở rộng. Nếu có cả thêm và bỏ giá trị,
            # việc bỏ giá trị cũ vẫn được xem là breaking.
            if old_enum is None:
                classification = "BREAKING" if new_enum is not None else "COMPATIBLE"
            elif new_enum is None:
                classification = "COMPATIBLE"
            else:
                classification = (
                    "COMPATIBLE"
                    if set(old_enum).issubset(set(new_enum))
                    else "BREAKING"
                )
            changes.append(
                Change(
                    field, "ENUM", classification,
                    before=old_enum, after=new_enum
                )
            )

        old_description = old_col.get("description")
        new_description = new_col.get("description")
        if old_description != new_description:
            changes.append(
                Change(
                    field, "DESCRIPTION", "COMPATIBLE",
                    before=old_description, after=new_description
                )
            )

        old_classification = old_col.get("classification")
        new_classification = new_col.get("classification")
        if old_classification != new_classification:
            changes.append(
                Change(
                    field, "CLASSIFICATION", "COMPATIBLE",
                    before=old_classification, after=new_classification
                )
            )

    old_pk = contract_primary_key(base)
    new_pk = contract_primary_key(proposed)
    if old_pk != new_pk:
        changes.append(
            Change(
                "primary_key", "PRIMARY_KEY", "BREAKING",
                before=old_pk, after=new_pk
            )
        )

    return changes


def required_bump(changes: list[Change]) -> Literal["major", "minor", "patch"]:
    """Trả mức version bump tối thiểu theo thay đổi nghiêm trọng nhất."""
    if any(change.classification == "BREAKING" for change in changes):
        return "major"

    # DESCRIPTION là compatible nhưng chỉ cần patch.
    if any(change.kind != "DESCRIPTION" for change in changes):
        return "minor"

    return "patch"


def contract_gate(base: Contract, proposed: Contract, migration: Migration | None,
                  trusted_approvals: list[Approval], ownership: Ownership,
                  rows: list[dict[str, object]]) -> CiResult:
    """Đánh giá candidate theo thứ tự hình dạng, version, approval, migration, fixture."""
    if (not valid_contract(base) or not valid_contract(proposed)
            or base.document["id"] != proposed.document["id"]):
        return CiResult("BLOCK", "INVALID_CONTRACT")

    changes = classify_changes(base, proposed)
    base_version = version(base)
    proposed_version = version(proposed)
    major_increased = proposed_version[0] > base_version[0]

    has_breaking = any(change.classification == "BREAKING" for change in changes)
    if has_breaking and not major_increased:
        return CiResult("BLOCK", "BREAKING_REQUIRES_MAJOR", "SKIPPED", changes)

    bump = required_bump(changes)
    if bump == "major":
        version_bump_ok = major_increased
    elif bump == "minor":
        version_bump_ok = (
            proposed_version[0] > base_version[0]
            or (
                proposed_version[0] == base_version[0]
                and proposed_version[1] > base_version[1]
            )
        )
    else:
        version_bump_ok = proposed_version > base_version

    if not version_bump_ok:
        return CiResult("BLOCK", "VERSION_BUMP_TOO_SMALL", "SKIPPED", changes)

    if major_increased:
        target_version = proposed.document["version"]
        approved_consumers = {
            approval.consumer_id
            for approval in trusted_approvals
            if approval.to_version == target_version
            and approval.candidate_sha256 == proposed.sha256
        }
        if not ownership.required_consumers.issubset(approved_consumers):
            return CiResult(
                "BLOCK", "MISSING_CONSUMER_APPROVAL", "SKIPPED", changes
            )

        if migration is None or not migration_matches(base, proposed, migration):
            return CiResult("BLOCK", "MIGRATION_MISMATCH", "SKIPPED", changes)

        if not fixture_valid(proposed, rows, migration):
            return CiResult("BLOCK", "FIXTURE_FAILED", "FAIL", changes)

        return CiResult("PASS", "MIGRATION_VERIFIED", "PASS", changes)

    return CiResult("PASS", "COMPATIBLE_CHANGE", "SKIPPED", changes)
