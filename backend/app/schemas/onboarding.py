from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Gender = Literal["male", "female", "other", "prefer_not_to_say"]


class BasicDetailsIn(BaseModel):
    date_of_birth: date
    gender: Gender

    @field_validator("date_of_birth")
    @classmethod
    def validate_date_of_birth(cls, value: date) -> date:
        today = date.today()
        if value > today:
            raise ValueError("Date of birth cannot be in the future")
        if value < date(1900, 1, 1):
            raise ValueError("Date of birth must be on or after 1900-01-01")
        return value


class BasicDetailsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date_of_birth: date
    gender: Gender
    completed: bool = True
