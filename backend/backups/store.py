"""Keeps copies of the database in a private bucket, away from the live one."""

import boto3
from botocore.config import Config
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

SUFFIX = ".dump"


class BackupStore:
    def __init__(self):
        if missing := [name for name, value in settings.BACKUP_STORAGE.items() if not value]:
            raise ImproperlyConfigured(f"Backup storage is not set up: no {', '.join(missing)}.")
        where = settings.BACKUP_STORAGE
        self.bucket = where["R2_BUCKET"]
        self.client = boto3.client(
            "s3",
            endpoint_url=where["R2_ENDPOINT"],
            aws_access_key_id=where["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=where["R2_SECRET_ACCESS_KEY"],
            region_name="auto",
            config=Config(
                # The bucket stays in the path, whatever the endpoint is.
                s3={"addressing_style": "path"},
                # Newer checksums are not supported by every S3-compatible service.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )

    def names(self):
        """Every backup, newest first. Their names start with the time they were made."""
        pages = self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket)
        names = [each["Key"] for page in pages for each in page.get("Contents", [])]
        return sorted((name for name in names if name.endswith(SUFFIX)), reverse=True)

    def upload(self, path, name):
        with path.open("rb") as file:
            self.client.put_object(Bucket=self.bucket, Key=name, Body=file)

    def download(self, name, path):
        self.client.download_file(self.bucket, name, str(path))

    def delete(self, name):
        self.client.delete_object(Bucket=self.bucket, Key=name)
