"""S3-compatible storage backend.

Uses ``boto3`` to communicate with AWS S3 or any S3-compatible service
(MinIO, DigitalOcean Spaces, etc.). Configured through environment
variables ``S3_ENDPOINT``, ``S3_BUCKET``, ``S3_ACCESS_KEY``,
``S3_SECRET_KEY``, ``S3_REGION``.

This backend is selected when ``STORAGE_BACKEND=s3``. Falls back to
InMemoryStorage when S3 credentials are missing or the endpoint is
unreachable.
"""
from __future__ import annotations

import hashlib
import logging
import unicodedata
from typing import Any, Dict, List, Optional

import boto3
from botocore.exceptions import ClientError, EndpointConnectionError, NoCredentialsError

from app.services.storage.models import GetResult, PutResult

logger = logging.getLogger(__name__)


# AWS S3 user metadata header size budget.
# AWS S3 enforces a 2 KB (2,048 bytes) limit across all user-defined metadata headers (x-amz-meta-*).
# We enforce a safe budget of 1,800 bytes for sum(len(k) + len(v)) in ASCII to guarantee
# headroom for AWS header prefixes, colon delimiters, and HTTP framing.
S3_MAX_TOTAL_METADATA_BYTES: int = 1800

# Default per-key metadata value limit.
S3_DEFAULT_MAX_METADATA_VALUE_BYTES: int = 512

# Specific per-key value limits for key fields.
S3_KEY_VALUE_LIMITS: Dict[str, int] = {
    "source_url": 512,
    "original_url": 512,
    "domain": 255,
    "title": 512,
    "source_type": 64,
    "content_hash": 128,
    "source_id": 256,
    "document_id": 256,
    "report_id": 128,
    "product_id": 128,
    "job_id": 128,
    "project_id": 128,
    "query": 256,
    "query_purpose": 256,
    "selection_rank": 32,
    "selection_reason": 256,
}

# Priority ordering for metadata keys: lower index = higher priority.
# When total metadata size exceeds the safe budget, lower-priority keys are dropped first.
_METADATA_KEY_PRIORITY_ORDER: List[str] = [
    # Tier 1: Highest priority - Core provenance & identity
    "source_url",
    "original_url",
    "source_type",
    "domain",
    "title",
    "content_hash",
    "source_id",
    "document_id",
    "report_id",
    "product_id",
    "job_id",
    "project_id",
    # Tier 2: Search context
    "query",
    "query_purpose",
    "selection_rank",
    "selection_reason",
    # Tier 3: General search provenance / acquisition metadata
    "search_provenance",
    "discovery_method",
    "relevance_score",
]


def _get_metadata_priority(key: str) -> int:
    """Return priority rank for a metadata key (lower number = higher priority)."""
    clean_k = key.lower().replace("-", "_")
    try:
        return _METADATA_KEY_PRIORITY_ORDER.index(clean_k)
    except ValueError:
        return 999


def _sanitize_s3_metadata_value(val: Any) -> str:
    """Sanitize a value to an ASCII-safe single-line string for S3 object metadata headers.

    S3 metadata is transmitted via HTTP headers (x-amz-meta-*), which only accept
    printable ASCII characters (32-126). Non-ASCII characters such as ®, ™, accented
    letters, or newlines cause boto3 ParamValidationError or header encoding failures.
    """
    if val is None:
        return ""
    text = str(val)
    # Decompose unicode (e.g. accented characters -> base ASCII char + combining mark)
    normalized = unicodedata.normalize("NFKD", text)
    # Encode to ASCII, discarding unrepresentable non-ASCII characters like ® or ™
    ascii_bytes = normalized.encode("ascii", "ignore")
    ascii_str = ascii_bytes.decode("ascii")
    # Replace control characters and newlines with space, keep printable ASCII (32-126)
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in ascii_str)
    return " ".join(cleaned.split()).strip()


def _sanitize_s3_metadata(
    metadata: Optional[Dict[str, Any]],
    max_total_bytes: int = S3_MAX_TOTAL_METADATA_BYTES,
) -> Dict[str, str]:
    """Sanitize and budget-constrain metadata dictionary for S3 HTTP headers.

    Guarantees:
    1. All keys and values are printable ASCII single-line strings.
    2. Per-key value length limits are enforced.
    3. Total metadata size (sum of key + value bytes) never exceeds max_total_bytes.
    4. Higher priority keys (source_url, source_type, domain, title, content_hash)
       are preserved first. Lower priority keys are dropped if the budget is exceeded.
    5. Never modifies or touches actual object content bytes.
    """
    if not metadata:
        return {}

    # Step 1: Clean and sanitize individual keys and values
    cleaned_items: List[tuple[str, str, int]] = []
    for raw_k, raw_v in metadata.items():
        if raw_k is None or raw_v is None:
            continue
        clean_key = _sanitize_s3_metadata_value(raw_k).replace(" ", "-")
        if not clean_key:
            continue
        clean_val = _sanitize_s3_metadata_value(raw_v)

        # Enforce per-key value limit
        normalized_k = clean_key.lower().replace("-", "_")
        val_limit = S3_KEY_VALUE_LIMITS.get(normalized_k, S3_DEFAULT_MAX_METADATA_VALUE_BYTES)
        if len(clean_val) > val_limit:
            clean_val = clean_val[:val_limit].rstrip()

        priority = _get_metadata_priority(clean_key)
        cleaned_items.append((clean_key, clean_val, priority))

    # Step 2: Sort by priority (lowest rank index first)
    cleaned_items.sort(key=lambda item: item[2])

    # Step 3: Enforce total budget
    budget = max_total_bytes
    current_size = 0
    final_metadata: Dict[str, str] = {}

    for clean_key, clean_val, priority in cleaned_items:
        key_bytes = len(clean_key.encode("ascii"))
        val_bytes = len(clean_val.encode("ascii"))
        item_cost = key_bytes + val_bytes

        if current_size + item_cost <= budget:
            final_metadata[clean_key] = clean_val
            current_size += item_cost
        else:
            # Check if we can partially fit a high-priority key with truncated value
            remaining = budget - current_size - key_bytes
            if priority < 10 and remaining >= 32:  # High priority key with meaningful headroom
                truncated_val = clean_val[:remaining].rstrip()
                if truncated_val:
                    final_metadata[clean_key] = truncated_val
                    current_size += key_bytes + len(truncated_val.encode("ascii"))
            # Lower priority keys are dropped to protect the budget

    return final_metadata


class S3Storage:
    """S3-compatible object storage backend.

    Wraps ``boto3.client('s3')`` for put/get/exists/delete operations.
    Credentials are read from environment variables; the client is
    created lazily on first use.
    """

    def __init__(
        self,
        *,
        endpoint_url: Optional[str] = None,
        bucket: str = "",
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        region_name: str = "us-east-1",
    ) -> None:
        self._endpoint_url = endpoint_url or None
        self._bucket = bucket
        self._access_key = access_key
        self._secret_key = secret_key
        self._region_name = region_name
        self._client: Optional[Any] = None

    def _get_client(self) -> Any:
        """Lazily create and return the S3 client.

        Recreates the client if the previous one's connection pool was
        closed (event loop change, etc.).
        """
        if self._client is not None:
            return self._client

        kwargs: Dict[str, Any] = {
            "service_name": "s3",
            "region_name": self._region_name,
        }
        if self._endpoint_url:
            kwargs["endpoint_url"] = self._endpoint_url
        if self._access_key and self._secret_key:
            kwargs["aws_access_key_id"] = self._access_key
            kwargs["aws_secret_access_key"] = self._secret_key

        self._client = boto3.client(**kwargs)
        return self._client

    def is_available(self) -> bool:
        """Check if S3 backend is configured and reachable.

        Returns True if the client can be created and the bucket exists.
        Never raises.
        """
        if not self._bucket:
            return False
        try:
            client = self._get_client()
            client.head_bucket(Bucket=self._bucket)
            return True
        except (ClientError, EndpointConnectionError, NoCredentialsError) as exc:
            logger.debug("S3 availability check failed: %s", exc)
            self._client = None
            return False

    def put(
        self,
        key: str,
        data: bytes,
        content_type: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> PutResult:
        """Store content in S3.

        Args:
            key: The object key.
            data: The content bytes.
            content_type: MIME content type.
            metadata: Optional metadata to store as S3 object metadata.

        Returns:
            PutResult with operation status.
        """
        content_hash = hashlib.sha256(data).hexdigest()

        try:
            client = self._get_client()

            extra_args: Dict[str, Any] = {
                "ContentType": content_type,
            }
            if metadata:
                # S3 user metadata values must be ASCII strings
                extra_args["Metadata"] = _sanitize_s3_metadata(metadata)

            client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=data,
                **extra_args,
            )

            return PutResult(
                success=True,
                storage_key=key,
                content_hash=content_hash,
                content_length=len(data),
            )
        except (ClientError, EndpointConnectionError, NoCredentialsError) as exc:
            logger.error("S3 put failed for key=%s: %s", key, exc)
            self._client = None  # Reset client on connection error
            return PutResult(
                success=False,
                storage_key=key,
                content_hash=content_hash,
                content_length=len(data),
                error=str(exc),
            )

    def get(self, key: str) -> GetResult:
        """Retrieve content from S3.

        Args:
            key: The object key.

        Returns:
            GetResult with content or error.
        """
        try:
            client = self._get_client()
            response = client.get_object(Bucket=self._bucket, Key=key)
            data = response["Body"].read()
            content_type = response.get("ContentType", "application/octet-stream")
            content_hash = hashlib.sha256(data).hexdigest()

            return GetResult(
                success=True,
                data=data,
                content_type=content_type,
                content_hash=content_hash,
                content_length=len(data),
            )
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code == "NoSuchKey":
                return GetResult(success=False, error=f"Object not found: {key}")
            logger.error("S3 get failed for key=%s: %s", key, exc)
            self._client = None
            return GetResult(success=False, error=str(exc))
        except (EndpointConnectionError, NoCredentialsError) as exc:
            logger.error("S3 connection failed for key=%s: %s", key, exc)
            self._client = None
            return GetResult(success=False, error=str(exc))

    def exists(self, key: str) -> bool:
        """Check if an object exists in S3.

        Args:
            key: The object key.

        Returns:
            True if the object exists.
        """
        try:
            client = self._get_client()
            client.head_object(Bucket=self._bucket, Key=key)
            return True
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code == "404":
                return False
            logger.debug("S3 exists check failed for key=%s: %s", key, exc)
            return False
        except (EndpointConnectionError, NoCredentialsError):
            return False

    def delete(self, key: str) -> bool:
        """Delete an object from S3.

        Args:
            key: The object key.

        Returns:
            True if deleted, False if not found or error.
        """
        try:
            client = self._get_client()
            client.delete_object(Bucket=self._bucket, Key=key)
            return True
        except (ClientError, EndpointConnectionError, NoCredentialsError) as exc:
            logger.error("S3 delete failed for key=%s: %s", key, exc)
            self._client = None
            return False

    def list_keys(self, prefix: Optional[str] = None) -> List[str]:
        """List object keys, optionally filtered by prefix.

        Args:
            prefix: Optional key prefix to filter by.

        Returns:
            List of matching keys.
        """
        try:
            client = self._get_client()
            kwargs: Dict[str, Any] = {"Bucket": self._bucket}
            if prefix:
                kwargs["Prefix"] = prefix

            keys: List[str] = []
            paginator = client.get_paginator("list_objects_v2")
            for page in paginator.paginate(**kwargs):
                for obj in page.get("Contents", []):
                    keys.append(obj["Key"])
            return keys
        except (ClientError, EndpointConnectionError, NoCredentialsError) as exc:
            logger.error("S3 list failed for prefix=%s: %s", prefix, exc)
            self._client = None
            return []


def create_s3_storage_from_env() -> Optional[S3Storage]:
    """Create an S3Storage instance from environment variables or settings.

    Returns None if required env vars are missing.
    """
    import os
    settings = None
    try:
        from app.core.config import get_settings
        settings = get_settings()
    except Exception:
        pass

    bucket = os.environ.get("S3_BUCKET") or (settings.s3_bucket if settings else "")
    bucket = bucket.strip() if bucket else ""
    if not bucket:
        return None

    endpoint = os.environ.get("S3_ENDPOINT") or (settings.s3_endpoint if settings else None)
    access_key = os.environ.get("S3_ACCESS_KEY") or (settings.s3_access_key if settings else None)
    secret_key = os.environ.get("S3_SECRET_KEY") or (settings.s3_secret_key if settings else None)
    region = os.environ.get("S3_REGION") or (settings.s3_region if settings else None) or "us-east-1"

    return S3Storage(
        endpoint_url=endpoint,
        bucket=bucket,
        access_key=access_key,
        secret_key=secret_key,
        region_name=region,
    )
