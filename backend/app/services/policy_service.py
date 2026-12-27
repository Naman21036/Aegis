"""Tenant-scoped versioned privacy policy persistence and resolution service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.policy import (
    PolicyAction,
    PolicyStatus,
    PrivacyPolicy,
    PrivacyPolicyVersion,
)
from app.privacy.policy_engine import DEFAULT_POLICY_RULES, PolicySnapshot


def _validate_rules(rules: list[dict[str, Any]]) -> None:
    valid_actions = {a.value for a in PolicyAction}
    for rule in rules:
        action = str(rule.get("action", "")).upper()
        if action not in valid_actions:
            raise ValueError(f"Invalid policy action: {action}")
        min_conf = float(rule.get("min_confidence", 0.0))
        if not (0.0 <= min_conf <= 1.0):
            raise ValueError("min_confidence must be between 0.0 and 1.0")


async def create_policy(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    name: str,
    description: str | None,
    default_action: PolicyAction,
    rules: list[dict[str, Any]],
    actor: str,
    status: PolicyStatus = PolicyStatus.ACTIVE,
) -> tuple[PrivacyPolicy, PrivacyPolicyVersion]:
    _validate_rules(rules)
    policy = PrivacyPolicy(
        tenant_id=tenant_id,
        name=name,
        description=description,
        status=status.value,
        current_version=1,
        created_by=actor,
        updated_by=actor,
    )
    try:
        db.add(policy)
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("A policy with this name already exists for this tenant.") from exc

    version = PrivacyPolicyVersion(
        tenant_id=tenant_id,
        policy_id=policy.id,
        version=1,
        default_action=default_action.value,
        rules=rules,
        created_by=actor,
    )
    db.add(version)
    await db.commit()
    await db.refresh(policy)
    await db.refresh(version)
    return policy, version


async def list_policies(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
) -> list[PrivacyPolicy]:
    stmt = (
        select(PrivacyPolicy)
        .where(PrivacyPolicy.tenant_id == tenant_id)
        .order_by(PrivacyPolicy.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_policy(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    policy_id: uuid.UUID,
) -> tuple[PrivacyPolicy, PrivacyPolicyVersion]:
    policy = (
        await db.execute(
            select(PrivacyPolicy).where(
                PrivacyPolicy.tenant_id == tenant_id,
                PrivacyPolicy.id == policy_id,
            )
        )
    ).scalar_one_or_none()
    if policy is None:
        raise NotFoundError("Policy not found.")

    ver = (
        await db.execute(
            select(PrivacyPolicyVersion).where(
                PrivacyPolicyVersion.tenant_id == tenant_id,
                PrivacyPolicyVersion.policy_id == policy.id,
                PrivacyPolicyVersion.version == policy.current_version,
            )
        )
    ).scalar_one_or_none()
    if ver is None:
        raise NotFoundError("Policy version not found.")
    return policy, ver


async def list_policy_versions(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    policy_id: uuid.UUID,
) -> list[PrivacyPolicyVersion]:
    # Verify policy ownership first
    await get_policy(db, tenant_id=tenant_id, policy_id=policy_id)
    stmt = (
        select(PrivacyPolicyVersion)
        .where(
            PrivacyPolicyVersion.tenant_id == tenant_id,
            PrivacyPolicyVersion.policy_id == policy_id,
        )
        .order_by(PrivacyPolicyVersion.version.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def update_policy(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    policy_id: uuid.UUID,
    description: str | None,
    default_action: PolicyAction | None,
    rules: list[dict[str, Any]] | None,
    actor: str,
) -> tuple[PrivacyPolicy, PrivacyPolicyVersion]:
    policy, current_ver = await get_policy(db, tenant_id=tenant_id, policy_id=policy_id)
    if rules is not None:
        _validate_rules(rules)

    next_version_num = policy.current_version + 1
    new_default = default_action.value if default_action is not None else current_ver.default_action
    new_rules = rules if rules is not None else current_ver.rules

    new_ver = PrivacyPolicyVersion(
        tenant_id=tenant_id,
        policy_id=policy.id,
        version=next_version_num,
        default_action=new_default,
        rules=new_rules,
        created_by=actor,
    )
    db.add(new_ver)
    if description is not None:
        policy.description = description
    policy.current_version = next_version_num
    policy.updated_by = actor
    policy.updated_at = datetime.now(UTC)

    await db.commit()
    await db.refresh(policy)
    await db.refresh(new_ver)
    return policy, new_ver


async def set_policy_status(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    policy_id: uuid.UUID,
    target_status: PolicyStatus,
    actor: str,
) -> PrivacyPolicy:
    policy, _ = await get_policy(db, tenant_id=tenant_id, policy_id=policy_id)
    policy.status = target_status.value
    policy.updated_by = actor
    policy.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(policy)
    return policy


async def resolve_active_policy(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    policy_id: uuid.UUID | None = None,
    auto_create_default: bool = True,
) -> PolicySnapshot:
    """Resolve an active tenant policy snapshot or fail closed if invalid/missing."""
    if policy_id is not None:
        policy, ver = await get_policy(db, tenant_id=tenant_id, policy_id=policy_id)
        if policy.status != PolicyStatus.ACTIVE.value:
            raise ConflictError("Requested privacy policy is not active.")
        return PolicySnapshot(
            policy_id=policy.id,
            version=ver.version,
            name=policy.name,
            default_action=PolicyAction(ver.default_action),
            rules=list(ver.rules),
        )

    stmt = (
        select(PrivacyPolicy)
        .where(
            PrivacyPolicy.tenant_id == tenant_id,
            PrivacyPolicy.status == PolicyStatus.ACTIVE.value,
        )
        .order_by(PrivacyPolicy.updated_at.desc())
        .limit(1)
    )
    found_policy = (await db.execute(stmt)).scalar_one_or_none()
    if found_policy is None:
        if not auto_create_default:
            raise NotFoundError("No active privacy policy found for tenant.")
        created_policy, created_ver = await create_policy(
            db,
            tenant_id=tenant_id,
            name="default-indian-pii-policy",
            description="System default DPDP-aligned Indian PII protection policy.",
            default_action=PolicyAction.TOKENIZE,
            rules=DEFAULT_POLICY_RULES,
            actor="system",
            status=PolicyStatus.ACTIVE,
        )
        return PolicySnapshot(
            policy_id=created_policy.id,
            version=created_ver.version,
            name=created_policy.name,
            default_action=PolicyAction(created_ver.default_action),
            rules=list(created_ver.rules),
        )

    found_ver = (
        await db.execute(
            select(PrivacyPolicyVersion).where(
                PrivacyPolicyVersion.tenant_id == tenant_id,
                PrivacyPolicyVersion.policy_id == found_policy.id,
                PrivacyPolicyVersion.version == found_policy.current_version,
            )
        )
    ).scalar_one_or_none()
    if found_ver is None:
        raise NotFoundError("Active policy version metadata missing.")

    return PolicySnapshot(
        policy_id=found_policy.id,
        version=found_ver.version,
        name=found_policy.name,
        default_action=PolicyAction(found_ver.default_action),
        rules=list(found_ver.rules),
    )
