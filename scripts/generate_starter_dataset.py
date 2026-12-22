"""Day 1 synthetic fixture generator for rental, employment, and insurance PDFs.

Creates strictly synthetic (zero private data) documents split by document into dev and test
before any tuning. Writes data/manifest.jsonl with unique IDs, hashes, licenses, and metadata.
Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pymupdf

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "data" / "fixtures"
MANIFEST_PATH = REPO_ROOT / "data" / "manifest.jsonl"
DATASET_DIR = REPO_ROOT / "evaluation" / "datasets"


def _make_pdf(path: Path, title: str, lines: list[str]) -> str:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    y = 56
    page.insert_text((48, 32), f"SYNTHETIC FIXTURE — {title}", fontsize=8.5, color=(0.45, 0.45, 0.45))
    for line in lines:
        if y > 785:
            page = doc.new_page(width=595, height=842)
            y = 56
        words = line.split()
        buf = ""
        for w in words:
            cand = f"{buf} {w}".strip()
            if len(cand) > 84:
                page.insert_text((48, y), buf, fontsize=10)
                y += 14.5
                buf = w
            else:
                buf = cand
        if buf:
            page.insert_text((48, y), buf, fontsize=10)
            y += 16.5
    raw = doc.tobytes()
    doc.close()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    DATASET_DIR.mkdir(parents=True, exist_ok=True)

    docs = [
        {
            "doc_id": "dev_rental_01",
            "filename": "dev_rental_bengaluru.pdf",
            "category": "rental",
            "jurisdiction": "Karnataka",
            "split": "dev",
            "lines": [
                "RESIDENTIAL LEAVE AND LICENSE AGREEMENT (SYNTHETIC)",
                "1. Monthly Rent: INR 30,000 payable by the 5th of each month. Annual increase of 10%.",
                "2. Security Deposit: INR 1,80,000 (6 months rent), refundable within 30 days after handover.",
                "3. Lock-in Period: Strict 6-month lock-in. Early exit forfeits remaining lock-in rent.",
                "4. Termination Notice: 60 days written notice required after lock-in.",
            ],
        },
        {
            "doc_id": "dev_emp_01",
            "filename": "dev_employment_saas.pdf",
            "category": "employment",
            "jurisdiction": "India",
            "split": "dev",
            "lines": [
                "EMPLOYMENT OFFER LETTER (SYNTHETIC)",
                "1. Compensation: Annual CTC INR 16,00,000 including INR 2,00,000 variable pay.",
                "2. Notice Period: 90 days written notice. Buyout calculated on gross salary.",
                "3. Non-Compete: Employee shall not join any competing business for 12 months post-termination.",
                "4. Training Bond: Resigning within 18 months requires repaying INR 1,50,000.",
            ],
        },
        {
            "doc_id": "dev_ins_01",
            "filename": "dev_insurance_health.pdf",
            "category": "insurance",
            "jurisdiction": "India",
            "split": "dev",
            "lines": [
                "HEALTH INSURANCE POLICY SCHEDULE (SYNTHETIC)",
                "1. Sum Insured: INR 10,00,000 per policy year.",
                "2. Room Rent Sub-Limit: Capped at 1% of Sum Insured per day with proportionate deduction.",
                "3. Waiting Period: Pre-existing disease (PED) waiting period is 36 months.",
                "4. Co-Payment: 20% mandatory co-pay for insured members aged above 60.",
            ],
        },
        {
            "doc_id": "test_rental_01",
            "filename": "test_rental_mumbai.pdf",
            "category": "rental",
            "jurisdiction": "Maharashtra",
            "split": "test",
            "lines": [
                "LEAVE AND LICENSE AGREEMENT — MUMBAI (SYNTHETIC HELD-OUT)",
                "1. Monthly Rent: INR 45,000 with 8% annual escalation.",
                "2. Security Deposit: INR 1,35,000 refundable within 21 days of key handover.",
                "3. Lock-in Period: 9 months lock-in. Early exit requires paying remaining months rent.",
                "4. Notice Period: 30 days prior written notice post lock-in.",
            ],
        },
        {
            "doc_id": "test_emp_01",
            "filename": "test_employment_fintech.pdf",
            "category": "employment",
            "jurisdiction": "India",
            "split": "test",
            "lines": [
                "OFFER OF EMPLOYMENT — FINTECH LABS (SYNTHETIC HELD-OUT)",
                "1. Notice Period: 90 days. Waiver rests at sole discretion of the Company.",
                "2. Non-Compete: 24 months post-employment restriction across competing fintechs.",
                "3. IP Ownership: Personal open-source projects outside working hours remain Employee property.",
            ],
        },
        {
            "doc_id": "test_ins_01",
            "filename": "test_insurance_senior.pdf",
            "category": "insurance",
            "jurisdiction": "India",
            "split": "test",
            "lines": [
                "SENIOR CARE HEALTH POLICY (SYNTHETIC HELD-OUT)",
                "1. Sum Insured: INR 5,00,000.",
                "2. Room Rent Cap: INR 5,000 per day with proportionate deduction on surgery fees.",
                "3. Waiting Period: 36 months for pre-existing diseases; 24 months for specific illnesses.",
                "4. Co-Payment: Mandatory 15% co-pay on every admissible claim.",
            ],
        },
    ]

    manifest_rows = []
    for d in docs:
        sha = _make_pdf(FIXTURES_DIR / d["filename"], d["doc_id"], d["lines"])
        manifest_rows.append(
            {
                "doc_id": d["doc_id"],
                "filename": d["filename"],
                "category": d["category"],
                "jurisdiction": d["jurisdiction"],
                "split": d["split"],
                "license": "CC0-1.0 (synthetic fixture)",
                "source": "scripts/generate_starter_dataset.py",
                "sha256": sha,
                "contains_private_data": False,
            }
        )

    MANIFEST_PATH.write_text("\n".join(json.dumps(r) for r in manifest_rows) + "\n", encoding="utf-8")

    dev_questions = [
        {"id": "dev_q1", "doc_id": "dev_rental_01", "question": "What is the security deposit and refund timeline?", "answerable": True},
        {"id": "dev_q2", "doc_id": "dev_rental_01", "question": "Does the agreement allow pets?", "answerable": False},
        {"id": "dev_q3", "doc_id": "dev_emp_01", "question": "What is the notice period and buyout rule?", "answerable": True},
        {"id": "dev_q4", "doc_id": "dev_ins_01", "question": "What is the room rent cap?", "answerable": True},
    ]
    test_questions = [
        {"id": "test_q1", "doc_id": "test_rental_01", "question": "How long is the lock-in period?", "answerable": True},
        {"id": "test_q2", "doc_id": "test_rental_01", "question": "Is commercial use permitted?", "answerable": False},
        {"id": "test_q3", "doc_id": "test_emp_01", "question": "Who owns personal open-source projects?", "answerable": True},
        {"id": "test_q4", "doc_id": "test_ins_01", "question": "What co-payment percentage applies?", "answerable": True},
    ]
    (DATASET_DIR / "dev_questions.jsonl").write_text("\n".join(json.dumps(q) for q in dev_questions) + "\n", encoding="utf-8")
    (DATASET_DIR / "test_questions.jsonl").write_text("\n".join(json.dumps(q) for q in test_questions) + "\n", encoding="utf-8")
    print(f"Generated {len(manifest_rows)} starter fixtures, dev={len(dev_questions)}, test={len(test_questions)}.")


if __name__ == "__main__":
    main()
