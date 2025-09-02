import json
import io
import os
import base64
import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Generator, Dict, Any, List
from azure.storage.blob import BlobServiceClient, BlobSasPermissions, generate_blob_sas
from pypdf import PdfReader

from google.cloud import discoveryengine_v1 as discoveryengine
from .base_entity import BaseEntity

class AzureBlobEntity(BaseEntity):
    """
    Entity handler for Azure Blob Storage.
    """

    SUPPORTED_EXTENSIONS = ['.txt', '.html', '.md', '.json', '.pdf']

    def __init__(self, config: Dict[str, Any]):
        """
        Initializes the AzureBlobEntity with configuration.
        """
        self.config = config
        self.azure_config = config.get('azure', {})
        self.acl_config = config.get('acl', {})
        
        connection_string = os.environ.get('AZURE_STORAGE_CONNECTION_STRING') or self.azure_config.get('connection_string')

        if not connection_string or not self.azure_config.get('container_name'):
            raise ValueError("Azure connection_string and container_name must be set.")

        self.blob_service_client = BlobServiceClient.from_connection_string(connection_string)
        self.container_name = self.azure_config['container_name']
        self.sas_token_expiry_hours = self.azure_config.get('sas_token_expiry_hours', 24)

    def _get_principals(self) -> List[Dict[str, str]]:
        """Constructs the principals list for ACLs from the config."""
        principals = []
        # Correctly iterate over the list of readers
        for reader in self.acl_config.get('readers', []):
            if reader.startswith('user:'):
                principals.append({'user_id': reader.split(':', 1)[1]})
            elif reader.startswith('group:'):
                principals.append({'group_id': reader.split(':', 1)[1]})
        return principals

    def fetch_data_stream(self) -> Generator[Dict[str, Any], None, None]:
        """
        Fetches blobs from the Azure container and yields their data.
        """
        container_client = self.blob_service_client.get_container_client(self.container_name)
        print(f"Fetching blobs from container: {self.container_name}...")
        for blob in container_client.list_blobs():
            if any(blob.name.lower().endswith(ext) for ext in self.SUPPORTED_EXTENSIONS):
                print(f"  - Processing blob: {blob.name}")
                blob_client = container_client.get_blob_client(blob)
                
                # Generate a SAS token for the blob
                sas_token = generate_blob_sas(
                    account_name=self.blob_service_client.account_name,
                    container_name=self.container_name,
                    blob_name=blob.name,
                    account_key=self.blob_service_client.credential.account_key,
                    permission=BlobSasPermissions(read=True),
                    expiry=datetime.now(timezone.utc) + timedelta(hours=self.sas_token_expiry_hours)
                )
                
                sas_url = f"{blob_client.url}?{sas_token}"
                
                downloader = blob_client.download_blob()
                content_bytes = downloader.readall()
                
                yield {
                    'name': blob.name,
                    'url': sas_url,
                    'content_bytes': content_bytes,
                    'last_modified': blob.last_modified,
                    'content_type': blob.content_settings['content_type'], # Corrected access
                }
            else:
                print(f"  - Skipping unsupported file type: {blob.name}")

    def to_document(self, data_item: Dict[str, Any]) -> discoveryengine.Document:
        """
        Transforms a single blob's data into a Discovery Engine Document.
        """
        # Generate a stable and valid ID by hashing the original blob name.
        doc_id = hashlib.md5(data_item['name'].encode('utf-8')).hexdigest()
        
        content_bytes = data_item['content_bytes']
        content_type = data_item.get('content_type') or 'application/octet-stream'
        
        content = ""
        content_encoding = ""

        if 'application/pdf' in content_type:
            try:
                pdf_reader = PdfReader(io.BytesIO(content_bytes), strict=False)
                content = "".join(page.extract_text() for page in pdf_reader.pages if page.extract_text())
            except Exception as e:
                print(f"    - WARNING: Could not parse PDF {data_item['name']}. Error: {e}")
                content = base64.b64encode(content_bytes).decode('utf-8')
                content_encoding = "base64"
        else:
            try:
                content = content_bytes.decode('utf-8')
            except UnicodeDecodeError:
                content = base64.b64encode(content_bytes).decode('utf-8')
                content_encoding = "base64"

        payload = {
            "title": data_item['name'], # Keep original name for the title
            "body": content,
            "url": data_item.get('url'), # Use .get for safety
            "last_modified": data_item.get('last_modified').isoformat() if data_item.get('last_modified') else None,
            "mime_type": content_type
        }
        if content_encoding:
            payload["content_encoding"] = content_encoding

        principals = self._get_principals()
        acl_info = None
        if principals:
            acl_info = discoveryengine.Document.AclInfo(
                readers=[{'principals': principals}]
            )

        return discoveryengine.Document(
            id=doc_id,
            json_data=json.dumps(payload),
            acl_info=acl_info
        )
