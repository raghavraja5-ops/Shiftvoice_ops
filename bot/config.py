"""The sample restaurant, and the few fixed lists everything else reads."""

NAME = "Spice Courtyard"
OUTLETS = {"indiranagar": "Indiranagar", "koramangala": "Koramangala"}

# station: name, start and end in minutes after midnight
STATIONS = {
    "tandoor": ("Tandoor", 14 * 60, 22 * 60),
    "curry": ("Curry", 10 * 60, 18 * 60),
    "dosa": ("Dosa", 7 * 60, 15 * 60),
    "prep": ("Prep", 8 * 60, 16 * 60),
    "counter": ("Counter", 12 * 60, 20 * 60),
    "service": ("Service", 14 * 60, 22 * 60),
    "cleaning": ("Cleaning", 15 * 60, 23 * 60),
}
# The fewest people each outlet can run a day with.
NEED = {
    "indiranagar": {"tandoor": 1, "curry": 1, "dosa": 1, "prep": 1, "counter": 1, "service": 2, "cleaning": 0},
    "koramangala": {"tandoor": 1, "curry": 1, "dosa": 1, "prep": 0, "counter": 0, "service": 1, "cleaning": 0},
}

RULES = {
    "max_extra": 1500,        # most extra pay for one covered shift, in rupees
    "min_rest": 10,           # hours between two shifts
    "no_off": [5, 6],         # weekdays nobody gets off in a swap, Monday is 0
    "max_covers": 4,          # extra shifts one person can take in 30 days
    "paid_leaves": 1,         # absences a month that don't reduce pay
    "check_at": 18,           # hour of the evening check
    "auto": True,             # start calling as soon as someone can't come
    "quiet": True,            # no calls at night, unless the shift starts early the next morning
}
QUIET = (22, 7)  # the hours of the night when calls wait
RING = 60  # seconds a call rings before the next person is tried

# code: name, own name, first and last letter of its script, voice
LANGS = {
    "en-IN": ("English", "English", None, "shubh_enhi_companion"),
    "hi-IN": ("Hindi", "हिन्दी", ("\u0900", "\u097f"), "shubh_enhi_companion"),
    "ta-IN": ("Tamil", "தமிழ்", ("\u0b80", "\u0bff"), "gokul_ta_narration"),
    "kn-IN": ("Kannada", "ಕನ್ನಡ", ("\u0c80", "\u0cff"), "chaitra_kn_conversation"),
}

PEOPLE = [
    # key, name, role, outlet, language, monthly pay, stations known, day off (days from today)
    ("ramesh", "Ramesh", "staff", "indiranagar", "hi-IN", 24000, ["tandoor"], 3),
    ("murugan", "Murugan", "staff", "indiranagar", "ta-IN", 18000, ["tandoor", "curry"], 1),
    ("imran", "Imran", "staff", "indiranagar", "hi-IN", 21000, ["tandoor", "curry"], 1),
    ("geeta", "Geeta", "staff", "indiranagar", "hi-IN", 20000, ["curry"], 4),
    ("selvi", "Selvi", "staff", "indiranagar", "ta-IN", 19000, ["dosa"], 2),
    ("basavaraj", "Basavaraj", "staff", "indiranagar", "kn-IN", 17000, ["dosa", "prep"], 5),
    ("deepa", "Deepa", "staff", "indiranagar", "kn-IN", 14000, ["prep"], 6),
    ("farhan", "Farhan", "staff", "indiranagar", "hi-IN", 17000, ["counter"], 2),
    ("lakshmi", "Lakshmi", "staff", "indiranagar", "ta-IN", 15000, ["service", "counter"], 4),
    ("joseph", "Joseph", "staff", "indiranagar", "en-IN", 15000, ["service"], 5),
    ("anita", "Anita", "staff", "indiranagar", "hi-IN", 14500, ["service"], 1),
    ("sunil", "Sunil", "staff", "indiranagar", "hi-IN", 12500, ["cleaning"], 3),
    ("prakash", "Prakash", "staff", "koramangala", "hi-IN", 22000, ["tandoor", "curry"], 3),
    ("yusuf", "Yusuf", "staff", "koramangala", "hi-IN", 20000, ["tandoor"], 1),
    ("chitra", "Chitra", "staff", "koramangala", "kn-IN", 19000, ["curry"], 5),
    ("venkat", "Venkat", "staff", "koramangala", "ta-IN", 18500, ["dosa", "curry"], 2),
    ("manju", "Manju", "staff", "koramangala", "kn-IN", 13500, ["prep", "cleaning"], 6),
    ("rahul", "Rahul", "staff", "koramangala", "hi-IN", 16500, ["counter", "service"], 1),
    ("sana", "Sana", "staff", "koramangala", "en-IN", 15500, ["service", "counter"], 4),
    ("kiran", "Kiran", "staff", "koramangala", "kn-IN", 14500, ["service"], 5),
    ("karthik", "Karthik", "manager", "indiranagar", "en-IN", 38000, [], None),
    ("divya", "Divya", "manager", "koramangala", "en-IN", 38000, [], None),
    ("meera", "Meera", "owner", None, "en-IN", 0, [], None),
]

# How each name is written, so the voice says it right. Order: Hindi, Tamil, Kannada.
_SPELT = """Ramesh रमेश ரமேஷ் ರಮೇಶ್|Murugan मुरुगन முருகன் ಮುರುಗನ್|Imran इमरान இம்ரான் ಇಮ್ರಾನ್|Geeta गीता கீதா ಗೀತಾ|Selvi सेल्वी செல்வி ಸೆಲ್ವಿ|Basavaraj बसवराज பசவராஜ் ಬಸವರಾಜ್
Deepa दीपा தீபா ದೀಪಾ|Farhan फ़रहान ஃபர்ஹான் ಫರ್ಹಾನ್|Lakshmi लक्ष्मी லட்சுமி ಲಕ್ಷ್ಮಿ|Joseph जोसेफ ஜோசப் ಜೋಸೆಫ್|Anita अनीता அனிதா ಅನಿತಾ|Sunil सुनील சுனில் ಸುನಿಲ್
Prakash प्रकाश பிரகாஷ் ಪ್ರಕಾಶ್|Yusuf यूसुफ़ யூசுஃப் ಯೂಸುಫ್|Chitra चित्रा சித்ரா ಚಿತ್ರಾ|Venkat वेंकट வெங்கட் ವೆಂಕಟ್|Manju मंजू மஞ்சு ಮಂಜು|Rahul राहुल ராகுல் ರಾಹುಲ್
Sana सना சனா ಸನಾ|Kiran किरण கிரண் ಕಿರಣ್|Karthik कार्तिक கார்த்திக் ಕಾರ್ತಿಕ್|Divya दिव्या திவ்யா ದಿವ್ಯಾ|Meera मीरा மீரா ಮೀರಾ"""
SPELT = {x.split()[0]: dict(zip(("hi-IN", "ta-IN", "kn-IN"), x.split()[1:])) for x in _SPELT.replace("\n", "|").split("|")}
