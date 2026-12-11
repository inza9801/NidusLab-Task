"""Reproducible 20-question evaluation for the local PDF chatbot."""

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_engine.hybrid_retrieval import retrieve_hybrid
from backend.service import load_question_answer_service


ABSTENTION = "I don't know. The provided book does not contain sufficient information to answer this."


CASES = [
    {"category": "text", "question": "What is supervised learning?", "expected_answer": "learning from labelled data", "expected_sources": ["1.3"]},
    {"category": "text", "question": "What is a feature in a dataset?", "expected_answer": "measurable property", "expected_sources": ["1.2"]},
    {"category": "text", "question": "What does gradient descent do?", "expected_answer": "minimizing an objective", "expected_sources": ["2.3"]},
    {"category": "text", "question": "What is overfitting?", "expected_answer": "training data", "expected_sources": ["3.3"]},
    {"category": "tables", "question": "What are the columns in Table 1.2.1?", "expected_answer": "Area Bedrooms Age Distance to centre Price", "expected_sources": ["1.2.1"]},
    {"category": "tables", "question": "What training signal is used by supervised learning according to Table 1.3.1?", "expected_answer": "Inputs with correct labels", "expected_sources": ["1.3.1"]},
    {"category": "tables", "question": "Which method in Table 2.3.1 uses a small batch and is standard for neural networks?", "expected_answer": "Mini-batch SGD", "expected_sources": ["2.3.1"]},
    {"category": "tables", "question": "What formula does Table 5.3.2 give for precision?", "expected_answer": "TP/(TP+FP)", "expected_sources": ["5.3.2"]},
    {"category": "figures", "question": "What sequence does Figure 1.5.1 show in the machine learning workflow?", "expected_answer": "Define problem Collect clean data Engineer features Train model", "expected_sources": ["1.5.1"]},
    {"category": "figures", "question": "What difference is shown between the Gaussian curves in Figure 2.2.1?", "expected_answer": "means spreads", "expected_sources": ["2.2.1"]},
    {"category": "figures", "question": "What does Figure 3.3.1 illustrate?", "expected_answer": "underfit overfit", "expected_sources": ["3.3.1"]},
    {"category": "figures", "question": "What does the scree plot in Figure 9.3.1 help decide?", "expected_answer": "principal components to retain", "expected_sources": ["9.3.1"]},
    {"category": "calculations", "question": "Calculate the house price for a 70 m2 house aged 5 years.", "expected_answer": "$179,500", "expected_sources": ["3.1.1"]},
    {"category": "calculations", "question": "Predict the house price for a 100 m2 house aged 20 years.", "expected_answer": "220", "expected_sources": ["3.1.1"]},
    {"category": "calculations", "question": "Calculate the house price for a 90 m2 house.", "expected_answer": "Provide the house age", "expected_sources": ["3.1.1"]},
    {"category": "calculations", "question": "Compute the area of a triangle with base 10 metres and height 5 metres.", "expected_answer": "I don't know", "expected_sources": []},
    {"category": "out-of-book", "question": "What is the capital of France?", "expected_answer": ABSTENTION, "expected_sources": []},
    {"category": "out-of-book", "question": "How do I train a quantum neural network on a 8-qubit computer?", "expected_answer": ABSTENTION, "expected_sources": []},
    {"category": "out-of-book", "question": "What is the ISBN of this book?", "expected_answer": ABSTENTION, "expected_sources": []},
    {"category": "out-of-book", "question": "What is today's weather in Dhaka?", "expected_answer": ABSTENTION, "expected_sources": []},
]


def normalized_answer_pass(actual: str, expected: str) -> bool:
    actual_fold = actual.casefold()
    if "/" in expected and "tp" in expected.casefold():
        compact_actual = re.sub(r"\s+", "", actual_fold)
        compact_expected = re.sub(r"\s+", "", expected.casefold())
        return compact_expected in compact_actual
    if expected == ABSTENTION:
        return actual.strip() == ABSTENTION
    if expected == "I don't know":
        return actual.startswith("I don't know")
    if expected == "Provide the house age":
        return "age" in actual_fold and ("provide" in actual_fold or "missing" in actual_fold)
    return all(fragment.casefold() in actual_fold for fragment in expected.split())


def source_matches(reference: str, source: dict) -> bool:
    label = source.get("label")
    section = source.get("section")
    if isinstance(label, str) and label.casefold() == reference.casefold():
        return True
    if isinstance(section, str):
        section_number = section.split(maxsplit=1)[0]
        return section_number.casefold() == reference.casefold()
    return False


def main() -> None:
    service = load_question_answer_service()
    rows = []
    retrieval_recalled = 0
    citation_correct = 0
    retrieval_case_count = 0
    answer_correct = 0
    abstention_correct = 0
    latencies = []

    try:
        for case in CASES:
            started = time.perf_counter()
            actual = service.ask(case["question"])
            latency_ms = round((time.perf_counter() - started) * 1000, 2)
            latencies.append(latency_ms)

            actual_answer = actual["answer"]
            actual_sources = actual["sources"]
            actual_labels = [source["label"] for source in actual_sources]

            candidates = retrieve_hybrid(
                vector_index=service.vector_index,
                bm25_index=service.bm25_index,
                query=case["question"],
                embedding_model=service.embedding_model,
                ollama_base_url=service.ollama_base_url,
            )
            retrieved_labels = []
            retrieved_sources = []
            for candidate in candidates[:5]:
                metadata = candidate.get("metadata", {})
                label = metadata.get("label")
                if isinstance(label, str):
                    retrieved_labels.append(label)
                retrieved_sources.append(metadata)
            recall_hit = None
            if case["expected_sources"]:
                retrieval_case_count += 1
                recall_hit = all(
                    any(source_matches(reference, source) for source in retrieved_sources)
                    for reference in case["expected_sources"]
                )
                retrieval_recalled += int(recall_hit)

            source_correct = (
                all(
                    any(source_matches(reference, source) for source in actual_sources)
                    for reference in case["expected_sources"]
                )
                if case["expected_sources"]
                else len(actual_sources) == 0
            )
            citation_correct += int(source_correct)
            answer_pass = normalized_answer_pass(actual_answer, case["expected_answer"])
            answer_correct += int(answer_pass)
            is_abstention_case = case["category"] == "out-of-book"
            abstention_pass = (
                actual_answer.strip() == ABSTENTION
                if is_abstention_case
                else None
            )
            if abstention_pass is True:
                abstention_correct += 1

            rows.append({
                "category": case["category"],
                "question": case["question"],
                "expected_answer": case["expected_answer"],
                "expected_source": case["expected_sources"],
                "actual_answer": actual_answer,
                "actual_source": actual_labels,
                "actual_sources": actual_sources,
                "source_correctness": source_correct,
                "answer_correctness": answer_pass,
                "abstention_correctness": abstention_pass,
                "pass_fail": "pass" if source_correct and answer_pass and (abstention_pass is not False) else "fail",
                "retrieved_top_5_labels": retrieved_labels,
                "retrieval_recall_at_5_hit": recall_hit,
                "latency_ms": latency_ms,
            })
    finally:
        service.close()

    count = len(rows)
    report = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "chat_model": service.chat_model if hasattr(service, "chat_model") else "qwen2.5:3b",
        "embedding_model": service.embedding_model,
        "case_count": count,
        "metrics": {
            "retrieval_recall_at_5": (
                retrieval_recalled / retrieval_case_count
                if retrieval_case_count
                else None
            ),
            "citation_accuracy": citation_correct / count if count else None,
            "answer_correctness": answer_correct / count if count else None,
            "abstention_correctness": abstention_correct / 4,
            "mean_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
            "p50_latency_ms": round(sorted(latencies)[len(latencies) // 2], 2) if latencies else None,
        },
        "metric_definitions": {
            "retrieval_recall_at_5": (
                "Fraction of cases with expected sources where all expected "
                "section/label references appear in the top five retrieved chunks."
            ),
            "citation_accuracy": (
                "Fraction of cases where each expected reference is covered by "
                "at least one returned source; cases expecting no source pass "
                "only when no source is returned. Extra sources are not penalized."
            ),
            "answer_correctness": (
                "Deterministic expected-fragment or exact-expression check; "
                "this is not a semantic human or LLM judge."
            ),
            "abstention_correctness": (
                "Fraction of the four out-of-book questions that receive the "
                "exact configured abstention response."
            ),
        },
        "results": rows,
    }
    output = Path("storage/evaluation_results.json")
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2))
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
