"""The Hinglish vocabulary the reader knows, kept as plain data.

Everything here is lower-case Latin. Devanagari words are transliterated first
(see text.py), so "पेटी" and "peti" meet in the same table.
"""

NUMBERS = {
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "panch": 5,
    "paanch": 5, "pach": 5, "che": 6, "chhe": 6, "chah": 6, "chhah": 6, "cheh": 6,
    "saat": 7, "sat": 7, "aath": 8, "ath": 8, "nau": 9, "das": 10, "dus": 10,
    "gyarah": 11, "barah": 12, "baara": 12, "pandrah": 15, "pandra": 15, "bees": 20,
    "bis": 20, "pachis": 25, "pachees": 25, "tees": 30, "tis": 30, "chalis": 40,
    "chalees": 40, "pachas": 50, "pachaas": 50, "saath": 60, "sattar": 70,
    "assi": 80, "nabbe": 90,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20,
    "aadha": 0.5, "adha": 0.5, "aadhi": 0.5, "adhi": 0.5, "half": 0.5,
    "dedh": 1.5, "derh": 1.5, "dhai": 2.5, "dhaai": 2.5, "adhai": 2.5,
    "sava": 1.25, "sawa": 1.25,
}
MULTIPLIERS = {"sau": 100, "hundred": 100, "hazar": 1000, "hajar": 1000,
               "hazaar": 1000, "thousand": 1000}

# "do" is both the number two and the verb "give". After one of these stems it is
# always the verb: "bhej do", "kar do", "likh do".
VERB_STEMS = {"bhej", "bhejwa", "bhijwa", "bhijva", "de", "kar", "kr", "dila", "likh",
              "laga", "rakh", "bata", "pahucha", "pahuncha", "dal", "daal", "bhejwaa",
              "karwa", "krwa", "hata", "chhod", "chod", "rehne", "rahne", "badha", "bana"}

CASE_UNITS = {"peti", "petti", "petiya", "petiyan", "peity", "carton", "cartoon", "cartons",
              "cartan", "kartan", "kartun", "ctn", "case", "cases", "box", "boxes",
              "bori", "bora", "boriya", "katta", "katte", "bag", "bags"}
PIECE_UNITS = {"packet", "packets", "paket", "paiket", "pket", "pkt", "pkts", "pack", "packs",
               "piece", "pieces", "pis", "pic", "pics", "pcs", "pc", "nag", "dana", "bottle", "bottles",
               "botal", "unit", "units"}
DOZEN_UNITS = {"darjan", "darzan", "dozen", "dozens", "dz", "dazan"}
UNCLEAR_UNITS = {"dabba", "dabbe", "dibba", "dibbe"}     # a carton to some shops, a packet to others
UNITS = ({w: None for w in UNCLEAR_UNITS} | {w: "case" for w in CASE_UNITS} | {w: "piece" for w in PIECE_UNITS}
         | {w: "dozen" for w in DOZEN_UNITS})

# Weights and volumes, as (multiplier to grams or millilitres, family).
MEASURES = {
    "kg": (1000, "g"), "kgs": (1000, "g"), "kilo": (1000, "g"), "kilogram": (1000, "g"),
    "kejee": (1000, "g"), "keji": (1000, "g"),
    "g": (1, "g"), "gm": (1, "g"), "gms": (1, "g"), "gram": (1, "g"), "grams": (1, "g"),
    "graam": (1, "g"),
    "l": (1000, "ml"), "ltr": (1000, "ml"), "lt": (1000, "ml"), "litre": (1000, "ml"),
    "liter": (1000, "ml"), "litar": (1000, "ml"), "ml": (1, "ml"),
}

# After one of these, a number is a time or a head count, not a quantity.
NOT_COUNTED = {"baje", "bje", "am", "pm", "log", "aadmi", "din", "days", "ghante", "minute", "min", "tarikh"}
RUPEE = {"rs", "rupay", "rupaye", "rupaya", "rupee", "rupees", "rupe", "inr", "mrp"}
WALA = {"wala", "wali", "wale", "vala", "vali", "vale", "waala", "waali", "waale"}
SMALL = {"chota", "chhota", "choti", "chhoti", "chote", "small", "chotu"}
BIG = {"bada", "badi", "bade", "bara", "bari", "large", "big"}

NEGATE = {"mat", "cancel", "hata", "hatao", "hatado", "nahi", "nahin", "nhi", "nai", "remove",
          "without", "chhod", "chod", "bina", "rehne", "rahne", "band"}
INSTEAD = {"jagah", "jagh", "instead", "badle"}
YES = {"haan", "han", "ha", "haa", "yes", "ok", "okay", "sahi", "pakka", "confirm", "ji",
       "theek", "thik", "thek", "bilkul", "yup", "hanji", "correct"}
ADDING = {"aur", "bhi", "extra", "add", "jod", "plus", "also", "sath"}

PAY_WORDS = {"payment", "paid", "gpay", "phonepe", "phonpe", "upi", "paytm", "neft", "imps", "rtgs",
             "transfer", "transferred", "jama", "paisa", "paise", "cheque", "check", "cash",
             "googlepay", "bheema", "bhim"}
PAST_VERBS = {"diya", "diye", "dia", "di", "kiya", "kiye", "kia", "bheja", "bheje", "dala",
              "daala", "sent", "done", "gaya", "gya", "chuka", "liya"}
ASKING = {"kya", "kitna", "kitne", "kitni", "bata", "batao", "bataiye", "batana", "what", "how", "tell"}
PRICE_WORDS = {"rate", "bhav", "bhaw", "price", "kimat", "keemat", "daam", "dam", "ret"}
STOCK_WORDS = {"stock", "available", "milega", "milegi", "milenge", "milega", "uplabdh", "avl"}
BALANCE_WORDS = {"baki", "baaki", "bakaya", "balance", "hisab", "hisaab", "outstanding", "udhar",
                 "udhaar", "due", "khata"}
TROUBLE_WORDS = {"damage", "damaged", "kharab", "expiry", "expired", "expire", "return", "wapas",
                 "wapis", "toota", "tuta", "tooti", "phata", "fata", "phati", "galat", "wrong",
                 "missing", "complaint", "leak", "shikayat"}
ARRIVED = {"aaya", "aayi", "aaye", "aya", "ayi", "aye", "mila", "mili", "mile", "pahucha",
           "pahuncha", "received", "pahunchi"}

DAY_WORDS = {"aaj": 0, "today": 0, "abhi": 0, "urgent": 0, "turant": 0, "jaldi": 0, "asap": 0,
             "kal": 1, "tomorrow": 1, "tmrw": 1, "tomorow": 1, "parso": 2, "parson": 2}
WEEKDAYS = {"monday": 0, "somvar": 0, "somwar": 0, "tuesday": 1, "mangalvar": 1, "mangalwar": 1,
            "wednesday": 2, "budhvar": 2, "budhwar": 2, "thursday": 3, "guruvar": 3, "guruwar": 3,
            "friday": 4, "shukravar": 4, "shukrawar": 4, "saturday": 5, "shanivar": 5,
            "shaniwar": 5, "sunday": 6, "ravivar": 6, "raviwar": 6, "itwar": 6}

AND_WORDS = {"aur", "or", "and", "evam", "tatha", "plus", "phir", "fir", "saath", "sath"}

# Hindi words that carry no order information. Leaving a word out of this list is safe:
# it is then reported as "not read", never dropped in silence.
FILLER_HI = {
    "bhai", "bhaiya", "bhaiyya", "bhaya", "bhaisahab", "sahab", "saab", "seth", "sethji", "ji",
    "namaste", "namaskar", "pranam", "salam", "salaam", "ram", "radhe", "jai", "shri",
    "bhej", "bhejna", "bhejo", "bhejiye", "bhejiyega", "bhejdo", "bhejdena", "bhejwa", "bhijwa",
    "bhijva", "bhijwana", "dena", "dedo", "dijiye", "dijiyega", "dijie", "de", "dila", "dilwa",
    "kar", "kr", "karo", "karna", "kardo", "krdo", "kijiye", "karwa", "likh", "likhna", "likhlo",
    "likho", "lo", "lena", "laga", "lagana", "lagao", "rakh", "rakhna", "bata", "batao",
    "batana", "bataiye", "pahucha", "pahuncha", "pahunchana", "dal", "daal", "dalo", "daalna",
    "chahiye", "chaiye", "chahie", "chaheye", "chahiyee", "mangta", "mangwana", "manga",
    "mujhe", "hame", "hume", "hamko", "humko", "mere", "mera", "meri", "hamara", "hamare",
    "aap", "aapka", "aapke", "apna", "apne", "hum", "ham", "main", "ka", "ki", "ke", "ko", "se",
    "me", "mein", "par", "pe", "tak", "hai", "h", "hain", "he", "ho", "hoga", "hogi", "tha", "thi", "bhi",
    "hi", "to", "toh", "ye", "yeh", "wo", "woh", "is", "us", "sab", "sabhi", "bas", "sirf", "kya",
    "na", "re", "are", "arre", "yaar", "dukan", "dukaan", "maal", "mal", "saman", "samaan", "samman",
    "khatam", "khtm", "khali", "kuch", "koi", "ho", "hua", "hu", "kaise", "kaisa", "gaya", "gya", "gayi", "raha", "rahi", "rha", "wahi", "vahi", "isme",
    "usme", "do", "dono", "teeno", "jaldi", "subah", "shaam", "sham", "dopahar", "raat", "baje",
    "dunga", "denge", "dege", "dungi", "karunga", "krunga", "kitna", "kitne", "kitni", "thoda",
    "jara", "zara", "please", "nag", "ek", "wale", "bacha", "nikal", "taiyar", "ready", "baad",
    "ab", "abhi", "phir", "fir", "lekin", "magar", "baar", "pichli", "pichla", "pichle", "dhanyavad",
    "shukriya", "badha", "bana", "chal", "chalo", "achha", "accha", "acha", "suno", "suniye",
}
FILLER_EN = {
    "hi", "hello", "hey", "sir", "madam", "dear", "good", "morning", "evening", "afternoon",
    "please", "pls", "plz", "kindly", "send", "give", "need", "want", "require", "required",
    "order", "orders", "deliver", "delivery", "dispatch", "by", "for", "of", "the", "a", "an",
    "i", "we", "you", "my", "our", "me", "us", "to", "and", "also", "with", "at", "on", "in",
    "it", "is", "are", "be", "can", "will", "would", "like", "each", "make", "only", "just",
    "thanks", "thank", "thx", "same", "last", "time", "as", "but", "add", "extra", "x", "no",
    "qty", "quantity", "nos", "new", "item", "items", "list", "this", "that", "from", "have",
    "has", "not", "did", "how", "much", "what", "do", "store", "shop", "today", "repeat", "regular",
    "previous", "usual", "total", "call", "number",
}
# "good" is a greeting word but also half of "Good Day"; text.py joins "good day" first.
FILLER = FILLER_HI | FILLER_EN

# Two-word names that must stay together, or that would collide with units and greetings.
JOINED = {("parle", "g"): "parleg", ("parle", "ji"): "parleg", ("parle", "jee"): "parleg",
          ("good", "day"): "goodday", ("gud", "day"): "goodday", ("gud", "de"): "goodday",
          ("clinic", "plus"): "clinicplus", ("klinik", "plas"): "clinicplus",
          ("red", "label"): "redlabel", ("google", "pay"): "googlepay",
          ("phone", "pe"): "phonepe", ("g", "pay"): "gpay", ("marie", "gold"): "mariegold"}

# Phrases that mean "send what I took last time".
REPEAT = [("same", "order"), ("same", "as"), ("same", "last"), ("last", "time"), ("last", "order"),
          ("last", "wala"), ("pichli", "baar"), ("pichhli", "baar"), ("pichli", "bar"), ("pichle", "baar"),
          ("pichla", "order"), ("pichla", "wala"), ("wahi", "order"), ("wahi", "saman"), ("wahi", "samaan"),
          ("wahi", "sab"), ("wahi", "maal"), ("wahi", "bhej"), ("vahi", "order"), ("same", "bhej"),
          ("same", "saman"), ("same", "samaan"), ("same", "maal"), ("repeat", "order"), ("order", "repeat"),
          ("repeat", "kar"), ("repeat", "last"), ("previous", "order"), ("usual", "order"), ("regular", "order"),
          ("same", "hi"), ("pichhla", "order"), ("same", "to"), ("sem", "order")]
