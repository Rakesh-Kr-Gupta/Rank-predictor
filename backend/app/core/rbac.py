"""Permission catalogue and default role definitions. Roles are stored in the DB and editable by admins."""
from __future__ import annotations

PERMISSIONS: dict[str, str] = {
    # portals
    "portal:student": "Use the student portal",
    "portal:parent": "Use the parent/guardian portal",
    "portal:mentor": "Use the mentor portal",
    "portal:counsellor": "Use the counsellor portal",
    "portal:admin": "Access the admin panel",
    # admission data
    "data:read": "View all admission data including drafts",
    "data:write": "Create and edit colleges, cutoffs, seats, fees, rules, events",
    "data:verify": "Mark data records verified / conflict / rejected",
    "data:publish": "Publish or unpublish data records",
    "data:import": "Run data imports and rollbacks",
    "data:sources": "Manage official source registry and collectors",
    "academic:write": "Manage exams, courses, subjects and question bank",
    "counselling:write": "Manage counselling rules, rounds and schedules",
    # people
    "users:read": "View users",
    "users:write": "Create, edit, suspend users",
    "roles:manage": "Manage roles and permissions",
    "mentors:manage": "Verify and manage mentors and assignments",
    "documents:review": "Review student documents in the review queue",
    "cases:manage": "Manage counselling cases (counsellor work)",
    "support:manage": "Handle support tickets",
    "dpdp:manage": "Handle consent and data-principal requests",
    "crm:manage": "Manage leads and campaigns",
    # money
    "finance:read": "View revenue, orders, invoices",
    "finance:write": "Manage plans, prices, coupons, manual payments, payouts",
    "refunds:approve": "Approve refunds",
    # content / AI / system
    "content:write": "Write blog posts, FAQs, redirects",
    "content:publish": "Publish content",
    "ai:manage": "Manage AI providers, prompts, tools, evaluation",
    "notifications:manage": "Manage notification templates and broadcasts",
    "analytics:read": "View analytics and reports",
    "audit:read": "View audit logs",
    "system:manage": "System health, integrations, settings, jobs",
}

DEFAULT_ROLES: list[dict] = [
    {"key": "super_admin", "name": "Super Admin", "is_staff": True, "permissions": ["*"]},
    {"key": "data_admin", "name": "Data Admin", "is_staff": True,
     "permissions": ["portal:admin", "data:read", "data:write", "data:verify", "data:publish", "data:import", "data:sources", "analytics:read"]},
    {"key": "academic_admin", "name": "Academic Admin", "is_staff": True, "permissions": ["portal:admin", "data:read", "academic:write"]},
    {"key": "counselling_admin", "name": "Counselling Admin", "is_staff": True,
     "permissions": ["portal:admin", "data:read", "counselling:write", "data:verify", "data:publish", "notifications:manage"]},
    {"key": "ai_admin", "name": "AI Admin", "is_staff": True, "permissions": ["portal:admin", "ai:manage", "analytics:read", "data:read"]},
    {"key": "document_admin", "name": "Document Admin", "is_staff": True, "permissions": ["portal:admin", "documents:review", "users:read"]},
    {"key": "mentor_admin", "name": "Mentor Admin", "is_staff": True, "permissions": ["portal:admin", "mentors:manage", "users:read"]},
    {"key": "support_admin", "name": "Support Admin", "is_staff": True, "permissions": ["portal:admin", "support:manage", "users:read", "dpdp:manage"]},
    {"key": "finance_admin", "name": "Finance Admin", "is_staff": True,
     "permissions": ["portal:admin", "finance:read", "finance:write", "refunds:approve", "users:read"]},
    {"key": "marketing_admin", "name": "Marketing Admin", "is_staff": True,
     "permissions": ["portal:admin", "content:write", "content:publish", "crm:manage", "analytics:read", "notifications:manage"]},
    {"key": "analytics_admin", "name": "Analytics Admin", "is_staff": True, "permissions": ["portal:admin", "analytics:read", "finance:read", "audit:read"]},
    {"key": "counsellor", "name": "Counsellor", "is_staff": True,
     "permissions": ["portal:counsellor", "cases:manage", "documents:review", "data:read"]},
    {"key": "mentor", "name": "Mentor", "is_staff": False, "permissions": ["portal:mentor"]},
    {"key": "parent", "name": "Parent / Guardian", "is_staff": False, "permissions": ["portal:parent"]},
    {"key": "student", "name": "Student", "is_staff": False, "permissions": ["portal:student"]},
    {"key": "org_admin", "name": "Institution Admin", "is_staff": False, "permissions": ["portal:student"]},
]

SELF_SIGNUP_ROLES = {"student", "parent", "mentor"}


def has_permission(perms: list[str] | None, needed: str) -> bool:
    if not perms:
        return False
    return "*" in perms or needed in perms
