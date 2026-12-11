import urllib3
from minio import Minio

from .config import Settings


def get_client(s: Settings, fast: bool = True) -> Minio:
    """fast=True: timeouts cortos (health). fast=False: transferencias grandes."""
    kwargs = {}
    if fast:
        kwargs["http_client"] = urllib3.PoolManager(
            timeout=urllib3.Timeout(connect=3, read=3),
            retries=urllib3.Retry(total=1),
        )
    return Minio(
        s.minio_endpoint,
        access_key=s.minio_root_user,
        secret_key=s.minio_root_password,
        secure=s.minio_secure,
        **kwargs,
    )


def check_storage(s: Settings) -> dict:
    """Verifica que MinIO responda y que existan los buckets esperados."""
    client = get_client(s)
    buckets = (s.minio_bucket_originals, s.minio_bucket_normalized)
    return {b: client.bucket_exists(b) for b in buckets}