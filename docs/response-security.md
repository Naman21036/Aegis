# DPDP Shield — Response Security

## Threat Model Assumption
All provider completions, structured outputs, and tool call arguments returned by Mistral are treated as **untrusted input**.

## Scanning Behaviour (`response_scanner.py`)
1. Runs Phase 2 `DetectionEngine` across assistant `content` and every `tool_calls[*].function.arguments`.
2. Checks for any echoed original substring captured during the current request (length >= 4).
3. Applies configured `RESPONSE_PII_ACTION`:
   - `redact` (default): replaces spans with `[REDACTED_<ENTITY_TYPE>]` or `[REDACTED_ORIGINAL]` and sets `response_scan_outcome: "redacted"`.
   - `block`: rejects the response with `422 response_blocked` and emits no sensitive content.
4. **No blind detokenization:** The gateway never automatically swaps `PERSON_001` back into raw PII in responses.
