"""Phase 3 — Hard Multi-Page Synthetic Benchmark Generator (30 PDFs, 8 pages each).

Generates realistic Indian legal documents (10 rental, 10 employment, 10 insurance) split
strictly by document (15 dev / 15 held-out test, zero overlap) with:
- Heavy legal filler / distractor clauses (~24 clauses across 8 pages per PDF)
- Near-duplicate keyword traps (parking/utility/security deposits; address/eviction/termination notices)
- Cross-page exceptions/provisos
- Tricky paraphrase questions + hard unanswerable questions sharing real keywords
- Favorable non-risk clauses to test Risk F1 precision honestly

Strictly synthetic — ZERO private or copyrighted data.
Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

import pymupdf

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_PDF_DIR = REPO_ROOT / "data" / "hard_benchmark"
OUT_EVAL_DIR = REPO_ROOT / "evaluation" / "hard"


def _write_multipage_pdf(path: Path, header: str, pages: list[list[str]]) -> str:
    doc = pymupdf.open()
    for p_idx, lines in enumerate(pages, start=1):
        page = doc.new_page(width=595, height=842)
        page.insert_text((48, 30), f"SYNTHETIC HARD BENCHMARK — {header}  |  Page {p_idx}/{len(pages)}", fontsize=8, color=(0.45, 0.45, 0.45))
        y = 58
        for ln in lines:
            words = ln.split()
            buf = ""
            for w in words:
                cand = f"{buf} {w}".strip()
                if len(cand) > 84:
                    page.insert_text((48, y), buf, fontsize=9.8)
                    y += 14.5
                    buf = w
                else:
                    buf = cand
            if buf:
                page.insert_text((48, y), buf, fontsize=9.8)
                y += 18.0
            if y > 790:
                break
    raw = doc.tobytes()
    doc.close()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def _build_rental(idx: int, rng: random.Random, split: str) -> tuple[dict, list[dict], dict]:
    cities = [("Bengaluru", "Karnataka"), ("Mumbai", "Maharashtra"), ("Pune", "Maharashtra"), ("Hyderabad", "Telangana"), ("Noida", "Uttar Pradesh")]
    city, state = cities[idx % len(cities)]
    doc_id = f"hard_{split}_rental_{idx:02d}"
    filename = f"{doc_id}_{city.lower()}.pdf"

    rent = rng.choice([22000, 28000, 35000, 42000, 55000])
    high_dep = (idx % 2 == 0)
    dep_months = rng.choice([6, 8]) if high_dep else rng.choice([2, 3])
    deposit = rent * dep_months
    refund_days = rng.choice([30, 45, 60]) if high_dep else rng.choice([15, 21])
    steep_esc = (idx % 3 != 1)
    esc_pct = rng.choice([10, 12, 15]) if steep_esc else rng.choice([5, 7])
    has_lockin = (idx % 2 == 0 or idx % 3 == 0)
    lockin_mo = rng.choice([6, 9, 11])
    notice_days = rng.choice([30, 60])
    transfer_km = rng.choice([100, 150, 200])

    # Near-duplicate traps: parking deposit & utility deposit distract from real security deposit!
    parking_dep = rng.choice([2000, 3000, 5000])
    utility_dep = rng.choice([4000, 5000, 7500])

    p1 = [
        f"RESIDENTIAL LEAVE AND LICENSE AGREEMENT — {city.upper()} ({doc_id})",
        "1. Parties and Definitions: This agreement is executed between the Licensor (Owner) and Licensee (Tenant) for residential occupation only.",
        "2. Description of Premises: Flat No. 402, Tower B, Lakeview Residency, excluding common terrace rights and clubhouse locker spaces.",
        "3. Term of Occupation: The license commences on the effective handover date and continues for eleven (11) calendar months.",
    ]
    p2 = [
        f"4. Parking Allocation Deposit: A separate sticker deposit of INR {parking_dep:,} applies for basement car parking access card issuance.",
        "5. Society Bylaws: Licensee shall comply with all resident welfare association rules, quiet hours after 10:00 PM, and waste segregation norms.",
        "6. Maintenance Charges: Monthly society maintenance is billed directly by the association and covers lift upkeep, security, and corridor lighting.",
        f"7. Utility Meter Deposit: An electricity and piped-gas meter caution amount of INR {utility_dep:,} is held against final unpaid meter bills.",
    ]
    p3 = [
        f"8. Monthly Rent Schedule: Monthly license fee is INR {rent:,} payable via bank transfer on or before the 5th day of each calendar month.",
        f"9. Annual Rent Revision: Upon renewal, the license fee shall undergo an annual increase of {esc_pct}% per annum over the preceding year fee." if steep_esc else f"9. Renewal Fee: Any voluntary renewal shall not exceed a modest {esc_pct}% adjustment subject to mutual written consent.",
        "10. Minor Repairs: Routine bulb replacements, tap washers, and minor plumbing under INR 1,500 shall be borne by the Licensee.",
        "11. Structural Repairs: External waterproofing, load-bearing cracks, and electrical main-panel faults remain the Licensor's responsibility.",
    ]
    p4 = [
        f"12. Security Deposit: Licensee shall pay a Security Deposit of INR {deposit:,} ({dep_months} months rent), refundable within {refund_days} days after peaceful key handover.",
        "13. Address Notice Procedure: Formal communication notices regarding address updates or bank account changes must be sent by email.",
        "14. Fixtures Inventory: Annexure A records ceiling fans, geysers, modular kitchen cabinets, and wardrobe keys handed over in working condition.",
        (
            f"15. Lock-in Period: Both parties agree to a strict {lockin_mo}-month lock-in period. Early exit during this window forfeits remaining months rent unless exempted on the next page."
            if has_lockin
            else "15. Early Exit Flexibility: There is no mandatory minimum stay commitment; either party may vacate cleanly with standard written notice."
        ),
    ]
    p5 = [
        (
            f"Provided that in case of a verified job transfer more than {transfer_km} km outside {city}, the Licensee may terminate early by paying 1 month rent instead of remaining months."
            if has_lockin
            else "16. Move-Out Inspection: Joint walkthrough shall be scheduled 48 hours prior to key handover to log meter readings."
        ),
        f"17. Termination Notice: Post any applicable stay period, {notice_days} days prior written notice is required from either party.",
        "18. Subletting Restriction: Licensee shall not assign, sublet, or use the flat as a commercial guest house or registered company office.",
        "19. Guest Policy: Short-term family visitors are permitted without additional fee provided society security entry registers are updated.",
    ]
    p6 = [
        "20. Force Majeure: Neither party is liable for delays caused by floods, earthquakes, government lockdowns, or municipal utility shutdowns.",
        "21. Indemnity: Licensee indemnifies Licensor solely for willful property damage caused by Licensee's negligence during occupation.",
        "22. Stamp Duty and Registration: Registration charges and e-stamp duties shall be shared equally unless otherwise recorded in writing.",
        "23. Peaceful Enjoyment: Licensor shall provide at least 24 hours advance message prior to scheduling any non-emergency property inspection.",
    ]
    p7 = [
        "24. Dispute Resolution: Disputes shall first undergo good-faith negotiation for 15 days before approaching the competent civil court.",
        f"25. Governing Law: This agreement shall be construed strictly under the laws of India and the jurisdiction of courts in {city}, {state}.",
        "26. Severability: If any individual clause is ruled unenforceable, remaining provisions shall continue in full force and effect.",
        "27. Entire Agreement: This document supersedes prior emails, WhatsApp messages, and broker summaries regarding the premises.",
    ]
    p8 = [
        "28. Annexure A — Asset Checklist: 4 Ceiling Fans, 2 Geysers, 3 LED Tube Lights, 2 Wardrobe Key Sets, 1 Main Door Latch Set.",
        "29. Annexure B — Utility Contacts: Society Office Extension 101; Electricity Board Helpline 1912; Water Tanker Desk Extension 104.",
        "30. Execution Block: Signed digitally by Licensor and Licensee in the presence of two witnesses.",
    ]
    pages = [p1, p2, p3, p4, p5, p6, p7, p8]

    expected_rules: list[str] = []
    if has_lockin:
        expected_rules.append("rent_lock_in")
    if high_dep:
        expected_rules.append("rent_security_deposit")
    if steep_esc:
        expected_rules.append("rent_escalation")

    questions = [
        {
            "id": f"{doc_id}_q1",
            "doc_id": doc_id,
            "split": split,
            "category": "rental",
            "kind": "paraphrase_trap",
            "question": "How much refundable upfront sum must the tenant pay before moving in and when is it returned?",
            "answerable": True,
            "must_contain_any": [f"{deposit:,}", f"{refund_days} days", "12. Security Deposit"],
        },
        {
            "id": f"{doc_id}_q2",
            "doc_id": doc_id,
            "split": split,
            "category": "rental",
            "kind": "hard_unanswerable",
            "question": "What is the pet deposit refund timeline and allowed breed list?",
            "answerable": False,
            "must_contain_any": [],
        },
    ]
    if has_lockin:
        questions[0] = {
            "id": f"{doc_id}_q1",
            "doc_id": doc_id,
            "split": split,
            "category": "rental",
            "kind": "cross_page_exception",
            "question": f"Under what job relocation distance outside {city} can the tenant exit early during lock-in?",
            "answerable": True,
            "must_contain_any": [f"{transfer_km} km", "verified job transfer"],
        }

    meta = {"doc_id": doc_id, "filename": filename, "category": "rental", "jurisdiction": state, "split": split, "pages": len(pages)}
    risk = {"doc_id": doc_id, "split": split, "category": "rental", "expected_rules": expected_rules}
    return meta, questions, risk, pages


def _build_employment(idx: int, rng: random.Random, split: str) -> tuple[dict, list[dict], dict]:
    doc_id = f"hard_{split}_emp_{idx:02d}"
    filename = f"{doc_id}_offer.pdf"

    ctc = rng.choice([1200000, 1600000, 2200000, 2800000])
    var_pay = rng.choice([150000, 200000, 300000])
    long_notice = (idx % 2 == 0)
    notice_days = 90 if long_notice else 30
    has_noncompete = (idx % 3 != 1)
    nc_months = rng.choice([12, 24])
    has_bond = (idx % 2 == 1)
    bond_amt = rng.choice([100000, 150000, 200000])
    probation_days = rng.choice([90, 180])

    # Distractors: probation notice vs exit notice, bonus vs variable pay, IT laptop policy vs IP!
    p1 = [
        f"OFFER OF EMPLOYMENT — TECHCORP INDIA ({doc_id})",
        "1. Appointment Overview: We are pleased to offer you the position of Software Engineer reporting to the Engineering Manager.",
        "2. Work Location: Hybrid work policy from our Bengaluru office with minimum two in-office collaboration days weekly.",
        "3. Joining Date: Your employment commences on the mutually confirmed onboarding date subject to background verification.",
    ]
    p2 = [
        f"4. Probation Assessment: Initial probation lasts {probation_days} days with mid-point feedback; either party may provide 15 days notice during probation.",
        "5. Working Hours: Core engineering hours are 10:00 AM to 6:30 PM IST, Monday through Friday, with flexible sprint coverage.",
        "6. Annual Leave Entitlement: Employees receive 18 earned leaves, 10 casual/sick leaves, and 11 public holidays per calendar year.",
        "7. Public Holiday Carryover: Unused earned leaves up to 15 days carry forward into the next calendar year.",
    ]
    p3 = [
        f"8. Total Compensation: Annual CTC is INR {ctc:,}, comprising fixed base pay, statutory PF, gratuity, and INR {var_pay:,} performance variable pay.",
        "9. Provident Fund Contribution: Employer contributes statutory 12% toward EPF in accordance with applicable Indian labor norms.",
        "10. Relocation Assistance: Reimbursable relocation allowance up to INR 40,000 applies upon submission of verified GST invoices.",
        "11. Expense Reimbursement: Business travel, broadband allowance, and conference passes follow the internal Finance Policy.",
    ]
    p4 = [
        "12. Hardware Asset Policy: Company-issued laptop, monitor, and security key remain corporate property and must be returned at offboarding.",
        "13. Code of Conduct: Respectful workplace guidelines, anti-harassment compliance (POSH), and ethical engineering standards apply to all staff.",
        "14. Confidentiality: Employee shall not disclose proprietary source code, customer lists, pricing decks, or security credentials.",
        "15. Information Security: Multi-factor authentication and endpoint disk encryption are mandatory for accessing production environments.",
    ]
    p5 = [
        (
            f"16. Exit Notice Period: Post-probation resignation requires {notice_days} days written notice. Buyout is calculated on gross salary and waiver rests at sole discretion of the Company."
            if long_notice
            else f"16. Exit Notice Period: Post-probation resignation requires {notice_days} days written notice with mutual early release option."
        ),
        (
            f"17. Post-Employment Non-Compete: Employee shall not join any competing business for {nc_months} months post-termination within India."
            if has_noncompete
            else "17. Career Mobility: After separation, Employee is free to pursue roles across the technology industry subject solely to confidentiality."
        ),
        (
            f"18. Training Bond: Resigning within 18 months of joining requires repaying INR {bond_amt:,} toward specialized onboarding training costs."
            if has_bond
            else "18. Learning Budget: Annual certification budget of INR 35,000 is provided with no repayment obligation."
        ),
        "19. Personal Open-Source Projects: Independent non-competing hobby projects created outside working hours on personal devices remain Employee property.",
    ]
    p6 = [
        "20. Health Insurance Benefit: Corporate GMC covers employee, spouse, and two dependent children up to INR 5,00,000 family floater.",
        "21. Wellness Stipend: Quarterly wellness credit of INR 3,000 is redeemable for fitness, ergonomic furniture, or mental health sessions.",
        "22. Conflict of Interest: Any paid external advisory or directorship requires prior written disclosure to HR Compliance.",
        "23. Data Privacy: Personal records submitted during onboarding are processed exclusively for payroll, tax, and statutory reporting.",
    ]
    p7 = [
        "24. Dispute Escalation: Employment disputes first go through HR grievance mediation prior to formal arbitration in India.",
        "25. Governing Law: This letter is governed by the laws of India with courts at Bengaluru holding non-exclusive jurisdiction.",
        "26. Severability: Unenforceable terms shall be modified strictly to the minimum extent permitted without voiding the remaining offer.",
        "27. Amendments: Changes to fixed base compensation require a signed addendum from both HR and the Employee.",
    ]
    p8 = [
        "28. Annexure A — Onboarding Checklist: PAN Card, Aadhaar, Last 3 Payslips, Relieving Letter, Educational Transcripts.",
        "29. Annexure B — Payroll Calendar: Salaries are credited on the last working day of every calendar month.",
        "30. Acceptance Signature: Signed electronically by Authorized Signatory and Candidate.",
    ]
    pages = [p1, p2, p3, p4, p5, p6, p7, p8]

    expected_rules: list[str] = []
    if long_notice:
        expected_rules.append("emp_notice_buyout")
    if has_noncompete:
        expected_rules.append("emp_non_compete")
    if has_bond:
        expected_rules.append("emp_training_bond")

    questions = [
        {
            "id": f"{doc_id}_q1",
            "doc_id": doc_id,
            "split": split,
            "category": "employment",
            "kind": "paraphrase_trap",
            "question": "How many days must a confirmed employee give before resigning after probation?",
            "answerable": True,
            "must_contain_any": [f"{notice_days} days", "16. Exit Notice Period"],
        },
        {
            "id": f"{doc_id}_q2",
            "doc_id": doc_id,
            "split": split,
            "category": "employment",
            "kind": "hard_unanswerable",
            "question": "What is the ESOP vesting cliff and stock option exercise window?",
            "answerable": False,
            "must_contain_any": [],
        },
    ]

    meta = {"doc_id": doc_id, "filename": filename, "category": "employment", "jurisdiction": "India", "split": split, "pages": len(pages)}
    risk = {"doc_id": doc_id, "split": split, "category": "employment", "expected_rules": expected_rules}
    return meta, questions, risk, pages


def _build_insurance(idx: int, rng: random.Random, split: str) -> tuple[dict, list[dict], dict]:
    doc_id = f"hard_{split}_ins_{idx:02d}"
    filename = f"{doc_id}_policy.pdf"

    si = rng.choice([500000, 1000000, 1500000])
    has_room_cap = (idx % 2 == 0)
    cap_pct = rng.choice([1, 2])
    has_ped = (idx % 3 != 1)
    ped_mo = rng.choice([24, 36, 48])
    has_copay = (idx % 2 == 1)
    copay_pct = rng.choice([10, 15, 20])
    ambulance_amt = rng.choice([2000, 3000, 5000])
    ayush_amt = rng.choice([25000, 50000])

    # Distractors: ambulance sub-limit, AYUSH cover, restoration benefit vs room rent cap & PED waiting!
    p1 = [
        f"HEALTH INSURANCE POLICY SCHEDULE ({doc_id})",
        "1. Policy Overview: This indemnity health plan reimburses medically necessary inpatient hospitalization across India.",
        f"2. Base Sum Insured: INR {si:,} per policy year on an individual or family floater basis as specified on the schedule.",
        "3. Free-Look Period: Policyholder may cancel within 30 days of receipt for a proportionate refund if no claim has occurred.",
    ]
    p2 = [
        "4. Pre-Hospitalization Cover: Diagnostic tests and consultations incurred within 30 days prior to admission are reimbursable.",
        "5. Post-Hospitalization Cover: Follow-up medicines and physiotherapy incurred within 60 days after discharge are eligible.",
        "6. Daycare Procedures: Listed minimally invasive procedures requiring under 24 hours stay are covered without overnight admission.",
        f"7. Road Ambulance Benefit: Emergency ambulance charges up to INR {ambulance_amt:,} per hospitalization are payable.",
    ]
    p3 = [
        f"8. AYUSH Coverage: Inpatient treatment under Ayurveda, Yoga, Unani, Siddha, or Homoeopathy is capped at INR {ayush_amt:,} per year.",
        "9. Organ Donor Expenses: Surgical harvesting costs incurred for a matched donor are covered up to the available base sum insured.",
        "10. Restoration Benefit: 100% of base sum insured restores once per policy year for unrelated illnesses after exhaustion.",
        "11. Annual Health Check-Up: Preventive medical check-up voucher up to INR 2,500 becomes available at each claim-free renewal.",
    ]
    p4 = [
        "12. Initial Waiting Period: Claims arising from non-accidental illnesses during the first 30 days of policy inception are deferred.",
        (
            f"13. Room Rent Sub-Limit: Room rent is capped at {cap_pct}% of Sum Insured per day with proportionate deduction on surgery and doctor fees."
            if has_room_cap
            else "13. Room Category Freedom: Any standard single private room or higher category is eligible with no proportionate deductions."
        ),
        (
            f"14. Pre-Existing Disease Waiting Period: Pre-existing disease (PED) waiting period is {ped_mo} months of continuous renewal."
            if has_ped
            else "14. Day-One Chronic Rider: Declared hypertension and diabetes are covered via endorsement from renewal day one."
        ),
        (
            f"15. Co-Payment Clause: Mandatory {copay_pct}% co-pay applies on every admissible claim paid by the insured."
            if has_copay
            else "15. Zero Deductible Plan: No percentage claim sharing applies at network hospitals across Metro and Tier-2 cities."
        ),
    ]
    p5 = [
        "16. Cashless Network Hospitals: Show the e-health card at any empanelled TPA desk at least 48 hours before planned surgery.",
        "17. Reimbursement Claims: Submit discharge summary, itemized bills, pharmacy receipts, and diagnostic reports within 30 days of discharge.",
        "18. Grace Period: A 30-day renewal grace period preserves accrued continuity benefits if premium is paid before expiry.",
        "19. Portability Right: Policyholder may port accumulated waiting-period credits to another IRDAI-regulated insurer prior to renewal.",
    ]
    p6 = [
        "20. Cosmetic Exclusion Note: Non-reconstructive aesthetic surgeries, dental braces, and wellness spas fall outside standard indemnity.",
        "21. Adventure Sports: Injuries sustained during uncertified mountaineering or professional racing are not covered.",
        "22. Maternity Clarification: Please refer to optional Maternity Rider schedules if separately purchased.",
        "23. Domiciliary Care: Home hospitalization is covered only when hospital beds are certified unavailable or patient cannot be moved.",
    ]
    p7 = [
        "24. Grievance Redressal: Escalate unresolved claim disputes to the Grievance Officer and subsequently the Insurance Ombudsman.",
        "25. Fraud & Misrepresentation: Non-disclosure of material facts may result in claim rejection or policy cancellation per regulations.",
        "26. Jurisdiction: Disputes under this policy are governed by Indian law and applicable IRDAI regulations.",
        "27. Renewal Guarantee: Policy is lifelong renewable subject to timely premium payment and standard terms.",
    ]
    p8 = [
        "28. Annexure A — Document Checklist: Claim Form, Discharge Summary, Original Invoices, Investigation Reports, Cancelled Cheque.",
        "29. Annexure B — Toll-Free Support: Cashless Pre-Auth Desk 1800-111-2222; Ombudsman Reference Portal.",
        "30. Authorized Signature: Digitally countersigned by Underwriting Head.",
    ]
    pages = [p1, p2, p3, p4, p5, p6, p7, p8]

    expected_rules: list[str] = []
    if has_room_cap:
        expected_rules.append("ins_room_rent_capping")
    if has_ped:
        expected_rules.append("ins_waiting_period")
    if has_copay:
        expected_rules.append("ins_copay")

    questions = [
        {
            "id": f"{doc_id}_q1",
            "doc_id": doc_id,
            "split": split,
            "category": "insurance",
            "kind": "paraphrase_trap",
            "question": "Is there a daily hospital room limit or proportionate deduction on surgery bills?",
            "answerable": True,
            "must_contain_any": ["13. Room Rent Sub-Limit", "13. Room Category Freedom", "proportionate"],
        },
        {
            "id": f"{doc_id}_q2",
            "doc_id": doc_id,
            "split": split,
            "category": "insurance",
            "kind": "hard_unanswerable",
            "question": "What is the international air ambulance evacuation coverage limit outside India?",
            "answerable": False,
            "must_contain_any": [],
        },
    ]

    meta = {"doc_id": doc_id, "filename": filename, "category": "insurance", "jurisdiction": "India", "split": split, "pages": len(pages)}
    risk = {"doc_id": doc_id, "split": split, "category": "insurance", "expected_rules": expected_rules}
    return meta, questions, risk, pages


def main() -> None:
    OUT_PDF_DIR.mkdir(parents=True, exist_ok=True)
    OUT_EVAL_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261227)

    manifests: list[dict] = []
    questions: list[dict] = []
    risk_labels: list[dict] = []

    for split in ("dev", "test"):
        for idx in range(1, 6):
            for builder in (_build_rental, _build_employment, _build_insurance):
                meta, qs, risk, pages = builder(idx, rng, split)
                sha = _write_multipage_pdf(OUT_PDF_DIR / meta["filename"], meta["doc_id"], pages)
                meta["sha256"] = sha
                meta["license"] = "CC0-1.0 (synthetic hard benchmark)"
                meta["contains_private_data"] = False
                manifests.append(meta)
                questions.extend(qs)
                risk_labels.append(risk)

    (OUT_EVAL_DIR / "manifest.jsonl").write_text("\n".join(json.dumps(m) for m in manifests) + "\n", encoding="utf-8")
    (OUT_EVAL_DIR / "questions.jsonl").write_text("\n".join(json.dumps(q) for q in questions) + "\n", encoding="utf-8")
    (OUT_EVAL_DIR / "risk_labels.jsonl").write_text("\n".join(json.dumps(r) for r in risk_labels) + "\n", encoding="utf-8")
    print(f"Generated {len(manifests)} PDFs (8 pages each), {len(questions)} questions, {len(risk_labels)} risk label docs.")


if __name__ == "__main__":
    main()
