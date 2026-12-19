"""Bounded request and response shapes for document question answering."""

from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class HistoryTurn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=2000)


class QuestionRequest(BaseModel):
    document_id: UUID
    question: str = Field(min_length=1, max_length=1000)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=4)

    @field_validator("question")
    @classmethod
    def nonblank_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Question must not be blank.")
        return value


class QuestionResponse(BaseModel):
    document_id: str
    answer: str
    model: str
