# backend/main.py
from fastapi import FastAPI
from pydantic import BaseModel
from typing import List, Optional
from .services import verify_prescription

app = FastAPI()

@app.get("/")
def home():
    return {"message": "Backend is working!"}


class VerifyRequest(BaseModel):
    prescription_text: str
    age: Optional[int] = None
    weight_kg: Optional[float] = None
    current_meds: Optional[List[str]] = []
    allergies: Optional[List[str]] = []

@app.post("/verify")
def verify(req: VerifyRequest):
    result = verify_prescription(
        text=req.prescription_text,
        age=req.age,
        weight_kg=req.weight_kg,
        current_meds=req.current_meds or [],
        allergies=req.allergies or []
    )
    return result

@app.get("/")
def read_root():
    return {"status": "ok", "message": "Prescription Verifier API"}
