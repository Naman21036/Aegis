export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  application: "ok";
  dependencies: {
    database: "ok" | "unavailable";
    redis: "ok" | "unavailable";
  };
}

export interface AuditEvent {
  id: string;
  request_id: string;
  user_ref?: string | null;
  session_id?: string | null;
  policy_id?: string | null;
  policy_version?: number | null;
  provider?: string | null;
  model?: string | null;
  provider_config_version?: number | null;
  operation: string;
  entity_types: string[];
  entity_count: number;
  actions_summary: Record<string, number>;
  outcome: string;
  reason_category?: string | null;
  execution_status: string;
  latency_ms?: number | null;
  created_at: string;
}

export interface LineageStage {
  id: string;
  stage_name: string;
  stage_order: number;
  status: string;
  policy_id?: string | null;
  policy_version?: number | null;
  safe_metadata: Record<string, unknown>;
  failure_category?: string | null;
  created_at: string;
}

export interface RequestTrace {
  request_id: string;
  audit_events: AuditEvent[];
  lineage_stages: LineageStage[];
}

export interface PolicyRule {
  entity_type: string;
  action: "ALLOW" | "MASK" | "REDACT" | "TOKENIZE" | "BLOCK" | "REVIEW";
  min_confidence: number;
  priority: number;
  provider?: string | null;
  data_classification?: string | null;
}

export interface PolicyRecord {
  id: string;
  name: string;
  description?: string | null;
  status: string;
  current_version: number;
  default_action?: string | null;
  rules?: PolicyRule[] | null;
  created_by: string;
  updated_by: string;
  created_at: string;
  updated_at: string;
}

export interface PolicyVersion {
  id: string;
  policy_id: string;
  version: number;
  default_action: string;
  rules: PolicyRule[];
  created_by: string;
  created_at: string;
}

export interface SessionRecord {
  session_id: string;
  user_id: string;
  external_session_ref?: string | null;
  status: string;
  expires_at: string;
  closed_at?: string | null;
  created_at: string;
}

export interface SessionEntity {
  token: string;
  entity_type: string;
  confidence: number;
  occurrence_count: number;
  first_seen_at: string;
  last_seen_at: string;
}

export interface ErasureRequest {
  id: string;
  scope_type: string;
  subject_ref: string;
  target_session_id?: string | null;
  reason_category: string;
  status: string;
  verification_status: string;
  retention_status: string;
  version: number;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
  third_party_notice: string;
  verifications?: Array<{
    backend: string;
    status: string;
    verification_method: string;
    safe_metadata: Record<string, unknown>;
    failure_category?: string | null;
    verified_at: string;
  }>;
}

export interface ErasureManifestEntry {
  id: string;
  backend: string;
  record_category: string;
  opaque_record_ref: string;
  session_ref?: string | null;
  deletion_strategy: string;
  verification_strategy: string;
  status: string;
}

export interface ErasureTask {
  id: string;
  backend: string;
  status: string;
  attempt_count: number;
  max_attempts: number;
  deleted_count: number;
  last_error_code?: string | null;
  next_retry_at?: string | null;
  completed_at?: string | null;
}

export interface RagDocument {
  id: string;
  owner_user_ref: string;
  title: string;
  safe_filename: string;
  mime_type: string;
  classification: string;
  status: string;
  current_version: number;
  policy_version?: number | null;
  embedding_model?: string | null;
  created_at: string;
  erased_at?: string | null;
}

export interface ProviderGovernance {
  provider_name: string;
  enabled: boolean;
  approved: boolean;
  supported_classifications: string[];
  supports_vision: boolean;
  retention_status: string;
  retention_notes?: string | null;
  external_processing_acknowledged: boolean;
  config_version: number;
  last_verified_at?: string | null;
  external_warning: string;
}

export interface DetectionResult {
  request_id?: string | null;
  entities: Array<{
    entity_type: string;
    start: number;
    end: number;
    confidence: number;
    recognizer: string;
    category: string;
    validation_status: string;
    metadata: Record<string, unknown>;
  }>;
  nlp_status: string;
  nlp_model?: string | null;
  degraded: boolean;
  latency_ms: number;
}
