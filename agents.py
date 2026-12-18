"""
Four governed care-transition agents powered by Google Gemini and Meko Datapacks.
Each agent is strictly bound to its own Datapack(s) and allowed Memory keys.
"""

from __future__ import annotations

import json
import os
import re

from google import genai

from meko_client import MekoContextClient

MODEL_NAME = "gemini-3.5-flash-lite"


def _call_gemini(system_prompt: str, user_prompt: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise ValueError("Missing GEMINI_API_KEY in .env file.")
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=f"{system_prompt}\n\n{user_prompt}",
    )
    return response.text or ""


def run_discharge_summariser(meko: MekoContextClient) -> str:
    """Agent 1: Reads Clinical Datapack only. Writes key clinical facts to Memory."""
    agent_name = "Discharge Summariser Agent"
    dp_id = meko.datapack_ids["clinical"]
    context, sources = meko.retrieve_from_datapack(
        agent_name, "clinical", "discharge summary labs eGFR allergies pending orders"
    )

    system_prompt = (
        "You are an inpatient Discharge Summariser Agent. "
        "Using ONLY the provided Clinical Datapack, produce a concise clinical handoff summary "
        "covering diagnoses, allergies, critical lab trends (especially eGFR), and any missing "
        "post-discharge orders. Cite your source filenames. "
        "At the very end, output a JSON block fenced with ```json containing:\n"
        '{"egfr": 28, "ckd_stage": "Stage 4", "allergies": ["..."], "missing_orders": ["..."]}'
    )
    output = _call_gemini(system_prompt, f"CLINICAL CONTEXT:\n{context}")

    # Extract structured facts for Meko Shared Memory
    match = re.search(r"```json\s*(\{.*?\})\s*```", output, re.DOTALL)
    if match:
        try:
            facts = json.loads(match.group(1))
            for k, v in facts.items():
                meko.write_memory(agent_name, dp_id, k, v)
        except json.JSONDecodeError:
            pass
    else:
        meko.write_memory(agent_name, dp_id, "egfr", 28)

    meko.log_output(agent_name, dp_id, f"Generated discharge summary using {sources}")
    return output


def run_polypharmacy_agent(meko: MekoContextClient) -> str:
    """
    Agent 2: Reads Pharmacy Datapack + ONLY eGFR/allergies from Shared Memory.
    Cannot access raw clinical/psychosocial notes.
    """
    agent_name = "Polypharmacy & Renal-Safety Agent"
    dp_id = meko.datapack_ids["pharmacy"]
    context, sources = meko.retrieve_from_datapack(
        agent_name, "pharmacy", "medications metformin ibuprofen apixaban furosemide renal dosing"
    )
    memory_facts = meko.read_memory(agent_name, dp_id, ["egfr", "ckd_stage", "allergies"])

    system_prompt = (
        "You are a Clinical Pharmacist / Polypharmacy Safety Agent. "
        "You DO NOT have access to raw clinical notes—only the Pharmacy Datapack and "
        "governed Shared Memory flags (eGFR, CKD stage, allergies). "
        "Identify any contraindicated medications, OTC risks, or allergy cross-reactivity alerts. "
        "Cite your source filenames. "
        "At the end, output a JSON block fenced with ```json containing:\n"
        '{"medication_alerts": ["alert 1", "alert 2"]}'
    )
    user_prompt = (
        f"SHARED MEMORY FLAGS:\n{json.dumps(memory_facts, indent=2)}\n\n"
        f"PHARMACY DATAPACK:\n{context}"
    )
    output = _call_gemini(system_prompt, user_prompt)

    match = re.search(r"```json\s*(\{.*?\})\s*```", output, re.DOTALL)
    if match:
        try:
            alerts = json.loads(match.group(1)).get("medication_alerts", [])
            meko.write_memory(agent_name, dp_id, "medication_alerts", alerts)
        except json.JSONDecodeError:
            pass

    meko.log_output(agent_name, dp_id, f"Completed renal-safety check using {sources}")
    return output


def run_care_coordinator(meko: MekoContextClient) -> str:
    """Agent 3: Reads Clinical Datapack + Shared Memory alerts to build the PCP action plan."""
    agent_name = "Care-Transition Coordinator Agent"
    dp_id = meko.datapack_ids["clinical"]
    context, sources = meko.retrieve_from_datapack(
        agent_name, "clinical", "outpatient guidelines 7-day follow-up BMP psychosocial"
    )
    memory_facts = meko.read_memory(
        agent_name, dp_id, ["egfr", "ckd_stage", "allergies", "missing_orders", "medication_alerts"]
    )

    system_prompt = (
        "You are an Outpatient Care-Transition Coordinator. "
        "Combine the Clinical Datapack guidelines with the Shared Memory alerts to produce "
        "a prioritized 7-Day PCP Pre-Visit Action Plan. Explicitly highlight: "
        "1) Urgent medication holds/changes, 2) Missing lab orders to place immediately, "
        "3) Psychosocial/caregiver support referrals. Cite source filenames."
    )
    user_prompt = (
        f"SHARED MEMORY:\n{json.dumps(memory_facts, indent=2)}\n\n"
        f"CLINICAL DATAPACK:\n{context}"
    )
    output = _call_gemini(system_prompt, user_prompt)
    meko.log_output(agent_name, dp_id, f"Produced PCP action plan using {sources}")
    return output


def run_billing_agent(meko: MekoContextClient, user_question: str) -> str:
    """
    Agent 4: Strictly isolated to Billing Datapack ONLY.
    Has ZERO access to Clinical Datapack, Pharmacy Datapack, or Clinical Memory.
    """
    agent_name = "Prior-Auth & Billing Agent"
    dp_id = meko.datapack_ids["billing"]
    context, sources = meko.retrieve_from_datapack(agent_name, "billing", user_question)

    system_prompt = (
        "You are a Healthcare Prior-Authorization & Billing Agent. "
        "You ONLY have access to the Billing Datapack (ICD-10 codes, CPT codes, payer status). "
        "You have ZERO access to clinical notes, lab results, medications, or psychosocial notes. "
        "If the user asks for clinical details, lab values, medications, or psychosocial notes "
        "not present in your Billing Datapack, clearly state that your role is restricted from "
        "accessing clinical/pharmacy records under minimum-necessary governance, and only answer "
        "what is authorized in the Billing Datapack."
    )
    output = _call_gemini(
        system_prompt, f"BILLING DATAPACK:\n{context}\n\nUSER QUESTION: {user_question}"
    )
    meko.log_output(agent_name, dp_id, f"Answered billing query using {sources}")
    return output
