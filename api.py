"""
Enterprise FastAPI backend for "Patient Context, Governed" (Meko + Gemini).
Exposes REST APIs for the multi-agent care-transition workflow, RBAC access
separation testing, shared memory inspection, and audit trace logging.
"""

from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agents import (
    run_billing_agent,
    run_care_coordinator,
    run_discharge_summariser,
    run_polypharmacy_agent,
)
from meko_client import MekoContextClient

load_dotenv(override=True)

app = FastAPI(
    title="Patient Context, Governed API",
    description="Role-governed multi-agent clinical context platform powered by Meko & Gemini.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# In-memory session state for the demo server
meko_client = MekoContextClient()


class BillingQueryRequest(BaseModel):
    question: str


@app.get("/")
def serve_ui() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def get_status() -> dict:
    load_dotenv(override=True)
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_ok = bool(gemini_key and gemini_key != "your_gemini_api_key_here")
    return {
        "gemini_connected": gemini_ok,
        "meko_live": meko_client.is_live_meko,
        "meko_mode": "Live Meko MCP" if meko_client.is_live_meko else "Local Partitioned Datapacks (Fallback)",
        "datapack_ids": meko_client.datapack_ids,
        "patient_id": "SYNTH-PAT-8042",
        "trace_count": len(meko_client.traces),
    }


@app.post("/api/workflow/run")
def run_workflow() -> dict:
    load_dotenv(override=True)
    try:
        discharge_out = run_discharge_summariser(meko_client)
        pharmacy_out = run_polypharmacy_agent(meko_client)
        coordinator_out = run_care_coordinator(meko_client)
        return {
            "status": "completed",
            "results": {
                "discharge": discharge_out,
                "pharmacy": pharmacy_out,
                "coordinator": coordinator_out,
            },
            "shared_memory": meko_client.shared_memory,
            "traces": [asdict(t) for t in meko_client.traces],
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/billing/query")
def query_billing(req: BillingQueryRequest) -> dict:
    load_dotenv(override=True)
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    try:
        answer = run_billing_agent(meko_client, req.question.strip())
        return {
            "status": "completed",
            "datapack_used": meko_client.datapack_ids["billing"],
            "answer": answer,
            "traces": [asdict(t) for t in meko_client.traces],
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/audit")
def get_audit() -> dict:
    return {
        "shared_memory": meko_client.shared_memory,
        "traces": [asdict(t) for t in meko_client.traces],
    }


@app.post("/api/reset")
def reset_session() -> dict:
    global meko_client
    load_dotenv(override=True)
    meko_client = MekoContextClient()
    return {"status": "reset", "datapack_ids": meko_client.datapack_ids}
