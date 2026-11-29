from pathlib import Path
import boto3
from botocore.config import Config
from config.settings import BASE_DIR, env


class InvoiceStorageAdapter:
    def __init__(self) -> None:
        self.bucket = env.AWS_S3_BUCKET_NAME
        self.region = env.AWS_REGION
        self._client = None
        if self.bucket:
            self._client = boto3.client(
                "s3",
                region_name=self.region,
                config=Config(signature_version="s3v4"),
            )

    def upload_pdf(self, object_key: str, pdf_bytes: bytes) -> str:
        if self._client and self.bucket:
            self._client.put_object(
                Bucket=self.bucket,
                Key=object_key,
                Body=pdf_bytes,
                ContentType="application/pdf",
                ServerSideEncryption="AES256",
            )
            return object_key

        # Local dev fallback when AWS_S3_BUCKET_NAME is not configured
        local_path = BASE_DIR / "media" / object_key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(pdf_bytes)
        return object_key

    def generate_download_url(self, object_key: str, expires_in: int = 900) -> str:
        if self._client and self.bucket:
            return self._client.generate_presigned_url(
                ClientMethod="get_object",
                Params={"Bucket": self.bucket, "Key": object_key},
                ExpiresIn=expires_in,
            )
        return f"file://{BASE_DIR / 'media' / object_key}"