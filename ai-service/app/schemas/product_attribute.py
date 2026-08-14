from typing import Any, Optional
from uuid import UUID
from .base import BaseEntitySchema
from .enums import AttributeStatus, ValidationStatus

class ProductAttributeSchema(BaseEntitySchema):
    id: UUID
    product_id: UUID
    job_id: Optional[UUID] = None
    attribute_name: str
    normalized_name: str
    value_text: Optional[str] = None
    value_number: Optional[float] = None
    value_unit: Optional[str] = None
    value_json: Optional[Any] = None
    status: AttributeStatus = AttributeStatus.UNVERIFIED
    confidence: Optional[float] = None
    validation_status: ValidationStatus = ValidationStatus.NOT_CHECKED
