"""Unit & integration tests for read-only FastAPI endpoints:
- GET /products/{product_id}/intelligence
- GET /reports/{report_id}
- GET /jobs/{job_id}/result
"""
import json
import uuid
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.product_intelligence.canonical_report import (
    CanonicalAttributeField,
    CanonicalConflict,
    CanonicalProductFields,
    CanonicalProvenanceEntry,
    CanonicalQualityMetrics,
    CanonicalValidationResult,
    ProductIntelligenceResponse,
)
from app.services.storage.service import GetResult, InMemoryStorage, get_storage_service


def _sample_canonical_response(job_id: str, product_id: str) -> Dict[str, Any]:
    """Build a sample canonical ProductIntelligenceResponse payload."""
    resp = ProductIntelligenceResponse(
        request_id=job_id,
        schema_version="0.1.0",
        product=CanonicalProductFields(
            mpn=CanonicalAttributeField(value="CR15-8", confidence=0.95, status="candidate"),
            brand=CanonicalAttributeField(value="Grundfos", confidence=0.95, status="candidate"),
            manufacturer=CanonicalAttributeField(value="Grundfos A/S", confidence=0.90, status="verified"),
            title=CanonicalAttributeField(value="CR15-8 Multistage Centrifugal Pump", confidence=0.95),
            category=None,
            attributes={
                "rated_flow": CanonicalAttributeField(
                    value="17 m³/h",
                    normalized_value="17 m³/h",
                    confidence=0.95,
                    status="verified",
                    sources=[
                        CanonicalProvenanceEntry(
                            source_type="web_search",
                            url="https://www.grundfos.com/product/cr15-8",
                            evidence="Rated flow: 17 m³/h",
                            stage="extraction",
                        )
                    ],
                ),
                "power": CanonicalAttributeField(
                    value="15 kW",
                    normalized_value="15 kW",
                    confidence=0.90,
                    status="candidate",
                ),
            },
        ),
        quality=CanonicalQualityMetrics(
            completeness=0.95,
            verification=1.0,
            conflict=0.90,
            documentation_coverage=0.80,
            overall_product_health=0.89,
            needs_human_review=False,
        ),
        provenance=[
            CanonicalProvenanceEntry(
                source_type="web_search",
                url="https://www.grundfos.com/product/cr15-8",
                evidence="Rated flow: 17 m³/h",
                stage="extraction",
            )
        ],
        conflicts=[],
        validation=CanonicalValidationResult(status="valid", errors=[], warnings=[]),
    )
    return resp.model_dump()


def _mock_db_session(rows_by_query: Dict[str, Any]):
    """Helper to mock get_session_factory with custom query results."""
    mock_session = AsyncMock()

    async def execute_side_effect(statement, params=None):
        sql = str(statement).strip()
        mock_result = MagicMock()
        
        for key_pattern, result_data in rows_by_query.items():
            if key_pattern in sql:
                if isinstance(result_data, list):
                    mock_result.mappings.return_value.all.return_value = result_data
                    mock_result.mappings.return_value.first.return_value = result_data[0] if result_data else None
                else:
                    mock_result.mappings.return_value.first.return_value = result_data
                    mock_result.mappings.return_value.all.return_value = [result_data] if result_data else []
                return mock_result

        mock_result.mappings.return_value.first.return_value = None
        mock_result.mappings.return_value.all.return_value = []
        return mock_result

    mock_session.execute = AsyncMock(side_effect=execute_side_effect)

    mock_factory = MagicMock()
    mock_factory.return_value.__aenter__.return_value = mock_session
    mock_factory.return_value.__aexit__.return_value = None
    return mock_factory


@pytest.mark.asyncio
class TestProductsReadEndpoint:
    """Test GET /products/{product_id}/intelligence."""

    async def test_get_product_intelligence_success(self):
        product_id = str(uuid.uuid4())
        job_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        storage_path = f"reports/{project_id}/{product_id}/{job_id}/product_intelligence_report.json"

        canonical_payload = _sample_canonical_response(job_id, product_id)
        storage = get_storage_service()
        await storage.put_object(storage_path, json.dumps(canonical_payload).encode("utf-8"))

        db_rows = {
            "FROM reports": {
                "id": str(uuid.uuid4()),
                "product_id": product_id,
                "project_id": project_id,
                "job_id": job_id,
                "report_type": "COMPLIANCE",
                "report_format": "JSON",
                "status": "COMPLETED",
                "storage_path": storage_path,
                "file_size": len(json.dumps(canonical_payload)),
            }
        }
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.products.get_session_factory", return_value=factory):
                resp = await client.get(f"/products/{product_id}/intelligence")

        assert resp.status_code == 200
        data = resp.json()
        assert data["schema_version"] == "0.1.0"
        assert data["request_id"] == job_id
        assert data["product"]["brand"]["value"] == "Grundfos"
        assert "rated_flow" in data["product"]["attributes"]
        assert data["product"]["attributes"]["rated_flow"]["value"] == "17 m³/h"
        assert data["quality"]["completeness"] == 0.95

    async def test_get_product_intelligence_not_found(self):
        product_id = str(uuid.uuid4())
        db_rows = {
            "FROM reports": None,
            "FROM products": None,
        }
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.products.get_session_factory", return_value=factory):
                resp = await client.get(f"/products/{product_id}/intelligence")

        assert resp.status_code == 404
        assert f"Product {product_id} not found" in resp.json()["detail"]

    async def test_get_product_intelligence_exists_but_no_report(self):
        product_id = str(uuid.uuid4())
        db_rows = {
            "FROM reports": None,
            "FROM products": {"id": product_id, "product_name": "Test Pump", "brand": "Grundfos"},
        }
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.products.get_session_factory", return_value=factory):
                resp = await client.get(f"/products/{product_id}/intelligence")

        assert resp.status_code == 404
        assert "No completed product intelligence report found" in resp.json()["detail"]


@pytest.mark.asyncio
class TestJobsResultEndpoint:
    """Test GET /jobs/{job_id}/result."""

    async def test_get_job_result_success(self):
        job_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        storage_path = f"reports/{project_id}/{product_id}/{job_id}/product_intelligence_report.json"

        canonical_payload = _sample_canonical_response(job_id, product_id)
        storage = get_storage_service()
        await storage.put_object(storage_path, json.dumps(canonical_payload).encode("utf-8"))

        db_rows = {
            "FROM jobs": {
                "id": job_id,
                "product_id": product_id,
                "project_id": project_id,
                "status": "COMPLETED",
                "error_message": None,
            },
            "FROM reports": {
                "storage_path": storage_path,
                "status": "COMPLETED",
            },
        }
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.get_session_factory", return_value=factory):
                resp = await client.get(f"/jobs/{job_id}/result")

        assert resp.status_code == 200
        data = resp.json()
        assert data["schema_version"] == "0.1.0"
        assert data["request_id"] == job_id
        assert data["product"]["mpn"]["value"] == "CR15-8"
        assert data["product"]["attributes"]["rated_flow"]["value"] == "17 m³/h"

    async def test_get_job_result_not_found(self):
        job_id = str(uuid.uuid4())
        db_rows = {"FROM jobs": None}
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.get_session_factory", return_value=factory), \
                 patch("app.routes.jobs.get_job_state", new_callable=AsyncMock, return_value=None):
                resp = await client.get(f"/jobs/{job_id}/result")

        assert resp.status_code == 404
        assert f"Job {job_id} not found" in resp.json()["detail"]

    async def test_get_job_result_not_completed_in_progress(self):
        job_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        db_rows = {
            "FROM jobs": {
                "id": job_id,
                "product_id": product_id,
                "status": "IN_PROGRESS",
                "error_message": None,
            }
        }
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.get_session_factory", return_value=factory):
                resp = await client.get(f"/jobs/{job_id}/result")

        assert resp.status_code == 409
        assert "not completed (current status: IN_PROGRESS)" in resp.json()["detail"]

    async def test_get_job_result_failed(self):
        job_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        db_rows = {
            "FROM jobs": {
                "id": job_id,
                "product_id": product_id,
                "status": "FAILED",
                "error_message": "Network timeout fetching sources",
            }
        }
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.jobs.get_session_factory", return_value=factory):
                resp = await client.get(f"/jobs/{job_id}/result")

        assert resp.status_code == 409
        assert "Job" in resp.json()["detail"]
        assert "failed: Network timeout fetching sources" in resp.json()["detail"]


@pytest.mark.asyncio
class TestReportsReadEndpoint:
    """Test GET /reports/{report_id}."""

    async def test_get_report_success_with_content(self):
        report_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        job_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        storage_path = f"reports/{project_id}/{product_id}/{job_id}/product_intelligence_report.json"

        canonical_payload = _sample_canonical_response(job_id, product_id)
        storage = get_storage_service()
        await storage.put_object(storage_path, json.dumps(canonical_payload).encode("utf-8"))

        db_rows = {
            "FROM reports": {
                "id": report_id,
                "product_id": product_id,
                "project_id": project_id,
                "job_id": job_id,
                "report_type": "COMPLIANCE",
                "report_format": "JSON",
                "status": "COMPLETED",
                "storage_path": storage_path,
                "file_size": 12345,
                "created_at": "2026-08-18T22:00:00Z",
                "updated_at": "2026-08-18T22:01:00Z",
            }
        }
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.reports.get_session_factory", return_value=factory):
                resp = await client.get(f"/reports/{report_id}")

        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == report_id
        assert data["product_id"] == product_id
        assert data["job_id"] == job_id
        assert data["status"] == "COMPLETED"
        assert data["storage_path"] == storage_path
        assert data["file_size"] == 12345
        assert data["content"] is not None
        assert data["content"]["schema_version"] == "0.1.0"
        assert data["content"]["product"]["brand"]["value"] == "Grundfos"

    async def test_get_report_pending_without_content(self):
        report_id = str(uuid.uuid4())
        product_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())

        db_rows = {
            "FROM reports": {
                "id": report_id,
                "product_id": product_id,
                "project_id": project_id,
                "job_id": None,
                "report_type": "COMPLIANCE",
                "report_format": "JSON",
                "status": "PENDING",
                "storage_path": None,
                "file_size": None,
                "created_at": "2026-08-18T22:00:00Z",
                "updated_at": "2026-08-18T22:00:00Z",
            }
        }
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.reports.get_session_factory", return_value=factory):
                resp = await client.get(f"/reports/{report_id}")

        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == report_id
        assert data["status"] == "PENDING"
        assert data["content"] is None

    async def test_get_report_not_found(self):
        report_id = str(uuid.uuid4())
        db_rows = {"FROM reports": None}
        factory = _mock_db_session(db_rows)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            with patch("app.routes.reports.get_session_factory", return_value=factory):
                resp = await client.get(f"/reports/{report_id}")

        assert resp.status_code == 404
        assert f"Report {report_id} not found" in resp.json()["detail"]


@pytest.mark.asyncio
class TestExistingEndpointsCompatibility:
    """Ensure existing health and job endpoints continue working unaffected."""

    async def test_health_live(self):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    async def test_health_ready(self):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/health/ready")
        assert resp.status_code in (200, 503)
