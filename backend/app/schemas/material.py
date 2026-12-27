from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    title: str
    description: str
    topic: str
    original_filename: str
    content_type: str
    size_bytes: int
    created_at: datetime
