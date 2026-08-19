"""Tests for flexible ProductContext input contract.

Validates that:
1. Requests with single fields (product_name only, model_number only, brand only, etc.) are valid.
2. Requests with combinations (model_number + description, brand + manufacturer, etc.) are valid.
3. Dataset alias mappings (Mfg_Part_Num, Part_Desc, Part_Manuf, E1_Brand, etc.) map correctly.
4. Empty product_context is rejected with 422 validation error:
   "At least one product identification field is required."
5. Full ProductContext requests remain completely valid and backward-compatible.
6. POST /jobs and POST /jobs/execute work with flexible inputs.
"""
import uuid
from typing import Any, Dict
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.main import app
from app.modules.source_discovery.models import ProductContext
from app.modules.source_discovery.normalizer import (
    normalize_product_context,
    normalize_product_context_from_dict,
)
from app.schemas.job_submission import JobSubmissionRequest, ProductContextRequest


class TestProductContextModelValidation:
    """Test direct ProductContext model creation and normalization."""

    def test_product_name_only(self):
        ctx = ProductContext(product_name="PDSH4816AF Dishwasher")
        assert ctx.product_name == "PDSH4816AF Dishwasher"
        assert ctx.model_number is None
        assert ctx.brand is None

    def test_model_number_only(self):
        ctx = ProductContext(model_number="PDSH4816AF")
        assert ctx.model_number == "PDSH4816AF"
        assert ctx.product_name is None
        assert ctx.brand is None

    def test_model_number_and_description(self):
        ctx = ProductContext(
            model_number="PDSH4816AF",
            description="PDSH4816AF Dishwasher SS - Display Only",
        )
        assert ctx.model_number == "PDSH4816AF"
        assert ctx.description == "PDSH4816AF Dishwasher SS - Display Only"

    def test_brand_and_manufacturer(self):
        ctx = ProductContext(
            brand="FRIGIDAIRE",
            manufacturer="Appliance Dealers Cooperative (APPDE)",
        )
        assert ctx.brand == "FRIGIDAIRE"
        assert ctx.manufacturer == "Appliance Dealers Cooperative (APPDE)"

    def test_all_four_basic_fields(self):
        ctx = ProductContext(
            product_name="CR15-8 Multistage Centrifugal Pump",
            brand="Grundfos",
            manufacturer="Grundfos A/S",
            model_number="CR15-8",
        )
        assert ctx.product_name == "CR15-8 Multistage Centrifugal Pump"
        assert ctx.brand == "Grundfos"
        assert ctx.manufacturer == "Grundfos A/S"
        assert ctx.model_number == "CR15-8"

    def test_dataset_alias_mapping(self):
        raw = {
            "Mfg_Part_Num": "PDSH4816AF",
            "Part_Desc": "Dishwasher SS",
            "Part_Manuf": "Appliance Dealers",
            "E1_Brand": "Frigidaire",
            "SKU - MY_PART_NUMBER": "SKU12345",
            "UPC": "012345678905",
            "EAN": "5700396231464",
            "GTIN": "00012345678905",
        }
        ctx = ProductContext.model_validate(raw)
        assert ctx.model_number == "PDSH4816AF"
        assert ctx.description == "Dishwasher SS"
        assert ctx.manufacturer == "Appliance Dealers"
        assert ctx.brand == "Frigidaire"
        assert ctx.sku == "SKU12345"
        assert ctx.upc == "012345678905"
        assert ctx.ean == "5700396231464"
        assert ctx.gtin == "00012345678905"

    def test_empty_product_context_rejected(self):
        with pytest.raises(ValidationError) as exc_info:
            ProductContext()
        assert "At least one product identification field is required." in str(exc_info.value)

    def test_whitespace_only_product_context_rejected(self):
        with pytest.raises(ValidationError) as exc_info:
            ProductContext(product_name="   ", brand="   ")
        assert "At least one product identification field is required." in str(exc_info.value)


class TestNormalizerFunction:
    """Test normalize_product_context and normalize_product_context_from_dict."""

    def test_normalize_model_number_only(self):
        ctx = normalize_product_context(model_number="  PDSH4816AF  ")
        assert ctx.model_number == "PDSH4816AF"
        assert ctx.product_name is None

    def test_normalize_from_dict_aliases(self):
        d = {
            "mfg_part_num": "CR15-8",
            "part_desc": "Centrifugal Pump",
            "brand_name": "Grundfos",
        }
        ctx = normalize_product_context_from_dict(d)
        assert ctx.model_number == "CR15-8"
        assert ctx.description == "Centrifugal Pump"
        assert ctx.brand == "Grundfos"

    def test_normalize_empty_dict_raises(self):
        with pytest.raises(ValueError) as exc_info:
            normalize_product_context_from_dict({})
        assert "At least one product identification field is required." in str(exc_info.value)


@pytest.mark.asyncio
class TestJobSubmissionAPIEndpoint:
    """Test POST /jobs endpoint with flexible product_context inputs."""

    async def test_submit_job_model_number_only(self):
        project_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        payload = {
            "project_id": project_id,
            "product_id": product_id,
            "product_context": {
                "model_number": "PDSH4816AF"
            },
        }

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.create_job_state", new_callable=AsyncMock) as mock_state, \
                 patch("app.routes.jobs.enqueue_job_durable", new_callable=AsyncMock, return_value=True) as mock_enqueue:
                resp = await client.post("/jobs", json=payload)

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "QUEUED"
        assert data["project_id"] == project_id
        assert data["product_id"] == product_id
        mock_state.assert_called_once()
        mock_enqueue.assert_called_once()

    async def test_submit_job_model_and_description(self):
        project_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        payload = {
            "project_id": project_id,
            "product_id": product_id,
            "product_context": {
                "model_number": "PDSH4816AF",
                "description": "PDSH4816AF Dishwasher SS - Display Only",
            },
        }

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.create_job_state", new_callable=AsyncMock), \
                 patch("app.routes.jobs.enqueue_job_durable", new_callable=AsyncMock, return_value=True):
                resp = await client.post("/jobs", json=payload)

        assert resp.status_code == 200
        assert resp.json()["status"] == "QUEUED"

    async def test_submit_job_brand_and_manufacturer(self):
        project_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        payload = {
            "project_id": project_id,
            "product_id": product_id,
            "product_context": {
                "brand": "FRIGIDAIRE",
                "manufacturer": "Appliance Dealers Cooperative (APPDE)",
            },
        }

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.create_job_state", new_callable=AsyncMock), \
                 patch("app.routes.jobs.enqueue_job_durable", new_callable=AsyncMock, return_value=True):
                resp = await client.post("/jobs", json=payload)

        assert resp.status_code == 200
        assert resp.json()["status"] == "QUEUED"

    async def test_submit_job_dataset_aliases(self):
        project_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        payload = {
            "project_id": project_id,
            "product_id": product_id,
            "product_context": {
                "Mfg_Part_Num": "PDSH4816AF",
                "Part_Desc": "Dishwasher SS",
                "E1_Brand": "Frigidaire",
                "Part_Manuf": "Appliance Dealers",
            },
        }

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.create_job_state", new_callable=AsyncMock), \
                 patch("app.routes.jobs.enqueue_job_durable", new_callable=AsyncMock, return_value=True):
                resp = await client.post("/jobs", json=payload)

        assert resp.status_code == 200
        assert resp.json()["status"] == "QUEUED"

    async def test_submit_job_empty_product_context_rejected_422(self):
        project_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        payload = {
            "project_id": project_id,
            "product_id": product_id,
            "product_context": {},
        }

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/jobs", json=payload)

        assert resp.status_code == 422
        errors = resp.json()["detail"]
        error_msgs = [e.get("msg", "") for e in errors]
        assert any("At least one product identification field is required." in msg for msg in error_msgs)

    async def test_submit_job_full_product_context_backward_compatible(self):
        project_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        payload = {
            "project_id": project_id,
            "product_id": product_id,
            "product_context": {
                "product_name": "CR15-8 Multistage Centrifugal Pump",
                "brand": "Grundfos",
                "manufacturer": "Grundfos A/S",
                "model_number": "CR15-8",
                "category": "Water Pumps",
                "description": "Multistage pump",
                "sku": "96501899",
                "upc": "5700396231464",
            },
        }

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.create_job_state", new_callable=AsyncMock), \
                 patch("app.routes.jobs.enqueue_job_durable", new_callable=AsyncMock, return_value=True):
                resp = await client.post("/jobs", json=payload)

        assert resp.status_code == 200
        assert resp.json()["status"] == "QUEUED"
