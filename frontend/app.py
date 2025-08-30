# frontend/streamlit_app.py
import streamlit as st

import requests
import os
import json
import pandas as pd

API_BASE = os.getenv("API_BASE", "http://localhost:8000")

st.set_page_config(page_title="AI Prescription Verifier", layout="centered")
st.title("AI Prescription Verifier — Demo")
st.markdown(
    "Upload a prescription text or paste it below. This demo uses a toy formulary and local heuristics."
)

# ---- Form ----
with st.form("rx_form"):
    presc_text = st.text_area(
        "Prescription text", height=150, help="Paste prescription text (or OCR output)."
    )
    age = st.number_input("Patient age (years)", min_value=0, max_value=150, value=30)
    weight = st.number_input("Patient weight (kg)", min_value=0.0, max_value=300.0, value=70.0)
    current_meds = st.text_input(
        "Current medications (comma-separated)", help="E.g. warfarin, ibuprofen"
    )
    allergies = st.text_input("Allergies (comma-separated)")
    submit = st.form_submit_button("Verify")

# ---- Processing ----
if submit:
    if not presc_text.strip():
        st.error("Please enter prescription text.")
    else:
        payload = {
            "prescription_text": presc_text,
            "age": int(age),
            "weight_kg": float(weight),
            "current_meds": [c.strip() for c in current_meds.split(",") if c.strip()],
            "allergies": [a.strip() for a in allergies.split(",") if a.strip()]
        }
        try:
            with st.spinner("Verifying..."):
                resp = requests.post(f"{API_BASE}/verify", json=payload, timeout=15)
            
            if resp.status_code == 200:
                data = resp.json()
                
                # ---- Verdict ----
                st.subheader("Verdict")
                verdict = data.get("verdict", "Needs review")
                if verdict.lower() == "pass":
                    st.success(f"✅ {verdict}")
                elif verdict.lower() == "fail":
                    st.error(f"❌ {verdict}")
                else:
                    st.warning(f"⚠️ {verdict}")
                
                # ---- Extracted Info ----
                st.subheader("Extracted Info")
                extracted = data.get("extracted", {})
                with st.expander("View Extracted Info"):
                    try:
                        st.table(pd.json_normalize(extracted))
                    except:
                        st.write(str(extracted))
                
                # ---- Normalized Drug ----
                st.subheader("Normalized Drug")
                normalized_drug = data.get("normalized_drug", "N/A")
                ner_score = data.get("ner_score", "N/A")
                st.write(f"{normalized_drug} (NER score: {ner_score})")
                
                # ---- Dosage Recommendation ----
                st.subheader("Dosage Recommendation")
                dosage_info = data.get("dosage_info", {})
                prescribed_value = extracted.get("strength_value", "N/A")
                
                # Build table for recommended vs prescribed
                dosage_table = pd.DataFrame([{
                    "Recommended Min": dosage_info.get("recommended_min"),
                    "Recommended Max": dosage_info.get("recommended_max"),
                    "Prescribed": prescribed_value,
                    "Unit": dosage_info.get("unit"),
                    "Notes": dosage_info.get("notes")
                }])
                st.table(dosage_table)
                
                # ---- Prescribed within recommended range ----
                st.subheader("Within Recommended Range?")
                within_range = data.get("prescribed_within_recommended_range", "N/A")
                if within_range is True:
                    st.success("✅ Yes")
                elif within_range is False:
                    st.error("❌ No")
                else:
                    st.warning("⚠️ Unknown")
                
                # ---- Interaction Warnings ----
                st.subheader("Interaction Warnings")
                interactions = data.get("interactions", [])
                if interactions:
                    for it in interactions:
                        st.error(f"⚠️ {str(it)}")
                else:
                    st.success("✅ No interactions flagged.")
                
                # ---- Allergy Warnings ----
                st.subheader("Allergy Warnings")
                matched_allergies = data.get("allergy_warnings", [])
                if matched_allergies:
                    for a in matched_allergies:
                        st.error(f"⚠️ Allergy alert: {a}")
                else:
                    st.success("✅ No allergy issues detected.")
                
                # ---- Alternative Suggestions ----
                st.subheader("Alternative Suggestions")
                alternatives = data.get("alternatives", [])
                st.write(", ".join([str(a) for a in alternatives]) if alternatives else "None")
                
                # ---- Explanation ----
                st.subheader("Explanation (Watson / Template)")
                explanation = data.get("explanation", "")
                with st.expander("View Explanation"):
                    st.write(str(explanation))
                
                # ---- Issues ----
                st.subheader("Issues")
                issues = data.get("issues", [])
                st.write(", ".join([str(i) for i in issues]) if issues else "No issues detected.")
                
                # ---- Download Report ----
                st.subheader("Download Report")
                report_data = {
                    "Drug": normalized_drug,
                    "NER Score": ner_score,
                    "Prescribed Dose": prescribed_value,
                    "Unit": dosage_info.get("unit"),
                    "Within Range": within_range,
                    "Interactions": ", ".join(interactions) if interactions else "None",
                    "Alternatives": ", ".join(alternatives) if alternatives else "None",
                    "Issues": ", ".join(issues) if issues else "None",
                    "Explanation": explanation
                }
                report_df = pd.DataFrame([report_data])
                st.download_button(
                    label="Download CSV Report",
                    data=report_df.to_csv(index=False),
                    file_name="prescription_report.csv",
                    mime="text/csv"
                )
            
            else:
                st.error(f"API error: {resp.status_code} - {resp.text}")
        
        except Exception as e:
            st.error(f"Request failed: {e}")
