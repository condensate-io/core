"""MCP query_graph backing stores."""

from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.db.models import Entity
from src.rdf.queries import light_entity_assertions_sparql
from src.rdf.retrieve_sparql import sparql_to_assertion_context


def query_graph_text(
    db: Session, project_id: uuid.UUID, query: str, limit: int
) -> str:
    sparql = light_entity_assertions_sparql(
        project_id, [query], max(limit, 50)
    )
    parts, _, _ = sparql_to_assertion_context(sparql)
    entities = (
        db.execute(
            select(Entity)
            .where(
                Entity.project_id == project_id,
                or_(
                    Entity.canonical_name.ilike(f"%{query}%"),
                    Entity.type.ilike(f"%{query}%"),
                ),
            )
            .limit(limit)
        )
        .scalars()
        .all()
    )
    result_text = f"Causal Graph Query Results for '{query}':\n\n"
    result_text += "--- Entities discovered ---\n"
    if not entities:
        result_text += "No matching entities found.\n"
    for entity in entities:
        result_text += (
            f"- [{entity.type}] {entity.canonical_name} "
            f"(Confidence: {entity.confidence})\n"
        )
    result_text += "\n--- Assertions discovered ---\n"
    if not parts:
        result_text += "No matching assertions found.\n"
    for line in parts[:limit]:
        result_text += f"- {line.replace('Assertion: ', '')}\n"
    return result_text