"""Source Discovery data models and contracts.

All models are Pydantic v2 models for:
- JSON serialization
- Validation
- Checkpoint safety

Do NOT put SDK objects, clients, or runtime state into these models.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, HttpUrl, model_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class SourceDiscoveryStatus(str, Enum):
    """Status of the Source Discovery pipeline stage."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class DiscoveryMethod(str, Enum):
    """How a source was discovered."""

    SEARCH = "search"
    DIRECT_URL = "direct_url"
    CRAWL = "crawl"
    LLM_SUGGESTION = "llm_suggestion"


class SourceType(str, Enum):
    """Classification of the discovered source."""

    OFFICIAL = "official"
    RETAILER = "retailer"
    REVIEW = "review"
    NEWS = "news"
    FORUM = "forum"
    SOCIAL = "social"
    DOCUMENTATION = "documentation"
    OTHER = "other"


# ---------------------------------------------------------------------------
# Input model
# ---------------------------------------------------------------------------

class ProductContext(BaseModel):
    """Product information needed for source discovery and enrichment.

    Contains fields relevant to finding web sources about a product.
    Allows any subset of product identification fields; at least one
    identification field is required.
    """

    model_config = {"protected_namespaces": (), "extra": "allow"}

    product_name: Optional[str] = Field(None, description="Product name")
    brand: Optional[str] = Field(None, description="Brand or manufacturer name")
    manufacturer: Optional[str] = Field(None, description="Manufacturer name")
    model_number: Optional[str] = Field(None, description="Model or part number")
    category: Optional[str] = Field(None, description="Product category")
    description: Optional[str] = Field(None, description="Brief product description")
    sku: Optional[str] = Field(None, description="SKU or product identifier")
    upc: Optional[str] = Field(None, description="UPC barcode")
    ean: Optional[str] = Field(None, description="EAN barcode")
    gtin: Optional[str] = Field(None, description="GTIN barcode")
    extra: Dict[str, Any] = Field(default_factory=dict, description="Additional product metadata")

    @model_validator(mode="before")
    @classmethod
    def map_aliases_and_validate(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        # Map common dataset / import aliases into standard fields
        model_num = (
            data.get("model_number")
            or data.get("part_number")
            or data.get("Part_Number")
            or data.get("PART_NUMBER")
            or data.get("mfg_part_num")
            or data.get("Mfg_Part_Num")
            or data.get("MFG_PART_NUM")
            or data.get("mpn")
            or data.get("MPN")
            or data.get("manufacturer_part_number")
            or data.get("MANUFACTURER_PART_NUMBER")
            or data.get("alternate_part_number")
            or data.get("ALTERNATE_PART_NUMBER")
        )
        desc = (
            data.get("description")
            or data.get("part_description")
            or data.get("Part_Description")
            or data.get("part_desc")
            or data.get("Part_Desc")
            or data.get("PART_DESC")
            or data.get("short_description")
            or data.get("SHORT_DESC")
            or data.get("long_description")
            or data.get("LONG_DESC1")
            or data.get("MOBILE_DESC")
            or data.get("INVOICE_DESC")
        )
        manuf = (
            data.get("manufacturer")
            or data.get("part_manuf")
            or data.get("Part_Manuf")
            or data.get("PART_MANUF")
            or data.get("manufacturer_name")
            or data.get("MANUFACTURER_NAME")
        )
        brand = (
            data.get("brand")
            or data.get("brand_name")
            or data.get("BRAND_NAME")
            or data.get("trade_name")
            or data.get("TRADE_NAME")
            or data.get("e1_brand")
            or data.get("E1_Brand")
            or data.get("unilog_brand")
            or data.get("Unilog_Brand")
            or data.get("dib_brand")
            or data.get("DIB_Brand")
        )
        sku = (
            data.get("sku")
            or data.get("sku_or_id")
            or data.get("sku_my_part_number")
            or data.get("SKU - MY_PART_NUMBER")
            or data.get("my_part_number")
        )
        upc = data.get("upc") or data.get("UPC")
        ean = data.get("ean") or data.get("EAN")
        gtin = data.get("gtin") or data.get("GTIN")
        prod_name = data.get("product_name") or data.get("Product_Name") or data.get("product_title")
        category = data.get("category") or data.get("Category")

        if model_num is not None and not data.get("model_number"):
            data["model_number"] = model_num
        if desc is not None and not data.get("description"):
            data["description"] = desc
        if manuf is not None and not data.get("manufacturer"):
            data["manufacturer"] = manuf
        if brand is not None and not data.get("brand"):
            data["brand"] = brand
        if sku is not None and not data.get("sku"):
            data["sku"] = sku
        if upc is not None and not data.get("upc"):
            data["upc"] = upc
        if ean is not None and not data.get("ean"):
            data["ean"] = ean
        if gtin is not None and not data.get("gtin"):
            data["gtin"] = gtin
        if prod_name is not None and not data.get("product_name"):
            data["product_name"] = prod_name
        if category is not None and not data.get("category"):
            data["category"] = category

        # Validate that at least one identifying field is present and non-empty
        identifying_values = [
            data.get("product_name"),
            data.get("brand"),
            data.get("manufacturer"),
            data.get("model_number"),
            data.get("category"),
            data.get("description"),
            data.get("sku"),
            data.get("upc"),
            data.get("ean"),
            data.get("gtin"),
        ]
        has_identifying_field = any(
            v is not None and str(v).strip() != "" for v in identifying_values
        )
        has_extra = bool(data.get("extra"))

        if not has_identifying_field and not has_extra:
            raise ValueError("At least one product identification field is required.")

        return data


# ---------------------------------------------------------------------------
# Candidate source model
# ---------------------------------------------------------------------------

class CandidateSource(BaseModel):
    """A discovered external source about the product.

    This is the primary output of the Source Discovery stage.
    All fields are serializable and checkpoint-safe.
    """

    url: str = Field(..., description="Source URL")
    source_type: SourceType = Field(SourceType.OTHER, description="Source classification")
    title: Optional[str] = Field(None, description="Page or resource title")
    domain: Optional[str] = Field(None, description="Domain name")
    relevance_score: float = Field(0.0, ge=0.0, le=1.0, description="Relevance score 0.0-1.0")
    discovery_method: DiscoveryMethod = Field(
        DiscoveryMethod.SEARCH, description="How this source was found"
    )
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional source metadata")


# ---------------------------------------------------------------------------
# Result contract
# ---------------------------------------------------------------------------

class SourceDiscoveryResult(BaseModel):
    """Result contract for the Source Discovery pipeline stage.

    The future Source Discovery agent will populate this model
    with discovered sources and status information.
    """

    status: SourceDiscoveryStatus = Field(SourceDiscoveryStatus.PENDING, description="Discovery status")
    sources: List[CandidateSource] = Field(default_factory=list, description="Discovered sources")
    error: Optional[str] = Field(None, description="Error message if failed")
    total_found: int = Field(0, description="Total sources found")
    total_relevant: int = Field(0, description="Sources passing relevance threshold")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Discovery metadata")


class RelevanceFilterResult(BaseModel):
    """Structured response from the LLM when filtering search results for product relevance."""
    
    relevant_urls: List[str] = Field(
        ...,
        description="A list of URLs from the provided candidates that are highly relevant to the requested product context. Exclude generic shopping pages or products with a mismatched model number.",
    )
