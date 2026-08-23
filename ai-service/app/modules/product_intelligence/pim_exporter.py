"""PIM Data Export Adapter.

Flattens the deeply nested CanonicalProductIntelligenceResponse into
a strict, column-oriented dictionary matching standard PIM ingestion schemas.
"""
from typing import Any, Dict, List
from app.modules.product_intelligence.canonical_report import ProductIntelligenceResponse

def export_to_pim_format(response: ProductIntelligenceResponse) -> Dict[str, Any]:
    """Flattens a ProductIntelligenceResponse into a PIM-compatible dictionary."""
    
    product = response.product
    
    # Base dictionary initialized with nulls for all expected PIM headers
    pim_record: Dict[str, Any] = {
        "MFR URL": None, "Ref URL 1": None, "Ref URL 2": None, "Ref URL 3": None, "Ref URL 4": None, "Ref URL 5": None,
        "PART_NUMBER": None, "Dept": None, "Class": None, "Fine": None, "SKU - MY_PART_NUMBER": None, 
        "Mfg_Part_Num": None, "Part_Desc": None, "E1_Brand": None, "Unilog_Brand": None, "DIB_Brand": None, 
        "Part_Manuf": None, "MANUFACTURER_NAME": None, "BRAND_NAME": None, "TRADE_NAME": None, 
        "MANUFACTURER_PART_NUMBER": None, "ALTERNATE_PART_NUMBER": None, "Classpath": None, 
        "MOBILE_DESC": None, "INVOICE_DESC": None, "SHORT_DESC": None, "LONG_DESC1": None, 
        "RETAIL_DESC": None, "MARKETING_DESCRIPTION": None,
    }
    
    # Initialize dynamic feature columns
    for i in range(1, 21):
        pim_record[f"ITEM_FEATURES_{i}"] = None
        
    pim_record.update({
        "With": None, "Standard/Approvals": None, "Prop 65": None, "Application": None, 
        "Includes": None, "Product Name": None
    })
    
    # Initialize dynamic attribute columns
    for i in range(1, 51):
        pim_record[f"ATTRIBUTE_LABEL {i}"] = None
        pim_record[f"ATTRIBUTE_VALUE {i}"] = None
        pim_record[f"ATTRIBUTE_UOM {i}"] = None
        
    pim_record.update({
        "UPC": None, "EAN": None, "GTIN": None, "UNSPSC": None, "Warranty": None, 
        "List Price": None, "Selling Qty": None, "Selling UOM": None, "Standard Packaging Information": None,
        "LENGTH": None, "LENGTH_UOM": None, "HEIGHT": None, "HEIGHT_UOM": None, "WIDTH": None, "WIDTH_UOM": None, 
        "WEIGHT": None, "WEIGHT_UOM": None, "VOLUME": None, "VOLUME_UOM": None,
        "Product Image": None, "Alternate Image 1": None, "Alternate Image 2": None, 
        "Alternate Image 3": None, "Alternate Image 4": None,
        "SDS": None, "SDS_1": None, "Warranty Information": None, "Catalog": None, 
        "Specification Sheet": None, "Instruction/Installation Manual": None, "Service Manual": None, 
        "Owners/User Manual": None, "Line Drawing": None, "MTR": None, "RoHS": None, 
        "Full Engineering Drawing": None, "Energy Star Guide": None, "Technical Bulletin": None, 
        "Submittal": None, "Compatibility Chart": None, "Size Chart": None, "Product Label/Insert": None, 
        "Video Link": None, "Video Link 1": None, "Country Of Origin": None, "Discontinued": None, 
        "Actual Image (Yes/No)": None
    })

    # --- 1. Map Hardcoded Fields ---
    if product.mpn and product.mpn.value:
        mpn_val = product.mpn.value
        pim_record["PART_NUMBER"] = mpn_val
        pim_record["MANUFACTURER_PART_NUMBER"] = mpn_val
        pim_record["Mfg_Part_Num"] = mpn_val

    if product.brand and product.brand.value:
        brand_val = product.brand.value
        pim_record["BRAND_NAME"] = brand_val
        pim_record["TRADE_NAME"] = brand_val
        pim_record["E1_Brand"] = brand_val

    if product.manufacturer and product.manufacturer.value:
        mfr_val = product.manufacturer.value
        pim_record["MANUFACTURER_NAME"] = mfr_val
        pim_record["Part_Manuf"] = mfr_val

    if product.title and product.title.value:
        title_val = product.title.value
        pim_record["Product Name"] = title_val
        pim_record["Part_Desc"] = title_val
        
    if product.short_description and product.short_description.value:
        pim_record["SHORT_DESC"] = product.short_description.value
        
    if product.long_description and product.long_description.value:
        pim_record["LONG_DESC1"] = product.long_description.value
        
    if product.category:
        if product.category.department and product.category.department.value:
            pim_record["Dept"] = product.category.department.value
        if product.category.class_ and product.category.class_.value:
            pim_record["Class"] = product.category.class_.value
            
    # --- 2. Map Evidence URLs ---
    # Put the first 5 unique provenance URLs into Ref URL 1-5
    unique_urls = []
    for prov in response.provenance:
        if prov.url and prov.url not in unique_urls:
            unique_urls.append(prov.url)
            
    for i, url in enumerate(unique_urls[:5]):
        pim_record[f"Ref URL {i+1}"] = url
        
    if unique_urls:
        pim_record["MFR URL"] = unique_urls[0] # Best guess for MFR URL is top source

    # --- 3. Iterate through dynamic attributes ---
    feature_idx = 1
    attr_idx = 1
    
    # Reserved keys that map directly to PIM dimension/identifier columns
    reserved_map = {
        "part_number": "PART_NUMBER", "alternate_part_number": "ALTERNATE_PART_NUMBER", 
        "upc": "UPC", "ean": "EAN", "gtin": "GTIN", "unspsc": "UNSPSC",
        "length": "LENGTH", "width": "WIDTH", "height": "HEIGHT", 
        "weight": "WEIGHT", "volume": "VOLUME", "warranty": "Warranty",
        "application": "Application", "includes": "Includes",
        "standards_approvals": "Standard/Approvals", "country_of_origin": "Country Of Origin",
        "list_price": "List Price", "selling_qty": "Selling Qty", "discontinued": "Discontinued",
        "department": "Dept", "class_": "Class", "fine": "Fine", "sku": "SKU - MY_PART_NUMBER",
        "short_desc": "SHORT_DESC", "long_desc": "LONG_DESC1", "short_description": "SHORT_DESC",
        "long_description": "LONG_DESC1", "description": "SHORT_DESC", "title": "Product Name",
        "brand": "BRAND_NAME", "manufacturer": "MANUFACTURER_NAME", "mpn": "PART_NUMBER"
    }
    
    # Reserved media/doc keys
    media_map = {
        "sds": "SDS", "sds_1": "SDS_1", "specification_sheet": "Specification Sheet", 
        "instruction_manual": "Instruction/Installation Manual", 
        "service_manual": "Service Manual", "owners_manual": "Owners/User Manual", "line_drawing": "Line Drawing",
        "full_engineering_drawing": "Full Engineering Drawing", "mtr": "MTR",
        "rohs": "RoHS", "energy_star": "Energy Star Guide",
        "catalog": "Catalog", "technical_bulletin": "Technical Bulletin",
        "submittal": "Submittal", "compatibility_chart": "Compatibility Chart",
        "size_chart": "Size Chart", "product_label": "Product Label/Insert", "product_insert": "Product Label/Insert",
        "video_link": "Video Link", "video_link_1": "Video Link 1", "video_link_2": "Video Link 2", "video": "Video Link",
        "product_image": "Product Image", "image": "Product Image", "warranty_information": "Warranty Information", "warranty": "Warranty",
        "alternate_image_1": "Alternate Image 1", "alternate_image_2": "Alternate Image 2",
        "alternate_image_3": "Alternate Image 3", "alternate_image_4": "Alternate Image 4"
    }

    for attr_name, attr_field in product.attributes.items():
        val = attr_field.value
        unit = getattr(attr_field, "unit", None)
        if not val:
            continue
            
        lower_name = attr_name.lower().replace(" ", "_")
        
        # Check if it's a reserved dimension or identifier
        if lower_name in reserved_map:
            col = reserved_map[lower_name]
            pim_record[col] = val
            if unit and f"{col}_UOM" in pim_record:
                pim_record[f"{col}_UOM"] = unit
            elif unit and col == "Selling Qty":
                pim_record["Selling UOM"] = unit
            continue
            
        # Check if it's a media or document link
        if lower_name in media_map:
            pim_record[media_map[lower_name]] = val
            continue
            
        # Check if it's a feature bullet point (could be a single string with newlines or multiple items)
        if "feature" in lower_name:
            if isinstance(val, str):
                # Try to split on newlines or bullets if it's a concatenated string
                lines = [line.strip("-•* ") for line in val.split("\n") if line.strip("-•* ")]
                for line in lines:
                    if feature_idx <= 20:
                        pim_record[f"ITEM_FEATURES_{feature_idx}"] = line
                        feature_idx += 1
            continue
            
        # Fallback to dynamic ATTRIBUTE_LABEL slots
        if attr_idx <= 50:
            pim_record[f"ATTRIBUTE_LABEL {attr_idx}"] = attr_name
            pim_record[f"ATTRIBUTE_VALUE {attr_idx}"] = val
            if unit:
                pim_record[f"ATTRIBUTE_UOM {attr_idx}"] = unit
            attr_idx += 1

    # Set Actual Image (Yes/No) based on image fields
    if pim_record.get("Product Image") or pim_record.get("Alternate Image 1") or pim_record.get("Alternate Image 2"):
        pim_record["Actual Image (Yes/No)"] = "Yes"
    else:
        pim_record["Actual Image (Yes/No)"] = "No"

    return pim_record
