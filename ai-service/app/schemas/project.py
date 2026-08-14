from typing import Optional
from uuid import UUID
from .base import BaseEntitySchema
from .enums import ProjectStatus

class ProjectSchema(BaseEntitySchema):
    id: UUID
    organization_id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    status: ProjectStatus = ProjectStatus.ACTIVE
