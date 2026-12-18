"""Extract explicit facts only. A document mention does not prove ownership."""
import re
import unicodedata
from decimal import Decimal

from core.model_router import call_model
from core.schemas import RunContext, UnderstandOutput, UserProfile, redact_pii
from ._pipeline import stage

TOPICS = {
    "farmer": r"pm[ -]?kisan|farmer|patta|விவசாய|கிசான்|பட்டா|உழவர்",
    "health": r"cmchis|health insurance|காப்பீடு|காப்பீட்டு|காப்பிடு",
    "ayushman": r"ayushman|pm[ -]?jay|ஆயுஷ்மான்",
    "food": r"fssai|food business|food stall|food shop|restaurant|bakery|tea shop|உணவு|உணவகம்|சாப்பாடு|இட்லி|பேக்கரி|டீக்கடை|டீ கடை|மளிகை|தள்ளுவண்டி உணவு",
    "scholarship": r"scholarship|post[ -]?matric|கல்வி\s*உதவி|படிப்பு உதவி|ஸ்காலர்ஷிப்|ஸ்காலர்சிப்|கல்வி ஊக்க",
    "solar": r"solar|surya ghar|சோலார்|சூரிய மின்|சூரிய ஒளி|சூர்யா கர்",
    "trust": r"\btrust\b|\bngo\b|12a|80g|அறக்கட்டளை|டிரஸ்ட்|ட்ரஸ்ட்",
    "mudra": r"mudra|shishu|kishore|முத்ரா|முத்திரா",
    "udyam": r"udyam|msme|உத்யம்|உத்யமம்|சிறு தொழில்",
    "pmegp": r"pmegp|பிஎம்இஜிபி",
}
DOCS = {
    "family_card": r"ration card|family card|ரே[ஷச]ன்\s*(?:கார்ட[ு்]?|அட்டை)|குடும்ப அட்டை",
    "land_record_details": r"patta|land record|பட்டா",
    "income_certificate": r"income certificate|வருமானச்? சான்று",
    "aadhaar": r"aadha?ar|ஆதார்",
}
AMOUNT = (r"(?:₹|rs\.?|inr|ரூ\.?)?\s*(?P<number>\d+(?:,\d+)*(?:\.\d+)?)\s*"
          r"(?P<unit>lakhs?|lacs?|crores?|லட்சம்|இலட்சம்|கோடி|ஆயிரம்|thousand)?")
LABELS = {
    "income": r"income(?! certificate)|வருமானம்|வருமானமா|வருவாய்|சம்பளம்",
    "turnover": r"turnover|விற்றுமுதல்|விற்பனை|டர்ன்ஓவர்",
    "loan_amount_inr": r"loan(?: amount)?|கடன்",
    "project_cost_inr": r"project cost|திட்ட செலவு|திட்டச் செலவு",
    "plant_equipment_investment_inr": r"equipment investment|இயந்திர முதலீடு",
}


def amount(match):
    unit = match["unit"] or ""
    scale = 1
    if unit.startswith(("l", "ல", "இ")):
        scale = 100000
    elif unit.startswith(("crore", "கோடி")):
        scale = 10000000
    elif unit:
        scale = 1000
    value = Decimal(match["number"].replace(",", "")) * scale
    return int(value) if value == int(value) else float(value)


def parse(query):
    text = unicodedata.normalize("NFC", query).casefold()
    tamil = bool(re.search(r"[\u0b80-\u0bff]", text))
    issues = []
    topics = [key for key, pattern in TOPICS.items() if re.search(pattern, text)]
    fields = {"topics": topics}
    if not topics:
        issues.append("எந்தத் திட்டம் அல்லது தொழிலுக்கு உதவி வேண்டும்?" if tamil else
                      "Which scheme or business do you need help with?")
    if re.search(r"\bshop\b|கடை", text):
        fields["shop_mentioned"] = True
    if re.search(r"tamil\s*nadu|\btn\b|தமிழ்\s*நாட|சென்னை|chennai", text):
        fields["location_state"] = "TN"
    if re.search(r"(?:resident of|live in) tamil\s*nadu|தமிழ்நாட்டில் வசிக்க", text):
        fields["residence_state"] = "TN"
    if re.search(r"maharashtra|kerala|karnataka|மகாராஷ்டிர|கேரளா|கர்நாடக", text):
        fields["outside_tn_mentioned"] = True
    mentioned = []
    for key, pattern in DOCS.items():
        if not re.search(pattern, text):
            continue
        mentioned.append(key)
        yes = re.search(rf"(?:i have|we have)\s+(?:a |my )?(?:{pattern})|(?:{pattern})\s*(?:இருக்கு|உள்ளது)", text)
        no = re.search(rf"(?:no|don't have|do not have)\s+(?:a )?(?:{pattern})|(?:{pattern})\s*(?:இல்லை|இல்ல)", text)
        if yes and no:
            issues.append("ஆவணம் உள்ளதா?" if tamil else f"Do you have {key}?")
        elif yes or no:
            fields[f"has_{key}"] = bool(yes)
    if mentioned:
        fields["mentioned_documents"] = mentioned
    if match := re.search(r"(?:\baged?[: ]+|வயது\s*)(\d{1,3})\b|(\d{1,3})\s*(?:வய|years old)", text):
        fields["age_years"] = int(match[1] or match[2])
    if re.search(r"address differs from (?:my )?(?:photo )?id|அடையாள அட்டை[^\n.]*முகவரி வேறு", text):
        fields["address_differs_from_photo_id"] = True
    elif re.search(r"address matches (?:my )?(?:photo )?id|அடையாள அட்டை[^\n.]*முகவரி ஒன்றே", text):
        fields["address_differs_from_photo_id"] = False
    clauses = re.split(r"[;!\n?]|(?<!ரூ)(?<!rs)\.(?!\d)|,(?!\d)|\band\b", text)
    for key, label in LABELS.items():
        patterns = [rf"(?:{label})\s*(?:is|of|:|=|என்பது)?\s*{AMOUNT}",
                    rf"{AMOUNT}\s*(?:ரூபாய்\s*)?(?:{label})"]
        matches = [(amount(m), clause) for clause in clauses for p in patterns
                   for m in re.finditer(p, clause)]
        values = {value for value, _ in matches}
        if not values:
            continue
        if len(values) != 1:
            issues.append(f"{key} தொகை எவ்வளவு?" if tamil else f"Confirm the amount for {key}.")
            continue
        value, clause = matches[0]
        if key == "income":
            annual = re.search(r"annual|yearly|per year|ஆண்டு|வருட|வருஷ", clause)
            monthly = re.search(r"monthly|per month|மாத", clause)
            if bool(annual) == bool(monthly):
                issues.append("வருமானம் மாதத்திற்கா, ஆண்டிற்கா?" if tamil else
                              "Is the income monthly or annual?")
                continue
            family = bool(re.search(r"family(?! card)|household|குடும்ப(?! அட்டை)", clause))
            key = ("annual_" if annual else "monthly_") + ("family_" if family else "") + "income_inr"
        elif key == "turnover":
            key = "annual_turnover_inr" if re.search(r"annual|yearly|ஆண்டு|வருட|வருஷ", clause) else "turnover_inr"
        fields[key] = value
    return UnderstandOutput(profile=UserProfile(raw_query=query, detected_locale="ta-IN" if tamil else "en-IN",
                                                extracted_fields=fields), ambiguities=issues)


@stage("understand")
def run(context: RunContext):
    query = redact_pii(context.raw_query).strip() or "[empty]"
    output = call_model(context, stage="01", task="extraction", local=lambda: parse(query))
    return output, " ".join(output.ambiguities) or "Request and stated facts captured."
