import sys
import json
from app.schemas.job_submission import JobSubmissionRequest

json_str = """{"product_context":{"product_name":"Fluke 87V Industrial Multimeter","brand":"Fluke","manufacturer":null,"model_number":null,"category":"Test Equipment","description":null,"sku":null},"project_id":"68ddb313-287f-4ed5-8462-637a928d9a3d","product_id":"8dc28c58-65c4-463d-b0ef-d7a84abf4218","persist":true,"include_product_intelligence_feedback":true}"""

try:
    obj = JobSubmissionRequest.model_validate_json(json_str)
    print("SUCCESS:", obj)
except Exception as e:
    import traceback
    traceback.print_exc()
