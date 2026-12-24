"""Idempotent seed of reference & configuration data.

Contains ONLY definitional data (states, categories, quotas, exams, courses, syllabus chapter names),
the official-source registry (URLs of official portals; nothing collected yet), roles/permissions,
integration registry, notification templates and default business configuration.
It never creates colleges, cutoffs, seats, fees, ranks or any other admission facts.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import DEFAULT_ROLES
from app.models import (
    AITool,
    Category,
    Chapter,
    CounsellingAuthority,
    Course,
    DataSource,
    Exam,
    Faq,
    Integration,
    NotificationTemplate,
    Plan,
    Quota,
    Role,
    SiteSetting,
    State,
    Subject,
)
from app.services.ai.tools import TOOLS

STATES = [  # (code, name, kind, GST state code)
    ("AN", "Andaman and Nicobar Islands", "ut", "35"), ("AP", "Andhra Pradesh", "state", "37"), ("AR", "Arunachal Pradesh", "state", "12"),
    ("AS", "Assam", "state", "18"), ("BR", "Bihar", "state", "10"), ("CH", "Chandigarh", "ut", "04"), ("CG", "Chhattisgarh", "state", "22"),
    ("DH", "Dadra and Nagar Haveli and Daman and Diu", "ut", "26"), ("DL", "Delhi", "ut", "07"), ("GA", "Goa", "state", "30"),
    ("GJ", "Gujarat", "state", "24"), ("HR", "Haryana", "state", "06"), ("HP", "Himachal Pradesh", "state", "02"), ("JK", "Jammu and Kashmir", "ut", "01"),
    ("JH", "Jharkhand", "state", "20"), ("KA", "Karnataka", "state", "29"), ("KL", "Kerala", "state", "32"), ("LA", "Ladakh", "ut", "38"),
    ("LD", "Lakshadweep", "ut", "31"), ("MP", "Madhya Pradesh", "state", "23"), ("MH", "Maharashtra", "state", "27"), ("MN", "Manipur", "state", "14"),
    ("ML", "Meghalaya", "state", "17"), ("MZ", "Mizoram", "state", "15"), ("NL", "Nagaland", "state", "13"), ("OD", "Odisha", "state", "21"),
    ("PY", "Puducherry", "ut", "34"), ("PB", "Punjab", "state", "03"), ("RJ", "Rajasthan", "state", "08"), ("SK", "Sikkim", "state", "11"),
    ("TN", "Tamil Nadu", "state", "33"), ("TS", "Telangana", "state", "36"), ("TR", "Tripura", "state", "16"), ("UP", "Uttar Pradesh", "state", "09"),
    ("UK", "Uttarakhand", "state", "05"), ("WB", "West Bengal", "state", "19"),
]

CATEGORIES = [("GEN", "General / Unreserved (Open)", "GEN"), ("OBC", "OBC (Non-Creamy Layer)", "OBC"), ("SC", "Scheduled Caste", "SC"),
              ("ST", "Scheduled Tribe", "ST"), ("EWS", "Economically Weaker Section", "EWS")]

# State reservation lists. Codes and names follow the labels printed in each state's official allotment lists; base_category
# is the nearest central category, used only for grouping and qualifying-percentile lookups. A state category is matched
# only when a student selects it explicitly (it never widens a central OBC/SC choice).
STATE_CATEGORIES = [  # (code, name, base_category)
    ("HR_BCA", "Haryana Backward Classes Block A (BCA)", "OBC"), ("HR_BCB", "Haryana Backward Classes Block B (BCB)", "OBC"),
    ("HR_DSC", "Haryana Deprived Scheduled Castes (SC_DEPRIVED)", "SC"),
    ("BR_BC", "Bihar Backward Class (BC)", "OBC"), ("BR_EBC", "Bihar Extremely Backward Class (EBC)", "OBC"),
    ("BR_RCG", "Bihar RCG (code as printed by BCECE)", "OBC"),
    ("RJ_MBC", "Rajasthan More Backward Classes (MBC)", "OBC"),
    ("RJ_SA", "Rajasthan Scheduled Area (TSP) Scheduled Tribe seats (SA)", "ST"),
    ("WB_OBCA", "West Bengal OBC-A (Non-Creamy Layer)", "OBC"), ("WB_OBCB", "West Bengal OBC-B (Non-Creamy Layer)", "OBC"),
    ("WB_OBC", "West Bengal OBC (Non-Creamy Layer), single state list used from 2026", "OBC"),
    ("MH_SEBC", "Maharashtra Socially & Educationally Backward Class (SEBC)", "GEN"),
    ("MH_VJA", "Maharashtra Vimukta Jati (VJ / DT-A)", "OBC"), ("MH_NTB", "Maharashtra Nomadic Tribe B (NT-1)", "OBC"),
    ("MH_NTC", "Maharashtra Nomadic Tribe C (NT-2)", "OBC"), ("MH_NTD", "Maharashtra Nomadic Tribe D (NT-3)", "OBC"),
    ("GJ_SEBC", "Gujarat Socially & Educationally Backward Class (SEBC)", "OBC"),
    ("TS_BCA", "Telangana Backward Classes Group A (BC-A)", "OBC"), ("TS_BCB", "Telangana Backward Classes Group B (BC-B)", "OBC"),
    ("TS_BCC", "Telangana Backward Classes Group C (BC-C)", "OBC"), ("TS_BCD", "Telangana Backward Classes Group D (BC-D)", "OBC"),
    ("TS_BCE", "Telangana Backward Classes Group E (BC-E)", "OBC"),
    ("TS_SC1", "Telangana Scheduled Castes Group I (SC sub-classification, 2025 onwards)", "SC"),
    ("TS_SC2", "Telangana Scheduled Castes Group II (SC sub-classification, 2025 onwards)", "SC"),
    ("TS_SC3", "Telangana Scheduled Castes Group III (SC sub-classification, 2025 onwards)", "SC"),
    ("AP_BCA", "Andhra Pradesh Backward Classes Group A (BC-A)", "OBC"),
    ("AP_BCB", "Andhra Pradesh Backward Classes Group B (BC-B)", "OBC"),
    ("AP_BCC", "Andhra Pradesh Backward Classes Group C (BC-C)", "OBC"),
    ("AP_BCD", "Andhra Pradesh Backward Classes Group D (BC-D)", "OBC"),
    ("AP_BCE", "Andhra Pradesh Backward Classes Group E (BC-E)", "OBC"),
    ("PY_MBC", "Puducherry Most Backward Classes (MBC)", "OBC"),
    ("PY_EBC", "Puducherry Extremely Backward Classes (EBC)", "OBC"),
    ("PY_BCM", "Puducherry Backward Class Muslims (BCM)", "OBC"),
    ("PY_BT", "Puducherry Backward Tribes (BT)", "OBC"),
    ("AP_SC1", "Andhra Pradesh SC Group I (SC sub-classification, 2025 onwards)", "SC"),
    ("AP_SC2", "Andhra Pradesh SC Group II (SC sub-classification, 2025 onwards)", "SC"),
    ("AP_SC3", "Andhra Pradesh SC Group III (SC sub-classification, 2025 onwards)", "SC"),
    ("TN_BCM", "Tamil Nadu Backward Class Muslims (BCM)", "OBC"),
    ("TN_MBC", "Tamil Nadu Most Backward Classes & Denotified Communities (MBC & DNC)", "OBC"),
    ("TN_SCA", "Tamil Nadu Scheduled Caste Arunthathiyars (SCA)", "SC"),
    ("OD_SEBC", "Odisha Socially & Educationally Backward Class (SEBC)", "OBC"),
]

# State counselling authorities whose documents have been imported. Add others in Admin as their data arrives.
STATE_AUTHORITIES = [  # (code, name, state, website)
    ("HR_UHSR", "Pt. B.D. Sharma University of Health Sciences, Rohtak (Haryana UG counselling)", "HR", "https://uhsr.ac.in"),
    ("BR_BCECE", "Bihar Combined Entrance Competitive Examination Board (UGMAC)", "BR", "https://bceceboard.bihar.gov.in"),
    ("MP_DME", "Directorate of Medical Education, Madhya Pradesh (MP state combined counselling)", "MP", "https://dme.mponline.gov.in"),
    ("RJ_NEETUG", "NEET UG Medical & Dental Admission/Counselling Board, Rajasthan", "RJ", "https://ug.neetrajasthan.com"),
    ("WB_MCC", "West Bengal Medical Counselling Committee", "WB", "https://wbmcc.nic.in"),
    ("MH_CET", "State Common Entrance Test Cell, Maharashtra (NEET-UG MBBS/BDS CAP)", "MH", "https://cetcell.mahacet.org"),
    ("GJ_ACPUGMEC", "Admission Committee for Professional UG Medical Educational Courses, Gandhinagar (Gujarat)", "GJ",
     "https://medadmgujarat.org"),
    ("TS_KNRUHS", "Kaloji Narayana Rao University of Health Sciences (KNRUHS), Warangal (MBBS/BDS)", "TS",
     "https://knruhs.telangana.gov.in"),
    ("CG_DME", "Directorate of Medical Education, Chhattisgarh (CG NEET-UG MBBS/BDS counselling)", "CG",
     "https://cgdme.in"),
    ("AP_NTRUHS", "Dr. N.T.R. University of Health Sciences, Vijayawada (Andhra Pradesh MBBS/BDS)", "AP",
     "https://drntr.uhsap.in"),
    ("HP_AMRU", "Atal Medical and Research University, Himachal Pradesh (MBBS/BDS state counselling)", "HP",
     "https://amruhp.ac.in"),
    ("PY_CENTAC", "Centralised Admission Committee (CENTAC), Puducherry (UG NEET counselling)", "PY",
     "https://centacpuducherry.in"),
    ("UK_HNBUMU", "Hemwati Nandan Bahuguna Uttarakhand Medical Education University (UK NEET-UG counselling)", "UK",
     "https://hnbumu.ac.in"),
    ("TN_DME", "Selection Committee, Directorate of Medical Education, Tamil Nadu (MBBS/BDS counselling)", "TN",
     "https://tnmedicalselection.net"),
    ("OD_OJEE", "Odisha Joint Entrance Examination (OJEE) Committee, Bhubaneswar (MBBS/BDS state quota)", "OD",
     "https://ojee.nic.in"),
]

QUOTAS = [
    ("AIQ", "All India Quota", False, "Seats in government colleges filled through central counselling."),
    ("SQ", "State Quota", True, "Seats reserved for candidates meeting the state's domicile rules."),
    ("DEEMED", "Deemed University", False, None), ("CENTRAL", "Central Universities / Institutions", False, None),
    ("AIIMS", "AIIMS", False, None), ("JIPMER", "JIPMER", False, None), ("ESIC_IP", "ESIC Insured Persons", False, None),
    ("AFMC", "Armed Forces Medical College", False, None), ("MGMT", "Management / Private", False, None), ("NRI", "NRI", False, None),
    ("MINORITY", "Minority", False, None),
    ("MGMT_LOCAL", "Management (state local / domicile candidates only)", True,
     "Private-college management seats kept for the state's local candidates, e.g. Telangana B-category local seats."),
    ("OPEN_STATE", "State Open (non-domicile eligible)", False, None),
    ("SQ_AU", "State Quota - Andhra University local area (Andhra Pradesh)", True,
     "Andhra Pradesh competent-authority seats for local candidates of the Andhra University region."),
    ("SQ_SVU", "State Quota - Sri Venkateswara University local area (Andhra Pradesh)", True,
     "Andhra Pradesh competent-authority seats for local candidates of the Sri Venkateswara University region."),
    ("INTERNAL", "Institution-internal quota", False,
     "Seats for the institution's own students or local domicile (DU, IP University, AMU, BHU, Jamia, JIPMER/Puducherry)."),
    ("CW", "Children/Widows of Armed Forces personnel", False, "Needs a CW priority certificate from the Kendriya Sainik Board."),
]

EXAMS = [
    ("NEET_UG", "NEET (UG)", "medical", "National Testing Agency", 720, "marks"),
    ("NEET_PG", "NEET (PG)", "medical", "National Board of Examinations in Medical Sciences", None, "marks"),
    ("INI_CET", "INI-CET", "medical", "AIIMS New Delhi", None, "percentile"),
    ("NEET_MDS", "NEET (MDS)", "dental", "National Board of Examinations in Medical Sciences", None, "marks"),
    ("JEE_MAIN", "JEE Main", "engineering", "National Testing Agency", None, "percentile"),
    ("JEE_ADV", "JEE Advanced", "engineering", "IITs (organising institute)", None, "marks"),
    ("CAT", "CAT", "management", "IIMs (organising institute)", None, "percentile"),
]

COURSES = [
    ("MBBS", "MBBS", "UG", "medical", "NEET_UG", 5.5), ("BDS", "BDS", "UG", "dental", "NEET_UG", 5),
    ("BAMS", "BAMS (Ayurveda)", "UG", "ayush", "NEET_UG", 5.5), ("BHMS", "BHMS (Homoeopathy)", "UG", "ayush", "NEET_UG", 5.5),
    ("BUMS", "BUMS (Unani)", "UG", "ayush", "NEET_UG", 5.5), ("BSMS", "BSMS (Siddha)", "UG", "ayush", "NEET_UG", 5.5),
    ("BNYS", "BNYS (Naturopathy & Yoga)", "UG", "ayush", "NEET_UG", 5.5), ("BSC_NURSING", "B.Sc Nursing", "UG", "nursing", "NEET_UG", 4),
    ("BVSC", "B.V.Sc & A.H.", "UG", "veterinary", "NEET_UG", 5.5), ("MD_MS", "MD / MS", "PG", "medical", "NEET_PG", 3),
    ("MDS", "MDS", "PG", "dental", "NEET_MDS", 3), ("BTECH", "B.Tech / B.E.", "UG", "engineering", "JEE_MAIN", 4),
    ("MBA", "MBA / PGDM", "PG", "management", "CAT", 2),
]

NCERT = {  # Rationalised NCERT chapter lists (Class 11, Class 12). Editable by the academic team.
    "PHY": ([
        "Units and Measurements", "Motion in a Straight Line", "Motion in a Plane", "Laws of Motion", "Work, Energy and Power",
        "System of Particles and Rotational Motion", "Gravitation", "Mechanical Properties of Solids", "Mechanical Properties of Fluids",
        "Thermal Properties of Matter", "Thermodynamics", "Kinetic Theory", "Oscillations", "Waves"], [
        "Electric Charges and Fields", "Electrostatic Potential and Capacitance", "Current Electricity", "Moving Charges and Magnetism",
        "Magnetism and Matter", "Electromagnetic Induction", "Alternating Current", "Electromagnetic Waves", "Ray Optics and Optical Instruments",
        "Wave Optics", "Dual Nature of Radiation and Matter", "Atoms", "Nuclei", "Semiconductor Electronics"]),
    "CHE": ([
        "Some Basic Concepts of Chemistry", "Structure of Atom", "Classification of Elements and Periodicity in Properties",
        "Chemical Bonding and Molecular Structure", "Thermodynamics (Chemistry)", "Equilibrium", "Redox Reactions",
        "Organic Chemistry: Some Basic Principles and Techniques", "Hydrocarbons"], [
        "Solutions", "Electrochemistry", "Chemical Kinetics", "The d- and f-Block Elements", "Coordination Compounds", "Haloalkanes and Haloarenes",
        "Alcohols, Phenols and Ethers", "Aldehydes, Ketones and Carboxylic Acids", "Amines", "Biomolecules (Chemistry)"]),
    "BIO": ([
        "The Living World", "Biological Classification", "Plant Kingdom", "Animal Kingdom", "Morphology of Flowering Plants",
        "Anatomy of Flowering Plants", "Structural Organisation in Animals", "Cell: The Unit of Life", "Biomolecules", "Cell Cycle and Cell Division",
        "Photosynthesis in Higher Plants", "Respiration in Plants", "Plant Growth and Development", "Breathing and Exchange of Gases",
        "Body Fluids and Circulation", "Excretory Products and their Elimination", "Locomotion and Movement", "Neural Control and Coordination",
        "Chemical Coordination and Integration"], [
        "Sexual Reproduction in Flowering Plants", "Human Reproduction", "Reproductive Health", "Principles of Inheritance and Variation",
        "Molecular Basis of Inheritance", "Evolution", "Human Health and Disease", "Microbes in Human Welfare", "Biotechnology: Principles and Processes",
        "Biotechnology and its Applications", "Organisms and Populations", "Ecosystem", "Biodiversity and Conservation"]),
}

SOURCES = [  # official portals; monitoring is off until a data admin enables it
    ("NTA — NEET (UG)", None, "https://neet.nta.nic.in", "Results, qualifying percentiles, information bulletins."),
    ("Medical Counselling Committee (MCC)", "MCC", "https://mcc.nic.in", "AIQ / deemed / central counselling: schedules, seat matrix, allotment results."),
    ("National Medical Commission (NMC)", None, "https://www.nmc.org.in", "List of recognised medical colleges and intake."),
    ("NBEMS", None, "https://natboard.edu.in", "NEET PG / MDS examinations."),
    ("AIIMS Examinations", None, "https://www.aiimsexams.ac.in", "INI-CET."),
    ("Ministry of Ayush — AACCC", None, "https://aaccc.gov.in", "AYUSH counselling."),
    ("JoSAA", None, "https://josaa.nic.in", "Engineering (IIT/NIT) counselling."),
    ("UHSR Rohtak — Haryana UG counselling", "HR_UHSR", "https://uhsr.ac.in", "Haryana state-quota MBBS/BDS allotment lists."),
    ("BCECE Board — Bihar UGMAC", "BR_BCECE", "https://bceceboard.bihar.gov.in", "Bihar UGMAC MBBS/BDS/BVSc allotment and admitted lists."),
]

PLAN_ENTITLEMENTS = {
    "free": {"ai_questions_per_day": 5, "saved_colleges_max": 10, "compare_max": 2, "cutoff_years": 2, "admission_analysis": False,
             "choice_simulator": False, "document_ai": False, "counselling_tracker": True, "mock_tests": False, "priority_support": False},
    "starter": {"ai_questions_per_day": 20, "saved_colleges_max": 50, "compare_max": 4, "cutoff_years": 5},
    "pro": {"ai_questions_per_day": 50, "saved_colleges_max": 200, "compare_max": 6, "cutoff_years": 10, "admission_analysis": True, "document_ai": True, "mock_tests": True},
    "premium": {"ai_questions_per_day": 150, "saved_colleges_max": -1, "compare_max": 10, "cutoff_years": -1, "admission_analysis": True,
                "choice_simulator": True, "document_ai": True, "mock_tests": True, "priority_support": True},
    "expert": {"ai_questions_per_day": -1, "saved_colleges_max": -1, "compare_max": 10, "cutoff_years": -1, "admission_analysis": True,
               "choice_simulator": True, "document_ai": True, "mock_tests": True, "priority_support": True, "mentor_sessions_included": 3},
}
# Default prices are business configuration (editable in Admin → Plans), not data facts. Review before launch.
PLANS = [
    ("free", "Free", "subscription", 0, 0, None, True, ["Basic rank estimate", "College search", "2 years of cutoffs", "5 AI questions/day", "Counselling tracker"]),
    ("starter", "Starter", "subscription", 1, 99900, 365, True, ["Everything in Free", "5 years of cutoff history", "Compare up to 4 colleges", "20 AI questions/day"]),
    ("pro", "Pro", "subscription", 2, 299900, 365, True, ["Everything in Starter", "Detailed admission analysis", "Document AI checks", "Mock tests", "10 years of cutoffs"]),
    ("premium", "Premium", "subscription", 3, 599900, 365, True, ["Everything in Pro", "Choice-filling simulator & scenarios", "Full cutoff history", "Priority support"]),
    ("expert", "Expert", "subscription", 4, 1499900, 365, True, ["Everything in Premium", "3 human mentor sessions", "Expert document & choice review", "Unlimited AI"]),
    ("rank_report", "Detailed rank report", "one_time", 1, 19900, 30, True, ["Rank range with year-wise evidence", "Downloadable report"]),
    ("doc_review", "Expert document review", "one_time", 2, 49900, 60, True, ["Human review of your counselling documents"]),
    ("institution", "Institutional licence", "institutional", 3, 0, 365, False, ["Contract-based pricing for coaching institutes and schools"]),
]

TEMPLATES = [
    ("deadline_reminder", "in_app", "Deadline: {event}", "{event} closes on {deadline} (official schedule)."),
    ("deadline_reminder", "email", "Reminder: {event} closes {deadline}", "Hi {name},\n\n{event} closes on {deadline} according to the official schedule.\nCheck your counselling tracker for next steps."),
    ("deadline_reminder", "sms", None, "{event} closes {deadline}. Check your PraveshIQ counselling tracker."),
    ("document_processed", "in_app", "Document checked", "{doc}: {status}"),
    ("document_reviewed", "email", "Document review update", "Hi {name},\n\nYour document {doc} is now: {status}."),
    ("ticket_reply", "email", "Reply on: {subject}", "Hi {name},\n\nOur support team replied to your ticket '{subject}'. Sign in to view it."),
]

FAQS = [
    ("product", "How does the rank predictor work?", "It interpolates published historical marks-versus-rank data for each year, normalises by the number of "
     "candidates who appeared, and shows a range with a confidence level. It is a statistical estimate, not an official rank, and it does not "
     "extrapolate beyond the published data."),
    ("product", "Are the college cutoffs official?", "Every cutoff shown links to the official document it was taken from (for example an allotment "
     "result PDF), with the year, round, quota and category. Records are reviewed before they are published. Missing years are shown as missing."),
    ("product", "Does PraveshIQ submit my choices or guarantee admission?", "No. We help you plan and validate your choice list, but you must fill and "
     "lock choices yourself on the official counselling portal. Historical comparisons are not admission guarantees."),
    ("privacy", "Who can see my documents?", "Only you, and reviewers you are assigned to for verification. Parents see only what you approve, and "
     "mentors see only documents you choose to share. You can export or delete your data from Settings → Privacy."),
    ("payments", "What is the refund policy?", "You can request a refund within the refund window shown on the Refund Policy page. Refunds are reviewed "
     "by our finance team and returned to the original payment method."),
]

INTEGRATIONS = [
    ("razorpay", "Razorpay", "Online payments (UPI, cards, netbanking), refunds, webhooks", "Razorpay", "https://razorpay.com/docs/api/",
     ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"]),
    ("anthropic", "Claude (Anthropic)", "AI mentor language model", "Anthropic", "https://docs.anthropic.com", ["ANTHROPIC_API_KEY"]),
    ("smtp", "Email (SMTP)", "Transactional email and OTP", "Any SMTP provider (SES, SendGrid, Postmark)", None, ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM"]),
    ("sms", "SMS", "OTP and alerts (DLT-registered templates required in India)", "MSG91 or Twilio", "https://docs.msg91.com",
     ["SMS_PROVIDER", "MSG91_AUTH_KEY", "MSG91_OTP_TEMPLATE_ID", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"]),
    ("whatsapp", "WhatsApp Cloud API", "Consent-based alerts with approved templates", "Meta", "https://developers.facebook.com/docs/whatsapp/cloud-api",
     ["WHATSAPP_PROVIDER", "WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID"]),
    ("fcm", "Push notifications", "Android/iOS push via Firebase Cloud Messaging", "Google Firebase", "https://firebase.google.com/docs/cloud-messaging",
     ["FCM_PROJECT_ID", "FCM_SERVICE_ACCOUNT_JSON"]),
    ("s3", "Object storage", "Documents, imports, archives", "S3-compatible", None, ["STORAGE_BACKEND", "S3_BUCKET", "S3_REGION", "S3_ENDPOINT_URL"]),
    ("sentry", "Error monitoring", "Exception tracking", "Sentry", "https://docs.sentry.io", ["SENTRY_DSN"]),
    ("clamav", "Malware scanning", "Scan uploaded documents", "ClamAV (clamd)", None, ["CLAMAV_HOST", "CLAMAV_PORT"]),
    ("search_console", "Google Search Console", "Index coverage & search performance (verification meta tag in web build)", "Google", None,
     ["VITE_GOOGLE_SITE_VERIFICATION"]),
]


def _upsert(db: Session, model, key: dict, values: dict):
    obj = db.scalar(select(model).filter_by(**key))
    if obj is None:
        obj = model(**key, **values)
        db.add(obj)
    return obj


def seed(db: Session) -> dict:
    for r in DEFAULT_ROLES:
        role = _upsert(db, Role, {"key": r["key"]}, {"name": r["name"], "permissions": r["permissions"], "is_staff": r["is_staff"], "is_system": True})
        if role.key == "super_admin":
            role.permissions = ["*"]
    db.flush()
    for code, name, kind, gst in STATES:
        _upsert(db, State, {"code": code}, {"name": name, "kind": kind, "gst_code": gst, "slug": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")})
    for code, name, base in CATEGORIES:
        _upsert(db, Category, {"code": code}, {"name": name, "base_category": base, "is_pwd": False})
        _upsert(db, Category, {"code": f"{code}_PWD"}, {"name": f"{name} — PwD", "base_category": base, "is_pwd": True})
    for code, name, base in STATE_CATEGORIES:
        _upsert(db, Category, {"code": code}, {"name": name, "base_category": base, "is_pwd": False})
        _upsert(db, Category, {"code": f"{code}_PWD"}, {"name": f"{name} — PwD", "base_category": base, "is_pwd": True})
    for code, name, dom, desc in QUOTAS:
        _upsert(db, Quota, {"code": code}, {"name": name, "requires_domicile": dom, "description": desc})
    for code, name, stream, body, mx, basis in EXAMS:
        _upsert(db, Exam, {"code": code}, {"name": name, "stream": stream, "conducting_body": body, "max_marks": mx, "rank_basis": basis})
    db.flush()
    for code, name, level, stream, exam, dur in COURSES:
        _upsert(db, Course, {"code": code}, {"name": name, "level": level, "stream": stream, "exam_code": exam, "duration_years": dur})
    _upsert(db, CounsellingAuthority, {"code": "MCC"}, {"name": "Medical Counselling Committee", "level": "central", "website": "https://mcc.nic.in",
                                                        "exams": ["NEET_UG", "NEET_PG", "NEET_MDS"]})
    for code, name, st, web in STATE_AUTHORITIES:
        _upsert(db, CounsellingAuthority, {"code": code}, {"name": name, "level": "state", "state_code": st, "website": web, "exams": ["NEET_UG"]})
    for code, name in (("PHY", "Physics"), ("CHE", "Chemistry"), ("BIO", "Biology")):
        _upsert(db, Subject, {"code": code}, {"name": name, "exam_code": "NEET_UG"})
    db.flush()
    for subj, (c11, c12) in NCERT.items():
        for lvl, names in (("11", c11), ("12", c12)):
            for i, n in enumerate(names):
                _upsert(db, Chapter, {"subject_code": subj, "name": n}, {"class_level": lvl, "sort_order": i})
    for name, auth, url, notes in SOURCES:
        _upsert(db, DataSource, {"url": url}, {"name": name, "authority_code": auth, "source_type": "web_page", "reliability": "official", "notes": notes})
    for code, name, kind, tier, price, period, active, features in PLANS:
        _upsert(db, Plan, {"code": code}, {"name": name, "kind": kind, "tier": tier, "price_paise": price, "billing_period_days": period,
                                           "gst_rate_pct": 18.0, "sac_code": "999293", "features": features, "is_active": active,
                                           "entitlements": PLAN_ENTITLEMENTS.get(code, {}), "sort_order": tier * 10 + (5 if kind != "subscription" else 0),
                                           "is_public": kind != "institutional"})
    for name, tool in TOOLS.items():
        _upsert(db, AITool, {"name": name}, {"description": tool.description, "is_enabled": True, "allowed_roles": []})
    for key, ch, subj, body in TEMPLATES:
        _upsert(db, NotificationTemplate, {"key": key, "channel": ch}, {"subject": subj, "body": body})
    for i, (topic, q, a) in enumerate(FAQS):
        _upsert(db, Faq, {"question": q}, {"answer": a, "topic": topic, "sort_order": i, "is_published": True})
    for key, name, purpose, provider, docs, env in INTEGRATIONS:
        _upsert(db, Integration, {"key": key}, {"name": name, "purpose": purpose, "provider": provider, "docs_url": docs, "env_vars": env})
    _upsert(db, SiteSetting, {"key": "business"}, {"value": {}, "description": "Overrides for platform_commission_pct, referral_reward_paise, "
                                                   "referral_expiry_days, max_credit_usage_pct, refund_window_days, marketing_spend"})
    _upsert(db, SiteSetting, {"key": "choice_filling"}, {"value": {"max_items": {}}, "description": "Per-authority maximum choices, e.g. {\"max_items\": {\"MCC\": 1000}} — set from the official brochure."})
    _upsert(db, SiteSetting, {"key": "contact"}, {"value": {"email": "", "phone": "", "address": "", "grievance_officer": ""}, "is_public": True,
                                                  "description": "Public contact & DPDP grievance officer details shown on Contact/Privacy pages."})
    db.commit()
    return {"states": len(STATES), "exams": len(EXAMS), "courses": len(COURSES), "plans": len(PLANS)}
