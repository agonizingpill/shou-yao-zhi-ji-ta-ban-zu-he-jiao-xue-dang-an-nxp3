from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class OpenExam(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    loom: Code


class SheetAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item: Code
    label: Code


class SubmitSheet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: Annotated[list[SheetAnswer], Field(min_length=1, max_length=200)]
