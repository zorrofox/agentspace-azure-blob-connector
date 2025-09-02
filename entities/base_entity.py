from abc import ABC, abstractmethod
from typing import Generator, Dict, Any
from google.cloud import discoveryengine_v1 as discoveryengine

class BaseEntity(ABC):
    """
    Abstract base class for a data source entity.

    Defines the contract for fetching data from a source system and
    transforming it into the Discovery Engine's Document format.
    """

    @abstractmethod
    def fetch_data_stream(self) -> Generator[Dict[str, Any], None, None]:
        """
        Fetches data from the source system and yields it item by item.

        This should be a generator to handle large datasets efficiently without
        loading everything into memory.

        Yields:
            A dictionary representing a single data item from the source.
        """
        pass

    @abstractmethod
    def to_document(self, data_item: Dict[str, Any]) -> discoveryengine.Document:
        """
        Transforms a single data item into a Discovery Engine Document.

        Args:
            data_item: A dictionary representing a single data item from the
                       source, as yielded by fetch_data_stream.

        Returns:
            A discoveryengine.Document object ready for ingestion.
        """
        pass
