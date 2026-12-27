import uuid
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.models import Entity, Relation
from src.engine.rdf_generation import current_generation

_ANALYTICS_CACHE: Dict[Tuple[str, int, str], Any] = {}


class GraphAnalyst:
    def __init__(self, db: Session, project_id: uuid.UUID):
        self.db = db
        self.project_id = project_id
        self._generation = current_generation(project_id)
        self.graph = self._build_graph()

    def _cache_get(self, kind: str):
        key = (str(self.project_id), self._generation, kind)
        return _ANALYTICS_CACHE.get(key)

    def _cache_set(self, kind: str, value: Any) -> None:
        key = (str(self.project_id), self._generation, kind)
        _ANALYTICS_CACHE[key] = value

    def _build_graph(self) -> nx.DiGraph:
        cached = self._cache_get("graph")
        if cached is not None:
            return cached
        graph = nx.DiGraph()
        entities = self.db.execute(
            select(Entity).where(Entity.project_id == self.project_id)
        ).scalars().all()
        for entity in entities:
            graph.add_node(
                str(entity.id), label=entity.canonical_name, type=entity.type
            )
        relations = self.db.execute(
            select(Relation).where(Relation.project_id == self.project_id)
        ).scalars().all()
        for relation in relations:
            graph.add_edge(
                str(relation.from_id),
                str(relation.to_id),
                type=relation.relation_type,
                weight=relation.strength,
            )
        self._cache_set("graph", graph)
        return graph

    def get_centrality(self) -> List[Dict[str, Any]]:
        cached = self._cache_get("centrality")
        if cached is not None:
            return cached
        if not self.graph.nodes:
            return []
        try:
            pagerank = nx.pagerank(self.graph, weight="weight")
            sorted_nodes = sorted(pagerank.items(), key=lambda x: x[1], reverse=True)
            results = []
            for node_id, score in sorted_nodes:
                node_data = self.graph.nodes.get(node_id, {})
                results.append(
                    {
                        "id": node_id,
                        "label": node_data.get("label", "Unknown"),
                        "score": round(score, 4),
                    }
                )
            self._cache_set("centrality", results)
            return results
        except Exception:
            return []

    def get_communities(self) -> List[Dict[str, Any]]:
        cached = self._cache_get("communities")
        if cached is not None:
            return cached
        if not self.graph.nodes:
            return []
        try:
            undirected = self.graph.to_undirected()
            communities = list(nx.community.label_propagation_communities(undirected))
            results = []
            for index, comm in enumerate(communities):
                results.append(
                    {
                        "community_id": index,
                        "nodes": [
                            self.graph.nodes.get(node, {}).get("label", node)
                            for node in comm
                        ],
                    }
                )
            self._cache_set("communities", results)
            return results
        except Exception:
            return []

    def get_bottlenecks(self) -> List[Dict[str, Any]]:
        cached = self._cache_get("bottlenecks")
        if cached is not None:
            return cached
        if not self.graph.nodes:
            return []
        try:
            betweenness = nx.betweenness_centrality(self.graph, weight="weight")
            sorted_nodes = sorted(betweenness.items(), key=lambda x: x[1], reverse=True)
            top = sorted_nodes[:10]
            results = [
                {
                    "id": node_id,
                    "label": self.graph.nodes.get(node_id, {}).get("label", "Unknown"),
                    "score": round(score, 4),
                }
                for node_id, score in top
                if score > 0
            ]
            self._cache_set("bottlenecks", results)
            return results
        except Exception:
            return []