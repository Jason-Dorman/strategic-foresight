"""Evidence: source registry, adapter contract, ingestion, provenance and point-in-time retrieval.

Infrastructure implementations (HTTP clients, concrete source adapters, snapshot stores) live
in the ``evidence.adapters`` subpackage, which domain code must not import.
"""
