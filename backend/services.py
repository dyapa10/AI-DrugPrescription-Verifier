# backend/services.py
import os, re, json
from typing import List, Optional, Dict, Tuple
from rapidfuzz import process, fuzz

BASE = os.path.dirname(__file__)
FORMULARY_PATH = os.path.join(BASE, "data", "formulary.json")
with open(FORMULARY_PATH, "r", encoding="utf-8") as f:
    FORMULARY = json.load(f)

INTERACTIONS = FORMULARY.get("interactions", {})
BANNED_ABBR = {"U": "units", "IU": "international units", "QD": "daily", "QOD": "every other day"}

def extract_entities(text: str) -> Dict:
    text = text.replace("\n", " ").strip()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|mL|units|IU)", text, re.I)
    strength_value = float(m.group(1)) if m else None
    strength_unit = m.group(2).lower() if m else None

    route = None
    for r in ["oral","po","iv","im","sc","topical","inhalation","nasal","rectal","sublingual"]:
        if re.search(rf"\b{r}\b", text, re.I):
            route = r
            break

    freq = None
    for f in ["once daily","once","bid","tid","qid","q6h","q8h","q12h","daily","prn","at bedtime","twice daily"]:
        if re.search(rf"\b{re.escape(f)}\b", text, re.I):
            freq = f
            break

    dur_match = re.search(r"for\s+(\d+)\s*(day|days|week|weeks|month|months)\b", text, re.I)
    duration = f"{dur_match.group(1)} {dur_match.group(2)}" if dur_match else None

    # fuzzy match to formulary drug names
    tokens = re.split(r"[\,\.\;\:\n]", text)
    best_score = 0; best_name = None
    for seg in tokens:
        seg = seg.strip()
        if not seg: continue
        name, score, _ = process.extractOne(seg.lower(), list(FORMULARY["drugs"].keys()), scorer=fuzz.WRatio)
        if score > best_score:
            best_score = score
            best_name = name
    drug_raw = best_name if best_score >= 60 else None

    return {
        "raw_text": text,
        "drug_raw": drug_raw,
        "ner_score": best_score,
        "strength_value": strength_value,
        "strength_unit": strength_unit,
        "route": route,
        "frequency": freq,
        "duration": duration
    }

def normalize_drug(drug_raw: Optional[str]) -> Tuple[Optional[str], int]:
    if not drug_raw: return None, 0
    name, score, _ = process.extractOne(drug_raw.lower(), list(FORMULARY["drugs"].keys()), scorer=fuzz.WRatio)
    return (name if score >= 70 else None), score

def check_interactions(drug: str, current_meds: List[str]) -> List[str]:
    issues = []
    if not drug: return issues
    base = drug.lower()
    for m in current_meds or []:
        m_norm, _ = normalize_drug(m)
        if not m_norm: continue
        pair = tuple(sorted([base, m_norm])); key = "|".join(pair)
        if key in INTERACTIONS:
            issues.append(f"Interaction: {drug} & {m_norm}: {INTERACTIONS[key]}")
    return issues

def recommend_dosage(drug: str, age_years: Optional[int], weight_kg: Optional[float]) -> Dict:
    res = {"recommended_min": None, "recommended_max": None, "unit": None, "notes": None}
    if not drug: return res
    info = FORMULARY["drugs"].get(drug.lower())
    if not info:
        res["notes"] = "Drug not in formulary."
        return res
    if age_years is not None and age_years < 18 and weight_kg:
        pk = info.get("pediatric_mg_per_kg")
        if pk:
            res["recommended_min"] = round(pk["min"] * weight_kg, 2)
            res["recommended_max"] = round(pk["max"] * weight_kg, 2)
            res["unit"] = info.get("unit", "mg")
            res["notes"] = "Pediatric mg/kg range."
            return res
    res["recommended_min"] = info.get("adult_mg_min")
    res["recommended_max"] = info.get("adult_mg_max")
    res["unit"] = info.get("unit", "mg")
    res["notes"] = "Adult dose range from formulary."
    return res

def suggest_alternatives(drug: str, patient_profile: Dict) -> List[str]:
    alternatives = []
    if not drug: return alternatives
    info = FORMULARY["drugs"].get(drug.lower())
    if not info: return alternatives
    tclass = info.get("therapeutic_class")
    for name, meta in FORMULARY["drugs"].items():
        if name == drug.lower(): continue
        if meta.get("therapeutic_class") == tclass:
            alternatives.append(name)
    return alternatives[:3]

def watson_explain(summary: str) -> str:
    # placeholder — integrate IBM watsonx.ai / Assistant here with API keys later
    return "[Explanation] " + summary

def verify_prescription(text: str,
                        age: Optional[int] = None,
                        weight_kg: Optional[float] = None,
                        current_meds: List[str] = None,
                        allergies: List[str] = None) -> Dict:
    ents = extract_entities(text)
    norm_name, score = normalize_drug(ents.get("drug_raw"))
    dosage_info = recommend_dosage(norm_name, age, weight_kg)
    interactions = check_interactions(norm_name, current_meds or [])
    alternatives = suggest_alternatives(norm_name, {"age": age, "allergies": allergies})
    prescribed_within_range = None
    if ents.get("strength_value") and dosage_info.get("recommended_min"):
        rv = ents["strength_value"]
        lo = dosage_info["recommended_min"] or -1
        hi = dosage_info["recommended_max"] or float('inf')
        prescribed_within_range = (lo <= rv <= hi)
    issues = []
    if not norm_name:
        issues.append("Drug name not identified with confidence.")
    if not ents.get("strength_value"):
        issues.append("Strength/dose not identified.")
    if not ents.get("frequency"):
        issues.append("Frequency not identified.")
    for abbr in BANNED_ABBR:
        if re.search(rf"\b{abbr}\b", text, re.I):
            issues.append(f"Ambiguous abbreviation '{abbr}' found.")
    issues += interactions
    verdict = "Pass" if (not issues and (prescribed_within_range is not False)) else ("Needs review" if issues else "Pass")
    explanation = watson_explain(f"drug={norm_name}, score={score}, issues={issues}")
    return {
        "extracted": ents,
        "normalized_drug": norm_name,
        "ner_score": score,
        "dosage_info": dosage_info,
        "prescribed_within_recommended_range": prescribed_within_range,
        "interactions": interactions,
        "alternatives": alternatives,
        "issues": issues,
        "verdict": verdict,
        "explanation": explanation
    }
