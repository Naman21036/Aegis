# DPDP Shield — Conversation Processing

## Supported Message Structures
- Roles: `system`, `user`, `assistant`, `tool`.
- Content formats: plain string, list of `{"type": "text", "text": "..."}` parts, or JSON object (serialized deterministically before inspection).
- Tool calls: `tool_calls[*].function.arguments` (string or JSON object) are inspected and tokenized alongside message content.

## Unsupported Structures (Fail-Closed Rejection)
- Non-text multipart items (e.g., images/binary URLs) are rejected with `422 unsupported_content_type`.
- Messages exceeding `MAX_CHAT_MESSAGES` or `MAX_DETECT_TEXT_CHARS` are rejected with `422` / `413`.
- Invalid roles or malformed `tool_calls` are rejected with `422`.

## History Inspection Rule
**Every** message in the supplied conversation is inspected and tokenized through Phase 3 `SessionPrivacyManager` — never only the latest user message. Message order, roles, `name`, and `tool_call_id` are preserved.
