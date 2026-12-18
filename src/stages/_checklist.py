"""Presentation labels and suggested evidence mappings, separate from rule logic."""
# Document -> supported field, English label, Tamil label.
LABELS = {
    "family_card": ("family_details", "Family card", "குடும்ப அட்டை"),
    "aadhaar": ("identity", "Aadhaar", "ஆதார் அட்டை"),
    "income_certificate": ("annual_family_income_inr", "Income certificate", "வருமானச் சான்றிதழ்"),
    "photo": ("applicant_photo", "Photograph", "புகைப்படம்"),
    "government_photo_id": ("identity", "Government photo ID", "அரசு வழங்கிய புகைப்பட அடையாள அட்டை"),
    "business_address_proof": ("business_address", "Business address proof", "தொழில் முகவரிச் சான்று"),
    "self_certified_trust_deed": ("trust_details", "Self-certified trust deed", "சுய சான்றொப்பமிட்ட அறக்கட்டளைப் பத்திரம்"),
    "proposed_activities_note": ("proposed_activities", "Proposed activities note", "திட்டமிட்ட செயல்பாடுகள் பற்றிய குறிப்பு"),
    "land_record_details": ("landholding_farmer_family", "Land record details", "நிலப் பதிவின் விவரங்கள்"),
    "aadhaar_copy": ("identity", "Aadhaar copy", "ஆதார் நகல்"),
    "passbook_copy": ("bank_details", "Passbook copy", "வங்கிக் கணக்குப் புத்தக நகல்"),
    "identity_proof": ("identity", "Identity proof", "அடையாளச் சான்று"),
    "residence_proof": ("residence", "Residence proof", "வசிப்பிடச் சான்று"),
    "business_identity_and_address": ("business_address", "Business identity and address", "தொழில் அடையாளமும் முகவரியும்"),
    "loan_requirement_proof": ("loan_amount_inr", "Loan requirement proof", "கடன் தேவைக்கான சான்று"),
    "commissioning_report": ("commissioning", "Commissioning report", "மின்உற்பத்தி தொடக்க அறிக்கை"),
    "cancelled_cheque": ("bank_details", "Cancelled cheque", "ரத்து செய்யப்பட்ட காசோலை"),
    "project_report": ("project_cost_inr", "Project report", "திட்ட அறிக்கை"),
}

HEADINGS = {
    "pm_surya_ghar": ("After commissioning", "மின்உற்பத்தி தொடங்கிய பின்"),
    "mudra_shishu": ("Bank of Baroda", "பரோடா வங்கி"),
    "mudra_kishore": ("Bank of Baroda", "பரோடா வங்கி"),
    "pmjay_senior": ("Senior enrolment", "மூத்த குடிமக்கள் பதிவு"),
    "ngo_provisional_registration": ("Provisional registration", "தற்காலிகப் பதிவு"),
    "ngo_provisional_donation_approval": ("Provisional donation approval", "நன்கொடைக்கான தற்காலிக ஒப்புதல்"),
}
