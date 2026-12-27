# DPDP Shield — Multimodal Security (Phase 5)

**Modules:** `app/multimodal/` (`base.py`, `url_safety.py`, `image_inspector.py`)

## Capabilities (Resolving Phase 4 Limitation 3)
- **Image validation:** Real binary format verification via `Pillow` (`PNG`, `JPEG`, `WEBP`), MIME-mismatch rejection, file size limits, and EXIF/metadata presence detection.
- **OCR + PII + Policy:** Pluggable `OcrEngine` protocol extracts text → Phase 2 `DetectionEngine` → Phase 5 `PolicyEngine`. **Fail closed:** if no OCR engine is configured (`ocr_inspection_unavailable`) or OCR fails (`ocr_inspection_failed`), the image is rejected (`safe=False`) and never forwarded.
- **SSRF protection (`url_safety.py`):** Restricts schemes to `http`/`https`, blocks loopback/private/link-local/reserved IPs after DNS resolution, disables redirects, and bounds download size/timeout.
- **Vision modality gating:** `enforce_provider_governance(..., requires_vision=True)` blocks forwarding unless `supports_vision` is explicitly enabled on the tenant's provider config.
