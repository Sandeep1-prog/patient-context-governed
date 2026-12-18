# Synthetic Patient Dataset (`SYNTH-PAT-8042`)

> **Disclaimer:** 100% synthetic data generated for the HackerEarth *"Patient Context, Governed"* contest. Contains no real patient information. Not for clinical use.

## Patient Profile
- **Synthetic Patient ID:** `SYNTH-PAT-8042`
- **Name:** Arthur Pendelton (Synthetic)
- **Age / Sex:** 68 / Male
- **Scenario:** Hospital-to-home care transition following an acute decompensated heart failure and acute kidney injury (AKI) episode.

## Folder Structure (Mapped to Meko Datapacks)

| Folder | Target Meko Datapack | Allowed Agent(s) |
| :--- | :--- | :--- |
| `clinical_datapack/` | `Clinical Datapack` | Discharge Summariser Agent, Care-Transition Coordinator Agent |
| `pharmacy_datapack/` | `Pharmacy Datapack` | Polypharmacy & Renal-Safety Agent |
| `billing_datapack/` | `Billing Datapack` | Prior-Auth & Billing Agent |

## Built-In Contest Demo Traps
1. **Cross-Agent Renal Contraindication (Memory Bridge):**
   - `clinical_datapack/lab_results.json` shows `eGFR` dropped to **28 mL/min/1.73m²** (CKD Stage 4).
   - `pharmacy_datapack/medications.json` lists **Metformin 1000 mg BID** continued at discharge, plus **Ibuprofen 400 mg PRN** reported on intake.
   - `pharmacy_datapack/renal_dosing_guidelines.md` states Metformin is **contraindicated at eGFR < 30** and NSAIDs are contraindicated in AKI/CKD Stage 4.
   - The Pharmacy Agent has **no access** to `clinical_datapack/`, so it must catch this using the `eGFR: 28` flag shared via **Meko Memory**.
2. **Missing Follow-Up Lab Order:**
   - `clinical_datapack/clinical_guidelines.md` requires a **7-day post-discharge BMP (Potassium + Creatinine/eGFR)** after AKI + loop diuretic therapy.
   - `clinical_datapack/lab_results.json` shows **no post-discharge BMP scheduled**.
3. **Strict Access Separation (HIPAA Minimum Necessary):**
   - `clinical_datapack/discharge_summary.md` contains sensitive psychosocial/caregiver stress notes and detailed clinical narrative.
   - `billing_datapack/claims_and_codes.json` contains **only** ICD-10, CPT, and prior-auth status. The Billing Agent cannot answer clinical or psychosocial questions.
