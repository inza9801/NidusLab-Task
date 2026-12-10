"""Pydantic schemas for the public HTTP contract."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Question must not be empty.")
        return normalized


class AskSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section: str = Field(min_length=1)
    page: int = Field(ge=1, strict=True)
    type: Literal["text", "table", "figure", "formula"]
    label: str = Field(min_length=1)

    @field_validator("section", "label")
    @classmethod
    def source_text_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Source section and label must not be empty.")
        return normalized


class AskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=1)
    sources: list[AskSource]

    @field_validator("answer")
    @classmethod
    def answer_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Answer must not be empty.")
        return normalized


class HealthResponse(BaseModel):
    status: Literal["ready"]
