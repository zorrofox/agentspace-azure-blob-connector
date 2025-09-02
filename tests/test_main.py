import pytest
from unittest.mock import patch, MagicMock, mock_open

from ingestor import Ingestor
from entities.azure_blob import AzureBlobEntity
import main as main_module

@pytest.fixture
def mock_config_yaml():
    """Provides a mock YAML config content."""
    return """
gcp:
  project_id: "mock-project"
  location: "global"
  data_store_id: "mock-datastore"
  gcs_bucket: "mock-bucket"
azure:
  connection_string: "mock_connection_string"
  container_name: "mock_container"
acl:
  readers:
    - "user:test@example.com"
"""

@patch('main.Ingestor')
@patch('main.AzureBlobEntity')
def test_main_flow(mock_azure_entity_class, mock_ingestor_class, mock_config_yaml):
    """
    Tests the main function's orchestration logic.
    It checks if config is read, classes are initialized, and the process stream is called.
    """
    # Arrange
    # Mock the file reading of config.yaml
    m = mock_open(read_data=mock_config_yaml)
    with patch('builtins.open', m):
        # Mock the instances that would be created
        mock_azure_entity_instance = MagicMock()
        mock_azure_entity_class.return_value = mock_azure_entity_instance

        mock_ingestor_instance = MagicMock()
        mock_ingestor_class.return_value = mock_ingestor_instance

        # Act
        main_module.main()

    # Assert
    # Verify that the config file was opened with the correct path
    # We need to reconstruct the path that main() would have calculated.
    dir_path = os.path.dirname(main_module.__file__)
    expected_path = os.path.join(dir_path, 'config.yaml')
    m.assert_called_once_with(expected_path, 'r')

    # Verify that the classes were initialized with the loaded config
    mock_azure_entity_class.assert_called_once()
    loaded_config = yaml.safe_load(mock_config_yaml)
    # The call_args gives us the positional and keyword arguments.
    # The config object is the first positional argument.
    actual_config = mock_azure_entity_class.call_args[0][0]
    assert actual_config == loaded_config
    
    mock_ingestor_class.assert_called_once_with(loaded_config)

    # Verify that the main processing method was called on the ingestor instance
    mock_ingestor_instance.process_entity_stream.assert_called_once_with(mock_azure_entity_instance)

# We need os and yaml for the test
import os
import yaml
