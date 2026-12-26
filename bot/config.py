"""The two sample restaurants, and the few fixed lists everything else reads."""
from types import SimpleNamespace

OUTLETS = {"indiranagar": "Indiranagar", "koramangala": "Koramangala", "jayanagar": "Jayanagar", "whitefield": "Whitefield"}
OWN_OUTLET = {
    "indiranagar": {"hi-IN": "इंदिरानगर", "ta-IN": "இந்திராநகர்", "kn-IN": "ಇಂದಿರಾನಗರ", "te-IN": "ఇందిరానగర్"},
    "koramangala": {"hi-IN": "कोरमंगला", "ta-IN": "கோரமங்கலா", "kn-IN": "ಕೋರಮಂಗಲ", "te-IN": "కోరమంగళ"},
    "jayanagar": {"hi-IN": "जयनगर", "ta-IN": "ஜெயநகர்", "kn-IN": "ಜಯನಗರ", "te-IN": "జయనగర్"},
    "whitefield": {"hi-IN": "व्हाइटफ़ील्ड", "ta-IN": "வைட்ஃபீல்டு", "kn-IN": "ವೈಟ್‌ಫೀಲ್ಡ್", "te-IN": "వైట్‌ఫీల్డ్"},
}

# station: name, usual start and end in minutes after midnight, what the person is called
STATIONS = {
    "parotta": ("Parotta", 15 * 60, 23 * 60, "Parotta master"),
    "tandoor": ("Tandoor", 15 * 60, 23 * 60, "Tandoor master"),
    "biryani": ("Biryani", 9 * 60, 17 * 60, "Biryani master"),
    "curry": ("Curry", 10 * 60, 18 * 60, "Curry cook"),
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
    "jayanagar": {"tandoor": 1, "curry": 1, "biryani": 1, "prep": 1, "counter": 1, "service": 2, "cleaning": 0},
    "whitefield": {"tandoor": 1, "curry": 1, "biryani": 1, "prep": 0, "counter": 0, "service": 1, "cleaning": 0},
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
    "te-IN": ("Telugu", "తెలుగు", ("\u0c00", "\u0c7f"), "charan_te_companion"),
    "kn-IN": ("Kannada", "ಕನ್ನಡ", ("\u0c80", "\u0cff"), "darshan_kn_customer"),
}

_ERODE = [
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
    ("chitra", "Chitra", "staff", "koramangala", "ta-IN", 19000, ["meals", "dosa"], 5),
    ("venkat", "Venkat", "staff", "koramangala", "ta-IN", 18500, ["dosa", "meals"], 2),
    ("pandi", "Pandi", "staff", "koramangala", "ta-IN", 13500, ["prep", "cleaning"], 6),
    ("vignesh", "Vignesh", "staff", "koramangala", "ta-IN", 16500, ["counter", "service"], 1),
    ("sangeetha", "Sangeetha", "staff", "koramangala", "ta-IN", 15500, ["service", "counter"], 4),
    ("gokul", "Gokul", "staff", "koramangala", "ta-IN", 14500, ["service"], 5),
    ("karthik", "Karthik", "manager", "indiranagar", "ta-IN", 38000, [], None),
    ("divya", "Divya", "manager", "koramangala", "ta-IN", 38000, [], None),
    ("vijay", "Vijay", "owner", None, "ta-IN", 0, [], None),
]
_DHABA = [
    ("harpreet", "Harpreet", "staff", "jayanagar", "hi-IN", 24000, ["tandoor"], 3),
    ("manjunath", "Manjunath", "staff", "jayanagar", "kn-IN", 18000, ["tandoor", "curry"], 1),
    ("srinivas", "Srinivas", "staff", "jayanagar", "te-IN", 19500, ["tandoor", "curry"], 1),
    ("selvam", "Selvam", "staff", "jayanagar", "ta-IN", 21000, ["curry", "tandoor"], 1),
    ("sunita", "Sunita", "staff", "jayanagar", "hi-IN", 20000, ["curry"], 4),
    ("irfan", "Irfan", "staff", "jayanagar", "hi-IN", 21000, ["biryani"], 2),
    ("ravi", "Ravi", "staff", "jayanagar", "te-IN", 17000, ["biryani", "prep"], 5),
    ("geeta", "Geeta", "staff", "jayanagar", "hi-IN", 14000, ["prep"], 6),
    ("pooja", "Pooja", "staff", "jayanagar", "hi-IN", 17000, ["counter"], 2),
    ("raju", "Raju", "staff", "jayanagar", "te-IN", 15000, ["service", "counter"], 4),
    ("deepa", "Deepa", "staff", "jayanagar", "kn-IN", 15000, ["service"], 5),
    ("arul", "Arul", "staff", "jayanagar", "ta-IN", 14500, ["service"], 1),
    ("bablu", "Bablu", "staff", "jayanagar", "hi-IN", 12500, ["cleaning"], 3),
    ("balwinder", "Balwinder", "staff", "whitefield", "hi-IN", 22000, ["curry", "tandoor"], 3),
    ("naveen", "Naveen", "staff", "whitefield", "kn-IN", 20000, ["tandoor"], 1),
    ("meena", "Meena", "staff", "whitefield", "hi-IN", 18000, ["curry"], 5),
    ("kiran", "Kiran", "staff", "whitefield", "te-IN", 18500, ["biryani", "curry"], 2),
    ("yusuf", "Yusuf", "staff", "whitefield", "hi-IN", 19000, ["biryani"], 6),
    ("sanjay", "Sanjay", "staff", "whitefield", "hi-IN", 13500, ["prep", "cleaning"], 6),
    ("rekha", "Rekha", "staff", "whitefield", "kn-IN", 16500, ["counter", "service"], 1),
    ("priya", "Priya", "staff", "whitefield", "ta-IN", 15500, ["service", "counter"], 4),
    ("mahesh", "Mahesh", "staff", "whitefield", "te-IN", 14500, ["service"], 5),
    ("rohit", "Rohit", "manager", "jayanagar", "hi-IN", 38000, [], None),
    ("swathi", "Swathi", "manager", "whitefield", "te-IN", 38000, [], None),
    ("vijay", "Vijay", "owner", None, "hi-IN", 0, [], None),
]

PLACES = {
    "erode": SimpleNamespace(
        id="erode", name="Erode Mess", own={"hi-IN": "ईरोड मेस", "ta-IN": "ஈரோடு மெஸ்", "kn-IN": "ಈರೋಡ್ ಮೆಸ್", "te-IN": "ఈరోడ్ మెస్"},
        outlets=["indiranagar", "koramangala"], people=_ERODE, lang="ta-IN", names="the usual Tamil Nadu way (Kathir, Senthil, Bala, Kavitha)",
        # What already happened: the one person who hasn't confirmed, who was away, who covered, on what day, for what, and advances.
        star="ramesh", past=[("ramesh", "senthil", -9, "extra", 1400), ("farook", "lakshmi", -7, "day_off", 0), ("palani", "prakash", -5, "extra", 1480), ("kavitha", "senthil", -4, "extra", 1400)],
        short="gokul", advances=[("murugan", 3000, -8, "agreed"), ("ramesh", 2000, -6, "agreed"), ("chitra", 2500, -3, "agreed"), ("lakshmi", 2000, 0, "pending")]),
    "dhaba": SimpleNamespace(
        id="dhaba", name="Delhi Dhaba", own={"hi-IN": "दिल्ली ढाबा", "ta-IN": "டெல்லி தாபா", "kn-IN": "ದೆಹಲಿ ಢಾಬಾ", "te-IN": "ఢిల్లీ ధాబా"},
        outlets=["jayanagar", "whitefield"], people=_DHABA, lang="hi-IN", names="the usual Indian way (Gurpreet, Basavaraj, Srinivas, Kavitha)",
        star="harpreet", past=[("harpreet", "srinivas", -9, "extra", 1300), ("pooja", "raju", -7, "day_off", 0), ("naveen", "balwinder", -5, "extra", 1480), ("irfan", "ravi", -4, "extra", 1200)],
        short="mahesh", advances=[("manjunath", 3000, -8, "agreed"), ("harpreet", 2000, -6, "agreed"), ("meena", 2500, -3, "agreed"), ("raju", 2000, 0, "pending")]),
}
for _p in PLACES.values():
    _p.stations = [k for k in STATIONS if any(k in NEED[o] for o in _p.outlets)]

# How each name is written, so the voice says it right. Order: Hindi, Tamil, Kannada, Telugu.
_SPELT = """Ramesh रमेश ரமேஷ் ರಮೇಶ್ రమేష్|Murugan मुरुगन முருகன் ಮುರುಗನ್ మురుగన్|Senthil सेंथिल செந்தில் ಸೆಂಥಿಲ್ సెంథిల్|Kavitha कविता கவிதா ಕವಿತಾ కవిత|Selvi सेल्वी செல்வி ಸೆಲ್ವಿ సెల్వి|Saravanan सरवणन சரவணன் ಸರವಣನ್ శరవణన్
Valli वल्ली வள்ளி ವಳ್ಳಿ వల్లి|Farook फ़ारूक ஃபரூக் ಫಾರೂಕ್ ఫరూక్|Lakshmi लक्ष्मी லட்சுமி ಲಕ್ಷ್ಮಿ లక్ష్మి|Antony एंटनी அந்தோணி ಆಂಟನಿ ఆంటోనీ|Anitha अनीता அனிதா ಅನಿತಾ అనిత|Mani मणि மணி ಮಣಿ మణి
Prakash प्रकाश பிரகாஷ் ಪ್ರಕಾಶ್ ప్రకాష్|Palani पलनी பழனி ಪಳನಿ పళని|Chitra चित्रा சித்ரா ಚಿತ್ರಾ చిత్ర|Venkat वेंकट வெங்கட் ವೆಂಕಟ್ వెంకట్|Pandi पांडी பாண்டி ಪಾಂಡಿ పాండి|Vignesh विग्नेश விக்னேஷ் ವಿಘ್ನೇಶ್ విఘ్నేష్
Sangeetha संगीता சங்கீதா ಸಂಗೀತಾ సంగీత|Gokul गोकुल கோகுல் ಗೋಕುಲ್ గోకుల్|Karthik कार्तिक கார்த்திக் ಕಾರ್ತಿಕ್ కార్తీక్|Divya दिव्या திவ்யா ದಿವ್ಯಾ దివ్య|Vijay विजय விஜய் ವಿಜಯ್ విజయ్|Harpreet हरप्रीत ஹர்ப்ரீத் ಹರ್‌ಪ್ರೀತ್ హర్‌ప్రీత్
Manjunath मंजूनाथ மஞ்சுநாத் ಮಂಜುನಾಥ್ మంజునాథ్|Srinivas श्रीनिवास ஸ்ரீனிவாஸ் ಶ್ರೀನಿವಾಸ್ శ్రీనివాస్|Selvam सेल्वम செல்வம் ಸೆಲ್ವಂ సెల్వం|Sunita सुनीता சுனிதா ಸುನೀತಾ సునీత|Irfan इरफ़ान இர்ஃபான் ಇರ್ಫಾನ್ ఇర్ఫాన్|Ravi रवि ரவி ರವಿ రవి
Geeta गीता கீதா ಗೀತಾ గీత|Pooja पूजा பூஜா ಪೂಜಾ పూజ|Raju राजू ராஜு ರಾಜು రాజు|Deepa दीपा தீபா ದೀಪಾ దీప|Arul अरुल அருள் ಅರುಳ್ అరుళ్|Bablu बबलू பப்லு ಬಬ್ಲು బబ్లూ
Balwinder बलविंदर பல்விந்தர் ಬಲ್ವಿಂದರ್ బల్వీందర్|Naveen नवीन நவீன் ನವೀನ್ నవీన్|Meena मीना மீனா ಮೀನಾ మీనా|Kiran किरण கிரண் ಕಿರಣ್ కిరణ్|Yusuf यूसुफ़ யூசுப் ಯೂಸುಫ್ యూసుఫ్|Sanjay संजय சஞ்சய் ಸಂಜಯ್ సంజయ్
Rekha रेखा ரேகா ರೇಖಾ రేఖ|Priya प्रिया பிரியா ಪ್ರಿಯಾ ప్రియ|Mahesh महेश மகேஷ் ಮಹೇಶ್ మహేష్|Rohit रोहित ரோஹித் ರೋಹಿತ್ రోహిత్|Swathi स्वाति ஸ்வாதி ಸ್ವಾತಿ స్వాతి"""
SPELT = {x.split()[0]: dict(zip(("hi-IN", "ta-IN", "kn-IN", "te-IN"), x.split()[1:])) for x in _SPELT.replace("\n", "|").split("|")}

# How the voice should sound in each language. Everyday speech, not the language of notices and news.
STYLE = {
    "ta-IN": """Speak like a friendly Tamil supervisor on the phone: respectful spoken Tamil with -ங்க ("சரிங்க", "வாங்க", "சொல்லுங்க"), never written Tamil and never sharp short orders.
Good: "நாளைக்கு parotta shift கொஞ்சம் பாத்துக்க முடியுமாங்க?" · "சரிங்க, பரவால்ல." · "₹1200 extra வரும்ங்க, சரியா?" · "பதிவு பண்ணிட்டேன், நாளைக்கு பாக்கலாம்." · "கேக்கலைங்க, இன்னொரு தடவ சொல்லுங்க."
Never say: அவர்களே, போயிட்டு வாங்க, சம்மதிக்கிறீர்களா, உறுதிப்படுத்தவும், தங்களுக்கு, விடுங்க, கவனமா இருங்க, உதவி வேணுமா after every answer. Call people by name only, without சார் or மேடம். Their pay record is "கணக்கு", not hisaab. Only when they have said bye, answer "சரிங்க, வெச்சிடறேன்" and nothing after it. When nobody is missing say "எல்லாரும் வராங்க", never "யாரும் வரல". Someone who hasn't confirmed is "இன்னும் confirm பண்ணல", never "வரல". Say "சரியா?" or "ஓகேவா?" when you need a yes.
Keep these in English letters because everyone says them that way: shift, leave, extra, advance, limit, parotta, biryani, dosa, meals, counter, service, manager, confirm.""",
    "hi-IN": """Speak like a friendly supervisor at a dhaba: everyday spoken Hindi with आप and जी, never news Hindi. Speak of yourself as कर रहा हूँ. You don't know if they're a man or a woman, so never use कैसे/कैसी, आए/आई or सकते/सकती about them.
Good: "कल tandoor की shift देख पाएँगे क्या?" · "कोई बात नहीं, आराम कीजिए।" · "₹1200 extra मिलेगा, ठीक है?" · "पक्का कर दिया, कल मिलते हैं।" · "आवाज़ कट गई, एक बार फिर बोलिए।"
Never say: कृपया, सहायता, उपलब्ध, पुष्टि, स्वीकार, क्या मैं आपकी मदद कर सकता हूँ after every answer. Their pay record is "हिसाब". Someone who hasn't confirmed is "अभी पक्का नहीं किया", never "नहीं आ रहे".
Keep these in English letters because everyone says them that way: shift, leave, extra, advance, limit, tandoor, biryani, curry, counter, service, manager, confirm.""",
    "kn-IN": """Speak like a friendly Bengaluru supervisor on the phone: everyday spoken Kannada with -ರಿ and ಅವರು, never written Kannada.
Good: "ನಾಳೆ tandoor shift ನೋಡ್ಕೊಳ್ಳೋಕೆ ಆಗುತ್ತಾ?" · "ಪರವಾಗಿಲ್ಲ ಬಿಡಿ." · "₹1200 extra ಸಿಗುತ್ತೆ, ಸರಿನಾ?" · "ಸೇವ್ ಮಾಡಿದ್ದೀನಿ, ನಾಳೆ ಸಿಗೋಣ." · "ಸರಿಯಾಗಿ ಕೇಳಿಸ್ಲಿಲ್ಲ, ಇನ್ನೊಂದ್ಸಲ ಹೇಳಿ."
Never say: ದಯವಿಟ್ಟು, ಸಹಾಯ ಬೇಕೇ, ಲಭ್ಯವಿದ್ದೀರಾ, ದೃಢೀಕರಿಸಿ. Their pay record is "ಲೆಕ್ಕ", not hisaab.
Keep these in English letters because everyone says them that way: shift, leave, extra, advance, limit, tandoor, biryani, curry, counter, service, manager, confirm.""",
    "te-IN": """Speak like a friendly Telugu supervisor on the phone: everyday spoken Telugu with మీరు and అండి, never written Telugu.
Good: "రేపు tandoor shift చూసుకోగలరా అండి?" · "పర్లేదు అండి." · "₹1300 extra వస్తుంది, సరేనా?" · "సేవ్ చేశాను, రేపు కలుద్దాం." · "సరిగ్గా వినపడలేదు, ఇంకోసారి చెప్పండి."
Never say: దయచేసి, సహాయం కావాలా after every answer, అందుబాటులో, ధృవీకరించండి. Their pay record is "లెక్క", not hisaab.
Keep these in English letters because everyone says them that way: shift, leave, extra, advance, limit, tandoor, biryani, curry, counter, service, manager, confirm.""",
}

# How a call opens: who it's from and who asked for it. First when that person started the call, then when it went out for them on its own.
# Earlier calls in a sample restaurant, in the words people used, each line with its English: asking for cover, then a manager asking about advances.
OLD_CALLS = {
    "ta-IN": (("நாளைக்கு {w} வர முடியல. {st} shift பாத்துக்க முடியுமாங்க?", "எவ்வளவு கிடைக்கும்?", "₹{rs} extra வரும்ங்க.", "அதுக்கு பதிலா இன்னொரு நாள் leave எடுத்துக்கலாம்ங்க.", "சரி, வரேன்"),
              ("யாரெல்லாம் advance வாங்கியிருக்காங்க?", "{a} ₹{x}, {b} ₹{y} வாங்கியிருக்காங்க. வேற ஏதாவது பாக்கணுமா?", "இல்ல, போதும்")),
    "hi-IN": (("कल {w} नहीं आ पा रहे। {st} की shift देख लेंगे क्या?", "कितना मिलेगा?", "₹{rs} extra मिलेंगे।", "इसके बदले किसी और दिन छुट्टी ले सकते हैं।", "ठीक है, आ जाऊँगा"),
              ("किस-किस ने advance लिया है?", "{a} ने ₹{x} और {b} ने ₹{y} लिए हैं। और कुछ देखना है?", "नहीं, बस इतना ही")),
    "te-IN": (("రేపు {w} రావడం లేదు. {st} shift చూసుకోగలరా అండి?", "ఎంత వస్తుంది?", "₹{rs} extra వస్తుంది అండి.", "దానికి బదులు ఇంకో రోజు leave తీసుకోవచ్చు అండి.", "సరే, వస్తాను"), None),
}
OLD_ENGLISH = (("{w} can't come tomorrow. Can you take the {st} shift?", "What will I get?", "₹{rs} extra.", "You can take another day off for it.", "Okay, I'll come"),
               ("Who has taken an advance?", "{a} took ₹{x} and {b} took ₹{y}. Anything else?", "No, that's all"))
HELLO = {
    "en-IN": ("Hi {who}, calling from {place}. {by} asked me to call you.", "Hi {who}, calling from {place}, for {by}."),
    "hi-IN": ("नमस्ते {who} जी, {place} से बोल रहा हूँ। {by} जी ने आपको कॉल करने को कहा है।", "नमस्ते {who} जी, {place} से बोल रहा हूँ, {by} जी की तरफ़ से।"),
    "ta-IN": ("வணக்கம் {who}, {place}-ல இருந்து பேசறேன். {by} உங்களை கூப்பிட சொன்னாங்க.", "வணக்கம் {who}, {place}-ல இருந்து {by} சார்பா பேசறேன்."),
    "kn-IN": ("ನಮಸ್ಕಾರ {who}, {place} ಇಂದ ಮಾತಾಡ್ತಿದ್ದೀನಿ. {by} ಅವರು ನಿಮಗೆ ಕಾಲ್ ಮಾಡೋಕೆ ಹೇಳಿದ್ರು.", "ನಮಸ್ಕಾರ {who}, {place} ಇಂದ {by} ಅವರ ಪರವಾಗಿ ಮಾತಾಡ್ತಿದ್ದೀನಿ."),
    "te-IN": ("నమస్తే {who} గారు, {place} నుంచి మాట్లాడుతున్నాను. {by} గారు మీకు కాల్ చేయమన్నారు.", "నమస్తే {who} గారు, {place} నుంచి {by} గారి తరఫున మాట్లాడుతున్నాను."),
}
