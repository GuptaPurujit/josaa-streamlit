"""
Pure-stdlib lookups for the JoSAA choice-filling helper.

No third-party deps so this module is unit-testable without pandas/streamlit.
Functions operate on the raw strings found in JoSAA.csv.
"""
import re

# ---------------------------------------------------------------------------
# Institute type  (drives the RANK AXIS: IIT -> JEE Advanced, else JEE Main)
# ---------------------------------------------------------------------------
def institute_type(name: str) -> str:
    """Classify an institute name into IIT / NIT / IIIT / IIEST / GFTI.

    Order matters. The only distinction that affects scoring is IIT vs non-IIT
    (rank axis); the IIIT/GFTI split is purely for filtering.
    """
    n = (name or "").strip().lower()
    if not n:
        return "GFTI"
    # IIEST (Shibpur) — check before the generic IIT rule
    if "indian institute of engineering science and technology" in n:
        return "IIEST"
    # IIT: "Indian Institute of Technology" (incl. (BHU)/(ISM)); exclude IIITs
    if n.startswith("indian institute of technology") and "information" not in n:
        return "IIT"
    # NITs: the phrase "national institute of technology" appears in every NIT
    # (incl. Dr B R Ambedkar / Malaviya / Maulana Azad / Motilal Nehru /
    # Sardar Vallabhbhai / Visvesvaraya NITs and the clipped "National
    # Institute of Technology,"). NIELIT / NIFTEM / NIAMT use different phrases
    # and correctly fall through to GFTI.
    if "national institute of technology" in n:
        return "NIT"
    # IIITs: Indian/International/Atal Bihari/Pt DPM "...Information Technology".
    # Exclude NIELIT ("Electronics and Information Technology").
    if "information technology" in n and "electronics and information" not in n:
        return "IIIT"
    return "GFTI"


# ---------------------------------------------------------------------------
# Institute -> state  (drives HOME-STATE quota: HS for in-state, OS elsewhere)
# Curated/hand-verified from the 130 institute names in JoSAA.csv.
# IITs are All-India regardless of state, but we still map them for the
# location filter. "Unknown" -> never gets HS (falls back to OS/AI).
# ---------------------------------------------------------------------------
INSTITUTE_STATE = {
    "Assam University, Silchar": "Assam",
    "Atal Bihari Vajpayee Indian Institute of Information Technology & Management Gwalior": "Madhya Pradesh",
    "Birla Institute of Technology, Deoghar Off- Campus": "Jharkhand",
    "Birla Institute of Technology, Mesra, Ranchi": "Jharkhand",
    "Birla Institute of Technology, Patna Off-Campus": "Bihar",
    "CU Jharkhand": "Jharkhand",
    "Central University of Haryana": "Haryana",
    "Central University of Jammu": "Jammu & Kashmir",
    "Central University of Rajasthan, Rajasthan": "Rajasthan",
    "Central institute of Technology Kokrajar, Assam": "Assam",
    "Chhattisgarh Swami Vivekanada Technical University, Bhilai (CSVTU Bhilai)": "Chhattisgarh",
    "Dr. B R Ambedkar National Institute of Technology, Jalandhar": "Punjab",
    "Gati Shakti Vishwavidyalaya, Vadodara": "Gujarat",
    "Ghani Khan Choudhary Institute of Engineering and Technology, Malda, West Bengal": "West Bengal",
    "Gurukula Kangri Vishwavidyalaya, Haridwar": "Uttarakhand",
    "INDIAN INSTITUTE OF INFORMATION TECHNOLOGY SENAPATI MANIPUR": "Manipur",
    "Indian Institute of Carpet Technology, Bhadohi": "Uttar Pradesh",
    "Indian Institute of Engineering Science and Technology, Shibpur": "West Bengal",
    "Indian Institute of Handloom Technology(IIHT), Varanasi": "Uttar Pradesh",
    "Indian Institute of Handloom Technology, Salem": "Tamil Nadu",
    "Indian Institute of Information Technology (IIIT) Nagpur": "Maharashtra",
    "Indian Institute of Information Technology (IIIT) Pune": "Maharashtra",
    "Indian Institute of Information Technology (IIIT) Ranchi": "Jharkhand",
    "Indian Institute of Information Technology (IIIT), Sri City, Chittoor": "Andhra Pradesh",
    "Indian Institute of Information Technology (IIIT)Kota, Rajasthan": "Rajasthan",
    "Indian Institute of Information Technology Bhagalpur": "Bihar",
    "Indian Institute of Information Technology Bhopal": "Madhya Pradesh",
    "Indian Institute of Information Technology Design & Manufacturing Kurnool, Andhra Pradesh": "Andhra Pradesh",
    "Indian Institute of Information Technology Guwahati": "Assam",
    "Indian Institute of Information Technology Lucknow": "Uttar Pradesh",
    "Indian Institute of Information Technology Surat": "Gujarat",
    "Indian Institute of Information Technology Tiruchirappalli": "Tamil Nadu",
    "Indian Institute of Information Technology(IIIT) Dharwad": "Karnataka",
    "Indian Institute of Information Technology(IIIT) Kalyani, West Bengal": "West Bengal",
    "Indian Institute of Information Technology(IIIT) Kilohrad, Sonepat, Haryana": "Haryana",
    "Indian Institute of Information Technology(IIIT) Kottayam": "Kerala",
    "Indian Institute of Information Technology(IIIT) Una, Himachal Pradesh": "Himachal Pradesh",
    "Indian Institute of Information Technology(IIIT), Vadodara, Gujrat": "Gujarat",
    "Indian Institute of Information Technology, Agartala": "Tripura",
    "Indian Institute of Information Technology, Allahabad": "Uttar Pradesh",
    "Indian Institute of Information Technology, Design & Manufacturing, Kancheepuram": "Tamil Nadu",
    "Indian Institute of Information Technology, Vadodara International Campus Diu (IIITVICD)": "Daman & Diu",
    "Indian Institute of Technology": "Unknown",
    "Indian Institute of Technology (BHU) Varanasi": "Uttar Pradesh",
    "Indian Institute of Technology (ISM) Dhanbad": "Jharkhand",
    "Indian Institute of Technology Bhilai": "Chhattisgarh",
    "Indian Institute of Technology Bhubaneswar": "Odisha",
    "Indian Institute of Technology Bombay": "Maharashtra",
    "Indian Institute of Technology Delhi": "Delhi",
    "Indian Institute of Technology Dharwad": "Karnataka",
    "Indian Institute of Technology Gandhinagar": "Gujarat",
    "Indian Institute of Technology Goa": "Goa",
    "Indian Institute of Technology Guwahati": "Assam",
    "Indian Institute of Technology Hyderabad": "Telangana",
    "Indian Institute of Technology Indore": "Madhya Pradesh",
    "Indian Institute of Technology Jammu": "Jammu & Kashmir",
    "Indian Institute of Technology Jodhpur": "Rajasthan",
    "Indian Institute of Technology Kanpur": "Uttar Pradesh",
    "Indian Institute of Technology Kharagpur": "West Bengal",
    "Indian Institute of Technology Madras": "Tamil Nadu",
    "Indian Institute of Technology Mandi": "Himachal Pradesh",
    "Indian Institute of Technology Palakkad": "Kerala",
    "Indian Institute of Technology Patna": "Bihar",
    "Indian Institute of Technology Roorkee": "Uttarakhand",
    "Indian Institute of Technology Ropar": "Punjab",
    "Indian Institute of Technology Tirupati": "Andhra Pradesh",
    "Indian institute of information technology, Raichur, Karnataka": "Karnataka",
    "Institute of Chemical Technology, Mumbai: Indian Oil Odisha Campus, Bhubaneswar": "Odisha",
    "Institute of Engineering and Technology, Dr. H. S. Gour University. Sagar (A Central University)": "Madhya Pradesh",
    "Institute of Infrastructure, Technology, Research and Management- Ahmedabad": "Gujarat",
    "International Institute of Information Technology, Bhubaneswar": "Odisha",
    "International Institute of Information Technology, Naya Raipur": "Chhattisgarh",
    "Islamic University of Science and Technology Kashmir": "Jammu & Kashmir",
    "J.K. Institute of Applied Physics & Technology, Department of Electronics & Communication, University of Allahabad- Allahabad": "Uttar Pradesh",
    "Jawaharlal Nehru University, Delhi": "Delhi",
    "Malaviya National Institute of Technology Jaipur": "Rajasthan",
    "Maulana Azad National Institute of Technology Bhopal": "Madhya Pradesh",
    "Mizoram University, Aizawl": "Mizoram",
    "Motilal Nehru National Institute of Technology Allahabad": "Uttar Pradesh",
    "National Institute of Advanced Manufacturing Technology, Ranchi": "Jharkhand",
    "National Institute of Electronics and Information Technology, Ajmer (Rajasthan)": "Rajasthan",
    "National Institute of Electronics and Information Technology, Aurangabad (Maharashtra)": "Maharashtra",
    "National Institute of Electronics and Information Technology, Gorakhpur (UP)": "Uttar Pradesh",
    "National Institute of Electronics and Information Technology, Patna (Bihar)": "Bihar",
    "National Institute of Electronics and Information Technology, Ropar (Punjab)": "Punjab",
    "National Institute of Food Technology Entrepreneurship and Management, Kundli": "Haryana",
    "National Institute of Food Technology Entrepreneurship and Management, Thanjavur": "Tamil Nadu",
    "National Institute of Technology Agartala": "Tripura",
    "National Institute of Technology Arunachal Pradesh": "Arunachal Pradesh",
    "National Institute of Technology Calicut": "Kerala",
    "National Institute of Technology Delhi": "Delhi",
    "National Institute of Technology Durgapur": "West Bengal",
    "National Institute of Technology Goa": "Goa",
    "National Institute of Technology Hamirpur": "Himachal Pradesh",
    "National Institute of Technology Karnataka, Surathkal": "Karnataka",
    "National Institute of Technology Meghalaya": "Meghalaya",
    "National Institute of Technology Nagaland": "Nagaland",
    "National Institute of Technology Patna": "Bihar",
    "National Institute of Technology Puducherry": "Puducherry",
    "National Institute of Technology Raipur": "Chhattisgarh",
    "National Institute of Technology Sikkim": "Sikkim",
    "National Institute of Technology,": "Unknown",
    "National Institute of Technology, Andhra Pradesh": "Andhra Pradesh",
    "National Institute of Technology, Jamshedpur": "Jharkhand",
    "National Institute of Technology, Kurukshetra": "Haryana",
    "National Institute of Technology, Manipur": "Manipur",
    "National Institute of Technology, Mizoram": "Mizoram",
    "National Institute of Technology, Rourkela": "Odisha",
    "National Institute of Technology, Silchar": "Assam",
    "National Institute of Technology, Srinagar": "Jammu & Kashmir",
    "National Institute of Technology, Tiruchirappalli": "Tamil Nadu",
    "National Institute of Technology, Uttarakhand": "Uttarakhand",
    "National Institute of Technology, Warangal": "Telangana",
    "North Eastern Regional Institute of Science and Technology, Nirjuli- 791109 (Itanagar),Arunachal Pradesh": "Arunachal Pradesh",
    "North-Eastern Hill University, Shillong": "Meghalaya",
    "Pt. Dwarka Prasad Mishra Indian Institute of Information Technology, Design & Manufacture Jabalpur": "Madhya Pradesh",
    "Puducherry Technological University, Puducherry": "Puducherry",
    "Punjab Engineering College, Chandigarh": "Chandigarh",
    "Rajiv Gandhi National Aviation University, Fursatganj, Amethi (UP)": "Uttar Pradesh",
    "Sant Longowal Institute of Engineering and Technology": "Punjab",
    "Sardar Vallabhbhai National Institute of Technology, Surat": "Gujarat",
    "School of Engineering, Tezpur University, Napaam, Tezpur": "Assam",
    "School of Planning & Architecture, Bhopal": "Madhya Pradesh",
    "School of Planning & Architecture, New Delhi": "Delhi",
    "School of Planning & Architecture: Vijayawada": "Andhra Pradesh",
    "School of Studies of Engineering and Technology, Guru Ghasidas Vishwavidyalaya, Bilaspur": "Chhattisgarh",
    "Shri G. S. Institute of Technology and Science Indore": "Madhya Pradesh",
    "Shri Mata Vaishno Devi University, Katra, Jammu & Kashmir": "Jammu & Kashmir",
    "University of Hyderabad": "Telangana",
    "Visvesvaraya National Institute of Technology, Nagpur": "Maharashtra",
}


def institute_state(name: str) -> str:
    """Return the curated state for an institute, or 'Unknown' if unmapped."""
    return INSTITUTE_STATE.get((name or "").strip(), "Unknown")


def all_states() -> list:
    """Sorted list of distinct known states (excludes 'Unknown')."""
    return sorted({s for s in INSTITUTE_STATE.values() if s != "Unknown"})


# ---------------------------------------------------------------------------
# Program name cleaning + branch family
# ---------------------------------------------------------------------------
_DEGREE_SUFFIX = re.compile(r"\s*\(?\d+\s*Years\b.*$", re.IGNORECASE)
_TYPO_FIXES = (
    ("intelligenece", "intelligence"),
    ("lntelligence", "intelligence"),
    ("lnteraction", "interaction"),
    ("elctrical", "electrical"),
)


def clean_program(name: str) -> str:
    """Strip the trailing '(N Years, Degree...)' suffix for display.

    Keeps any campus prefix (e.g. 'Abu Dhabi Campus - ') since it is
    informative. Tolerates clipped/unbalanced names from the source PDF.
    """
    s = (name or "").strip()
    s = _DEGREE_SUFFIX.sub("", s).strip()
    s = s.rstrip(" -–,").strip()
    # Trim a dangling connective left by a clipped name (e.g. '... and').
    s = re.sub(r"\s+(?:and|of|in|with)$", "", s, flags=re.IGNORECASE).strip()
    return s or (name or "").strip()


def _normalize(name: str) -> str:
    n = (name or "").lower()
    for bad, good in _TYPO_FIXES:
        n = n.replace(bad, good)
    return n


# Ordered (family, compiled-regex) rules — FIRST match wins.
_FAMILY_RULES = [
    ("Math & Computing", r"mathematics and computing|mathematics & computing|computational mathematics"),
    ("CSE & allied",      r"computer science|computer engineering|\bcse\b|\bcs\b\s*\(|information technology|\bit\b\)|business informatics"),
    ("AI / DS / ML",      r"artificial intelligence|machine learning|data science|data analytics|data engineering|computational and data science|robotics"),
    ("ECE / Electronics", r"electronics|communication|\bece\b|vlsi|microelectronics|wearable electronics"),
    ("Electrical (EE)",   r"electrical|\beee\b|instrumentation"),
    ("Mechanical",        r"mechanical|mechatronics|automobile|automotive|manufacturing"),
    ("Aerospace",         r"aerospace|aeronautical|aviation|space science"),
    ("Mining",            r"mining"),
    ("Bio (Tech/Med/Eng)",r"biotech|bio technology|biomedical|bio medical|bioengineering|bio engineering|biological|bioscience|biosciences|bioinformatics"),
    ("Chemical",          r"chemical|biochemical|petroleum|pharmaceutical"),
    ("Civil & Env",       r"civil|structural|geotech|infrastructure|environmental|construction technology"),
    ("Materials/Metallurgy", r"metallurg|materials|material science|ceramic|carpet|handloom|textile|printing"),
    ("Production/Industrial", r"production|industrial"),
    ("Agri / Food",       r"agricultur|food|dairy"),
    ("Energy",            r"energy"),
    ("Architecture/Planning/Design", r"architecture|planning|\bdesign\b|animation|vfx|fashion"),
    ("Sciences (Phy/Chem/Math/Geo)", r"engineering physics|physics|chemistry|chemical science|geology|geophysics|geological|geophysical|earth science|mathematics|economics|life science|physical science"),
    ("General / Interdisciplinary", r"general engineering|engineering science|interdisciplinary|computational engineering|computational mechanics"),
]
_FAMILY_RULES = [(fam, re.compile(pat)) for fam, pat in _FAMILY_RULES]


def branch_family(program: str) -> str:
    """Map a raw program name to one of ~18 branch families (first match wins)."""
    n = _normalize(program)
    for fam, rx in _FAMILY_RULES:
        if rx.search(n):
            return fam
    return "Other"


def program_flags(program: str) -> dict:
    """Boolean tags useful for filtering."""
    n = _normalize(program)
    return {
        "is_dual": bool(re.search(r"dual degree|integrated|b\.?tech\.?\s*\+\s*m\.?tech|and m\. ?tech|and master", n)),
        "is_mba": "mba" in n,
    }
