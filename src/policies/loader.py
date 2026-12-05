"""Loads policy definitions from disk and maintains synchronized NetworkX graphs."""

import json
import threading
from pathlib import Path
from typing import Any, Optional

import networkx as nx
from sqlalchemy.orm import Session

from src.core.exceptions import PolicyEngineError
from src.database.models import PolicyVersion
from src.knowledge_graph.builder import PolicyGraphBuilder
from src.knowledge_graph.validator import GraphValidationReport, GraphValidator

_DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[2] / "data" / "policies" / "default_policy_v1.json"


class PolicyRegistry:
    """Thread-safe registry holding validated NetworkX policy graphs keyed by version."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._graphs: dict[str, nx.MultiDiGraph] = {}
        self._raw_defs: dict[str, dict[str, Any]] = {}
        self._forced_unavailable: bool = False

    def set_unavailable_for_test(self, unavailable: bool) -> None:
        """Simulate policy engine outage to verify fail-closed behaviour in tests."""
        with self._lock:
            self._forced_unavailable = unavailable

    def clear_cache(self) -> None:
        with self._lock:
            self._graphs.clear()
            self._raw_defs.clear()

    def load_default_policy(self, db: Session, path: Path | None = None) -> str:
        policy_path = path or _DEFAULT_POLICY_PATH
        with open(policy_path, "r", encoding="utf-8") as f:
            definition = json.load(f)
        version = PolicyGraphBuilder.persist_policy_definition(db, definition, activate=True)
        graph = PolicyGraphBuilder.build_networkx_graph(db, version)
        report = GraphValidator.validate(graph, version)
        pv = db.get(PolicyVersion, version)
        if pv is not None:
            pv.is_valid = report.is_valid
        db.flush()
        if not report.is_valid:
            raise PolicyEngineError(f"Default policy graph validation failed: {report.errors}")
        with self._lock:
            self._graphs[version] = graph
            self._raw_defs[version] = definition
        return version

    def get_active_version(self, db: Session) -> str:
        with self._lock:
            if self._forced_unavailable:
                raise PolicyEngineError("Policy engine is currently unavailable (simulated outage).")
        pv = db.query(PolicyVersion).filter(PolicyVersion.is_active.is_(True)).first()
        if pv is None:
            raise PolicyEngineError("No active policy version configured.")
        if not pv.is_valid:
            raise PolicyEngineError(f"Active policy version '{pv.version}' is marked invalid.")
        return pv.version

    def get_graph(self, db: Session, policy_version: Optional[str] = None) -> nx.MultiDiGraph:
        with self._lock:
            if self._forced_unavailable:
                raise PolicyEngineError("Policy engine is currently unavailable.")

        version = policy_version or self.get_active_version(db)
        with self._lock:
            if version in self._graphs:
                return self._graphs[version]

        pv = db.get(PolicyVersion, version)
        if pv is None or not pv.is_valid:
            raise PolicyEngineError(f"Policy version '{version}' not found or invalid.")

        graph = PolicyGraphBuilder.build_networkx_graph(db, version)
        report = GraphValidator.validate(graph, version)
        if not report.is_valid:
            raise PolicyEngineError(f"Policy graph '{version}' failed validation: {report.errors}")

        with self._lock:
            self._graphs[version] = graph
            self._raw_defs[version] = pv.raw_definition_json
        return graph

    def get_policy_rules(self, db: Session, policy_version: Optional[str] = None) -> dict[str, Any]:
        version = policy_version or self.get_active_version(db)
        with self._lock:
            if version in self._raw_defs:
                return self._raw_defs[version]
        pv = db.get(PolicyVersion, version)
        if pv is None:
            raise PolicyEngineError(f"Policy version '{version}' not found.")
        with self._lock:
            self._raw_defs[version] = pv.raw_definition_json
        return pv.raw_definition_json

    def validate_version(self, db: Session, policy_version: Optional[str] = None) -> GraphValidationReport:
        version = policy_version or self.get_active_version(db)
        graph = PolicyGraphBuilder.build_networkx_graph(db, version)
        report = GraphValidator.validate(graph, version)
        pv = db.get(PolicyVersion, version)
        if pv is not None:
            pv.is_valid = report.is_valid
            db.flush()
        return report


policy_registry = PolicyRegistry()
