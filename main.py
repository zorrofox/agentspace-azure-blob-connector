import yaml
import os

from ingestor import Ingestor
from entities.azure_blob import AzureBlobEntity

def main():
    """
    Main function to orchestrate the data ingestion process.
    """
    # Construct the absolute path to the config file
    dir_path = os.path.dirname(os.path.realpath(__file__))
    config_path = os.path.join(dir_path, 'config.yaml')

    print(f"Loading configuration from: {config_path}")
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)

    print("Initializing Azure Blob Storage entity handler...")
    azure_entity = AzureBlobEntity(config)

    print("Initializing data ingestor...")
    ingestor = Ingestor(config)

    print("\nStarting ingestion process...")
    ingestor.process_entity_stream(azure_entity)
    print("\nIngestion process finished.")

if __name__ == "__main__":
    main()
