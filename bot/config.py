"""The sample restaurant, and the few fixed lists everything else reads."""

NAME = "Erode Mess"
OWN_NAME = {"hi-IN": "ईरोड मेस", "ta-IN": "ஈரோடு மெஸ்", "kn-IN": "ಈರೋಡ್ ಮೆಸ್"}
OWN_OUTLET = {"indiranagar": {"hi-IN": "इंदिरानगर", "ta-IN": "இந்திராநகர்", "kn-IN": "ಇಂದಿರಾನಗರ"}, "koramangala": {"hi-IN": "कोरमंगला", "ta-IN": "கோரமங்கலா", "kn-IN": "ಕೋರಮಂಗಲ"}}
OUTLETS = {"indiranagar": "Indiranagar", "koramangala": "Koramangala"}

# station: name, usual start and end in minutes after midnight, what the person is called
STATIONS = {
    "parotta": ("Parotta", 15 * 60, 23 * 60, "Parotta master"),
    "biryani": ("Biryani", 9 * 60, 17 * 60, "Biryani master"),
    "dosa": ("Dosa", 7 * 60, 15 * 60, "Dosa master"),
    "meals": ("Meals", 8 * 60, 16 * 60, "Meals cook"),
    "prep": ("Prep", 8 * 60, 16 * 60, "Kitchen helper"),
    "counter": ("Counter", 12 * 60, 20 * 60, "Cashier"),
    "service": ("Service", 14 * 60, 22 * 60, "Server"),
    "cleaning": ("Cleaning", 15 * 60, 23 * 60, "Cleaner"),
}
# The stations each outlet runs, and the fewest people it can run a day with.
NEED = {
    "indiranagar": {"parotta": 1, "biryani": 1, "dosa": 1, "prep": 1, "counter": 1, "service": 2, "cleaning": 0},
    "koramangala": {"parotta": 1, "meals": 1, "dosa": 1, "prep": 0, "counter": 0, "service": 1, "cleaning": 0},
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
    "ta-IN": ("Tamil", "தமிழ்", ("\u0b80", "\u0bff"), "arun_ta_customer"),
    "kn-IN": ("Kannada", "ಕನ್ನಡ", ("\u0c80", "\u0cff"), "chaitra_kn_conversation"),
}

PEOPLE = [
    # key, name, role, outlet, language, monthly pay, stations known, main one first, day off (days from today)
    ("ramesh", "Ramesh", "staff", "indiranagar", "ta-IN", 24000, ["parotta"], 3),
    ("murugan", "Murugan", "staff", "indiranagar", "ta-IN", 18000, ["parotta", "biryani"], 1),
    ("senthil", "Senthil", "staff", "indiranagar", "ta-IN", 21000, ["parotta", "biryani"], 1),
    ("kavitha", "Kavitha", "staff", "indiranagar", "ta-IN", 20000, ["biryani"], 4),
    ("selvi", "Selvi", "staff", "indiranagar", "ta-IN", 19000, ["dosa"], 2),
    ("saravanan", "Saravanan", "staff", "indiranagar", "ta-IN", 17000, ["dosa", "prep"], 5),
    ("valli", "Valli", "staff", "indiranagar", "ta-IN", 14000, ["prep"], 6),
    ("farook", "Farook", "staff", "indiranagar", "ta-IN", 17000, ["counter"], 2),
    ("lakshmi", "Lakshmi", "staff", "indiranagar", "ta-IN", 15000, ["service", "counter"], 4),
    ("antony", "Antony", "staff", "indiranagar", "ta-IN", 15000, ["service"], 5),
    ("anitha", "Anitha", "staff", "indiranagar", "ta-IN", 14500, ["service"], 1),
    ("mani", "Mani", "staff", "indiranagar", "ta-IN", 12500, ["cleaning"], 3),
    ("prakash", "Prakash", "staff", "koramangala", "ta-IN", 22000, ["meals", "parotta"], 3),
    ("palani", "Palani", "staff", "koramangala", "ta-IN", 20000, ["parotta"], 1),
    ("chitra", "Chitra", "staff", "koramangala", "ta-IN", 19000, ["meals"], 5),
    ("venkat", "Venkat", "staff", "koramangala", "ta-IN", 18500, ["dosa", "meals"], 2),
    ("pandi", "Pandi", "staff", "koramangala", "ta-IN", 13500, ["prep", "cleaning"], 6),
    ("vignesh", "Vignesh", "staff", "koramangala", "ta-IN", 16500, ["counter", "service"], 1),
    ("sangeetha", "Sangeetha", "staff", "koramangala", "ta-IN", 15500, ["service", "counter"], 4),
    ("gokul", "Gokul", "staff", "koramangala", "ta-IN", 14500, ["service"], 5),
    ("karthik", "Karthik", "manager", "indiranagar", "ta-IN", 38000, [], None),
    ("divya", "Divya", "manager", "koramangala", "ta-IN", 38000, [], None),
    ("meera", "Meera", "owner", None, "ta-IN", 0, [], None),
]

# How each name is written, so the voice says it right. Order: Hindi, Tamil, Kannada.
_SPELT = """Ramesh रमेश ரமேஷ் ರಮೇಶ್|Murugan मुरुगन முருகன் ಮುರುಗನ್|Senthil सेंथिल செந்தில் ಸೆಂಥಿಲ್|Kavitha कविता கவிதா ಕವಿತಾ|Selvi सेल्वी செல்வி ಸೆಲ್ವಿ|Saravanan सरवणन சரவணன் ಸರವಣನ್
Valli वल्ली வள்ளி ವಳ್ಳಿ|Farook फ़ारूक ஃபரூக் ಫಾರೂಕ್|Lakshmi लक्ष्मी லட்சுமி ಲಕ್ಷ್ಮಿ|Antony एंटनी அந்தோணி ಆಂಟನಿ|Anitha अनीता அனிதா ಅನಿತಾ|Mani मणि மணி ಮಣಿ
Prakash प्रकाश பிரகாஷ் ಪ್ರಕಾಶ್|Palani पलनी பழனி ಪಳನಿ|Chitra चित्रा சித்ரா ಚಿತ್ರಾ|Venkat वेंकट வெங்கட் ವೆಂಕಟ್|Pandi पांडी பாண்டி ಪಾಂಡಿ|Vignesh विग्नेश விக்னேஷ் ವಿಘ್ನೇಶ್
Sangeetha संगीता சங்கீதா ಸಂಗೀತಾ|Gokul गोकुल கோகுல் ಗೋಕುಲ್|Karthik कार्तिक கார்த்திக் ಕಾರ್ತಿಕ್|Divya दिव्या திவ்யா ದಿವ್ಯಾ|Meera मीरा மீரா ಮೀರಾ"""
SPELT = {x.split()[0]: dict(zip(("hi-IN", "ta-IN", "kn-IN"), x.split()[1:])) for x in _SPELT.replace("\n", "|").split("|")}

# How the voice should sound in each language. Everyday speech, not the language of notices and news.
STYLE = {
    "ta-IN": """Speak like a friendly supervisor from Erode on the phone: respectful spoken Tamil with -ங்க ("சரிங்க", "வாங்க", "சொல்லுங்க"), never written Tamil and never sharp short orders.
Good: "நாளைக்கு parotta shift கொஞ்சம் பாத்துக்க முடியுமாங்க?" · "சரிங்க, பரவால்ல." · "₹1200 extra வரும்ங்க, சரியா?" · "பதிவு பண்ணிட்டேன், நாளைக்கு பாக்கலாம்." · "கேக்கலைங்க, இன்னொரு தடவ சொல்லுங்க."
Never say: அவர்களே, போயிட்டு வாங்க, சம்மதிக்கிறீர்களா, உறுதிப்படுத்தவும், தங்களுக்கு, விடுங்க, கவனமா இருங்க, உதவி வேணுமா after every answer. Call people by name only, without சார் or மேடம். Their pay record is "கணக்கு", not hisaab. Only when they have said bye, answer "சரிங்க, வெச்சிடறேன்" and nothing after it. When nobody is missing say "எல்லாரும் வராங்க", never "யாரும் வரல". Someone who hasn't confirmed is "இன்னும் confirm பண்ணல", never "வரல". Say "சரியா?" or "ஓகேவா?" when you need a yes.
Keep these in English letters because everyone says them that way: shift, leave, extra, advance, limit, parotta, biryani, dosa, meals, counter, service, manager, confirm.""",
}
