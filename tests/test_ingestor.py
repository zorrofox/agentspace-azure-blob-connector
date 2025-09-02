import pytest
import json
from unittest.mock import MagicMock, patch, call
from ingestor import Ingestor
from entities.base_entity import BaseEntity
import google.cloud.discoveryengine_v1 as discoveryengine

@pytest.fixture
def valid_config():
    """Provides a valid configuration for the Ingestor."""
    return {
        "gcp": {
            "project_id": "test-project",
            "location": "global",
            "data_store_id": "test-datastore",
            "gcs_bucket": "test-bucket",
        }
    }

@pytest.fixture
def invalid_config():
    """Provides an invalid configuration missing a required key."""
    return {
        "gcp": {
            "project_id": "test-project",
            "location": "global",
            "data_store_id": "test-datastore",
            # Missing gcs_bucket
        }
    }

@patch('google.cloud.storage.Client')
@patch('google.cloud.discoveryengine_v1.DocumentServiceClient')
@patch('google.cloud.discoveryengine_v1.DataStoreServiceClient')
def test_ingestor_init_success(mock_ds_client, mock_doc_client, mock_storage_client, valid_config):
    """Tests that the Ingestor initializes successfully with a valid config."""
    try:
        ingestor = Ingestor(valid_config)
        assert ingestor.project_id == "test-project"
        assert ingestor.gcs_bucket == "test-bucket"
    except ValueError:
        pytest.fail("Ingestor raised ValueError unexpectedly with a valid config.")

def test_ingestor_init_failure(invalid_config):
    """Tests that the Ingestor raises a ValueError with an invalid config."""
    with pytest.raises(ValueError) as excinfo:
        Ingestor(invalid_config)
    assert "GCP config must contain" in str(excinfo.value)

def test_ingestor_init_missing_gcp_key():
    """Tests that the Ingestor raises a ValueError if the 'gcp' key is missing."""
    with pytest.raises(ValueError) as excinfo:
        Ingestor({"azure": {}}) # Config missing 'gcp' key
    assert "GCP config must contain" in str(excinfo.value)

@patch('google.cloud.storage.Client')
@patch('google.cloud.discoveryengine_v1.DocumentServiceClient')
@patch('google.cloud.discoveryengine_v1.DataStoreServiceClient')
@patch('google.cloud.discoveryengine_v1.ImportDocumentsRequest')
def test_process_entity_stream_success(mock_import_request, mock_ds_client, mock_doc_client, mock_storage_client, valid_config):
    """Tests the successful processing stream of the Ingestor."""
    # Arrange
    ingestor = Ingestor(valid_config)
    mock_entity = MagicMock(spec=BaseEntity)
    doc1 = discoveryengine.Document(id="doc1", json_data='{"key": "value1"}')
    mock_entity.fetch_data_stream.return_value = [{"id": "doc1"}]
    mock_entity.to_document.return_value = doc1
    mock_import_operation = MagicMock()
    mock_import_operation.metadata = discoveryengine.ImportDocumentsMetadata(success_count=1, failure_count=0)
    mock_doc_client.return_value.import_documents.return_value = mock_import_operation

    # Act
    ingestor.process_entity_stream(mock_entity)

    # Assert
    mock_doc_client.return_value.import_documents.assert_called_once()

@patch('google.cloud.storage.Client')
@patch('google.cloud.discoveryengine_v1.DocumentServiceClient')
@patch('google.cloud.discoveryengine_v1.DataStoreServiceClient')
@patch('google.cloud.discoveryengine_v1.ImportDocumentsRequest')
def test_process_entity_stream_failure(mock_import_request, mock_ds_client, mock_doc_client, mock_storage_client, valid_config):
    """Tests the processing stream of the Ingestor when the import fails."""
    # Arrange
    ingestor = Ingestor(valid_config)
    mock_entity = MagicMock(spec=BaseEntity)
    doc1 = discoveryengine.Document(id="doc1", json_data='{"key": "value1"}')
    mock_entity.fetch_data_stream.return_value = [{"id": "doc1"}]
    mock_entity.to_document.return_value = doc1
    
    # Mock the import operation to simulate a failure
    mock_import_operation = MagicMock()
    
    # Create a mock metadata object that has the fields we need
    mock_metadata = MagicMock()
    mock_metadata.success_count = 0
    mock_metadata.failure_count = 1
    
    from google.rpc import status_pb2
    error_sample_proto = status_pb2.Status(message="sample error")
    mock_metadata.error_samples = [error_sample_proto]
    
    mock_import_operation.metadata = mock_metadata
    mock_doc_client.return_value.import_documents.return_value = mock_import_operation

    # Act
    ingestor.process_entity_stream(mock_entity)

    # Assert
    mock_doc_client.return_value.import_documents.assert_called_once()
