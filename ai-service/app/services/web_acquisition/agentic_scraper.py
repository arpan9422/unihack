import os
import logging
import asyncio
from typing import TypedDict, Optional, List, Dict, Any
from pydantic import BaseModel, Field

from playwright.async_api import async_playwright, Page
from langgraph.graph import StateGraph, END
from app.services.llm.base import LLMService
import html2text

logger = logging.getLogger(__name__)


class ScraperAction(BaseModel):
    action_type: str = Field(
        ...,
        description="The type of action to take. Options: 'click', 'wait', 'done'."
    )
    selector: Optional[str] = Field(
        None,
        description="Playwright selector to click (use text='...' format for text-based clicks)."
    )
    wait_time_ms: Optional[int] = Field(
        None,
        description="Time to wait in ms, if action_type is 'wait'."
    )
    reasoning: str = Field(..., description="Why this action was chosen.")


class AgentState(TypedDict):
    url: str
    step: int
    max_steps: int
    is_done: bool
    markdown_result: str
    fallback_markdown: str
    artifacts: List[Dict[str, str]]
    error: str
    history: List[str]


class AgenticScraper:
    """An autonomous agent that uses LangGraph and Playwright to scrape dynamic sites."""

    def __init__(self, llm_service: LLMService):
        self.llm = llm_service
        self.ws_endpoint = os.environ.get("BROWSER_WS_ENDPOINT", "ws://localhost:3000")
        self.headless = os.environ.get("PLAYWRIGHT_HEADLESS", "true").lower() == "true"

    async def scrape(self, url: str) -> Dict[str, Any]:
        """Run the LangGraph agent to scrape the URL.
        
        If the first attempt fails (e.g. browser context closed), the page
        is reloaded once and the agent retries. After 2 failures, it gives up.
        
        Returns:
            Dict with 'markdown' (str) and 'artifacts' (list of {url, title} dicts).
        """
        logger.info(f"[AgenticScraper] ========== START SCRAPING ==========")
        logger.info(f"[AgenticScraper] URL: {url}")
        logger.info(f"[AgenticScraper] Browserless endpoint: {self.ws_endpoint}")
        logger.info(f"[AgenticScraper] Headless mode: {self.headless}")

        try:
            async with async_playwright() as p:
                # --- Connect to browser ---
                if self.ws_endpoint and self.ws_endpoint.startswith("ws"):
                    endpoint = self.ws_endpoint
                    if "?" not in endpoint:
                        endpoint += "?stealth=true"
                    elif "stealth" not in endpoint:
                        endpoint += "&stealth=true"
                    logger.info(f"[AgenticScraper] Connecting to remote browser via CDP: {endpoint}")
                    browser = await p.chromium.connect_over_cdp(endpoint)
                    logger.info("[AgenticScraper] ✅ Connected to remote browser")
                else:
                    logger.info("[AgenticScraper] Launching local Chromium browser")
                    browser = await p.chromium.launch(headless=self.headless, args=["--disable-blink-features=AutomationControlled"])
                    logger.info("[AgenticScraper] ✅ Local browser launched")

                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
                
                # Add stealth scripts to hide playwright attributes
                await context.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    });
                """)
                
                page = await context.new_page()
                logger.info("[AgenticScraper] ✅ New browser page created")

                # --- Attempt 1: Navigate and scrape ---
                result = await self._attempt_scrape(page, url, attempt=1)
                if result is not None:
                    await browser.close()
                    return result

                # --- Attempt 2: Reload page and retry once ---
                logger.warning(f"[AgenticScraper] ⚠️ First attempt failed for {url}. Reloading page for retry...")
                try:
                    await page.reload(wait_until="domcontentloaded", timeout=120000)
                    logger.info("[AgenticScraper] ✅ Page reloaded successfully for retry")
                    await page.wait_for_timeout(3000)
                except Exception as reload_err:
                    logger.error(f"[AgenticScraper] ❌ Page reload also failed: {reload_err}")
                    await browser.close()
                    raise Exception(f"Both scrape attempts failed for {url}")

                result = await self._attempt_scrape(page, url, attempt=2)
                await browser.close()
                if result is not None:
                    return result

                raise Exception(f"Both scrape attempts failed for {url}")
        except Exception as e:
            logger.error(f"[AgenticScraper] ❌ Scraping completely failed for {url}: {e}")
            raise

    async def _attempt_scrape(self, page: Page, url: str, attempt: int) -> Optional[Dict[str, Any]]:
        """Single scrape attempt. Returns result dict or None on failure."""
        logger.info(f"[AgenticScraper] --- Attempt {attempt} for {url} ---")
        try:
            # Navigate
            logger.info(f"[AgenticScraper] [Attempt {attempt}] Navigating to {url} (timeout=120s)...")
            await page.goto(url, wait_until="domcontentloaded", timeout=120000)
            logger.info(f"[AgenticScraper] [Attempt {attempt}] ✅ Page loaded successfully")

            # Wait for React/NextJS hydration
            logger.info(f"[AgenticScraper] [Attempt {attempt}] Waiting 3s for JS hydration...")
            await page.wait_for_timeout(3000)

            # Log page title for debugging
            try:
                title = await page.title()
                logger.info(f"[AgenticScraper] [Attempt {attempt}] Page title: '{title}'")
            except Exception:
                logger.warning(f"[AgenticScraper] [Attempt {attempt}] Could not read page title")

            # Build LangGraph and run agent
            graph = self._build_graph(page)

            state: AgentState = {
                "url": url,
                "step": 0,
                "max_steps": 5,
                "is_done": False,
                "markdown_result": "",
                "fallback_markdown": "",
                "artifacts": [],
                "error": "",
                "history": [],
            }

            logger.info(f"[AgenticScraper] [Attempt {attempt}] Starting LangGraph agent loop (max_steps=5)...")
            final_state = await graph.ainvoke(state)
            logger.info(f"[AgenticScraper] [Attempt {attempt}] LangGraph loop completed")

            err = final_state.get("error", "")
            if err and err != "cloudflare_blocked":
                logger.error(f"[AgenticScraper] [Attempt {attempt}] Agent error: {err}")
                return None  # Signal failure so retry kicks in

            if err == "cloudflare_blocked":
                logger.warning(f"[AgenticScraper] [Attempt {attempt}] ⛔ Cloudflare blocked — returning empty result")
                return {
                    "markdown": "",
                    "artifacts": [],
                    "error": "cloudflare: access denied",
                }

            artifacts = final_state.get("artifacts", [])
            md_len = len(final_state.get("markdown_result", ""))
            logger.info(
                f"[AgenticScraper] [Attempt {attempt}] ✅ Done scraping {url} | "
                f"markdown_len={md_len} | artifacts_found={len(artifacts)}"
            )
            if artifacts:
                for i, art in enumerate(artifacts):
                    logger.info(f"[AgenticScraper]   📄 Artifact {i+1}: title='{art.get('title')}' url={art.get('url')}")
            else:
                logger.info("[AgenticScraper]   ℹ️  No PDF artifacts found on this page.")

            return {
                "markdown": final_state.get("markdown_result", ""),
                "artifacts": artifacts,
            }
        except Exception as e:
            logger.error(f"[AgenticScraper] [Attempt {attempt}] ❌ Failed: {e}")
            return None  # Signal failure for retry

    def _build_graph(self, page: Page):
        """Build the LangGraph state machine, injecting the Playwright Page."""

        async def _is_blocked_page(page: Page) -> bool:
            """Return True if the page appears to be a bot-challenge or Cloudflare block."""
            try:
                title = (await page.title()).lower()
                url = page.url.lower()
                blocked_patterns = [
                    "just a moment", "cloudflare", "attention required",
                    "access denied", "403 forbidden", "captcha", "robot check",
                    "human verification", "ddos protection",
                ]
                return any(p in title or p in url for p in blocked_patterns)
            except Exception:
                return False

        async def evaluate_node(state: AgentState) -> AgentState:
            logger.info(f"[AgenticScraper] Step {state['step']}: Evaluating page state...")

            # Early exit: detect Cloudflare / bot-challenge pages
            if await _is_blocked_page(page):
                logger.warning(f"[AgenticScraper] ⛔ Cloudflare/bot-challenge detected at {state['url']} — skipping.")
                state["is_done"] = True
                state["error"] = "cloudflare_blocked"
                return state

            # Auto-hide and remove common cookie/GDPR consent banners that intercept clicks
            hide_cookie_banners_js = """() => {
                const selectors = [
                    '[id*="cookie"]', '[class*="cookie"]', '[id*="consent"]', '[class*="consent"]',
                    '#CybotCookiebotDialog', '.CybotCookiebotDialog',
                    '[id*="onetrust"]', '[class*="onetrust"]',
                    '#usercentrics-root', '.cookie-disclaimer'
                ];
                document.querySelectorAll(selectors.join(', ')).forEach(el => {
                    try {
                        el.remove();
                    } catch(e) {}
                });
            }"""
            try:
                await page.evaluate(hide_cookie_banners_js)
            except Exception:
                pass

            # Extract page text for the LLM
            page_text = await page.evaluate("() => document.body ? document.body.innerText : ''")
            page_text = page_text[:5000] if page_text else ""
            
            # Save fallback markdown in case the page closes during a click
            try:
                html = await page.content()
                h2t = html2text.HTML2Text()
                h2t.ignore_links = False
                h2t.ignore_images = True
                state["fallback_markdown"] = h2t.handle(html)
            except Exception:
                pass

            # Extract actionable elements
            actionable_js = """() => {
                let elements = document.querySelectorAll('button, a, [role="button"], [role="tab"], .show-more');
                let result = [];
                elements.forEach(el => {
                    let text = el.innerText ? el.innerText.trim() : "";
                    if (text.length > 0 && text.length < 50) {
                        result.push(text);
                    }
                });
                return Array.from(new Set(result)).join(', ');
            }"""
            actionable_elements = await page.evaluate(actionable_js)

            prompt = (
                "You are an autonomous web scraper agent navigating a dynamic React/NextJS website.\n"
                f"URL: {state['url']}\n"
                f"History of actions taken: {state['history']}\n\n"
                "CURRENT PAGE TEXT (Truncated):\n"
                f"{page_text}\n\n"
                "AVAILABLE BUTTONS/LINKS YOU CAN CLICK:\n"
                f"{actionable_elements}\n\n"
                "Your goal is to ensure all relevant product information is loaded on the screen. "
                "If the page looks fully loaded and contains the product details, output 'done'. "
                "If you need to click a button (like 'View Specs', 'Show More', or 'Load Details'), output 'click'. "
                "CRITICAL: For the selector, you MUST use Playwright's text selector format, e.g. text=\"View Specs\". "
                "Do NOT use pseudo-classes like :contains(). Use exactly one of the available buttons listed above."
            )

            try:
                decision = await self.llm.structured_output(
                    messages=[{"role": "user", "content": prompt}],
                    schema=ScraperAction
                )

                logger.info(f"[AgenticScraper] LLM Decision: {decision.action_type} - {decision.reasoning}")

                if decision.action_type == "done":
                    state["is_done"] = True
                elif decision.action_type == "click" and decision.selector:
                    try:
                        selector = decision.selector
                        raw_text = decision.selector
                        if not selector.startswith("text=") and not selector.startswith(".") and not selector.startswith("#") and not selector.startswith("//"):
                            if not (selector.startswith('"') and selector.endswith('"')) and not (selector.startswith("'") and selector.endswith("'")):
                                selector = f'text="{selector}"'
                                
                        try:
                            # Try playwright strict click with short timeout
                            await page.click(selector, timeout=3000, force=True)
                        except Exception:
                            # Fallback to JS click to bypass visibility/actionability checks
                            js_click = f"""() => {{
                                let elements = Array.from(document.querySelectorAll('button, a, [role="button"]'));
                                let el = elements.find(e => e.innerText && e.innerText.trim() === `{raw_text}`);
                                if (el) el.click();
                            }}"""
                            await page.evaluate(js_click)
                            
                        await page.wait_for_timeout(2000)
                        state["history"].append(f"Clicked {selector}")
                    except Exception as e:
                        logger.warning(f"Failed to click {decision.selector}: {e}")
                        state["history"].append(f"Failed to click {decision.selector}")
                elif decision.action_type == "wait":
                    wait_ms = decision.wait_time_ms or 2000
                    await page.wait_for_timeout(wait_ms)
                    state["history"].append(f"Waited {wait_ms}ms")

            except Exception as e:
                logger.error(f"LLM Evaluation failed: {e}")
                state["error"] = str(e)
                state["is_done"] = True

            state["step"] += 1
            if state["step"] >= state["max_steps"]:
                state["is_done"] = True

            return state

        async def extract_node(state: AgentState) -> AgentState:
            logger.info("[AgenticScraper] Extracting final markdown and scanning for PDF artifacts...")
            try:
                html = await page.content()
                h2t = html2text.HTML2Text()
                h2t.ignore_links = False
                h2t.ignore_images = True
                markdown = h2t.handle(html)
                state["markdown_result"] = markdown
            except Exception as e:
                logger.warning(f"[AgenticScraper] Page content read failed (context closed?): {e}. Using fallback.")
                if state.get("fallback_markdown"):
                    state["markdown_result"] = state["fallback_markdown"]
                    state["error"] = "" # Clear error since we have fallback
                else:
                    state["error"] = f"Extraction failed completely: {e}"
                    return state

            try:
                # --- PDF Artifact Discovery ---
                # Only collect PDFs whose text or URL contains spec/datasheet/manual/brochure/warranty
                extract_pdf_js = """() => {
                    let links = document.querySelectorAll('a[href$=".pdf"], a[href*=".pdf?"]');
                    let artifacts = [];
                    links.forEach(a => {
                        let text = (a.innerText || "").toLowerCase();
                        let href = (a.href || "").toLowerCase();
                        let keywords = ['brochure', 'datasheet', 'data sheet', 'manual', 'spec', 'specification', 'warranty', 'install'];
                        let matches = keywords.some(kw => text.includes(kw) || href.includes(kw));
                        if (matches) {
                            artifacts.push({ url: a.href, title: a.innerText.trim() || href.split('/').pop() });
                        }
                    });

                    // Deduplicate by URL
                    const unique = [];
                    const seen = new Set();
                    for (const item of artifacts) {
                        if (!seen.has(item.url)) {
                            seen.add(item.url);
                            unique.push(item);
                        }
                    }
                    return unique.slice(0, 3); // Max 3 per page
                }"""

                artifacts = await page.evaluate(extract_pdf_js)
                state["artifacts"] = artifacts

                # Always log artifact discovery results
                logger.info(
                    f"[AgenticScraper] PDF artifact scan complete for {state['url']}: "
                    f"found {len(artifacts)} matching artifacts"
                )
                if artifacts:
                    for art in artifacts:
                        logger.info(f"[AgenticScraper]   📄 {art.get('title', 'N/A')} → {art.get('url')}")
                else:
                    logger.info("[AgenticScraper]   ℹ️  No spec/datasheet/manual PDFs found on this page.")

            except Exception as e:
                logger.error(f"[AgenticScraper] Extraction failed: {e}")
                state["error"] = f"Extraction failed: {e}"
            return state

        def should_continue(state: AgentState) -> str:
            if state["is_done"]:
                return "extract"
            return "evaluate"

        workflow = StateGraph(AgentState)

        workflow.add_node("evaluate", evaluate_node)
        workflow.add_node("extract", extract_node)

        workflow.set_entry_point("evaluate")
        workflow.add_conditional_edges("evaluate", should_continue, {
            "extract": "extract",
            "evaluate": "evaluate",
        })
        workflow.add_edge("extract", END)

        return workflow.compile()
