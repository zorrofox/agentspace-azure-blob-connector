import pytest
import json
import hashlib
from unittest.mock import MagicMock, patch, call
from datetime import datetime, timezone

from entities.azure_blob import AzureBlobEntity
import google.cloud.discoveryengine_v1 as discoveryengine
from azure.storage.blob import BlobClient, BlobProperties
from pypdf.errors import PdfReadError

@pytest.fixture
def mock_config():
    """Provides a mock configuration for tests."""
    return {
        "azure": {
            "connection_string": "DefaultEndpointsProtocol=https;AccountName=mockaccount;AccountKey=mockkey;EndpointSuffix=core.windows.net",
            "container_name": "mock-container",
        },
        "acl": {
            "readers": ["user:test-user@example.com", "group:test-group@example.com"]
        },
    }


@pytest.fixture
def mock_azure_blob_entity(mock_config):
    """Provides an instance of AzureBlobEntity with a mocked client."""
    with patch("azure.storage.blob.BlobServiceClient.from_connection_string") as mock_from_conn_str:
        mock_service_client = mock_from_conn_str.return_value
        mock_container_client = MagicMock()
        mock_service_client.get_container_client.return_value = mock_container_client
        # Mock the credential attribute to have an account_key
        mock_service_client.credential = MagicMock()
        mock_service_client.credential.account_key = "Zm9vYmFy" # "foobar" in base64
        mock_service_client.account_name = "mockaccount"
        
        entity = AzureBlobEntity(mock_config)
        # Attach mocks for use in tests
        entity.mock_container_client = mock_container_client
        yield entity


def test_fetch_data_stream(mock_azure_blob_entity):
    """Tests the fetch_data_stream method."""
    # Arrange
    entity = mock_azure_blob_entity
    blob1_props = BlobProperties()
    blob1_props.name = "document1.txt"
    blob1_props.last_modified = datetime.now(timezone.utc)
    blob1_props.content_settings = {"content_type": "text/plain"}
    entity.mock_container_client.list_blobs.return_value = [blob1_props]
    mock_blob_client_1 = MagicMock(spec=BlobClient)
    mock_blob_client_1.download_blob.return_value.readall.return_value = b"Hello World"
    mock_blob_client_1.url = "http://mock/document1.txt"
    entity.mock_container_client.get_blob_client.return_value = mock_blob_client_1

    # Act
    results = list(entity.fetch_data_stream())

    # Assert
    assert len(results) == 1
    assert results[0]["name"] == "document1.txt"
    
    # Verify that the URL now contains SAS token parameters
    url = results[0]["url"]
    assert "sig=" in url
    assert "se=" in url
    assert "sp=r" in url

def test_to_document_creates_valid_hashed_id(mock_azure_blob_entity):
    """
    Tests that a complex name with non-ASCII chars and various symbols is
    sanitized into a valid MD5 hash for the document ID.
    """
    # Arrange
    entity = mock_azure_blob_entity
    original_name = '控制与服从：赏罚对学生行为的影响——“小学课堂教学生活片段”研究_吴娴兰.pdf'
    raw_item = {
        "name": original_name,
        "url": f"http://mock/{original_name}",
        "content_bytes": b"dummy content",
        "last_modified": datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
        "content_type": "application/pdf",
    }

    # Act
    doc = entity.to_document(raw_item)
    
    # Assert
    # Check that the ID is a valid 32-character hex string (MD5)
    import re
    assert re.match(r'^[a-f0-9]{32}$', doc.id) is not None
    
    # Verify it's the correct MD5 hash
    expected_id = hashlib.md5(original_name.encode('utf-8')).hexdigest()
    assert doc.id == expected_id

    # The title in the payload should remain the original, unsanitized name
    doc_json_data = json.loads(doc.json_data)
    assert doc_json_data["title"] == original_name

def test_to_document_hashes_different_names_to_different_ids(mock_azure_blob_entity):
    """
    Tests that two different blob names produce two different MD5 hash IDs.
    """
    # Arrange
    entity = mock_azure_blob_entity
    item1 = { "name": "file_A.pdf", "content_bytes": b"a" }
    item2 = { "name": "file_B.pdf", "content_bytes": b"b" }

    # Act
    doc1 = entity.to_document(item1)
    doc2 = entity.to_document(item2)

    # Assert
    assert doc1.id != doc2.id
    assert doc1.id == hashlib.md5(b"file_A.pdf").hexdigest()
    assert doc2.id == hashlib.md5(b"file_B.pdf").hexdigest()