"""LLM-based document structuring service.

Uses the configured LLMService to transform raw extracted page text,
tables, and images into clean, structured Markdown.
"""
import logging
from typing import Optional

from app.core.config import Settings
from app.modules.document_parsing.models import ParsedDocument, ParsedPage
from app.services.llm.base import LLMService

logger = logging.getLogger(__name__)

_STRUCTURER_PROMPT = """\
You are an advanced document structurer. Your job is to take raw, messy \
data extracted from a single document page (text, tables, and possibly images) \
and reconstruct it into clean, highly readable Markdown.

RULES:
1. Preserve ALL technical specifications, numbers, and facts exactly as they appear.
2. Format tables properly using Markdown table syntax.
3. Use headers (##, ###) logically based on the content flow.
4. Remove meaningless OCR noise (e.g., random scattered characters).
5. DO NOT hallucinate or add information not present in the raw data.
6. Output ONLY the Markdown content. Do not add conversational filler like "Here is the markdown:"."""

async def structure_page(page: ParsedPage, llm_service: LLMService, model: Optional[str] = None) -> ParsedPage:
    """Send a single ParsedPage to the LLM to get cleaned Markdown."""
    
    if not page.text and not page.tables and not page.images:
        return page

    # Construct the user prompt
    content_parts = []
    if page.text:
        content_parts.append(f"RAW TEXT:\n{page.text}\n")
    if page.tables:
        content_parts.append("RAW TABLES:")
        for idx, table in enumerate(page.tables):
            content_parts.append(f"Table {idx+1}:\n{table}\n")
            
    content_str = "\n".join(content_parts)

    message = {
        "role": "user",
        "content": f"{content_str}"
    }

    # Pass images if the LLM provider supports the "images" key in the message schema.
    if page.images:
        # Strip the data URI scheme if present, Ollama usually expects raw base64.
        # Format: data:image/jpeg;base64,...
        raw_b64_images = []
        for img in page.images:
            if img.startswith("data:image"):
                raw_b64_images.append(img.split("base64,")[1])
            else:
                raw_b64_images.append(img)
        message["images"] = raw_b64_images
        
        # Override the model to use the configured vision model for this page
        model = Settings().ollama_vision_model

    try:
        markdown_output = await llm_service.chat(
            messages=[
                {"role": "system", "content": _STRUCTURER_PROMPT},
                message
            ],
            model=model,
            timeout=120  # generous timeout for page parsing
        )
        
        # Create a new page with the structured text
        return ParsedPage(
            page_number=page.page_number,
            text=markdown_output.strip(),
            sections=page.sections,
            tables=[],  # tables are now embedded in the markdown text
            images=page.images,
            metadata={**page.metadata, "llm_structured": True}
        )
    except Exception as e:
        error_msg = str(e).lower()
        # If the model doesn't support images, retry without them
        if "image" in error_msg and "images" in message:
            logger.info(f"Model does not support images, retrying page {page.page_number} text-only.")
            message.pop("images", None)
            try:
                markdown_output = await llm_service.chat(
                    messages=[
                        {"role": "system", "content": _STRUCTURER_PROMPT},
                        message
                    ],
                    model=model,
                    timeout=120
                )
                return ParsedPage(
                    page_number=page.page_number,
                    text=markdown_output.strip(),
                    sections=page.sections,
                    tables=[],
                    images=page.images,
                    metadata={**page.metadata, "llm_structured": True, "images_skipped": True}
                )
            except Exception as retry_err:
                logger.warning(f"LLM structuring failed for page {page.page_number} even without images: {retry_err}")
                return page
        logger.warning(f"LLM structuring failed for page {page.page_number}: {e}")
        return page

async def structure_parsed_document(doc: ParsedDocument, llm_service: LLMService, model: Optional[str] = None) -> ParsedDocument:
    """Structure all pages of a ParsedDocument."""
    if not doc.pages:
        return doc
        
    structured_pages = []
    # For now, process sequentially to not overload local Ollama
    for page in doc.pages:
        structured = await structure_page(page, llm_service, model)
        structured_pages.append(structured)
        
    doc.pages = structured_pages
    doc.full_text = "\n\n".join(page.text for page in structured_pages if page.text)
    return doc
