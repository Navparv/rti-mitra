"""
Bare Acts Library Service

Comprehensive Indian legislation library with section-level search,
cross-references, and AI-powered plain-language explanations.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── Bare Acts Data ──
# Each act contains metadata + key sections with text & notes

BARE_ACTS = {
    "bns": {
        "id": "bns",
        "title": "Bharatiya Nyaya Sanhita, 2023 (BNS)",
        "short_title": "BNS 2023",
        "replaces": "Indian Penal Code, 1860 (IPC)",
        "act_no": "Act No. 45 of 2023",
        "effective_date": "2024-07-01",
        "category": "criminal",
        "icon": "⚖️",
        "description": "The Bharatiya Nyaya Sanhita replaces the Indian Penal Code (IPC) and is the principal criminal law of India. It defines offences and prescribes punishments.",
        "total_sections": 358,
        "chapters": [
            {"number": "I", "title": "Preliminary", "sections": "1-4"},
            {"number": "II", "title": "General Explanations", "sections": "5-26"},
            {"number": "III", "title": "Punishments", "sections": "27-43"},
            {"number": "IV", "title": "General Exceptions", "sections": "44-62"},
            {"number": "V", "title": "Abetment, Criminal Conspiracy & Attempt", "sections": "63-67"},
            {"number": "VI", "title": "Offences Against the State", "sections": "147-158"},
            {"number": "VII", "title": "Offences Against Public Tranquility", "sections": "189-203"},
            {"number": "VIII", "title": "Offences Affecting Human Body", "sections": "100-146"},
            {"number": "IX", "title": "Offences Against Property", "sections": "303-334"},
            {"number": "X", "title": "Offences Relating to Documents", "sections": "335-348"},
            {"number": "XI", "title": "Criminal Intimidation & Defamation", "sections": "349-358"},
        ],
        "key_sections": [
            {"section": "103", "title": "Murder", "old_section": "IPC 302", "punishment": "Death or Life Imprisonment + Fine", "description": "Whoever commits murder shall be punished with death or imprisonment for life, and shall also be liable to fine.", "keywords": ["murder", "homicide", "killing", "death"]},
            {"section": "105", "title": "Culpable Homicide not amounting to Murder", "old_section": "IPC 304", "punishment": "Life Imprisonment / 10 years + Fine", "description": "Culpable homicide not amounting to murder.", "keywords": ["culpable homicide", "manslaughter"]},
            {"section": "115", "title": "Voluntarily Causing Hurt", "old_section": "IPC 323", "punishment": "1 year / Fine ₹10,000 / Both", "description": "Whoever voluntarily causes hurt shall be punished.", "keywords": ["hurt", "assault", "beating", "injury"]},
            {"section": "117", "title": "Voluntarily Causing Grievous Hurt", "old_section": "IPC 325", "punishment": "7 years + Fine", "description": "Whoever voluntarily causes grievous hurt.", "keywords": ["grievous hurt", "serious injury", "fracture", "disfigurement"]},
            {"section": "63", "title": "Abetment of a Thing", "old_section": "IPC 107", "punishment": "Same as principal offence", "description": "A person abets the doing of a thing — by instigation, conspiracy, or intentional aiding.", "keywords": ["abetment", "instigation", "conspiracy", "aiding"]},
            {"section": "303", "title": "Theft", "old_section": "IPC 378-379", "punishment": "3 years / Fine / Both", "description": "Whoever intending to take dishonestly any movable property out of possession of any person.", "keywords": ["theft", "stealing", "stolen property"]},
            {"section": "308", "title": "Extortion", "old_section": "IPC 383-384", "punishment": "3 years / Fine / Both", "description": "Whoever intentionally puts any person in fear of injury to that person or any other.", "keywords": ["extortion", "blackmail", "threat", "coercion"]},
            {"section": "309", "title": "Robbery", "old_section": "IPC 390", "punishment": "10 years + Fine", "description": "When theft becomes robbery — use of force or fear of instant death/hurt.", "keywords": ["robbery", "armed robbery", "dacoity"]},
            {"section": "316", "title": "Criminal Breach of Trust", "old_section": "IPC 405-406", "punishment": "3 years / Fine / Both", "description": "Whoever being entrusted with property dishonestly misappropriates or converts to his own use.", "keywords": ["breach of trust", "misappropriation", "embezzlement"]},
            {"section": "318", "title": "Cheating", "old_section": "IPC 415, 420", "punishment": "3 years / Fine / Both (up to 7 years for cheating causing delivery of property)", "description": "Whoever by deceiving any person, fraudulently or dishonestly induces the person.", "keywords": ["cheating", "fraud", "deceive", "420"]},
            {"section": "351", "title": "Criminal Intimidation", "old_section": "IPC 503", "punishment": "2 years / Fine / Both", "description": "Whoever threatens another with injury to person, reputation, or property.", "keywords": ["criminal intimidation", "threatening", "threat"]},
            {"section": "356", "title": "Defamation", "old_section": "IPC 499-500", "punishment": "2 years / Fine / Both", "description": "Making or publishing any imputation concerning any person, intending to harm reputation.", "keywords": ["defamation", "libel", "slander", "reputation"]},
            {"section": "85", "title": "Cruelty by Husband/Relatives (Dowry)", "old_section": "IPC 498A", "punishment": "3 years + Fine", "description": "Whoever being husband or relative of husband subjects a woman to cruelty.", "keywords": ["498a", "dowry", "cruelty", "domestic violence", "harassment"]},
            {"section": "64", "title": "Rape", "old_section": "IPC 375-376", "punishment": "10 years to Life Imprisonment", "description": "Sexual assault — a man commits rape when he engages in sexual intercourse without consent.", "keywords": ["rape", "sexual assault", "sexual offence"]},
            {"section": "69", "title": "Sexual Intercourse by Deceit (False Promise of Marriage)", "old_section": "New provision", "punishment": "Up to 10 years + Fine", "description": "Sexual intercourse with woman by employing deceitful means or making false promise of marriage.", "keywords": ["false promise", "marriage promise", "deceit", "sexual intercourse"]},
            {"section": "152", "title": "Acts Endangering Sovereignty (Sedition replacement)", "old_section": "IPC 124A (Sedition)", "punishment": "Life Imprisonment / 7 years + Fine", "description": "Whoever purposely or knowingly excites or attempts to excite secession, armed rebellion, or subversive activities.", "keywords": ["sedition", "treason", "sovereignty", "armed rebellion"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/20098",
    },
    "bnss": {
        "id": "bnss",
        "title": "Bharatiya Nagarik Suraksha Sanhita, 2023 (BNSS)",
        "short_title": "BNSS 2023",
        "replaces": "Code of Criminal Procedure, 1973 (CrPC)",
        "act_no": "Act No. 46 of 2023",
        "effective_date": "2024-07-01",
        "category": "criminal",
        "icon": "📋",
        "description": "The Bharatiya Nagarik Suraksha Sanhita replaces the CrPC and governs the procedure for criminal cases — arrest, bail, investigation, trial, appeals, and execution of sentences.",
        "total_sections": 531,
        "chapters": [
            {"number": "I", "title": "Preliminary", "sections": "1-5"},
            {"number": "II", "title": "Constitution of Criminal Courts", "sections": "6-23"},
            {"number": "III", "title": "Powers of Courts", "sections": "24-35"},
            {"number": "IV", "title": "Aid to Police and Magistrate", "sections": "36-40"},
            {"number": "V", "title": "Arrest of Persons", "sections": "35-48"},
            {"number": "VI", "title": "Bail and Bonds", "sections": "478-505"},
            {"number": "VII", "title": "Investigation", "sections": "173-220"},
            {"number": "VIII", "title": "Trial", "sections": "221-300"},
            {"number": "IX", "title": "Appeals and Revisions", "sections": "396-440"},
        ],
        "key_sections": [
            {"section": "35", "title": "Arrest without Warrant (Cognizable offence)", "old_section": "CrPC 41", "description": "When police may arrest without warrant in cognizable cases.", "keywords": ["arrest", "cognizable", "without warrant"]},
            {"section": "480", "title": "Bail in Non-Bailable Offences", "old_section": "CrPC 437", "description": "When bail may be granted in non-bailable offences.", "keywords": ["bail", "non-bailable", "release"]},
            {"section": "482", "title": "Anticipatory Bail", "old_section": "CrPC 438", "description": "Direction for grant of bail in apprehension of arrest.", "keywords": ["anticipatory bail", "pre-arrest bail"]},
            {"section": "173", "title": "FIR — Information in Cognizable Cases", "old_section": "CrPC 154", "description": "Every information relating to commission of cognizable offence shall be recorded in writing as FIR.", "keywords": ["FIR", "first information report", "cognizable offence"]},
            {"section": "175", "title": "Zero FIR", "old_section": "New provision", "description": "FIR can be filed at any police station regardless of jurisdiction. Must be transferred to concerned station within 15 days.", "keywords": ["zero FIR", "any police station", "jurisdiction"]},
            {"section": "176", "title": "Mandatory Videography of Crime Scene", "old_section": "New provision", "description": "For offences punishable with 7+ years, search and seizure must be videographed.", "keywords": ["videography", "crime scene", "search and seizure"]},
            {"section": "193", "title": "Charge Sheet Filing (within 90/60 days)", "old_section": "CrPC 167", "description": "Investigation to be completed within 60 days (3+ years imprisonment) or 90 days (other). Default bail if not filed.", "keywords": ["charge sheet", "challan", "90 days", "default bail"]},
            {"section": "144", "title": "Maintenance of Wives, Children and Parents", "old_section": "CrPC 125", "description": "Order for maintenance of wives, children, and parents who are unable to maintain themselves.", "keywords": ["maintenance", "alimony", "wife", "children", "parents"]},
            {"section": "512", "title": "Limitation for Taking Cognizance", "old_section": "CrPC 468", "description": "Limitation period for taking cognizance of various categories of offences.", "keywords": ["limitation", "cognizance", "time bar"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/20099",
    },
    "bsa": {
        "id": "bsa",
        "title": "Bharatiya Sakshya Adhiniyam, 2023 (BSA)",
        "short_title": "BSA 2023",
        "replaces": "Indian Evidence Act, 1872",
        "act_no": "Act No. 47 of 2023",
        "effective_date": "2024-07-01",
        "category": "criminal",
        "icon": "📜",
        "description": "The Bharatiya Sakshya Adhiniyam replaces the Indian Evidence Act and deals with admissibility, relevancy, and production of evidence in legal proceedings.",
        "total_sections": 170,
        "key_sections": [
            {"section": "39", "title": "Electronic Records as Evidence", "old_section": "Evidence Act 65B", "description": "Electronic records including digital images, emails, server logs, WhatsApp messages are admissible if certificate under Section 39(2) is furnished.", "keywords": ["electronic evidence", "digital evidence", "65B certificate", "WhatsApp", "email"]},
            {"section": "63", "title": "Dying Declaration", "old_section": "Evidence Act 32", "description": "Statement by person who is dead or cannot be found — relevant for cause of death.", "keywords": ["dying declaration", "statement of deceased"]},
            {"section": "23", "title": "Confession to Police Officer", "old_section": "Evidence Act 25", "description": "No confession made to a police officer shall be proved against the accused.", "keywords": ["confession", "police", "inadmissible"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/20100",
    },
    "constitution": {
        "id": "constitution",
        "title": "Constitution of India",
        "short_title": "Constitution",
        "replaces": None,
        "act_no": "Adopted 26 November 1949, Effective 26 January 1950",
        "effective_date": "1950-01-26",
        "category": "constitutional",
        "icon": "📕",
        "description": "The supreme law of India — the longest written constitution of any country. Contains 448 articles in 25 parts, 12 schedules, and 5 appendices.",
        "total_sections": 448,
        "key_sections": [
            {"section": "14", "title": "Right to Equality", "description": "The State shall not deny to any person equality before the law or the equal protection of the laws within the territory of India.", "keywords": ["equality", "fundamental right", "Article 14"]},
            {"section": "19", "title": "Freedom of Speech and Expression", "description": "All citizens shall have the right to freedom of speech and expression, assemble peaceably, form associations, move freely, reside and settle, practice any profession.", "keywords": ["free speech", "freedom of expression", "press freedom", "Article 19"]},
            {"section": "21", "title": "Right to Life and Personal Liberty", "description": "No person shall be deprived of his life or personal liberty except according to procedure established by law.", "keywords": ["right to life", "personal liberty", "Article 21", "due process"]},
            {"section": "32", "title": "Writs to Supreme Court", "description": "Right to move the Supreme Court by appropriate proceedings for enforcement of fundamental rights — habeas corpus, mandamus, prohibition, certiorari, quo warranto.", "keywords": ["writ", "Supreme Court", "habeas corpus", "mandamus", "Article 32"]},
            {"section": "226", "title": "Writs to High Court", "description": "Every High Court shall have power to issue writs for enforcement of fundamental rights and for any other purpose.", "keywords": ["writ", "High Court", "Article 226"]},
            {"section": "368", "title": "Amendment of Constitution", "description": "Power of Parliament to amend the Constitution and procedure therefor.", "keywords": ["amendment", "constitutional amendment", "Article 368"]},
            {"section": "370", "title": "Special Status of J&K (Abrogated)", "description": "Temporary provisions with respect to the State of Jammu and Kashmir. Abrogated by Presidential Order on 5 August 2019.", "keywords": ["Article 370", "Kashmir", "special status", "abrogation"]},
        ],
        "official_link": "https://legislative.gov.in/constitution-of-india",
    },
    "cpc": {
        "id": "cpc",
        "title": "Code of Civil Procedure, 1908 (CPC)",
        "short_title": "CPC 1908",
        "replaces": None,
        "act_no": "Act No. 5 of 1908",
        "effective_date": "1909-01-01",
        "category": "civil",
        "icon": "📘",
        "description": "The Code of Civil Procedure governs all civil courts in India. It contains 158 sections and 51 Orders that regulate the procedure for civil litigation.",
        "total_sections": 158,
        "key_sections": [
            {"section": "O7R11", "title": "Rejection of Plaint", "description": "Plaint shall be rejected where it does not disclose a cause of action, suit appears barred by law, or court fee not paid.", "keywords": ["rejection of plaint", "O7R11", "cause of action"]},
            {"section": "O39R1", "title": "Temporary Injunction", "description": "Court may by order grant temporary injunction to restrain any party from doing any act.", "keywords": ["temporary injunction", "stay order", "interim relief", "O39R1"]},
            {"section": "O39R2", "title": "Injunction to Restrain Repetition/Continuance of Breach", "description": "In any suit for restraining breach of contract or breach of any obligation, court may grant injunction.", "keywords": ["mandatory injunction", "breach of contract"]},
            {"section": "100", "title": "Second Appeal to High Court", "description": "Second appeal lies to High Court from appellate decree on substantial question of law.", "keywords": ["second appeal", "High Court", "substantial question of law"]},
            {"section": "115", "title": "Revision (High Court)", "description": "High Court may revise order of subordinate court if it has exercised jurisdiction not vested, failed to exercise jurisdiction, or acted illegally.", "keywords": ["revision", "High Court", "jurisdiction"]},
            {"section": "151", "title": "Inherent Powers of Court", "description": "Nothing in this Code shall be deemed to limit or otherwise affect the inherent power of the Court to make such orders as may be necessary for the ends of justice.", "keywords": ["inherent powers", "Section 151", "ends of justice"]},
            {"section": "9", "title": "Courts to Try All Civil Suits", "description": "Courts shall have jurisdiction to try all suits of a civil nature excepting suits of which their cognizance is expressly or impliedly barred.", "keywords": ["civil suit", "jurisdiction", "cognizance"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/2191",
    },
    "limitation_act": {
        "id": "limitation_act",
        "title": "Limitation Act, 1963",
        "short_title": "Limitation Act",
        "replaces": "Indian Limitation Act, 1908",
        "act_no": "Act No. 36 of 1963",
        "effective_date": "1964-01-01",
        "category": "civil",
        "icon": "⏰",
        "description": "The Limitation Act prescribes the time limits within which suits, appeals, and applications must be filed in courts and tribunals. Contains 32 sections and a Schedule with 137 articles.",
        "total_sections": 32,
        "key_sections": [
            {"section": "3", "title": "Bar of Limitation", "description": "Every suit, appeal, or application instituted after the prescribed period shall be dismissed even if limitation is not set up as a defence.", "keywords": ["bar of limitation", "time bar", "dismissal"]},
            {"section": "5", "title": "Extension of Prescribed Period (Condonation of Delay)", "description": "Any appeal or application may be admitted after the prescribed period if the appellant or applicant satisfies the court that there was sufficient cause for the delay.", "keywords": ["condonation of delay", "sufficient cause", "Section 5"]},
            {"section": "12", "title": "Exclusion of Time for Obtaining Certified Copy", "description": "In computing the period of limitation, time requisite for obtaining certified copy of decree/order shall be excluded.", "keywords": ["certified copy", "excluded time", "Section 12"]},
            {"section": "14", "title": "Exclusion of Time of Proceeding in Wrong Court", "description": "If a suit/appeal is filed in a court which is unable to entertain it due to defect of jurisdiction, the time spent shall be excluded.", "keywords": ["wrong court", "jurisdiction", "excluded time"]},
            {"section": "17", "title": "Effect of Fraud on Limitation", "description": "Where any person against whom a suit is filed, has by fraud concealed the time for filing, limitation starts from discovery of fraud.", "keywords": ["fraud", "concealment", "discovery"]},
            {"section": "18", "title": "Acknowledgment in Writing — Fresh Period", "description": "Where before expiration of prescribed period, a written acknowledgment is signed by the party, a fresh period of limitation shall be computed.", "keywords": ["acknowledgment", "fresh period", "written"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/1562",
    },
    "rti_act": {
        "id": "rti_act",
        "title": "Right to Information Act, 2005",
        "short_title": "RTI Act 2005",
        "replaces": "Freedom of Information Act, 2002",
        "act_no": "Act No. 22 of 2005",
        "effective_date": "2005-10-12",
        "category": "administrative",
        "icon": "📖",
        "description": "The RTI Act empowers citizens to seek information from public authorities, promoting transparency and accountability in government.",
        "total_sections": 31,
        "key_sections": [
            {"section": "6", "title": "Request for Obtaining Information", "description": "A person who desires to obtain information shall make a request in writing or through electronic means to the PIO of the concerned public authority, specifying the particulars of information sought.", "keywords": ["RTI application", "request for information", "PIO"]},
            {"section": "7", "title": "Disposal of Request (30 days)", "description": "PIO shall provide information within 30 days of receipt; 48 hours if life/liberty is involved. If information concerns third party, 40 days.", "keywords": ["30 days", "response time", "PIO response"]},
            {"section": "8", "title": "Exemptions from Disclosure", "description": "Certain information is exempt: national security, commercial confidence, privacy, Cabinet papers, etc. Overriding public interest may outweigh exemption.", "keywords": ["exemption", "Section 8", "national security", "privacy"]},
            {"section": "19", "title": "Appeal", "description": "First appeal to FAA within 30 days. Second appeal to CIC/SIC within 90 days.", "keywords": ["appeal", "first appeal", "second appeal", "CIC"]},
            {"section": "20", "title": "Penalties for Non-Compliance", "description": "CIC/SIC may impose penalty of ₹250/day, up to ₹25,000, on PIO for delay/refusal without reasonable cause.", "keywords": ["penalty", "fine", "₹25000", "PIO punishment"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/2004",
    },
    "ibc": {
        "id": "ibc",
        "title": "Insolvency and Bankruptcy Code, 2016",
        "short_title": "IBC 2016",
        "replaces": "SICA, Winding Up under Companies Act",
        "act_no": "Act No. 31 of 2016",
        "effective_date": "2016-05-28",
        "category": "corporate",
        "icon": "🏢",
        "description": "The IBC consolidates insolvency laws for companies, LLPs, and individuals. Introduced the CIRP (Corporate Insolvency Resolution Process) with strict timelines.",
        "total_sections": 255,
        "key_sections": [
            {"section": "7", "title": "CIRP by Financial Creditor", "description": "Financial creditor may file application for initiating CIRP against corporate debtor when default of ₹1 Crore or more has occurred.", "keywords": ["CIRP", "financial creditor", "default", "₹1 Crore"]},
            {"section": "9", "title": "CIRP by Operational Creditor", "description": "Operational creditor may file application after sending demand notice and debtor fails to pay within 10 days.", "keywords": ["operational creditor", "demand notice", "10 days"]},
            {"section": "12", "title": "Time Limit for CIRP (330 days)", "description": "CIRP shall be completed within 180 days, extendable by 90 days. Maximum 330 days including litigation time.", "keywords": ["180 days", "330 days", "timeline", "CIRP completion"]},
            {"section": "29A", "title": "Ineligible Resolution Applicants", "description": "List of persons not eligible to submit resolution plan — wilful defaulters, connected persons, disqualified directors, etc.", "keywords": ["29A", "ineligible", "wilful defaulter", "resolution applicant"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/2154",
    },
    "consumer_protection": {
        "id": "consumer_protection",
        "title": "Consumer Protection Act, 2019",
        "short_title": "CPA 2019",
        "replaces": "Consumer Protection Act, 1986",
        "act_no": "Act No. 35 of 2019",
        "effective_date": "2020-07-20",
        "category": "consumer",
        "icon": "🛒",
        "description": "New consumer protection law introducing e-commerce provisions, product liability, mediation, and the Central Consumer Protection Authority (CCPA).",
        "total_sections": 107,
        "key_sections": [
            {"section": "2(7)", "title": "Definition of Consumer", "description": "Consumer means any person who buys goods or hires services for consideration, including online/electronic transactions.", "keywords": ["consumer", "definition", "buyer"]},
            {"section": "34", "title": "District Commission Jurisdiction (up to ₹1 Cr)", "description": "District Commission shall have jurisdiction for goods/services valued up to ₹1 Crore.", "keywords": ["district commission", "jurisdiction", "₹1 Crore"]},
            {"section": "47", "title": "State Commission (₹1-10 Cr)", "description": "State Commission for goods/services valued between ₹1-10 Crore.", "keywords": ["state commission", "₹10 Crore"]},
            {"section": "58", "title": "National Commission (above ₹10 Cr)", "description": "National Commission for goods/services valued above ₹10 Crore.", "keywords": ["national commission", "NCDRC"]},
            {"section": "69", "title": "Limitation — 2 Years", "description": "Complaint must be filed within 2 years from date of cause of action. Commission may condone delay.", "keywords": ["limitation", "2 years", "time bar"]},
            {"section": "84", "title": "Product Liability", "description": "Manufacturer, product service provider, or product seller shall be liable for product liability claim.", "keywords": ["product liability", "manufacturer", "defective product"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/15256",
    },
    "rera": {
        "id": "rera",
        "title": "Real Estate (Regulation & Development) Act, 2016",
        "short_title": "RERA 2016",
        "replaces": None,
        "act_no": "Act No. 16 of 2016",
        "effective_date": "2016-05-01",
        "category": "property",
        "icon": "🏠",
        "description": "RERA regulates real estate projects and protects home buyers. Mandates registration of projects, disclosure requirements, and escrow accounts.",
        "total_sections": 92,
        "key_sections": [
            {"section": "3", "title": "Registration of Real Estate Projects", "description": "No promoter shall advertise, market, book, sell any plot/apartment without registering the project with RERA Authority.", "keywords": ["registration", "project", "builder"]},
            {"section": "4", "title": "Application for Registration", "description": "Details to be furnished: land title, layout plan, approvals, timeline, promoter details, etc.", "keywords": ["application", "promoter details"]},
            {"section": "18", "title": "Return of Amount and Compensation", "description": "If promoter fails to give possession or is unable to complete, buyer entitled to refund with interest or compensation.", "keywords": ["refund", "delay", "possession", "interest", "compensation"]},
            {"section": "31", "title": "Filing Complaint with RERA Authority", "description": "Any aggrieved person may file complaint with RERA Authority for violation of provisions of the Act.", "keywords": ["complaint", "RERA Authority", "builder default"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/2118",
    },
    "motor_vehicles": {
        "id": "motor_vehicles",
        "title": "Motor Vehicles Act, 1988",
        "short_title": "MV Act 1988",
        "replaces": "Motor Vehicles Act, 1939",
        "act_no": "Act No. 59 of 1988",
        "effective_date": "1989-07-01",
        "category": "motor",
        "icon": "🚗",
        "description": "Governs licensing, registration, insurance, and accident compensation for motor vehicles in India. Amended significantly in 2019.",
        "total_sections": 217,
        "key_sections": [
            {"section": "166", "title": "Application for Compensation (MACT)", "description": "Application for compensation arising out of an accident can be made by injured person, legal representatives, or agent. No court fee required.", "keywords": ["accident", "MACT", "compensation", "claim"]},
            {"section": "140", "title": "No-Fault Liability (₹50,000 / ₹2 Lakh)", "description": "Owner/insurer liable to pay fixed compensation even without proof of fault — ₹50,000 for injury, ₹2,00,000 for death.", "keywords": ["no-fault", "strict liability", "fixed compensation"]},
            {"section": "146", "title": "Compulsory Insurance", "description": "No person shall use a motor vehicle in public place unless there is a valid insurance policy.", "keywords": ["insurance", "third party", "compulsory"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/1798",
    },
    "ni_act": {
        "id": "ni_act",
        "title": "Negotiable Instruments Act, 1881",
        "short_title": "NI Act 1881",
        "replaces": None,
        "act_no": "Act No. 26 of 1881",
        "effective_date": "1882-03-01",
        "category": "commercial",
        "icon": "📝",
        "description": "Governs promissory notes, bills of exchange, and cheques. Section 138 (cheque bounce) is one of the most litigated provisions in India.",
        "total_sections": 147,
        "key_sections": [
            {"section": "138", "title": "Dishonour of Cheque (Cheque Bounce)", "description": "If a cheque drawn for discharge of a legally enforceable liability is returned unpaid, the drawer shall be punished with 2 years imprisonment or twice the cheque amount, or both.", "keywords": ["cheque bounce", "138", "dishonour", "returned cheque"]},
            {"section": "141", "title": "Offences by Companies", "description": "If offence committed by company, every person who was responsible and the company shall be deemed guilty.", "keywords": ["company", "director liability", "vicarious liability"]},
            {"section": "142", "title": "Cognizance and Limitation", "description": "Complaint must be filed within 30 days of cause of action arising. Payee must first send demand notice within 30 days of dishonour.", "keywords": ["limitation", "30 days", "demand notice", "complaint"]},
            {"section": "143", "title": "Power of Court to Try Summarily", "description": "Court may try Section 138 offence summarily. Summary trial procedure speeds up disposal.", "keywords": ["summary trial", "speedy trial"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/2274",
    },
    "arbitration_act": {
        "id": "arbitration_act",
        "title": "Arbitration and Conciliation Act, 1996",
        "short_title": "Arbitration Act 1996",
        "replaces": "Arbitration Act, 1940",
        "act_no": "Act No. 26 of 1996",
        "effective_date": "1996-01-25",
        "category": "dispute_resolution",
        "icon": "🤝",
        "description": "Governs domestic and international arbitration, enforcement of foreign awards, and conciliation proceedings in India.",
        "total_sections": 86,
        "key_sections": [
            {"section": "7", "title": "Arbitration Agreement", "description": "Arbitration agreement means an agreement to submit present or future disputes to arbitration. Must be in writing.", "keywords": ["arbitration agreement", "written", "clause"]},
            {"section": "11", "title": "Appointment of Arbitrators", "description": "Parties are free to agree on procedure. If unable to agree, Supreme Court/High Court may appoint.", "keywords": ["appointment", "arbitrator", "Section 11"]},
            {"section": "34", "title": "Setting Aside Arbitral Award", "description": "Application to set aside within 3 months (+ 30 days extension) of receiving award. Limited grounds: incapacity, invalid agreement, public policy.", "keywords": ["set aside", "Section 34", "challenge award"]},
            {"section": "36", "title": "Enforcement of Award", "description": "Arbitral award shall be enforced as if it were a decree of the court. No automatic stay upon filing Section 34.", "keywords": ["enforcement", "execution", "decree"]},
        ],
        "official_link": "https://www.indiacode.nic.in/handle/123456789/1978",
    },
}

# Categories for grouping
ACT_CATEGORIES = {
    "criminal": {"label": "Criminal Law", "icon": "⚖️", "color": "violet"},
    "constitutional": {"label": "Constitutional Law", "icon": "📕", "color": "red"},
    "civil": {"label": "Civil & Procedural", "icon": "📘", "color": "blue"},
    "administrative": {"label": "Administrative Law", "icon": "📖", "color": "cyan"},
    "corporate": {"label": "Corporate & Insolvency", "icon": "🏢", "color": "indigo"},
    "consumer": {"label": "Consumer Law", "icon": "🛒", "color": "emerald"},
    "property": {"label": "Property & Real Estate", "icon": "🏠", "color": "amber"},
    "motor": {"label": "Motor Vehicles", "icon": "🚗", "color": "orange"},
    "commercial": {"label": "Commercial Law", "icon": "📝", "color": "rose"},
    "dispute_resolution": {"label": "Dispute Resolution", "icon": "🤝", "color": "teal"},
}


def get_all_acts() -> list:
    """Return all acts with basic metadata (no sections)."""
    acts = []
    for act_id, act in BARE_ACTS.items():
        acts.append({
            "id": act["id"],
            "title": act["title"],
            "short_title": act["short_title"],
            "replaces": act.get("replaces"),
            "category": act["category"],
            "icon": act["icon"],
            "description": act["description"],
            "total_sections": act["total_sections"],
            "effective_date": act.get("effective_date"),
            "official_link": act.get("official_link"),
        })
    return acts


def get_act_detail(act_id: str) -> dict | None:
    """Return full act details including sections."""
    return BARE_ACTS.get(act_id)


def search_acts(query: str) -> list:
    """Search across all acts and their sections by keyword."""
    q = query.lower()
    results = []
    seen_acts = set()

    for act_id, act in BARE_ACTS.items():
        # Search in act title and description
        act_match = q in act["title"].lower() or q in act["description"].lower()

        # Search in key sections
        matching_sections = []
        for section in act.get("key_sections", []):
            section_match = (
                q in section.get("title", "").lower()
                or q in section.get("description", "").lower()
                or q in section.get("section", "").lower()
                or q in section.get("old_section", "").lower()
                or any(q in kw for kw in section.get("keywords", []))
            )
            if section_match:
                matching_sections.append(section)

        if act_match or matching_sections:
            results.append({
                "act_id": act["id"],
                "act_title": act["title"],
                "short_title": act["short_title"],
                "category": act["category"],
                "icon": act["icon"],
                "matching_sections": matching_sections[:5],
                "total_matching": len(matching_sections),
            })

    return results


def get_categories() -> dict:
    """Return act categories."""
    return ACT_CATEGORIES
