import type { DetectedSpan, EntityType, PolicyAction } from "./types";

interface Pattern {
  entity_type: EntityType;
  regex: RegExp;
  confidence: number;
  recognizer: string;
  category: string;
  validation_status: string;
  suggested_action: PolicyAction;
}

const PATTERNS: Pattern[] = [
  {
    entity_type: "AADHAAR",
    regex: /\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b/g,
    confidence: 0.93,
    recognizer: "regex_validator",
    category: "STRUCTURED_IDENTIFIER",
    validation_status: "FORMAT_CANDIDATE",
    suggested_action: "TOKENIZE",
  },
  {
    entity_type: "PAN",
    regex: /\b[A-Z]{5}[0-9]{4}[A-Z]\b/g,
    confidence: 0.97,
    recognizer: "regex_validator",
    category: "STRUCTURED_IDENTIFIER",
    validation_status: "FORMAT_VALID",
    suggested_action: "TOKENIZE",
  },
  {
    entity_type: "EMAIL",
    regex: /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi,
    confidence: 0.99,
    recognizer: "regex_validator",
    category: "STRUCTURED_IDENTIFIER",
    validation_status: "FORMAT_VALID",
    suggested_action: "MASK",
  },
  {
    entity_type: "PHONE",
    regex: /(?:\+91[\s-]?)?[6-9]\d{9}\b/g,
    confidence: 0.94,
    recognizer: "regex_validator",
    category: "STRUCTURED_IDENTIFIER",
    validation_status: "FORMAT_VALID",
    suggested_action: "TOKENIZE",
  },
  {
    entity_type: "UPI",
    regex: /\b[a-zA-Z0-9.\-_]{2,256}@[a-zA-Z]{2,64}\b/g,
    confidence: 0.9,
    recognizer: "regex_validator",
    category: "STRUCTURED_IDENTIFIER",
    validation_status: "FORMAT_VALID",
    suggested_action: "TOKENIZE",
  },
  {
    entity_type: "IFSC",
    regex: /\b[A-Z]{4}0[A-Z0-9]{6}\b/g,
    confidence: 0.96,
    recognizer: "regex_validator",
    category: "STRUCTURED_IDENTIFIER",
    validation_status: "FORMAT_VALID",
    suggested_action: "MASK",
  },
  {
    entity_type: "PIN_CODE",
    regex: /\b[1-9][0-9]{5}\b/g,
    confidence: 0.62,
    recognizer: "regex_validator",
    category: "STRUCTURED_IDENTIFIER",
    validation_status: "CONTEXT_REQUIRED",
    suggested_action: "REVIEW",
  },
  {
    entity_type: "PASSPORT",
    regex: /\b[A-PR-WYa-pr-wy][0-9]{7}\b/g,
    confidence: 0.7,
    recognizer: "regex_validator",
    category: "STRUCTURED_IDENTIFIER",
    validation_status: "CONTEXT_REQUIRED",
    suggested_action: "REVIEW",
  },
];

const PERSON_CUES = /\b(?:name|naam|नाम)\s*[:\-]?\s*([A-Z][a-z]+(?:\s[A-Z][a-z]+)+)/g;

function overlaps(a: DetectedSpan, b: DetectedSpan) {
  return a.start < b.end && b.start < a.end;
}

export function detectLocal(text: string, minConfidence = 0): DetectedSpan[] {
  const found: DetectedSpan[] = [];

  for (const pattern of PATTERNS) {
    const regex = new RegExp(pattern.regex.source, pattern.regex.flags);
    let match: RegExpExecArray | null;
    while ((match = regex.exec(text))) {
      if (pattern.entity_type === "UPI" && match[0].includes(".") && match[0].includes("@") && /\.[A-Z]{2,}$/i.test(match[0])) {
        continue;
      }
      found.push({
        entity_type: pattern.entity_type,
        start: match.index,
        end: match.index + match[0].length,
        confidence: pattern.confidence,
        recognizer: pattern.recognizer,
        category: pattern.category,
        validation_status: pattern.validation_status,
        suggested_action: pattern.suggested_action,
      });
    }
  }

  let person: RegExpExecArray | null;
  const cue = new RegExp(PERSON_CUES.source, PERSON_CUES.flags);
  while ((person = cue.exec(text))) {
    const name = person[1];
    const start = person.index + person[0].indexOf(name);
    found.push({
      entity_type: "PERSON",
      start,
      end: start + name.length,
      confidence: 0.81,
      recognizer: "contextual",
      category: "CONTEXTUAL_ENTITY",
      validation_status: "CONTEXT_VALIDATED",
      suggested_action: "TOKENIZE",
    });
  }

  const ranked = found
    .filter((item) => item.confidence >= minConfidence)
    .sort((a, b) => b.confidence - a.confidence || a.start - b.start);

  const kept: DetectedSpan[] = [];
  for (const span of ranked) {
    if (!kept.some((other) => overlaps(span, other))) kept.push(span);
  }

  return kept.sort((a, b) => a.start - b.start);
}

export function applyActions(text: string, spans: DetectedSpan[]) {
  const ordered = [...spans].sort((a, b) => b.start - a.start);
  let output = text;
  const counters: Partial<Record<EntityType, number>> = {};

  for (const span of ordered) {
    const original = output.slice(span.start, span.end);
    let replacement = original;
    if (span.suggested_action === "MASK") {
      replacement = original.length <= 4 ? "****" : `${original.slice(0, 2)}${"*".repeat(Math.max(4, original.length - 4))}${original.slice(-2)}`;
    } else if (span.suggested_action === "REDACT" || span.suggested_action === "BLOCK") {
      replacement = `[${span.entity_type}_REDACTED]`;
    } else if (span.suggested_action === "TOKENIZE") {
      counters[span.entity_type] = (counters[span.entity_type] ?? 0) + 1;
      replacement = `${span.entity_type}_${String(counters[span.entity_type]).padStart(3, "0")}`;
    } else if (span.suggested_action === "REVIEW") {
      replacement = original;
    }
    output = output.slice(0, span.start) + replacement + output.slice(span.end);
  }

  return output;
}
