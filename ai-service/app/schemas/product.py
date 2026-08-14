from typing import Optional
from uuid import UUID
from pydantic import ConfigDict
from .base import BaseEntitySchema
from .enums import ProductStatus

class ProductSchema(BaseEntitySchema):
    model_config = ConfigDict(protected_namespaces=())

    id: UUID
    project_id: UUID
    product_name: str
    brand: Optional[str] = None
    manufacturer: Optional[str] = None
    model_number: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    sku_or_id: Optional[str] = None
    status: ProductStatus = ProductStatus.DRAFT
    current_job_id: Optional[UUID] = None
    overall_confidence: Optional[float] = None
