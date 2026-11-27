"""Run the synthetic evaluation set and print metrics as JSON. Usage: python -m scripts.evaluate [--out file.json]"""
import argparse
import json

from app import db, deps
from app.config import get_settings
from app.services.evaluation import load_questions, run_evaluation

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--no-persist", action="store_true")
    ap.add_argument("--lexical-only", action="store_true", help="ablation: disable the vector leg")
    a = ap.parse_args()
    st = get_settings()
    s = next(db.get_session())
    try:
        res = run_evaluation(s, st, deps.embedder(), None if a.lexical_only else deps.vector_store(), load_questions(st.sample_data_dir),
                             persist=not a.no_persist)
    finally:
        s.close()
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2, default=str)
    print(json.dumps(res["metrics"], indent=2))
