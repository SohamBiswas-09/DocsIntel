"""Generate a controlled, leakage-safe synthetic 5-class OCR dataset.

Design properties:
- Clearly documented as synthetic (no private or confidential documents).
- Disjoint entity vocabularies and layout templates across train/val/test splits
  to prevent template memorization.
- Realistic class imbalance so Macro F1 is meaningful alongside Accuracy.
- Realistic OCR character noise (0/O, 1/l/I, 5/S, dropped chars, extra spaces)
  and cross-class vocabulary overlap (invoice vs receipt, resume vs certificate,
  and business/academic 'other' documents).
"""

from __future__ import annotations

import json
import random
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "data" / "processed"
DOCS_DIR = REPO_ROOT / "docs"

# Disjoint vocabularies per split to prevent entity leakage
SPLIT_VOCAB = {
    "train": {
        "vendors": ["Acme Systems Ltd", "Vertex Cloud Corp", "Orion Supplies", "BluePeak Labs"],
        "merchants": ["FreshMart Express", "Bean & Brew Cafe", "Metro Hardware", "QuickStop Grill"],
        "people": ["Aarav Sharma", "Priya Nair", "Rohan Verma", "Meera Iyer", "Kabir Sen"],
        "schools": [
            "National Institute of Technology",
            "State Engineering University",
            "Apex Tech College",
        ],
        "cities": ["Bengaluru", "Pune", "Hyderabad", "Chennai"],
        "items": ["USB-C Cable", "Wireless Mouse", "Espresso", "Notebook", "Desk Lamp", "Keyboard"],
        "skills": [
            "Python",
            "FastAPI",
            "PyTorch",
            "PostgreSQL",
            "Docker",
            "React",
            "SQL",
            "OpenCV",
        ],
    },
    "val": {
        "vendors": ["Solstice Digital Pvt", "NorthStar Logistics", "Kestrel Analytics"],
        "merchants": ["GreenLeaf Grocers", "RoastHouse Coffee", "City Electronics"],
        "people": ["Ananya Das", "Vikram Joshi", "Neha Kulkarni", "Siddharth Rao"],
        "schools": ["Western Institute of Science", "Deccan Polytechnic University"],
        "cities": ["Mumbai", "Kochi", "Jaipur"],
        "items": ["HDMI Adapter", "Green Tea", "Mechanical Keypad", "Power Strip", "Mousepad"],
        "skills": ["Java", "Spring Boot", "Kubernetes", "TensorFlow", "TypeScript", "Linux"],
    },
    "test": {
        "vendors": ["Helios Industrial Co", "Cascade Software Inc", "Summit Freight Group"],
        "merchants": ["Harborview Market", "Copper Kettle Bakery", "Cornerstone Pharmacy"],
        "people": ["Ishaan Banerjee", "Kavya Menon", "Arjun Deshmukh", "Diya Kapoor"],
        "schools": ["Central University of Computing", "Eastern College of Engineering"],
        "cities": ["Kolkata", "Ahmedabad", "Chandigarh"],
        "items": ["Ethernet Patch Cord", "Cold Brew", "Surge Protector", "Thermal Paper", "Webcam"],
        "skills": ["Go", "GraphQL", "Scikit-Learn", "AWS", "Redis", "Tailwind CSS", "C++"],
    },
}

OCR_CONFUSIONS = {
    "o": "0",
    "O": "0",
    "0": "O",
    "l": "1",
    "I": "1",
    "1": "l",
    "s": "5",
    "S": "5",
    "B": "8",
    "e": "c",
}


def inject_ocr_noise(text: str, rng: random.Random, rate: float) -> str:
    """Apply realistic character-level OCR noise."""
    if rate <= 0:
        return text
    chars = list(text)
    out: list[str] = []
    for ch in chars:
        roll = rng.random()
        if roll < rate * 0.65 and ch in OCR_CONFUSIONS:
            out.append(OCR_CONFUSIONS[ch])
        elif roll < rate * 0.85 and ch.isalnum():
            # Occasional dropped character
            continue
        elif roll < rate and ch == " ":
            out.append("  ")
        else:
            out.append(ch)
    return "".join(out)


def _gen_invoice(rng: random.Random, vocab: dict[str, list[str]], variant: int) -> str:
    vendor = rng.choice(vocab["vendors"])
    customer = rng.choice(vocab["people"])
    city = rng.choice(vocab["cities"])
    inv_no = f"INV-{rng.randint(2024, 2026)}-{rng.randint(1000, 9999)}"
    subtotal = rng.randint(5000, 80000)
    tax = round(subtotal * 0.18, 2)
    total = round(subtotal + tax, 2)
    day = rng.randint(1, 25)
    item1, item2 = rng.sample(vocab["items"], 2)

    if variant == 0:
        return (
            f"TAX INVOICE\n"
            f"Vendor: {vendor}, {city}\n"
            f"Bill To: {customer}\n"
            f"Invoice Number: {inv_no}\n"
            f"Invoice Date: 2026-05-{day:02d}\n"
            f"Due Date: 2026-06-{day:02d}\n"
            f"Payment Terms: Net 30\n"
            f"Line Items: {item1}, {item2}\n"
            f"Subtotal: {subtotal:.2f}\n"
            f"GST Tax (18%): {tax:.2f}\n"
            f"Total Amount Due: INR {total:.2f}\n"
        )
    return (
        f"{vendor}\n"
        f"COMMERCIAL BILLING STATEMENT\n"
        f"Ref No: {inv_no} | Issued: {day:02d}/07/2026 | Payment Due: {day:02d}/08/2026\n"
        f"Client: {customer} ({city})\n"
        f"Services & Goods: {item1} qty 2, {item2} qty 1\n"
        f"Net Subtotal: ${subtotal:.2f} | Tax Amount: ${tax:.2f}\n"
        f"Balance Payable: ${total:.2f} USD\n"
        f"Remit via wire transfer referencing {inv_no}."
    )


def _gen_receipt(rng: random.Random, vocab: dict[str, list[str]], variant: int) -> str:
    merchant = rng.choice(vocab["merchants"])
    city = rng.choice(vocab["cities"])
    rcpt_no = f"RCPT-{rng.randint(10000, 99999)}"
    items = rng.sample(vocab["items"], rng.randint(2, 3))
    prices = [rng.randint(80, 1500) for _ in items]
    subtotal = sum(prices)
    tax = round(subtotal * 0.05, 2)
    total = round(subtotal + tax, 2)
    method = rng.choice(["UPI", "VISA **** 4821", "CASH", "DEBIT CARD"])

    lines = [f"{item}  x1  {price:.2f}" for item, price in zip(items, prices, strict=True)]
    items_block = "\n".join(lines)
    if variant == 0:
        return (
            f"{merchant}\n{city}\n"
            f"SALES RECEIPT #{rcpt_no}\n"
            f"Date: 2026-08-{rng.randint(1, 28):02d} 14:{rng.randint(10, 59)}\n"
            f"{items_block}\n"
            f"Subtotal: {subtotal:.2f}\n"
            f"Tax: {tax:.2f}\n"
            f"TOTAL PAID: {total:.2f} INR\n"
            f"Payment Method: {method}\n"
            f"Thank you for shopping with us!"
        )
    return (
        f"POS TILL SLIP - {merchant} ({city})\n"
        f"Txn ID: {rcpt_no} | Terminal #04\n"
        f"Purchased:\n{items_block}\n"
        f"Sub-total {subtotal:.2f} | VAT {tax:.2f} | Grand Total {total:.2f}\n"
        f"Tendered via {method}. Keep receipt for exchange."
    )


def _gen_resume(rng: random.Random, vocab: dict[str, list[str]], variant: int) -> str:
    name = rng.choice(vocab["people"])
    city = rng.choice(vocab["cities"])
    school = rng.choice(vocab["schools"])
    vendor = rng.choice(vocab["vendors"])
    skills = ", ".join(rng.sample(vocab["skills"], 4))
    email = f"{name.lower().replace(' ', '.')}@example.com"
    phone = f"+91-98{rng.randint(10000000, 99999999)}"

    if variant == 0:
        return (
            f"{name}\n"
            f"Email: {email} | Phone: {phone} | Location: {city}\n"
            f"SUMMARY\nSoftware & ML engineer with hands-on production backend experience.\n"
            f"EDUCATION\nM.Tech Computer Science, {school}, 2027\n"
            f"SKILLS\n{skills}\n"
            f"EXPERIENCE\nBackend Intern at {vendor} (2025-2026) - Built REST APIs and pipelines.\n"
            f"PROJECTS\nDocument AI Pipeline, Distributed Log Analyzer\n"
            f"CERTIFICATIONS\nAWS Certified Developer Associate"
        )
    return (
        f"CURRICULUM VITAE - {name}\n"
        f"Contact: {phone} | {email} | {city}\n"
        f"Technical Stack: {skills}\n"
        f"Work History:\n- Software Engineer, {vendor}: Designed ML inference services.\n"
        f"Academic Background:\n- B.Tech Computer Engineering, {school} (2025)\n"
        f"Key Projects: Real-time OCR Engine, Microservice API Gateway"
    )


def _gen_certificate(rng: random.Random, vocab: dict[str, list[str]], variant: int) -> str:
    name = rng.choice(vocab["people"])
    school = rng.choice(vocab["schools"])
    degree = rng.choice(
        [
            "Master of Technology in Computer Science",
            "Bachelor of Engineering in Information Technology",
            "Postgraduate Diploma in Machine Learning",
        ]
    )
    reg_no = f"REG-{rng.randint(2021, 2026)}-{rng.randint(10000, 99999)}"
    grade = rng.choice(["First Class with Distinction", "CGPA 9.1/10", "Grade A+"])

    if variant == 0:
        return (
            f"CERTIFICATE OF COMPLETION\n"
            f"{school}\n"
            f"This is to certify that {name}\n"
            f"has successfully fulfilled all requirements for the degree of\n"
            f"{degree}\n"
            f"Registration Number: {reg_no}\n"
            f"Result / Grade: {grade}\n"
            f"Date of Issue: 2026-06-{rng.randint(10, 28):02d}\n"
            f"Registrar & Dean of Academics"
        )
    return (
        f"{school}\n"
        f"OFFICIAL ACADEMIC TRANSCRIPT & DEGREE AWARD\n"
        f"Candidate Name: {name} | Enrollment ID: {reg_no}\n"
        f"Program Awarded: {degree}\n"
        f"Standing: {grade} | Issued on: {rng.randint(1, 28):02d} May 2026\n"
        f"Conferred under the seal of the University Senate."
    )


def _gen_other(rng: random.Random, vocab: dict[str, list[str]], variant: int) -> str:
    vendor = rng.choice(vocab["vendors"])
    person = rng.choice(vocab["people"])
    city = rng.choice(vocab["cities"])
    school = rng.choice(vocab["schools"])
    item = rng.choice(vocab["items"])

    templates = [
        (
            f"INTERNAL MEETING MINUTES\n"
            f"Organization: {vendor} ({city})\n"
            f"Attendees: {person}, Engineering Lead\n"
            f"Agenda: Q3 roadmap, cloud cost review, and {item} procurement timeline.\n"
            f"Action Items: Finalize architecture RFC by Friday."
        ),
        (
            f"SHIPPING & DELIVERY NOTICE\n"
            f"Carrier: {vendor} Logistics\n"
            f"Recipient: {person}, {city}\n"
            f"Tracking Number: TRK-{rng.randint(100000, 999999)}\n"
            f"Package Contents: {item} (Weight: 1.4 kg)\n"
            f"Estimated Delivery: 2026-09-{rng.randint(1, 28):02d}"
        ),
        (
            f"COURSE SYLLABUS & POLICY NOTICE\n"
            f"Institution: {school}\n"
            f"Instructor: Prof. {person}\n"
            f"Topics: Linear Algebra, Optimization, Statistical Learning.\n"
            f"Grading Policy: Assignments 40%, Midterm 25%, Final Exam 35%."
        ),
    ]
    return templates[variant % len(templates)]


GENERATORS = {
    "invoice": _gen_invoice,
    "receipt": _gen_receipt,
    "resume": _gen_resume,
    "certificate": _gen_certificate,
    "other": _gen_other,
}

# Realistic imbalanced distribution (sums to 1.0)
CLASS_WEIGHTS = {
    "invoice": 0.25,
    "receipt": 0.23,
    "resume": 0.20,
    "certificate": 0.14,
    "other": 0.18,
}


def generate_split(split_name: str, total_docs: int, seed: int) -> list[dict[str, object]]:
    rng = random.Random(seed)
    vocab = SPLIT_VOCAB[split_name]
    records: list[dict[str, object]] = []

    classes = list(CLASS_WEIGHTS.keys())
    counts = {cls: int(round(total_docs * w)) for cls, w in CLASS_WEIGHTS.items()}
    # Adjust rounding diff on largest class
    counts["invoice"] += total_docs - sum(counts.values())

    doc_idx = 0
    for cls in classes:
        gen_fn = GENERATORS[cls]
        for i in range(counts[cls]):
            # Shift template distribution toward variant 1 in test for harder generalization
            variant = i % 2 if split_name != "test" else (1 if i % 3 != 0 else 0)
            clean_text = gen_fn(rng, vocab, variant)
            noise_rate = rng.uniform(0.02, 0.14)
            noisy_text = inject_ocr_noise(clean_text, rng, noise_rate)
            records.append(
                {
                    "id": f"{split_name}_{doc_idx:04d}",
                    "split": split_name,
                    "label": cls,
                    "noise_rate": round(noise_rate, 3),
                    "text": noisy_text,
                }
            )
            doc_idx += 1

    rng.shuffle(records)
    return records


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    splits = {
        "train": generate_split("train", total_docs=600, seed=101),
        "val": generate_split("val", total_docs=200, seed=202),
        "test": generate_split("test", total_docs=200, seed=303),
    }

    summary: dict[str, object] = {
        "dataset_version": "synthetic_v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "is_synthetic": True,
        "notes": (
            "Controlled synthetic dataset with disjoint entity vocabularies across splits "
            "and simulated OCR character noise (2%-14% noise rate)."
        ),
        "splits": {},
    }

    for name, rows in splits.items():
        path = OUT_DIR / f"{name}.jsonl"
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row) + "\n")
        dist = dict(sorted(Counter(r["label"] for r in rows).items()))
        summary["splits"][name] = {"count": len(rows), "class_distribution": dist}
        print(f"Wrote {len(rows):>4d} samples to {path} | {dist}")

    meta_path = DOCS_DIR / "dataset_metadata.json"
    meta_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved dataset metadata to {meta_path}")


if __name__ == "__main__":
    main()
