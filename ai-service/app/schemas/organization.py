from typing import Optional
from uuid import UUID
from pydantic import BaseModel
from .base import BaseEntitySchema
from .enums import UserStatus, OrganizationRole

class OrganizationSchema(BaseEntitySchema):
    id: UUID
    name: str
    slug: str
    description: Optional[str] = None

class UserSchema(BaseEntitySchema):
    id: UUID
    auth_provider_id: Optional[str] = None
    email: str
    name: Optional[str] = None
    avatar_url: Optional[str] = None
    status: UserStatus = UserStatus.ACTIVE

class OrganizationMemberSchema(BaseEntitySchema):
    id: UUID
    organization_id: UUID
    user_id: UUID
    role: OrganizationRole = OrganizationRole.MEMBER
