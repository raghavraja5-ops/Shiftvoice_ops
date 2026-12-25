"""The demo restaurant. Everything here is sample data; suppliers, guests and phone numbers are fictional."""

OUTLETS = {
    "indiranagar": {"name": "Indiranagar", "tables": {"R1": 2, "R2": 4, "R3": 4, "R4": 6, "R5": 8, "M1": 2, "M2": 4, "M3": 10}},
    "koramangala": {"name": "Koramangala", "tables": {"R1": 2, "R2": 4, "R3": 6, "R4": 8, "M1": 2, "M2": 4, "M3": 4}},
}

# Names people say, in the scripts Sarvam writes them in.
ITEMS = {
    "mutton": {"name": "Mutton", "kind": "ingredient", "supplier": "meat", "order": 8, "unit": "kg", "rate": 780,
               "say": ["mutton", "gosht", "मटन", "गोश्त", "மட்டன்", "ಮಟನ್", "మటన్"]},
    "chicken": {"name": "Chicken", "kind": "ingredient", "supplier": "meat", "order": 12, "unit": "kg", "rate": 260,
                "say": ["chicken", "murgh", "चिकन", "मुर्गा", "சிக்கன்", "ಚಿಕನ್", "చికెన్"]},
    "paneer": {"name": "Paneer", "kind": "ingredient", "supplier": "dairy", "order": 6, "unit": "kg", "rate": 380,
               "say": ["paneer", "panir", "पनीर", "பன்னீர்", "பனீர்", "ಪನೀರ್", "ಪನ್ನೀರ್", "పనీర్"]},
    "fish": {"name": "Fish", "kind": "ingredient", "supplier": "fish", "order": 5, "unit": "kg", "rate": 540,
             "say": ["fish", "machli", "machhli", "meen", "मछली", "फिश", "मीन", "மீன்", "ಮೀನು", "ಫಿಶ್", "చేప"]},
    "milk": {"name": "Milk", "kind": "ingredient", "supplier": "dairy", "order": 20, "unit": "litre", "rate": 56,
             "say": ["milk", "doodh", "दूध", "मिल्क", "பால்", "ಹಾಲು", "పాలు"]},
    "tandoor": {"name": "Tandoor", "kind": "equipment",
                "say": ["tandoor", "tandur", "तंदूर", "तन्दूर", "தந்தூர்", "தந்தூரி அடுப்பு", "ತಂದೂರ್", "తందూర్"]},
}

DISHES = {
    "mutton_biryani": {"name": "Mutton Biryani", "course": "Biryani", "price": 700, "veg": False, "needs": ["mutton"], "swap": ["chicken_biryani", "butter_chicken"],
                       "say": ["mutton biryani", "मटन बिरयानी", "மட்டன் பிரியாணி", "ಮಟನ್ ಬಿರಿಯಾನಿ", "మటన్ బిర్యానీ"]},
    "chicken_biryani": {"name": "Chicken Biryani", "course": "Biryani", "price": 480, "veg": False, "needs": ["chicken"], "swap": ["mutton_biryani", "butter_chicken"],
                        "say": ["chicken biryani", "चिकन बिरयानी", "சிக்கன் பிரியாணி", "ಚಿಕನ್ ಬಿರಿಯಾನಿ", "చికెన్ బిర్యానీ"]},
    "ghee_roast": {"name": "Ghee Roast Mutton", "course": "Mains", "price": 620, "veg": False, "needs": ["mutton"], "swap": ["chicken_65", "butter_chicken"],
                   "say": ["ghee roast mutton", "mutton ghee roast", "ghee roast", "घी रोस्ट", "நெய் ரோஸ்ட்", "ಘೀ ರೋಸ್ಟ್"]},
    "butter_chicken": {"name": "Butter Chicken", "course": "Mains", "price": 460, "veg": False, "needs": ["chicken"], "swap": ["paneer_butter", "meen_kuzhambu"],
                       "say": ["butter chicken", "बटर चिकन", "பட்டர் சிக்கன்", "ಬಟರ್ ಚಿಕನ್"]},
    "chicken_65": {"name": "Chicken 65", "course": "Starters", "price": 320, "veg": False, "needs": ["chicken"], "swap": ["paneer_tikka", "meen_kuzhambu"],
                   "say": ["chicken 65", "चिकन 65", "சிக்கன் 65", "ಚಿಕನ್ 65"]},
    "meen_kuzhambu": {"name": "Meen Kuzhambu", "course": "Mains", "price": 520, "veg": False, "needs": ["fish"], "swap": ["butter_chicken", "chicken_65"],
                      "say": ["meen kuzhambu", "meen kulambu", "fish curry", "मीन कुलम्बु", "फिश करी", "மீன் குழம்பு", "ಮೀನು ಸಾರು"]},
    "paneer_tikka": {"name": "Paneer Tikka", "course": "Starters", "price": 340, "veg": True, "needs": ["paneer", "tandoor"], "swap": ["dal_makhani", "masala_dosa"],
                     "say": ["paneer tikka", "पनीर टिक्का", "பன்னீர் டிக்கா", "ಪನೀರ್ ಟಿಕ್ಕಾ"]},
    "paneer_butter": {"name": "Paneer Butter Masala", "course": "Mains", "price": 360, "veg": True, "needs": ["paneer"], "swap": ["dal_makhani", "masala_dosa"],
                      "say": ["paneer butter masala", "paneer butter", "पनीर बटर मसाला", "பன்னீர் பட்டர் மசாலா", "ಪನೀರ್ ಬಟರ್ ಮಸಾಲಾ"]},
    "butter_naan": {"name": "Butter Naan", "course": "Breads and dosa", "price": 80, "veg": True, "needs": ["tandoor"], "swap": ["masala_dosa"],
                    "say": ["butter naan", "naan", "नान", "बटर नान", "நான்", "ನಾನ್"]},
    "dal_makhani": {"name": "Dal Makhani", "course": "Mains", "price": 310, "veg": True, "needs": [], "swap": ["paneer_butter", "masala_dosa"],
                    "say": ["dal makhani", "daal makhani", "दाल मखनी", "தால் மக்கானி", "ದಾಲ್ ಮಖನಿ"]},
    "masala_dosa": {"name": "Masala Dosa", "course": "Breads and dosa", "price": 180, "veg": True, "needs": [], "swap": ["dal_makhani"],
                    "say": ["masala dosa", "dosa", "मसाला डोसा", "डोसा", "மசாலா தோசை", "தோசை", "ಮಸಾಲೆ ದೋಸೆ", "ದೋಸೆ"]},
    "filter_coffee": {"name": "Filter Coffee", "course": "Drinks", "price": 90, "veg": True, "needs": ["milk"], "swap": [],
                      "say": ["filter coffee", "coffee", "kaapi", "कॉफी", "फिल्टर कॉफी", "காபி", "ಕಾಫಿ"]},
}

# Words that could mean more than one thing. The bot asks instead of guessing.
AMBIGUOUS = {
    "biryani": {"say": ["biryani", "biriyani", "briyani", "बिरयानी", "பிரியாணி", "ಬಿರಿಯಾನಿ", "బిర్యానీ"], "options": ["mutton_biryani", "chicken_biryani"]},
}

SUPPLIERS = {
    "meat": {"name": "Anbu Fresh Meats", "contact": "Anbu"},
    "dairy": {"name": "Shree Krishna Dairy", "contact": "Ramesh"},
    "fish": {"name": "Coastal Catch Seafood", "contact": "Selvi"},
}

COURSES = ["Biryani", "Starters", "Mains", "Breads and dosa", "Drinks"]

# "online" is the restaurant's own menu page and is really connected. The other two need a person's tap.
CHANNELS = {"online": {"name": "Online menu", "auto": True},
            "swiggy": {"name": "Swiggy", "auto": False}, "zomato": {"name": "Zomato", "auto": False}}

NAME = "Spice Courtyard"
RULES = {"low_off": 2, "remind_min": 2, "alert_min": 4, "spend_limit": 10000, "swaps": {}}

PEOPLE = [
    # key, name, role, outlet, language
    ("cook", "Ramesh", "cook", "indiranagar", "hi-IN"),
    ("counter", "Farhan", "counter", "indiranagar", "hi-IN"),
    ("waiter", "Lakshmi", "waiter", "indiranagar", "en-IN"),
    ("manager", "Karthik", "manager", "indiranagar", "en-IN"),
    ("owner", "Meera", "owner", None, "en-IN"),
    ("cook2", "Basavaraj", "cook", "koramangala", "kn-IN"),
    ("manager2", "Divya", "manager", "koramangala", "en-IN"),
]

ORDERS = [
    # outlet, channel, code, guest, lines, minutes ago, state
    ("indiranagar", "table", "Table R4", "Sana", [["mutton_biryani", 2], ["butter_naan", 4]], 4, "new"),
    ("indiranagar", "swiggy", "Swiggy 4471", "Rohit", [["mutton_biryani", 1], ["dal_makhani", 1]], 2, "new"),
    ("indiranagar", "zomato", "Zomato 9026", "Priya", [["paneer_tikka", 2]], 3, "new"),
    ("indiranagar", "table", "Table M2", "Arjun", [["ghee_roast", 1], ["butter_naan", 2]], 14, "cooking"),
    ("indiranagar", "table", "Table R2", "Nisha", [["masala_dosa", 2], ["filter_coffee", 2]], 1, "new"),
    ("koramangala", "swiggy", "Swiggy 4480", "Dev", [["mutton_biryani", 1]], 3, "new"),
    ("koramangala", "table", "Table R3", "Ananya", [["meen_kuzhambu", 1], ["chicken_65", 1]], 6, "new"),
]

LANGS = {"en-IN": "English", "hi-IN": "Hindi", "ta-IN": "Tamil", "kn-IN": "Kannada"}
