"""
Limitation Period Calculator Service

Comprehensive limitation periods under the Limitation Act, 1963 and other
Indian statutes. Pure computation — no database needed.
"""

from datetime import date, timedelta
from typing import Optional
import logging

logger = logging.getLogger(__name__)

# ── Limitation Data ──
# Structure: { category: { sub_category: { article/section, period_days, description, notes } } }

LIMITATION_DATA = {
    "civil_suits": {
        "label": "Civil Suits",
        "icon": "⚖️",
        "items": [
            {
                "id": "civ-money-recovery",
                "title": "Money Recovery / Debt",
                "article": "Article 1 & 2, Limitation Act 1963",
                "period_years": 3,
                "period_days": None,
                "description": "Suit for recovery of money due under a contract (simple debt, loan, unpaid invoice)",
                "from_when": "When the debt becomes due / when the right to sue accrues",
                "notes": "Applies to most money suits. Part payment or written acknowledgment extends limitation under Sections 18-19.",
            },
            {
                "id": "civ-specific-performance",
                "title": "Specific Performance of Contract",
                "article": "Article 54, Limitation Act 1963",
                "period_years": 3,
                "period_days": None,
                "description": "Suit for specific performance of a contract",
                "from_when": "Date fixed for performance, or if no date fixed, when plaintiff has notice that performance is refused",
                "notes": "The Specific Relief (Amendment) Act 2018 made specific performance the rule rather than exception.",
            },
            {
                "id": "civ-injunction",
                "title": "Suit for Injunction",
                "article": "Article 58, Limitation Act 1963",
                "period_years": 3,
                "period_days": None,
                "description": "Suit for declaration and injunction (including prohibitory & mandatory injunction)",
                "from_when": "When the right to sue first accrues",
                "notes": "For continuing wrongs, fresh cause of action arises every day.",
            },
            {
                "id": "civ-possession-immovable",
                "title": "Recovery of Possession of Immovable Property",
                "article": "Article 64 & 65, Limitation Act 1963",
                "period_years": 12,
                "period_days": None,
                "description": "Suit for possession of immovable property based on title or dispossession",
                "from_when": "When the possession becomes adverse / when dispossession occurs",
                "notes": "12 years for private property, 30 years for government property (Article 112). Adverse possession claim matures after this period.",
            },
            {
                "id": "civ-possession-govt",
                "title": "Recovery of Possession — Government Property",
                "article": "Article 112, Limitation Act 1963",
                "period_years": 30,
                "period_days": None,
                "description": "Suit by Central/State Government for recovery of possession of immovable property",
                "from_when": "When the possession becomes adverse",
                "notes": "Government has a longer limitation period of 30 years for recovery of possession.",
            },
            {
                "id": "civ-rent-arrears",
                "title": "Arrears of Rent",
                "article": "Article 52, Limitation Act 1963",
                "period_years": 3,
                "period_days": None,
                "description": "Suit for arrears of rent by landlord",
                "from_when": "When the rent becomes due",
                "notes": "Each installment of rent is a separate cause of action.",
            },
            {
                "id": "civ-tort-compensation",
                "title": "Compensation for Tort / Wrong",
                "article": "Article 36, Limitation Act 1963",
                "period_years": 1,
                "period_days": None,
                "description": "Suit for compensation for any malfeasance, misfeasance, or nonfeasance",
                "from_when": "When the wrong/tort occurs",
                "notes": "This is a residuary article for torts not specifically mentioned elsewhere.",
            },
            {
                "id": "civ-defamation",
                "title": "Suit for Defamation",
                "article": "Article 75, Limitation Act 1963",
                "period_years": 1,
                "period_days": None,
                "description": "Civil suit for damages arising from defamation",
                "from_when": "When the defamatory words are spoken/published",
                "notes": "Each fresh publication constitutes a new cause of action.",
            },
            {
                "id": "civ-partnership-dissolution",
                "title": "Partnership — Account Settlement",
                "article": "Article 18, Limitation Act 1963",
                "period_years": 3,
                "period_days": None,
                "description": "Suit for account and share in dissolved partnership",
                "from_when": "Date of dissolution of partnership",
                "notes": "Limitation runs from date of dissolution, not from date of accrual of cause of action.",
            },
            {
                "id": "civ-fraud",
                "title": "Suit Based on Fraud",
                "article": "Section 17, Limitation Act 1963",
                "period_years": 3,
                "period_days": None,
                "description": "Where fraud is the basis of the suit, limitation starts from discovery of fraud",
                "from_when": "When the fraud is discovered or could have been discovered with reasonable diligence",
                "notes": "Section 17 delays the starting point of limitation in cases of fraud or mistake.",
            },
            {
                "id": "civ-malicious-prosecution",
                "title": "Malicious Prosecution",
                "article": "Article 72, Limitation Act 1963",
                "period_years": 1,
                "period_days": None,
                "description": "Suit for compensation for malicious prosecution",
                "from_when": "When the prosecution ends in acquittal / termination",
                "notes": "The plaintiff must prove the prosecution was malicious and without reasonable cause.",
            },
            {
                "id": "civ-decree-execution",
                "title": "Execution of Decree",
                "article": "Article 136, Limitation Act 1963",
                "period_years": 12,
                "period_days": None,
                "description": "Application for execution of a decree or order of any civil court",
                "from_when": "Date of decree, or if appeal filed, from date of final decree of appellate court",
                "notes": "12 years from the date of decree. Part satisfaction or written acknowledgment restarts limitation.",
            },
        ],
    },
    "criminal": {
        "label": "Criminal Matters",
        "icon": "🚔",
        "items": [
            {
                "id": "crm-complaint-magistrate",
                "title": "Complaint to Magistrate (Cognizable — No Limitation)",
                "article": "Section 468, CrPC / Section 512, BNSS",
                "period_years": None,
                "period_days": None,
                "description": "For serious cognizable offences (murder, robbery, etc.), there is NO limitation period",
                "from_when": "No limitation — can be filed anytime",
                "notes": "CrPC Section 468 prescribes limitation only for offences punishable under specific provisions. Most serious offences have no limitation.",
            },
            {
                "id": "crm-summary-6months",
                "title": "Offence Punishable with Fine Only",
                "article": "Section 468(2)(a), CrPC / Section 512, BNSS",
                "period_years": None,
                "period_days": 180,
                "description": "Taking cognizance of offence punishable with fine only",
                "from_when": "Date of commission of offence",
                "notes": "6 months limitation. Court may condone delay under Section 473 CrPC if satisfied that delay was properly explained.",
            },
            {
                "id": "crm-1year",
                "title": "Offence Punishable up to 1 Year Imprisonment",
                "article": "Section 468(2)(b), CrPC / Section 512, BNSS",
                "period_years": 1,
                "period_days": None,
                "description": "Taking cognizance of offence punishable with imprisonment up to 1 year",
                "from_when": "Date of commission of offence",
                "notes": "1 year limitation. Delay may be condoned under Section 473 CrPC.",
            },
            {
                "id": "crm-3years",
                "title": "Offence Punishable 1-3 Years Imprisonment",
                "article": "Section 468(2)(c), CrPC / Section 512, BNSS",
                "period_years": 3,
                "period_days": None,
                "description": "Taking cognizance of offence punishable with imprisonment for 1-3 years",
                "from_when": "Date of commission of offence",
                "notes": "3 years limitation. Delay may be condoned under Section 473 CrPC.",
            },
            {
                "id": "crm-cheque-bounce",
                "title": "Cheque Bounce (Section 138 NI Act)",
                "article": "Section 142(b), Negotiable Instruments Act 1881",
                "period_years": None,
                "period_days": 30,
                "description": "Filing complaint for dishonour of cheque under Section 138 NI Act",
                "from_when": "After expiry of 15 days from the date of receipt of legal notice demanding payment (the notice must be sent within 30 days of receiving info about dishonour from bank)",
                "notes": "Strict timeline: (1) Receive return memo from bank → (2) Send demand notice within 30 days → (3) Wait 15 days for payment → (4) File complaint within 30 days of non-payment. Total window ~75 days from dishonour.",
            },
            {
                "id": "crm-domestic-violence",
                "title": "Domestic Violence Act Complaint",
                "article": "Section 12, Protection of Women from Domestic Violence Act 2005",
                "period_years": None,
                "period_days": None,
                "description": "Application to Magistrate for protection, residence, or monetary relief under DV Act",
                "from_when": "No limitation prescribed — can be filed as long as domestic violence continues or threat exists",
                "notes": "DV Act does not prescribe a limitation period. However, prompt filing strengthens the case.",
            },
        ],
    },
    "appeals": {
        "label": "Appeals & Revisions",
        "icon": "📋",
        "items": [
            {
                "id": "app-civil-first",
                "title": "First Appeal in Civil Suit",
                "article": "Article 116, Limitation Act 1963",
                "period_years": None,
                "period_days": 90,
                "description": "First appeal from a decree or order of a civil court",
                "from_when": "Date of decree or order",
                "notes": "90 days from the date of decree. The time required for obtaining a certified copy is excluded (Section 12).",
            },
            {
                "id": "app-civil-second",
                "title": "Second Appeal (High Court)",
                "article": "Article 116, Limitation Act 1963",
                "period_years": None,
                "period_days": 90,
                "description": "Second appeal to the High Court under Section 100 CPC",
                "from_when": "Date of decree of first appellate court",
                "notes": "90 days. Section 100 CPC allows second appeal only on substantial question of law.",
            },
            {
                "id": "app-slp-supreme-court",
                "title": "SLP to Supreme Court",
                "article": "Article 136, Constitution of India; Order XL Supreme Court Rules",
                "period_years": None,
                "period_days": 90,
                "description": "Special Leave Petition to the Supreme Court of India",
                "from_when": "Date of judgment/order of High Court or tribunal",
                "notes": "90 days from the date of the impugned order. For criminal SLPs, the period is 60 days. SC may condone delay if sufficient cause shown.",
            },
            {
                "id": "app-criminal-appeal",
                "title": "Criminal Appeal (Sessions/HC)",
                "article": "Section 374, CrPC / Section 399, BNSS",
                "period_years": None,
                "period_days": 30,
                "description": "Appeal against conviction by Magistrate to Sessions Court or High Court",
                "from_when": "Date of conviction/sentence",
                "notes": "30 days from the date of sentence. Appeal may be filed against conviction, sentence, or both.",
            },
            {
                "id": "app-revision-hc",
                "title": "Revision Petition (High Court)",
                "article": "Section 115, CPC / Section 397, CrPC",
                "period_years": None,
                "period_days": 90,
                "description": "Revision petition to High Court against order of subordinate court",
                "from_when": "Date of order sought to be revised",
                "notes": "HC exercises revisional jurisdiction to correct jurisdictional errors. Not a substitute for appeal.",
            },
            {
                "id": "app-review",
                "title": "Review Petition",
                "article": "Article 124, Limitation Act 1963; Order 47 CPC",
                "period_years": None,
                "period_days": 30,
                "description": "Application for review of judgment under Order 47 CPC",
                "from_when": "Date of decree or order",
                "notes": "30 days from the date of decree/order. Review is limited to discovery of new evidence, mistake apparent on face of record, or any other sufficient reason.",
            },
            {
                "id": "app-rti-first",
                "title": "RTI First Appeal",
                "article": "Section 19(1), RTI Act 2005",
                "period_years": None,
                "period_days": 30,
                "description": "First appeal to the First Appellate Authority against PIO's decision",
                "from_when": "Date of receipt of decision, or expiry of the prescribed period (30 days) if no response",
                "notes": "30 days from receipt of decision. FAA may condone delay of up to 30 more days (total 60 days).",
            },
            {
                "id": "app-rti-second",
                "title": "RTI Second Appeal (Information Commission)",
                "article": "Section 19(3), RTI Act 2005",
                "period_years": None,
                "period_days": 90,
                "description": "Second appeal to CIC/SIC against FAA's decision",
                "from_when": "Date of receipt of FAA's decision, or expiry of the prescribed period",
                "notes": "90 days from date of receipt of decision. Commission may condone delay if sufficient cause shown.",
            },
        ],
    },
    "consumer": {
        "label": "Consumer Disputes",
        "icon": "🛒",
        "items": [
            {
                "id": "con-complaint",
                "title": "Consumer Complaint",
                "article": "Section 69, Consumer Protection Act 2019",
                "period_years": 2,
                "period_days": None,
                "description": "Filing consumer complaint before District/State/National Commission",
                "from_when": "Date on which cause of action arises (deficiency in service or defect in goods)",
                "notes": "2 years from date of cause of action. Commission may condone delay if sufficient cause shown. Jurisdiction based on value: District (up to ₹1 Cr), State (₹1-10 Cr), National (above ₹10 Cr).",
            },
            {
                "id": "con-appeal-state",
                "title": "Appeal to State Commission",
                "article": "Section 41, Consumer Protection Act 2019",
                "period_years": None,
                "period_days": 30,
                "description": "Appeal against order of District Commission",
                "from_when": "Date of order of District Commission",
                "notes": "30 days from date of order. Must deposit 50% of the amount or ₹25,000, whichever is less (for appellants other than consumers).",
            },
            {
                "id": "con-appeal-national",
                "title": "Appeal to National Commission",
                "article": "Section 51, Consumer Protection Act 2019",
                "period_years": None,
                "period_days": 30,
                "description": "Appeal against order of State Commission",
                "from_when": "Date of order of State Commission",
                "notes": "30 days from date of order. Deposit of 50% of the amount or ₹35,000, whichever is less.",
            },
        ],
    },
    "labour_employment": {
        "label": "Labour & Employment",
        "icon": "👷",
        "items": [
            {
                "id": "lab-industrial-dispute",
                "title": "Industrial Dispute Reference",
                "article": "Section 10, Industrial Disputes Act 1947",
                "period_years": 3,
                "period_days": None,
                "description": "Raising industrial dispute regarding termination, retrenchment, etc.",
                "from_when": "Date of termination/retrenchment or cause of dispute",
                "notes": "While the ID Act doesn't prescribe strict limitation, courts have held 3 years as reasonable. Delay must be explained.",
            },
            {
                "id": "lab-gratuity",
                "title": "Gratuity Claim",
                "article": "Section 7(2), Payment of Gratuity Act 1972",
                "period_years": None,
                "period_days": 30,
                "description": "Application to Controlling Authority for recovery of unpaid gratuity",
                "from_when": "After expiry of 30 days from the date it becomes payable (i.e., after retirement/resignation)",
                "notes": "Gratuity becomes payable within 30 days of it becoming due. Employee may apply to Controlling Authority if not paid.",
            },
            {
                "id": "lab-pf-claim",
                "title": "EPF Claim / Complaint",
                "article": "Section 7A, EPF & MP Act 1952",
                "period_years": 5,
                "period_days": None,
                "description": "Claim for non-deposit of PF by employer to EPFO",
                "from_when": "Date when PF contribution was due",
                "notes": "5 years limitation for recovery proceedings. Employee should check online EPFO passbook regularly.",
            },
            {
                "id": "lab-workmen-comp",
                "title": "Workmen's Compensation Claim",
                "article": "Section 10(1), Employees Compensation Act 1923",
                "period_years": 2,
                "period_days": None,
                "description": "Claim for compensation for injury/death during employment",
                "from_when": "Date of accident or death",
                "notes": "2 years from the date of occurrence. Commissioner may condone delay in exceptional cases.",
            },
        ],
    },
    "property_real_estate": {
        "label": "Property & Real Estate",
        "icon": "🏠",
        "items": [
            {
                "id": "prop-rera-complaint",
                "title": "RERA Complaint",
                "article": "Section 31, Real Estate (Regulation & Development) Act 2016",
                "period_years": 1,
                "period_days": None,
                "description": "Complaint to RERA Authority regarding builder defaults",
                "from_when": "Within the warranty period (5 years from date of possession) or 1 year from date of possession — varies by state",
                "notes": "RERA provisions vary by state. Typically, complaints can be filed during the project period and up to 5 years after possession for structural defects.",
            },
            {
                "id": "prop-partition",
                "title": "Suit for Partition",
                "article": "Article 65, Limitation Act 1963",
                "period_years": 12,
                "period_days": None,
                "description": "Suit for partition of joint family property or co-ownership",
                "from_when": "When the right to partition accrues (typically when exclusion from property occurs)",
                "notes": "Right to partition is a continuing right for co-owners. Limitation starts when one co-owner is excluded.",
            },
            {
                "id": "prop-mortgage-suit",
                "title": "Suit to Enforce Mortgage",
                "article": "Article 61, Limitation Act 1963",
                "period_years": 12,
                "period_days": None,
                "description": "Suit to enforce a mortgage or charge on immovable property",
                "from_when": "When the mortgage money becomes due",
                "notes": "12 years from the date money becomes due. Different articles apply to different types of mortgages.",
            },
            {
                "id": "prop-adverse-possession",
                "title": "Claim of Adverse Possession",
                "article": "Article 65, Limitation Act 1963",
                "period_years": 12,
                "period_days": None,
                "description": "Claim of title by adverse possession — possession must be open, continuous, hostile",
                "from_when": "After 12 years of open, continuous, hostile possession (30 years for government property)",
                "notes": "SC in Ravinder Kaur Grewal (2019) held that adverse possession is a 'shield' not a 'sword' — can be used as defence, not as basis for filing suit.",
            },
        ],
    },
    "tax_financial": {
        "label": "Tax & Financial",
        "icon": "💰",
        "items": [
            {
                "id": "tax-it-appeal",
                "title": "Income Tax Appeal (CIT Appeals)",
                "article": "Section 246A, Income Tax Act 1961",
                "period_years": None,
                "period_days": 30,
                "description": "Appeal to CIT (Appeals) against assessment order",
                "from_when": "Date of receipt of assessment order from Assessing Officer",
                "notes": "30 days from date of service of the order. CIT may condone delay if satisfied that there was sufficient cause.",
            },
            {
                "id": "tax-itat-appeal",
                "title": "Appeal to ITAT",
                "article": "Section 253, Income Tax Act 1961",
                "period_years": None,
                "period_days": 60,
                "description": "Appeal to Income Tax Appellate Tribunal against CIT(A) order",
                "from_when": "Date of communication of CIT(A) order",
                "notes": "60 days from receipt of order. ITAT may admit appeal after limitation if sufficient cause exists.",
            },
            {
                "id": "tax-gst-appeal",
                "title": "GST Appeal (First Appeal)",
                "article": "Section 107, CGST Act 2017",
                "period_years": None,
                "period_days": 90,
                "description": "Appeal to Appellate Authority against adjudication order",
                "from_when": "Date of communication of adjudication order",
                "notes": "3 months from date of communication. Appellate Authority may condone delay of 1 additional month. Must pre-deposit 10% of disputed tax.",
            },
            {
                "id": "tax-refund-it",
                "title": "Income Tax Refund Claim",
                "article": "Section 239, Income Tax Act 1961",
                "period_years": None,
                "period_days": None,
                "description": "Claim for refund of excess income tax paid",
                "from_when": "Within assessment year — ITR must be filed within the due date or within time allowed under Section 139(4)",
                "notes": "Refund is automatically processed upon filing ITR. For belated returns, file within the assessment year.",
            },
            {
                "id": "tax-ibc-corporate",
                "title": "IBC — Corporate Insolvency (CIRP)",
                "article": "Section 7, 9 & 10, Insolvency & Bankruptcy Code 2016",
                "period_years": 3,
                "period_days": None,
                "description": "Filing application for CIRP before NCLT when default exceeds ₹1 Crore",
                "from_when": "Date of default (minimum ₹1 Crore)",
                "notes": "3-year limitation from date of default (as held by SC in B.K. Educational Services). Default amount threshold raised to ₹1 Crore from ₹1 Lakh during COVID.",
            },
        ],
    },
    "matrimonial": {
        "label": "Matrimonial & Family",
        "icon": "👨‍👩‍👧",
        "items": [
            {
                "id": "mat-divorce-hindu",
                "title": "Divorce Petition (Hindu Marriage Act)",
                "article": "Section 13, Hindu Marriage Act 1955",
                "period_years": None,
                "period_days": None,
                "description": "Petition for divorce on grounds of cruelty, adultery, desertion, etc.",
                "from_when": "No limitation for divorce petitions. However, for desertion, it must be continuous for 2 years before filing.",
                "notes": "No specific limitation period prescribed. For mutual consent divorce (Section 13B), must be living separately for 1+ year. Cooling period of 6 months (may be waived by SC ruling).",
            },
            {
                "id": "mat-maintenance-125",
                "title": "Maintenance under Section 125 CrPC / 144 BNSS",
                "article": "Section 125, CrPC / Section 144, BNSS",
                "period_years": None,
                "period_days": None,
                "description": "Application for maintenance by wife, children, or parents",
                "from_when": "No limitation — can be filed anytime while the cause exists",
                "notes": "No limitation period. Maintenance can be claimed from the date of order, not retrospectively (unless specifically ordered). Maximum ₹500 under old law, now no cap.",
            },
            {
                "id": "mat-dowry-498a",
                "title": "Dowry Harassment (Section 498A IPC / Section 85 BNS)",
                "article": "Section 498A, IPC / Section 85, BNS",
                "period_years": 3,
                "period_days": None,
                "description": "Criminal complaint for cruelty by husband/in-laws related to dowry",
                "from_when": "Each act of cruelty is a fresh cause of action (continuing offence)",
                "notes": "As a continuing offence, limitation starts afresh with each act of cruelty. However, delayed complaints may face credibility issues.",
            },
            {
                "id": "mat-guardianship",
                "title": "Child Custody / Guardianship",
                "article": "Section 7, Guardians and Wards Act 1890",
                "period_years": None,
                "period_days": None,
                "description": "Application for appointment of guardian of minor child",
                "from_when": "No limitation — can be filed anytime while child is minor",
                "notes": "No limitation. Court always prioritizes welfare of the child. Mother generally preferred for children under 5.",
            },
        ],
    },
    "motor_accident": {
        "label": "Motor Accident & Insurance",
        "icon": "🚗",
        "items": [
            {
                "id": "mot-mact-claim",
                "title": "MACT Claim (Motor Accident)",
                "article": "Section 166, Motor Vehicles Act 1988",
                "period_years": None,
                "period_days": 180,
                "description": "Claim petition before Motor Accidents Claims Tribunal",
                "from_when": "Date of accident",
                "notes": "6 months from date of accident. However, Tribunal can condone delay if sufficient cause shown. In practice, claims are rarely rejected for delay alone.",
            },
            {
                "id": "mot-insurance-claim",
                "title": "Insurance Claim (General/Health)",
                "article": "Contractual — Policy Terms",
                "period_years": 3,
                "period_days": None,
                "description": "Claim under general/health insurance policy",
                "from_when": "Date of occurrence of insured event",
                "notes": "Most policies require intimation within 24-48 hours and claim within 15-30 days. Legal suit for claim has 3-year limitation. Approach Insurance Ombudsman first.",
            },
        ],
    },
    "writ_constitutional": {
        "label": "Writ & Constitutional",
        "icon": "📜",
        "items": [
            {
                "id": "writ-hc",
                "title": "Writ Petition (High Court — Article 226)",
                "article": "Article 226, Constitution of India",
                "period_years": None,
                "period_days": None,
                "description": "Writ petition before High Court for enforcement of fundamental and legal rights",
                "from_when": "No limitation prescribed by statute — but unreasonable delay may lead to dismissal on grounds of laches",
                "notes": "No strict limitation, but courts apply the doctrine of laches. Generally, writs filed beyond 3-6 months of the impugned action require explanation for delay.",
            },
            {
                "id": "writ-sc",
                "title": "Writ Petition (Supreme Court — Article 32)",
                "article": "Article 32, Constitution of India",
                "period_years": None,
                "period_days": None,
                "description": "Direct approach to Supreme Court for violation of fundamental rights",
                "from_when": "No limitation — but unreasonable delay may be a factor",
                "notes": "Article 32 is itself a fundamental right. SC will not deny relief solely on ground of delay if fundamental rights are violated. PIL has relaxed standing requirements.",
            },
        ],
    },
    "arbitration": {
        "label": "Arbitration & ADR",
        "icon": "🤝",
        "items": [
            {
                "id": "arb-petition-34",
                "title": "Challenge Arbitral Award (Section 34)",
                "article": "Section 34(3), Arbitration & Conciliation Act 1996",
                "period_years": None,
                "period_days": 90,
                "description": "Application to set aside arbitral award",
                "from_when": "Date of receipt of arbitral award",
                "notes": "3 months from receipt of award. Court may extend by 30 more days (total 120 days max). SC in Union of India v. Popular Construction (2001) held that Section 5 of Limitation Act does not apply.",
            },
            {
                "id": "arb-execution-36",
                "title": "Execution of Arbitral Award",
                "article": "Section 36, Arbitration Act 1996; Article 136, Limitation Act",
                "period_years": 12,
                "period_days": None,
                "description": "Execution of arbitral award as if it were a decree",
                "from_when": "Date when award becomes enforceable (after Section 34 limitation expires or Section 34 application is dismissed)",
                "notes": "12 years from the date the right to apply under Section 34 has lapsed. Same as execution of decree.",
            },
            {
                "id": "arb-lok-adalat",
                "title": "Lok Adalat — No Limitation",
                "article": "Section 22, Legal Services Authorities Act 1987",
                "period_years": None,
                "period_days": None,
                "description": "Reference to Lok Adalat for amicable settlement",
                "from_when": "No limitation — matters can be referred at any stage",
                "notes": "Lok Adalat awards are final, binding, and deemed decrees of civil court. No appeal lies against Lok Adalat awards (except Permanent Lok Adalat).",
            },
        ],
    },
}

# Covid extensions announced by Supreme Court
COVID_EXTENSIONS = {
    "suo_motu_order": "In Re: Cognizance for Extension of Limitation, SC Suo Motu (2020)",
    "summary": "The Supreme Court, in its order dated 23.03.2020 (modified on 10.01.2022), extended all limitation periods across courts and tribunals due to COVID-19. The period from 15.03.2020 to 28.02.2022 shall be excluded while computing limitation.",
    "exclude_start": "2020-03-15",
    "exclude_end": "2022-02-28",
}


def compute_limitation(
    cause_of_action_date: str,
    limitation_id: str,
    include_covid_extension: bool = True,
) -> dict:
    """
    Compute the limitation deadline given a cause-of-action date and limitation type.
    Returns computed deadline and explanation.
    """
    # Find the limitation item
    item = None
    for cat in LIMITATION_DATA.values():
        for it in cat["items"]:
            if it["id"] == limitation_id:
                item = it
                break
        if item:
            break

    if not item:
        return {"error": f"Unknown limitation type: {limitation_id}"}

    try:
        start_date = date.fromisoformat(cause_of_action_date)
    except (ValueError, TypeError):
        return {"error": "Invalid date format. Use YYYY-MM-DD."}

    # Calculate base period
    if item["period_years"] is not None:
        deadline = date(
            start_date.year + item["period_years"],
            start_date.month,
            start_date.day,
        )
    elif item["period_days"] is not None:
        deadline = start_date + timedelta(days=item["period_days"])
    else:
        return {
            "limitation": item,
            "start_date": cause_of_action_date,
            "deadline": None,
            "deadline_str": "No statutory limitation period",
            "covid_extension_days": 0,
            "status": "no_limitation",
            "message": f"No specific limitation period prescribed. {item['notes']}",
        }

    # COVID extension
    covid_days = 0
    if include_covid_extension:
        covid_start = date.fromisoformat(COVID_EXTENSIONS["exclude_start"])
        covid_end = date.fromisoformat(COVID_EXTENSIONS["exclude_end"])

        # Only apply if the limitation period overlaps with COVID period
        if start_date <= covid_end and deadline >= covid_start:
            overlap_start = max(start_date, covid_start)
            overlap_end = min(deadline, covid_end)
            if overlap_start <= overlap_end:
                covid_days = (overlap_end - overlap_start).days
                deadline = deadline + timedelta(days=covid_days)

    today = date.today()
    days_remaining = (deadline - today).days

    if days_remaining < 0:
        status = "expired"
        urgency = "Limitation period has EXPIRED"
    elif days_remaining <= 7:
        status = "critical"
        urgency = "CRITICAL — Less than 1 week remaining!"
    elif days_remaining <= 30:
        status = "urgent"
        urgency = "URGENT — Less than 1 month remaining"
    elif days_remaining <= 90:
        status = "warning"
        urgency = "Approaching deadline — Plan action soon"
    else:
        status = "safe"
        urgency = "Within limitation period"

    return {
        "limitation": item,
        "start_date": cause_of_action_date,
        "deadline": deadline.isoformat(),
        "deadline_str": deadline.strftime("%d %B %Y"),
        "days_remaining": days_remaining,
        "covid_extension_days": covid_days,
        "status": status,
        "urgency": urgency,
        "include_covid_extension": include_covid_extension,
    }


def get_all_categories() -> dict:
    """Return all limitation categories and their items (without computing deadlines)."""
    return LIMITATION_DATA
