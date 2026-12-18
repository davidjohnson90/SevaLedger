"""Select routes independently of eligibility decisions."""
from core.model_router import call_model
from core.rule_engine import RULES
from core.schemas import RunContext, SpecifyOutput
from ._pipeline import Stop, applicable, snapshot, stage

ROUTES = {
    "farmer": ("pm_kisan",),
    "health": ("cmchis",),
    "ayushman": ("pmjay_senior",),
    "food": ("fssai_basic",),
    "solar": ("pm_surya_ghar",),
    "scholarship": ("post_matric_sc_mh",),
    "trust": ("ngo_provisional_registration", "ngo_provisional_donation_approval"),
    "mudra": ("mudra_shishu", "mudra_kishore"),
    "udyam": ("udyam_micro", "udyam_small_ceiling", "udyam_medium_ceiling"),
    "pmegp": ("pmegp_new",),
}


@stage("specify")
def run(context: RunContext):
    profile = context.understand.profile
    facts = profile.extracted_fields
    routes = call_model(context, stage="02", task="scheme_matching",
                        local=lambda: {route for topic in facts.get("topics", [])
                                       for route in ROUTES.get(topic, ())})
    jurisdictions = ["IN"]
    if facts.get("residence_state", "TN") == "TN" and not facts.get("outside_tn_mentioned"):
        jurisdictions.append("IN-TN")
    candidates = [snapshot(r) for key, group in RULES.items() if key in routes for r in group
                  if r.jurisdiction in jurisdictions and applicable(r, facts)]
    if not candidates or routes != {r.scheme_id for r in candidates}:
        raise Stop("ESCALATE_HUMAN", "இந்தப் பகுதிக்கான திட்ட விதிகளைச் சரிபார்க்க வேண்டும்."
                   if profile.detected_locale == "ta-IN" else
                   "A requested route has no matching Tamil Nadu or national records.")
    return SpecifyOutput(candidate_schemes=candidates, jurisdictions=jurisdictions,
                         locked_rule_ids=[r.rule_id for r in candidates]), "Candidate evidence locked."
