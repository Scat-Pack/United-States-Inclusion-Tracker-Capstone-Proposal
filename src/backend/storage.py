"""Google Cloud Storage helpers. Every bucket call goes through this module,
so tests can swap in a fake (see tests/conftest.py)."""

from datetime import timedelta

SIGNED_URL_MINUTES = 15


class GCSStorage:
    def __init__(self, bucket_name, client=None):
        if client is None:
            from google.cloud import storage

            client = storage.Client()
        self.bucket = client.bucket(bucket_name)

    def upload(self, path, data, content_type):
        self.bucket.blob(path).upload_from_string(data, content_type=content_type)

    def delete(self, path):
        blob = self.bucket.blob(path)
        if blob.exists():
            blob.delete()

    def signed_url(self, path, minutes=SIGNED_URL_MINUTES):
        return self.bucket.blob(path).generate_signed_url(
            version="v4", expiration=timedelta(minutes=minutes), method="GET"
        )
