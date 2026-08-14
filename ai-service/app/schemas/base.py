from datetime import datetime, timezone
from pydantic import BaseModel, Field

class BaseCreatedEntitySchema(BaseModel):
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class BaseEntitySchema(BaseCreatedEntitySchema):
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
