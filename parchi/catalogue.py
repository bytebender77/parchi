"""Demo catalogue for a fictional distributor. Prices, stock and tax rates are sample data.

price: rupees per piece, before GST. size: grams or millilitres. case: pieces in one peti
(for loose sugar the "piece" is a kilogram and the case is a 50 kg bori).
words: extra names a shopkeeper might use for the item.
"""
FIELDS = ("sku", "name", "category", "size", "family", "mrp", "price", "gst", "hsn", "case",
          "stock", "words")

ROWS = [
    ("MAG70", "Maggi Masala Noodles 70g", "noodles", 70, "g", 14, 11.80, 5, "1902", 96, 620, "maggi noodles nudals masala"),
    ("MAG140", "Maggi Masala Noodles 140g", "noodles", 140, "g", 28, 23.70, 5, "1902", 48, 900, "maggi noodles nudals masala"),
    ("MAG280", "Maggi Masala Noodles 280g", "noodles", 280, "g", 56, 47.20, 5, "1902", 24, 300, "maggi noodles nudals masala"),
    ("YIP65", "Yippee Magic Masala 65g", "noodles", 65, "g", 14, 11.40, 5, "1902", 96, 700, "yippee yipi noodles nudals"),
    ("PAR5", "Parle-G Biscuit Rs 5", "biscuit", 55, "g", 5, 4.20, 5, "1905", 144, 1900, "parleg parle biscuit biskut"),
    ("PAR10", "Parle-G Biscuit Rs 10", "biscuit", 110, "g", 10, 8.40, 5, "1905", 72, 3000, "parleg parle biscuit biskut"),
    ("MON10", "Parle Monaco Rs 10", "biscuit", 63, "g", 10, 8.30, 5, "1905", 72, 1100, "monaco parle biscuit biskut namkeen"),
    ("GDB10", "Good Day Butter Rs 10", "biscuit", 60, "g", 10, 8.50, 5, "1905", 72, 420, "goodday butter britannia biscuit biskut"),
    ("GDC10", "Good Day Cashew Rs 10", "biscuit", 58, "g", 10, 8.50, 5, "1905", 72, 1400, "goodday cashew kaju britannia biscuit biskut"),
    ("MAR10", "Marie Gold Rs 10", "biscuit", 75, "g", 10, 8.50, 5, "1905", 72, 1200, "mariegold marie mari britannia biscuit biskut"),
    ("SUR500", "Surf Excel Easy Wash 500g", "detergent", 500, "g", 72, 57.00, 18, "3402", 24, 700, "surf excel detergent powder"),
    ("SUR1K", "Surf Excel Easy Wash 1kg", "detergent", 1000, "g", 142, 112.50, 18, "3402", 12, 64, "surf excel detergent powder"),
    ("WHL1K", "Wheel Active Powder 1kg", "detergent", 1000, "g", 72, 57.20, 18, "3402", 12, 480, "wheel vheel detergent powder"),
    ("GHD1K", "Ghadi Detergent 1kg", "detergent", 1000, "g", 74, 58.60, 18, "3402", 12, 40, "ghadi ghari detergent powder"),
    ("RIN10", "Rin Bar Rs 10", "detergent", 130, "g", 10, 7.90, 18, "3402", 100, 1600, "rin bar detergent tikiya"),
    ("VIM10", "Vim Bar Rs 10", "dishwash", 120, "g", 10, 7.90, 18, "3402", 96, 260, "vim bar bartan"),
    ("LUX100", "Lux Rose Soap 100g", "soap", 100, "g", 38, 32.00, 5, "3401", 72, 1100, "lux laks rose soap sabun"),
    ("LIF100", "Lifebuoy Total Soap 100g", "soap", 100, "g", 34, 28.60, 5, "3401", 72, 1000, "lifebuoy laifboy soap sabun"),
    ("DET75", "Dettol Original Soap 75g", "soap", 75, "g", 38, 32.20, 5, "3401", 72, 640, "dettol detol soap sabun"),
    ("COL100", "Colgate Strong Teeth 100g", "toothpaste", 100, "g", 64, 54.00, 5, "3306", 72, 700, "colgate kolget toothpaste paste manjan"),
    ("COL200", "Colgate Strong Teeth 200g", "toothpaste", 200, "g", 118, 99.80, 5, "3306", 36, 420, "colgate kolget toothpaste paste manjan"),
    ("CLP1", "Clinic Plus Sachet Re 1", "shampoo", 6, "ml", 1, 0.80, 5, "3305", 960, 9600, "clinicplus clinic shampoo sachet pouch"),
    ("PCO100", "Parachute Coconut Oil 100ml", "hair oil", 100, "ml", 45, 38.00, 5, "3305", 60, 600, "parachute perashut nariyal coconut oil tel"),
    ("PCO200", "Parachute Coconut Oil 200ml", "hair oil", 200, "ml", 88, 74.50, 5, "3305", 40, 360, "parachute perashut nariyal coconut oil tel"),
    ("TSA1K", "Tata Salt 1kg", "salt", 1000, "g", 28, 24.60, 0, "2501", 25, 130, "tata salt namak"),
    ("TTP250", "Tata Tea Premium 250g", "tea", 250, "g", 130, 112.00, 5, "0902", 40, 400, "tata tea premium chai chaipatti patti"),
    ("RED250", "Red Label Tea 250g", "tea", 250, "g", 135, 116.00, 5, "0902", 40, 70, "redlabel brooke tea chai chaipatti patti"),
    ("AAT5", "Aashirvaad Atta 5kg", "atta", 5000, "g", 265, 236.00, 5, "1101", 6, 240, "aashirvaad ashirwad atta aata flour"),
    ("AAT10", "Aashirvaad Atta 10kg", "atta", 10000, "g", 515, 459.00, 5, "1101", 3, 120, "aashirvaad ashirwad atta aata flour"),
    ("FMO1", "Fortune Mustard Oil 1L", "edible oil", 1000, "ml", 185, 164.00, 5, "1514", 12, 600, "fortune mustard sarso sarson kachi ghani oil tel"),
    ("FSO1", "Fortune Soyabean Oil 1L", "edible oil", 1000, "ml", 155, 137.00, 5, "1507", 12, 720, "fortune soyabean soya refined refain oil tel"),
    ("SUGL", "Sugar loose (per kg)", "sugar", None, None, None, 42.50, 5, "1701", 50, 700, "sugar chini cheeni shakkar"),
    ("KUR10", "Kurkure Masala Munch Rs 10", "snacks", 40, "g", 10, 8.20, 5, "2106", 120, 330, "kurkure kurkura munch"),
    ("LAY10", "Lays Magic Masala Rs 10", "snacks", 24, "g", 10, 8.20, 5, "2005", 120, 1700, "lays layes chips"),
    ("HAL200", "Haldiram Bhujia 200g", "snacks", 200, "g", 55, 46.50, 5, "2106", 40, 360, "haldiram bhujia sev namkeen"),
    ("EVH100", "Everest Haldi Powder 100g", "spices", 100, "g", 38, 32.50, 5, "0910", 80, 640, "everest haldi turmeric powder"),
    ("EVM100", "Everest Tikhalal Mirch 100g", "spices", 100, "g", 58, 49.50, 5, "0904", 80, 560, "everest mirch mirchi tikhalal chilli powder"),
]


def rows() -> list[dict]:
    return [dict(zip(FIELDS, r)) for r in ROWS]
