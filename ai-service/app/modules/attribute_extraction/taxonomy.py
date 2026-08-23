"""Category-aware target attribute taxonomy and schema profiles.

Defines extensible product category profiles that specify relevant target fields
for extraction, gap analysis, and output generation. Prevents hardcoding fixed
attributes globally while ensuring extraction is focused and category-aware.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.modules.source_discovery.models import ProductContext


class TargetAttributeDefinition(BaseModel):
    """Specification of a target attribute to extract for a product category."""

    name: str = Field(..., description="Canonical snake_case attribute identifier")
    label: str = Field(..., description="Human-readable display label")
    description: str = Field(..., description="Description of what this attribute represents")
    group: str = Field("specifications", description="Functional group (e.g. electrical, physical, performance)")
    required: bool = Field(False, description="Whether this is a core required attribute")
    priority: str = Field("optional", description="Priority level: 'required', 'important', 'optional'")
    aliases: List[str] = Field(default_factory=list, description="Alternative names / label synonyms")


# ---------------------------------------------------------------------------
# Category-Specific Taxonomy Profiles
# ---------------------------------------------------------------------------

# 1. Appliances / Dishwashers
DISHWASHER_PROFILE: List[TargetAttributeDefinition] = [
    TargetAttributeDefinition(name="series", label="Series", description="Product line or series name", group="identity", required=False, priority="important", aliases=["collection", "product_line"]),
    TargetAttributeDefinition(name="model_number", label="Model Number", description="Exact manufacturer model or part number", group="identity", required=True, priority="required", aliases=["mpn", "mfg_part_num", "part_number"]),
    TargetAttributeDefinition(name="number_of_wash_cycles", label="Number of Wash Cycles", description="Total number of selectable wash cycles", group="performance", required=False, priority="important", aliases=["wash_cycles", "cycles_count", "cycles"]),
    TargetAttributeDefinition(name="voltage_rating", label="Voltage Rating", description="Operating AC voltage (e.g. 120 V)", group="electrical", required=False, priority="important", aliases=["voltage", "volts"]),
    TargetAttributeDefinition(name="amperage_rating", label="Amperage Rating", description="Operating current draw (e.g. 15 A)", group="electrical", required=False, priority="important", aliases=["amperage", "amps", "current"]),
    TargetAttributeDefinition(name="mounting_type", label="Mounting Type", description="Installation style (e.g. Built-In, Portable, Freestanding, Undercounter)", group="physical", required=False, priority="important", aliases=["installation_type", "type"]),
    TargetAttributeDefinition(name="plug_type", label="Plug Type", description="Power cord plug configuration", group="electrical", required=False, priority="optional", aliases=["cord_type", "power_cord"]),
    TargetAttributeDefinition(name="size", label="Nominal Size", description="Nominal width or capacity size (e.g. 24 inch)", group="physical", required=False, priority="important", aliases=["nominal_width", "width_class"]),
    TargetAttributeDefinition(name="depth_with_door_open", label="Depth With Door Open", description="Total depth when door is fully open 90 degrees", group="physical", required=False, priority="important", aliases=["depth_door_open", "open_door_depth"]),
    TargetAttributeDefinition(name="minimum_height", label="Minimum Height", description="Minimum adjustable height", group="physical", required=False, priority="important", aliases=["min_height", "height_min"]),
    TargetAttributeDefinition(name="maximum_height", label="Maximum Height", description="Maximum adjustable height with leveling legs", group="physical", required=False, priority="important", aliases=["max_height", "height_max"]),
    TargetAttributeDefinition(name="sound_level", label="Sound Level", description="Operating noise level in decibels (dBA)", group="performance", required=False, priority="important", aliases=["dBA", "decibels", "noise_level", "sound_rating"]),
    TargetAttributeDefinition(name="material", label="Tub / Door Material", description="Tub and door construction material (e.g. Stainless Steel, Plastic)", group="physical", required=False, priority="important", aliases=["tub_material", "finish_material"]),
    TargetAttributeDefinition(name="color", label="Color / Finish", description="Exterior color or finish (e.g. Stainless Steel, Black, White)", group="physical", required=False, priority="important", aliases=["finish", "exterior_color"]),
    TargetAttributeDefinition(name="standards_approvals", label="Standards & Approvals", description="Regulatory certifications (e.g. UL, NSF, Energy Star, ADA Compliant)", group="compliance", required=False, priority="important", aliases=["certifications", "approvals", "ada_compliant", "energy_star"]),
    TargetAttributeDefinition(name="energy_information", label="Energy Information", description="Energy consumption (kWh/year or Energy Guide rating)", group="performance", required=False, priority="important", aliases=["annual_energy_consumption", "kwh_per_year", "energy_consumption"]),
    TargetAttributeDefinition(name="warranty", label="Warranty", description="Manufacturer warranty terms", group="commercial", required=False, priority="optional", aliases=["warranty_terms", "labor_warranty", "parts_warranty"]),
    TargetAttributeDefinition(name="application", label="Application", description="Intended application (e.g. Residential, Commercial)", group="classification", required=False, priority="optional", aliases=["usage"]),
    TargetAttributeDefinition(name="includes", label="Includes", description="Included parts, racks, silverware baskets, or installation hardware", group="commercial", required=False, priority="optional", aliases=["included_accessories", "accessories"]),
    TargetAttributeDefinition(name="product_dimensions", label="Product Dimensions", description="Overall physical dimensions (W × H × D)", group="physical", required=False, priority="optional", aliases=["dimensions", "overall_dimensions", "width", "height", "depth"]),
    TargetAttributeDefinition(name="product_weight", label="Product Weight", description="Unit weight", group="physical", required=False, priority="optional", aliases=["weight", "shipping_weight", "net_weight"]),
    TargetAttributeDefinition(name="upc", label="UPC", description="Universal Product Code barcode", group="commercial", required=False, priority="optional", aliases=["gtin", "ean", "barcode"]),
    TargetAttributeDefinition(name="documentation_links", label="Documentation Links", description="URLs to manuals, specification sheets, user guides, or installation guides", group="documentation", required=False, priority="optional", aliases=["manual_url", "spec_sheet", "installation_manual"]),
]

# 2. Industrial Pumps / Centrifugal Pumps
PUMP_PROFILE: List[TargetAttributeDefinition] = [
    TargetAttributeDefinition(name="product_name", label="Product Name", description="Full descriptive product model name", group="identity", required=True, priority="required"),
    TargetAttributeDefinition(name="model_number", label="Model Number", description="Exact pump model number", group="identity", required=True, priority="required", aliases=["mpn", "mfg_part_num"]),
    TargetAttributeDefinition(name="sku_or_id", label="Part / SKU Number", description="Manufacturer 8-digit or alphanumeric part/product number", group="identity", required=False, priority="optional", aliases=["product_number", "item_number", "part_number"]),
    TargetAttributeDefinition(name="rated_flow", label="Rated Flow Rate", description="Nominal liquid flow capacity (e.g. m3/h, gpm, l/s)", group="performance", required=False, priority="important", aliases=["flow_rate", "rated_flow_rate", "capacity"]),
    TargetAttributeDefinition(name="rated_head", label="Rated Head", description="Total dynamic pump head (e.g. m, ft, psi)", group="performance", required=False, priority="important", aliases=["head", "total_head", "rated_head"]),
    TargetAttributeDefinition(name="maximum_operating_pressure", label="Maximum Operating Pressure", description="Max permissible operating pressure (e.g. bar, psi)", group="performance", required=False, priority="important", aliases=["max_pressure", "operating_pressure", "pressure_rating"]),
    TargetAttributeDefinition(name="motor_power", label="Motor Power (P2)", description="Rated motor power output (e.g. kW, HP)", group="electrical", required=False, priority="important", aliases=["power", "rated_power", "motor_rating"]),
    TargetAttributeDefinition(name="voltage", label="Operating Voltage", description="Electrical mains supply voltage (e.g. 3x380-415V, 230V)", group="electrical", required=False, priority="important", aliases=["mains_voltage", "voltage_rating"]),
    TargetAttributeDefinition(name="mains_frequency", label="Mains Frequency", description="Electrical frequency (e.g. 50 Hz, 60 Hz)", group="electrical", required=False, priority="optional", aliases=["frequency", "hz"]),
    TargetAttributeDefinition(name="number_of_phases", label="Number of Phases", description="Single-phase or 3-phase AC supply", group="electrical", required=False, priority="optional", aliases=["phase", "phases"]),
    TargetAttributeDefinition(name="rated_speed", label="Rated Pump Speed", description="Rotational speed (e.g. 2900 rpm, 3450 rpm)", group="performance", required=False, priority="optional", aliases=["speed", "rpm", "nominal_speed"]),
    TargetAttributeDefinition(name="pump_material", label="Pump / Impeller Material", description="Wetted parts material (e.g. Stainless Steel 1.4301 / AISI 304, Cast Iron)", group="physical", required=False, priority="important", aliases=["material", "impeller_material", "chamber_material"]),
    TargetAttributeDefinition(name="pipe_connection_size", label="Pipe Connection Size / Type", description="Suction and discharge port size and flange standard (e.g. DN 50, Oval flange)", group="physical", required=False, priority="important", aliases=["connection", "flange_size", "port_size", "inlet_outlet"]),
    TargetAttributeDefinition(name="liquid_temperature_range", label="Liquid Temperature Range", description="Permissible pumped liquid temperature range (e.g. -20 .. 120 °C)", group="performance", required=False, priority="optional", aliases=["temperature_range", "liquid_temp"]),
    TargetAttributeDefinition(name="enclosure_class", label="Enclosure Class", description="Ingress protection rating (e.g. IP55, NEMA 4)", group="compliance", required=False, priority="important", aliases=["ip_rating", "protection_class"]),
    TargetAttributeDefinition(name="insulation_class", label="Insulation Class", description="Motor thermal insulation class (e.g. Class F)", group="electrical", required=False, priority="optional", aliases=["motor_insulation"]),
    TargetAttributeDefinition(name="motor_efficiency_class", label="Motor Efficiency Class", description="Energy efficiency class (e.g. IE3 Premium Efficiency)", group="performance", required=False, priority="optional", aliases=["ie_class", "efficiency_rating"]),
    TargetAttributeDefinition(name="approvals_and_certifications", label="Approvals & Certifications", description="Standards approvals (e.g. CE, EAC, WRAS, ACS)", group="compliance", required=False, priority="optional", aliases=["approvals", "certifications"]),
    TargetAttributeDefinition(name="net_weight", label="Net Weight", description="Dry pump weight (kg or lbs)", group="physical", required=False, priority="optional", aliases=["weight", "product_weight"]),
    TargetAttributeDefinition(name="gross_weight", label="Gross Weight", description="Shipping packaging weight", group="physical", required=False, priority="optional", aliases=["shipping_weight"]),
    TargetAttributeDefinition(name="documentation", label="Documentation Links", description="Manuals, data booklets, CAD curves, brochures", group="documentation", required=False, priority="optional", aliases=["manual_url", "datasheet_url"]),
]

# 3. Electronics / Gadgets
ELECTRONICS_PROFILE: List[TargetAttributeDefinition] = [
    TargetAttributeDefinition(name="brand", label="Brand", description="Manufacturer / Brand name", group="identity", required=True, priority="required"),
    TargetAttributeDefinition(name="model_number", label="Model Number", description="Model / Part number", group="identity", required=True, priority="required"),
    TargetAttributeDefinition(name="screen_size", label="Display Size", description="Screen diagonal measurement in inches", group="physical", required=False, priority="important"),
    TargetAttributeDefinition(name="resolution", label="Resolution", description="Display resolution (e.g. 4K, 1080p, 3840x2160)", group="performance", required=False, priority="important"),
    TargetAttributeDefinition(name="processor", label="Processor / Chipset", description="CPU or SoC model", group="performance", required=False, priority="important"),
    TargetAttributeDefinition(name="ram_memory", label="Memory (RAM)", description="System RAM capacity (e.g. 16 GB)", group="performance", required=False, priority="important"),
    TargetAttributeDefinition(name="storage_capacity", label="Storage Capacity", description="Internal flash/SSD capacity", group="performance", required=False, priority="important"),
    TargetAttributeDefinition(name="battery_capacity", label="Battery Capacity / Life", description="Battery life or mAh rating", group="electrical", required=False, priority="important"),
    TargetAttributeDefinition(name="connectivity", label="Connectivity", description="Wireless and wired interfaces (Wi-Fi, Bluetooth, USB-C, HDMI)", group="technical", required=False, priority="optional"),
    TargetAttributeDefinition(name="operating_system", label="Operating System", description="Preinstalled OS platform", group="software", required=False, priority="important"),
    TargetAttributeDefinition(name="dimensions", label="Dimensions", description="Physical dimensions (L × W × H)", group="physical", required=False, priority="optional"),
    TargetAttributeDefinition(name="weight", label="Weight", description="Device weight", group="physical", required=False, priority="optional"),
    TargetAttributeDefinition(name="warranty", label="Warranty", description="Warranty period", group="commercial", required=False, priority="optional"),
]

# 4. Tools / Power Tools
TOOLS_PROFILE: List[TargetAttributeDefinition] = [
    TargetAttributeDefinition(name="brand", label="Brand", description="Brand name", group="identity", required=True, priority="required"),
    TargetAttributeDefinition(name="model_number", label="Model Number", description="Model or tool part number", group="identity", required=True, priority="required"),
    TargetAttributeDefinition(name="power_source", label="Power Source", description="Corded, Cordless/Battery, Pneumatic, Gas", group="electrical", required=False, priority="important"),
    TargetAttributeDefinition(name="voltage", label="Voltage", description="Battery or supply voltage (e.g. 18V, 20V MAX, 120V)", group="electrical", required=False, priority="important"),
    TargetAttributeDefinition(name="amperage_or_amp_hours", label="Amperage / Battery Ah", description="Motor amperage or battery pack capacity", group="electrical", required=False, priority="important"),
    TargetAttributeDefinition(name="chuck_or_collet_size", label="Chuck / Drive Size", description="Tool bit capacity (e.g. 1/2 in, 3/8 in, 1/4 in Hex)", group="performance", required=False, priority="important"),
    TargetAttributeDefinition(name="speed_rpm", label="No Load Speed (RPM)", description="Operating rotational speed or strokes per minute", group="performance", required=False, priority="optional"),
    TargetAttributeDefinition(name="maximum_torque", label="Max Torque", description="Maximum torque rating (e.g. in-lbs, Nm, ft-lbs)", group="performance", required=False, priority="important"),
    TargetAttributeDefinition(name="weight", label="Tool Weight", description="Bare tool or kit weight", group="physical", required=False, priority="optional"),
    TargetAttributeDefinition(name="dimensions", label="Dimensions", description="Overall tool dimensions", group="physical", required=False, priority="optional"),
    TargetAttributeDefinition(name="included_accessories", label="Included Accessories", description="Batteries, charger, case, bits included in package", group="commercial", required=False, priority="optional"),
    TargetAttributeDefinition(name="warranty", label="Warranty", description="Manufacturer tool warranty", group="commercial", required=False, priority="optional"),
]

# 5. Universal PIM Schema Profile (Default)
UNIVERSAL_PIM_PROFILE: List[TargetAttributeDefinition] = [
    # Identifiers
    TargetAttributeDefinition(name="part_number", label="Part Number", description="Exact manufacturer model or part number", group="identity", required=True, priority="required", aliases=["mfg_part_num", "manufacturer_part_number", "sku", "model_number"]),
    TargetAttributeDefinition(name="alternate_part_number", label="Alternate Part Number", description="Secondary or legacy part number", group="identity", required=False, priority="optional"),
    TargetAttributeDefinition(name="upc", label="UPC", description="Universal Product Code", group="identity", required=False, priority="important"),
    TargetAttributeDefinition(name="ean", label="EAN", description="European Article Number", group="identity", required=False, priority="optional"),
    TargetAttributeDefinition(name="gtin", label="GTIN", description="Global Trade Item Number", group="identity", required=False, priority="optional"),
    TargetAttributeDefinition(name="unspsc", label="UNSPSC", description="UNSPSC Classification Code", group="identity", required=False, priority="optional"),
    
    # Brands and Mfr
    TargetAttributeDefinition(name="brand_name", label="Brand Name", description="Consumer brand name (e.g. ZIP System)", group="identity", required=True, priority="required", aliases=["e1_brand", "unilog_brand", "dib_brand", "trade_name"]),
    TargetAttributeDefinition(name="manufacturer_name", label="Manufacturer Name", description="Corporate manufacturer name", group="identity", required=False, priority="important", aliases=["part_manuf"]),
    TargetAttributeDefinition(name="product_name", label="Product Name", description="Name of the product line", group="identity", required=False, priority="important"),
    
    # Descriptions & Features
    TargetAttributeDefinition(name="short_desc", label="Short Description", description="Brief summary description", group="description", required=False, priority="important", aliases=["part_desc", "mobile_desc", "invoice_desc", "retail_desc"]),
    TargetAttributeDefinition(name="long_desc", label="Long Description", description="Detailed marketing description", group="description", required=False, priority="important", aliases=["marketing_description", "long_desc1"]),
    TargetAttributeDefinition(name="item_features", label="Item Features", description="List of bullet points or features (extract all found)", group="description", required=False, priority="important", aliases=["features", "highlights"]),
    
    # Application & Classification
    TargetAttributeDefinition(name="department", label="Department (Dept)", description="Top level category or department", group="classification", required=False, priority="important", aliases=["dept"]),
    TargetAttributeDefinition(name="class_", label="Class", description="Mid level category or class", group="classification", required=False, priority="important", aliases=["class"]),
    TargetAttributeDefinition(name="fine", label="Fine", description="Sub-category or fine level classification", group="classification", required=False, priority="important"),
    TargetAttributeDefinition(name="application", label="Application", description="Intended use or application", group="classification", required=False, priority="optional"),
    TargetAttributeDefinition(name="includes", label="Includes", description="Included items or accessories", group="commercial", required=False, priority="optional"),
    TargetAttributeDefinition(name="standards_approvals", label="Standards/Approvals", description="Certifications or standards (e.g. UL, ADA, Prop 65)", group="compliance", required=False, priority="important", aliases=["prop_65", "certifications"]),
    TargetAttributeDefinition(name="country_of_origin", label="Country Of Origin", description="Manufacturing country", group="compliance", required=False, priority="optional"),
    
    # Dimensions
    TargetAttributeDefinition(name="length", label="Length", description="Product Length (extract value and UOM)", group="physical", required=False, priority="important"),
    TargetAttributeDefinition(name="height", label="Height", description="Product Height (extract value and UOM)", group="physical", required=False, priority="important"),
    TargetAttributeDefinition(name="width", label="Width", description="Product Width (extract value and UOM)", group="physical", required=False, priority="important"),
    TargetAttributeDefinition(name="weight", label="Weight", description="Product Weight (extract value and UOM)", group="physical", required=False, priority="important"),
    TargetAttributeDefinition(name="volume", label="Volume", description="Product Volume (extract value and UOM)", group="physical", required=False, priority="optional"),
    
    # Documents
    TargetAttributeDefinition(name="sds", label="SDS", description="Safety Data Sheet URL", group="documentation", required=False, priority="important"),
    TargetAttributeDefinition(name="warranty", label="Warranty", description="Warranty Information or terms", group="commercial", required=False, priority="important"),
    TargetAttributeDefinition(name="specification_sheet", label="Specification Sheet", description="Spec Sheet URL", group="documentation", required=False, priority="important"),
    TargetAttributeDefinition(name="instruction_manual", label="Instruction/Installation Manual", description="Installation guide URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="service_manual", label="Service/Owners Manual", description="Service or user manual URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="line_drawing", label="Line/Engineering Drawing", description="CAD or Line drawing URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="rohs", label="RoHS", description="RoHS compliance or document URL", group="compliance", required=False, priority="optional"),
    TargetAttributeDefinition(name="energy_star", label="Energy Star Guide", description="Energy star rating or guide URL", group="compliance", required=False, priority="optional"),
    TargetAttributeDefinition(name="catalog", label="Catalog", description="Product Catalog URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="technical_bulletin", label="Technical Bulletin", description="Technical Bulletin URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="submittal", label="Submittal", description="Submittal Document URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="compatibility_chart", label="Compatibility Chart", description="Compatibility Chart URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="size_chart", label="Size Chart", description="Size Chart URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="product_label", label="Product Label/Insert", description="Product Label or Insert URL", group="documentation", required=False, priority="optional", aliases=["product_insert"]),
    TargetAttributeDefinition(name="video_link", label="Video Link", description="Product Video URL", group="documentation", required=False, priority="optional", aliases=["video"]),
    
    # Media & Images
    TargetAttributeDefinition(name="product_image", label="Product Image", description="Primary product image URL", group="documentation", required=False, priority="important", aliases=["image"]),
    TargetAttributeDefinition(name="alternate_image_1", label="Alternate Image 1", description="Alternate image 1 URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="alternate_image_2", label="Alternate Image 2", description="Alternate image 2 URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="alternate_image_3", label="Alternate Image 3", description="Alternate image 3 URL", group="documentation", required=False, priority="optional"),
    TargetAttributeDefinition(name="alternate_image_4", label="Alternate Image 4", description="Alternate image 4 URL", group="documentation", required=False, priority="optional"),
    
    # Commercial
    TargetAttributeDefinition(name="list_price", label="List Price", description="Retail or List price", group="commercial", required=False, priority="optional"),
    TargetAttributeDefinition(name="selling_qty", label="Selling Qty", description="Selling quantity or unit of measure", group="commercial", required=False, priority="optional", aliases=["selling_uom"]),
    TargetAttributeDefinition(name="discontinued", label="Discontinued", description="Is product discontinued (Yes/No)", group="commercial", required=False, priority="optional"),
]



def resolve_category_profile(
    product_context: Optional[ProductContext] = None,
    category_hint: Optional[str] = None,
) -> tuple[str, List[TargetAttributeDefinition]]:
    """Determine the optimal target attribute profile for a product.

    Inspects category, product_name, model_number, and description
    to match the most specific target schema.

    Returns:
        tuple of (profile_name, list_of_target_attributes)
    """
    if product_context is None:
        return "general", list(UNIVERSAL_PIM_PROFILE)

    search_text = " ".join(
        str(v).lower()
        for v in [
            product_context.category,
            product_context.product_name,
            product_context.description,
            category_hint,
        ]
        if v
    )

    # 1. Check for Dishwasher / Kitchen Large Appliances
    if any(k in search_text for k in ["dishwasher", "dish washer", "dish-washer", "appliance", "refrigerator", "oven", "range", "cooktop"]):
        return "dishwasher", list(DISHWASHER_PROFILE)

    # 2. Check for Pumps / Fluid Handling
    if any(k in search_text for k in ["pump", "centrifugal", "multistage", "submersible", "impeller", "circulator", "grundfos", "booster"]):
        return "pump", list(PUMP_PROFILE)

    # 3. Check for Electronics / Computing
    if any(k in search_text for k in ["laptop", "phone", "tablet", "monitor", "tv", "camera", "headphone", "audio", "computer", "processor"]):
        return "electronics", list(ELECTRONICS_PROFILE)

    # 4. Check for Tools
    if any(k in search_text for k in ["drill", "saw", "wrench", "sander", "grinder", "screwdriver", "tool", "dewalt", "milwaukee", "makita"]):
        return "tools", list(TOOLS_PROFILE)

    # 5. Fallback general profile
    return "general", list(UNIVERSAL_PIM_PROFILE)


def get_target_attributes(
    product_context: Optional[ProductContext] = None,
    category_hint: Optional[str] = None,
) -> List[TargetAttributeDefinition]:
    """Return the list of target attribute definitions for a product."""
    _, profile = resolve_category_profile(product_context, category_hint)
    return profile


def get_target_attribute_names(
    product_context: Optional[ProductContext] = None,
    category_hint: Optional[str] = None,
) -> List[str]:
    """Return a list of canonical attribute names for a product."""
    profile = get_target_attributes(product_context, category_hint)
    return [attr.name for attr in profile]


def get_expected_attributes_for_product(
    product_context: Optional[ProductContext] = None,
    category_hint: Optional[str] = None,
) -> List[Any]:
    """Return ExpectedAttribute list derived dynamically from the category taxonomy profile."""
    from app.modules.gap_detection.models import ExpectedAttribute
    profile = get_target_attributes(product_context, category_hint)
    return [
        ExpectedAttribute(
            name=attr.name,
            required=attr.required,
            description=attr.description,
            category=attr.group,
            priority=attr.priority,
        )
        for attr in profile
    ]
