"""
Meko Context Client with strict Datapack isolation, Shared Memory, and Audit Traces.

Supports:
1. Live Meko MCP / REST calls when MEKO_API_KEY is configured.
2. Strict local partitioned datapack fallback (reading ONLY from the authorized
   synthetic_data/<datapack> folder) so the governance boundary is always enforced
   and testable.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests

BASE_DATA_DIR = Path(__file__).parent / "synthetic_data"

DATAPACK_FOLDER_MAP = {
    "clinical-datapack": BASE_DATA_DIR / "clinical_datapack",
    "pharmacy-datapack": BASE_DATA_DIR / "pharmacy_datapack",
    "billing-datapack": BASE_DATA_DIR / "billing_datapack",
}


@dataclass
class TraceEvent:
    trace_id: str
    timestamp: str
    agent_name: str
    action: str  # "KB_RETRIEVE" | "MEMORY_READ" | "MEMORY_WRITE" | "AGENT_OUTPUT"
    datapack_id: str
    detail: str
    sources: list[str] = field(default_factory=list)


class MekoContextClient:
    """Governed interface to Meko Datapacks, Shared Memory, and Decision Traces."""

    def __init__(self) -> None:
        self.api_key = os.getenv("MEKO_API_KEY", "").strip()
        self.mcp_url = os.getenv("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp").strip()
        self.datapack_ids = {
            "clinical": os.getenv("CLINICAL_DATAPACK_ID", "clinical-datapack").strip(),
            "pharmacy": os.getenv("PHARMACY_DATAPACK_ID", "pharmacy-datapack").strip(),
            "billing": os.getenv("BILLING_DATAPACK_ID", "billing-datapack").strip(),
        }
        # Map custom datapack IDs back to their local role folder for fallback
        self._id_to_role = {v: k for k, v in self.datapack_ids.items()}
        self.shared_memory: dict[str, Any] = {}
        self.traces: list[TraceEvent] = []

    @property
    def is_live_meko(self) -> bool:
        return bool(self.api_key and self.api_key != "your_meko_api_key_here")

    def _record_trace(
        self,
        agent_name: str,
        action: str,
        datapack_id: str,
        detail: str,
        sources: list[str] | None = None,
    ) -> TraceEvent:
        event = TraceEvent(
            trace_id=f"tr-{uuid.uuid4().hex[:8]}",
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            agent_name=agent_name,
            action=action,
            datapack_id=datapack_id,
            detail=detail,
            sources=sources or [],
        )
        self.traces.append(event)
        return event

    def _call_meko_mcp(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
        """Attempt a JSON-RPC MCP tool call against Meko's hosted endpoint."""
        if not self.is_live_meko:
            return None
        try:
            payload = {
                "jsonrpc": "2.0",
                "id": uuid.uuid4().hex[:8],
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments},
            }
            resp = requests.post(
                self.mcp_url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                timeout=12,
            )
            if resp.status_code == 200:
                return resp.json()
        except requests.RequestException:
            pass
        return None

    def retrieve_from_datapack(
        self, agent_name: str, role_key: str, query: str
    ) -> tuple[str, list[str]]:
        """
        Retrieve context strictly from the single datapack assigned to `role_key`.
        `role_key` must be one of: 'clinical', 'pharmacy', 'billing'.
        """
        datapack_id = self.datapack_ids[role_key]

        # 1. Try live Meko MCP search first if configured
        mcp_result = self._call_meko_mcp(
            "knowledgebase_search",
            {"datapack_id": datapack_id, "query": query},
        )
        if mcp_result and "result" in mcp_result:
            text = json.dumps(mcp_result["result"], indent=2)
            sources = [f"meko://{datapack_id}/knowledgebase"]
            self._record_trace(
                agent_name=agent_name,
                action="KB_RETRIEVE",
                datapack_id=datapack_id,
                detail=f"Live Meko KB search for: '{query}'",
                sources=sources,
            )
            return text, sources

        # 2. Strict partitioned fallback: ONLY read the folder for this role_key
        folder = DATAPACK_FOLDER_MAP[f"{role_key}-datapack"]
        chunks: list[str] = []
        sources: list[str] = []
        for file_path in sorted(folder.iterdir()):
            if file_path.is_file():
                sources.append(f"{role_key}-datapack/{file_path.name}")
                chunks.append(f"--- SOURCE: {file_path.name} ---\n{file_path.read_text(encoding='utf-8')}")

        self._record_trace(
            agent_name=agent_name,
            action="KB_RETRIEVE",
            datapack_id=datapack_id,
            detail=f"Retrieved {len(sources)} authorized file(s) for query: '{query}'",
            sources=sources,
        )
        return "\n\n".join(chunks), sources

    def write_memory(self, agent_name: str, datapack_id: str, key: str, value: Any) -> None:
        """Write a governed fact to shared Meko Memory and log a trace."""
        self.shared_memory[key] = value
        self._call_meko_mcp(
            "add_memory",
            {"datapack_id": datapack_id, "content": f"{key}: {json.dumps(value)}"},
        )
        self._record_trace(
            agent_name=agent_name,
            action="MEMORY_WRITE",
            datapack_id=datapack_id,
            detail=f"Wrote '{key}' = {value}",
            sources=[f"memory://{key}"],
        )

    def read_memory(self, agent_name: str, datapack_id: str, keys: list[str]) -> dict[str, Any]:
        """Read only the explicitly requested keys from shared Meko Memory."""
        result = {k: self.shared_memory[k] for k in keys if k in self.shared_memory}
        self._record_trace(
            agent_name=agent_name,
            action="MEMORY_READ",
            datapack_id=datapack_id,
            detail=f"Read memory keys {list(result.keys())}",
            sources=[f"memory://{k}" for k in result.keys()],
        )
        return result

    def log_output(self, agent_name: str, datapack_id: str, summary: str) -> None:
        self._record_trace(
            agent_name=agent_name,
            action="AGENT_OUTPUT",
            datapack_id=datapack_id,
            detail=summary,
        )
