"""Central Distributed Erasure Orchestrator (Phase 6).

PostgreSQL is the single authoritative source of truth for request state,
manifest entries, tasks, retries, and independent verification outcomes.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_event
from app.core.exceptions import ConflictError, NotFoundError
from app.erasure.adapters.base import ErasureAdapter
from app.erasure.retention import evaluate_retention_and_holds
from app.erasure.state_machine import transition_request_status
from app.models.erasure import (
    ErasureManifestEntry,
    ErasureRequest,
    ErasureStatus,
    ErasureTask,
    ErasureVerification,
    TaskStatus,
    VerificationStatus,
)


class ErasureOrchestrator:
    """Coordinates discovery, retention checks, manifest, deletion, retry, and verification."""

    def __init__(self, adapters: list[ErasureAdapter]) -> None:
        # Fixed safe dependency order: token_vault -> redis -> postgresql
        self._adapters: list[ErasureAdapter] = list(adapters)
        self._adapter_map: dict[str, ErasureAdapter] = {a.backend_name: a for a in adapters}

    async def submit_request(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        requesting_actor: str,
        subject_ref: str,
        scope_type: str,
        target_session_id: uuid.UUID | None = None,
        reason_category: str = "user_request",
        idempotency_key: str | None = None,
    ) -> tuple[ErasureRequest, bool]:
        """Create an idempotent erasure request and run validation/discovery/manifest."""
        idem_key = idempotency_key or (
            f"{tenant_id}:{scope_type}:{subject_ref}:{target_session_id or 'all'}"
        )
        existing = (
            await db.execute(
                select(ErasureRequest).where(
                    ErasureRequest.tenant_id == tenant_id,
                    ErasureRequest.idempotency_key == idem_key,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False

        req = ErasureRequest(
            tenant_id=tenant_id,
            idempotency_key=idem_key,
            requesting_actor=requesting_actor,
            subject_ref=subject_ref,
            target_session_id=target_session_id,
            scope_type=scope_type,
            reason_category=reason_category,
            status=ErasureStatus.REQUESTED.value,
            verification_status=VerificationStatus.PENDING_VERIFICATION.value,
            retention_status="pending",
        )
        try:
            db.add(req)
            await db.flush()
        except IntegrityError:
            await db.rollback()
            existing = (
                await db.execute(
                    select(ErasureRequest).where(
                        ErasureRequest.tenant_id == tenant_id,
                        ErasureRequest.idempotency_key == idem_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return existing, False
            raise

        await transition_request_status(
            db, req, ErasureStatus.VALIDATING, actor=requesting_actor, reason="request_submitted"
        )

        # Retention & legal-hold evaluation
        ret_check = await evaluate_retention_and_holds(
            db,
            tenant_id=tenant_id,
            subject_ref=subject_ref,
            target_session_id=target_session_id,
            scope_type=scope_type,
        )
        if ret_check.blocked:
            req.retention_status = ret_check.reason_category or "blocked"
            req.verification_status = VerificationStatus.BLOCKED_BY_RETENTION.value
            await transition_request_status(
                db,
                req,
                ErasureStatus.BLOCKED_BY_RETENTION,
                actor="system",
                reason=ret_check.reason_category,
            )
            await db.commit()
            await record_audit_event(
                db,
                tenant_id=tenant_id,
                request_id=str(req.id),
                user_ref=subject_ref,
                session_id=target_session_id,
                operation="erasure_request",
                outcome="blocked",
                reason_category=ret_check.reason_category,
                execution_status="blocked_by_retention",
            )
            await db.refresh(req)
            return req, True

        req.retention_status = "clear"

        # Data discovery across all registered real adapters
        refs_by_backend: dict[str, list[str]] = {}
        try:
            for adapter in self._adapters:
                records = await adapter.discover(
                    db,
                    tenant_id=tenant_id,
                    subject_ref=subject_ref,
                    target_session_id=target_session_id,
                )
                seen_refs: set[str] = set()
                for rec in records:
                    if rec.opaque_record_ref in seen_refs:
                        continue
                    seen_refs.add(rec.opaque_record_ref)
                    refs_by_backend.setdefault(adapter.backend_name, []).append(
                        rec.opaque_record_ref
                    )
                    db.add(
                        ErasureManifestEntry(
                            tenant_id=tenant_id,
                            erasure_request_id=req.id,
                            backend=rec.backend,
                            record_category=rec.record_category,
                            opaque_record_ref=rec.opaque_record_ref,
                            session_ref=rec.session_ref,
                            deletion_strategy=rec.deletion_strategy,
                            verification_strategy=rec.verification_strategy,
                            status=TaskStatus.PENDING.value,
                        )
                    )
        except Exception:
            await transition_request_status(
                db, req, ErasureStatus.FAILED, actor="system", reason="discovery_failed"
            )
            await db.commit()
            await db.refresh(req)
            return req, True

        await transition_request_status(
            db, req, ErasureStatus.MANIFEST_GENERATED, actor="system", reason="discovery_completed"
        )

        # Create one durable idempotent task per backend with discovered refs
        for adapter in self._adapters:
            refs = refs_by_backend.get(adapter.backend_name, [])
            task_idem = f"{req.id}:{adapter.backend_name}"
            db.add(
                ErasureTask(
                    tenant_id=tenant_id,
                    erasure_request_id=req.id,
                    backend=adapter.backend_name,
                    idempotency_key=task_idem,
                    target_refs=refs,
                    status=TaskStatus.PENDING.value,
                    attempt_count=0,
                    max_attempts=3,
                )
            )

        await transition_request_status(
            db, req, ErasureStatus.QUEUED, actor="system", reason="tasks_created"
        )
        await db.commit()
        await record_audit_event(
            db,
            tenant_id=tenant_id,
            request_id=str(req.id),
            user_ref=subject_ref,
            session_id=target_session_id,
            operation="erasure_manifest_generated",
            outcome="allowed",
            execution_status="queued",
            entity_count=sum(len(v) for v in refs_by_backend.values()),
        )
        await db.refresh(req)
        return req, True

    async def execute_request(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        request_id: uuid.UUID,
        actor: str = "worker",
    ) -> ErasureRequest:
        """Execute all pending/retryable tasks and run independent post-deletion verification."""
        req = (
            await db.execute(
                select(ErasureRequest).where(
                    ErasureRequest.tenant_id == tenant_id,
                    ErasureRequest.id == request_id,
                )
            )
        ).scalar_one_or_none()
        if req is None:
            raise NotFoundError("Erasure request not found.")

        if req.status in (
            ErasureStatus.COMPLETED.value,
            ErasureStatus.REJECTED.value,
            ErasureStatus.BLOCKED_BY_RETENTION.value,
        ):
            return req

        await transition_request_status(
            db, req, ErasureStatus.IN_PROGRESS, actor=actor, reason="execution_started"
        )
        await db.flush()

        tasks = list(
            (
                await db.execute(
                    select(ErasureTask).where(
                        ErasureTask.tenant_id == tenant_id,
                        ErasureTask.erasure_request_id == req.id,
                    )
                )
            )
            .scalars()
            .all()
        )
        task_by_backend = {t.backend: t for t in tasks}

        any_failed = False
        any_succeeded = False

        # Execute in adapter order (token_vault -> redis -> postgresql)
        for adapter in self._adapters:
            task = task_by_backend.get(adapter.backend_name)
            if task is None or task.status == TaskStatus.COMPLETED.value:
                if task is not None:
                    any_succeeded = True
                continue

            if task.attempt_count >= task.max_attempts:
                task.status = TaskStatus.TERMINAL_FAILURE.value
                any_failed = True
                continue

            task.status = TaskStatus.IN_PROGRESS.value
            task.attempt_count += 1
            await db.flush()

            del_res = await adapter.delete(
                db,
                tenant_id=tenant_id,
                target_refs=list(task.target_refs),
            )
            if del_res.success:
                task.deleted_count += del_res.deleted_count
                task.status = TaskStatus.COMPLETED.value
                task.last_error_code = None
                task.completed_at = datetime.now(UTC)
                any_succeeded = True
            else:
                task.last_error_code = del_res.error_code or "delete_failed"
                if del_res.retryable and task.attempt_count < task.max_attempts:
                    task.status = TaskStatus.RETRY_SCHEDULED.value
                    backoff_sec = 2**task.attempt_count
                    task.next_retry_at = datetime.now(UTC) + timedelta(seconds=backoff_sec)
                else:
                    task.status = TaskStatus.TERMINAL_FAILURE.value
                any_failed = True

        # Independent Verification stage
        if any_failed and not any_succeeded:
            req.verification_status = VerificationStatus.DELETION_FAILED.value
            await transition_request_status(
                db, req, ErasureStatus.FAILED, actor=actor, reason="all_tasks_failed"
            )
            await db.commit()
            await db.refresh(req)
            return req

        await transition_request_status(
            db, req, ErasureStatus.VERIFYING, actor=actor, reason="running_verification"
        )

        all_verified = True
        for adapter in self._adapters:
            task = task_by_backend.get(adapter.backend_name)
            if task is None:
                continue
            if task.status != TaskStatus.COMPLETED.value:
                all_verified = False
                db.add(
                    ErasureVerification(
                        tenant_id=tenant_id,
                        erasure_request_id=req.id,
                        backend=adapter.backend_name,
                        status=VerificationStatus.DELETION_FAILED.value,
                        verification_method="task_status_check",
                        safe_metadata={"task_status": task.status},
                        failure_category=task.last_error_code,
                    )
                )
                continue

            ver_res = await adapter.verify(
                db,
                tenant_id=tenant_id,
                target_refs=list(task.target_refs),
            )
            db.add(
                ErasureVerification(
                    tenant_id=tenant_id,
                    erasure_request_id=req.id,
                    backend=adapter.backend_name,
                    status=ver_res.status.value,
                    verification_method=ver_res.verification_method,
                    safe_metadata=ver_res.safe_metadata,
                    failure_category=ver_res.failure_category,
                )
            )
            if ver_res.status not in (
                VerificationStatus.DELETED_AND_VERIFIED,
                VerificationStatus.NOT_FOUND,
            ):
                all_verified = False

        if all_verified and not any_failed:
            req.verification_status = VerificationStatus.DELETED_AND_VERIFIED.value
            await transition_request_status(
                db, req, ErasureStatus.COMPLETED, actor=actor, reason="all_backends_verified"
            )
            outcome = "erased"
        else:
            req.verification_status = VerificationStatus.VERIFICATION_FAILED.value
            await transition_request_status(
                db,
                req,
                ErasureStatus.PARTIALLY_COMPLETED,
                actor=actor,
                reason="partial_or_unverified_deletion",
            )
            outcome = "partial_failure"

        await db.commit()
        await record_audit_event(
            db,
            tenant_id=tenant_id,
            request_id=str(req.id),
            user_ref=req.subject_ref,
            session_id=req.target_session_id,
            operation="erasure_executed",
            outcome=outcome,
            execution_status=req.status.lower(),
        )
        await db.refresh(req)
        return req

    async def retry_request(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        request_id: uuid.UUID,
        actor: str,
    ) -> ErasureRequest:
        """Reset eligible failed/partial tasks and re-execute with verification."""
        req = (
            await db.execute(
                select(ErasureRequest).where(
                    ErasureRequest.tenant_id == tenant_id,
                    ErasureRequest.id == request_id,
                )
            )
        ).scalar_one_or_none()
        if req is None:
            raise NotFoundError("Erasure request not found.")
        if req.status not in (
            ErasureStatus.PARTIALLY_COMPLETED.value,
            ErasureStatus.FAILED.value,
        ):
            raise ConflictError("Only failed or partially completed requests can be retried.")

        tasks = list(
            (
                await db.execute(
                    select(ErasureTask).where(
                        ErasureTask.tenant_id == tenant_id,
                        ErasureTask.erasure_request_id == req.id,
                    )
                )
            )
            .scalars()
            .all()
        )
        for task in tasks:
            if task.status in (
                TaskStatus.FAILED.value,
                TaskStatus.RETRY_SCHEDULED.value,
                TaskStatus.TERMINAL_FAILURE.value,
            ):
                task.status = TaskStatus.PENDING.value
                task.attempt_count = 0
                task.next_retry_at = None

        await transition_request_status(
            db, req, ErasureStatus.QUEUED, actor=actor, reason="manual_retry_requested"
        )
        await db.commit()
        return await self.execute_request(db, tenant_id=tenant_id, request_id=req.id, actor=actor)
