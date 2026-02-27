"""
Court Fee Calculator Service

State-wise court fee computation under the Court Fees Act, 1870 (Central)
and respective state amendments. Covers civil suits, appeals, and applications.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── Court Fee Schedules ──
# Note: Court fees vary significantly by state. This covers the most commonly
# used fee structures. Actual fees should be verified with the respective court.

# Ad-valorem rates (percentage of suit valuation)
# Most states follow similar brackets with minor variations
STATE_COURT_FEES = {
    "delhi": {
        "label": "Delhi",
        "ad_valorem_rate": 0.075,  # 7.5% (standard)
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 500,
            "review_petition": 500,
            "execution_application": 250,
            "appeal_memo": None,  # ad-valorem
            "vakalatnama": 10,
            "certified_copy": 20,
        },
        "brackets": [
            {"upto": 500, "fee": 37},
            {"upto": 1000, "fee": 75},
            {"upto": 2000, "fee": 100},
            {"upto": 5000, "rate": 0.075},
            {"upto": 10000, "rate": 0.075},
            {"upto": 50000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.035},
            {"upto": 1000000, "rate": 0.03},
            {"upto": 5000000, "rate": 0.025},
            {"upto": 10000000, "rate": 0.02},
            {"upto": float('inf'), "rate": 0.015},
        ],
        "notes": "Delhi follows the Court Fees Act with amendments. For suits above ₹5 Cr, fee is ~1.5%. eStamp available.",
    },
    "maharashtra": {
        "label": "Maharashtra",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 500,
            "review_petition": 500,
            "execution_application": 500,
            "appeal_memo": None,
            "vakalatnama": 10,
            "certified_copy": 30,
        },
        "brackets": [
            {"upto": 500, "fee": 37},
            {"upto": 1000, "fee": 75},
            {"upto": 5000, "rate": 0.075},
            {"upto": 25000, "rate": 0.06},
            {"upto": 100000, "rate": 0.05},
            {"upto": 500000, "rate": 0.04},
            {"upto": 1000000, "rate": 0.035},
            {"upto": 5000000, "rate": 0.03},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "Maharashtra Court Fees Act applies. Bombay HC has separate schedule for original side matters. e-Filing surcharge may apply.",
    },
    "karnataka": {
        "label": "Karnataka",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 250,
            "review_petition": 500,
            "execution_application": 250,
            "appeal_memo": None,
            "vakalatnama": 10,
            "certified_copy": 15,
        },
        "brackets": [
            {"upto": 500, "fee": 37},
            {"upto": 1000, "fee": 75},
            {"upto": 5000, "rate": 0.075},
            {"upto": 50000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.035},
            {"upto": 1000000, "rate": 0.03},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "Karnataka Court Fees and Suits Valuation Act, 1958 applies. Green cess may be added. e-Stamp available.",
    },
    "uttar_pradesh": {
        "label": "Uttar Pradesh",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 30,
        "fixed_fees": {
            "interlocutory_application": 30,
            "caveat": 200,
            "review_petition": 300,
            "execution_application": 200,
            "appeal_memo": None,
            "vakalatnama": 5,
            "certified_copy": 10,
        },
        "brackets": [
            {"upto": 500, "fee": 25},
            {"upto": 1000, "fee": 50},
            {"upto": 5000, "rate": 0.075},
            {"upto": 25000, "rate": 0.06},
            {"upto": 100000, "rate": 0.05},
            {"upto": 500000, "rate": 0.04},
            {"upto": 1000000, "rate": 0.035},
            {"upto": float('inf'), "rate": 0.025},
        ],
        "notes": "UP Court Fees Act, 1870 (as amended) applies. Physical court fee stamps still commonly used.",
    },
    "tamil_nadu": {
        "label": "Tamil Nadu",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 500,
            "review_petition": 500,
            "execution_application": 300,
            "appeal_memo": None,
            "vakalatnama": 10,
            "certified_copy": 15,
        },
        "brackets": [
            {"upto": 500, "fee": 37},
            {"upto": 1000, "fee": 75},
            {"upto": 5000, "rate": 0.075},
            {"upto": 50000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.03},
            {"upto": 1000000, "rate": 0.025},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "Tamil Nadu Court Fees and Suits Valuation Act, 1955. Madras HC original side has separate fee structure.",
    },
    "rajasthan": {
        "label": "Rajasthan",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 30,
        "fixed_fees": {
            "interlocutory_application": 30,
            "caveat": 200,
            "review_petition": 300,
            "execution_application": 200,
            "appeal_memo": None,
            "vakalatnama": 5,
            "certified_copy": 10,
        },
        "brackets": [
            {"upto": 500, "fee": 25},
            {"upto": 1000, "fee": 50},
            {"upto": 5000, "rate": 0.075},
            {"upto": 25000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.035},
            {"upto": 1000000, "rate": 0.03},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "Rajasthan Court Fees Act applies. Physical stamps used; e-Stamp being introduced.",
    },
    "gujarat": {
        "label": "Gujarat",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 300,
            "review_petition": 500,
            "execution_application": 250,
            "appeal_memo": None,
            "vakalatnama": 10,
            "certified_copy": 20,
        },
        "brackets": [
            {"upto": 500, "fee": 37},
            {"upto": 1000, "fee": 75},
            {"upto": 5000, "rate": 0.075},
            {"upto": 50000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.03},
            {"upto": 1000000, "rate": 0.025},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "Gujarat follows Bombay Court Fees Act (as amended). e-Court fee available.",
    },
    "west_bengal": {
        "label": "West Bengal",
        "ad_valorem_rate": 0.10,
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 500,
            "review_petition": 500,
            "execution_application": 300,
            "appeal_memo": None,
            "vakalatnama": 10,
            "certified_copy": 20,
        },
        "brackets": [
            {"upto": 500, "fee": 50},
            {"upto": 1000, "fee": 100},
            {"upto": 5000, "rate": 0.10},
            {"upto": 50000, "rate": 0.075},
            {"upto": 100000, "rate": 0.05},
            {"upto": 500000, "rate": 0.04},
            {"upto": 1000000, "rate": 0.035},
            {"upto": float('inf'), "rate": 0.025},
        ],
        "notes": "West Bengal Court Fees Act applies. Calcutta HC original side has separate schedule.",
    },
    "madhya_pradesh": {
        "label": "Madhya Pradesh",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 30,
        "fixed_fees": {
            "interlocutory_application": 30,
            "caveat": 200,
            "review_petition": 300,
            "execution_application": 200,
            "appeal_memo": None,
            "vakalatnama": 5,
            "certified_copy": 10,
        },
        "brackets": [
            {"upto": 500, "fee": 25},
            {"upto": 1000, "fee": 50},
            {"upto": 5000, "rate": 0.075},
            {"upto": 25000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.035},
            {"upto": 1000000, "rate": 0.03},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "MP Court Fees Act applies.",
    },
    "telangana": {
        "label": "Telangana",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 500,
            "review_petition": 500,
            "execution_application": 300,
            "appeal_memo": None,
            "vakalatnama": 10,
            "certified_copy": 15,
        },
        "brackets": [
            {"upto": 500, "fee": 37},
            {"upto": 1000, "fee": 75},
            {"upto": 5000, "rate": 0.075},
            {"upto": 50000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.03},
            {"upto": 1000000, "rate": 0.025},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "Telangana follows the AP Court Fees Act. e-Court fee stamps available.",
    },
    "andhra_pradesh": {
        "label": "Andhra Pradesh",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 500,
            "review_petition": 500,
            "execution_application": 300,
            "appeal_memo": None,
            "vakalatnama": 10,
            "certified_copy": 15,
        },
        "brackets": [
            {"upto": 500, "fee": 37},
            {"upto": 1000, "fee": 75},
            {"upto": 5000, "rate": 0.075},
            {"upto": 50000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.03},
            {"upto": 1000000, "rate": 0.025},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "AP Court Fees Act applies.",
    },
    "kerala": {
        "label": "Kerala",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 50,
        "fixed_fees": {
            "interlocutory_application": 50,
            "caveat": 300,
            "review_petition": 500,
            "execution_application": 250,
            "appeal_memo": None,
            "vakalatnama": 10,
            "certified_copy": 15,
        },
        "brackets": [
            {"upto": 500, "fee": 37},
            {"upto": 1000, "fee": 75},
            {"upto": 5000, "rate": 0.075},
            {"upto": 50000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.035},
            {"upto": 1000000, "rate": 0.03},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "Kerala Court Fees and Suits Valuation Act, 1959. e-Court fee available at authorized centers.",
    },
    "punjab_haryana": {
        "label": "Punjab & Haryana",
        "ad_valorem_rate": 0.075,
        "max_court_fee": None,
        "min_court_fee": 30,
        "fixed_fees": {
            "interlocutory_application": 30,
            "caveat": 200,
            "review_petition": 300,
            "execution_application": 200,
            "appeal_memo": None,
            "vakalatnama": 5,
            "certified_copy": 10,
        },
        "brackets": [
            {"upto": 500, "fee": 25},
            {"upto": 1000, "fee": 50},
            {"upto": 5000, "rate": 0.075},
            {"upto": 25000, "rate": 0.05},
            {"upto": 100000, "rate": 0.04},
            {"upto": 500000, "rate": 0.035},
            {"upto": 1000000, "rate": 0.03},
            {"upto": float('inf'), "rate": 0.02},
        ],
        "notes": "Punjab Courts Act and Haryana amendments apply. Both states share HC.",
    },
}

# Tribunal / Statutory Body fees
TRIBUNAL_FEES = {
    "nclt": {
        "label": "NCLT (National Company Law Tribunal)",
        "suits": [
            {"type": "Company Petition", "fee": 5000},
            {"type": "CIRP Application (IBC)", "fee": 25000},
            {"type": "Interlocutory Application", "fee": 2000},
            {"type": "Appeal to NCLAT", "fee": 10000},
        ],
    },
    "ncdrc": {
        "label": "Consumer Forums (NCDRC)",
        "suits": [
            {"type": "District Commission (up to ₹1 Cr)", "fee_range": "₹100 - ₹5,000"},
            {"type": "State Commission (₹1-10 Cr)", "fee_range": "₹2,000 - ₹10,000"},
            {"type": "National Commission (above ₹10 Cr)", "fee_range": "₹5,000 - ₹25,000"},
        ],
    },
    "itat": {
        "label": "ITAT (Income Tax Appellate Tribunal)",
        "suits": [
            {"type": "Appeal (assessed income up to ₹1L)", "fee": 500},
            {"type": "Appeal (₹1L - ₹2L)", "fee": 1500},
            {"type": "Appeal (above ₹2L)", "fee": 10000},
            {"type": "Cross-objection", "fee": 500},
        ],
    },
    "rera": {
        "label": "RERA Authority",
        "suits": [
            {"type": "Complaint filing", "fee": 1000},
            {"type": "Appeal to RERA Tribunal", "fee": "Varies by state"},
        ],
    },
    "drt": {
        "label": "DRT (Debt Recovery Tribunal)",
        "suits": [
            {"type": "Original Application", "fee_range": "₹12,000 - ₹1,50,000 based on claim"},
            {"type": "Appeal to DRAT", "fee": 15000},
        ],
    },
}

# Special court fee types (flat fee, not ad-valorem)
SPECIAL_FLAT_FEES = [
    {
        "id": "writ-petition",
        "type": "Writ Petition (HC)",
        "fee": "₹500 - ₹2,000 (varies by HC)",
        "notes": "Different High Courts have different fee structures. Some like Delhi charge ₹1,300, others charge ₹500.",
    },
    {
        "id": "pil-hc",
        "type": "PIL (High Court)",
        "fee": "₹50 - ₹500",
        "notes": "Very low or nominal fee to encourage public interest litigation.",
    },
    {
        "id": "bail-application",
        "type": "Bail Application",
        "fee": "₹25 - ₹100",
        "notes": "Nominal court fee for bail applications.",
    },
    {
        "id": "fir-zero",
        "type": "FIR / Police Complaint",
        "fee": "Free (No fee)",
        "notes": "Filing FIR is free. Police cannot refuse to file a Zero FIR.",
    },
    {
        "id": "rti-application",
        "type": "RTI Application",
        "fee": "₹10 (Central Govt); varies for State Govt",
        "notes": "₹10 for Central Government bodies. State fees range from ₹10-50. BPL applicants are exempt.",
    },
    {
        "id": "lokpal-complaint",
        "type": "Lokpal / Lokayukta Complaint",
        "fee": "Free",
        "notes": "No fee for filing complaints with Lokpal or state Lokayuktas.",
    },
    {
        "id": "mact-petition",
        "type": "MACT Claim Petition",
        "fee": "Free (No court fee)",
        "notes": "No court fee for motor accident claims under Section 166 of the Motor Vehicles Act.",
    },
    {
        "id": "labour-court",
        "type": "Labour Court / Industrial Tribunal",
        "fee": "Nominal or Free",
        "notes": "Most labour courts charge nominal or no fee for workmen's complaints.",
    },
    {
        "id": "family-court",
        "type": "Family Court Application",
        "fee": "₹50 - ₹500",
        "notes": "Family courts charge nominal fees. Maintenance applications are usually ₹25-100.",
    },
    {
        "id": "lok-adalat",
        "type": "Lok Adalat",
        "fee": "Free",
        "notes": "No court fee for matters referred to Lok Adalat. If a matter already in court is settled via Lok Adalat, court fee is refundable.",
    },
]


def compute_court_fee(
    state: str,
    suit_type: str,
    suit_valuation: float,
    is_appeal: bool = False,
) -> dict:
    """
    Compute court fee for a given state, suit type, and valuation.
    """
    state_data = STATE_COURT_FEES.get(state)
    if not state_data:
        return {
            "error": f"State '{state}' not found. Available states: {', '.join(STATE_COURT_FEES.keys())}"
        }

    # Check for fixed fee types first
    if suit_type in state_data.get("fixed_fees", {}):
        fee = state_data["fixed_fees"][suit_type]
        if fee is not None:
            return {
                "state": state_data["label"],
                "suit_type": suit_type,
                "suit_valuation": suit_valuation,
                "court_fee": fee,
                "fee_type": "fixed",
                "notes": state_data.get("notes", ""),
            }

    # Ad-valorem computation using brackets
    brackets = state_data.get("brackets", [])
    total_fee = 0
    remaining = suit_valuation
    prev_upto = 0

    for bracket in brackets:
        bracket_amount = min(remaining, bracket["upto"] - prev_upto)
        if bracket_amount <= 0:
            break

        if "fee" in bracket:
            if suit_valuation <= bracket["upto"]:
                total_fee = bracket["fee"]
                break
        elif "rate" in bracket:
            total_fee += bracket_amount * bracket["rate"]

        remaining -= bracket_amount
        prev_upto = bracket["upto"]

    # For appeals, typically half the court fee
    appeal_multiplier = 1.0
    if is_appeal:
        total_fee = total_fee * 0.5
        appeal_multiplier = 0.5

    total_fee = max(total_fee, state_data.get("min_court_fee", 0))
    total_fee = round(total_fee)

    return {
        "state": state_data["label"],
        "suit_type": suit_type if suit_type != "ad_valorem" else "Civil Suit (Ad-valorem)",
        "suit_valuation": suit_valuation,
        "court_fee": total_fee,
        "fee_type": "ad_valorem",
        "is_appeal": is_appeal,
        "appeal_multiplier": appeal_multiplier,
        "notes": state_data.get("notes", ""),
        "disclaimer": "This is an approximate calculation. Actual court fees may vary. Please verify with the court registry.",
    }


def get_all_states() -> dict:
    """Return all states with labels."""
    return {k: {"label": v["label"]} for k, v in STATE_COURT_FEES.items()}


def get_tribunal_fees() -> dict:
    """Return tribunal/statutory body fee schedules."""
    return TRIBUNAL_FEES


def get_special_fees() -> list:
    """Return special/flat fee items."""
    return SPECIAL_FLAT_FEES
