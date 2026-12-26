"""Map emission factors to NACE divisions and a plain-language activity type.

Two routes:
  * Spend-based factors that carry a US industry code (NAICS-6, or the BEA/USEEIO
    codes used by Open CEDA) go through a NAICS -> NACE crosswalk (longest prefix wins).
  * Everything else (litres of diesel, kWh, flights, kg of flour, m3 of concrete...)
    goes through ordered keyword rules that pick the NACE division of the industry
    that supplies or performs that activity (diesel -> C19 refined petroleum,
    a hotel night -> I55 accommodation, a kWh of grid power -> D35).

The rules give NACE Rev. 2 division codes (division 45 included). build_factor_explorer.py turns them into
official NACE Rev. 2.1 divisions with Eurostat's correspondence table (nace_rev2_1.py). Codes are checked against
the official NACE Rev. 2 list (Eurostat, data/raw/nace_rev2_1/). Until 2026-12-08 they were checked against
data/nacecode_*.csv, a list from the owner's database that mixes Rev. 2 and Rev. 2.1 (DECISIONS.md D-006).
"""

from __future__ import annotations

import re
from pathlib import Path

NOT_MAPPED = "–"

# ─── NACE list ──────────────────────────────────────────────────────────────────


def load_nace(data_dir: Path) -> dict[str, dict]:
    """Return {code: {"title", "section", "level"}} for the official NACE Rev. 2 list (Eurostat).

    ``data_dir`` is the project's data folder; the list is read from Eurostat's correspondence table in
    data_dir/raw/nace_rev2_1/ (see nace_rev2_1.load_rev2).
    """
    import nace_rev2_1

    nodes = nace_rev2_1.load_rev2(data_dir / "raw" / "nace_rev2_1")
    parent = {code: p for code, _, _, p in nodes}

    def section_of(code: str) -> str:
        while parent.get(code):
            code = parent[code]
        return code

    return {code: {"title": title, "section": section_of(code), "level": lvl} for code, lvl, title, _ in nodes}


# ─── NAICS -> NACE crosswalk (division level; longest prefix wins) ─────────────
# Built from the NAICS 2017 and NACE Rev. 2.1 structures; where a NAICS industry
# spans several NACE divisions the dominant one is used.
_NAICS = {
    "111": "01", "112": "01", "113": "02", "1131": "02", "1132": "02", "1133": "02", "114": "03",
    "115": "01", "1153": "02",
    "211": "06", "2121": "05", "2122": "07", "2123": "08", "213": "09",
    "221": "35", "2211": "35", "2212": "35", "2213": "36", "22132": "37",
    "23": "41", "236": "41", "237": "42", "238": "43",
    "311": "10", "3121": "11", "3122": "12", "313": "13", "314": "13", "315": "14", "316": "15",
    "321": "16", "322": "17", "323": "18", "324": "19", "325": "20", "3254": "21", "326": "22",
    "327": "23", "331": "24", "332": "25", "333": "28", "334": "26", "335": "27",
    "3361": "29", "3362": "29", "3363": "29", "3364": "30", "3365": "30", "3366": "30", "3369": "30",
    "337": "31", "339": "32",
    "42": "46", "423": "46", "424": "46", "425": "46",
    "44": "47", "441": "45", "45": "47",
    "481": "51", "482": "49", "483": "50", "484": "49", "485": "49", "486": "49", "487": "49",
    "488": "52", "491": "53", "492": "53", "493": "52",
    "511": "58", "5111": "58", "5112": "58", "512": "59", "515": "60", "516": "60", "517": "61",
    "518": "63", "519": "63",
    "521": "64", "522": "64", "523": "66", "524": "65", "525": "64",
    "531": "68", "532": "77", "533": "77",
    "5411": "69", "5412": "69", "5413": "71", "5414": "74", "5415": "62", "5416": "70",
    "5417": "72", "5418": "73", "5419": "74", "54194": "75",
    "55": "70",
    "5611": "82", "5612": "82", "5613": "78", "5614": "82", "5615": "79", "5616": "80",
    "5617": "81", "5619": "82", "562": "38",
    "611": "85", "621": "86", "622": "86", "623": "87", "624": "88",
    "711": "90", "712": "91", "7132": "92", "713": "93",
    "721": "55", "722": "56",
    "811": "95", "8111": "45", "812": "96", "813": "94", "814": "97",
    "92": "84", "S0": "84", "GS": "84", "F0": "84",
}


def naics_to_nace(code: str) -> str | None:
    code = code.strip().upper()
    for n in range(len(code), 1, -1):
        hit = _NAICS.get(code[:n])
        if hit:
            return hit
    return None


_NAICS_IN_TEXT = re.compile(r"NAICS[ :]*([0-9]{3,6})|\(([0-9]{3,4}[0-9A-Z]{0,3}|S0[0-9A-Z]{4}|GS[0-9A-Z]{4})\)\s*$")

# ─── Activity types ─────────────────────────────────────────────────────────────

TOPICS = [
    "Fuels (combustion)", "Fuel upstream (well-to-tank)", "Electricity", "Heat, steam & cooling",
    "Passenger transport", "Freight transport", "Accommodation & food services", "Food & agriculture",
    "Materials & products", "Construction & buildings", "Mining & extraction", "Waste & water",
    "Refrigerants & other gases", "ICT & cloud", "Services", "Other",
]

# Activity type implied by a NACE division (used for spend-based rows).
_TOPIC_BY_DIV = {
    **{d: "Food & agriculture" for d in ("01", "02", "03", "10", "11", "12")},
    **{d: "Mining & extraction" for d in ("05", "06", "07", "08", "09")},
    "19": "Fuels (combustion)", "35": "Electricity", "36": "Waste & water", "37": "Waste & water",
    "38": "Waste & water", "39": "Waste & water",
    **{d: "Construction & buildings" for d in ("41", "42", "43")},
    "49": "Passenger transport", "50": "Freight transport", "51": "Passenger transport",
    "52": "Freight transport", "53": "Freight transport",
    "55": "Accommodation & food services", "56": "Accommodation & food services",
    **{d: "ICT & cloud" for d in ("61", "62", "63")},
}


def topic_for_division(div: str | None) -> str:
    if not div:
        return "Other"
    if div in _TOPIC_BY_DIV:
        return _TOPIC_BY_DIV[div]
    n = int(div) if div.isdigit() else 0
    if 13 <= n <= 33:
        return "Materials & products"
    return "Services"


# ─── Keyword rules: (regex, NACE division, activity type) — first match wins ──
_R = r"(?:^|[^a-zà-ÿ])"  # word start without \b quirks on accented text

# Diesel, petrol and jet fuel with some biofuel blended in are mostly fossil, so they go with refined petroleum (C19),
# not with biofuels (C20): "average biofuel blend", "incorporation 7 % de biodiesel", "inkl./ohne Biokraftstoffanteil",
# "Beimischung", "excluding biofuel portion", "blend B20", B7, E10, HVO30. Up to B50/E50 counts as a blend; E85, ED95,
# B100, E100 and HVO100 are (mostly) biofuel and stay in C20 (DECISIONS.md D-006).
_FOSSIL_LIQUID = (r"diesel|gazole|gasoil|gas oil|petrol|gasoline|benzin|bensin|essence|kerosene|k[ée]ros[èe]ne|jet fuel|"
                  r"ottokraftstoff|supercarburant|\bsp ?9[58]\b")
_BLEND_NUMBER = r"\b(?:b|e|hvo) ?-?(?:[2-9]|[1-4]\d|50)\b"
_BLEND_SIGN = (r"biofuel blend|\bblend\b|beimisch|biokraftstoffanteil|excluding biofuel|excl\.? biofuel|"
               r"incorporation (?:de )?\d+(?:[.,]\d+)? ?%|bijmeng|inblandning|innblanding|iblanding|" + _BLEND_NUMBER)
BLEND = rf"(?s)^(?=.*?(?:{_FOSSIL_LIQUID}))(?=.*?(?:{_BLEND_SIGN}))|\bblend\b\W{{0,3}}{_BLEND_NUMBER}"
_BLEND_RX = re.compile(BLEND)

RULES: list[tuple[str, str | None, str]] = [
    # ICT
    (r"\bcloud\b|data ?cent|vcpu|google cloud|\baws\b|azure|\bgcp\b|computing\b|hosting|\bserver", "63", "ICT & cloud"),
    # Gases (refrigerant leaks, GWP lists, process gases)
    (r"refrigerant|frigorig|koudemiddel|anaest|anesth|isoflur|sevoflur|desflur|\bhcfe|overige emissies|kältemittel|\bprg\b|\bgwp\b|\bhfc|\bhcfc|\bcfc|\bsf6|\bnf3|\bpfc|kyoto|fugitive|r-?\d{3}[a-z]?\b", "20", "Refrigerants & other gases"),
    # Freight, most specific first
    (r"air ?freight|fret a[ée]rien|luchtvracht|freight.{0,20}\bair\b|cargo.{0,10}(air|plane)", "51", "Freight transport"),
    (r"cargo ship|container ship|containerschip|tanker|bulk carrier|sea ?freight|inland waterway|barge|binnenvaart|zeevaart|kustvaart|fret maritime|fluvial|shipping|ro-ro|water transport|transport par eau|waterborne|marchandises > maritime", "50", "Freight transport"),
    (r"rail ?freight|freight train|goederentrein|fret ferroviaire|güterzug|güterbahn", "49", "Freight transport"),
    (r"postal|courier|messenger|parcel", "53", "Freight transport"),
    (r"warehous|storage facilit|entreposage", "52", "Freight transport"),
    # "marchandises > routier": ADEME's road freight per tonne-km, whose names carry the fuel ("Diesel routier ...")
    (r"\bhgv|truck|lorry|camion|poids lourd|\bvans?\b|delivery vehicles|freight|\bfret\b|goederenvervoer|güterverkehr|tonne.?km|\btkm\b|t\.km|trucking|logistic|vrachtwagen|lkw|marchandises > routier|transports? terrestres", "49", "Freight transport"),
    # Accommodation and food services
    (r"hotel|hôtel|accommodation|hébergement|room night|room per night|overnight stay|übernachtung", "55", "Accommodation & food services"),
    (r"restaurant|catering|canteen|cantine|\bmeals? served|repas servi", "56", "Accommodation & food services"),
    # Passenger transport
    (r"flight|aviation|a[ée]rien|avion|airline|air travel|long-haul|short-haul|air transport|vliegtuig|flugzeug|\bflug", "51", "Passenger transport"),
    (r"ferry|ferries|cruise|veerboot|fähre|passenger ship|personnes > maritime", "50", "Passenger transport"),
    (r"\brail|\btrain\b|\btrains\b|\btram|metro|underground|ferroviaire|\btrein|\bbahn|eurostar|\bter\b|\btgv", "49", "Passenger transport"),
    (r"\bbus\b|\bbuses\b|coach|autocar|autobus|\bcar\b|\bcars\b|passenger vehicle|voiture|motorbike|motorcycle|\bmoto\b|\bpkw|personenauto|personenvervoer|personenverkehr|passenger|taxi|scooter|bicycle|e-bike|commut|vehicle|\btravel|véhicule|mobilit|personnes > routier|transport guid[ée]", "49", "Passenger transport"),
    (r"sea transport", "50", "Freight transport"),  # vessels under "Sea transport" that are not ferries
    # Electricity, heat
    (r"\bt&d\b|transmission and distribution|grid loss|netverlies", "35", "Electricity"),
    (r"hydropower|nuclear power|wind power|solar (thermal )?power|photovoltaic power|power generation type|solarthermie|residual mix|supplier mix|production mix|reststrommix|comercializadora|retailer|klimadeklarasjon|varedeklarasjon|電気|electricit|électricit|elektri|\bstrom|\bgrid\b|power generation|electric power|egrid|subregion|kwh.{0,10}consum", "35", "Electricity"),
    (r"heat and steam|district heat|steam|vapeur|r[ée]seaux? de (chaleur|froid)|chaleur|fernwärme|warmte|stadsverwarming|district cooling|\bheat\b|\bcooling\b", "35", "Heat, steam & cooling"),
    # Waste and water
    (r"wastewater|waste water|eaux us[ée]es|sewage|assainissement|afvalwater|abwasser|sewerage", "37", "Waste & water"),
    (r"water supply|drinking water|tap water|eau potable|leidingwater|trinkwasser|water treatment|mains water", "36", "Waste & water"),
    (r"recycl|compost|landfill|incinerat|enfouissement|d[ée]chet|\bwaste|afval|abfall|disposal|anaerobic digestion|end of life|end-of-life|fin de vie", "38", "Waste & water"),
    # Mining
    (r"coal mining|mining of coal", "05", "Mining & extraction"),
    (r"oil and gas extraction|crude petroleum|extraction of (crude|natural gas)", "06", "Mining & extraction"),
    (r"metal ore|iron ore|mining of metal", "07", "Mining & extraction"),
    (r"quarr|\bmining\b|gravel|\bsand\b|aggregates? extraction", "08", "Mining & extraction"),
    # Agriculture (primary production) before food products
    (r"livestock|enteric|manure|lisier|fumier|\bper head\b|alpaca|sheep|swine|\bpigs?\b|dairy cattle|beef cattle|élevage|cheptel|fertili[sz]|engrais|dünger|kunstmest|\bsoils?\b|sols agricoles|crop residue|\blime\b|\burea\b|rice cultivation|agricultur|farming|\bcrops?\b", "01", "Food & agriculture"),
    (r"forest|forêt|for[eê]ts|\butcf\b|land use|lulucf|logging|afforest|deforest|\bwald", "02", "Food & agriculture"),
    (r"fishing|aquaculture|\bp[eê]che\b|fisheries", "03", "Food & agriculture"),
    # Raw produce -> crop growing (A01); processed food -> C10
    (r"(fruit|vegetable|l[ée]gume|apple|pomme|banana|banane|tomat|potato|pomme de terre|carrot|carotte|onion|oignon|lettuce|laitue|cabbage|chou|berr|grape|raisin|orange|lemon|citron|melon|almond|amande|walnut|noix|hazelnut|beans?|haricot|\bpeas?\b|lentil|lentille|chickpea|wheat|bl[ée]|rice|\briz\b|maize|ma[iï]s|\bcorn\b|oats?|avoine|barley|orge|soy|soja|rapeseed|colza|sunflower|tournesol|sugar beet|betterave|cane).{0,40}\b(raw|crue?s?|fresh|frais|fra[iî]che|rå)\b", "01", "Food & agriculture"),
    (r"beverage|boisson|\bdrink|\bbeer|bi[eè]re|\bbier\b|\bwine|\bvin\b|\bwijn|coffee|caf[ée]\b|\btea\b|\bthé\b|juice|\bjus\b|soda|spirits|alcohol|whisk|vodka|liqueur|bottled water|eau min[ée]rale|sparkling", "11", "Food & agriculture"),
    (r"tobacco|tabac|cigarette", "12", "Food & agriculture"),
    (r"\bmeat|viande|vlees|fleisch|\bbeef|b[oœ]uf|\bveal|veau|\bpork|\bporc|\blamb|agneau|mutton|chicken|poulet|poultry|volaille|turkey|dinde|sausage|saucisse|\bham\b|jambon|bacon|\bfish|poisson|seafood|shrimp|crevette|prawn|salmon|saumon|tuna|thon|cod\b|cabillaud|mussel|moule|oyster|huître|dairy|\bmilk|\blait|\bmelk|cheese|fromage|\bkaas|butter|beurre|yogh?o?urt|cream|crème|\beggs?\b|\bœufs?\b|\boeufs?\b|bread|\bpain|bakery|baker|flour|farine|pasta|p[âa]tes|noodle|cereal|c[ée]r[ée]ale|biscuit|cookie|cake|g[âa]teau|pastry|p[âa]tisserie|chocolate|chocolat|cocoa|cacao|sugar|sucre|honey|miel|confection|jam\b|confiture|\boil\b.{0,15}(olive|palm|soy|rapeseed|sunflower|vegetable)|(olive|palm|soy|rapeseed|sunflower|vegetable).{0,10}\boil\b|margarine|\bfood|aliment|\bmeal|\bplat\b|\bplats\b|snack|sauce|soup|soupe|pizza|sandwich|salad|salade|dessert|ice cream|glace|fruit|vegetable|l[ée]gume|nuts?\b|\bnoix|\bbeans?\b|lentil|potato|tomat|rice|\briz\b|agro|ingredient|condiment|spice|aides culinaires|culinary|\bsalt\b|\bsel\b|herbs?\b|vinegar|vinaigre|épice|baby food|infant", "10", "Food & agriculture"),
    # Fuels
    (r"\bwtt\b|well.to.tank|ketenemissies|vorkette|upstream (emissions|of fuel)|amont", None, "Fuel upstream (well-to-tank)"),
    (r"orimulsion|\bethane\b|black liquor|sulphite lyes|natural gas|gaz naturel|aardgas|erdgas|\bcng\b|\blng\b|town ?gas|city gas|都市ガス|biomethane|biométhane|\bgas network|gas grid|gas distribution", "35", "Fuels (combustion)"),
    (BLEND, "19", "Fuels (combustion)"),  # blends before the biofuel rule
    (r"bio-?diesel|bio-?ethanol|\bhvo\b|biofuel|biocarburant|biokraftstoff|bio-?gas|bio-?propane|bioliquid|e85|\bfame\b|"
     r"\b(?:b|e|hvo|fame|rme) ?100\b|\bed ?95\b", "20", "Fuels (combustion)"),
    (r"wood pellet|pellets?|wood chip|plaquettes|bois.?[ée]nergie|bûche|firewood|log wood|biomass|biomasse|bioenerg|straw|stro|miscanthus", "16", "Fuels (combustion)"),
    (r"hydrogen|hydrogène|waterstof|wasserstoff|ammonia|ammoniac", "20", "Fuels (combustion)"),
    (r"\bcoke\b|coking coal|coke oven", "19", "Fuels (combustion)"),
    (r"coal|charbon|lignite|braunkohle|steenkool|bruinkool|anthracite|bituminous|\bpeat|tourbe|\bturf\b", "05", "Fuels (combustion)"),
    (r"diesel|gasoil|gas oil|petrol|gasoline|benzine|\bbenzin|essence|kerosene|k[ée]ros[èe]ne|jet fuel|jet a|avgas|fuel oil|fioul|heating oil|heizöl|stookolie|naphtha|bunker|marine (gas|diesel|fuel)|\blpg\b|\bgpl\b|propane|butane|autogas|\boil\b|petroleum|p[ée]trole|refinery|lubricant|bitumen|asphalt|paraffin|white spirit", "19", "Fuels (combustion)"),
    (r"\bfuels?\b|combustible|brandstof|brennstoff|energy carrier|energiedrager|energieträger|\bgas\b|\bgaz\b", "19", "Fuels (combustion)"),
    # Construction products and buildings
    (r"construction of|building construction|civil engineering|construction services|road construction|residential building|non-?residential|demolition|génie civil|bâtiment neuf|tiefbau|hochbau", "41", "Construction & buildings"),
    (r"insulation|isolant|isolation|dämm|isolatie|mineral wool|laine (de verre|de roche|minérale)|rock ?wool|glass ?wool", "23", "Construction & buildings"),
    (r"\beps\b|\bxps\b|\bpur\b|\bpir\b|polyurethane|polystyren|foam", "22", "Construction & buildings"),
    (r"concrete|b[ée]ton|\bbeton|cement|ciment|zement|mortar|mortier|\bmörtel|brick|brique|\bziegel|baksteen|masonry|ma[çc]onnerie|plaster|pl[âa]tre|gypsum|gips|screed|chape|estrich|aggregate|granulat|\bstone|\bpierre|natural stone|tile|carrelage|fliese|ceramic|c[ée]ramique|keramik|clay|argile|\blime\b|chaux|kalk|glass|verre|\bglas|glazing|vitrage|mineral building", "23", "Construction & buildings"),
    (r"window|fen[êe]tre|fenster|door|porte|\btür|façade|facade|curtain wall|roof|toiture|\bdach|floor|plancher|\bboden|ceiling|plafond|\bdecke|stair|escalier|\btreppe|elevator|ascenseur|\baufzug|building component|bauteil", "43", "Construction & buildings"),
    # Materials and manufactured products
    (r"\bsteel|acier|\bstahl|\bstaal|\biron\b|\bfer\b|fonte|ferro|rebar|reinforc|armature|bewehrung|alumin|copper|cuivre|kupfer|\bzinc|\bzink|\blead\b|\bplomb|nickel|\btin\b|\bétain|brass|laiton|bronze|\bmetals?\b|m[ée]taux|m[ée]tal|metall|smelting", "24", "Materials & products"),
    (r"fabricated metal|metal structure|fastener|screw|vis\b|\bbolt|nail|clou|wire|tréfil|profile|profil|sheet metal|t[ôo]le|blech|\bcan\b|\bcans\b|canette|metal packaging", "25", "Materials & products"),
    (r"pharma|medicine|médicament|drug|vaccine", "21", "Materials & products"),
    (r"plastic|plastique|kunststof|kunststoff|polymer|polym[èe]re|polyeth|polyprop|\bpvc|polystyr|\bpet\b|\bhdpe|\bldpe|\babs\b|\bpe\b|\bpp\b|rubber|caoutchouc|gummi|rubber|nylon|polyamide|resin|r[ée]sine|tyre|tire|pneu|membrane|sealing|bitum", "22", "Materials & products"),
    (r"chemical|chimi|chemie|chemisch|nitric|sulphuric|sulfuric|chlorine|soda ash|carbonate|paint|peinture|\bfarbe|\bverf|coating|lacquer|varnish|adhesive|colle|klebstoff|lijm|sealant|solvent|solvant|detergent|lessive|soap|savon|cosmetic|cosm[ée]tique|fertili[sz]er manufactur|explosive|ink\b|encre|\bacid\b|acide|methanol|ethylene|propylene|benzene|styrene|caprolactam|titanium dioxide|carbon black", "20", "Materials & products"),
    (r"paper|papier|\bpapel|cardboard|carton|karton|corrugated|packaging|emballage|verpackung|verpakking|\bpulp|pâte à papier|tissue|newsprint", "17", "Materials & products"),
    (r"printing|imprim|druck|drukwerk", "18", "Materials & products"),
    (r"\bwood|\bbois|\bholz|\bhout|timber|lumber|plywood|contreplaqu|osb\b|particle ?board|fibreboard|\bmdf|\bclt\b|glulam|cork|liège|kork|parquet|sawn|scierie", "16", "Materials & products"),
    (r"furniture|meuble|möbel|meubel|\bchair|chaise|\bsofa|canapé|mattress|matelas|\bdesk|bureau\b|kitchen unit|cuisine équipée", "31", "Materials & products"),
    (r"clothing|clothes|v[êe]tement|apparel|garment|kleding|bekleidung|t-shirt|shirt|jeans|trouser|pantalon|dress|robe|jacket|veste|sweater|pull|underwear|sock", "14", "Materials & products"),
    (r"leather|cuir|leder|footwear|chaussure|schuh|schoen|\bshoes?\b|\bboots?\b|\bbags?\b|handbag|sac\b", "15", "Materials & products"),
    (r"textile|textiel|cotton|coton|baumwolle|katoen|\bwool|laine|\bwolle|fabric|tissu|\bstoff|fibre|fiber|\byarn|\bfil\b|linen|\blin\b|polyester|viscose|carpet|tapis|teppich", "13", "Materials & products"),
    (r"computer|laptop|ordinateur|smartphone|\bphone|t[ée]l[ée]phone|tablet|tablette|\bscreen|[ée]cran|monitor|moniteur|\btv\b|television|t[ée]l[ée]vis|electronic|[ée]lectronique|semiconductor|\bchip|printed circuit|photovoltaic|\bpv\b|solar (panel|module)|panneau solaire|camera|optical|\bled\b", "26", "Materials & products"),
    (r"electrical equipment|appliance|[ée]lectrom[ée]nager|household equipment|battery|batteries|batterie|accu|lamp|lampe|lighting|[ée]clairage|cable|c[âa]ble|kabel|wiring|refrigerator|fridge|r[ée]frig[ée]rateur|freezer|cong[ée]lateur|washing machine|lave-|dishwasher|oven|four\b|microwave|vacuum cleaner|aspirateur|electric motor|transformer|transformateur|switchgear|inverter|onduleur", "27", "Materials & products"),
    (r"machinery|machine|engine|moteur|turbine|pump|pompe|\bpumpe|compressor|compresseur|boiler|chaudi[èe]re|kessel|ketel|heat pump|pompe à chaleur|wärmepumpe|warmtepomp|hvac|ventilation|air condition|climatis|radiator|radiateur|heizkörper|tractor|tracteur|crane|grue|forklift|chariot|tool|outil|werkzeug", "28", "Materials & products"),
    (r"motor vehicle|automobile|car manufactur|vehicle parts|auto parts|trailer|remorque|car body|carrosserie", "29", "Materials & products"),
    (r"aircraft|a[ée]ronef|ship ?building|construction navale|railway rolling|locomotive|bicycle manufactur|aerospace|autres mat[ée]riels de transport", "30", "Materials & products"),
    (r"toy|jouet|spielzeug|jewel|bijou|sports goods|article de sport|medical (device|instrument)|musical instrument|broom|brush|brosse", "32", "Materials & products"),
    (r"repair|r[ée]paration|maintenance|installation of machinery", "33", "Services"),
    # Services
    (r"\bretail|supermarket|\bstores?\b|\bshops?\b|commerce de d[ée]tail|einzelhandel", "47", "Services"),
    (r"wholesale|commerce de gros|großhandel|groothandel", "46", "Services"),
    (r"insurance|assurance|versicherung|verzekering|pension fund", "65", "Services"),
    (r"bank|financ|credit|crédit|investment|investissement|asset management|financed emissions", "64", "Services"),
    (r"real estate|immobilier|immobilien|vastgoed|property|propriété|building operation|\boffice building", "68", "Services"),
    (r"rental|leasing|location de|vermietung|verhuur", "77", "Services"),
    (r"legal|juridique|\blaw\b|notary|accounting|comptab|audit|tax prep", "69", "Services"),
    (r"consult|management|conseil|beratung|advies|head office", "70", "Services"),
    (r"architect|engineering services|ingénierie|technical testing|inspection|analysis lab", "71", "Services"),
    (r"research|recherche|forschung|onderzoek|r&d|scientific", "72", "Services"),
    (r"advertis|publicit|marketing|market research|public relations|werbung|reclame", "73", "Services"),
    (r"employment|staffing|recruit|int[ée]rim|travail temporaire", "78", "Services"),
    (r"travel agenc|tour operator|reservation|agence de voyage", "79", "Services"),
    (r"security|s[ée]curit[ée]|guard|investigation", "80", "Services"),
    (r"cleaning|nettoyage|reinigung|schoonmaak|landscap|paysag|facility services|building services", "81", "Services"),
    (r"office|bureautique|administrative|administratif|call cent|business support|secretar", "82", "Services"),
    (r"government|public administration|administration publique|defen[cs]e|d[ée]fense|militar|police|social security", "84", "Services"),
    (r"education|[ée]ducation|school|[ée]cole|university|universit[ée]|teaching|enseignement|training|formation", "85", "Services"),
    (r"health|hospital|h[ôo]pital|sant[ée]|medical service|doctor|m[ée]decin|dentist|clinic|clinique|krankenhaus|ziekenhuis", "86", "Services"),
    (r"care home|nursing home|residential care|ehpad|pflegeheim", "87", "Services"),
    (r"social work|action sociale|child care|childcare|cr[èe]che|day care", "88", "Services"),
    (r"museum|mus[ée]e|library|biblioth[èe]que|heritage|patrimoine|archive", "91", "Services"),
    (r"arts|performing|th[ée][âa]tre|theatre|theater|concert|cinema|cin[ée]ma|festival", "90", "Services"),
    (r"gambling|betting|casino|lottery", "92", "Services"),
    (r"(?<!tran)(?<!pas)sport|fitness|gym|recreation|loisir|amusement|leisure|swimming|piscine|ski\b|golf|stadium", "93", "Services"),
    (r"membership|association|religious|church|union|syndicat|political", "94", "Services"),
    (r"laundry|blanchisserie|hairdress|coiffure|beauty|beaut[ée]|funeral|pompes fun[èe]bres|personal service|wellness|spa\b", "96", "Services"),
    (r"telecom|t[ée]l[ée]com|mobile network|internet access|broadband|fixed line|telefon", "61", "ICT & cloud"),
    (r"software|logiciel|programming|it services|computer services|informatique|digital services|\bsaas\b", "62", "ICT & cloud"),
    (r"publishing|[ée]dition|books?\b|livres?\b|newspaper|journal|magazine|zeitung", "58", "Services"),
    (r"film|movie|video|vid[ée]o|music|musique|sound recording|streaming", "59", "Services"),
    (r"broadcast|radio|television channel|news agency", "60", "Services"),
    (r"service|achats de services|dienstleistung|diensten", None, "Services"),
]
_COMPILED = [(re.compile(p), div, topic) for p, div, topic in RULES]

# Spend-based commodity/service names without an industry code (e.g. OpenIO-Canada),
# checked before the general rules.
SPEND_RULES = [(re.compile(p), d, t) for p, d, t in [
    (r"rental of .*real estate|real estate|owner-occupied|imputed rent", "68", "Services"),
    (r"clothing|apparel|hosiery|footwear|textile|fabrics|yarn", "14", "Materials & products"),
    (r"air passenger|air transportation", "51", "Passenger transport"),
    (r"motor gasoline|diesel fuel|fuel oil|jet fuel|petroleum products|asphalt|lubricants|refined petroleum|propane|butane", "19", "Fuels (combustion)"),
    (r"electric motors|generators|transformers|switchgear|batteries|electric lighting|household appliances|wire and cable", "27", "Materials & products"),
    (r"passenger cars|trucks|\bvans\b|sport utility|motor vehicle|automobiles|trailers|motor homes|travel trailers|campers|\bbuses\b|tires|brake|engines and engine parts|transmission and power train", "29", "Materials & products"),
    (r"wheat|canola|rapeseed|oilseed|grains?\b|cattle|calves|hogs|live animals|floriculture|nursery|furskins|cannabis|fresh fruit|vegetables|potatoes|eggs in shell|unprocessed milk", "01", "Food & agriculture"),
    (r"animal feed|imputed feed|grain and oilseed products|flour|bakery|meat products|dairy products|sugar|confection", "10", "Food & agriculture"),
    (r"distilled liquor|beer|wine|soft drinks", "11", "Food & agriculture"),
    (r"ores and concentrates|\bores\b", "07", "Mining & extraction"),
    (r"potash|diamonds|sand|gravel|stone|salt", "08", "Mining & extraction"),
    (r"water delivered|water works", "36", "Waste & water"),
    (r"industrial buildings|commercial buildings|institutional buildings|residential buildings|\bbuildings\b(?! and dwellings)", "41", "Construction & buildings"),
    (r"highways|roads|streets|bridges|tunnels|pipelines construction|engineering construction|transportation construction", "42", "Construction & buildings"),
    (r"\bships\b|boats|aircraft|railway rolling|other transportation equipment", "30", "Materials & products"),
    (r"navigational|guidance instruments|communications equipment|audio and video equipment", "26", "Materials & products"),
    (r"bearings|fans, blowers|industrial and commercial fans|pumps|compressors", "28", "Materials & products"),
    (r"\bhardware\b|guns|ammunition|munitions|cutlery|hand tools", "25", "Materials & products"),
    (r"perfumes|toiletries|dyes|pigments|industrial gases|fertilizers|pesticides|soaps|cleaning compounds", "20", "Materials & products"),
    (r"diapers|feminine hygiene|sanitary paper|paper products", "17", "Materials & products"),
    (r"blinds|shades|curtain|partitions|shelving|lockers|furniture", "31", "Materials & products"),
    (r"\bsigns\b|miscellaneous manufactured|medical equipment|jewellery|toys|sporting goods", "32", "Materials & products"),
    (r"printed products|printing", "18", "Materials & products"),
    (r"periodicals|published products|books|newspapers", "58", "Services"),
    (r"audio recording|copyright|motion picture", "59", "Services"),
    (r"communications networks|telecommunication", "61", "ICT & cloud"),
    (r"air specialty|air transportation", "51", "Passenger transport"),
    (r"moving services|trucking|\bbus\b|\btransit\b|taxi|rail transportation|truck transportation", "49", "Freight transport"),
    (r"grain storage|parking|warehousing|road transportation support|other transportation support", "52", "Freight transport"),
    (r"rooming and boarding|accommodation", "55", "Accommodation & food services"),
    (r"scenic and sightseeing|tour services|travel arrangement", "79", "Services"),
    (r"used consumer goods|retail", "47", "Services"),
    (r"deposit intermediation|loan intermediation|mortgage intermediation|holding company|mutual funds|securities dealing|banking", "64", "Services"),
    (r"insurance", "65", "Services"),
    (r"photographic services|specialized design|design services", "74", "Services"),
    (r"veterinary", "75", "Services"),
    (r"facilities and other support|services for buildings|janitorial|landscaping", "81", "Services"),
    (r"tuition|universities|schools|education", "85", "Services"),
    (r"ambulance|dental|physician|medical laboratory|diagnostic|hospital|health", "86", "Services"),
    (r"residential and nursing care|nursing care", "87", "Services"),
    (r"babysitting|child day-care|social assistance", "88", "Services"),
    (r"grant-making|civic|professional and similar organi|non-profit|religious", "94", "Services"),
    (r"hair care|aesthetic|personal care|laundry|funeral", "96", "Services"),
    (r"private household services", "97", "Services"),
]]

# Per-source rules: BAFA's German list of materials (chemicals, metals, minerals).
SOURCE_RULES = {
    "de_bafa_eew_co2_factors": ([(re.compile(p), d, t) for p, d, t in [
        (r"erz\b|erzkonz|konzentrat|bauxit|ilmenit|chromit", "07", "Mining & extraction"),
        (r"kies|kaolin|bentonit|dolomit|talk|quarz|perlit|bims|schiefer|splitt|trass|vermikulit|silikate|kieselgur|gesteinsmehl|graphit|phosphate|kalisalz|salz|schmirgel|sillimanit|hüttensand|torf|mineralien", "08", "Mining & extraction"),
        (r"\(?(pb|fe|au|ag|cu|sn|zn|ti|pt|pd|rh|co|li|mg|mn|mo|ni|w|ta|in|ga|sb|bi|tl|hg)\)?$|blei|eisen\b|gold|silber|kupfer|zinn|zink|titan|platin|palladium|rhodium|kobalt|lithium|magnesium\b|mangan\b|molybdän\b|nickel|wolfram|tantal|indium|gallium|antimon|wismut|thallium|quecksilber|messing|alumin", "24", "Materials & products"),
        (r"silizium für elektronik|\bsi\b", "26", "Materials & products"),
        (r"baumwoll", "13", "Materials & products"),
        (r"spanplatte", "16", "Materials & products"),
        (r"zellstoff", "17", "Materials & products"),
        (r"steinwolle|schamott", "23", "Materials & products"),
        (r"polyamid|kautschuk|epoxidharz", "22", "Materials & products"),
        (r"zucker|stärke|pflanzliche öle|tiermehl", "10", "Food & agriculture"),
        (r"wasser", "36", "Waste & water"),
        (r"koks|altöl|schmieröl|hydrauliköl|propan\b|methan|ethan\b", "19", "Fuels (combustion)"),
    ]], ("20", "Materials & products")),
}

# Sources whose rows all belong to one place (when the keywords can't tell).
SOURCE_DEFAULTS = {
    "agribalyse_3_2_synthese": ("10", "Food & agriculture"),
    "agribalyse_3_2_etapes": ("10", "Food & agriculture"),
    "concito_big_climate_database": ("10", "Food & agriculture"),
    "su_eatable_life": ("10", "Food & agriculture"),
    "owid_poore_nemecek_food": ("10", "Food & agriculture"),
    "wrap_emission_factor_database_v2": ("10", "Food & agriculture"),
    "hestia_aggregated": ("01", "Food & agriculture"),
    "oekobaudat": ("23", "Construction & buildings"),
    "chsb_hotel_index_2026": ("55", "Accommodation & food services"),
    "google_cloud_region_carbon": ("63", "ICT & cloud"),
    "cloud_carbon_footprint_coefficients": ("63", "ICT & cloud"),
}
# Sources that are entirely grid electricity, whatever the wording.
ELECTRICITY_SOURCES = {
    "ember_yearly_electricity", "ember_monthly_electricity", "jrc_com_ef_national_electricity_generation_2026",
    "jrc_com_ef_national_electricity_2024", "aib_european_residual_mix_2025", "co2js_electricity_maps_yearly",
    "ifi_default_grid_factors", "us_epa_egrid2023_summary_tables", "ca_eccc_nir_annex7_electricity",
    "in_cea_co2_baseline_v22_db", "jp_moe_denki_coefficient_r08", "no_nve_stromdeklarasjoner",
    "jp_moe_denki_coefficient_r07", "jp_moe_denki_coefficient_r06", "jp_moe_denki_coefficient_r05",
    "jp_moe_denki_coefficient_r04", "aib_european_residual_mix_2024", "aib_european_residual_mix_2023",
    "aib_european_residual_mix_2022", "au_cer_designated_generation_2024_25", "au_cer_designated_generation_2023_24",
    "es_miteco_calculadora_hc", "us_green_e_residual_mix", "sg_datagov_grid_ef_2005_2020", "sg_ema_grid_ef",
}

# Process emissions by industry (regulation annexes and national inventories): the table says which industry it is
# about, and single words in the activity would mislead the keyword rules ("lime" the fruit, "soda ash" the drink,
# "straw" pulping liquor, "aluminium ... PFC"). First match wins, on "category | activity" in lower case.
PROCESS_SOURCES = {"ca_eccc_nir_annex6_ef", "eu_mrr_2018_2066", "us_ecfr_40cfr98",
                   "ipcc_2006_gl_v3_ch2_mineral", "ipcc_2006_gl_v3_ch3_chemical", "ipcc_2006_gl_v3_ch4_metal"}
_M = "Materials & products"
PROCESS_RULES = [(re.compile(p), d, t) for p, d, t in [
    (r"coal mining", "05", "Mining & extraction"),
    (r"wastewater", "37", "Waste & water"),
    (r"pulping liquor", "17", "Fuels (combustion)"),
    (r"glass production|glass furnace", "23", _M),
    (r"other process uses of carbonates|carbonate decomposition", "23", _M),
    (r"non-energy use.*\| *(?:petrochemical|naphtha|lubricat|petroleum|ethane|propane|butane)", "19", _M),
    (r"\| *coke production", "19", _M),
    (r"iron and steel|ferroalloy|metals \(|metal industry", "24", _M),
    (r"soda ash|urea", "20", _M),
    (r"mineral products|mineral industry|lime production", "23", _M),
    (r"chemical|caprolactam|glyox", "20", _M),
]]


# Container headings that name several things at once ("food, ready meals and drinks")
# and would otherwise send every row under them to the first keyword they contain.
_GENERIC = re.compile(
    r"produits agro-alimentaires, plats pr[ée]par[ée]s et boissons|achats de biens|achats de services|"
    r"ratios mon[ée]taires|statistiques territoriales|"
    # life-cycle stage / EN 15804 module suffixes added to AGRIBALYSE and ÖKOBAUDAT names
    r"· stage: [^·]*|· module (?:A1-A3|[A-D]\d?)(?: \([^)]*\))?")


_CN = re.compile(r"\(CN (\d{4})")


# ─── EXIOBASE 3 products (200) → NACE Rev. 2.1 division ──────────────────────
# The numbers in EXIOBASE names, e.g. "Textiles (17)", are NACE Rev. 1.1 / CPA 2002 codes and
# differ from Rev. 2.1 (electricity 40 → 35, motor vehicles 34 → 29), so names are mapped one by one.
# Topic None = the division's default activity type.
F, M, W = "Fuels (combustion)", "Materials & products", "Waste & water"
_EXIO_EXACT = {
    **{n: ("01", None) for n in (
        "paddy rice", "wheat", "cereal grains nec", "vegetables, fruit, nuts", "oil seeds",
        "sugar cane, sugar beet", "plant-based fibers", "crops nec", "cattle", "pigs", "poultry",
        "meat animals nec", "animal products nec", "raw milk", "wool, silk-worm cocoons",
        "manure (conventional treatment)", "manure (biogas treatment)")},
    "products of forestry, logging and related services (02)": ("02", None),
    "fish and other fishing products; services incidental of fishing (05)": ("03", None),
    **{n: ("05", None) for n in ("anthracite", "coking coal", "other bituminous coal", "sub-bituminous coal",
                                 "lignite/brown coal")},
    **{n: ("06", None) for n in (
        "crude petroleum and services related to crude oil extraction, excluding surveying",
        "natural gas and services related to natural gas extraction, excluding surveying",
        "natural gas liquids", "other hydrocarbons")},
    **{n: ("07", None) for n in (
        "uranium and thorium ores (12)", "iron ores", "copper ores and concentrates", "nickel ores and concentrates",
        "aluminium ores and concentrates", "precious metal ores and concentrates",
        "lead, zinc and tin ores and concentrates", "other non-ferrous metal ores and concentrates")},
    **{n: ("08", None) for n in (
        "peat", "stone", "sand and clay",
        "chemical and fertilizer minerals, salt and other mining and quarrying products n.e.c.")},
    **{n: ("10", None) for n in (
        "products of meat cattle", "products of meat pigs", "products of meat poultry", "meat products nec",
        "products of vegetable oils and fats", "dairy products", "processed rice", "sugar", "food products nec",
        "fish products")},
    "beverages": ("11", None),
    "tobacco products (16)": ("12", None),
    "textiles (17)": ("13", None),
    "wearing apparel; furs (18)": ("14", None),
    "leather and leather products (19)": ("15", None),
    "wood and products of wood and cork (except furniture); articles of straw and plaiting materials (20)": ("16", None),
    "pulp": ("17", None),
    "paper and paper products": ("17", None),
    "printed matter and recorded media (22)": ("18", None),
    **{n: ("19", F) for n in (
        "coke oven coke", "gas coke", "coal tar", "motor gasoline", "aviation gasoline", "gasoline type jet fuel",
        "kerosene type jet fuel", "kerosene", "gas/diesel oil", "heavy fuel oil", "refinery gas",
        "liquefied petroleum gases (lpg)", "refinery feedstocks", "ethane", "naphtha", "white spirit & sbp",
        "lubricants", "bitumen", "paraffin waxes", "petroleum coke", "non-specified petroleum products",
        "patent fuel", "bkb/peat briquettes", "coke oven gas")},
    "nuclear fuel": ("24", M),
    "plastics, basic": ("20", M),
    "n-fertiliser": ("20", M),
    "p- and other fertiliser": ("20", M),
    "chemicals nec": ("20", M),
    "charcoal": ("20", F),
    "additives/blending components": ("20", F),
    **{n: ("20", F) for n in ("biogasoline", "biodiesels", "other liquid biofuels")},
    "rubber and plastic products (25)": ("22", None),
    **{n: ("23", None) for n in (
        "glass and glass products", "ceramic goods", "bricks, tiles and construction products, in baked clay",
        "cement, lime and plaster", "other non-metallic mineral products")},
    **{n: ("24", None) for n in (
        "basic iron and steel and of ferro-alloys and first products thereof", "precious metals",
        "aluminium and aluminium products", "lead, zinc and tin and products thereof", "copper products",
        "other non-ferrous metal products", "foundry work services")},
    **{n: ("24", F) for n in ("blast furnace gas", "oxygen steel furnace gas")},
    "fabricated metal products, except machinery and equipment (28)": ("25", None),
    "machinery and equipment n.e.c. (29)": ("28", None),
    "office machinery and computers (30)": ("26", None),
    "electrical machinery and apparatus n.e.c. (31)": ("27", None),
    "radio, television and communication equipment and apparatus (32)": ("26", None),
    "medical, precision and optical instruments, watches and clocks (33)": ("26", None),
    "motor vehicles, trailers and semi-trailers (34)": ("29", None),
    "other transport equipment (35)": ("30", None),
    "furniture; other manufactured goods n.e.c. (36)": ("31", None),
    "secondary raw materials": ("38", W),
    "bottles for treatment, recycling of bottles by direct reuse": ("38", W),
    "transmission services of electricity": ("35", "Electricity"),
    "distribution and trade services of electricity": ("35", "Electricity"),
    **{n: ("35", F) for n in ("gas works gas", "biogas", "distribution services of gaseous fuels through mains")},
    "steam and hot water supply services": ("35", "Heat, steam & cooling"),
    "collected and purified water, distribution services of water (41)": ("36", W),
    "construction work (45)": ("41", "Construction & buildings"),
    "sale, maintenance, repair of motor vehicles, motor vehicles parts, motorcycles, motor cycles parts and accessoiries": ("45", "Services"),
    "retail trade services of motor fuel": ("47", "Services"),
    "wholesale trade and commission trade services, except of motor vehicles and motorcycles (51)": ("46", "Services"),
    "retail trade services, except of motor vehicles and motorcycles; repair services of personal and household goods (52)": ("47", "Services"),
    "hotel and restaurant services (55)": ("55", None),
    "railway transportation services": ("49", "Passenger transport"),
    "other land transportation services": ("49", "Freight transport"),
    "transportation services via pipelines": ("49", "Freight transport"),
    "sea and coastal water transportation services": ("50", "Freight transport"),
    "inland water transportation services": ("50", "Freight transport"),
    "air transport services (62)": ("51", "Passenger transport"),
    "supporting and auxiliary transport services; travel agency services (63)": ("52", "Freight transport"),
    "post and telecommunication services (64)": ("61", "ICT & cloud"),
    "financial intermediation services, except insurance and pension funding services (65)": ("64", None),
    "insurance and pension funding services, except compulsory social security services (66)": ("65", None),
    "services auxiliary to financial intermediation (67)": ("66", None),
    "real estate services (70)": ("68", None),
    "renting services of machinery and equipment without operator and of personal and household goods (71)": ("77", None),
    "computer and related services (72)": ("62", "ICT & cloud"),
    "research and development services (73)": ("72", None),
    "other business services (74)": ("74", None),
    "public administration and defence services; compulsory social security services (75)": ("84", None),
    "education services (80)": ("85", None),
    "health and social work services (85)": ("86", None),
    "membership organisation services n.e.c. (91)": ("94", None),
    "recreational, cultural and sporting services (92)": ("93", None),
    "other services (93)": ("96", None),
    "private households with employed persons (95)": ("97", None),
    "extra-territorial organizations and bodies": ("99", None),
}
# Families: re-processing of secondary materials goes with the material made; waste treatment to 37/38.
_EXIO_PATTERNS = [(re.compile(p), d, t) for p, d, t in [
    (r"^electricity ", "35", "Electricity"),
    (r"^secondary (steel|preciuos metals|precious metals|aluminium|lead|copper|other non-ferrous)", "24", M),
    (r"^secondary paper", "17", M),
    (r"^secondary plastic", "20", M),
    (r"^(secondary glass|ash for treatment|secondary construction material)", "23", M),
    (r"^wood material for treatment", "16", M),
    (r"waste water treatment", "37", W),
    (r"for treatment: ", "38", W),
]]


_EXIO_IND_EXACT = {  # EXIOBASE 3 industries (ixi tables): NACE 1.1 code in the comment
    'cultivation of paddy rice': ("01", None),  # i01.a
    'cultivation of wheat': ("01", None),  # i01.b
    'cultivation of cereal grains nec': ("01", None),  # i01.c
    'cultivation of vegetables, fruit, nuts': ("01", None),  # i01.d
    'cultivation of oil seeds': ("01", None),  # i01.e
    'cultivation of sugar cane, sugar beet': ("01", None),  # i01.f
    'cultivation of plant-based fibers': ("01", None),  # i01.g
    'cultivation of crops nec': ("01", None),  # i01.h
    'cattle farming': ("01", None),  # i01.i
    'pigs farming': ("01", None),  # i01.j
    'poultry farming': ("01", None),  # i01.k
    'meat animals nec': ("01", None),  # i01.l
    'animal products nec': ("01", None),  # i01.m
    'raw milk': ("01", None),  # i01.n
    'wool, silk-worm cocoons': ("01", None),  # i01.o
    'manure treatment (conventional), storage and land application': ("01", None),  # i01.w.1
    'manure treatment (biogas), storage and land application': ("01", None),  # i01.w.2
    'forestry, logging and related service activities (02)': ("02", None),  # i02
    'fishing, operating of fish hatcheries and fish farms; service activities incidental to fishing (05)': ("03", None),  # i05
    'mining of coal and lignite; extraction of peat (10)': ("05", None),  # i10
    'extraction of crude petroleum and services related to crude oil extraction, excluding surveying': ("06", None),  # i11.a
    'extraction of natural gas and services related to natural gas extraction, excluding surveying': ("06", None),  # i11.b
    'extraction, liquefaction, and regasification of other petroleum and gaseous materials': ("06", None),  # i11.c
    'mining of uranium and thorium ores (12)': ("07", None),  # i12
    'mining of iron ores': ("07", None),  # i13.1
    'mining of copper ores and concentrates': ("07", None),  # i13.20.11
    'mining of nickel ores and concentrates': ("07", None),  # i13.20.12
    'mining of aluminium ores and concentrates': ("07", None),  # i13.20.13
    'mining of precious metal ores and concentrates': ("07", None),  # i13.20.14
    'mining of lead, zinc and tin ores and concentrates': ("07", None),  # i13.20.15
    'mining of other non-ferrous metal ores and concentrates': ("07", None),  # i13.20.16
    'quarrying of stone': ("08", None),  # i14.1
    'quarrying of sand and clay': ("08", None),  # i14.2
    'mining of chemical and fertilizer minerals, production of salt, other mining and quarrying n.e.c.': ("08", None),  # i14.3
    'processing of meat cattle': ("10", None),  # i15.a
    'processing of meat pigs': ("10", None),  # i15.b
    'processing of meat poultry': ("10", None),  # i15.c
    'production of meat products nec': ("10", None),  # i15.d
    'processing vegetable oils and fats': ("10", None),  # i15.e
    'processing of dairy products': ("10", None),  # i15.f
    'processed rice': ("10", None),  # i15.g
    'sugar refining': ("10", None),  # i15.h
    'processing of food products nec': ("10", None),  # i15.i
    'manufacture of beverages': ("11", None),  # i15.j
    'manufacture of fish products': ("10", None),  # i15.k
    'manufacture of tobacco products (16)': ("12", None),  # i16
    'manufacture of textiles (17)': ("13", None),  # i17
    'manufacture of wearing apparel; dressing and dyeing of fur (18)': ("14", None),  # i18
    'tanning and dressing of leather; manufacture of luggage, handbags, saddlery, harness and footwear (19)': ("15", None),  # i19
    'manufacture of wood and of products of wood and cork, except furniture; manufacture of articles of straw and plaiting materials (20)': ("16", None),  # i20
    're-processing of secondary wood material into new wood material': ("16", M),  # i20.w
    'pulp': ("17", None),  # i21.1
    're-processing of secondary paper into new pulp': ("17", M),  # i21.w.1
    'paper': ("17", None),  # i21.2
    'publishing, printing and reproduction of recorded media (22)': ("18", None),  # i22
    'manufacture of coke oven products': ("19", F),  # i23.1
    'petroleum refinery': ("19", F),  # i23.2
    'processing of nuclear fuel': ("24", M),  # i23.3
    'plastics, basic': ("20", M),  # i24.a
    're-processing of secondary plastic into new plastic': ("20", M),  # i24.a.w
    'n-fertiliser': ("20", M),  # i24.b
    'p- and other fertiliser': ("20", M),  # i24.c
    'chemicals nec': ("20", M),  # i24.d
    'manufacture of rubber and plastic products (25)': ("22", None),  # i25
    'manufacture of glass and glass products': ("23", None),  # i26.a
    're-processing of secondary glass into new glass': ("23", M),  # i26.a.w
    'manufacture of ceramic goods': ("23", None),  # i26.b
    'manufacture of bricks, tiles and construction products, in baked clay': ("23", None),  # i26.c
    'manufacture of cement, lime and plaster': ("23", None),  # i26.d
    're-processing of ash into clinker': ("23", M),  # i26.d.w
    'manufacture of other non-metallic mineral products n.e.c.': ("23", None),  # i26.e
    'manufacture of basic iron and steel and of ferro-alloys and first products thereof': ("24", None),  # i27.a
    're-processing of secondary steel into new steel': ("24", M),  # i27.a.w
    'precious metals production': ("24", None),  # i27.41
    're-processing of secondary preciuos metals into new preciuos metals': ("24", M),  # i27.41.w
    'aluminium production': ("24", None),  # i27.42
    're-processing of secondary aluminium into new aluminium': ("24", M),  # i27.42.w
    'lead, zinc and tin production': ("24", None),  # i27.43
    're-processing of secondary lead into new lead, zinc and tin': ("24", M),  # i27.43.w
    'copper production': ("24", None),  # i27.44
    're-processing of secondary copper into new copper': ("24", M),  # i27.44.w
    'other non-ferrous metal production': ("24", None),  # i27.45
    're-processing of secondary other non-ferrous metals into new other non-ferrous metals': ("24", M),  # i27.45.w
    'casting of metals': ("24", None),  # i27.5
    'manufacture of fabricated metal products, except machinery and equipment (28)': ("25", None),  # i28
    'manufacture of machinery and equipment n.e.c. (29)': ("28", None),  # i29
    'manufacture of office machinery and computers (30)': ("26", None),  # i30
    'manufacture of electrical machinery and apparatus n.e.c. (31)': ("27", None),  # i31
    'manufacture of radio, television and communication equipment and apparatus (32)': ("26", None),  # i32
    'manufacture of medical, precision and optical instruments, watches and clocks (33)': ("26", None),  # i33
    'manufacture of motor vehicles, trailers and semi-trailers (34)': ("29", None),  # i34
    'manufacture of other transport equipment (35)': ("30", None),  # i35
    'manufacture of furniture; manufacturing n.e.c. (36)': ("31", None),  # i36
    'recycling of waste and scrap': ("38", W),  # i37
    'recycling of bottles by direct reuse': ("38", W),  # i37.w.1
    'production of electricity by coal': ("35", 'Electricity'),  # i40.11.a
    'production of electricity by gas': ("35", 'Electricity'),  # i40.11.b
    'production of electricity by nuclear': ("35", 'Electricity'),  # i40.11.c
    'production of electricity by hydro': ("35", 'Electricity'),  # i40.11.d
    'production of electricity by wind': ("35", 'Electricity'),  # i40.11.e
    'production of electricity by petroleum and other oil derivatives': ("35", 'Electricity'),  # i40.11.f
    'production of electricity by biomass and waste': ("35", 'Electricity'),  # i40.11.g
    'production of electricity by solar photovoltaic': ("35", 'Electricity'),  # i40.11.h
    'production of electricity by solar thermal': ("35", 'Electricity'),  # i40.11.i
    'production of electricity by tide, wave, ocean': ("35", 'Electricity'),  # i40.11.j
    'production of electricity by geothermal': ("35", 'Electricity'),  # i40.11.k
    'production of electricity nec': ("35", 'Electricity'),  # i40.11.l
    'transmission of electricity': ("35", 'Electricity'),  # i40.12
    'distribution and trade of electricity': ("35", 'Electricity'),  # i40.13
    'manufacture of gas; distribution of gaseous fuels through mains': ("35", F),  # i40.2
    'steam and hot water supply': ("35", 'Heat, steam & cooling'),  # i40.3
    'collection, purification and distribution of water (41)': ("36", W),  # i41
    'construction (45)': ("41", 'Construction & buildings'),  # i45
    're-processing of secondary construction material into aggregates': ("23", M),  # i45.w
    'sale, maintenance, repair of motor vehicles, motor vehicles parts, motorcycles, motor cycles parts and accessoiries': ("45", 'Services'),  # i50.a
    'retail sale of automotive fuel': ("47", 'Services'),  # i50.b
    'wholesale trade and commission trade, except of motor vehicles and motorcycles (51)': ("46", 'Services'),  # i51
    'retail trade, except of motor vehicles and motorcycles; repair of personal and household goods (52)': ("47", 'Services'),  # i52
    'hotels and restaurants (55)': ("55", None),  # i55
    'transport via railways': ("49", 'Passenger transport'),  # i60.1
    'other land transport': ("49", 'Freight transport'),  # i60.2
    'transport via pipelines': ("49", 'Freight transport'),  # i60.3
    'sea and coastal water transport': ("50", 'Freight transport'),  # i61.1
    'inland water transport': ("50", 'Freight transport'),  # i61.2
    'air transport (62)': ("51", 'Passenger transport'),  # i62
    'supporting and auxiliary transport activities; activities of travel agencies (63)': ("52", 'Freight transport'),  # i63
    'post and telecommunications (64)': ("61", 'ICT & cloud'),  # i64
    'financial intermediation, except insurance and pension funding (65)': ("64", None),  # i65
    'insurance and pension funding, except compulsory social security (66)': ("65", None),  # i66
    'activities auxiliary to financial intermediation (67)': ("66", None),  # i67
    'real estate activities (70)': ("68", None),  # i70
    'renting of machinery and equipment without operator and of personal and household goods (71)': ("77", None),  # i71
    'computer and related activities (72)': ("62", 'ICT & cloud'),  # i72
    'research and development (73)': ("72", None),  # i73
    'other business activities (74)': ("74", None),  # i74
    'public administration and defence; compulsory social security (75)': ("84", None),  # i75
    'education (80)': ("85", None),  # i80
    'health and social work (85)': ("86", None),  # i85
    'incineration of waste: food': ("38", W),  # i90.1.a
    'incineration of waste: paper': ("38", W),  # i90.1.b
    'incineration of waste: plastic': ("38", W),  # i90.1.c
    'incineration of waste: metals and inert materials': ("38", W),  # i90.1.d
    'incineration of waste: textiles': ("38", W),  # i90.1.e
    'incineration of waste: wood': ("38", W),  # i90.1.f
    'incineration of waste: oil/hazardous waste': ("38", W),  # i90.1.g
    'biogasification of food waste, incl. land application': ("38", W),  # i90.2.a
    'biogasification of paper, incl. land application': ("38", W),  # i90.2.b
    'biogasification of sewage slugde, incl. land application': ("38", W),  # i90.2.c
    'composting of food waste, incl. land application': ("38", W),  # i90.3.a
    'composting of paper and wood, incl. land application': ("38", W),  # i90.3.b
    'waste water treatment, food': ("37", W),  # i90.4.a
    'waste water treatment, other': ("37", W),  # i90.4.b
    'landfill of waste: food': ("38", W),  # i90.5.a
    'landfill of waste: paper': ("38", W),  # i90.5.b
    'landfill of waste: plastic': ("38", W),  # i90.5.c
    'landfill of waste: inert/metal/hazardous': ("38", W),  # i90.5.d
    'landfill of waste: textiles': ("38", W),  # i90.5.e
    'landfill of waste: wood': ("38", W),  # i90.5.f
    'activities of membership organisation n.e.c. (91)': ("94", None),  # i91
    'recreational, cultural and sporting activities (92)': ("93", None),  # i92
    'other service activities (93)': ("96", None),  # i93
    'private households with employed persons (95)': ("97", None),  # i95
    'extra-territorial organizations and bodies': ("99", None),  # i99
}


def exiobase_division(product: str) -> tuple[str, str] | None:
    """NACE division and activity type for an EXIOBASE 3 product or industry name, or None if unknown."""
    name = re.sub(r"\s+", " ", product.strip().strip('"').lower())
    hit = _EXIO_EXACT.get(name) or _EXIO_IND_EXACT.get(name)
    if hit is None:
        hit = next(((d, t) for rx, d, t in _EXIO_PATTERNS if rx.search(name)), None)
    if hit is None:
        return None
    div, topic = hit
    return div, topic or topic_for_division(div)


def classify(row: dict) -> tuple[str, str]:
    """Return (NACE division code or NOT_MAPPED, activity type) for one factor row."""
    src = row.get("src", "")
    text = " ".join(str(row.get(k) or "") for k in ("category", "activity", "sector_hint")).lower()
    text = _GENERIC.sub(" ", text)

    # EU CBAM goods carry Combined Nomenclature codes: map by CN chapter/heading.
    m = _CN.search(str(row.get("activity") or ""))
    if m:
        cn = m.group(1)
        head = int(cn[:4])
        if cn.startswith("2716"):
            return "35", "Electricity"
        if cn.startswith(("2523", "2507")):
            return "23", "Materials & products"
        # 72 basic iron/steel, 7301-7306 steel tubes/piling/rails (NACE 24.2), 7601-7609 aluminium (24.4)
        if cn.startswith(("72",)) or 7301 <= head <= 7306 or 7601 <= head <= 7609:
            return "24", "Materials & products"
        if cn.startswith("73") or head >= 7610 and cn.startswith("76"):
            return "25", "Materials & products"
        if cn.startswith(("28", "31")):
            return "20", "Materials & products"

    # FAOSTAT emission intensities stop at the farm gate, so even meat and milk belong to farming (A01).
    if src in ("faostat_emissions_intensities", "faostat_emissions_livestock", "faostat_emissions_crops"):
        return "01", "Food & agriculture"

    # Eurostat intensities per value added carry their NACE Rev. 2 code; UK multipliers carry UK SIC 2007 codes
    # (the same divisions as NACE Rev. 2). Sections with one division map to it; mixed sections stay unmapped.
    if src == "eurostat_env_ac_aeint_r2":
        m = re.search(r"\(NACE ([A-U])(\d{2})?", str(row.get("activity") or ""))
        if m:
            div = m.group(2) or {"D": "35", "F": "41", "I": "55", "K": "64", "L": "68", "O": "84", "P": "85",
                                 "Q": "86", "T": "97", "U": "99"}.get(m.group(1))
            if div:
                return div, topic_for_division(div)
        return NOT_MAPPED, "Other"
    # Operational emissions of buildings per m2 (French DPE averages, Japanese MOE table 16): real estate, L68
    if src == "fr_ademe_dpe_aggregates" or (src == "jp_moe_emission_unit_db_v361"
                                            and str(row.get("activity") or "").startswith("Building operation")):
        return "68", "Construction & buildings"
    if src == "jp_moe_emission_unit_db_v361":
        m = re.search(r"Japan IO 2005 sector (\d{6})", str(row.get("activity") or ""))
        if m:
            from explorer_parsers.added_free import jio_division

            div = jio_division(m.group(1), str(row.get("activity") or ""))
            if div:
                return div, topic_for_division(div)
    if src in ("climate_trace_manufacturing", "climate_trace_fossil_fuel_operations", "climate_trace_mineral_extraction"):
        from explorer_parsers.added_free import CT_SUBSECTORS

        sub = str(row.get("detail", {}).get("Data", "") if isinstance(row.get("detail"), dict) else "")
        hit = next((v[2] for k, v in CT_SUBSECTORS.items() if f" {k} emissions" in sub), None)
        if hit:
            return hit, topic_for_division(hit)
    if src == "us_fueleconomy_vehicles":
        return "49", "Passenger transport"
    # Vehicle-model ratings from Canada, France and the UK: road transport (H49) like fueleconomy.gov; NRCan's cargo
    # vans and pickup trucks count as freight.
    if src in ("ca_nrcan_fuel_consumption_ratings", "fr_ademe_car_labelling", "uk_vca_car_fuel_data"):
        if re.search(r"pickup truck|van: cargo|cargo van", text):
            return "49", "Freight transport"
        return "49", "Passenger transport"
    # SmartWay carriers by mode (category "SmartWay carriers > {mode} > ..."): carrier names would mislead keywords.
    if src.startswith("us_epa_smartway_carriers_"):
        parts = str(row.get("category") or "").split(" > ")
        div = {"truck": "49", "rail": "49", "barge": "50", "air": "51", "logistics": "52", "multimodal": "52",
               "multi-modal": "52"}.get(parts[1].strip().lower() if len(parts) > 1 else "")
        if div:
            return div, "Freight transport"
    # Statistics Canada intensities carry IOIC codes: BS (business), GS (government) or NP (non-profit) plus NAICS
    # digits. FC codes are fictive industries (supplies, repairs, margins) and stay unmapped.
    if src == "ca_statcan_ghg_intensity_by_industry":
        m = re.search(r"\(IOIC ([A-Z]{2})([0-9A-Z]+)\)", str(row.get("activity") or ""))
        if m:
            prefix, rest = m.groups()
            if prefix == "FC":
                return NOT_MAPPED, "Other"
            if prefix == "NP" and rest.startswith("A"):
                return "94", "Services"
            digits = re.match(r"\d+", rest)
            div = naics_to_nace(digits.group(0)) if digits else None
            if div:
                return div, topic_for_division(div)
    # Low-carbon fuel standard pathways (California, Oregon): life-cycle g CO2e per MJ, mapped by fuel.
    if src in ("us_carb_lcfs_certified_pathways", "us_or_deq_cfp_carbon_intensities"):
        if re.search(r"electric", text):
            return "35", "Electricity"
        if re.search(r"hydrogen", text):
            return "20", "Fuels (combustion)"
        if re.search(r"\b(cng|lng|l-cng|rng|bio-?cng|bio-?lng)\b|natural gas|biomethane|biogas", text):
            return "35", "Fuels (combustion)"
        if _BLEND_RX.search(text):  # B5 and B20 diesel, E10 gasoline: mostly fossil
            return "19", "Fuels (combustion)"
        if re.search(r"ethanol|biodiesel|\bfame\b", text):
            return "20", "Fuels (combustion)"
        if re.search(r"renewable diesel|\bhvo\b|naphtha|gasoline|jet|\bsaf\b|propane|diesel", text):
            return "19", "Fuels (combustion)"
    if src.startswith("cullen_chemicals"):  # chemicals and polymers in primary forms: C20
        return "20", "Materials & products"
    if src == "uk_defra_spend_multipliers_1997_2023":
        m = re.search(r"\(SIC (\d+)", str(row.get("activity") or ""))
        if m:
            div = f"{int(m.group(1)):02d}"
            return div, topic_for_division(div)

    if src in PROCESS_SOURCES:
        name = f"{row.get('category') or ''} | {row.get('activity') or ''}".lower()
        for rx, div, topic in PROCESS_RULES:
            if rx.search(name):
                return div, topic

    # EXIOBASE products: exact lookup (their codes are NACE 1.1, not Rev. 2.1).
    if src.startswith("exiobase_"):
        hit = exiobase_division(re.sub(r"\s*\(EXIOBASE (product|industry)\)$", "", str(row.get("activity") or "")))
        if hit:
            return hit

    if (src in ELECTRICITY_SOURCES or src.startswith(("us_epa_egrid", "eea_ghg_intensity"))) and not re.search(r"\bfuel used|per kwh of fuel", text):
        return "35", "Electricity"

    # Spend-based: use the industry code when there is one.
    if row.get("method") == "Spend-based":
        m = _NAICS_IN_TEXT.search(str(row.get("activity") or ""))
        if m:
            div = naics_to_nace(m.group(1) or m.group(2))
            if div:
                return div, topic_for_division(div)

    # Table 2 of BAFA is energy (fuels, electricity, heat); only its material tables use the German list.
    if src in SOURCE_RULES and not re.search(r"tabelle 2\b", text):
        rules, fallback = SOURCE_RULES[src]
        name = str(row.get("activity") or "").lower()
        for rx, div, topic in rules:
            if rx.search(name):
                return div, topic
        if re.search(r"tabelle [45]", text):
            return fallback

    if row.get("method") == "Spend-based":
        name = str(row.get("activity") or "").lower()
        for rx, div, topic in SPEND_RULES:
            if rx.search(name):
                return div, topic

    upstream = False
    hit: tuple[str | None, str] | None = None
    for rx, div, topic in _COMPILED:
        if not rx.search(text):
            continue
        if topic == "Fuel upstream (well-to-tank)":
            upstream = True  # keep looking for the fuel or mode itself
            continue
        hit = (div, topic)
        break

    default = SOURCE_DEFAULTS.get(src)
    if default:
        allowed = {
            "Food & agriculture": {"Food & agriculture"},
            "Construction & buildings": {"Construction & buildings", "Materials & products", "Waste & water"},
        }.get(default[1], set())
        if not hit or hit[1] not in allowed:
            return default
        div, topic = hit
        if default[1] == "Construction & buildings" and topic == "Materials & products":
            topic = "Construction & buildings"  # building products keep their material's NACE division
        return div or default[0], topic

    if not hit:
        return ("19", "Fuel upstream (well-to-tank)") if upstream else (NOT_MAPPED, "Other")
    div, topic = hit
    if upstream and topic in ("Fuels (combustion)", "Electricity", "Heat, steam & cooling",
                              "Passenger transport", "Freight transport"):
        topic = "Fuel upstream (well-to-tank)"
    return div or NOT_MAPPED, topic
