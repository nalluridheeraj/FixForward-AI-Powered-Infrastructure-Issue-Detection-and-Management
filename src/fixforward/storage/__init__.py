"""Storage backends (AWS and local fallback)."""

from fixforward.storage.local_store import LocalImageStore, LocalIssueRepository

__all__ = ["LocalImageStore", "LocalIssueRepository"]

