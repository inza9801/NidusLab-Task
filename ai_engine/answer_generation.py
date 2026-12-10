"""Grounded answer generation and citation validation."""

import json
import os
import urllib.error
import urllib.request
from typing import Any

from ai_engine.calculations import (
    HOUSE_PRICE_FORMULA_ID,
    CalculationInputError,
    UnsupportedCalculationError,
    calculate_house_price,
    format_house_price_answer,
    is_calculation_request,
    is_house_price_calculation,
)


ABSTENTION_ANSWER = (
    "I don't know. The provided book does not contain sufficient information to answer this."
)
DEFAULT_OLLAMA_URL = os.environ.get(
    "OLLAMA_BASE_URL",
    "http://localhost:11434",
).rstrip("/")
DEFAULT_CHAT_MODEL = os.environ.get("CHAT_MODEL", "qwen2.5:3b")
CHAT_TIMEOUT_SECONDS = 300

SYSTEM_PROMPT = (
    "Answer only from the validated evidence packet supplied by the user. "
    "Do not use pretrained knowledge, conversation history, or any outside "
    "information. Do not invent or alter facts, numbers, formulas, examples, "
    "units, or figure relationships. Do not perform calculations; use only "
    "calculation results explicitly supplied in the evidence packet. Cite "
    "only IDs listed in allowed_source_ids, copied exactly. Do not use a "
    "section number, figure/formula label, or page number as an ID and do not "
    "write inline citation markers. If the evidence does not fully support the "
    "answer, return the exact abstention sentence and an empty source_ids array. "
    'Return exactly one JSON object with string "answer" and array-of-string '
    '"source_ids" keys. Do not return citation metadata.'
)


class AnswerGenerationError(RuntimeError):
    """The model output or validated evidence packet violates the answer contract."""


def _source_type(element_id: str, record: dict[str, Any]) -> str:
    record_type = record.get("type")
    if isinstance(record_type, str) and record_type:
        return record_type
    if element_id.startswith("figure-"):
        return "figure"
    if element_id.startswith("table-"):
        return "table"
    if element_id.startswith(("formula-", "formula-set-")):
        return "formula"
    return "text"


def _canonical_source(element_id: str, record: dict[str, Any]) -> dict[str, Any]:
    if record.get("element_id") != element_id:
        raise AnswerGenerationError(
            f"Canonical record ID does not match selected evidence {element_id}."
        )
    page_number = record.get("page_number")
    if (
        isinstance(page_number, bool)
        or not isinstance(page_number, int)
        or page_number < 1
    ):
        raise AnswerGenerationError(
            f"Canonical evidence {element_id} has invalid page metadata."
        )
    section = record.get("section") or record.get("chapter")
    if isinstance(section, str):
        if not section.strip():
            raise AnswerGenerationError(
                f"Canonical evidence {element_id} has no section metadata."
            )
    elif isinstance(section, dict):
        if not (
            str(section.get("number") or "").strip()
            or str(section.get("title") or "").strip()
        ):
            raise AnswerGenerationError(
                f"Canonical evidence {element_id} has no section metadata."
            )
    else:
        raise AnswerGenerationError(
            f"Canonical evidence {element_id} has no section metadata."
        )
    label = (
        record.get("label")
        or record.get("figure_label")
        or record.get("formula_label")
        or ""
    )
    return {
        "element_id": element_id,
        "type": _source_type(element_id, record),
        "section": section,
        "page_number": page_number,
        "label": str(label),
    }


def _display_source(source: dict[str, Any]) -> dict[str, Any]:
    section = source["section"]
    if isinstance(section, dict):
        section_text = " ".join(
            value
            for value in (
                str(section.get("number") or "").strip(),
                str(section.get("title") or "").strip(),
            )
            if value
        )
    else:
        section_text = section.strip()
    return {
        "section": section_text,
        "page": source["page_number"],
        "type": source["type"],
        "label": source["label"] or source["element_id"],
    }


def _validated_evidence_packet(
    assessment: dict[str, Any],
    canonical_elements: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    selected_ids = assessment.get("selected_evidence_ids")
    claims = assessment.get("supported_claims")
    assessment_sources = assessment.get("sources")
    if (
        not isinstance(selected_ids, list)
        or not selected_ids
        or any(not isinstance(item, str) or not item for item in selected_ids)
        or len(set(selected_ids)) != len(selected_ids)
    ):
        raise AnswerGenerationError(
            "A sufficient assessment must contain unique selected evidence IDs."
        )
    if not isinstance(claims, list) or not claims:
        raise AnswerGenerationError(
            "A sufficient assessment must contain supported evidence claims."
        )
    if not isinstance(assessment_sources, list):
        raise AnswerGenerationError(
            "A sufficient assessment must contain validated source metadata."
        )

    provided_sources: dict[str, dict[str, Any]] = {}
    for source in assessment_sources:
        if not isinstance(source, dict):
            raise AnswerGenerationError("Assessment source metadata must be objects.")
        element_id = source.get("element_id")
        if not isinstance(element_id, str) or element_id in provided_sources:
            raise AnswerGenerationError(
                "Assessment source metadata has a missing or duplicate element ID."
            )
        provided_sources[element_id] = source
    if set(provided_sources) != set(selected_ids):
        raise AnswerGenerationError(
            "Assessment source metadata does not exactly match selected evidence IDs."
        )

    source_map: dict[str, dict[str, Any]] = {}
    for element_id in selected_ids:
        record = canonical_elements.get(element_id)
        if not isinstance(record, dict):
            raise AnswerGenerationError(
                f"Selected evidence ID is absent from canonical store: {element_id}"
            )
        source = _canonical_source(element_id, record)
        assessed_source = provided_sources.get(element_id)
        if assessed_source is None or any(
            assessed_source.get(key) != source[key]
            for key in ("element_id", "type", "section", "page_number", "label")
        ):
            raise AnswerGenerationError(
                f"Assessment metadata does not match canonical evidence {element_id}."
            )
        source_map[element_id] = source

    packet_claims = []
    claim_source_ids: set[str] = set()
    for claim in claims:
        if not isinstance(claim, dict):
            raise AnswerGenerationError("Supported evidence claims must be objects.")
        question_part = claim.get("question_part")
        evidence_text = claim.get("evidence_text")
        evidence_ids = claim.get("evidence_ids")
        if (
            not isinstance(question_part, str)
            or not question_part.strip()
            or not isinstance(evidence_text, str)
            or not evidence_text.strip()
            or not isinstance(evidence_ids, list)
            or not evidence_ids
            or any(
                not isinstance(item, str) or item not in source_map
                for item in evidence_ids
            )
        ):
            raise AnswerGenerationError(
                "A supported claim has invalid text or unselected evidence IDs."
            )
        packet_claims.append(
            {
                "question_part": question_part,
                "evidence_text": evidence_text,
                "evidence_ids": list(dict.fromkeys(evidence_ids)),
            }
        )
        claim_source_ids.update(evidence_ids)
    if claim_source_ids != set(selected_ids):
        raise AnswerGenerationError(
            "Selected evidence IDs do not exactly match the supported claims."
        )

    packet = {
        "claims": packet_claims,
        "sources": [
            {
                **_display_source(source_map[element_id]),
                "element_id": element_id,
            }
            for element_id in selected_ids
        ],
    }
    return packet, source_map


def _request_chat_model(
    question: str,
    evidence_packet: dict[str, Any],
    base_url: str,
    model_name: str,
) -> str:
    payload = {
        "model": model_name,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Question:\n{question}\n\nValidated evidence packet:\n"
                    f"{json.dumps(evidence_packet, ensure_ascii=False)}\n\n"
                    "allowed_source_ids:\n"
                    f"{json.dumps([source['element_id'] for source in evidence_packet['sources']])}"
                ),
            },
        ],
    }
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            request,
            timeout=CHAT_TIMEOUT_SECONDS,
        ) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"Ollama returned HTTP {error.code} while generating an answer: {detail}"
        ) from error
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Ollama answer request failed: {error}") from error

    message = result.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise AnswerGenerationError("Ollama returned no answer content.")
    return content


def _parse_model_answer(
    response_text: str,
    allowed_source_ids: set[str],
    label_aliases: dict[str, list[str]],
) -> tuple[str, list[str]]:
    try:
        result = json.loads(response_text)
    except json.JSONDecodeError as error:
        raise AnswerGenerationError("Ollama answer content is not valid JSON.") from error
    if not isinstance(result, dict) or set(result) != {"answer", "source_ids"}:
        raise AnswerGenerationError(
            'Ollama answer must contain exactly "answer" and "source_ids".'
        )
    answer = result["answer"]
    source_ids = result["source_ids"]
    if not isinstance(answer, str) or not answer.strip():
        raise AnswerGenerationError("Ollama answer must be a non-empty string.")
    if not isinstance(source_ids, list) or any(
        not isinstance(item, str) for item in source_ids
    ):
        raise AnswerGenerationError("Ollama source_ids must be an array of strings.")
    if len(set(source_ids)) != len(source_ids):
        raise AnswerGenerationError("Ollama returned duplicate source IDs.")
    if answer.strip() == ABSTENTION_ANSWER:
        if source_ids:
            raise AnswerGenerationError(
                "An abstention answer must not cite any sources."
            )
        return ABSTENTION_ANSWER, []
    if not source_ids:
        raise AnswerGenerationError("A grounded answer must cite at least one source.")
    resolved_ids = []
    unresolved_references = []
    for source_id in source_ids:
        if source_id in allowed_source_ids:
            resolved_ids.append(source_id)
            continue
        matching_ids = label_aliases.get(source_id.casefold(), [])
        if len(matching_ids) == 1:
            resolved_ids.append(matching_ids[0])
        elif matching_ids:
            raise AnswerGenerationError(
                f"Ollama cited ambiguous source label {source_id!r}."
            )
        else:
            unresolved_references.append(source_id)
    if unresolved_references:
        raise AnswerGenerationError(
            "Ollama cited evidence IDs outside the validated packet: "
            + ", ".join(sorted(unresolved_references))
        )
    if len(set(resolved_ids)) != len(resolved_ids):
        raise AnswerGenerationError(
            "Ollama cited the same canonical source more than once."
        )
    return answer.strip(), resolved_ids


def answer_question(
    question: str,
    evidence_assessment: dict[str, Any],
    canonical_elements: dict[str, dict[str, Any]],
    base_url: str = DEFAULT_OLLAMA_URL,
    model_name: str = DEFAULT_CHAT_MODEL,
) -> dict[str, Any]:
    """Return a grounded answer using validated evidence or a safe abstention."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question text must not be empty.")
    if not isinstance(evidence_assessment, dict):
        raise ValueError("Evidence assessment must be an object.")
    if not isinstance(canonical_elements, dict):
        raise ValueError("Canonical elements must be an ID-to-record mapping.")
    if evidence_assessment.get("sufficient") is not True:
        return {"answer": ABSTENTION_ANSWER, "sources": []}

    packet, source_map = _validated_evidence_packet(
        evidence_assessment,
        canonical_elements,
    )
    if is_calculation_request(question):
        if not is_house_price_calculation(question):
            return {"answer": ABSTENTION_ANSWER, "sources": []}
        formula_record = canonical_elements.get(HOUSE_PRICE_FORMULA_ID)
        if (
            HOUSE_PRICE_FORMULA_ID not in source_map
            or not isinstance(formula_record, dict)
        ):
            return {"answer": ABSTENTION_ANSWER, "sources": []}
        try:
            calculation = calculate_house_price(question, formula_record)
        except CalculationInputError as error:
            calculation_sources = [
                _display_source(source_map[element_id])
                for element_id in (HOUSE_PRICE_FORMULA_ID,)
                if element_id in source_map
            ]
            return {"answer": str(error), "sources": calculation_sources}
        except UnsupportedCalculationError:
            return {"answer": ABSTENTION_ANSWER, "sources": []}

        if any(source_id not in source_map for source_id in calculation.source_ids):
            return {"answer": ABSTENTION_ANSWER, "sources": []}
        return {
            "answer": format_house_price_answer(calculation),
            "sources": [
                _display_source(source_map[source_id])
                for source_id in calculation.source_ids
            ],
        }

    if not base_url.strip() or not model_name.strip():
        raise ValueError("Ollama base URL and chat model must not be empty.")
    content = _request_chat_model(
        question,
        packet,
        base_url,
        model_name,
    )
    answer, source_ids = _parse_model_answer(
        content,
        set(source_map),
        {
            source["label"].casefold(): [
                element_id
                for element_id, candidate in source_map.items()
                if candidate["label"].casefold() == source["label"].casefold()
            ]
            for source in source_map.values()
            if source["label"]
        },
    )
    if answer == ABSTENTION_ANSWER:
        return {"answer": answer, "sources": []}
    return {
        "answer": answer,
        "sources": [_display_source(source_map[element_id]) for element_id in source_ids],
    }
