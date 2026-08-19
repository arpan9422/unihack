"""OCR abstraction layer for document parsing.

This module provides a clean abstraction for OCR engines, allowing
the document parsing module to use OCR as a fallback when text-layer
extraction is insufficient.

The primary OCR engine is PaddleOCR as specified in the AI backend plan.
If PaddleOCR is not available, the module reports explicit errors.

This module does NOT:
- Call LLMs
- Call Ollama
- Perform web searches
- Call the web acquisition service directly
- Perform attribute extraction
- Perform embeddings
- Fabricate text
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# OCR Engine Abstraction
# ---------------------------------------------------------------------------

class OCREngine(ABC):
    """Abstract base class for OCR engines.

    All OCR engines must implement the ocr_page method.
    """

    @abstractmethod
    def ocr_page(
        self,
        page_image: bytes,
        page_number: int,
    ) -> Tuple[str, float]:
        """Perform OCR on a single page image.

        Args:
            page_image: Raw image bytes (PNG/JPEG).
            page_number: Page number for provenance.

        Returns:
            Tuple of (extracted_text, confidence_score).
            confidence_score is between 0.0 and 1.0.

        Raises:
            OCREngineError: If OCR fails.
        """
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the OCR engine is available.

        Returns:
            True if the engine can be used.
        """
        ...


# ---------------------------------------------------------------------------
# OCR Exceptions
# ---------------------------------------------------------------------------

class OCREngineError(Exception):
    """Base exception for OCR engine errors."""


class OCRNotAvailableError(OCREngineError):
    """Raised when the OCR engine is not available."""


class OCRFailedError(OCREngineError):
    """Raised when OCR fails."""


# ---------------------------------------------------------------------------
# PaddleOCR Engine
# ---------------------------------------------------------------------------

class PaddleOCREngine(OCREngine):
    """PaddleOCR engine implementation.

    This engine uses PaddleOCR for text extraction from images.
    Requires paddleocr package to be installed.
    """

    def __init__(self) -> None:
        """Initialize PaddleOCR engine."""
        self._paddleocr = None
        self._available: Optional[bool] = None

    def _try_import(self) -> bool:
        """Try to import PaddleOCR.

        Returns:
            True if import succeeded.
        """
        if self._paddleocr is not None:
            return True

        try:
            from paddleocr import PaddleOCR
            self._paddleocr = PaddleOCR
            return True
        except ImportError:
            logger.debug("PaddleOCR not installed")
            return False
        except Exception as exc:
            logger.warning("PaddleOCR import failed: %s", exc)
            return False

    def is_available(self) -> bool:
        """Check if PaddleOCR is available.

        Returns:
            True if paddleocr package is installed and usable.
        """
        if self._available is None:
            self._available = self._try_import()
        return self._available

    def ocr_page(
        self,
        page_image: bytes,
        page_number: int,
    ) -> Tuple[str, float]:
        """Perform OCR using PaddleOCR.

        Args:
            page_image: Raw image bytes.
            page_number: Page number for provenance.

        Returns:
            Tuple of (extracted_text, confidence_score).

        Raises:
            OCRNotAvailableError: If PaddleOCR is not installed.
            OCRFailedError: If OCR fails.
        """
        if not self.is_available():
            raise OCRNotAvailableError(
                "PaddleOCR is not installed. "
                "Install with: pip install paddleocr paddlepaddle"
            )

        try:
            # Initialize PaddleOCR with updated API (PaddleOCR 3.x)
            ocr = self._paddleocr(use_textline_orientation=True, lang="en")

            # Use predict() (new API) with fallback to ocr() (deprecated)
            if hasattr(ocr, 'predict'):
                result = ocr.predict(page_image)
            else:
                result = ocr.ocr(page_image, cls=True)

            # Handle PaddleOCR 3.x result format (generator/list of dicts)
            text_parts: List[str] = []
            confidences: List[float] = []

            if result is None:
                return "", 0.0

            # PaddleOCR 3.x returns a generator of dicts
            for item in result:
                if isinstance(item, dict):
                    # New format: {'rec_text': '...', 'rec_score': 0.95, ...}
                    text = item.get('rec_text', '') or item.get('text', '')
                    confidence = item.get('rec_score', 0.0) or item.get('score', 0.0)
                    if text:
                        text_parts.append(text)
                        confidences.append(float(confidence))
                elif isinstance(item, (list, tuple)) and len(item) >= 2:
                    # Old format: [(text, confidence), ...]
                    text = item[0] if isinstance(item[0], str) else str(item[0])
                    confidence = item[1] if isinstance(item[1], (int, float)) else 0.0
                    if text:
                        text_parts.append(text)
                        confidences.append(float(confidence))

            full_text = " ".join(text_parts)
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

            return full_text, avg_confidence

        except Exception as exc:
            raise OCRFailedError(f"PaddleOCR failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Fake OCR Engine (for testing)
# ---------------------------------------------------------------------------

class FakeOCREngine(OCREngine):
    """Fake OCR engine for testing.

    Returns deterministic results without requiring real OCR.
    """

    def __init__(
        self,
        text_per_page: Optional[List[str]] = None,
        confidence: float = 0.95,
    ) -> None:
        """Initialize fake OCR engine.

        Args:
            text_per_page: Optional list of text for each page.
            confidence: Confidence score to return.
        """
        self._text_per_page = text_per_page or []
        self._confidence = confidence

    def is_available(self) -> bool:
        """Fake engine is always available."""
        return True

    def ocr_page(
        self,
        page_image: bytes,
        page_number: int,
    ) -> Tuple[str, float]:
        """Return fake OCR results.

        Args:
            page_image: Raw image bytes (ignored).
            page_number: Page number to select text.

        Returns:
            Tuple of (extracted_text, confidence_score).
        """
        idx = page_number - 1
        if 0 <= idx < len(self._text_per_page):
            return self._text_per_page[idx], self._confidence
        return f"OCR text for page {page_number}", self._confidence


# ---------------------------------------------------------------------------
# Singleton / Factory
# ---------------------------------------------------------------------------

_ocr_engine: Optional[OCREngine] = None


def get_ocr_engine() -> OCREngine:
    """Return the OCR engine singleton.

    Returns:
        OCREngine instance (PaddleOCR if available, else raises).
    """
    global _ocr_engine
    if _ocr_engine is None:
        engine = PaddleOCREngine()
        if engine.is_available():
            _ocr_engine = engine
        else:
            raise OCRNotAvailableError(
                "No OCR engine available. "
                "Install PaddleOCR: pip install paddleocr paddlepaddle"
            )
    return _ocr_engine


def get_ocr_engine_or_none() -> Optional[OCREngine]:
    """Return the OCR engine singleton, or None if not available.

    Returns:
        OCREngine instance or None.
    """
    global _ocr_engine
    if _ocr_engine is None:
        engine = PaddleOCREngine()
        if engine.is_available():
            _ocr_engine = engine
    return _ocr_engine
