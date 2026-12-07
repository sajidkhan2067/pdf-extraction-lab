"""Generate explicit OpenSearch mappings. No AWS operations are performed."""


def mapping(dimension, profile, space_type="cosinesimil"):
    if not isinstance(dimension, int) or isinstance(dimension, bool) or not 1 <= dimension <= 16000:
        raise ValueError("Supply the actual embedding dimension, between 1 and 16000")
    if profile not in {"classic", "nextgen"}:
        raise ValueError("Specify classic or nextgen for your actual collection")
    if space_type not in {"cosinesimil", "l2", "innerproduct"}:
        raise ValueError("Use the distance metric required by your embedding model")
    vector = {"type": "knn_vector", "dimension": dimension}
    if profile == "classic":
        vector["method"] = {"name": "hnsw", "engine": "faiss", "space_type": space_type}
    else:
        vector["space_type"] = space_type
    keywords = [
        "schema_version",
        "exporter_version",
        "chunk_id",
        "document_id",
        "document_sha256",
        "extraction_id",
        "record_type",
        "title_source",
        "retrieval_generation",
        "original_filename",
        "section_id",
        "section_path",
        "table_id",
        "table_row_id",
        "pdf_labels",
        "printed_labels",
        "element_ids",
        "review_state",
        "extraction_risks",
        "observed_status_marks",
        "source_uri",
        "source_version_id",
        "coverage_scope",
        "tenant_id",
        "access_tags",
        "embedding_model",
        "embedding_model_version",
        "embedding_text_sha256",
        "document_key",
        "document_revision",
    ]
    properties = {key: {"type": "keyword", "ignore_above": 4096} for key in keywords}
    properties.update(
        {
            key: {"type": "text"}
            for key in ("document_title", "section_title", "table_caption", "text")
        }
    )
    properties.update(
        {
            key: {"type": "integer"}
            for key in (
                "row_index",
                "part_index",
                "sequence",
                "embedding_char_count",
                "embedding_dimension",
                "physical_pages",
            )
        }
    )
    properties.update({key: {"type": "boolean"} for key in ("embedding_ready", "blocked_for_qa")})
    properties.update(
        {
            "embedding_text": {"type": "text", "index": False},
            "citations": {"type": "object", "enabled": False},
            "payload": {"type": "object", "enabled": False},
            "source_derivation": {"type": "object", "enabled": False},
            "container_provenance": {"type": "object", "enabled": False},
            "embedding": vector,
        }
    )
    return {
        "settings": {"index.knn": True},
        "mappings": {"dynamic": "strict", "properties": properties},
    }
