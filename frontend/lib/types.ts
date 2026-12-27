export type PolicyAction = "ALLOW" | "MASK" | "REDACT" | "TOKENIZE" | "BLOCK" | "REVIEW";

export type EntityType =
  | "AADHAAR"
  | "PAN"
  | "PHONE"
  | "EMAIL"
  | "UPI"
  | "IFSC"
  | "BANK_ACCOUNT"
  | "PASSPORT"
  | "VOTER_ID"
  | "PIN_CODE"
  | "ADDRESS"
  | "PERSON"
  | "DOB"
  | "LOCATION";

export type SessionStatus = "active" | "closed" | "expired" | "erasing" | "erased";

export type AuditOutcome =
  | "sanitized"
  | "allowed"
  | "blocked"
  | "failed_closed"
  | "provider_error";

export type ErasureStatus =
  | "requested"
  | "validating"
  | "blocked_by_retention"
  | "manifest_generated"
  | "queued"
  | "in_progress"
  | "verifying"
  | "completed"
  | "partially_completed"
  | "failed"
  | "rejected";

export interface DetectedSpan {
  entity_type: EntityType;
  start: number;
  end: number;
  confidence: number;
  recognizer: string;
  category: string;
  validation_status: string;
  suggested_action: PolicyAction;
}

export interface AuditEvent {
  id: string;
  request_id: string;
  session_id: string | null;
  policy_id: string;
  policy_version: number;
  provider: string;
  model: string;
  entity_types_summary: Partial<Record<EntityType, number>>;
  actions_summary: Partial<Record<PolicyAction, number>>;
  outcome: AuditOutcome;
  latency_ms: number;
  created_at: string;
}

export interface PrivacySession {
  session_id: string;
  user_id: string;
  external_session_ref: string | null;
  status: SessionStatus;
  policy_id: string | null;
  expires_at: string;
  created_at: string;
  closed_at: string | null;
  entity_count: number;
}

export interface SessionEntity {
  token: string;
  entity_type: EntityType;
  confidence: number;
  occurrence_count: number;
  first_seen_at: string;
  last_seen_at: string;
}

export interface PolicyRule {
  entity_type: EntityType | "*";
  min_confidence: number;
  action: PolicyAction;
  purpose?: string;
  provider?: string;
  priority: number;
}

export interface PrivacyPolicy {
  policy_id: string;
  name: string;
  status: "active" | "inactive";
  default_action: PolicyAction;
  version: number;
  rules: PolicyRule[];
  updated_at: string;
  actor: string;
}

export interface LineageStage {
  stage: string;
  status: "ok" | "skipped" | "blocked" | "failed";
  latency_ms: number;
  safe_metadata: Record<string, string | number | boolean>;
}

export interface ErasureRequest {
  id: string;
  scope_type: "session" | "user" | "document" | "tenant";
  subject_ref: string;
  target_session_id: string | null;
  reason_category: string;
  status: ErasureStatus;
  verification_status: "verified" | "unverified" | "failed";
  retention_status: "clear" | "legal_hold" | "retained";
  created_at: string;
  completed_at: string | null;
  tasks: ErasureTask[];
}

export interface ErasureTask {
  backend: "postgresql" | "token_vault" | "redis" | "qdrant";
  status: "completed" | "pending" | "in_progress" | "failed" | "retained_with_reason";
  verification_status: "verified" | "unverified" | "failed";
  attempt_count: number;
  deleted_count: number;
}

export interface RagDocument {
  id: string;
  owner_user_ref: string;
  title: string;
  safe_filename: string;
  mime_type: string;
  classification: string;
  status: "ready" | "sanitizing" | "failed" | "erased";
  current_version: number;
  entities_masked: number;
  created_at: string;
}
