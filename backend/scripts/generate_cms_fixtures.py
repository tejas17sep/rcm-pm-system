import argparse
import json
import random
from pathlib import Path


def build_bundle(idx: int, rng: random.Random) -> dict:
    patient_source_id = f"-2014000001{idx:04d}"
    patient_id = f"synth-patient-{idx:04d}"
    entries = [
        {
            "resource": {
                "resourceType": "Patient",
                "id": patient_id,
                "identifier": [{"system": "https://bluebutton.cms.gov/resources/identifier/bene-id", "value": patient_source_id}],
                "name": [{"family": f"TestBene{idx}", "given": ["Synthetic"]}],
                "birthDate": "1958-04-12",
            }
        }
    ]

    for part in ("a", "b", "c", "d"):
        entries.append(
            {
                "resource": {
                    "resourceType": "Coverage",
                    "id": f"part-{part}-{patient_source_id}",
                    "status": "active",
                    "type": {"coding": [{"code": "SUBSIDIZ"}]},
                    "period": {"start": "2020-01-01"},
                    "beneficiary": {"reference": f"Patient/{patient_id}"},
                }
            }
        )

    claim_count = rng.randint(4, 10)
    for c in range(claim_count):
        claim_source_id = f"pde-{idx:04d}-{c:02d}"
        total_cost = round(rng.uniform(15.0, 240.0), 2)
        plan_paid = round(total_cost * rng.choice([0.0, 0.5, 0.8, 1.0]), 2)
        # Inject ~30% cost_sum_mismatch records for audit UI testing
        if rng.random() < 0.3:
            patient_paid = round(max(0.0, total_cost - plan_paid + rng.choice([-10.0, 10.0, 20.0])), 2)
        else:
            patient_paid = round(total_cost - plan_paid, 2)

        entries.append(
            {
                "resource": {
                    "resourceType": "ExplanationOfBenefit",
                    "id": claim_source_id,
                    "patient": {"reference": f"Patient/{patient_id}"},
                    "billablePeriod": {"start": f"2025-0{(c % 9) + 1}-15"},
                    "total": [{"category": {"coding": [{"code": "submitted"}]}, "amount": {"value": total_cost}}],
                    "payment": {"amount": {"value": plan_paid}},
                    "benefitBalance": [{"financial": [{"usedMoney": {"value": patient_paid}}]}],
                    "item": [
                        {
                            "productOrService": {"coding": [{"system": "http://hl7.org/fhir/sid/ndc", "code": f"000{rng.randint(100,999)}-{rng.randint(10,99)}-{rng.randint(10,99)}"}]},
                            "quantity": {"value": rng.choice([30, 60, 90])},
                        }
                    ],
                }
            }
        )

    return {"resourceType": "Bundle", "type": "collection", "entry": entries}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--patients", type=int, default=15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=Path, default=Path("data/synthetic_cms"))
    args = parser.parse_args()

    rng = random.Random(args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for i in range(1, args.patients + 1):
        bundle = build_bundle(i, rng)
        (args.out_dir / f"bundle_{i:04d}.json").write_text(json.dumps(bundle, indent=2), encoding="utf-8")

    print(f"Wrote {args.patients} bundles to {args.out_dir}")


if __name__ == "__main__":
    main()
