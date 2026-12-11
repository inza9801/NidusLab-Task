"""Deterministic evidence relevance and sufficiency checks."""

import re
from dataclasses import dataclass
from typing import Any

from ai_engine.calculations import HOUSE_PRICE_FORMULA_ID, is_house_price_calculation
from ai_engine.hybrid_retrieval import tokenize
from ai_engine.vector_index import chunk_metadata


LABEL_PATTERN = re.compile(
    r"\b(figure|table|formula)\s+(\d+(?:\.\d+)+)\b",
    re.IGNORECASE,
)
NUMBER_PATTERN = re.compile(
    r"(?<![\w.])\d+(?:\.\d+)*(?:%|[kKmM])?(?![\w.])"
)
ENTITY_PATTERN = re.compile(
    r"\b(?:[A-Z]{2,}[A-Z0-9]*|[A-Z]{1,3}\d+|k-NN)\b"
)
CONDITION_PATTERN = re.compile(
    r"\b(?:if|when|given|assuming)\s+(.+?)(?=,|;|\?|$)",
    re.IGNORECASE,
)
COMPARISON_PATTERNS = (
    re.compile(r"\bbetween\s+(.+?)\s+and\s+(.+?)(?:[?;]|$)", re.IGNORECASE),
    re.compile(
        r"\bcompare\s+(.+?)\s+(?:and|with|against|versus|vs\.?)\s+(.+?)(?:[?;]|$)",
        re.IGNORECASE,
    ),
    re.compile(r"\b(.+?)\s+(?:versus|vs\.?)\s+(.+?)(?:[?;]|$)", re.IGNORECASE),
)
PART_SEPARATOR = re.compile(
    r"\?\s+(?=(?:what|which|who|where|when|why|how)\b)|"
    r";\s*|,\s+and\s+(?=(?:what|which|who|where|when|why|how)\b)",
    re.IGNORECASE,
)
QUESTION_STOP_WORDS = frozenset(
    {
        "a",
        "about",
        "according",
        "assuming",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "based",
        "between",
        "by",
        "can",
        "compare",
        "could",
        "describe",
        "does",
        "do",
        "described",
        "method",
        "methods",
        "illustrate",
        "illustrates",
        "illustrated",
        "using",
        "used",
        "uses",
        "help",
        "helps",
        "helped",
        "decide",
        "decides",
        "shown",
        "listed",
        "difference",
        "differences",
        "calculate",
        "calculates",
        "calculation",
        "compute",
        "computes",
        "estimate",
        "estimates",
        "predict",
        "predicts",
        "prediction",
        "formula",
        "explain",
        "for",
        "from",
        "give",
        "given",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "me",
        "of",
        "on",
        "or",
        "please",
        "provide",
        "say",
        "show",
        "should",
        "tell",
        "the",
        "this",
        "to",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "versus",
        "vs",
        "was",
        "were",
        "will",
        "would",
    }
)


@dataclass(frozen=True)
class QuestionRequirements:
    text: str
    terms: frozenset[str]
    labels: tuple[tuple[str, str], ...]
    numbers: frozenset[str]
    entities: frozenset[str]
    conditions: tuple[frozenset[str], ...]
    comparison_sides: tuple[frozenset[str], ...]


@dataclass(frozen=True)
class CandidateEvidence:
    chunk_id: str
    chunk: dict[str, Any]
    metadata: dict[str, Any]
    tokens: frozenset[str]
    source_ids: tuple[str, ...]


def _key_terms(text: str) -> frozenset[str]:
    return frozenset(
        token
        for token in tokenize(text)
        if token not in QUESTION_STOP_WORDS
    )


def _question_parts(question: str) -> list[str]:
    parts = [part.strip() for part in PART_SEPARATOR.split(question) if part.strip()]
    return parts or [question.strip()]


def _requirements_for_part(text: str) -> QuestionRequirements:
    labels = tuple(
        (match.group(1).casefold(), match.group(2).casefold())
        for match in LABEL_PATTERN.finditer(text)
    )
    label_numbers = {number for _, number in labels}
    numbers = frozenset(
        match.group(0).casefold()
        for match in NUMBER_PATTERN.finditer(text)
        if match.group(0).casefold() not in label_numbers
    )
    terms = _key_terms(text)
    terms = frozenset(
        term
        for term in terms
        if term not in label_numbers and term not in numbers
    )
    entities = frozenset(
        match.group(0).casefold()
        for match in ENTITY_PATTERN.finditer(text)
        if match.group(0).casefold() not in QUESTION_STOP_WORDS
    )
    conditions = tuple(
        _key_terms(match.group(1))
        for match in CONDITION_PATTERN.finditer(text)
        if _key_terms(match.group(1))
    )

    comparison_sides: tuple[frozenset[str], ...] = ()
    for pattern in COMPARISON_PATTERNS:
        match = pattern.search(text)
        if match:
            comparison_sides = tuple(
                side_terms
                for side_terms in (_key_terms(match.group(1)), _key_terms(match.group(2)))
                if side_terms
            )
            break
    return QuestionRequirements(
        text=text,
        terms=terms,
        labels=labels,
        numbers=numbers,
        entities=entities,
        conditions=conditions,
        comparison_sides=comparison_sides,
    )


class EvidenceSufficiencyValidator:
    def __init__(
        self,
        chunks_document: dict[str, Any],
        canonical_elements: dict[str, dict[str, Any]],
    ) -> None:
        chunks = chunks_document.get("chunks")
        if not isinstance(chunks, list):
            raise ValueError("Retrieval chunks document has no chunks array.")
        self.chunks_by_id: dict[str, dict[str, Any]] = {}
        for chunk in chunks:
            chunk_id = chunk.get("element_id")
            if not isinstance(chunk_id, str) or not chunk_id:
                raise ValueError("Every retrieval chunk must have an element_id.")
            if chunk_id in self.chunks_by_id:
                raise ValueError(f"Duplicate retrieval chunk ID: {chunk_id}")
            self.chunks_by_id[chunk_id] = chunk
        self.page_count = chunks_document.get("page_count")
        self.canonical_elements = canonical_elements

    def _prepare_candidates(
        self,
        candidates: list[dict[str, Any]],
    ) -> list[CandidateEvidence]:
        prepared = []
        seen_ids = set()
        for position, candidate in enumerate(candidates, start=1):
            if not isinstance(candidate, dict):
                raise ValueError("Every hybrid candidate must be an object.")
            chunk_id = candidate.get("chunk_id")
            if not isinstance(chunk_id, str) or not chunk_id:
                raise ValueError("Every hybrid candidate must have a chunk_id.")
            if chunk_id in seen_ids:
                raise ValueError(f"Duplicate hybrid candidate ID: {chunk_id}")
            seen_ids.add(chunk_id)
            rank = candidate.get("rank", position)
            if isinstance(rank, bool) or not isinstance(rank, int) or rank < 1:
                raise ValueError(f"Hybrid candidate {chunk_id} has an invalid rank.")
            chunk = self.chunks_by_id.get(chunk_id)
            if chunk is None:
                raise KeyError(f"Hybrid candidate is absent from chunks.json: {chunk_id}")

            metadata = candidate.get("metadata")
            if not isinstance(metadata, dict):
                raise ValueError(f"Hybrid candidate {chunk_id} has no metadata.")
            document_id = metadata.get("document_id")
            if not isinstance(document_id, str) or not document_id:
                raise ValueError(f"Hybrid candidate {chunk_id} has no document_id.")
            if metadata != chunk_metadata(chunk, document_id):
                raise ValueError(f"Hybrid metadata does not match chunk {chunk_id}.")

            source_linkage = chunk.get("source_linkage", {})
            if not isinstance(source_linkage, dict):
                raise ValueError(f"Chunk {chunk_id} has invalid source linkage.")
            source_element_ids = source_linkage.get("source_element_ids", [])
            source_table_ids = source_linkage.get("source_table_ids", [])
            if not isinstance(source_element_ids, list) or not isinstance(
                source_table_ids, list
            ):
                raise ValueError(f"Chunk {chunk_id} has invalid canonical source lists.")
            source_ids = [
                *source_element_ids,
                *source_table_ids,
            ]
            if chunk_id in self.canonical_elements:
                source_ids.append(chunk_id)
            if any(not isinstance(source_id, str) or not source_id for source_id in source_ids):
                raise ValueError(f"Chunk {chunk_id} has invalid canonical source IDs.")
            source_ids = tuple(dict.fromkeys(source_ids))
            if not source_ids:
                raise ValueError(f"Chunk {chunk_id} has no canonical source linkage.")

            evidence_text = " ".join(
                (
                    chunk["content"],
                    metadata["type"],
                    metadata["section"],
                    metadata["label"],
                )
            )
            prepared.append(
                (
                    rank,
                    CandidateEvidence(
                        chunk_id=chunk_id,
                        chunk=chunk,
                        metadata=metadata,
                        tokens=frozenset(tokenize(evidence_text)),
                        source_ids=source_ids,
                    ),
                )
            )
        prepared.sort(key=lambda item: (item[0], item[1].chunk_id))
        return [item[1] for item in prepared]

    def _canonical_source(self, element_id: str) -> dict[str, Any]:
        record = self.canonical_elements.get(element_id)
        if record is None:
            raise KeyError(f"Selected evidence ID is absent from canonical store: {element_id}")
        if record.get("element_id") != element_id:
            raise ValueError(f"Canonical record ID does not match {element_id}.")

        page_number = record.get("page_number")
        if (
            isinstance(page_number, bool)
            or not isinstance(page_number, int)
            or page_number < 1
            or (isinstance(self.page_count, int) and page_number > self.page_count)
        ):
            raise ValueError(f"Canonical evidence {element_id} has invalid page metadata.")

        section = record.get("section") or record.get("chapter")
        if isinstance(section, str):
            has_section = bool(section.strip())
        elif isinstance(section, dict):
            has_section = bool(
                str(section.get("number") or "").strip()
                or str(section.get("title") or "").strip()
            )
        else:
            has_section = False
        if not has_section:
            raise ValueError(f"Canonical evidence {element_id} has no section context.")

        inferred_type = (
            "figure"
            if element_id.startswith("figure-")
            else "table"
            if element_id.startswith("table-")
            else "formula"
            if element_id.startswith(("formula-", "formula-set-"))
            else "text"
        )
        return {
            "element_id": element_id,
            "type": record.get("type", inferred_type),
            "section": section,
            "page_number": page_number,
            "label": (
                record.get("label")
                or record.get("figure_label")
                or record.get("formula_label")
                or ""
            ),
        }

    @staticmethod
    def _candidate_matches_label(
        candidate: CandidateEvidence,
        label: tuple[str, str],
    ) -> bool:
        label_type, label_number = label
        return (
            candidate.metadata["type"] == label_type
            and candidate.metadata["label"].casefold() == label_number
        )

    def _assess_part(
        self,
        requirements: QuestionRequirements,
        candidates: list[CandidateEvidence],
    ) -> tuple[bool, list[CandidateEvidence], list[str]]:
        evidence_terms = set().union(*(candidate.tokens for candidate in candidates))
        missing: list[str] = []
        house_price_calculation = is_house_price_calculation(requirements.text)
        required_terms = requirements.terms
        if house_price_calculation:
            normalized_terms = set(required_terms)
            if "house-price" in normalized_terms:
                normalized_terms.remove("house-price")
                normalized_terms.update(("house", "price"))
            required_terms = frozenset(
                normalized_terms - {"m2", "m^2", "m²", "old", "aged"}
            )

        missing_labels = [
            f"{label_type} {label_number}"
            for label_type, label_number in requirements.labels
            if not any(
                self._candidate_matches_label(candidate, (label_type, label_number))
                for candidate in candidates
            )
        ]
        if missing_labels:
            missing.append(
                "Requested labels not found in candidate evidence: "
                + ", ".join(missing_labels)
                + "."
            )

        # These values are inputs to the reviewed calculator, not facts the book
        # needs to repeat. The calculator separately checks their units and mapping.
        required_numbers = (
            frozenset()
            if house_price_calculation
            else requirements.numbers
        )
        missing_numbers = sorted(required_numbers - evidence_terms)
        if missing_numbers:
            missing.append(
                "Requested numeric values not present in evidence: "
                + ", ".join(missing_numbers)
                + "."
            )

        house_price_formula = next(
            (
                candidate
                for candidate in candidates
                if candidate.chunk_id == HOUSE_PRICE_FORMULA_ID
                and candidate.metadata["type"] == "formula"
                and candidate.metadata["label"] == "3.1.1"
            ),
            None,
        )
        if house_price_calculation and house_price_formula is None:
            missing.append(
                "The verified house-price formula and worked example were not retrieved."
            )

        missing_entities = sorted(requirements.entities - evidence_terms)
        if missing_entities:
            missing.append(
                "Requested entities not present in evidence: "
                + ", ".join(missing_entities)
                + "."
            )

        for condition in requirements.conditions:
            absent = sorted(condition - evidence_terms)
            if absent:
                missing.append(
                    "Condition terms not supported by evidence: "
                    + ", ".join(absent)
                    + "."
                )

        for side in requirements.comparison_sides:
            absent = sorted(side - evidence_terms)
            if absent:
                missing.append(
                    "Comparison side not fully represented in evidence: "
                    + ", ".join(absent)
                    + "."
                )

        missing_terms = sorted(required_terms - evidence_terms)
        if missing_terms:
            missing.append(
                "Question-specific terms not present in evidence: "
                + ", ".join(missing_terms)
                + "."
            )
        if not required_terms:
            if not requirements.labels and not requirements.numbers:
                missing.append(
                    "The question has no identifiable label, numeric value, or content term."
                )

        if missing:
            return False, [], missing

        selected = []
        covered_terms: set[str] = set()
        covered_numbers: set[str] = set()
        covered_labels: set[tuple[str, str]] = set()
        for candidate in candidates:
            new_terms = required_terms & candidate.tokens - covered_terms
            new_numbers = required_numbers & candidate.tokens - covered_numbers
            new_labels = {
                label
                for label in requirements.labels
                if label not in covered_labels
                and self._candidate_matches_label(candidate, label)
            }
            if new_terms or new_numbers or new_labels:
                selected.append(candidate)
                covered_terms.update(new_terms)
                covered_numbers.update(new_numbers)
                covered_labels.update(new_labels)
            if (
                required_terms <= covered_terms
                and required_numbers <= covered_numbers
                and set(requirements.labels) <= covered_labels
            ):
                break
        if house_price_calculation and house_price_formula not in selected:
            selected.append(house_price_formula)
        if not selected:
            return False, [], ["No candidate was selected as supporting evidence."]
        return True, selected, []

    def assess(
        self,
        question: str,
        candidates: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not question.strip():
            raise ValueError("Question text must not be empty.")
        if not isinstance(candidates, list):
            raise ValueError("Hybrid candidates must be a list.")
        prepared = self._prepare_candidates(candidates)
        supported_claims = []
        missing_information = []
        selected_ids = []
        source_records: dict[str, dict[str, Any]] = {}
        parts = [
            _requirements_for_part(part)
            for part in _question_parts(question)
        ]

        for requirements in parts:
            supported, selected, missing = self._assess_part(
                requirements,
                prepared,
            )
            if not supported:
                missing_information.extend(
                    f"{requirements.text}: {detail}" for detail in missing
                )
                continue

            for candidate in selected:
                evidence_ids = []
                for source_id in candidate.source_ids:
                    if source_id not in source_records:
                        source_records[source_id] = self._canonical_source(source_id)
                    evidence_ids.append(source_id)
                evidence_ids = list(dict.fromkeys(evidence_ids))
                supported_claims.append(
                    {
                        "question_part": requirements.text,
                        "evidence_text": candidate.chunk["content"],
                        "evidence_ids": evidence_ids,
                    }
                )
                for source_id in evidence_ids:
                    if source_id not in selected_ids:
                        selected_ids.append(source_id)

        return {
            "sufficient": bool(parts) and not missing_information,
            "supported_claims": supported_claims,
            "missing_information": missing_information,
            "selected_evidence_ids": selected_ids,
            "sources": list(source_records.values()),
        }
