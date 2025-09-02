import json
import time
from typing import List, Dict, Any

from google.api_core.exceptions import NotFound
from google.cloud import storage
from google.cloud import discoveryengine_v1 as discoveryengine
from google.rpc import status_pb2

from entities.base_entity import BaseEntity

class Ingestor:
    """
    A reusable ingestion engine for syncing data to Discovery Engine.
    """

    def __init__(self, config: Dict[str, Any]):
        self.gcp_config = config.get('gcp', {})
        if not all(k in self.gcp_config for k in ['project_id', 'location', 'data_store_id', 'gcs_bucket']):
            raise ValueError("GCP config must contain project_id, location, data_store_id, and gcs_bucket.")
        
        self.project_id = self.gcp_config['project_id']
        self.location = self.gcp_config['location']
        self.data_store_id = self.gcp_config['data_store_id']
        self.gcs_bucket = self.gcp_config['gcs_bucket']
        self.branch_id = "0" # Default branch

        self.ds_client = discoveryengine.DataStoreServiceClient()
        self.doc_client = discoveryengine.DocumentServiceClient()
        self.storage_client = storage.Client()

    def get_or_create_data_store(self) -> discoveryengine.DataStore:
        """Gets or creates a DataStore with ACLs enabled."""
        ds_name = self.ds_client.data_store_path(self.project_id, self.location, self.data_store_id)
        try:
            print(f"Getting DataStore: {self.data_store_id}...")
            return self.ds_client.get_data_store(request={"name": ds_name})
        except NotFound:
            print(f"DataStore not found. Creating new DataStore: {self.data_store_id}...")
            parent = self.ds_client.collection_path(self.project_id, self.location, "default_collection")
            operation = self.ds_client.create_data_store(
                request={
                    "parent": parent,
                    "data_store": discoveryengine.DataStore(
                        display_name=self.data_store_id,
                        industry_vertical=discoveryengine.IndustryVertical.GENERIC,
                        acl_enabled=True,
                    ),
                    "data_store_id": self.data_store_id,
                }
            )
            return operation.result()

    def _convert_documents_to_jsonl(self, documents: List[discoveryengine.Document]) -> str:
        """Serializes Document messages to a JSONL string."""
        return "\n".join(
            discoveryengine.Document.to_json(doc, indent=None) for doc in documents
        ) + "\n"

    def _upload_jsonl_to_gcs(self, jsonl: str, blob_name: str) -> str:
        """Uploads a JSONL string to the configured GCS bucket."""
        bucket = self.storage_client.bucket(self.gcs_bucket)
        blob = bucket.blob(blob_name)
        blob.upload_from_string(jsonl, content_type="application/json")
        uri = f"gs://{self.gcs_bucket}/{blob_name}"
        print(f"Uploaded data to GCS: {uri}")
        return uri

    def _import_from_gcs(self, gcs_uri: str) -> discoveryengine.ImportDocumentsMetadata:
        """Imports documents from GCS with FULL reconciliation."""
        parent = self.doc_client.branch_path(
            project=self.project_id,
            location=self.location,
            data_store=self.data_store_id,
            branch=self.branch_id,
        )
        request = discoveryengine.ImportDocumentsRequest(
            parent=parent,
            gcs_source=discoveryengine.GcsSource(input_uris=[gcs_uri]),
            reconciliation_mode=discoveryengine.ImportDocumentsRequest.ReconciliationMode.FULL,
        )
        print("Starting GCS import with FULL reconciliation...")
        operation = self.doc_client.import_documents(request=request)
        print("Waiting for import operation to complete...")
        result = operation.result()
        print("Import operation finished.")
        return operation.metadata

    def process_entity_stream(self, entity: BaseEntity, batch_size: int = 100):
        """
        Processes a stream of data from an entity, handling batching,
        GCS upload, and final import into Discovery Engine.
        """
        self.get_or_create_data_store()
        
        documents_batch = []
        total_processed = 0
        
        for data_item in entity.fetch_data_stream():
            document = entity.to_document(data_item)
            documents_batch.append(document)

            if len(documents_batch) >= batch_size:
                self._process_batch(documents_batch)
                total_processed += len(documents_batch)
                documents_batch = []
        
        if documents_batch:
            self._process_batch(documents_batch)
            total_processed += len(documents_batch)

        print(f"\nProcessing complete. Total documents processed: {total_processed}")

    def _process_batch(self, documents: List[discoveryengine.Document]):
        """Handles the processing of a single batch of documents."""
        print(f"\n--- Processing batch of {len(documents)} documents ---")
        jsonl_payload = self._convert_documents_to_jsonl(documents)
        
        # Create a unique blob name for each batch
        timestamp = int(time.time())
        blob_name = f"agentspace-import/azure-blob/{timestamp}.jsonl"
        
        gcs_uri = self._upload_jsonl_to_gcs(jsonl_payload, blob_name)
        
        metadata = self._import_from_gcs(gcs_uri)
        
        if metadata.failure_count > 0:
            print(f"WARNING: Ingestion finished with {metadata.failure_count} failures.")
            try:
                # error_samples is a list of google.rpc.status_pb2.Status objects
                for error_sample in metadata.error_samples:
                    print(f"  - Failure Sample: Code={error_sample.code}, Message={error_sample.message}")
            except Exception as e:
                print(f"  - Could not print error samples: {e}")
        else:
            print(f"Successfully imported {metadata.success_count} documents.")
