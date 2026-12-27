"""Deterministic Privacy Policy Engine (Phase 5).

Never invokes an LLM to make security or privacy decisions.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from app.models.policy import PolicyAction

# Restrictiveness tie-breaker when two matching rules share the same priority
_ACTION_RESTRICTIVENESS: dict[PolicyAction, int] = {
    PolicyAction.BLOCK: 60,
    PolicyAction.REVIEW: 50,
    PolicyAction.REDACT: 40,
    PolicyAction.MASK: 30,
    PolicyAction.TOKENIZE: 20,
    PolicyAction.ALLOW: 10,
}

DEFAULT_POLICY_RULES: list[dict[str, Any]] = [
    {
        "entity_type": "AADHAAR",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.6,
        "priority": 100,
    },
    {
        "entity_type": "PAN",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.6,
        "priority": 100,
    },
    {
        "entity_type": "BANK_ACCOUNT",
        "action": PolicyAction.MASK.value,
        "min_confidence": 0.6,
        "priority": 100,
    },
    {
        "entity_type": "PASSPORT",
        "action": PolicyAction.MASK.value,
        "min_confidence": 0.6,
        "priority": 90,
    },
    {
        "entity_type": "VOTER_ID",
        "action": PolicyAction.MASK.value,
        "min_confidence": 0.6,
        "priority": 90,
    },
    {
        "entity_type": "EMAIL",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.5,
        "priority": 80,
    },
    {
        "entity_type": "PHONE",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.5,
        "priority": 80,
    },
    {
        "entity_type": "UPI",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.5,
        "priority": 80,
    },
    {
        "entity_type": "IFSC",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.5,
        "priority": 80,
    },
    {
        "entity_type": "PIN_CODE",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.5,
        "priority": 70,
    },
    {
        "entity_type": "PERSON",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.5,
        "priority": 60,
    },
    {
        "entity_type": "LOCATION",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.5,
        "priority": 60,
    },
    {
        "entity_type": "DOB",
        "action": PolicyAction.MASK.value,
        "min_confidence": 0.5,
        "priority": 70,
    },
    {
        "entity_type": "ADDRESS",
        "action": PolicyAction.TOKENIZE.value,
        "min_confidence": 0.5,
        "priority": 60,
    },
]


@dataclass(frozen=True, slots=True)
class PolicyEvaluationContext:
    tenant_id: uuid.UUID
    operation: str = "chat_completion"
    provider: str = "mistral"
    model: str | None = None
    destination: str = "external"
    data_classification: str = "internal"
    user_ref: str | None = None
    session_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class PolicySnapshot:
    """Immutable evaluated policy version loaded from DB."""

    policy_id: uuid.UUID
    version: int
    name: str
    default_action: PolicyAction
    rules: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    entity_type: str
    action: PolicyAction
    policy_id: uuid.UUID
    policy_version: int
    matched_rule_priority: int
    reason: str


def _parse_action(raw: str) -> PolicyAction:
    try:
        return PolicyAction(str(raw).upper())
    except ValueError as exc:
        raise ValueError(f"Unsupported policy action: {raw}") from exc


def _rule_matches(
    rule: dict[str, Any],
    *,
    entity_type: str,
    confidence: float,
    detection_source: str,
    context: PolicyEvaluationContext,
) -> bool:
    r_entity = str(rule.get("entity_type", "*")).upper()
    if r_entity != "*" and r_entity != entity_type.upper():
        return False

    min_conf = float(rule.get("min_confidence", 0.0))
    if confidence < min_conf:
        return False

    r_source = rule.get("detection_source")
    if r_source and str(r_source) != "*" and str(r_source) != detection_source:
        return False

    r_op = rule.get("operation")
    if r_op and str(r_op) != "*" and str(r_op).lower() != context.operation.lower():
        return False

    r_provider = rule.get("provider")
    if (
        r_provider
        and str(r_provider) != "*"
        and str(r_provider).lower() != context.provider.lower()
    ):
        return False

    r_model = rule.get("model")
    if r_model and str(r_model) != "*" and (context.model is None or str(r_model) != context.model):
        return False

    r_dest = rule.get("destination")
    if r_dest and str(r_dest) != "*" and str(r_dest).lower() != context.destination.lower():
        return False

    r_class = rule.get("data_classification")
    return not (
        r_class
        and str(r_class) != "*"
        and str(r_class).lower() != context.data_classification.lower()
    )


def evaluate_entity_policy(
    policy: PolicySnapshot,
    *,
    entity_type: str,
    confidence: float,
    detection_source: str,
    context: PolicyEvaluationContext,
) -> PolicyDecision:
    """Deterministically resolve the action for one detected entity.

    Highest priority wins; ties break toward the most restrictive action
    (BLOCK > REVIEW > REDACT > MASK > TOKENIZE > ALLOW).
    """
    candidates: list[tuple[int, int, PolicyAction, str]] = []
    for rule in policy.rules:
        if _rule_matches(
            rule,
            entity_type=entity_type,
            confidence=confidence,
            detection_source=detection_source,
            context=context,
        ):
            action = _parse_action(str(rule.get("action", policy.default_action.value)))
            priority = int(rule.get("priority", 0))
            reason = str(rule.get("reason") or f"matched_rule_{entity_type.upper()}")
            candidates.append((priority, _ACTION_RESTRICTIVENESS[action], action, reason))

    if not candidates:
        return PolicyDecision(
            entity_type=entity_type.upper(),
            action=policy.default_action,
            policy_id=policy.policy_id,
            policy_version=policy.version,
            matched_rule_priority=0,
            reason="default_policy_action",
        )

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    top_priority, _, chosen_action, chosen_reason = candidates[0]
    return PolicyDecision(
        entity_type=entity_type.upper(),
        action=chosen_action,
        policy_id=policy.policy_id,
        policy_version=policy.version,
        matched_rule_priority=top_priority,
        reason=chosen_reason,
    )
