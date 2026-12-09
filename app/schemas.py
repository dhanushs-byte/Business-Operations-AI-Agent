from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=2000)


class ReviewRequest(BaseModel):
    reviewer: str = Field(min_length=2, max_length=100)
    reason: str = Field(default="", max_length=500)