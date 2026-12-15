from pydantic import BaseModel


class MeaningHit(BaseModel):
    title: str
    score: float | None  # None means: the plain search answered, not the meaning search
