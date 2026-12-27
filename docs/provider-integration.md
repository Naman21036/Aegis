# DPDP Shield — Provider Integration (Mistral AI)

**Adapter:** `backend/app/gateway/providers/mistral.py` (`MistralProviderAdapter`)
**Interface:** `backend/app/gateway/providers/base.py` (`LLMProviderAdapter`)

## Configuration
| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `MISTRAL_API_KEY` | `None` (required for live calls) | Mistral Bearer API key (never hardcoded) |
| `MISTRAL_BASE_URL` | `https://api.mistral.ai` | Configurable base URL |
| `DEFAULT_LLM_PROVIDER` | `mistral` | Default provider identifier |
| `DEFAULT_LLM_MODEL` | `mistral-small-latest` | Configurable model name |
| `LLM_TIMEOUT_SECONDS` | `30.0` | Async HTTPX timeout |
| `LLM_MAX_RETRIES` | `2` | Bounded retries for transient `429`/`5xx`/timeouts only |

## Error Mapping
| Provider Condition | Normalized Error | HTTP Status |
| :--- | :--- | :---: |
| Missing `MISTRAL_API_KEY` | `provider_not_configured` | `503` |
| `401` / `403` | `provider_auth_error` | `502` |
| `429` (after retries) | `provider_rate_limited` | `429` |
| Timeout (after retries) | `provider_timeout` | `504` |
| `5xx` / network error (after retries) | `provider_server_error` | `502` |
| Invalid JSON / missing `choices[0].message` | `provider_malformed_response` | `502` |

## Third-Party Retention Notice
Sanitized prompts sent to Mistral leave the self-hosted perimeter. DPDP Shield cannot guarantee deletion inside Mistral's internal logs or backups; review Mistral's DPA and retention terms separately.
