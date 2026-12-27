# DPDP Shield — Privacy-Aware RAG Architecture (Phase 7)

```mermaid
flowchart LR
    DOC["PDF / DOCX / TXT / MD"] --> EXT["Safe Extractor\n(Header + Size + Path Guard)"]
    EXT --> DET["Phase 2 Detection Engine"]
    DET --> POL["Phase 5 Policy Engine"]
    POL --> SAN["Document-Scoped Pseudonymization\n(rag_document_entities + AES-256-GCM)"]
    SAN --> CHK["Privacy-Aware Chunker"]
    CHK --> EMB["Local Embedding Provider\n(No External Egress)"]
    EMB --> VEC[("Qdrant Per-Tenant Collection\ndpdp_t_<tenant_id>")]
    Q["User Query"] --> QDET["Query Sanitization"]
    QDET --> VEC
    VEC --> RE["Second-Pass PII Re-Inspection"]
    RE --> GW["Phase 4 AI Privacy Gateway"]
```

- **Document-scoped namespace:** `DOC_<TYPE>_001` mappings are stored encrypted in `rag_document_entities`, strictly separate from session tokens.
- **No external embedding egress:** Defaults to deterministic local CPU vectorization (`LocalHashEmbeddingProvider`, `dim=384`); optional Sentence-Transformers model can be plugged in via `EmbeddingProvider`.
- **Per-tenant vector isolation:** `QdrantVectorStore` creates dedicated collections (`dpdp_t_<tenant_id_hex>`) and always applies trusted backend `tenant_id` + `document_id` ACL filters.
