"""
Test script: Send ALL 7 email template types to a test address.
Usage:  python test_all_emails.py
"""

import sys, os, time, logging

sys.path.insert(0, os.path.dirname(__file__))
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

from app.utils.email_utils import send_email_sync
from app.utils.email_template import render_email
from app.config import settings

TO = "vaibhavkdd@gmail.com"
DELAY = 2  # seconds between sends to avoid rate-limiting


def send(label, subject, template_html, template_txt, ctx):
    print(f"\n{'='*60}")
    print(f"  Sending: {label}")
    print(f"  Subject: {subject}")
    print(f"{'='*60}")
    html = render_email(template_html, **ctx)
    txt  = render_email(template_txt, **ctx)
    send_email_sync(TO, subject, txt, html)
    print(f"  -> DONE ({label})")
    time.sleep(DELAY)


# ── 1. OTP Email ──
send(
    "OTP Email",
    "Your RTI Mitra Verification Code: 847293",
    "otp.html", "otp.txt",
    {"action": "sign in to", "otp_code": "847293"},
)

# ── 2. Welcome Email ──
send(
    "Welcome Email",
    "Welcome to RTI Mitra, Vaibhav! Your RTI Journey Starts Here",
    "welcome.html", "welcome.txt",
    {"first_name": "Vaibhav"},
)

# ── 3. RTI Filing Email (to PIO) ──
send(
    "RTI Filing Email",
    "RTI Application under Section 6(1) of RTI Act, 2005 - RTI-2026-TEST-001",
    "rti_filing.html", "rti_filing.txt",
    {
        "application_number": "RTI-2026-TEST-001",
        "applicant_name": "Vaibhav Kumar",
        "draft_content": (
            "Subject: Information regarding road construction project\n\n"
            "1. Please provide the total budget allocated for the road construction "
            "project on NH-48 between Sector 14 and Sector 21, Gurugram, Haryana.\n\n"
            "2. Please provide copies of all contracts awarded for the said project.\n\n"
            "3. What is the expected date of completion?\n\n"
            "4. How much of the allocated budget has been spent as of date?\n\n"
            "5. Please provide details of any delays and reasons thereof."
        ),
    },
)

# ── 4. Reminder Email (30-day / blue) ──
send(
    "Reminder Email (30-day)",
    "RTI Response Due Today - RTI-2026-TEST-001",
    "reminder.html", "reminder.txt",
    {
        "headline": "Response Deadline Reached",
        "urgency": "blue",
        "application_number": "RTI-2026-TEST-001",
        "days_since_filing": 30,
        "user_name": "Vaibhav",
        "body": (
            "The 30-day statutory deadline for the PIO to respond to your RTI application "
            "(RTI-2026-TEST-001) to Public Works Department has been reached.\n\n"
            "If you haven't received a response, you are now eligible to file a First Appeal "
            "under Section 19(1) of the RTI Act, 2005."
        ),
    },
)

# ── 5. Reminder Email (60-day / red) ──
send(
    "Reminder Email (60-day)",
    "Appeal Deadline Approaching - RTI-2026-TEST-001",
    "reminder.html", "reminder.txt",
    {
        "headline": "Appeal Deadline Approaching",
        "urgency": "red",
        "application_number": "RTI-2026-TEST-001",
        "days_since_filing": 60,
        "user_name": "Vaibhav",
        "body": (
            "It has been 60 days since your RTI application (RTI-2026-TEST-001) to "
            "Public Works Department was filed.\n\n"
            "This is the last date to file a First Appeal under Section 19(1) of the RTI Act, 2005. "
            "After this, your right to a First Appeal may lapse."
        ),
    },
)

# ── 6. Filing Assistance Email (admin notification) ──
send(
    "Filing Assistance Email",
    "Filing Assistance Requested - RTI-2026-TEST-001",
    "filing_assistance.html", "filing_assistance.txt",
    {
        "user_full_name": "Vaibhav Kumar",
        "user_email": "vaibhavkdd@gmail.com",
        "application_number": "RTI-2026-TEST-001",
        "department": "Public Works Department",
        "state": "Haryana",
        "district": "Gurugram",
        "pio_email": "pio-pwd@haryana.gov.in",
        "review_draft": "Yes",
        "notes": "Please review the draft before filing. Urgent matter regarding road safety.",
    },
)

# ── 7. Contact Enquiry Emails (new_enquiry + ack) ──
enquiry = {
    "name": "Vaibhav Kumar",
    "email": "vaibhavkdd@gmail.com",
    "phone": "+91-98765-43210",
    "organisation": "Test NGO Foundation",
    "org_type": "NGO",
    "org_size": "11-50",
    "services": ["Bulk RTI Filing", "API Integration", "Training"],
    "budget": "Rs 10,000 - 50,000",
    "preferred_contact": "Email",
    "message": "We are an NGO working on government accountability in rural Haryana. "
               "We'd like to explore bulk RTI filing for 200+ applications per month.",
    "created_at": "2026-02-22T14:30:00",
}

print(f"\n{'='*60}")
print(f"  Sending: New Enquiry (admin notification)")
print(f"{'='*60}")
html = render_email("new_enquiry.html", settings=settings, enquiry=enquiry)
txt  = render_email("new_enquiry.txt", settings=settings, enquiry=enquiry)
send_email_sync(TO, f"New enquiry from {enquiry['name']} ({enquiry['organisation']})", txt, html)
print(f"  -> DONE (New Enquiry)")
time.sleep(DELAY)

print(f"\n{'='*60}")
print(f"  Sending: Enquiry Acknowledgement")
print(f"{'='*60}")
html = render_email("ack.html", settings=settings, enquiry=enquiry)
txt  = render_email("ack.txt", settings=settings, enquiry=enquiry)
send_email_sync(TO, "We received your enquiry - RTI Mitra", txt, html)
print(f"  -> DONE (Enquiry Ack)")

print(f"\n\n{'*'*60}")
print(f"  ALL 8 EMAILS SENT to {TO}")
print(f"  (7 template types, 2 reminder variants)")
print(f"{'*'*60}")
