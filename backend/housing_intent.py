"""Ground use and dwelling composition for the R+2 guide. Never infer a dwelling from a parking count."""
import re

from residential_brief import WITHOUT_CAR

_FLATS = re.compile(r"\b(?:(?:appartement|logement) (?:independant |autonome |separe )?(?:par|a chaque) (?:etage|niveau)|"
                    r"(?:independent )?(?:flat|apartment) (?:per|on each) (?:floor|level))\b")
_DUPLEX = re.compile(r"\b(?:duplex (?:et|avec) (?:un )?(?:logement|appartement) independant|"
                     r"duplex (?:and|with) (?:an? )?independent (?:flat|apartment))\b")
_CAR = re.compile(r"\b(?:(?P<double>garage (?:double|(?:pour |de )?(?:2|deux) (?:places|voitures|vehicules))|double garage)|"
                  r"(?P<single>garage (?:simple|(?:pour |de )?(?:1|une) (?:place|voiture))|single garage)|"
                  r"(?P<unknown>garage))\b")
_BASE = re.compile(r"\b(?:garage(?: simple| double)?|commerce|magasin|boutique|shop) "
                   r"(?:(?:au|en|on the) )?(?:rdc|rez.de.chaussee|ground floor)\b")


def remaining(phrase):
    """Avoid treating '2 chambres, commerce au RDC' as a request for ground-floor bedrooms."""
    return _CAR.sub(" ", _DUPLEX.sub(" ", _FLATS.sub(" ", _BASE.sub(" ", WITHOUT_CAR.sub(" ", phrase)))))


def read(conv):
    t, phrase = conv.t, conv.phrase
    cars = [m.lastgroup for m in _CAR.finditer(WITHOUT_CAR.sub("", phrase))]
    if re.search(r"\b(?:garage(?: simple| double)? (?:en )?sous.sol|basement garage|"
                 r"garage(?: simple| double)? (?:au |a l')?(?:r\+|etage|premier|deuxieme)|"
                 r"garage (?:enterre|en tandem|traversant)|garage (?:de )?\d+ *m)", phrase):
        conv.block(t("Garage en sous-sol, coté ou sur un autre niveau hors gabarit. Seul le garage au RDC est étudié.",
                     "Only ground-level garages without fixed dimensions can be studied."))
    if re.search(r"\b(?:garage triple|triple garage|(?:deux|trois|\d+) garages|"
                 r"garage (?:pour |de )?(?:trois|quatre|cinq|[3-9]|\d\d+)\b)", phrase):
        conv.block(t("Le garage est limité à deux places côte à côte.", "At most two side-by-side parking spaces."))
    if len(cars)>1 or cars and WITHOUT_CAR.search(phrase):
        conv.block(t("Confirmez un seul choix de garage.", "Confirm just one parking arrangement."))
    garage = {"single":1,"double":2,"unknown":None}.get(cars[0]) if cars else 0
    if "garage" in conv.adjustments:
        garage = int(conv.adjustments["garage"])
    duplex, flats = bool(_DUPLEX.search(phrase)), bool(_FLATS.search(phrase))
    if (duplex and flats or re.search(r"\bduplex\b", phrase) and not duplex or
            (duplex or flats) and re.search(r"\b(?:maison familiale|un seul logement|family home|sans appartement)\b",phrase)):
        conv.block(t("Précisez le programme des logements indépendants. Choisissez un appartement par étage ou un duplex au-dessus d’un appartement.",
                     "Specify one apartment per floor or one duplex over a flat."))
    units = "duplex" if duplex else "flats" if flats else "family"
    check(conv, garage, units)
    return garage, units


def check(conv, garage, units):
    t, f = conv.t, conv.fields
    commercial = f.get("use") == "shop"
    if garage != 0:
        if commercial:
            if garage != 1 or units!="family" or not f.get("site") or max(f["site"]) < 10 or f.get("storeys")!=2:
                conv.block(t("Garage et commerce au RDC requièrent un garage simple, une maison R+2 et une façade suffisante.",
                             "A shop with parking needs one garage bay, an R+2 family home and adequate frontage."))
            if not re.search(r"\b(?:acces (?:separes|distincts|independants)|entrees separees|separate entrances)\b",conv.phrase):
                conv.block(t("Garage et commerce au RDC. Précisez « accès séparés » pour étudier trois entrées sur rue.",
                             "Shop and garage. Specify separate entrances for the study."))
        if re.search(r"\bcour[^.,;\n]{0,40}(?:des le|depuis le|au|on the|from the) (?:rdc|rez|ground)",conv.phrase):
            conv.block(t("Avec garage, la cour commence au R+1. Une cour au RDC exige une autre distribution.",
                         "The courtyard begins above the garage. A ground court requires a different layout."))
        if units == "family" and f.get("bedrooms",1) not in (1,2):
            conv.block(t("Avec garage au RDC, ce modèle familial permet une ou deux chambres au R+2. Vérifiez le programme.",
                         "This family layout over a garage supports one or two bedrooms on level 2."))
    if units != "family":
        base = commercial or garage != 0
        required = 3 - int(base)
        if units == "duplex" and base:
            conv.block(t("Le duplex exige un appartement au RDC, sans commerce ni garage dans ce modèle.",
                         "This duplex needs a ground-floor flat without a shop or garage."))
        if units == "duplex" and f.get("bedrooms",3) != 3:
            conv.block(t("Le modèle de duplex prévoit une chambre au RDC et deux au R+2.",
                         "This layout has one ground-floor bedroom and two on level 2."))
        if f.get("bedrooms",required) != required:
            conv.block(t(f"Ce modèle de logements indépendants demande {required} chambres au total, une par niveau habité. Aucun changement automatique.",
                         f"This model requires {required} bedrooms in total, one per residential floor."))
        if re.search(r"\b(?:chambres?|bedrooms?) (?:par|per|dans chaque) (?:etage|logement|appartement|unit|floor)",conv.phrase):
            conv.block(t("Précisez le total de chambres pour les logements. Une chambre par étage habité dans ce modèle.",
                         "Specify total bedrooms across units. This model has one bedroom per residential floor."))


def describe(conv, garage, units):
    t = conv.t
    if garage:
        conv.say(t(f"Garage au RDC · {garage} place(s) avec entrée piétonne séparée. Cour au R+1.",
                   f"Ground-floor garage · {garage} bay(s) with separate pedestrian entrance. Court on level 1."))
        conv.warn(t("Approche rectiligne uniquement. Vérifier le virage depuis la rue, la pente, le véhicule réel et la ventilation du garage.",
                    "Straight approach only. Check street turning, slope, actual vehicle and garage ventilation."))
    if units == "duplex":
        conv.say(t("Appartement d’une chambre au RDC. Duplex avec séjour au R+1, deux chambres au R+2 et escalier privé.",
                   "One-bedroom ground-floor flat. Duplex with living area on level 1, two bedrooms on level 2 and private stair."))
    elif units == "flats":
        conv.say(t("Un appartement indépendant par niveau habité, avec une chambre chacun.",
                   "One independent one-bedroom apartment per residential floor."))
        conv.warn(t("Accès privatifs sur escalier commun. Faire vérifier la séparation, l’évacuation et les usages de la terrasse.",
                    "Private access from common stairs. Verify separation, egress and roof uses."))


def describe_paths(choices, plans, t):
    """Compare actual undirected ground connections. Mirrors and door types count once."""
    def network(level):
        cells = {c["number"]:c for c in level["cells"]}
        def vertex(i,o):
            if i:
                return cells[i]["role"], cells[i]["name"]
            return ("street",t("Rue","Street")) if o["box"][1]==0 else ("court",t("Cour","Courtyard"))
        paths = {}
        for o in level["openings"]:
            if o["kind"] in ("door","open"):
                a,b = sorted(vertex(o[k],o) for k in ("a","b"))
                paths[a[0],b[0]] = a[1]+" ↔ "+b[1]
        return paths
    networks = [network(stack[0]) for stack in plans]
    common = set.intersection(*(set(n) for n in networks))
    count = len({frozenset(n) for n in networks})
    for choice,n in zip(choices,networks):
        choice["ground"] = dict(count=count, specific=[n[k] for k in sorted(n.keys()-common)],
                                connections=[n[k] for k in sorted(n)])
