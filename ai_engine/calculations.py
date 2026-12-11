"""Reviewed deterministic calculations supported by the extracted book."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any


HOUSE_PRICE_FORMULA_ID = "formula-3.1.1"
HOUSE_PRICE_EXAMPLE_ID = "worked-example-reading-fitted-model"
_NUMBER = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_AREA_INPUT = re.compile(
    rf"(?P<value>{_NUMBER})\s*(?:m\s*(?:\^?\s*2|²)|square\s+(?:metres?|meters?))",
    re.IGNORECASE,
)
_AGE_INPUT = re.compile(rf"(?P<value>{_NUMBER})\s*(?:years?|yrs?)\s*(?:old)?", re.IGNORECASE)
_CALCULATION_INTENT = re.compile(
    r"\b(?:calculate|compute|estimate|predict|prediction|how much)\b",
    re.IGNORECASE,
)
_CALCULATION_EXPLANATION = re.compile(
    r"\b(?:what|which)\s+(?:does|do)\b.+"
    r"\b(?:calculate|compute|measure|represent)\s*[?.!]*$",
    re.IGNORECASE,
)
_SOURCE_LABEL = re.compile(
    r"\b(?:figure|table|formula)\s+\d+(?:\.\d+)+\b",
    re.IGNORECASE,
)
_VALUE_PATTERN = re.compile(r"\s*([+\-−–]?\d+(?:\.\d+)?)\s*(.*?)\s*")


class CalculationInputError(ValueError):
    """A supported calculation is missing a value or a required unit."""


class UnsupportedCalculationError(ValueError):
    """The canonical formula record does not support this reviewed calculation."""


@dataclass(frozen=True)
class HousePriceCalculation:
    formula_id: str
    formula_text: str
    intercept: Decimal
    area_weight: Decimal
    age_weight: Decimal
    area: Decimal
    age: Decimal
    value_in_thousands: Decimal
    value_in_dollars: Decimal
    source_ids: tuple[str, ...]


def is_house_price_calculation(question: str) -> bool:
    """Recognize the book's fitted house-price model, not arbitrary arithmetic."""
    has_house_and_price = bool(
        re.search(r"\bhouse\b", question, re.IGNORECASE)
        and re.search(r"\bprice\b", question, re.IGNORECASE)
    )
    if not has_house_and_price:
        return False
    return bool(
        _CALCULATION_INTENT.search(question)
        or (_AREA_INPUT.search(question) and _AGE_INPUT.search(question))
    )


def is_calculation_request(question: str) -> bool:
    """Identify calculation requests that must not be handed to free-form generation."""
    if is_house_price_calculation(question):
        return True
    if _CALCULATION_EXPLANATION.search(question.strip()):
        return False
    if _CALCULATION_INTENT.search(question):
        return True
    question_without_labels = _SOURCE_LABEL.sub(" ", question)
    has_numeric_input = bool(
        re.search(r"(?<![\w.])\d+(?:\.\d+)?", question_without_labels)
    )
    names_formula = bool(
        re.search(
            r"\b(?:sigmoid|bayes|accuracy|precision|recall|specificity|f1|"
            r"gradient descent)\b",
            question,
            re.IGNORECASE,
        )
    )
    return has_numeric_input and names_formula


def _decimal_input(matches: list[re.Match[str]], name: str, unit: str) -> Decimal:
    if not matches:
        raise CalculationInputError(f"Provide the house {name} in {unit}.")
    if len(matches) != 1:
        raise CalculationInputError(f"Provide exactly one house {name} in {unit}.")
    value = matches[0].group("value").replace(",", "")
    try:
        result = Decimal(value)
    except InvalidOperation as error:
        raise CalculationInputError(f"The house {name} is not a valid number.") from error
    if not result.is_finite() or result < 0:
        raise CalculationInputError(f"The house {name} must be a non-negative number.")
    return result


def _example_parameter(
    values: dict[str, str],
    label: str,
    required_unit: re.Pattern[str],
) -> Decimal:
    raw_value = values.get(label.casefold())
    if not isinstance(raw_value, str):
        raise UnsupportedCalculationError(
            f"The fitted-model example has no {label.lower()} value."
        )
    match = _VALUE_PATTERN.fullmatch(raw_value)
    if match is None or required_unit.search(match.group(2)) is None:
        raise UnsupportedCalculationError(
            f"The fitted-model example has an unsupported {label.lower()} value or unit."
        )
    numeric = match.group(1).replace("−", "-").replace("–", "-")
    try:
        result = Decimal(numeric)
    except InvalidOperation as error:
        raise UnsupportedCalculationError(
            f"The fitted-model example has an invalid {label.lower()} value."
        ) from error
    if not result.is_finite():
        raise UnsupportedCalculationError(
            f"The fitted-model example has a non-finite {label.lower()} value."
        )
    return result


def _validated_model_parameters(
    formula_record: dict[str, Any],
) -> tuple[Decimal, Decimal, Decimal, tuple[str, ...]]:
    if (
        formula_record.get("element_id") != HOUSE_PRICE_FORMULA_ID
        or formula_record.get("formula_text")
        != "predicted value = intercept + weight × feature"
        or formula_record.get("transcription_status") != "visually_verified"
        or formula_record.get("manual_review_required") is not False
    ):
        raise UnsupportedCalculationError(
            "The verified house-price formula is not available in the evidence."
        )

    definitions = formula_record.get("variable_definitions")
    if not isinstance(definitions, list):
        raise UnsupportedCalculationError("The formula has no variable definitions.")
    definition_symbols = {
        item.get("symbol", "").casefold()
        for item in definitions
        if isinstance(item, dict)
    }
    if not {"intercept", "weight", "feature"} <= definition_symbols:
        raise UnsupportedCalculationError(
            "The formula is missing required variable definitions."
        )

    assumptions = formula_record.get("conditions_assumptions")
    if not isinstance(assumptions, list) or not any(
        isinstance(item, dict)
        and "multiple features" in str(item.get("statement", "")).casefold()
        and "hyperplane" in str(item.get("statement", "")).casefold()
        for item in assumptions
    ):
        raise UnsupportedCalculationError(
            "The formula does not document its multi-feature extension."
        )

    examples = formula_record.get("worked_examples")
    if not isinstance(examples, list):
        raise UnsupportedCalculationError("The formula has no worked-example record.")
    example = next(
        (
            item
            for item in examples
            if isinstance(item, dict)
            and item.get("element_id") == HOUSE_PRICE_EXAMPLE_ID
        ),
        None,
    )
    if example is None:
        raise UnsupportedCalculationError(
            "The fitted house-price worked example is not available."
        )

    raw_values = example.get("values")
    if not isinstance(raw_values, list):
        raise UnsupportedCalculationError(
            "The fitted house-price example has no labeled values."
        )
    values = {
        str(item.get("label", "")).casefold(): str(item.get("value", ""))
        for item in raw_values
        if isinstance(item, dict)
    }
    intercept = _example_parameter(
        values,
        "Intercept",
        re.compile(r"\bthousand\s+dollars?\b", re.IGNORECASE),
    )
    area_weight = _example_parameter(
        values,
        "Area weight",
        re.compile(r"\bper\s+square\s+metre\b", re.IGNORECASE),
    )
    age_weight = _example_parameter(
        values,
        "Age weight",
        re.compile(r"\bper\s+year\b", re.IGNORECASE),
    )

    source_ids = example.get("source_element_ids")
    if (
        not isinstance(source_ids, list)
        or not source_ids
        or any(not isinstance(item, str) or not item for item in source_ids)
    ):
        raise UnsupportedCalculationError(
            "The worked example has no valid canonical source links."
        )
    return intercept, area_weight, age_weight, tuple(dict.fromkeys(source_ids))


def calculate_house_price(
    question: str,
    formula_record: dict[str, Any],
) -> HousePriceCalculation:
    """Apply the visually verified fitted model to explicit metric inputs."""
    if not is_house_price_calculation(question):
        raise UnsupportedCalculationError(
            "The question does not match the reviewed house-price calculation."
        )

    area = _decimal_input(
        list(_AREA_INPUT.finditer(question)),
        "area",
        "square metres",
    )
    age = _decimal_input(
        list(_AGE_INPUT.finditer(question)),
        "age",
        "years",
    )
    intercept, area_weight, age_weight, example_source_ids = (
        _validated_model_parameters(formula_record)
    )
    value_in_thousands = intercept + (area_weight * area) + (age_weight * age)
    value_in_dollars = value_in_thousands * Decimal(1000)
    formula_sources = formula_record.get("source_element_ids", [])
    if (
        not isinstance(formula_sources, list)
        or any(not isinstance(item, str) or not item for item in formula_sources)
    ):
        raise UnsupportedCalculationError(
            "The formula has no valid canonical source links."
        )

    return HousePriceCalculation(
        formula_id=HOUSE_PRICE_FORMULA_ID,
        formula_text=formula_record["formula_text"],
        intercept=intercept,
        area_weight=area_weight,
        age_weight=age_weight,
        area=area,
        age=age,
        value_in_thousands=value_in_thousands,
        value_in_dollars=value_in_dollars,
        source_ids=tuple(
            dict.fromkeys(
                [HOUSE_PRICE_FORMULA_ID, *formula_sources, *example_source_ids]
            )
        ),
    )


def format_decimal(value: Decimal) -> str:
    normalized = value.normalize()
    return format(normalized, "f")


def format_currency(value: Decimal) -> str:
    if value == value.to_integral_value():
        return f"${int(value):,}"
    return f"${format(value.normalize(), ',f')}"


def format_house_price_answer(calculation: HousePriceCalculation) -> str:
    age_operator = "−" if calculation.age_weight < 0 else "+"
    age_weight = abs(calculation.age_weight)
    substitution = (
        f"{format_decimal(calculation.intercept)} + "
        f"({format_decimal(calculation.area_weight)} × "
        f"{format_decimal(calculation.area)}) {age_operator} "
        f"({format_decimal(age_weight)} × {format_decimal(calculation.age)})"
    )
    return (
        f"Formula: {calculation.formula_text} "
        "(the book states that multiple features extend this form).\n"
        f"Substitution: {substitution} = "
        f"{format_decimal(calculation.value_in_thousands)} thousand dollars.\n"
        f"Result: {format_currency(calculation.value_in_dollars)}."
    )
