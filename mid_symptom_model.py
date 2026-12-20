"""
MID Dual-Mode Medicine Information System
Mode 1: Symptom-based catalogue retrieval
Mode 2: Medicine-based documented uses and safety information

This is an information-retrieval prototype for professional review.
It is not a diagnostic, prescribing, or patient-specific effectiveness system.
"""
import argparse
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openpyxl import load_workbook
from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BASE = Path(__file__).resolve().parent
DB = BASE / "mid_medicines.db"
STATIC = BASE / "static"
STATIC.mkdir(exist_ok=True)

ALIASES = {
    "name": ["NAME"],
    "link": ["LINK"],
    "contains": ["CONTAINS"],
    "introduction": ["INTRODUCTION"],
    "uses": ["USES"],
    "benefits": ["BENEFITS"],
    "side_effects": ["SIDE_EFFECT", "SIDE_EFFECTS"],
    "how_to_use": ["HOW_TO_USE"],
    "how_works": ["HOW_WORKS"],
    "therapeutic_class": ["THERAPEUTIC_CLASS"],
    "chemical_class": ["CHEMICAL_CLASS"],
    "pregnancy": ["SAFETY_ADVICE_TO_PREGNANCY"],
    "breastfeeding": ["SAFETY_ADVICE_TO_BREAST_FEEDING"],
    "kidney": ["SAFETY_ADVICE_TO_KIDNEY"],
    "liver": ["SAFETY_ADVICE_TO_LIVER"],
    "alcohol": ["SAFETY_ADVICE_TO_ALCOHOL"],
    "driving": ["SAFETY_ADVICE_TO_DRIVING"],
}
DATA_FIELDS = list(ALIASES.keys())
RED_FLAGS = [
    "chest pain", "difficulty breathing", "shortness of breath",
    "cannot breathe", "severe bleeding", "unconscious",
    "loss of consciousness", "seizure", "convulsion",
    "face drooping", "one-sided weakness", "slurred speech", "overdose"
]

def import_dataset(excel_file: str) -> int:
    path = Path(excel_file)
    if not path.is_file():
        raise FileNotFoundError(f"Cannot find dataset: {path}")

    print("Reading workbook in streaming mode. This may take several minutes...", flush=True)
    workbook = load_workbook(path, read_only=True, data_only=True)
    staging_path = None
    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        headers = next(rows, None)
        if not headers:
            raise ValueError("The workbook is empty.")

        header_map = {
            str(value).strip().upper(): index
            for index, value in enumerate(headers) if value is not None
        }
        source_indices = {
            target: next((header_map[c] for c in aliases if c in header_map), None)
            for target, aliases in ALIASES.items()
        }
        if source_indices["name"] is None:
            raise ValueError("The first worksheet must contain a NAME column.")

        fd, tmp_name = tempfile.mkstemp(
            prefix="mid_medicines_", suffix=".db", dir=BASE
        )
        os.close(fd)
        staging_path = Path(tmp_name)

        columns_sql = ", ".join(f'"{col}" TEXT' for col in DATA_FIELDS)
        placeholders = ", ".join("?" for _ in DATA_FIELDS)
        insert_sql = f"INSERT INTO medicines ({', '.join(DATA_FIELDS)}) VALUES ({placeholders})"
        imported, batch = 0, []

        with closing(sqlite3.connect(staging_path)) as con:
            con.execute(f"CREATE TABLE medicines ({columns_sql})")
            con.execute("CREATE INDEX idx_medicine_name ON medicines(name)")
            for row_number, row in enumerate(rows, start=2):
                name_idx = source_indices["name"]
                name = row[name_idx] if name_idx < len(row) else None
                if name is None or not str(name).strip():
                    continue
                values = tuple(
                    str(row[idx]).strip() if idx is not None and idx < len(row) and row[idx] is not None else ""
                    for idx in source_indices.values()
                )
                batch.append(values)
                if len(batch) >= 1000:
                    con.executemany(insert_sql, batch)
                    imported += len(batch)
                    batch.clear()
                if row_number % 20000 == 0:
                    print(f"Processed {row_number:,} rows; imported {imported + len(batch):,}", flush=True)
            if batch:
                con.executemany(insert_sql, batch)
                imported += len(batch)
            con.commit()

        if imported == 0:
            raise ValueError("No medicine rows with a non-empty NAME were found.")
        staging_path.replace(DB)
        staging_path = None
        print(f"Imported {imported:,} medicine records into: {DB}")
        return imported
    finally:
        workbook.close()
        if staging_path and staging_path.exists():
            staging_path.unlink()

def connect_db():
    if not DB.exists():
        raise HTTPException(
            status_code=503,
            detail="Database not found. Run: python mid_symptom_model.py --import MID.xlsx"
        )
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def get_all_data():
    with closing(connect_db()) as con:
        return [dict(row) for row in con.execute(
            f"SELECT {', '.join(DATA_FIELDS)} FROM medicines"
        ).fetchall()]

class SymptomRequest(BaseModel):
    symptoms: str = Field(min_length=3, max_length=2000)
    age: Optional[int] = Field(default=None, ge=0, le=120)
    allergies: Optional[str] = Field(default=None, max_length=1000)
    current_medicines: Optional[str] = Field(default=None, max_length=2000)
    conditions: str = Field(default="", max_length=2000)
    pregnant_or_breastfeeding: bool = False
    top_k: int = Field(default=5, ge=1, le=20)
    min_similarity: float = Field(default=0.10, ge=0.0, le=1.0)

def emergency_terms(text: str):
    lower = text.lower()
    return [term for term in RED_FLAGS if term in lower]

def prepare_symptom_search():
    global DATA, VECTORIZER, MATRIX
    if DATA is None:
        DATA = get_all_data()
        if not DATA:
            raise HTTPException(status_code=503, detail="The medicine database is empty.")
        corpus = [str(row.get("uses", "")) for row in DATA]
        VECTORIZER = TfidfVectorizer(
            lowercase=True, stop_words="english",
            ngram_range=(1, 2), max_features=100000, sublinear_tf=True
        )
        MATRIX = VECTORIZER.fit_transform(corpus)

app = FastAPI(
    title="MID Dual-Mode Medicine Information System",
    description="Symptom-based and medicine-based catalogue retrieval for professional review."
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
DATA = None
VECTORIZER = None
MATRIX = None

@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")

@app.get("/health")
def health():
    return {
        "status": "ok",
        "database_exists": DB.exists(),
        "database_path": str(DB)
    }

@app.get("/stats")
def stats():
    with closing(connect_db()) as con:
        count = con.execute("SELECT COUNT(*) FROM medicines").fetchone()[0]
    return {"medicine_records": count}

@app.post("/analyze")
def analyze_symptoms(req: SymptomRequest):
    flags = emergency_terms(req.symptoms)
    if flags:
        return {
            "status": "URGENT_REVIEW",
            "warning_phrases": flags,
            **patient_context_field(req),
            "message": "A possible emergency warning phrase was detected. Seek urgent clinical assessment. Medicine matching has stopped.",
            "results": []
        }

    prepare_symptom_search()
    vector = VECTORIZER.transform([req.symptoms])
    scores = cosine_similarity(vector, MATRIX).ravel()
    order = scores.argsort()[::-1]
    results = []

    for idx in order:
        score = float(scores[idx])
        if score < req.min_similarity:
            break
        row = DATA[int(idx)]
        results.append({
            "medicine_name": row.get("name", ""),
            "ingredients": row.get("contains", ""),
            "documented_uses": row.get("uses", ""),
            "side_effects": row.get("side_effects", ""),
            "source_link": row.get("link", ""),
            "text_similarity_score": round(score, 4),
            "notice": "Text similarity is not a clinical confidence score and does not establish that this medicine treats the entered symptoms."
        })
        if len(results) >= req.top_k:
            break

    return {
        "status": "INFORMATION_ONLY" if results else "NO_RELEVANT_TEXT_MATCH",
        "mode": "symptom",
        "symptoms_received": req.symptoms,
        **patient_context_field(req),
        "method": "TF-IDF text retrieval against the USES field in MID.xlsx.",
        "results": results,
        "limitations": [
            "MID.xlsx is not a labelled symptom-to-treatment dataset.",
            "Similarity does not prove effectiveness or clinical suitability.",
            "This endpoint does not prescribe or recommend a medicine.",
            "Patient allergies, interactions, diagnoses and clinical history are not comprehensively assessed."
        ]
    }

def patient_context(req: SymptomRequest):
    details = {}
    if req.age is not None:
        details["age"] = req.age
    if req.allergies and req.allergies.strip():
        details["allergies_reported"] = req.allergies.strip()
    if req.current_medicines and req.current_medicines.strip():
        details["current_medicines_reported"] = req.current_medicines.strip()
    if req.conditions.strip():
        details["conditions_reported"] = req.conditions.strip()
    if req.pregnant_or_breastfeeding:
        details["pregnant_or_breastfeeding"] = True
    return details

def patient_context_field(req: SymptomRequest):
    details = patient_context(req)
    if not details:
        return {}
    return {
        "patient_context": details,
        "patient_context_notice": (
            "These details are recorded as context. The catalogue search does not validate "
            "allergy contraindications, medicine interactions, or personal suitability."
        )
    }

@app.get("/medicine-search")
def medicine_search(
    q: str = Query(min_length=2, max_length=150, description="Medicine name"),
    limit: int = Query(default=20, ge=1, le=50)
):
    """Find a medicine by name and return its unique documented uses and benefits."""
    term = f"%{q.strip()}%"
    with closing(connect_db()) as con:
        rows = con.execute(
            """
            SELECT name, uses, benefits
            FROM medicines
            WHERE name LIKE ?
            ORDER BY CASE WHEN name = ? THEN 0 ELSE 1 END, name
            LIMIT ?
            """,
            (term, q.strip(), limit)
        ).fetchall()

    grouped = {}
    for row in rows:
        medicine_name = str(row["name"] or "").strip()
        key = re.sub(r"[^a-z0-9]+", "", medicine_name.casefold())
        if not medicine_name:
            continue
        entry = grouped.setdefault(key, {"medicine_name": medicine_name, "uses": [], "benefits": []})
        for field in ("uses", "benefits"):
            raw_text = str(row[field] or "").replace("\r", "\n")
            parts = re.split(r"[\n;]+|(?<=[.!?])\s+", raw_text)
            existing = {
                re.sub(r"[^a-z0-9]+", "", value.casefold())
                for value in entry[field]
            }
            for part in parts:
                text = " ".join(part.split()).strip(" ,")
                normalized = re.sub(r"[^a-z0-9]+", "", text.casefold())
                if normalized and normalized not in existing:
                    entry[field].append(text)
                    existing.add(normalized)

    results = [
        {
            "medicine_name": entry["medicine_name"],
            "uses": "\n".join(entry["uses"]) or "No documented uses are available for this medicine.",
            "benefits": "\n".join(entry["benefits"]) or "No documented benefits are available for this medicine."
        }
        for entry in grouped.values()
    ]

    return {
        "status": "INFORMATION_ONLY" if results else "NO_MATCH",
        "mode": "medicine",
        "query": q,
        "count": len(results),
        "results": results,
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--import", dest="excel_file", help="Import MID.xlsx into SQLite")
    args = parser.parse_args()
    if args.excel_file:
        import_dataset(args.excel_file)
    else:
        import uvicorn
        uvicorn.run(app, host="127.0.0.1", port=8000, reload=False)
