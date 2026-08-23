import logging
from typing import List

from app.modules.source_discovery.models import ProductContext, RelevanceFilterResult
from app.services.llm.base import LLMService
from app.services.web_acquisition.models import SearchResult

logger = logging.getLogger(__name__)


class RelevanceFilter:
    """Uses an LLM to semantically filter search results against a product context."""

    def __init__(self, llm_service: LLMService) -> None:
        self._llm = llm_service

    async def filter(
        self,
        results: List[SearchResult],
        product_context: ProductContext,
    ) -> List[str]:
        """Filter a list of SearchResults using the LLM and return the relevant URLs.

        Args:
            results: List of search results to evaluate.
            product_context: The product we are looking for.

        Returns:
            A list of URLs from the results that the LLM deemed highly relevant.
        """
        if not results:
            return []

        # Build product context block
        ctx_parts = []
        if product_context.brand or product_context.manufacturer:
            ctx_parts.append(f"Brand: {product_context.brand or product_context.manufacturer}")
        if product_context.product_name:
            ctx_parts.append(f"Product Name: {product_context.product_name}")
        if product_context.model_number:
            ctx_parts.append(f"Model Number (MPN): {product_context.model_number}")
        if product_context.sku:
            ctx_parts.append(f"SKU: {product_context.sku}")
        if product_context.category:
            ctx_parts.append(f"Category: {product_context.category}")
        if product_context.description:
            ctx_parts.append(f"Description: {product_context.description}")
        
        ctx_text = "\n".join(ctx_parts)

        # Build results block
        res_parts = []
        for i, res in enumerate(results):
            res_parts.append(f"[{i+1}] Title: {res.title}")
            res_parts.append(f"URL: {res.url}")
            res_parts.append(f"Snippet: {res.description}\n")
        
        res_text = "\n".join(res_parts)

        prompt = (
            "You are an expert product researcher. Your task is to review a list of web search results "
            "and select ONLY the URLs that are highly relevant to the specific product requested.\n\n"
            "PRODUCT CONTEXT:\n"
            f"{ctx_text}\n\n"
            "SEARCH RESULTS:\n"
            f"{res_text}\n"
            "INSTRUCTIONS:\n"
            "- Extract and return a list of URLs from the search results that represent the requested product or are highly related to it.\n"
            "- It is acceptable to include slightly relevant official product line pages, technical documents, or category pages if they are likely to contain specifications for the requested product.\n"
            "- Do not be overly strict. If a result seems like a highly useful technical source or official page, include it even if the exact MPN is missing from the snippet.\n"
            "- Return ONLY the list of valid URLs."
        )

        try:
            print("[RelevanceFilter] Sending search results to LLM for relevancy check...")
            # We use the default temperature (usually 0.0 for structured output)
            result = await self._llm.structured_output(
                messages=[{"role": "user", "content": prompt}],
                schema=RelevanceFilterResult,
            )
            print(f"[RelevanceFilter] LLM approved {len(result.relevant_urls)} URLs as highly relevant.")
            return result.relevant_urls
        except Exception as e:
            logger.warning("LLM relevance filtering failed: %s. Falling back to accepting all URLs.", e)
            # Fallback in case the LLM errors out
            return [res.url for res in results]
