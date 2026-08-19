"""Deterministic normalization for Source Discovery input data.

Normalizes whitespace, casing, and structures raw product input into
a valid ProductContext without calling any external services or LLMs.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from app.modules.source_discovery.models import ProductContext


def _normalize_whitespace(text: Optional[str]) -> Optional[str]:
    """Collapse consecutive whitespace characters and strip leading/trailing.

    Args:
        text: Raw input string or None.

    Returns:
        Cleaned string, or None if the result is empty.
    """
    if text is None:
        return None
    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned if cleaned else None


def _normalize_identifier(text: Optional[str]) -> Optional[str]:
    """Trim whitespace from product identifiers (SKU, UPC, model number).

    Does NOT alter internal spacing or punctuation (identifiers may have
    significant dashes, slashes, etc.).

    Args:
        text: Raw identifier string or None.

    Returns:
        Trimmed identifier, or None if empty.
    """
    if text is None:
        return None
    trimmed = text.strip()
    return trimmed if trimmed else None


def normalize_product_context(
    product_name: Optional[str] = None,
    *,
    brand: Optional[str] = None,
    manufacturer: Optional[str] = None,
    model_number: Optional[str] = None,
    category: Optional[str] = None,
    description: Optional[str] = None,
    sku: Optional[str] = None,
    upc: Optional[str] = None,
    ean: Optional[str] = None,
    gtin: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
    **aliases: Any,
) -> ProductContext:
    """Normalize raw product information into a validated ProductContext.

    Allows providing any useful subset of product identification fields.
    At least one identification field must be supplied.

    Args:
        product_name: Product name (optional).
        brand: Brand name.
        manufacturer: Manufacturer name.
        model_number: Model or part number (preserved exactly after trim).
        category: Product category.
        description: Brief product description.
        sku: SKU or product identifier (preserved exactly after trim).
        upc: UPC barcode.
        ean: EAN barcode.
        gtin: GTIN barcode.
        extra: Additional product metadata.
        **aliases: Alternative field names (e.g. part_number, mfg_part_num, part_desc).

    Returns:
        Validated and normalized ProductContext.

    Raises:
        ValueError: If no product identification fields are supplied.
    """
    # Map common aliases
    resolved_model = (
        model_number
        or aliases.get("part_number")
        or aliases.get("Part_Number")
        or aliases.get("mfg_part_num")
        or aliases.get("Mfg_Part_Num")
        or aliases.get("MFG_PART_NUM")
    )
    resolved_desc = (
        description
        or aliases.get("part_description")
        or aliases.get("Part_Description")
        or aliases.get("part_desc")
        or aliases.get("Part_Desc")
        or aliases.get("PART_DESC")
    )
    resolved_manuf = (
        manufacturer
        or aliases.get("part_manuf")
        or aliases.get("Part_Manuf")
        or aliases.get("PART_MANUF")
        or aliases.get("manufacturer_name")
        or aliases.get("MANUFACTURER_NAME")
    )
    resolved_brand = (
        brand
        or aliases.get("brand_name")
        or aliases.get("BRAND_NAME")
        or aliases.get("trade_name")
        or aliases.get("TRADE_NAME")
        or aliases.get("e1_brand")
        or aliases.get("E1_Brand")
        or aliases.get("unilog_brand")
        or aliases.get("Unilog_Brand")
        or aliases.get("dib_brand")
        or aliases.get("DIB_Brand")
    )
    resolved_sku = (
        sku
        or aliases.get("sku_or_id")
        or aliases.get("sku_my_part_number")
        or aliases.get("SKU - MY_PART_NUMBER")
        or aliases.get("my_part_number")
    )
    resolved_upc = upc or aliases.get("UPC")
    resolved_ean = ean or aliases.get("EAN")
    resolved_gtin = gtin or aliases.get("GTIN")
    resolved_name = product_name or aliases.get("Product_Name") or aliases.get("product_title")
    resolved_cat = category or aliases.get("Category")

    # Normalize fields
    normalized_name = _normalize_whitespace(resolved_name)
    normalized_brand = _normalize_whitespace(resolved_brand)
    normalized_manufacturer = _normalize_whitespace(resolved_manuf)
    normalized_category = _normalize_whitespace(resolved_cat)
    normalized_description = _normalize_whitespace(resolved_desc)

    # Preserve identifiers exactly (only trim)
    normalized_model = _normalize_identifier(resolved_model)
    normalized_sku = _normalize_identifier(resolved_sku)
    normalized_upc = _normalize_identifier(resolved_upc)
    normalized_ean = _normalize_identifier(resolved_ean)
    normalized_gtin = _normalize_identifier(resolved_gtin)

    # Preserve extra metadata
    normalized_extra = extra if extra is not None else {}

    identifying_values = [
        normalized_name,
        normalized_brand,
        normalized_manufacturer,
        normalized_model,
        normalized_category,
        normalized_description,
        normalized_sku,
        normalized_upc,
        normalized_ean,
        normalized_gtin,
    ]
    if not any(v for v in identifying_values) and not normalized_extra:
        raise ValueError("At least one product identification field is required.")

    return ProductContext(
        product_name=normalized_name,
        brand=normalized_brand,
        manufacturer=normalized_manufacturer,
        model_number=normalized_model,
        category=normalized_category,
        description=normalized_description,
        sku=normalized_sku,
        upc=normalized_upc,
        ean=normalized_ean,
        gtin=normalized_gtin,
        extra=normalized_extra,
    )


def normalize_product_context_from_dict(
    data: Dict[str, Any],
) -> ProductContext:
    """Normalize product information from a dictionary.

    Convenience wrapper that accepts a dict (e.g., from database row or importer)
    and delegates to ``normalize_product_context``.

    Args:
        data: Dictionary with product information.

    Returns:
        Validated and normalized ProductContext.

    Raises:
        ValueError: If at least one product identification field is not present.
    """
    return normalize_product_context(
        product_name=data.get("product_name"),
        brand=data.get("brand"),
        manufacturer=data.get("manufacturer"),
        model_number=data.get("model_number"),
        category=data.get("category"),
        description=data.get("description"),
        sku=data.get("sku"),
        upc=data.get("upc"),
        ean=data.get("ean"),
        gtin=data.get("gtin"),
        extra=data.get("extra"),
        **{k: v for k, v in data.items() if k not in (
            "product_name", "brand", "manufacturer", "model_number",
            "category", "description", "sku", "upc", "ean", "gtin", "extra"
        )},
    )
