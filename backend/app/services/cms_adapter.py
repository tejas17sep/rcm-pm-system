from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any


def _parse_date(value: str | None):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).date()


def _parse_datetime(value: str | None):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def parse_patient(resource: dict[str, Any]) -> dict[str, Any]:
    flags: list[str] = []
    birth_date = _parse_date(resource.get("birthDate"))
    deceased_dt = _parse_datetime(resource.get("deceasedDateTime"))

    if birth_date and deceased_dt and deceased_dt.date() < birth_date:
        flags.append("chronology_anomaly")

    names = resource.get("name") or []
    primary_name = names[0] if names else {}
    given = " ".join(primary_name.get("given") or [])
    family = primary_name.get("family") or ""
    full_name = f"{given} {family}".strip() or None

    mbi = None
    for ident in resource.get("identifier") or []:
        if ident.get("value"):
            mbi = ident["value"]
            break

    addresses = resource.get("address") or []
    addr = addresses[0] if addresses else {}

    return {
        "source_system": "cms_bb",
        "source_record_id": str(resource.get("id")),
        "mbi": mbi,
        "full_name": full_name,
        "gender": resource.get("gender"),
        "birth_date": birth_date,
        "deceased_date": deceased_dt,
        "state_code": addr.get("state"),
        "postal_code": addr.get("postalCode"),
        "is_synthetic": True,
        "data_quality_flags": flags,
    }


def _extract_part_d_costs(resource: dict) -> tuple[float | None, float | None, float | None]:
    targets = {
        "tot_rx_cst_amt": "total",
        "cvrd_d_plan_pd_amt": "plan",
        "ptnt_pay_amt": "patient",
    }
    totals = {'total': 0.0, 'plan': 0.0, 'patient': 0.0}
    seen = False
    for item in resource.get('item') or []:
        for adj in item.get('adjudication') or []:
            amount = (adj.get('amount') or {}).get('value')
            if amount is None:
                continue
            codings = ((adj.get('category') or {}).get('coding')) or []
            for c in codings:
                for field in ('code', 'system'):
                    val = c.get(field) or ''
                    for suffix, bucket in targets.items():
                        if val == suffix or val.endswith('/' + suffix):
                            totals[bucket] += float(amount)
                            seen = True
    if not seen:
        return None, None, None
    return round(totals['total'], 2), round(totals['plan'], 2), round(totals['patient'], 2)


def parse_eob_claim(resource: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    flags: list[str] = []
    total_cost = None
    plan_paid = None
    patient_paid = None

    for total in resource.get("total") or []:
        category_text = ((total.get("category") or {}).get("text") or "").lower()
        amount = _parse_decimal((total.get("amount") or {}).get("value"))
        if "submitted" in category_text or "total" in category_text:
            total_cost = amount
        elif "benefit" in category_text or "plan" in category_text:
            plan_paid = amount
        elif "patient" in category_text or "responsibility" in category_text:
            patient_paid = amount

    if (
        total_cost is not None
        and plan_paid is not None
        and patient_paid is not None
        and (plan_paid + patient_paid) != total_cost
    ):
        flags.append("cost_sum_mismatch")

    items: list[dict[str, Any]] = []
    for item in resource.get("item") or []:
        coding_list = ((item.get("productOrService") or {}).get("coding")) or []
        ndc_code = coding_list[0].get("code") if coding_list else None
        med_name = (item.get("productOrService") or {}).get("text")
        qty = _parse_decimal((item.get("quantity") or {}).get("value"))
        days_supply = (item.get("quantity") or {}).get("unit")
        items.append(
            {
                "ndc_code": ndc_code,
                "rxnorm_code": None,
                "medication_name": med_name,
                "quantity": qty,
                "days_supply": int(days_supply) if str(days_supply).isdigit() else None,
            }
        )

    billable = resource.get("billablePeriod") or {}
    claim = {
        "source_system": "cms_bb",
        "source_record_id": str(resource.get("id")),
        "claim_type": ((resource.get("type") or {}).get("text")) or "EOB",
        "service_date": _parse_date(billable.get("start")),
        "pharmacy_type": None,
        "total_cost": total_cost,
        "plan_paid": plan_paid,
        "patient_paid": patient_paid,
        "data_quality_flags": flags,
    }
    total_cost, plan_paid, patient_paid = _extract_part_d_costs(resource)
    claim["total_cost"] = total_cost
    claim["plan_paid"] = plan_paid
    claim["patient_paid"] = patient_paid
    flags = list(claim.get('data_quality_flags') or [])
    if total_cost is not None and plan_paid is not None and patient_paid is not None:
        if round(float(plan_paid) + float(patient_paid), 2) != round(float(total_cost), 2):
            if 'cost_sum_mismatch' not in flags:
                flags.append('cost_sum_mismatch')
    claim['data_quality_flags'] = flags
    return claim, items


def parse_coverage(resource: dict, patient_id: str) -> dict:
    identifiers = resource.get("identifier") or []
    beneficiary_id = identifiers[0].get("value") if identifiers else resource.get("id")
    period = resource.get("period") or {}

    type_codings = ((resource.get("type") or {}).get("coding")) or []
    part_type = type_codings[0].get("code") if type_codings else None

    contract = ((resource.get("contract") or [{}])[0]).get("reference")

    return {
        "patient_id": patient_id,
        "source_system": "cms_bb",
        "source_record_id": str(resource.get("id") or beneficiary_id),
        "part_type": part_type,
        "status": resource.get("status"),
        "start_date": period.get("start"),
        "contract_id": contract,
        "terminated": resource.get("status") == "cancelled",
    }
