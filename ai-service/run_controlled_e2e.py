"""Controlled Real End-to-End Validation Runner.

Executes a single controlled real pipeline run:
- project_id: 42619f2c-6243-41f8-96b7-f19f3c54bf8c
- product: Grundfos CR15-8 Multistage Centrifugal Pump
- max_selected: 3
- feedback_max_rounds: 1
- persist: True (S3 + PostgreSQL + Neo4j + Qdrant)
"""
import asyncio
import json
import os
import sys
import uuid
import psutil
from dotenv import load_dotenv

# Ensure environment variables are loaded
load_dotenv("/Users/shubhamrade/Desktop/unihack/unihack/ai-service/.env")
sys.path.insert(0, "/Users/shubhamrade/Desktop/unihack/unihack/ai-service")

from app.modules.source_discovery.models import ProductContext
from app.services.jobs.execution import execute_ai_job
from app.services.storage.service import get_storage_service
from app.db.database import get_session_factory
from sqlalchemy import text


async def main():
    project_id = "42619f2c-6243-41f8-96b7-f19f3c54bf8c"
    product_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())
    thread_id = f"thread-{job_id}"

    product_context = ProductContext(
        product_name="CR15-8 Multistage Centrifugal Pump",
        brand="Grundfos",
        manufacturer="Grundfos A/S",
        model_number="CR15-8",
        category="Water Pumps",
    )

    print("=================================================================")
    print("STARTING CONTROLLED REAL END-TO-END VALIDATION")
    print(f"Project ID: {project_id}")
    print(f"Product ID: {product_id}")
    print(f"Job ID:     {job_id}")
    print(f"Product:    {product_context.product_name} ({product_context.brand})")
    print(f"Initial Memory: {psutil.Process().memory_info().rss / 1024 / 1024:.2f} MB")
    print("=================================================================")

    # Step 1: Execute Job
    print("\n--- Executing AI Pipeline ---")
    exec_result = await execute_ai_job(
        product_context,
        thread_id=thread_id,
        job_id=job_id,
        project_id=project_id,
        product_id=product_id,
        max_selected=3,
        feedback_max_rounds=1,
        include_product_intelligence=True,
        include_product_intelligence_feedback=True,
        persist=True,
    )

    print(f"\nExecution Finished!")
    print(f"Status: {exec_result.status}")
    print(f"Persisted: {exec_result.persisted}")
    print(f"Persistence Error: {exec_result.persistence_error}")
    print(f"Peak Memory: {psutil.Process().memory_info().rss / 1024 / 1024:.2f} MB")

    final_state = exec_result.final_state or {}
    canonical_response = final_state.get("canonical_product_intelligence_response")
    pi_report_dict = final_state.get("product_intelligence_report")

    # Step 2: S3 Verification
    print("\n--- Checking Storage / S3 ---")
    storage = get_storage_service()
    storage_key = f"reports/{project_id}/{product_id}/{job_id}/product_intelligence_report.json"
    s3_res = await storage.get(storage_key)
    print(f"Storage Key: {storage_key}")
    print(f"Storage Found: {s3_res.success}")
    if s3_res.success and s3_res.data:
        print(f"Storage Data Length: {len(s3_res.data)} bytes")
        s3_json = json.loads(s3_res.data.decode("utf-8"))
        print(f"S3 Schema Version: {s3_json.get('schema_version')}")
    else:
        print(f"Storage Error: {s3_res.error}")

    # Step 3: PostgreSQL Verification
    print("\n--- Checking PostgreSQL Persistence ---")
    factory = get_session_factory()
    async with factory() as session:
        # Check products
        p_row = (await session.execute(text(f"SELECT * FROM products WHERE id = '{product_id}'"))).mappings().first()
        print(f"products row exists: {p_row is not None}")
        if p_row:
            print(f"  product: name={p_row.get('name')}, brand={p_row.get('brand')}, status={p_row.get('status')}")

        # Check jobs
        j_row = (await session.execute(text(f"SELECT * FROM jobs WHERE id = '{job_id}'"))).mappings().first()
        print(f"jobs row exists: {j_row is not None}")
        if j_row:
            print(f"  job: status={j_row.get('status')}, result_summary={j_row.get('result_summary')}")

        # Check job_events
        events = (await session.execute(text(f"SELECT * FROM job_events WHERE job_id = '{job_id}'"))).mappings().all()
        print(f"job_events count: {len(events)}")

        # Check sources
        sources = (await session.execute(text(f"SELECT * FROM sources WHERE product_id = '{product_id}'"))).mappings().all()
        print(f"sources count: {len(sources)}")
        for s in sources[:5]:
            print(f"  source: {s.get('url')} (type={s.get('source_type')}, status={s.get('status')})")

        # Check product_attributes
        attrs = (await session.execute(text(f"SELECT * FROM product_attributes WHERE product_id = '{product_id}'"))).mappings().all()
        print(f"product_attributes count: {len(attrs)}")
        for a in attrs:
            print(f"  attr: {a.get('name')} = {a.get('value')} (status={a.get('validation_status')}, conf={a.get('confidence_score')})")

        # Check attribute_evidence
        ev_count = (await session.execute(text(f"SELECT count(*) as cnt FROM attribute_evidence ae JOIN product_attributes pa ON ae.attribute_id = pa.id WHERE pa.product_id = '{product_id}'"))).mappings().first()
        print(f"attribute_evidence count: {ev_count.get('cnt') if ev_count else 0}")

        # Check conflicts
        confls = (await session.execute(text(f"SELECT * FROM conflicts WHERE product_id = '{product_id}'"))).mappings().all()
        print(f"conflicts count: {len(confls)}")

        # Check reports
        rep_row = (await session.execute(text(f"SELECT * FROM reports WHERE job_id = '{job_id}'"))).mappings().first()
        print(f"reports row exists: {rep_row is not None}")
        if rep_row:
            print(f"  report: status={rep_row.get('status')}, format={rep_row.get('report_format')}, type={rep_row.get('report_type')}, storage_path={rep_row.get('storage_path')}, file_size={rep_row.get('file_size')}")

    # Output complete summary payload to JSON file for detailed inspection
    output_summary = {
        "execution": {
            "status": str(exec_result.status),
            "job_id": job_id,
            "product_id": product_id,
            "project_id": project_id,
            "persisted": exec_result.persisted,
            "persistence_error": exec_result.persistence_error,
        },
        "canonical_response": canonical_response,
        "product_intelligence_report": pi_report_dict,
    }

    with open("/Users/shubhamrade/Desktop/unihack/unihack/ai-service/controlled_e2e_output.json", "w") as f:
        json.dump(output_summary, f, indent=2, default=str)
    print("\nSaved full output summary to controlled_e2e_output.json")


if __name__ == "__main__":
    asyncio.run(main())
