"""Upload /site/*.html to the $web container of a storage account.

Only the connection string ties this to Azurite.
"""
import os
from pathlib import Path

from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient, ContentSettings

service = BlobServiceClient.from_connection_string(
    os.environ["AZURE_STORAGE_CONNECTION_STRING"]
)
web = service.get_container_client("$web")
try:
    # Anonymous read, because Azurite has no static website endpoint.
    web.create_container(public_access="blob")
except ResourceExistsError:
    pass

pages = sorted(Path("/site").glob("*.html"))
if not pages:
    raise SystemExit("No HTML files in /site; run the render job first.")
for page in pages:
    web.upload_blob(
        page.name,
        page.read_bytes(),
        overwrite=True,
        content_settings=ContentSettings(content_type="text/html; charset=utf-8"),
    )
    print("uploaded", page.name)
