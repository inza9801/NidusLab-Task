"""Create canonical formula and worked-example records from reviewed PDF extracts."""

import argparse
import json
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CANONICAL_PATH = PROJECT_ROOT / "storage" / "extracted" / "canonical_text.json"
DEFAULT_TABLES_PATH = (
    PROJECT_ROOT / "storage" / "extracted" / "tables" / "table_elements.json"
)
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "storage" / "extracted" / "formulas"


WORKED_EXAMPLE_SPECS = [
    {
        "element_id": "worked-example-medical-test",
        "title_id": "p0011-e0009",
        "body_id": "p0011-e0010",
        "title": "A medical test",
        "values": [
            {"label": "Disease prevalence", "value": "1%"},
            {"label": "Test sensitivity", "value": "95%"},
            {"label": "False-positive rate", "value": "5%"},
            {"label": "Population", "value": "10,000 people"},
            {"label": "Ill people", "value": "about 100"},
            {"label": "True positives", "value": "95"},
            {"label": "Healthy people", "value": "9,900"},
            {"label": "False positives", "value": "about 495"},
            {"label": "Positive results", "value": "590"},
            {"label": "True cases among positive results", "value": "about 16%"},
        ],
        "formula_ids": ["formula-2.2.1"],
    },
    {
        "element_id": "worked-example-reading-fitted-model",
        "title_id": "p0016-e0011",
        "body_id": "p0016-e0012",
        "title": "Reading a fitted model",
        "values": [
            {"label": "Intercept", "value": "40 thousand dollars"},
            {"label": "Area weight", "value": "2.1 per square metre"},
            {"label": "Age weight", "value": "−1.5 per year"},
            {"label": "House area", "value": "100 m²"},
            {"label": "House age", "value": "20 years"},
            {"label": "Predicted price", "value": "220 thousand dollars"},
            {"label": "Actual sale price", "value": "235 thousand dollars"},
            {"label": "Residual", "value": "+15 thousand dollars"},
        ],
        "formula_ids": ["formula-3.1.1"],
    },
    {
        "element_id": "worked-example-credit-model",
        "title_id": "p0021-e0029",
        "body_id": "p0021-e0030",
        "title": "Interpreting a credit model",
        "values": [
            {"label": "Late-payment weight", "value": "0.4"},
            {"label": "Odds multiplier per additional late payment", "value": "about 1.5"},
            {"label": "Current-employer-years weight", "value": "−0.7"},
            {"label": "Odds effect per additional employer year", "value": "halves the odds"},
        ],
        "formula_ids": ["formula-4.1.1"],
    },
    {
        "element_id": "worked-example-softmax-scores",
        "title_id": "p0022-e0003",
        "body_id": "p0022-e0004",
        "title": "From scores to probabilities",
        "values": [
            {"label": "Cat score", "value": "2.0"},
            {"label": "Dog score", "value": "1.0"},
            {"label": "Rabbit score", "value": "0.1"},
            {"label": "Cat probability", "value": "about 66%"},
            {"label": "Dog probability", "value": "about 24%"},
            {"label": "Rabbit probability", "value": "about 10%"},
        ],
        "formula_ids": [],
    },
    {
        "element_id": "worked-example-classification-metrics",
        "title_id": "p0026-e0008",
        "body_id": "p0026-e0009",
        "title": "Why accuracy can mislead",
        "values": [
            {"label": "Transactions", "value": "10,000"},
            {"label": "Fraudulent transactions", "value": "100"},
            {"label": "Transactions flagged", "value": "120"},
            {"label": "Flagged transactions that were fraudulent", "value": "80"},
            {"label": "Accuracy", "value": "99.4%"},
            {"label": "Precision", "value": "67%"},
            {"label": "Recall", "value": "80%"},
            {"label": "F1 score", "value": "about 73%"},
            {"label": "Accuracy when never flagging", "value": "99.0%"},
            {"label": "Recall when never flagging", "value": "0%"},
        ],
        "formula_ids": ["formula-set-5.3.2"],
    },
    {
        "element_id": "worked-example-knn-customer",
        "title_id": "p0030-e0006",
        "body_id": "p0030-e0007",
        "title": "Classifying a new customer",
        "values": [
            {"label": "Neighbours (k)", "value": "5"},
            {"label": "Repaid neighbours", "value": "4"},
            {"label": "Defaulted neighbours", "value": "1"},
            {"label": "Vote fraction", "value": "4/5, or 80%"},
        ],
        "formula_ids": [],
    },
    {
        "element_id": "worked-example-naive-bayes-message",
        "title_id": "p0031-e0005",
        "body_id": "p0031-e0006",
        "title": "Filtering a message",
        "values": [
            {"label": "Spam prior", "value": "40%"},
            {"label": "Relative likelihood after word evidence", "value": "spam roughly four times more probable"},
            {"label": "Spam posterior probability", "value": "about 80%"},
        ],
        "formula_ids": ["formula-2.2.1"],
    },
    {
        "element_id": "worked-example-neural-network-step",
        "title_id": "p0040-e0009",
        "body_id": "p0040-e0010",
        "title": "One training step in words",
        "values": [
            {"label": "Predicted house price", "value": "$250,000"},
            {"label": "Sale price", "value": "$230,000"},
            {"label": "Loss error", "value": "$20,000"},
        ],
        "formula_ids": [],
    },
    {
        "element_id": "worked-example-customer-segmentation",
        "title_id": "p0044-e0002",
        "body_id": "p0044-e0003",
        "title": "Segmenting customers",
        "values": [
            {"label": "Number of clusters", "value": "3"},
            {"label": "Segments", "value": "frequent high spenders; occasional high spenders; frequent low spenders"},
        ],
        "formula_ids": [],
    },
    {
        "element_id": "worked-example-pca-images",
        "title_id": "p0045-e0025",
        "body_id": "p0045-e0026",
        "title": "Compressing images",
        "values": [
            {"label": "Raw pixel values", "value": "64"},
            {"label": "Principal components", "value": "about 20"},
            {"label": "Variation accounted for", "value": "90%"},
            {"label": "Data reduction", "value": "two-thirds"},
        ],
        "formula_ids": [],
    },
]


FORMULA_SPECS = [
    {
        "element_id": "formula-2.2.1",
        "formula_label": "2.2.1",
        "formula_text": (
            "P(hypothesis | evidence) = "
            "[P(evidence | hypothesis) × P(hypothesis)] / P(evidence)"
        ),
        "source_element_ids": ["p0011-e0007", "p0011-e0008"],
        "supporting_source_element_ids": ["p0011-e0006"],
        "variable_definitions": [
            {
                "symbol": "P(hypothesis | evidence)",
                "definition": "Posterior: probability of a hypothesis after seeing evidence.",
                "source_element_ids": ["p0011-e0006"],
            },
            {
                "symbol": "P(evidence | hypothesis)",
                "definition": "Likelihood: probability of the evidence under that hypothesis.",
                "source_element_ids": ["p0011-e0006"],
            },
            {
                "symbol": "P(hypothesis)",
                "definition": "Prior: probability of the hypothesis before seeing the evidence.",
                "source_element_ids": ["p0011-e0006"],
            },
            {
                "symbol": "P(evidence)",
                "definition": "Probability of the evidence; the source equation places it in the denominator.",
                "source_element_ids": ["p0011-e0006", "p0011-e0008"],
            },
        ],
        "conditions_assumptions": [
            {
                "statement": "The theorem updates a belief using new evidence.",
                "source_element_ids": ["p0011-e0006"],
            }
        ],
    },
    {
        "element_id": "formula-2.3.1",
        "formula_label": "2.3.1",
        "formula_text": "new weights = old weights − learning rate × gradient",
        "source_element_ids": ["p0013-e0003"],
        "supporting_source_element_ids": ["p0013-e0002", "p0013-e0004"],
        "variable_definitions": [
            {
                "symbol": "new weights",
                "definition": "Weights after taking the update step.",
                "source_element_ids": ["p0013-e0003"],
            },
            {
                "symbol": "old weights",
                "definition": "Weights before taking the update step.",
                "source_element_ids": ["p0013-e0003"],
            },
            {
                "symbol": "learning rate",
                "definition": "Hyperparameter setting the size of each gradient-descent step.",
                "source_element_ids": ["p0013-e0004"],
            },
            {
                "symbol": "gradient",
                "definition": "The update moves opposite to the gradient when minimizing the objective.",
                "source_element_ids": ["p0013-e0002"],
            },
        ],
        "conditions_assumptions": [
            {
                "statement": "Gradient descent minimizes an objective by iterative steps opposite to the gradient.",
                "source_element_ids": ["p0013-e0002"],
            },
            {
                "statement": "A learning rate that is too large can overshoot the minimum; one that is too small makes training slow.",
                "source_element_ids": ["p0013-e0004"],
            },
        ],
    },
    {
        "element_id": "formula-3.1.1",
        "formula_label": "3.1.1",
        "formula_text": "predicted value = intercept + weight × feature",
        "source_element_ids": ["p0015-e0007"],
        "supporting_source_element_ids": [
            "p0015-e0003",
            "p0015-e0004",
            "p0015-e0005",
            "p0015-e0008",
        ],
        "variable_definitions": [
            {
                "symbol": "predicted value",
                "definition": "The continuous target predicted by the model.",
                "source_element_ids": ["p0015-e0003"],
            },
            {
                "symbol": "intercept",
                "definition": "The constant prediction when every feature is zero.",
                "source_element_ids": ["p0015-e0005"],
            },
            {
                "symbol": "weight",
                "definition": "Learned change in prediction per one-unit feature increase, holding other features fixed.",
                "source_element_ids": ["p0015-e0004"],
            },
            {
                "symbol": "feature",
                "definition": "Input variable multiplied by its learned weight.",
                "source_element_ids": ["p0015-e0003", "p0015-e0007"],
            },
        ],
        "conditions_assumptions": [
            {
                "statement": "The displayed equation is the single-feature form; multiple features extend it to a plane or hyperplane.",
                "source_element_ids": ["p0015-e0006", "p0015-e0008"],
            }
        ],
    },
    {
        "element_id": "formula-4.1.1",
        "formula_label": "4.1.1",
        "formula_text": "sigmoid(z) = 1 / (1 + e^(−z))",
        "source_element_ids": ["p0020-e0007"],
        "supporting_source_element_ids": ["p0020-e0005", "p0020-e0006", "p0020-e0008"],
        "variable_definitions": [
            {
                "symbol": "z",
                "definition": "Real-valued score; logistic regression passes its weighted feature sum through the sigmoid.",
                "source_element_ids": ["p0020-e0005", "p0020-e0006"],
            },
            {
                "symbol": "sigmoid(z)",
                "definition": "Value strictly between 0 and 1; in logistic regression it gives the positive-class probability.",
                "source_element_ids": ["p0020-e0005", "p0020-e0006"],
            },
            {
                "symbol": "e",
                "definition": "The exponential base shown in the displayed equation.",
                "source_element_ids": ["p0020-e0007"],
            },
        ],
        "conditions_assumptions": [
            {
                "statement": "The sigmoid maps any real score to a value strictly between 0 and 1; a zero score maps to one half.",
                "source_element_ids": ["p0020-e0006"],
            },
            {
                "statement": "The weighted score is the log-odds of the positive class in logistic regression.",
                "source_element_ids": ["p0020-e0008"],
            },
        ],
    },
]


def bbox_union(records: list[dict[str, Any]]) -> list[float] | None:
    boxes = [record["bbox"] for record in records if record.get("bbox")]
    if not boxes:
        return None
    return [
        round(min(box[0] for box in boxes), 2),
        round(min(box[1] for box in boxes), 2),
        round(max(box[2] for box in boxes), 2),
        round(max(box[3] for box in boxes), 2),
    ]


def index_text_elements(canonical: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        record["element_id"]: record
        for page in canonical["pages"]
        for record in page["elements"] + page.get("non_text_candidates", [])
    }


def required_record(
    records: dict[str, dict[str, Any]], element_id: str
) -> dict[str, Any]:
    if element_id not in records:
        raise ValueError(f"Required source element is missing: {element_id}")
    return records[element_id]


def make_worked_example(
    spec: dict[str, Any], records: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    title = required_record(records, spec["title_id"])
    body = required_record(records, spec["body_id"])
    if title["page_number"] != body["page_number"]:
        raise ValueError(f"Worked-example source elements span pages: {spec['element_id']}")

    return {
        "element_id": spec["element_id"],
        "title": spec["title"],
        "text": " ".join(body["text"].split()),
        "values": spec["values"],
        "chapter": body.get("chapter"),
        "section": body.get("section"),
        "subsection": body.get("subsection"),
        "page_number": body["page_number"],
        "bbox": bbox_union([title, body]),
        "source_element_ids": [title["element_id"], body["element_id"]],
        "related_formula_ids": spec["formula_ids"],
        "formula_status": (
            "linked_to_source_formula"
            if spec["formula_ids"]
            else "no_formula_printed_in_example"
        ),
    }


def make_formula_element(
    spec: dict[str, Any],
    records: dict[str, dict[str, Any]],
    worked_examples: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    sources = [required_record(records, item) for item in spec["source_element_ids"]]
    page_numbers = {record["page_number"] for record in sources}
    if len(page_numbers) != 1:
        raise ValueError(f"Formula source elements span pages: {spec['element_id']}")

    context_source = sources[0]
    definitions = []
    for definition in spec["variable_definitions"]:
        for source_id in definition["source_element_ids"]:
            required_record(records, source_id)
        definitions.append(definition)
    for source_id in spec["supporting_source_element_ids"]:
        required_record(records, source_id)
    conditions = []
    for condition in spec["conditions_assumptions"]:
        for source_id in condition["source_element_ids"]:
            required_record(records, source_id)
        conditions.append(condition)

    linked_examples = [
        worked_examples[example["element_id"]]
        for example in WORKED_EXAMPLE_SPECS
        if spec["element_id"] in example["formula_ids"]
    ]
    return {
        "element_id": spec["element_id"],
        "formula_label": spec["formula_label"],
        "formula_text": spec["formula_text"],
        "formula_kind": "equation",
        "transcription_status": "visually_verified",
        "manual_review_required": False,
        "chapter": context_source.get("chapter"),
        "section": context_source.get("section"),
        "subsection": context_source.get("subsection"),
        "page_number": context_source["page_number"],
        "bbox": bbox_union(sources),
        "source_element_ids": spec["source_element_ids"],
        "supporting_source_element_ids": spec["supporting_source_element_ids"],
        "variable_definitions": definitions,
        "conditions_assumptions": conditions,
        "worked_examples": linked_examples,
    }


def make_metrics_formula(
    table: dict[str, Any],
    confusion_table: dict[str, Any],
    records: dict[str, dict[str, Any]],
    worked_examples: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if table["page_number"] != 26 or confusion_table["page_number"] != 25:
        raise ValueError("Classification metric source pages do not match the reviewed PDF.")

    rows = table["rows"]
    if not rows or rows[0] != table["headers"]:
        raise ValueError("Classification-measure table header does not match its first row.")
    measures = [
        {"measure": row[0], "calculation": row[1], "question_answered": row[2]}
        for row in rows[1:]
    ]
    expected_measures = ["Accuracy", "Precision", "Recall", "Specificity", "F1 score"]
    if [measure["measure"] for measure in measures] != expected_measures:
        raise ValueError("Classification-measure table rows are incomplete or out of order.")

    confusion_table_id = confusion_table["element_id"]
    example = worked_examples["worked-example-classification-metrics"]
    return {
        "element_id": "formula-set-5.3.2",
        "formula_label": "5.3.2",
        "formula_text": "\n".join(
            f"{item['measure']}: {item['calculation']}" for item in measures
        ),
        "formula_kind": "table_calculations",
        "transcription_status": "visually_reviewed_table",
        "manual_review_required": False,
        "chapter": table.get("chapter"),
        "section": table.get("section"),
        "subsection": table.get("subsection"),
        "page_number": table["page_number"],
        "bbox": table.get("bbox"),
        "source_element_ids": [],
        "supporting_source_element_ids": [],
        "source_table_ids": [table["element_id"]],
        "supporting_source_table_ids": [confusion_table_id],
        "source_table": {
            "element_id": table["element_id"],
            "label": table["label"],
            "caption": table["caption"],
            "headers": table["headers"],
            "rows": table["rows"],
        },
        "supporting_source_table": {
            "element_id": confusion_table_id,
            "label": confusion_table["label"],
            "caption": confusion_table["caption"],
            "headers": confusion_table["headers"],
            "rows": confusion_table["rows"],
        },
        "variable_definitions": [
            {
                "symbol": "TP",
                "definition": "True positive: positive case correctly identified.",
                "source_table_ids": [confusion_table_id],
            },
            {
                "symbol": "FN",
                "definition": "False negative: positive case not identified.",
                "source_table_ids": [confusion_table_id],
            },
            {
                "symbol": "FP",
                "definition": "False positive: negative case incorrectly identified as positive.",
                "source_table_ids": [confusion_table_id],
            },
            {
                "symbol": "TN",
                "definition": "True negative: negative case correctly identified.",
                "source_table_ids": [confusion_table_id],
            },
            {
                "symbol": "all",
                "definition": "The table uses 'all' for the total cases; it does not expand the term in the calculation cell.",
                "source_table_ids": [table["element_id"]],
            },
        ],
        "conditions_assumptions": [
            {
                "statement": "The measures are derived from the binary confusion matrix.",
                "source_table_ids": [confusion_table_id, table["element_id"]],
            },
            {
                "statement": "F1 is given as the harmonic mean of precision and recall; no expanded algebraic form is supplied here.",
                "source_table_ids": [table["element_id"]],
            },
        ],
        "worked_examples": [example],
    }


def build_records(
    canonical: dict[str, Any], table_document: dict[str, Any]
) -> dict[str, Any]:
    records = index_text_elements(canonical)
    worked_examples = {
        spec["element_id"]: make_worked_example(spec, records)
        for spec in WORKED_EXAMPLE_SPECS
    }
    formulas = [
        make_formula_element(spec, records, worked_examples)
        for spec in FORMULA_SPECS
    ]
    tables = {table["element_id"]: table for table in table_document["tables"]}
    metrics_table = tables.get("table-5.3.2")
    confusion_table = tables.get("table-5.3.1")
    if metrics_table is None or confusion_table is None:
        raise ValueError("Required classification tables 5.3.1 and 5.3.2 are missing.")
    formulas.append(
        make_metrics_formula(metrics_table, confusion_table, records, worked_examples)
    )
    linked_ids = {
        example_id
        for spec in WORKED_EXAMPLE_SPECS
        for example_id in [spec["element_id"]]
        if spec["formula_ids"]
    }
    standalone_examples = [
        example
        for example_id, example in worked_examples.items()
        if example_id not in linked_ids
    ]
    return {
        "schema_version": 1,
        "source_pdf": canonical["source_pdf"],
        "source_canonical_json": str(DEFAULT_CANONICAL_PATH),
        "source_tables_json": str(DEFAULT_TABLES_PATH),
        "page_count": canonical["page_count"],
        "formula_count": len(formulas),
        "worked_example_count": len(worked_examples),
        "formula_elements": formulas,
        "standalone_worked_examples": standalone_examples,
        "limitations": [
            "Formula records cover the visually reviewed numbered equations and classification calculations in Table 5.3.2.",
            "Worked examples are source transcriptions; no unprinted formula is inferred for an example.",
            "The page 26 worked example is read from canonical non-text candidates because it is categorized there as ruled-table content.",
        ],
    }


def build_report_markdown(data: dict[str, Any]) -> str:
    lines = [
        "# Formula and worked-example extraction report",
        "",
        f"- PDF pages in source: {data['page_count']}",
        f"- Formula records: {data['formula_count']}",
        f"- Worked examples: {data['worked_example_count']}",
        "",
        "## Formulas",
        "",
        "| Label | Page | Section | Formula | Example count | Review |",
        "| --- | ---: | --- | --- | ---: | --- |",
    ]
    for formula in data["formula_elements"]:
        section = formula.get("section") or {}
        section_label = " ".join(
            part for part in [section.get("number"), section.get("title")] if part
        )
        formula_text = formula["formula_text"].replace("\n", "<br>").replace("|", r"\|")
        lines.append(
            f"| {formula['formula_label']} | {formula['page_number']} | {section_label} | "
            f"{formula_text} | {len(formula['worked_examples'])} | "
            f"{formula['transcription_status']} |"
        )
    lines.extend(["", "## Worked examples", "", "| Title | Page | Related formula |", "| --- | ---: | --- |"])
    for formula in data["formula_elements"]:
        for example in formula["worked_examples"]:
            lines.append(
                f"| {example['title']} | {example['page_number']} | {formula['formula_label']} |"
            )
    for example in data["standalone_worked_examples"]:
        lines.append(f"| {example['title']} | {example['page_number']} | None printed |")
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {limitation}" for limitation in data["limitations"])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build formula and worked-example records from reviewed PDF extracts."
    )
    parser.add_argument(
        "--canonical-json",
        type=Path,
        default=DEFAULT_CANONICAL_PATH,
        help=f"Canonical text JSON (default: {DEFAULT_CANONICAL_PATH}).",
    )
    parser.add_argument(
        "--tables-json",
        type=Path,
        default=DEFAULT_TABLES_PATH,
        help=f"Canonical table JSON (default: {DEFAULT_TABLES_PATH}).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR}).",
    )
    args = parser.parse_args()
    canonical_path = args.canonical_json.resolve()
    tables_path = args.tables_json.resolve()
    for input_path in (canonical_path, tables_path):
        if not input_path.is_file():
            parser.error(f"Required extraction input does not exist: {input_path}")

    canonical = json.loads(canonical_path.read_text(encoding="utf-8"))
    table_document = json.loads(tables_path.read_text(encoding="utf-8"))
    output = build_records(canonical, table_document)
    output["source_canonical_json"] = str(canonical_path)
    output["source_tables_json"] = str(tables_path)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "formula_elements.json"
    report_path = args.output_dir / "formula_extraction_report.md"
    json_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report_path.write_text(build_report_markdown(output), encoding="utf-8")
    print(f"Formula records: {output['formula_count']}")
    print(f"Worked examples: {output['worked_example_count']}")
    print(f"JSON: {json_path}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
