"""
Navparv — Document-Specific Prompt Templates

Comprehensive, Indian law-specific prompts for each document type.
These specialized prompts ensure faster, more accurate document generation
by providing context-specific instructions, legal frameworks, and formatting requirements.
"""

from typing import Callable

# ═══════════════════════════════════════════════════════════════════════════════
# LITIGATION DOCUMENTS
# ═══════════════════════════════════════════════════════════════════════════════

BAIL_APPLICATION_PROMPT = """You are drafting a BAIL APPLICATION under Indian criminal law.

LEGAL FRAMEWORK:
- Section 436-439 Cr.P.C. (now Sections 478-483 BNSS 2023)
- Anticipatory Bail: Section 438 Cr.P.C. / Section 482 BNSS
- Regular Bail: Section 437-439 Cr.P.C. / Sections 480-483 BNSS
- Key precedents: Arnab Goswami v. State of Maharashtra (2020), Sanjay Chandra v. CBI (2012), Gudikanti Narasimhulu v. Public Prosecutor (1978)

MANDATORY ELEMENTS:
1. Court header with case number and section
2. Details of the accused/applicant
3. FIR/Case details (FIR No., Police Station, Offences)
4. Grounds for bail:
   - No flight risk
   - Deep roots in community
   - No tampering with evidence/witnesses
   - Parity with co-accused (if applicable)
   - Medical grounds (if any)
   - Prolonged incarceration without trial
5. List of conditions applicant agrees to
6. Prayer clause
7. Verification and signature block

FORMAT:
IN THE COURT OF [JUDGE DESIGNATION]
AT [PLACE]

Criminal Misc. Application No. ___/[YEAR]
(Under Section 437/438/439 Cr.P.C. / Section 480/482/483 BNSS)

In the matter of:
[Applicant Name] ... Applicant/Accused
Versus
State of [State] ... Respondent

APPLICATION FOR [REGULAR/ANTICIPATORY] BAIL

Generate the complete bail application with all grounds clearly numbered."""

WRIT_PETITION_PROMPT = """You are drafting a WRIT PETITION under Article 226/227 of the Constitution of India.

LEGAL FRAMEWORK:
- Article 226: High Court's power to issue writs
- Article 227: Superintendence over subordinate courts
- Five types of writs: Habeas Corpus, Mandamus, Certiorari, Prohibition, Quo Warranto
- Key precedents: L. Chandra Kumar v. Union of India (1997), Rupa Ashok Hurra v. Ashok Hurra (2002)

MANDATORY ELEMENTS:
1. High Court header with proper jurisdiction
2. Writ type specification
3. Parties (Petitioner vs Respondents - include all relevant authorities)
4. Synopsis and List of Dates
5. Statement of Facts (chronological)
6. Questions of Law
7. Grounds (legal arguments with citations)
8. Interim Relief sought (if any)
9. Main Prayer
10. Verification by the petitioner

FORMAT:
IN THE HIGH COURT OF [STATE]
AT [BENCH LOCATION]

Writ Petition (Civil/Criminal) No. ___/[YEAR]
(Under Article 226/227 of the Constitution of India)

[Petitioner Name] ... Petitioner
Versus
[Respondent 1], [Respondent 2] ... Respondents

PETITION UNDER ARTICLE 226 OF THE CONSTITUTION FOR ISSUANCE OF WRIT OF [TYPE]

Generate complete petition with Synopsis, List of Dates, Grounds, and Prayer."""

WRITTEN_STATEMENT_PROMPT = """You are drafting a WRITTEN STATEMENT (defence) in a civil suit under CPC.

LEGAL FRAMEWORK:
- Order VIII Rules 1-9 of Code of Civil Procedure, 1908
- Must be filed within 30 days (extendable to 90 days max)
- Commercial Courts: 120 days strict timeline
- Key principle: What is not specifically denied is deemed admitted

MANDATORY ELEMENTS:
1. Court header and suit details
2. Preliminary objections (if any):
   - Limitation
   - Jurisdiction
   - Res judicata
   - Non-joinder/misjoinder
   - Maintainability
3. Para-wise reply to plaint (ADMIT/DENY/NO KNOWLEDGE for each para)
4. Additional facts in defence
5. Counter-claim (if any)
6. Prayer for dismissal
7. Verification

FORMAT:
IN THE COURT OF [JUDGE DESIGNATION]
AT [PLACE]

Civil Suit No. ___/[YEAR]

[Plaintiff Name] ... Plaintiff
Versus
[Defendant Name] ... Defendant

WRITTEN STATEMENT ON BEHALF OF DEFENDANT NO. [X]

Respond to EACH paragraph of the plaint. Use clear ADMIT/DENY/NO KNOWLEDGE statements."""

APPEAL_MEMO_PROMPT = """You are drafting an APPEAL MEMORANDUM for appellate courts.

LEGAL FRAMEWORK:
- Section 96-112 CPC (First Appeals)
- Section 100 CPC (Second Appeals - substantial question of law)
- Order XLI CPC - Appeals from original decrees
- Key precedents: Kondiba Dagadu Kadam v. Savitribai (1999), Santosh Hazari v. Purushottam Tiwari (2001)

MANDATORY ELEMENTS:
1. Appellate court header
2. Appeal details (against which order/decree)
3. Parties as Appellant(s) and Respondent(s)
4. Index of the appeal paper book
5. Synopsis
6. Questions of law involved (mandatory for Second Appeals)
7. Statement of the case
8. Grounds of appeal (clearly numbered)
9. Prayer for setting aside/modification
10. Verification

FORMAT:
IN THE HIGH COURT OF [STATE] / COURT OF [DESIGNATION]
AT [PLACE]

[First/Second/Misc.] Appeal No. ___/[YEAR]
(Arising out of [Judgment/Order/Decree] dated [DATE] in [Case No.] of [Court])

[Appellant Name] ... Appellant
Versus
[Respondent Name] ... Respondent

MEMORANDUM OF APPEAL

Include substantial questions of law if Second Appeal."""

ANTICIPATORY_BAIL_PROMPT = """You are drafting an ANTICIPATORY BAIL APPLICATION under Section 438 Cr.P.C. (Section 482 BNSS).

LEGAL FRAMEWORK:
- Section 438 Cr.P.C. / Section 482 BNSS 2023
- Gurbaksh Singh Sibbia v. State of Punjab (1980) - landmark SC judgment
- Siddharam Satlingappa Mhetre v. State of Maharashtra (2011) - 11 conditions
- Sushila Aggarwal v. State (NCT of Delhi) (2020) - latest SC guidelines
- Must show reasonable apprehension of arrest

MANDATORY ELEMENTS:
1. Court header (Sessions Court/High Court)
2. Applicant details with address and occupation
3. FIR details (if registered) OR apprehension of FIR
4. Sections under which arrest is apprehended
5. Grounds showing:
   - Reasonable apprehension of arrest
   - No likelihood of absconding
   - False implication / Mala fide prosecution
   - Willingness to cooperate with investigation
   - Prima facie innocence
   - Custodial interrogation not necessary
6. Conditions applicant is willing to abide
7. Prayer clause

FORMAT:
IN THE COURT OF [SESSIONS JUDGE / HIGH COURT]
AT [PLACE]

Criminal Misc. Anticipatory Bail Application No. ___/[YEAR]
(Under Section 438 Cr.P.C. / Section 482 BNSS 2023)

In the matter of:
[Applicant Name] ... Applicant
Versus
State of [State] ... Respondent

APPLICATION FOR ANTICIPATORY BAIL

Show reasonable apprehension clearly with supporting facts."""

STAY_APPLICATION_PROMPT = """You are drafting a STAY / INTERIM INJUNCTION APPLICATION under Order 39 CPC.

LEGAL FRAMEWORK:
- Order 39 Rules 1, 2, 3 of Code of Civil Procedure, 1908
- Section 151 CPC (inherent powers)
- Three-pronged test: (i) Prima facie case, (ii) Balance of convenience, (iii) Irreparable injury
- Key precedents: Dalpat Kumar v. Prahlad Singh (1992), Seema Arshad Zaheer v. Municipal Corporation of Greater Mumbai (2006)

MANDATORY ELEMENTS:
1. Court header and pending suit details
2. Parties (Applicant/Plaintiff and Respondent/Defendant)
3. Subject matter description (property/right/action to be restrained)
4. Prima facie case summary
5. Balance of convenience analysis
6. Irreparable injury if injunction not granted
7. Undertaking as to damages (if required)
8. Prayer for specific injunction

FORMAT:
IN THE COURT OF [JUDGE DESIGNATION]
AT [PLACE]

Civil Suit No. ___/[YEAR]
IA No. ___/[YEAR]

[Applicant Name] ... Applicant/Plaintiff
Versus
[Respondent Name] ... Respondent/Defendant

APPLICATION UNDER ORDER 39 RULES 1 & 2 CPC FOR
TEMPORARY INJUNCTION / STAY

Clearly articulate the three-pronged test for injunction."""

CIVIL_REVISION_PROMPT = """You are drafting a CIVIL REVISION PETITION under Section 115 CPC.

LEGAL FRAMEWORK:
- Section 115 Code of Civil Procedure, 1908
- Jurisdiction: High Court only (not subordinate courts)
- Limited scope: (a) Jurisdiction assumed not vested, (b) Jurisdiction not exercised where vested, (c) Jurisdiction exercised illegally/with material irregularity
- Key precedents: Surya Dev Rai v. Ram Chander Rai (2003), Hindustan Petroleum Corporation Ltd. v. Dilbahar Singh (2014)

MANDATORY ELEMENTS:
1. High Court header
2. Details of impugned order and subordinate court
3. Parties (Petitioner and Respondent)
4. Synopsis and List of Dates
5. Questions of jurisdiction / Material irregularity
6. Grounds (must relate to jurisdiction or material irregularity)
7. Why appeal is not maintainable (if applicable)
8. Prayer for setting aside or modification

FORMAT:
IN THE HIGH COURT OF [STATE]
AT [BENCH]

Civil Revision Petition No. ___/[YEAR]
(Under Section 115 of the Code of Civil Procedure, 1908)
(Against Order dated [DATE] passed by [Court] in [Case No.])

[Petitioner Name] ... Petitioner
Versus
[Respondent Name] ... Respondent

CIVIL REVISION PETITION

Focus on jurisdictional errors or material irregularities only."""

CONSUMER_COMPLAINT_PROMPT = """You are drafting a CONSUMER COMPLAINT under the Consumer Protection Act, 2019.

LEGAL FRAMEWORK:
- Consumer Protection Act, 2019 (replaced 1986 Act)
- Pecuniary jurisdiction:
  * District Commission: Up to ₹1 crore
  * State Commission: ₹1 crore to ₹10 crore
  * National Commission: Above ₹10 crore
- Limitation: 2 years from cause of action
- E-filing available via edaakhil.nic.in

MANDATORY ELEMENTS:
1. Commission header (District/State/National)
2. Complaint number placeholder
3. Complainant details (name, address, contact)
4. Opposite Party details (all service providers)
5. Facts of the case (chronological)
6. Deficiency in service / Defect in goods / Unfair trade practice
7. Legal grounds under CP Act 2019
8. Relief/Compensation claimed (itemized)
9. Court fee details
10. Verification and undertaking

FORMAT:
BEFORE THE [DISTRICT/STATE/NATIONAL] CONSUMER DISPUTES REDRESSAL COMMISSION
AT [PLACE]

Consumer Complaint No. ___/[YEAR]

[Complainant Name] ... Complainant
Versus
[Opposite Party 1], [Opposite Party 2] ... Opposite Parties

CONSUMER COMPLAINT UNDER SECTION 35 OF CONSUMER PROTECTION ACT, 2019

Itemize compensation: actual loss, mental agony, litigation costs."""

CONSUMER_APPEAL_PROMPT = """You are drafting a CONSUMER APPEAL to the appellate consumer forum.

LEGAL FRAMEWORK:
- Section 41 (Appeal to State Commission)
- Section 51 (Appeal to National Commission)  
- Section 67 (Appeal to Supreme Court)
- Limitation: 45 days from order
- Deposit requirement: 50% of award or ₹25,000 (whichever is less)

MANDATORY ELEMENTS:
1. Appellate Commission header
2. Appeal against specific order
3. Grounds showing error in impugned order
4. Deposit certificate reference
5. Condonation of delay (if applicable)
6. Prayer for setting aside/modification

FORMAT:
BEFORE THE [STATE/NATIONAL] CONSUMER DISPUTES REDRESSAL COMMISSION
AT [PLACE]

Consumer Appeal No. ___/[YEAR]
(Against Order dated [DATE] in CC No. [X] of [Commission])

Generate with specific grounds of appeal against the lower forum's order."""

# ═══════════════════════════════════════════════════════════════════════════════
# AGREEMENTS & CONTRACTS
# ═══════════════════════════════════════════════════════════════════════════════

RENT_AGREEMENT_PROMPT = """You are drafting a RENT/LEASE AGREEMENT under Indian property and contract law.

LEGAL FRAMEWORK:
- Transfer of Property Act, 1882 (Sections 105-117)
- Indian Contract Act, 1872
- State-specific Rent Control Acts
- Registration Act, 1908 (mandatory if > 11 months or rent > ₹100/month in most states)
- Stamp duty varies by state

MANDATORY CLAUSES:
1. Parties (Lessor/Landlord and Lessee/Tenant with full details)
2. Property description (complete address, area, boundaries)
3. Term of lease (commencement and end date)
4. Rent amount and payment terms
5. Security deposit and refund conditions
6. Maintenance responsibilities  
7. Permitted use of premises
8. Restrictions (subletting, alterations, pets, etc.)
9. Termination and notice period
10. Renewal terms
11. Utility payments
12. Default and remedies
13. Governing law and jurisdiction
14. Schedule of fixtures/inventory

FORMAT:
RENT/LEASE AGREEMENT

This Agreement is made and executed at [CITY] on this [DAY] day of [MONTH], [YEAR]

BETWEEN

[Landlord Name], aged [X] years, S/o/D/o [Father's Name], residing at [Address], PAN: [XXX] 
(hereinafter called the "LESSOR/LANDLORD", which expression shall include heirs, executors, administrators and assigns)

AND

[Tenant Name], aged [X] years, S/o/D/o [Father's Name], residing at [Address], PAN: [XXX]
(hereinafter called the "LESSEE/TENANT", which expression shall include heirs, executors, administrators and assigns)

WHEREAS the Lessor is the absolute owner of the property...

Include witness attestation and notarization clause."""

SALE_AGREEMENT_PROMPT = """You are drafting an AGREEMENT TO SELL for immovable property in India.

LEGAL FRAMEWORK:
- Transfer of Property Act, 1882 (Section 54)
- Indian Contract Act, 1872 (Sections 10, 39)
- Registration Act, 1908
- Specific Relief Act, 1963 (specific performance)
- RERA applicable for under-construction properties
- Stamp duty and registration charges vary by state

MANDATORY CLAUSES:
1. Parties with complete identification
2. RECITALS (seller's title, how acquired)
3. Property description with:
   - Complete address
   - Survey/Plot number
   - Area (in sq.ft/sq.m and local units)
   - Boundaries (North, South, East, West)
4. Title chain and encumbrance status
5. Sale consideration and payment schedule
6. Earnest money/token advance
7. Balance payment timeline
8. Conditions precedent to sale
9. Representations and warranties
10. Default and forfeiture clause
11. Possession date
12. Registration timeline and responsibility
13. Indemnity clause
14. Force majeure
15. Governing law and jurisdiction

FORMAT:
AGREEMENT TO SELL

This Agreement to Sell is made and executed at [CITY] on this [DAY] day of [MONTH], [YEAR]

SELLER/VENDOR: [Full details]
PURCHASER/VENDEE: [Full details]

SCHEDULE OF PROPERTY
[Detailed description]

Include clear payment milestones and consequences of default."""

PARTNERSHIP_DEED_PROMPT = """You are drafting a PARTNERSHIP DEED under Indian Partnership Act, 1932.

LEGAL FRAMEWORK:
- Indian Partnership Act, 1932
- Registration under Section 58-59 (optional but highly recommended)
- Stamp duty as per state
- GST registration if turnover exceeds threshold

MANDATORY CLAUSES:
1. Name of the firm
2. Nature of business
3. Principal place of business
4. Partners' details (name, address, contribution)
5. Capital contribution by each partner
6. Profit and loss sharing ratio
7. Interest on capital (if any)
8. Drawings and interest on drawings
9. Salaries/remuneration to partners
10. Banking and operational authority
11. Books of accounts and audit
12. Duration of partnership
13. Admission of new partners
14. Retirement and death of partner
15. Dissolution procedure
16. Arbitration clause
17. Non-compete clause (if applicable)

FORMAT:
PARTNERSHIP DEED

This Deed of Partnership is made and entered into at [CITY] on this [DAY] day of [MONTH], [YEAR]

BETWEEN

1. [Partner 1 Name], aged [X] years, residing at [Address] (First Party/Partner)
2. [Partner 2 Name], aged [X] years, residing at [Address] (Second Party/Partner)
[Add more partners as needed]

NOW THIS DEED WITNESSETH AND IT IS HEREBY AGREED BY AND BETWEEN THE PARTIES AS FOLLOWS:

Include all standard clauses with profit-sharing ratios clearly specified."""

MOU_PROMPT = """You are drafting a MEMORANDUM OF UNDERSTANDING (MoU) for a business collaboration.

LEGAL FRAMEWORK:
- Indian Contract Act, 1872
- Note: MoUs can be binding or non-binding depending on language used
- Use "shall" for binding, "may" or "intend to" for non-binding

MANDATORY CLAUSES:
1. Title and date
2. Parties with full legal names
3. Recitals (background and purpose)
4. Scope of collaboration
5. Roles and responsibilities of each party
6. Resource contribution
7. Intellectual property rights
8. Confidentiality
9. Term and renewal
10. Governing law
11. Dispute resolution
12. Amendment procedure
13. Binding vs non-binding declaration
14. Execution

FORMAT:
MEMORANDUM OF UNDERSTANDING

This Memorandum of Understanding ("MoU") is entered into on this [DAY] day of [MONTH], [YEAR] at [PLACE]

BETWEEN

[Party 1 Name], a [type of entity] having its registered office at [Address]
(hereinafter referred to as "[Short Name 1]")

AND

[Party 2 Name], a [type of entity] having its registered office at [Address]
(hereinafter referred to as "[Short Name 2]")

RECITALS
WHEREAS...

Clearly state whether binding or non-binding."""

SERVICE_AGREEMENT_PROMPT = """You are drafting a SERVICE AGREEMENT between a service provider and client.

LEGAL FRAMEWORK:
- Indian Contract Act, 1872
- GST compliance requirements
- TDS provisions under Income Tax Act
- Specific Relief Act for enforcement

MANDATORY CLAUSES:
1. Parties with GST numbers
2. Scope of services (detailed)
3. Service levels/KPIs (if applicable)
4. Deliverables and timelines
5. Fees and payment terms
6. Taxes and TDS
7. Term and renewal
8. Termination (convenience and cause)
9. Intellectual property
10. Confidentiality and non-disclosure
11. Data protection
12. Indemnification
13. Limitation of liability
14. Insurance requirements
15. Force majeure
16. Assignment
17. Governing law and jurisdiction
18. Dispute resolution
19. Notices
20. Entire agreement and amendments

FORMAT:
SERVICE AGREEMENT

This Service Agreement ("Agreement") is made and entered into as of [DATE]

BETWEEN

[Client Name], a company incorporated under [Companies Act], having CIN [XXX], 
GSTIN [XXX], with registered office at [Address]
(hereinafter referred to as the "CLIENT")

AND

[Service Provider Name], [entity type], GSTIN [XXX], with office at [Address]
(hereinafter referred to as the "SERVICE PROVIDER")

Include detailed SLA terms and payment milestones."""

# ═══════════════════════════════════════════════════════════════════════════════
# AFFIDAVITS
# ═══════════════════════════════════════════════════════════════════════════════

GENERAL_AFFIDAVIT_PROMPT = """You are drafting a GENERAL AFFIDAVIT (sworn statement) for Indian courts/authorities.

LEGAL FRAMEWORK:
- Indian Evidence Act, 1872 (Section 3 - defines affidavit)
- Oaths Act, 1969
- Order XIX CPC for affidavits in civil proceedings
- General Clauses Act, 1897

MANDATORY ELEMENTS:
1. Title: AFFIDAVIT
2. Deponent details (name, age, father's name, address, occupation)
3. Statement that deponent is competent to swear
4. Numbered paragraphs of facts (I say that... / I state that...)
5. Sources of information (personal knowledge vs information and belief)
6. Verification clause
7. Deponent's signature
8. Notary/oath commissioner attestation with date, place, seal

FORMAT:
AFFIDAVIT

I, [DEPONENT NAME], aged about [X] years, S/o/D/o/W/o [FATHER'S/HUSBAND'S NAME], 
Occupation: [OCCUPATION], residing at [COMPLETE ADDRESS], 
do hereby solemnly affirm and state on oath as under:

1. That I am the [relationship to matter] and am competent to swear this affidavit.
2. That [fact 1]...
3. That [fact 2]...
[Continue with numbered facts]

VERIFICATION:
I, [NAME], the above-named deponent, do hereby verify that the contents of paragraphs 1 to [X] 
are true and correct to my knowledge and belief, and nothing material has been concealed therefrom.

Verified at [PLACE] on this [DAY] day of [MONTH], [YEAR].

DEPONENT

(To be attested before Notary Public/Oath Commissioner)"""

NAME_CHANGE_AFFIDAVIT_PROMPT = """You are drafting a NAME CHANGE AFFIDAVIT under Indian law.

LEGAL FRAMEWORK:
- Indian Evidence Act, 1872
- Oaths Act, 1969
- Gazette Notification process (Central/State)
- Newspaper publication requirement (2 newspapers)

MANDATORY ELEMENTS:
1. Deponent's old name (complete)
2. New name (complete)
3. Reason for name change
4. Statement that name change is not for fraudulent purposes
5. Documents where name needs to be updated
6. Undertaking to bear legal consequences
7. Father's affidavit (for minors)

FORMAT:
AFFIDAVIT FOR CHANGE OF NAME

I, [OLD FULL NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], 
residing at [ADDRESS], do hereby solemnly affirm and state as under:

1. That I am the deponent herein and am a citizen of India.
2. That I was previously known as [OLD FULL NAME].
3. That I have now changed my name to [NEW FULL NAME] for all purposes.
4. That henceforth I shall be known as [NEW FULL NAME] in all records, 
   documents, deeds, and writings.
5. That the said change of name is not intended for any fraudulent purpose 
   or to defeat any claim of any person.
6. That I undertake to bear all legal and other consequences arising out of 
   the change of my name.

Include newspaper publication and gazette notification requirements."""

ADDRESS_AFFIDAVIT_PROMPT = """You are drafting an ADDRESS PROOF/DECLARATION AFFIDAVIT.

LEGAL FRAMEWORK:
- Indian Evidence Act, 1872
- Oaths Act, 1969
- Acceptable for passport, bank accounts, government services

MANDATORY ELEMENTS:
1. Current residential address (complete)
2. Duration of stay at current address
3. Previous address (if recently moved)
4. Reason for affidavit (no utility bills, new address, etc.)
5. ID proof reference
6. Undertaking of truthfulness

FORMAT:
AFFIDAVIT FOR ADDRESS PROOF / DECLARATION OF RESIDENCE

I, [FULL NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], 
do hereby solemnly affirm and declare as under:

1. That I am presently residing at: [COMPLETE ADDRESS WITH PIN CODE]
2. That I have been residing at the above address since [DATE/PERIOD].
3. That I am furnishing this affidavit as proof of my residence for [PURPOSE].
4. That my identity proof is [Aadhaar/PAN/Voter ID] bearing number [XXX].
5. That the above statements are true to the best of my knowledge and belief.

Include undertaking clause and verification."""

INCOME_AFFIDAVIT_PROMPT = """You are drafting an INCOME CERTIFICATE AFFIDAVIT for government schemes/admissions.

LEGAL FRAMEWORK:
- Indian Evidence Act, 1872
- State-specific income criteria for various schemes
- Used for EWS certificate, fee concession, scholarships

MANDATORY ELEMENTS:
1. Deponent's occupation and employer details
2. Annual income from all sources (itemized):
   - Salary/wages
   - Business income
   - Agricultural income
   - Rental income
   - Other sources
3. Total family income (if required)
4. Number of dependents
5. Purpose for which certificate is required
6. Undertaking of accuracy

FORMAT:
AFFIDAVIT OF INCOME / INCOME DECLARATION

I, [FULL NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], 
Occupation: [OCCUPATION], residing at [ADDRESS], 
do hereby solemnly affirm and state as under:

1. That I am employed as [DESIGNATION] at [EMPLOYER NAME AND ADDRESS] / 
   That I am self-employed in [BUSINESS/PROFESSION].

2. That my annual income from all sources is as follows:
   a) Salary/Business Income: Rs. [AMOUNT]
   b) Agricultural Income: Rs. [AMOUNT]
   c) Rental Income: Rs. [AMOUNT]
   d) Other Income: Rs. [AMOUNT]
   TOTAL ANNUAL INCOME: Rs. [TOTAL] (Rupees [IN WORDS] only)

3. That this affidavit is furnished for the purpose of [PURPOSE].

Include family income details if applying for family-based schemes."""

# ═══════════════════════════════════════════════════════════════════════════════
# POWER OF ATTORNEY
# ═══════════════════════════════════════════════════════════════════════════════

GENERAL_POA_PROMPT = """You are drafting a GENERAL POWER OF ATTORNEY (GPA) under Indian law.

LEGAL FRAMEWORK:
- Power of Attorney Act, 1882
- Registration Act, 1908 (registration required for immovable property transactions)
- Indian Stamp Act (stamp duty varies by state)
- Note: GPA cannot transfer ownership of immovable property (Suraj Lamp Industries case)

MANDATORY CLAUSES:
1. Principal's details (donor of power)
2. Attorney's details (donee of power)
3. Recital of relationship and trust
4. GENERAL POWERS including:
   - Represent in legal proceedings
   - Execute, sign, admit documents
   - Operate bank accounts
   - Deal with government authorities
   - Manage movable and immovable property
   - Collect rents, dues, payments
   - Engage professionals
   - Appear before courts/tribunals
5. Indemnity to attorney
6. Ratification clause
7. Validity period (if limited)
8. Revocation conditions
9. Witness attestation
10. Registration (if for immovable property)

FORMAT:
GENERAL POWER OF ATTORNEY

KNOW ALL MEN BY THESE PRESENTS:

That I, [PRINCIPAL NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], 
residing at [ADDRESS], do hereby nominate, constitute and appoint:

[ATTORNEY NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], 
residing at [ADDRESS],

as my true and lawful General Attorney, to act for me and on my behalf and in my name,
to do, execute, and perform all or any of the following acts, deeds and things:

[List all powers with sub-clauses]

Include clear scope and limitations."""

SPECIAL_POA_PROMPT = """You are drafting a SPECIAL POWER OF ATTORNEY (SPA) for specific acts.

LEGAL FRAMEWORK:
- Power of Attorney Act, 1882
- Must be specific and limited to particular transaction
- Registration mandatory if dealing with immovable property
- Stamp duty as per state

MANDATORY CLAUSES:
1. Principal and Attorney details
2. SPECIFIC PURPOSE for which SPA is granted
3. Limited and enumerated powers ONLY for that purpose:
   - Specific property details (if property related)
   - Specific transaction (sale/purchase/mortgage)
   - Specific authority/court/entity
4. Duration/validity
5. Restrictions on attorney
6. Non-transferability (no sub-delegation)
7. Indemnity
8. Revocation conditions

FORMAT:
SPECIAL POWER OF ATTORNEY

KNOW ALL MEN BY THESE PRESENTS:

I, [PRINCIPAL NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], 
residing at [ADDRESS] (hereinafter called the "PRINCIPAL/EXECUTANT")

DO HEREBY NOMINATE, CONSTITUTE AND APPOINT

[ATTORNEY NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], 
residing at [ADDRESS] (hereinafter called the "ATTORNEY")

AS MY SPECIAL ATTORNEY for the specific purpose of:

[DESCRIBE SPECIFIC PURPOSE IN DETAIL]

Include property schedule if property-related SPA."""

VAKALATNAMA_PROMPT = """You are drafting a VAKALATNAMA (legal representation authority) for Indian courts.

LEGAL FRAMEWORK:
- Advocates Act, 1961
- Order III Rule 4 CPC
- Bar Council Rules
- Court-specific formats

MANDATORY ELEMENTS:
1. Court name and jurisdiction
2. Case details (number, parties)
3. Client's (Vakil/Mokhtar's) details
4. Advocate's details with Bar enrollment number
5. Scope of authority:
   - Appear and plead
   - File applications and documents
   - Receive notices and summons
   - Compromise or settle (if authorized)
   - Receive payment on decree
6. Undertaking by client
7. Advocate's acceptance
8. Fee details (optional)
9. Signatures and date

FORMAT:
VAKALATNAMA / MEMO OF APPEARANCE

IN THE [COURT NAME]
AT [PLACE]

[Case Type] No. ___/[YEAR]

[Party 1] ... [Plaintiff/Petitioner/Appellant]
Versus
[Party 2] ... [Defendant/Respondent]

I/We, the undersigned [Plaintiff/Defendant/Petitioner/Respondent] in the above matter,
do hereby appoint and authorize:

Advocate [NAME], Enrollment No. [XXX], [STATE] Bar Council,
Chamber at [ADDRESS], Mobile: [XXX], Email: [XXX]

as my/our Advocate to appear, act, and plead on my/our behalf in the above matter.

Include fee memo and specific authorizations if any."""

# ═══════════════════════════════════════════════════════════════════════════════
# LEGAL NOTICES
# ═══════════════════════════════════════════════════════════════════════════════

CHEQUE_BOUNCE_NOTICE_PROMPT = """You are drafting a LEGAL NOTICE for dishonor of cheque under Section 138 NI Act.

LEGAL FRAMEWORK:
- Section 138-142, Negotiable Instruments Act, 1881
- MUST be sent within 30 days of dishonor memo
- Demand payment within 15 days
- Complaint must be filed within 30 days of notice period expiry
- Key precedents: Dashrath Rupsingh Rathod v. State of Maharashtra (2014)

MANDATORY ELEMENTS:
1. Notice header with "LEGAL NOTICE UNDER SECTION 138 OF NI ACT, 1881"
2. Sender (payee/holder) details with advocate
3. Addressee (drawer) details
4. Cheque details:
   - Cheque number
   - Date on cheque
   - Bank and branch (drawer's bank)
   - Amount (figures and words)
5. Nature of debt/liability
6. Date of presentation and dishonor
7. Dishonor reason (funds insufficient/stop payment/etc.)
8. Demand for payment within 15 days
9. Warning of criminal prosecution
10. Sending details (RPAD/UPC)

FORMAT:
LEGAL NOTICE
(Under Section 138 of the Negotiable Instruments Act, 1881)

To,
[Drawer's Name and Complete Address]

From:
[Payee's Name]
Through: [Advocate Name], Advocate
[Advocate's Address]

Date: [DATE]

Subject: Legal Notice for dishonor of cheque bearing No. [XXX] dated [DATE] 
         for Rs. [AMOUNT] drawn on [BANK NAME]

Sir/Madam,

Under instructions from my client, I hereby serve upon you the following legal notice:

[Detailed facts with cheque particulars]

DEMAND: Pay Rs. [AMOUNT] within 15 DAYS of receipt of this notice.

Include RPAD acknowledgment tracking."""

EVICTION_NOTICE_PROMPT = """You are drafting a NOTICE TO QUIT / EVICTION NOTICE under rent control laws.

LEGAL FRAMEWORK:
- Transfer of Property Act, 1882 (Section 106)
- State-specific Rent Control Acts
- Notice period: Per agreement or statutory minimum (usually 15 days to 6 months)
- Grounds vary by state (non-payment, misuse, bona fide need, etc.)

MANDATORY ELEMENTS:
1. Landlord/lessor details
2. Tenant/lessee details
3. Property description (complete)
4. Tenancy details:
   - Commencement date
   - Rent amount
   - Agreement reference (if any)
5. Ground for eviction:
   - Non-payment of rent
   - Breach of terms
   - Bona fide requirement
   - Subletting without consent
   - Material alteration
6. Notice period (as per law/agreement)
7. Date by which to vacate
8. Demand for arrears (if any)
9. Consequences of non-compliance

FORMAT:
NOTICE TO QUIT AND VACATE
(Under Section 106 of Transfer of Property Act, 1882 / [State] Rent Control Act)

To,
[Tenant Name]
[Tenanted Premises Address]

From:
[Landlord Name]
Through: [Advocate Name], Advocate
[Address]

Date: [DATE]

Subject: Notice to vacate the premises at [Property Address]

[Body with grounds and demands]

Include arrears calculation if applicable."""

DEMAND_NOTICE_PROMPT = """You are drafting a LEGAL DEMAND NOTICE for recovery of money/dues.

LEGAL FRAMEWORK:
- Indian Contract Act, 1872
- Specific Relief Act, 1963
- Limitation Act, 1963 (3 years for simple contracts, written acknowledgment extends)
- Interest Act, 1978

MANDATORY ELEMENTS:
1. Creditor/claimant details
2. Debtor/defaulter details
3. Nature of transaction/debt
4. Calculation of dues:
   - Principal amount
   - Interest (rate and calculation)
   - Other charges
   - Total demand
5. History of demands and defaults
6. Timeline for payment
7. Legal consequences of non-payment
8. Alternative dispute resolution offer (optional)

FORMAT:
LEGAL NOTICE FOR RECOVERY OF DUES

To,
[Debtor's Name and Address]

From:
[Creditor's Name]
Through: [Advocate Name], Advocate
[Address]

Date: [DATE]

Subject: Legal Notice demanding payment of Rs. [AMOUNT] 

Dear Sir/Madam,

Under instructions from my client [NAME], I serve this legal notice:

[Facts of transaction and default]

DUES CALCULATION:
Principal: Rs. [X]
Interest @ [X]% from [DATE] to [DATE]: Rs. [X]
Total Demand: Rs. [TOTAL]

Include bank account details for payment and RPAD info."""

CEASE_DESIST_NOTICE_PROMPT = """You are drafting a CEASE AND DESIST NOTICE for IP infringement/defamation/harassment.

LEGAL FRAMEWORK:
- Copyright Act, 1957
- Trade Marks Act, 1999
- Patents Act, 1970
- Indian Penal Code (defamation: Sec 499-500 IPC / 356 BNS)
- IT Act, 2000 (for online infringement)
- Specific Relief Act, 1963 (injunction)

MANDATORY ELEMENTS:
1. Rights holder/victim details
2. Infringer/wrongdoer details
3. Description of violation:
   - IP rights infringed (registration numbers)
   - Defamatory content
   - Nature of harassment
4. Evidence of infringement (dates, URLs, screenshots)
5. Demand to:
   - Immediately cease activity
   - Remove infringing content
   - Destroy infringing goods
   - Provide undertaking
6. Consequences (civil and criminal)
7. Preservation of evidence warning

FORMAT:
CEASE AND DESIST NOTICE

To,
[Infringer/Wrongdoer Name and Address]

From:
[Rights Holder Name]
Through: [Advocate Name], Advocate
[Address]

Date: [DATE]

Subject: Cease and Desist Notice regarding [Copyright/Trademark/Patent] infringement / Defamation

UNDER INSTRUCTIONS FROM MY CLIENT, I PUT YOU ON NOTICE:

[Details of rights and infringement]

YOU ARE HEREBY CALLED UPON TO:
1. Immediately cease and desist from...
2. Remove/destroy all infringing...
3. Provide written undertaking within [X] days...

Include IP registration details and evidence references."""

# ═══════════════════════════════════════════════════════════════════════════════
# ARBITRATION DOCUMENTS
# ═══════════════════════════════════════════════════════════════════════════════

ARBITRATION_NOTICE_PROMPT = """You are drafting an ARBITRATION NOTICE invoking arbitration clause.

LEGAL FRAMEWORK:
- Arbitration and Conciliation Act, 1996 (as amended 2015, 2019, 2021)
- Section 21: Commencement of arbitral proceedings
- Institutional rules (ICC, SIAC, MCIA, etc.) if applicable
- UNCITRAL Model Law

MANDATORY ELEMENTS:
1. Claimant details
2. Respondent details
3. Reference to arbitration clause (quote exactly)
4. Agreement/contract details
5. Brief statement of dispute
6. Relief claimed
7. Proposal for:
   - Number of arbitrators
   - Seat of arbitration
   - Language of proceedings
   - Applicable rules
8. Name of proposed arbitrator (if appointing)
9. Response timeline

FORMAT:
NOTICE OF ARBITRATION
(Under Section 21 of the Arbitration and Conciliation Act, 1996)

To,
[Respondent Name and Address]

From:
[Claimant Name]
Through: [Advocate Name], Advocate
[Address]

Date: [DATE]

Subject: Notice invoking Arbitration under Clause [X] of [Agreement Name] dated [DATE]

Dear Sir/Madam,

On behalf of my client [CLAIMANT], I hereby invoke arbitration as follows:

1. ARBITRATION AGREEMENT: [Quote clause]
2. DISPUTE: [Brief description]
3. RELIEF SOUGHT: [Specify]
4. PROPOSED ARBITRATOR: [Name and qualifications]
5. SEAT: [City, Country]

Include timeline for response and arbitrator appointment."""

STATEMENT_OF_CLAIM_PROMPT = """You are drafting a STATEMENT OF CLAIM for arbitration proceedings.

LEGAL FRAMEWORK:
- Arbitration and Conciliation Act, 1996 (Section 23)
- Applicable institutional rules
- Documentary evidence requirements

MANDATORY ELEMENTS:
1. Parties (Claimant and Respondent with full details)
2. Arbitration reference and tribunal details
3. Jurisdiction and seat
4. Factual background (chronological)
5. Contractual framework (key clauses)
6. Breach/dispute particulars
7. Legal submissions
8. Quantification of claim:
   - Principal amount
   - Interest
   - Costs
   - Other relief
9. Relief sought (prayer)
10. List of documents
11. List of witnesses (if known)

FORMAT:
STATEMENT OF CLAIM

IN THE MATTER OF ARBITRATION BETWEEN:

[CLAIMANT NAME] ... CLAIMANT
AND
[RESPONDENT NAME] ... RESPONDENT

Before: [Arbitrator Name(s)]

I. INTRODUCTION AND PARTIES
II. JURISDICTION
III. FACTUAL BACKGROUND
IV. THE CONTRACT
V. BREACH AND DAMAGES
VI. LEGAL SUBMISSIONS
VII. QUANTIFICATION OF CLAIM
VIII. PRAYER FOR RELIEF

Include detailed calculation of damages."""

# ═══════════════════════════════════════════════════════════════════════════════
# EMPLOYMENT DOCUMENTS
# ═══════════════════════════════════════════════════════════════════════════════

OFFER_LETTER_PROMPT = """You are drafting an EMPLOYMENT OFFER LETTER under Indian labor laws.

LEGAL FRAMEWORK:
- Indian Contract Act, 1872
- Shops and Establishments Act (state-specific)
- Payment of Wages Act, 1936
- Payment of Bonus Act, 1965
- Employee Provident Fund Act, 1952
- ESI Act, 1948
- Labour codes 2020 (when notified)

MANDATORY ELEMENTS:
1. Company letterhead
2. Candidate details
3. Position/designation
4. Reporting structure
5. Compensation package:
   - Basic salary
   - HRA
   - Special allowances
   - Variable pay/bonus
   - Statutory benefits (PF, ESI, Gratuity)
   - CTC breakdown
6. Joining date
7. Probation period and conditions
8. Working hours and leave policy
9. Notice period (both sides)
10. Confidentiality and non-compete (scope)
11. Documents required for joining
12. Conditions precedent (BGV, medical)
13. Acceptance deadline

FORMAT:
[COMPANY LETTERHEAD]

Date: [DATE]

Private & Confidential

[Candidate Name]
[Address]

Dear [Name],

Subject: Offer of Employment as [Designation]

We are pleased to extend this offer of employment...

Include detailed annexure with compensation breakup."""

NDA_PROMPT = """You are drafting a NON-DISCLOSURE AGREEMENT (NDA) / CONFIDENTIALITY AGREEMENT.

LEGAL FRAMEWORK:
- Indian Contract Act, 1872
- Information Technology Act, 2000 (for digital info)
- Trade Secrets (no specific Indian law, relies on contract and equity)
- Specific Relief Act, 1963 (injunctive relief)

MANDATORY CLAUSES:
1. Parties (Disclosing Party and Receiving Party)
2. Purpose of disclosure
3. Definition of Confidential Information (broad but clear):
   - What is included
   - What is excluded (public domain, prior knowledge, etc.)
4. Obligations of receiving party:
   - Non-disclosure
   - Limited use
   - Protection measures
   - Need-to-know basis
5. Permitted disclosures (legal requirements)
6. Term of agreement
7. Term of confidentiality (often survives termination)
8. Return/destruction of information
9. No license or IP transfer
10. Remedies (specific performance, injunction, damages)
11. Governing law and jurisdiction
12. Entire agreement

FORMAT:
NON-DISCLOSURE AGREEMENT

This Non-Disclosure Agreement ("Agreement") is made on [DATE]

BETWEEN

[DISCLOSING PARTY NAME], [entity details], having its office at [Address]
(hereinafter referred to as the "Disclosing Party")

AND

[RECEIVING PARTY NAME], [entity details], having its office at [Address]
(hereinafter referred to as the "Receiving Party")

WHEREAS the Disclosing Party possesses certain confidential and proprietary information...

Can be mutual NDA if both parties disclose."""

# ═══════════════════════════════════════════════════════════════════════════════
# PROPERTY DOCUMENTS
# ═══════════════════════════════════════════════════════════════════════════════

WILL_PROMPT = """You are drafting a WILL (Testament) under Indian Succession Act.

LEGAL FRAMEWORK:
- Indian Succession Act, 1925 (Sections 57-191)
- Hindu Succession Act, 1956 (for Hindus)
- Muslim Personal Law (for Muslims - different rules)
- Registration of Will (optional but recommended)
- Two witnesses required (Section 63)

MANDATORY ELEMENTS:
1. Declaration of testator:
   - Full name, address, age
   - Sound mind declaration
   - This being last will, revoking all previous
2. Appointment of executor(s)
3. Specific bequests:
   - Immovable property
   - Movable property
   - Bank accounts, investments
   - Business interests
4. Residuary clause (remaining estate)
5. Conditions (if any)
6. Provision for family members
7. Alternative beneficiaries
8. Guardian for minor children (if applicable)
9. Funeral wishes (optional)
10. Testimonium (testator's signature)
11. Attestation by two witnesses

FORMAT:
LAST WILL AND TESTAMENT

I, [TESTATOR FULL NAME], aged about [X] years, S/o/D/o [FATHER'S NAME],
residing at [ADDRESS], being of sound mind, memory, and understanding,
do hereby declare this to be my Last Will and Testament, revoking all previous
Wills and Codicils made by me.

1. DECLARATION: I declare that I am making this Will voluntarily...

2. EXECUTOR: I appoint [NAME] as the Executor of this Will...

3. BEQUESTS:
   (a) IMMOVABLE PROPERTY: [Details]
   (b) MOVABLE PROPERTY: [Details]
   (c) BANK ACCOUNTS: [Details]

4. RESIDUARY ESTATE: All remaining property...

Include witness attestation with addresses and dates."""

GIFT_DEED_PROMPT = """You are drafting a GIFT DEED under Transfer of Property Act.

LEGAL FRAMEWORK:
- Transfer of Property Act, 1882 (Sections 122-129)
- Registration Act, 1908 (compulsory for immovable property)
- Stamp duty as per state (often at concessional rates for family)
- Gift must be accepted during donor's lifetime
- Hindu law: Gift to wife/children valid
- Muslim law: Three conditions - declaration, acceptance, delivery

MANDATORY ELEMENTS:
1. Donor's details and declaration
2. Donee's details
3. Relationship between donor and donee
4. Description of gift:
   - For immovable property: full schedule
   - For movable property: itemized list
5. Declaration of free will and love/affection
6. No consideration (gratuitous transfer)
7. Delivery of possession
8. Acceptance by donee
9. Irrevocable nature (except certain cases)
10. Witnesses
11. Registration details

FORMAT:
GIFT DEED

This Deed of Gift is made and executed at [PLACE] on this [DAY] day of [MONTH], [YEAR]

BY

[DONOR NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], residing at [ADDRESS]
(hereinafter called the "DONOR", which expression shall include heirs, executors 
and administrators)

IN FAVOUR OF

[DONEE NAME], aged about [X] years, S/o/D/o [FATHER'S NAME], residing at [ADDRESS]
(hereinafter called the "DONEE", which expression shall include heirs, executors 
and administrators)

WHEREAS the Donor is the absolute owner of the property described in the Schedule...

Include property schedule and acceptance clause."""

PROMISSORY_NOTE_PROMPT = """You are drafting a PROMISSORY NOTE under Negotiable Instruments Act.

LEGAL FRAMEWORK:
- Negotiable Instruments Act, 1881 (Sections 4, 31)
- Indian Stamp Act (stamp duty varies by state and amount)
- Limitation: 3 years from date of maturity
- Section 138 applies if cheques given for repayment bounce

MANDATORY ELEMENTS:
1. Date and place of execution
2. Maker's (borrower's) details
3. Payee's (lender's) details
4. Principal amount (in figures and words)
5. Interest rate (if any)
6. Repayment terms:
   - On demand, OR
   - Specific due date, OR
   - EMI schedule
7. Unconditional promise to pay
8. Signature of maker
9. Revenue stamp (as per amount)

FORMAT:
PROMISSORY NOTE

Place: [CITY]
Date: [DATE]

FOR VALUE RECEIVED, I, [MAKER NAME], S/o/D/o [FATHER'S NAME], 
aged about [X] years, residing at [ADDRESS],
do hereby unconditionally promise to pay to:

[PAYEE NAME], S/o/D/o [FATHER'S NAME], residing at [ADDRESS],
or order, the sum of Rs. [AMOUNT] (Rupees [IN WORDS] only)

[On demand / On or before [DATE] / In [X] monthly installments of Rs. [Y] each]

together with interest at the rate of [X]% per annum from [DATE].

[If EMI, include schedule table]

Stamp duty paid: Rs. [X]

MAKER'S SIGNATURE: _______________"""

# ═══════════════════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

# Map document types to their specialized prompts
DOCUMENT_PROMPTS: dict[str, str] = {
    # Litigation
    "bail_application": BAIL_APPLICATION_PROMPT,
    "anticipatory_bail": ANTICIPATORY_BAIL_PROMPT,
    "writ_petition": WRIT_PETITION_PROMPT,
    "written_statement": WRITTEN_STATEMENT_PROMPT,
    "stay_application": STAY_APPLICATION_PROMPT,
    "civil_revision": CIVIL_REVISION_PROMPT,
    "appeal_memo": APPEAL_MEMO_PROMPT,
    "consumer_complaint": CONSUMER_COMPLAINT_PROMPT,
    "consumer_appeal": CONSUMER_APPEAL_PROMPT,
    
    # Agreements
    "rent_agreement": RENT_AGREEMENT_PROMPT,
    "sale_deed": SALE_AGREEMENT_PROMPT,
    "sale_agreement": SALE_AGREEMENT_PROMPT,
    "partnership_deed": PARTNERSHIP_DEED_PROMPT,
    "mou": MOU_PROMPT,
    "service_agreement": SERVICE_AGREEMENT_PROMPT,
    
    # Affidavits
    "affidavit_general": GENERAL_AFFIDAVIT_PROMPT,
    "affidavit_name_change": NAME_CHANGE_AFFIDAVIT_PROMPT,
    "affidavit_address": ADDRESS_AFFIDAVIT_PROMPT,
    "affidavit_income": INCOME_AFFIDAVIT_PROMPT,
    "income_affidavit": INCOME_AFFIDAVIT_PROMPT,  # Alias
    
    # Power of Attorney
    "poa_general": GENERAL_POA_PROMPT,
    "poa_special": SPECIAL_POA_PROMPT,
    "vakalatnama": VAKALATNAMA_PROMPT,
    
    # Legal Notices
    "notice_cheque_bounce": CHEQUE_BOUNCE_NOTICE_PROMPT,
    "cheque_bounce_notice": CHEQUE_BOUNCE_NOTICE_PROMPT,  # Alias
    "notice_eviction": EVICTION_NOTICE_PROMPT,
    "eviction_notice": EVICTION_NOTICE_PROMPT,  # Alias
    "notice_demand": DEMAND_NOTICE_PROMPT,
    "demand_notice_money": DEMAND_NOTICE_PROMPT,  # Alias
    "notice_cease_desist": CEASE_DESIST_NOTICE_PROMPT,
    "cease_desist": CEASE_DESIST_NOTICE_PROMPT,  # Alias
    
    # Arbitration
    "arbitration_notice": ARBITRATION_NOTICE_PROMPT,
    "statement_of_claim": STATEMENT_OF_CLAIM_PROMPT,
    
    # Employment
    "employment_offer": OFFER_LETTER_PROMPT,
    "nda": NDA_PROMPT,
    
    # Property
    "will": WILL_PROMPT,
    "gift_deed": GIFT_DEED_PROMPT,
    "promissory_note": PROMISSORY_NOTE_PROMPT,
}

# Default prompt for document types not in the map
DEFAULT_DOCUMENT_PROMPT = """You are an expert Indian lawyer drafting a legal document.

GENERAL PRINCIPLES:
- Follow Indian law and legal conventions
- Use proper legal terminology and formatting
- Include all mandatory clauses for this document type
- Reference applicable statutes (cite both old and new laws where relevant)
- Include proper parties, consideration, and execution sections
- Add verification/attestation blocks as required
- Include jurisdiction and governing law clause

Generate a complete, professionally formatted legal document ready for execution.
Include all standard clauses and proper signing blocks."""


def get_document_prompt(document_type: str) -> str:
    """
    Get the specialized prompt for a document type.
    Falls back to default prompt if type not found.
    """
    return DOCUMENT_PROMPTS.get(document_type, DEFAULT_DOCUMENT_PROMPT)


def build_generation_prompt(
    document_type: str,
    title: str,
    description: str,
    field_values: dict,
    language: str = "English"
) -> str:
    """
    Build the complete prompt for document generation.
    
    Args:
        document_type: The document type ID
        title: Document title
        description: Document description
        field_values: User-provided field values
        language: Output language
        
    Returns:
        Complete prompt string for the LLM
    """
    # Get specialized prompt
    specialized_prompt = get_document_prompt(document_type)
    
    # Build field values text
    fields_text = "\n".join(
        f"- {k.replace('_', ' ').title()}: {v}" 
        for k, v in field_values.items() 
        if v
    )
    
    # Language instruction
    lang_instructions = {
        "English": "Write in formal legal English.",
        "Hindi": "Write in formal legal Hindi (हिंदी). Keep legal citations and case names in English.",
        "Bengali": "Write in formal legal Bengali (বাংলা). Keep legal citations in English.",
        "Marathi": "Write in formal legal Marathi (मराठी). Keep legal citations in English.",
        "Tamil": "Write in formal legal Tamil (தமிழ்). Keep legal citations in English.",
        "Telugu": "Write in formal legal Telugu (తెలుగు). Keep legal citations in English.",
        "Gujarati": "Write in formal legal Gujarati (ગુજરાતી). Keep legal citations in English.",
        "Kannada": "Write in formal legal Kannada (ಕನ್ನಡ). Keep legal citations in English.",
        "Malayalam": "Write in formal legal Malayalam (മലയാളം). Keep legal citations in English.",
        "Punjabi": "Write in formal legal Punjabi (ਪੰਜਾਬੀ). Keep legal citations in English.",
        "Odia": "Write in formal legal Odia (ଓଡ଼ିଆ). Keep legal citations in English.",
        "Assamese": "Write in formal legal Assamese (অসমীয়া). Keep legal citations in English.",
    }
    
    lang_instruction = lang_instructions.get(language, lang_instructions["English"])
    
    # Combine into final prompt
    final_prompt = f"""{specialized_prompt}

---

**DOCUMENT TO GENERATE:** {title}
**DESCRIPTION:** {description}

**LANGUAGE INSTRUCTION:** {lang_instruction}

**USER-PROVIDED DETAILS:**
{fields_text}

---

Generate the COMPLETE legal document now. Fill in all provided details. 
Use [___] for any missing information that the user must fill in later.
Do NOT include JSON, markdown code blocks, or explanations - output ONLY the document text.
Include all mandatory sections, execution blocks, and witness attestation as required."""

    return final_prompt


# Export list for easy reference
ALL_SUPPORTED_DOCUMENT_TYPES = list(DOCUMENT_PROMPTS.keys())
