import os
import uuid
from typing import Any, Dict, Optional

import httpx

from .embedded import DEFAULT_PROJECT_ID, EmbeddedCondensateStore
from .types import EpisodicItem


class CondensateClient:
    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        *,
        embedded: Optional[bool] = None,
        db_path: Optional[str] = None,
    ):
        env_url = os.getenv("CONDENSATE_URL")
        use_embedded = (
            embedded is True
            or db_path is not None
            or (embedded is not False and base_url is None and not env_url)
        )

        self.embedded = use_embedded
        self.embedded_store: Optional[EmbeddedCondensateStore] = None
        self.client: Optional[httpx.Client] = None
        self.base_url: Optional[str] = None

        if use_embedded:
            self.embedded_store = EmbeddedCondensateStore(db_path=db_path)
            return

        resolved_url = base_url or env_url or "http://localhost:8000"
        resolved_key = api_key if api_key is not None else os.getenv("CONDENSATE_API_KEY")
        self.base_url = resolved_url.rstrip("/")
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {resolved_key}" if resolved_key else "",
        }
        self.client = httpx.Client(base_url=self.base_url, headers=self.headers, timeout=30.0)

    def add_item(self, text: str = None, source: str = "api", item: EpisodicItem = None, **kwargs) -> str:
        """
        Ingest a raw memory item.

        Args:
            text: Simple text content (convenience)
            source: Source identifier (default: "api")
            item: Full EpisodicItem object (alternative to text/source)
            **kwargs: Additional fields for EpisodicItem

        Returns:
            The ID of the created item.
        """
        if self.embedded_store is not None:
            if item is not None:
                res = self.embedded_store.add_episodic_item(
                    text=item.text,
                    source=item.source,
                    project_id=str(item.project_id or DEFAULT_PROJECT_ID),
                    metadata=item.metadata,
                    occurred_at=item.occurred_at.isoformat() if item.occurred_at else None,
                )
            else:
                res = self.embedded_store.add_episodic_item(
                    text=text or "",
                    source=source,
                    project_id=str(kwargs.get("project_id") or DEFAULT_PROJECT_ID),
                    metadata=kwargs.get("metadata"),
                )
            return res["id"]

        if item is None:
            if "project_id" not in kwargs or kwargs["project_id"] is None:
                kwargs["project_id"] = uuid.UUID(DEFAULT_PROJECT_ID)
            item = EpisodicItem(text=text, source=source, **kwargs)
        elif item.project_id is None:
            item.project_id = uuid.UUID(DEFAULT_PROJECT_ID)

        payload = item.model_dump(mode="json")
        assert self.client is not None
        resp = self.client.post("/api/v1/episodic", json=payload)
        resp.raise_for_status()
        return resp.json()["id"]

    def store_memory(
        self,
        content: str,
        type: str = "episodic",
        source: str = "sdk",
        project_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Store a memory observation and trigger contradiction resolution / provenance chaining."""
        merged_meta = {"type": type, **(metadata or {})}
        if self.embedded_store is not None:
            return self.embedded_store.add_episodic_item(
                text=content,
                source=source,
                project_id=project_id,
                metadata=merged_meta,
            )

        item_id = self.add_item(text=content, source=source, project_id=project_id, metadata=merged_meta)
        return {"id": item_id, "project_id": project_id or DEFAULT_PROJECT_ID}

    def assert_fact(
        self,
        subject: str,
        predicate: str,
        object_text: str,
        source: str = "sdk",
        confidence: float = 1.0,
        project_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Assert a structured (subject, predicate, object) fact with supersession & SHA-256 provenance."""
        if self.embedded_store is not None:
            return self.embedded_store.assert_fact(
                subject=subject,
                predicate=predicate,
                object_text=object_text,
                source=source,
                confidence=confidence,
                project_id=project_id,
            )

        statement = f"{subject} {predicate} {object_text}"
        return self.store_memory(
            content=statement,
            type="semantic",
            source=source,
            project_id=project_id,
            metadata={
                "event_type": "record_assertion",
                "subject_text": subject,
                "predicate": predicate,
                "object_text": object_text,
                "confidence": confidence,
            },
        )

    def add_lifecycle_event(
        self,
        event_type: str,
        task_id: str,
        agent_id: str,
        text: str,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> str:
        """
        Standardize injection of event_type metadata for Symphony-like orchestrations.
        """
        full_metadata = {
            "event_type": event_type,
            "task_id": task_id,
            "agent_id": agent_id,
            **(metadata or {}),
        }
        return self.add_item(text=text, source="orchestrator", metadata=full_metadata, **kwargs)

    def retrieve(self, query: str, project_id: Optional[str] = None, skip_llm: bool = False) -> Dict[str, Any]:
        """
        Retrieve knowledge based on a query.

        Args:
            query: The search query
            project_id: Optional project scope
            skip_llm: Skip LLM synthesis (default: False)

        Returns:
            Dictionary with 'answer', active/superseded assertions, and 'proof_envelope'.
        """
        if self.embedded_store is not None:
            return self.embedded_store.retrieve(query=query, project_id=project_id)

        payload = {
            "query": query,
            "project_id": project_id,
            "skip_llm": skip_llm,
        }
        payload = {k: v for k, v in payload.items() if v is not None}

        assert self.client is not None
        resp = self.client.post("/api/v1/memory/retrieve", json=payload)
        resp.raise_for_status()
        return resp.json()

    def close(self) -> None:
        if self.embedded_store is not None:
            self.embedded_store.close()
        if self.client is not None:
            self.client.close()
