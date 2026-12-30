from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    card_no: str = Field(min_length=1, max_length=64)
    pin: str = Field(min_length=1, max_length=128)


class LoanCreateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    book_id: StrictInt = Field(ge=1)
    reader_id: StrictInt | None = Field(default=None, ge=1)


class SwitchRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    mode: Literal["legacy", "dual", "new"]


class ReaderImportRow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    card_no: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    reader_type: Literal["student", "faculty", "staff", "public"]
    pin: str = Field(min_length=1, max_length=128)
    id: StrictInt | None = Field(default=None, ge=1)


class ReaderImportRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    batch_id: str = Field(min_length=1, max_length=128)
    readers: list[ReaderImportRow] = Field(min_length=1)
