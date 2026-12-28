"""Stateless conversation. Answers are replayed against verified evidence in order."""
import re
from decimal import Decimal
from math import floor

from shapely.errors import GEOSException

from guide_rules import lookup, norm, public
from guide_revision import InvalidReply, validate_adjustments, parse_change
import residential_brief as residential
import housing_intent as housing
import residential_edit as edits
import parcel_geometry as parcels

_NUMBER = r"\d{1,3}(?:[.,]\d{1,3})?"
_DIMS = re.compile(rf"(?<![\d.,])({_NUMBER})\s*m?\s*(x|\*|sur|by|/)\s*({_NUMBER})(?!\d)")
_LOT = re.compile(r"\b(?:lot|parcelle|plot)\s*(?:n(?:o|°|umero)?\s*)?[:#.-]?\s*([a-z]?\d{1,6})\b"
                  r"(?!\s*(?:m(?:2)?\b|x\s*\d|\*|sur\s*\d|by\s*\d|/))")
_LEVEL = re.compile(r"\br\s*\+\s*(\d{1,2})\b")
_WORDS = "une deux trois quatre cinq one two three four five".split()


def dims(text):
    m = _DIMS.search(norm(text))
    if m:
        return tuple(float(s.replace(",", ".")) for s in (m[1], m[3]))


def pair(size):
    return f"{size[0]:g} × {size[1]:g} m"


def parse(text):
    s = parcels.mask(norm(text))
    result = {}
    tags = list(re.finditer(r"\b(cour|patio|courtyard|terrain|lot|parcelle|plot|site|enveloppe|maison|house)\b", s))
    # Do not read the '2 sur 8' in 'R+2 sur 8 x 10' as an envelope.
    masked = _LEVEL.sub(lambda m: " "*len(m[0]), s)
    for m in _DIMS.finditer(masked):
        previous = [tag[1] for tag in tags if tag.end() <= m.start()]
        key = "court" if previous and previous[-1] in ("cour", "courtyard", "patio") else "site"
        value = dims(m[0])
        if key in result and value != result[key]:
            result["ambiguous"] = True
        result[key] = value
        if m[2] == "/" and key == "court":
            result["slash"] = True
    lateral = re.compile(r"\b(?:deuxieme|seconde|2e) rue (?:a )?(gauche|droite)\b")
    faces = set(lateral.findall(s))
    if len(faces)>1 or len(set(_LEVEL.findall(s)))>1:
        result["ambiguous"] = True
    if faces:
        result["lateral"]="left" if "gauche" in faces else "right"
    corners = lateral.sub(" ", re.sub("limite laterale (?:gauche|droite)", " ", s))
    for word, side in ((r"gauche|left", "left"), (r"droite?|right", "right")):
        if re.search(r"\b(?:"+word+r")\b", corners):
            if "side" in result:
                result["ambiguous"] = True
            result["side"] = side
    if re.search(r"\b(?:patio central|central patio)\b",s):
        if "side" in result:
            result["ambiguous"]=True
        result["side"]="center"
    if m := _LEVEL.search(s):
        result["storeys"] = int(m[1])
    elif re.search(r"\b(?:three|3)[ -]store?y\b", s):
        result["storeys"] = 2
    lots = {value.upper() for value in _LOT.findall(s)}
    if lots:
        result["lot"] = sorted(lots)[0]
    bedrooms = re.findall(r"\b(\d{1,3}|"+"|".join(_WORDS)+r")\s*(?:chambres?|bedrooms?)\b", s)
    if bedrooms:
        name = bedrooms[0]
        result["bedrooms"] = int(name) if name.isdigit() else _WORDS.index(name) % 5 + 1
    if len(lots) > 1 or len(bedrooms) > 1:
        result["ambiguous"] = True
    if re.search(r"\b(?:sans commerce|sans magasin|no shop|habitation uniquement)\b", s):
        result["use"] = "home"
    elif re.search(r"\b(?:commerc\w*|magasin|shop|boutique|r\s*\+\s*\d+\s*/?\s*c)\b", s):
        result["use"] = "shop"
    elif re.search(r"\b(?:residentiel|residential|maison familiale|family home)\b", s):
        result["use"] = "home"
    return result


class Pause(Exception):
    """End this turn without returning unconfirmed geometry."""


def floor_summary(p):
    result = dict(label=p.get("label") or (p.get("level") or {}).get("label") or "RDC",
                  rooms=[dict(name=c["name"], area=c.get("area")) for c in p["cells"]])
    if "quality" in p:
        result["quality"] = p["quality"]
    if (p.get("level") or {}).get("section"):
        result["section"] = p["level"]["section"]
    return result


class Conversation:
    def __init__(self, text, answers, document, lang, balanced, impact=None, adjustments=None, stair_kind="u", ground_rise_mm=None):
        self.ground_rise_mm = ground_rise_mm
        self.stair_kind = stair_kind
        self.text, self.turns, self.doc = text, iter(answers), document
        self.lang, self.balanced = lang, balanced
        self.fields, self.phrase = parse(text), norm(text)
        self.adjustments = validate_adjustments(adjustments or {})
        self.profile_requested = residential.read(self.phrase, self.adjustments)[2]
        self.impact, self.lot_number = impact, self.fields.get("lot")
        for key, value in self.adjustments.items():
            if key in ("site", "court"):
                self.fields[key] = dims(value)
                if key == "court":
                    self.fields.pop("slash", None)
            elif key == "side":
                self.fields["side"] = value
            elif key == "rooms":
                self.fields["bedrooms"] = int(value)
        self.rules = document["rules"] if document else []
        self.out = dict(summary=[], question=None, warnings=[], rules=public(self.rules, lang),
                        ready=False, token=None, floors=[], alternatives=0, choices=[], excerpts=[])
        self.plans = []
        self.residential = []
        self.climate = []
        self.say, self.warn = self.out["summary"].append, self.out["warnings"].append

    def t(self, fr, en):
        return fr if self.lang == "fr" else en

    def block(self, message):
        self.warn(message)
        raise Pause

    def ask(self, key, prompt, options=(), hint=""):
        choices = [dict(label=str(label), value=str(value)) for value, label in options]
        turn = next(self.turns, None)
        if turn is None:
            self.out["question"] = dict(key=key, prompt=prompt, options=choices, hint=hint)
            raise Pause
        self.require(turn["key"] == key, self.t("La demande a changé. Recommencez.", "Brief changed. Start again."))
        value = turn["value"].strip()
        for item in choices:
            if norm(value) in (norm(item["label"]), norm(item["value"])):
                return item["value"]
        if norm(value) in ("oui", "ok", "oui je confirme", "je confirme", "yes", "confirm") and any(
                o["value"] == "yes" for o in choices):
            return "yes"
        return value

    def check(self, code, status):
        for r in self.rules:
            if r["code"] == code:
                for row in self.out["rules"]:
                    if row["source"] == r["source"] and row["value"] == r["value"]:
                        row["status"] = status

    def require(self, cond, message):
        if not cond:
            raise InvalidReply(message)

    def read_lot(self):
        t, f = self.t, self.fields
        if not self.doc:
            return None
        self.out["warnings"].extend(self.doc["warnings"] if self.lang == "fr" else self.doc["warnings_en"])
        lots = self.doc["lots"]
        if not lots:
            self.block(t("Aucun tableau de lots exploitable. Vérifiez le document et sa lisibilité.",
                         "No supported lot table. Check document and legibility."))
        number = f.get("lot")
        if not number:
            v = self.ask("lot", t("Quel est le numéro de ton lot ?", "What is your lot number?"),
                         hint=t("La surface seule ne détermine pas l’usage.", "Area alone does not establish the use."))
            match = re.findall(r"\b[a-z]?\d{1,6}\b", norm(v))
            self.require(len(match) == 1, t("Indiquez un numéro de lot.", "Give a lot number."))
            number = match[0].upper()
        self.lot_number = number
        rows = [r for r in lots if r["number"].upper() == number]
        if not rows:
            self.block(t(f"Lot {number} non identifié. Vérifiez la table ou corrigez le numéro.",
                         f"Lot {number} not found. Check table or number."))
        for r in rows[:8]:
            title = f"Lot {number} · {t('Tranche','Phase')} {r['phase'] or '?'} · {r['area'] or '?'} m² · {r['kind'] or '?'}"
            self.out["rules"].insert(0, dict(label=title, value=r["source"].upper(), source=r["evidence"][:160],
                                             status="review", page=r["page"]))
            if r["box"]:
                self.out["excerpts"].append(dict(page=r["page"], box=r["box"], label=title))
        if len(rows) != 1 or any(k in rows[0]["flags"] for k in ("duplicate", "conflicting")):
            pages = ", ".join(str(n) for n in sorted({x["page"] for x in rows}))
            self.out["rules"][0]["status"] = "blocked"
            self.block(t(f"Numéro répété ou contradictoire, p. {pages}. Faire lever l’ambiguïté avant de dessiner.",
                         f"Repeated or conflicting lot, p. {pages}. Resolve before drafting."))
        r = rows[0]
        self.say(f"{title} · p. {r['page']}")
        if not r["area"]:
            self.block(t("Surface illisible. Vérifiez l’original.", "Unreadable area. Check the original."))
        kind = r["kind"]
        if not kind or "uncertain" in r["flags"] or "incomplete" in r["flags"]:
            kinds = sorted({item["kind"] for item in self.rules if item["code"] == "maximum"})
            if not kinds:
                self.block(t("Catégorie non identifiée dans les prescriptions.", "Missing zoning category."))
            kind = self.ask("kind", t("Après vérification du numéro et de la surface, quel type figure sur la ligne, C inclus ?",
                                       "After checking number and area, confirm original type including C."),
                            [(k, k) for k in kinds])
            self.require(kind in kinds, t("Confirmez l’une des catégories lues.", "Confirm a listed category."))
            self.say(t("Type relu ", "Reviewed type ")+kind)
        else:
            if self.ask("line", t("Après relecture, confirmes-tu cette ligne, y compris le type et le C éventuel ?",
                                  "Have you checked the row, including any commercial C?"),
                        [("yes", t("Oui, ligne vérifiée", "Yes, row checked")), ("no", t("Non, à revoir", "No, review"))]) != "yes":
                self.block(t("Ligne non confirmée. Vérifiez le lot.", "Unconfirmed row. Check the lot."))
        self.out["rules"] = self.out["rules"][:1] + public(self.rules, self.lang, kind)
        self.out["rules"][0]["status"] = "ok" if kind == r["kind"] else "review"
        self.out["selected_lot"] = dict(number=number, phase=r["phase"], kind=kind, page=r["page"])
        if kind.split()[0] not in ("R+2","R+3"):
            self.block(t("Type hors des modèles R+2 et R+3 avec cour. Aucun étage supprimé.",
                         "Outside the R+2 and R+3 courtyard models. No floor has been removed."))
        use = "shop" if kind.endswith(" C") else "home"
        levels=int(kind.split()[0][2:])
        if f.get("use", use) != use or f.get("storeys", levels) != levels:
            self.out["rules"][0]["status"] = "blocked"
            self.block(t("Le nombre de niveaux ou l’usage contredit le lot confirmé.", "Level count or use conflicts with the lot."))
        f.update(use=use, storeys=levels)
        return r["area"]

    def measured(self, key, prompt, hint=""):
        answer = self.ask(key, prompt, hint=hint)
        value = dims(answer)
        self.require(value and min(value) > 0 and len(_DIMS.findall(norm(answer))) == 1,
                     self.t("Précisez deux longueurs en mètres, par exemple 3 × 4 m.", "Specify two lengths, e.g. 3 × 4 m."))
        return value

    def site(self, area):
        t, f = self.t, self.fields
        size = f.get("site") or self.measured("site", t("Quelles sont la façade sur rue et la profondeur du terrain ?",
                                                        "What are the street frontage and site depth?"), "8 × 10 m")
        if area and not self.shape and Decimal(str(size[0])) * Decimal(str(size[1])) != Decimal(str(area)):
            self.out["rules"][0]["status"] = "blocked"
            self.block(t(f"Terrain de {size[0]*size[1]:g} m² et lot de {area:g} m². Vérifiez les limites et la forme.",
                         f"Site {size[0]*size[1]:g} m² vs lot {area:g} m². Check shape and limits."))
        if not (0 < min(size) and max(size) < 100):
            self.block(t("Dimensions du terrain hors plage.", "Site dimensions out of range."))
        frontage = self.adjustments.get("street")
        if self.profile_requested and not frontage:
            matches = set(re.findall(r"\bfacade sur rue (?:de )?("+_NUMBER+r")\s*m\b", self.phrase))
            if len(matches) > 1:
                self.block(t("Plusieurs largeurs de façade indiquées.", "Multiple frontage widths specified."))
            frontage = next(iter(matches), None)
        street = frontage or self.ask("street", t("Quelle façade donne sur la rue ?", "Which side faces the street?"),
                          [(f"{v:g}", f"{v:g} m") for v in dict.fromkeys(size)])
        m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*m?", street.strip(), re.I)
        self.require(m and float(m[1].replace(",", ".")) in size, t("Choisissez un côté du terrain.", "Choose a site side."))
        if float(m[1].replace(",", ".")) != size[0]:
            size = size[::-1]
        self.say(t("Façade × profondeur ", "Frontage × depth ")+pair(size))
        court = f.get("court")
        if court and f.get("slash"):
            v = self.ask("slash", t(f"« / » signifie bien une cour de {pair(court)} ?", f"Does “/” mean a {pair(court)} court?"),
                         [("yes", t("Oui", "Yes")), ("change", t("Préciser les cotes", "Specify dimensions"))])
            if v != "yes":
                court = dims(v)
        court = court or self.measured("court", t("Quelles sont les dimensions de la cour arrière ?", "Rear court width and depth?"))
        if not all(0 < c < v for c, v in zip(court, size)):
            self.block(t("La cour doit tenir dans le terrain.", "The court must fit on the plot."))
        if f.get("side")=="center":
            if self.impact:
                self.block(t("L’implantation du patio ne peut pas être comparée à ce plan d’impact.", "Cannot compare the internal patio with this site plan."))
            self.say(t("Patio intérieur · ", "Interior patio · ")+pair(court))
            return size,court,"center"
        sides = [("left", t("Au fond à gauche", "Rear left")), ("right", t("Au fond à droite", "Rear right"))]
        if f.get("side") == "right":
            sides.reverse()
        declared = residential.court_side(self.phrase) if self.profile_requested else None
        side = self.adjustments.get("side") or declared or self.ask("side", t("Vue depuis la rue, où se trouve la cour ?", "From the street, which corner is the court in?"), sides)
        if side not in ("left", "right"):
            side = parse(side).get("side")
            self.require(side, t("Indiquez gauche ou droite.", "Choose left or right."))
        self.say(dict(sides)[side]+" · "+pair(court))
        if self.impact:
            from impact_document import compare
            comparison = compare(self.impact, size=size, court=court, side=side, lot=self.lot_number)
            self.out["impact_comparison"] = comparison
            self.out["warnings"].extend(self.impact.get("warnings" if self.lang == "fr" else "warnings_en", []))
            if comparison["status"] == "conflict":
                self.check("impact", "blocked")
                self.block(t("Des indications du plan d’impact contredisent le projet. Corrigez la demande et relisez le plan.",
                             "The lot plan conflicts with the brief. Correct the brief and check the source."))
            if comparison["status"] == "match":
                if self.ask("impact_source", t("Les cotes repérées correspondent. As-tu relu le plan original ?",
                                               "Detected labels match. Have you checked the original plan?"),
                            [("yes", t("Oui, source relue", "Yes, source checked")),
                             ("no", t("Non, à revoir", "No, review"))]) != "yes":
                    self.block(t("Vérifiez le plan original avant de poursuivre.", "Check the original before proceeding."))
                self.check("impact", "review")
                self.warn(t("Cotes repérées relues. Emprise, limites, orientation et visa restent à contrôler par l’architecte.",
                            "Detected dimensions reviewed. The architect must still verify boundaries, orientation and approval."))
                return size, court, side
            self.warn(t("Lecture partielle du plan d’impact. Comparez les cotes manquantes ou restez en étude provisoire.",
                        "Partial lot plan reading. Compare missing dimensions or retain a preliminary study."))
        if self.doc or self.impact:
            impact = self.ask("impact", t("As-tu les cotes du plan d’impact pour vérifier cette hypothèse ?",
                                          "Can you check these dimensions against the lot plan?"),
                              [("draft", t("Non, étude provisoire", "No, preliminary study")),
                               ("verify", t("Comparer mes relevés", "Compare my measurements"))])
            if norm(impact) in ("verify", "yes", "oui"):
                for key, prompt, expected in (
                    ("survey", t("Plan d’impact · façade sur rue × profondeur ?", "Lot plan · frontage × depth?"), size),
                    ("void", t("Plan d’impact · largeur × profondeur de cour ?", "Lot plan · court width × depth?"), court)):
                    if self.measured(key, prompt) != expected:
                        self.check("impact", "blocked")
                        self.block(t("Les cotes du plan d’impact contredisent le projet.", "The measured dimensions conflict."))
                corner = self.ask("corner", t("Quel coin indique le plan d’impact vu de la rue ?", "Which surveyed corner from the street?"), sides)
                if corner != side:
                    self.check("impact", "blocked")
                    self.block(t("L’implantation de la cour ne correspond pas.", "Court position does not match."))
                self.check("impact", "review")
                self.warn(t("Comparaison des relevés saisis seulement. Plan d’impact à viser.", "Transcribed measurements only. Verify original."))
            else:
                self.require(norm(impact) in ("draft", "non", "no"), t("Choisissez une option.", "Choose an option."))
                self.warn(t("Plan d’impact non vérifié. Limites, façade et cour restent hypothétiques.",
                            "Lot plan unverified. Boundaries, frontage and court are assumptions."))
        return size, court, side

    def stack(self, size, court, side):
        from stepped_levels import propose
        t, f = self.t, self.fields
        use = f.get("use")
        profile_requested = self.profile_requested
        garage, units = self.garage, self.units
        if garage != 0 or units != "family":
            use = use or "home"
        if not use:
            uses = [("home", t("Habitation", "Residential")), ("shop", t("Commerce", "Shop"))]
            if profile_requested:
                uses.append(("independent", t("Un appartement par étage", "One apartment per floor")))
            answer = self.ask("use", t("Quel usage au rez-de-chaussée ?", "Ground floor use?"),
                              uses)
            if profile_requested and answer == "independent":
                units = self.units = "flats"
                answer = "home"
            reason = residential.unsupported(norm(answer), t)
            if reason:
                self.block(reason)
            use = parse(answer).get("use", answer)
            if norm(answer) in ("logement", "habitation", "maison"):
                use = "home"
            self.require(use in ("home", "shop"), t("Précisez l’usage.", "Specify the use."))
        if garage is None:
            if self.doc:
                self.block(t("Avec un cahier de lot, précisez garage simple ou double et vérifiez le départ de cour avant l’étude.",
                             "With a lot brief, specify a single or double garage and check the courtyard base first."))
            self.warn(t("Au-delà de deux places, le garage reste hors du gabarit. Confirmez la capacité.",
                        "This model supports at most two parking spaces. Confirm capacity."))
            capacity = self.ask("garage", t("Combien de places dans le garage au RDC ?", "Ground-floor garage capacity?"),
                                [("1", t("Une place", "One bay")), ("2", t("Deux places côte à côte", "Two bays side by side"))])
            self.require(capacity in ("1","2"), t("Choisissez une ou deux places.", "Choose one or two bays."))
            garage = self.garage = int(capacity)
        f["use"] = use
        housing.check(self, garage, units)
        commercial = use == "shop"
        upper = f["storeys"]
        kind = f"R+{upper}" + (" C" if commercial else "")
        if upper==3 and (garage or units!="family"):
            self.block(t("R+3 avec garage ou logements indépendants hors modèle. Aucun étage supprimé.",
                         "R+3 with parking or independent units needs a detailed study."))
        if side=="center" and (commercial or garage or units!="family" or self.doc):
            self.block(t("Patio intérieur limité à la maison sans garage et sans prescription de lot à rapprocher.",
                         "Internal patio available only for a family home without garage or subdivision document."))

        def get(code):
            return lookup(self.rules, code, kind)

        maximum, roof, hsp = get("maximum"), get("roof"), get("hsp")
        start = get("start") if commercial else int(bool(garage))
        if garage and self.doc and get("start") not in (None,1):
            self.block(t("Le départ de cour du cahier contredit le garage au RDC.", "The specified court base conflicts with the garage."))
        if self.doc and (not maximum or not roof or commercial and (not hsp or start is None)):
            self.block(t("Prescriptions de hauteur, terrasse ou cour absentes ou contradictoires. Relire le cahier.",
                         "Missing or conflicting height, roof or court prescriptions. Review the document."))
        area, top = roof or (9, 2.8)
        if commercial and not self.doc:
            hsp, start = 5, 1
        if start not in (0, 1):
            self.block(t("Départ de cour hors modèle.", "Unsupported court base."))
        if commercial and re.search(r"cour.{0,25}(?:au|des le|depuis le) (?:rdc|rez)", self.phrase):
            self.check("start", "blocked")
            self.block(t("La cour commerciale doit commencer au R+1 dans ce schéma. Vérifiez la demande.",
                         "This commercial layout places the court at level 1. Check your request."))
        if not commercial and re.search(r"cour.{0,40}?(?:r\s*\+\s*1\b|1er etage|premier etage)", self.phrase):
            start = 1
        self.say(kind + " · " + (t("Cour dès le R+1", "Court from first floor") if start else
                                t("Cour dès le RDC, hypothèse", "Court from ground, assumption")))
        # Frontage and road width are distinct, even in "façade sur rue de 8 m".
        roads = {float(x.replace(",", ".")) for x in re.findall(
            r"(?<!facade sur )\b(?:voie|rue|street|road) (?:de |width )?("+_NUMBER+r")\s*m\b", self.phrase)}
        if len(roads) > 1:
            self.block(t("Plusieurs largeurs de voie. Précisez la rue de référence.",
                         "Several road widths. Specify the reference road."))
        if roads and get("road"):
            width = roads.pop()
            threshold, at_width, above_width = get("road")
            if width < threshold:
                self.check("road", "unknown")
                self.warn(t("Aucune saillie déduite pour cette largeur de voie.", "No projection inferred for this street width."))
            else:
                limit = at_width if width == threshold else above_width
                self.say(t(f"Voie de {width:g} m · saillie de référence {limit:g} m à vérifier sur le plan d’impact.",
                           f"Street {width:g} m · check the {limit:g} m reference projection on the lot plan."))
        elif get("road"):
            self.check("road", "unknown")
        if self.doc and get("reduced") == list(court):
            self.block(t("La réduction de cour est conditionnelle. Faites vérifier les pièces desservies.",
                         "Court reduction is conditional. Check which rooms face it."))
        # Only the supported kitchen expression may consume "fermée".
        remainder = residential.PATTERNS["kitchen"].sub(" ", self.phrase)
        if profile_requested:
            remainder = housing.remaining(residential.site_checks(self, size, remainder))
        if re.search(r"\b(?:garage|parking|sous.sol|basement|ascenseur|lift|balcon|piscine|wc separe|"
                     r"bureau|terrasse privee|jardin|saillie|encorbellement|6 places|six places|"
                     r"fermee|orientation|nord|sud|ouest|est cote|east|west|pool|office|"
                     r"(?:deux|trois|plusieurs|[2-9]) (?:logements|appartements)|"
                     r"cour centrale|cour avant|devant|sans cour|sans terrasse|cave)\b|"
                     r"chambres?.{0,32}?(?:rdc|rez.de.chaussee|etage|r\+\d)|"
                     r"\d\s*(?:m2|cm)\b|\b(?:hauteur|hsp|epaisseur)\b", remainder):
            self.block(t("Demande complémentaire ou cote imposée hors du gabarit automatique. Conservez-la pour une étude détaillée.",
                         "Extra requirement or fixed measurement outside the automatic layout. Keep it for detailed design."))
        housing.describe(self, garage, units)
        n = f.get("bedrooms")
        if n is None and units != "family":
            n = 3 - int(bool(commercial or garage))
            self.say(t(f"Hypothèse à confirmer · {n} chambres au total.", f"Assumption to confirm · {n} bedrooms in total."))
        if n is None:
            choice = self.ask("rooms", t("Combien de chambres pour ce logement ?", "How many bedrooms for this dwelling?"),
                              [(str(i), t(f"{i} ch.", f"{i} bed")) for i in (((3, 2, 4) if commercial else (4, 3, 5, 6)) if upper==3 else (2, 1) if commercial or garage else (3, 2, 4))],
                              t("Le total concerne l’ensemble du logement.", "Count bedrooms across the entire home.") if profile_requested else
                              t("Proposition avec séjour et cuisine ouverte, sanitaires, escalier et buanderie.",
                                "Includes living and open kitchen, bathrooms, stairs and laundry."))
            reply = parse(choice)
            n = int(choice) if re.fullmatch(r"[0-9]{1,2}", choice) else reply.get("bedrooms")
            self.require(n is not None and not reply.get("ambiguous"), t("Combien de chambres ?", "How many bedrooms?"))

        f["bedrooms"] = n
        housing.check(self, garage, units)
        profile = residential.collect(self, n, commercial)
        options = {"profile": profile} if profile else {}
        if upper==3:
            options["storeys"]=4
        if garage or units != "family" or (commercial and upper == 2):
            from mixed_residential import propose
            if garage and commercial:
                from mixed_shop import CombinedPlate
                options["plate_cls"]=CombinedPlate
                self.warn(t("Trois accès distincts sur rue. Vérifier la séparation des usages et la sécurité incendie.",
                            "Separate street access for each use. Check compartmentation and fire safety."))
            options.update(garage=garage, units=units)
        # Round down to centimetres. Including rooftop volumes is a hypothesis,
        # not a certificate of minimum clear height or construction feasibility.
        retail = round(hsp+.20, 3) if commercial else 0
        rise = (self.ground_rise_mm or 0)/1000
        equal = min(3., floor((maximum-top-retail-rise)*100/(upper if commercial else upper+1)+1e-6)/100) if maximum else 3.
        heights = (retail or equal,) + (equal,) * upper
        total = round(sum(heights)+top+rise, 3)
        if equal < 2.4 or maximum and total > maximum:
            self.check("maximum", "blocked")
            reason = t("Répartition verticale non résolue avec la terrasse incluse. Vérifiez le repère du RDC.",
                       "No height allocation including the roof. Check the ground floor datum.")
            # A stale section consent cannot be applied to an unbuildable section.
            self.require(next(self.turns, None) is None, reason)
            self.block(reason)
        self.say(t("Hypothèse de coupe, sol à sol ", "Assumed floor-to-floor heights ")+
                 (f"{rise:g} + " if rise else "")+" + ".join(f"{h:g}" for h in heights)+f" + {top:g} = {total:g} m"+
                 (f" ≤ {maximum:g} m" if maximum else ""))
        if commercial:
            self.warn(t(f"RDC commercial · HSP {hsp:g} m + dalle supposée de 20 cm. Mezzanine à dimensionner, non dessinée.",
                        f"Shop · {hsp:g} m clear height + assumed 20 cm slab. Mezzanine not drawn or sized."))
        self.warn(t("Esquisse indicative. Murs 20 cm, cloisons 10 cm. Vérifier les hauteurs libres, la coupe, la ventilation et les limites.",
                    "Preliminary sketch. Walls 20 cm, partitions 10 cm. Check headroom, section, ventilation and boundaries."))
        self.warn(t("Aucune saillie dessinée. Voirie, mitoyenneté et ordonnancement à vérifier.",
                    "No projections drawn. Verify street, boundaries and facade requirements."))
        self.say(t(f"Proposition · {n} chambre(s), terrasse accessible et buanderie de {area:g} m². Surfaces proposées par SMK.",
                   f"Proposal · {n} bedroom(s), accessible roof and {area:g} m² laundry. Areas proposed by SMK."))
        parcel = None
        if self.shape:
            if commercial or garage or units != "family" or f.get("lateral") or self.impact:
                self.block(t("Contour irrégulier avec usages mixtes, seconde rue ou plan d’impact à étudier sur relevé.",
                             "Survey required for irregular lots combined with other uses, a second street or a site plan."))
            try:
                parcel = parcels.layout(self.shape, size, court, side, t)
            except ValueError as exc:
                self.block(str(exc))
            if self.lot_area and Decimal(str(parcel.plot.area)) != Decimal(str(self.lot_area))*1000000:
                self.block(t("Surface du contour différente du lot indiqué.", "Contour area differs from lot."))
            self.say(parcel.summary(t))
            self.warn(t("Confirmer les sommets du terrain et la mitoyenneté sur relevé avant toute utilisation.",
                        "Confirm the survey vertices and party walls before use."))
        if self.ask("section", t("Étudier cette distribution et ces hauteurs à titre provisoire ?",
                                 "Study this layout and assumed heights provisionally?"),
                    [("yes", t("Étudier ces hypothèses", "Study these assumptions")),
                     ("no", t("Arrêter pour révision", "Stop for review"))]) != "yes":
            self.block(t("Hypothèses à revoir avec Khaoula.", "Review assumptions with Khaoula."))
        desired = float(self.adjustments.get("salon_m2",0))
        lateral = f.get("lateral","")
        if self.stair_kind == "l":
            if parcel or commercial or garage or units != "family" or side == "center" or start:
                self.block(t("L’étude en L demande une maison sur terrain rectangulaire et cour d’angle depuis le RDC.",
                             "L study requires a rectangular house with a rear corner court from ground level."))
            if self.adjustments.get("lock_stair"):
                self.block(t("Escalier verrouillé. Annulez le verrou avant de modifier le tracé.",
                             "Stair locked. Remove the lock before changing the plan."))
            options["stair_kind"] = "l"
        a = edits.target_m2.set(desired)
        b = edits.second_front.set(lateral)
        try:
            result = propose(width=parcel.core/1000 if parcel else size[0], depth=size[1], court_width=court[0], court_depth=court[1],
                         side=side, start=start, bedrooms=n, commercial=commercial, heights=heights,
                         laundry=area, roof_height=top, balanced=self.balanced, lang=self.lang,
                         **options)
        finally:
            edits.target_m2.reset(a)
            edits.second_front.reset(b)
        if not result["feasible"] and desired:
            self.block(t("Surface demandée du salon non atteinte avec les passages, la cuisine et le mobilier. Réduisez l’écart ou annulez la modification.",
                         "Living room target not reached with circulation, kitchen and furniture. Try a smaller change or undo."))
        if lateral:
            self.warn(t("Seconde façade sur rue déclarée. Vérifier sa limite et le droit d’ouverture au plan d’impact.",
                        "Second street declared. Check lot boundary and permission for openings."))
        if not result["feasible"]:
            self.block(" ".join(result["issues"]))
        for v in result["variants"]:
            floors = v["floors"]
            if parcel:
                try:
                    parcels.fit(v, parcel, self.lang)
                except (ValueError, ArithmeticError, GEOSException):
                    self.block(t("Adaptation à la limite latérale non vérifiée. Revoir la cour et les accès sur relevé.",
                                 "Side boundary adaptation unverified. Review court and access against survey."))
            conflict = edits.mismatch(floors, self.adjustments, t)
            if conflict:
                self.block(conflict)
            if lateral and not any(o.get("side_street") and o["box"][0 if lateral=="left" else 2] == (0 if lateral=="left" else round(size[0]*1000)) for p in floors for o in p["openings"]):
                self.block(t("Baie sur la seconde rue non résolue.", "Second street window could not be resolved."))
            if len(floors) != upper+2 or any(bool(p["court_mm"]) != (i >= start) for i, p in enumerate(floors)):
                self.block(t("Incohérence des vides entre niveaux.", "Inconsistent voids across floors."))
            self.plans.append(floors)
            if profile:
                self.residential.append(v["residential"])
                residential.annotate_frontage(self, floors)
                from residential_climate import assess
                exposure = assess(floors, phrase=self.phrase, rules=self.out["rules"], lang=self.lang, raw_rules=self.rules)
                if exposure["boundary_openings"]:
                    self.block(t("Baie hors rue ou cour. Vérifier les limites avant de tracer.",
                                 "Window outside street or courtyard. Verify boundaries before drafting."))
                self.climate.append(exposure)
            for warning in v["warnings"]:
                if warning not in self.out["warnings"]:
                    self.warn(warning)
        self.out["summary"].extend(result["checks"])
        if commercial:
            self.check("start", "ok")
        self.say(t("Emprise brute des niveaux avec cour ", "Gross area on floors with court ")+
                 f"{(parcel.buildable.area/1e6 if parcel else size[0]*size[1])-court[0]*court[1]:g} m²")

    def traditional(self):
        """Keep full legacy briefs in the same conversational view."""
        import architecture_brief
        import architecture_engine
        import levels
        t = self.t
        text = self.text
        if re.search(r"(?im)^\s*(?:rdc|ground floor)\s*:", text):
            result = levels.generate(text, self.lang, compact=self.balanced)
            if result["feasible"]:
                self.plans = [result["floors"]]
                self.out["summary"].extend(result["checks"])
        else:
            parsed = architecture_brief.interpret(text, self.lang)
            if not parsed["rooms"]:
                addition = self.ask("programme", t("Quelles pièces et surfaces veux-tu, ou s’agit-il d’un R+2 ou R+3 avec cour ou patio ?",
                                                      "Which rooms and areas, or is this an R+2 or R+3 with a courtyard or patio?"))
                text = (text+"\n"+addition).strip()
                self.require(len(text) <= 4000, t("Texte trop long.", "Text too long."))
                if re.search(r"\b(?:cour|courtyard|patio)\b", norm(text)) and parse(text).get("storeys") in (2, 3):
                    self.text, self.fields, self.phrase = text, parse(text), norm(text)
                    self.profile_requested = residential.read(self.phrase, self.adjustments)[2]
                    return self.analyse()
                parsed = architecture_brief.interpret(text, self.lang)
            env = parsed.get("envelope", {}).copy()
            if not env.get("width") or not env.get("depth"):
                size = self.fields.get("site") or self.measured("envelope", t("Quelle enveloppe extérieure ?", "Outer dimensions?"))
                env.update(width=size[0], depth=size[1])
            if not env.get("wall") or not env.get("partition"):
                self.say(t("Hypothèse à confirmer · murs 20 cm, cloisons 10 cm sauf épaisseur précisée.",
                           "Assume 20 cm walls and 10 cm partitions unless specified."))
                env.setdefault("wall", .2)
                env.setdefault("partition", .1)
            env.setdefault("min_door", .8)
            result, plans = architecture_engine.evaluate(text, parsed["rooms"], env, self.lang, balanced=self.balanced)
            self.plans = [[p] for p in plans]
        for issue in result["issues"]:
            self.warn(" ".join(issue[k] for k in ("message", "suggestion") if issue.get(k)))

    def analyse(self):
        t, f = self.t, self.fields
        if not self.doc and ("storeys" not in f or re.search(r"(?im)^\s*(?:rdc|ground floor)\s*:", self.text)):
            if self.adjustments or self.impact:
                self.block(t("La comparaison du plan d’impact et les modifications guidées sont réservées à l’étude R+2 ou R+3. Reprenez le programme détaillé.",
                             "Lot plan comparison and guided changes are available for the R+2 or R+3 study. Edit the detailed brief."))
            return self.traditional()
        if self.adjustments:
            labels = {"site": t("Terrain", "Plot"), "court": t("Cour", "Court"),
                      "side": t("Coin de cour", "Court corner"), "rooms": t("Chambres", "Bedrooms"),
                      "street": t("Façade sur rue", "Street frontage"), "garage": t("Places de garage","Garage bays"),
                      "lock_court": t("Emprise de la cour verrouillée","Locked court footprint"),
                      "lock_side": t("Côté de cour verrouillé","Locked courtyard side"),
                      "lock_stair": t("Escalier verrouillé","Locked stairs"),
                      "lock_rooms": t("Nombre de chambres verrouillé","Locked bedroom count"),
                      "rear": t("Escalier en fond","Stair at rear"),
                      "salon_m2": t("Surface cible du salon en m²","Target living area in m²"),
                      **{k: t(*label) for k,label in residential.TITLES.items()}}
            for k, v in self.adjustments.items():
                if k in ("lock_stair","lock_court"):
                    v = t("position conservée","position retained")
                elif k == "rear":
                    v = t("position à contrôler, déjà en fond si le plan le permet","check rear alignment, may already be there")
                elif k == "lock_side" and v=="center":
                    v = t("Patio intérieur","Interior patio")
                elif k in ("side","lock_side"):
                    v = t("Au fond à gauche", "Rear left") if v == "left" else t("Au fond à droite", "Rear right")
                elif k in residential.OPTIONS:
                    v = t(*residential.OPTIONS[k][v])
                self.say(t("Modification · ", "Change · ")+labels[k]+" : "+v+(" m" if k=="street" else ""))
        if f.get("ambiguous"):
            self.block(t("Informations contradictoires ou répétées. Précisez un lot, une cote par élément et un total de chambres.",
                         "Ambiguous brief. Specify one lot, one dimension pair per item and a bedroom total."))
        if "storeys" in f:
            self.say("R+"+str(f["storeys"]))
        if "site" in f:
            self.say(t("Terrain ", "Plot ")+pair(f["site"]))
        if "court" in f:
            self.say(t("Cour à confirmer ", "Proposed court ")+pair(f["court"]))
        area = self.read_lot()
        self.lot_area = area
        try:
            self.shape = parcels.read(self.phrase,t)
        except ValueError as exc:
            self.block(str(exc))
        if ("terrain d'angle" in self.phrase or "deuxieme rue" in self.phrase) and not f.get("lateral"):
            self.block(t("Précisez la deuxième rue à gauche ou à droite, vue depuis la rue principale.","Indicate the second street on the left or right."))
        if f.get("storeys") not in (2,3):
            self.block(t("Pour ce nombre d’étages, utiliser le programme détaillé par niveau.",
                         "Use a detailed floor brief for this number of levels."))
        self.garage, self.units = housing.read(self)
        self.profile_requested |= (f.get("side")=="center" or bool(f.get("lateral")) or f.get("storeys")==3 or "salon_m2" in self.adjustments or self.garage != 0 or self.units != "family" or "garage" in self.adjustments
                                   or bool(re.search(r"\bmarrake(?:ch|sh)\b", self.phrase))
                                   or bool(residential.STREET.search(self.phrase)))
        reason = residential.unsupported(housing.remaining(self.phrase), t)
        if reason:
            self.block(reason)
        self.stack(*self.site(area))

    def run(self):
        try:
            self.analyse()
            if self.stair_kind == "l" and self.plans and any(
                    p.get("level",{}).get("stairs",{}).get("kind") != "l" for v in self.plans for p in v):
                self.block(self.t("Programme incompatible avec le L.", "Programme incompatible with L stair."))
        except Pause:
            self.plans = []
        self.require(next(self.turns, None) is None, self.t("Réponses incompatibles avec le programme.", "Unexpected replies."))
        for i, stack in enumerate(self.plans):
            self.out["choices"].append(dict(label=self.t("Variante ", "Option ")+chr(65+i),
                                            floors=[floor_summary(p) for p in stack]))
            if self.stair_kind == "l":
                self.out["choices"][-1]["coordination"] = stack[0]["stair_review"]
            if self.residential:
                self.out["choices"][-1].update(residential=self.residential[i], climate=self.climate[i])
        if self.plans and self.residential:
            edits.compare(self.out["choices"], self.plans)
            housing.describe_paths(self.out["choices"], self.plans, self.t)
        if self.plans:
            self.out.update(ready=True, alternatives=len(self.plans), floors=self.out["choices"][0]["floors"])
        return self.out, self.plans

def revision(text, answers, adjustments, change, document, lang, balanced, impact=None, baseline=None):
    if not document and (parse(text).get("storeys") not in (2,3) or
            re.search(r"(?im)^\s*(?:rdc|ground floor)\s*:", text)):
        raise InvalidReply("Pour ce programme détaillé, modifiez la demande originale. / Edit the original detailed brief.")
    previous = validate_adjustments(adjustments or {})
    current_rooms = int(previous["rooms"]) if "rooms" in previous else parse(text).get("bedrooms")
    if current_rooms is None:
        for answer in answers:
            if answer["key"] == "rooms":
                value = answer["value"].strip()
                current_rooms = int(value) if value.isdigit() else parse(value).get("bedrooms")
    updates = parse_change(change, current_rooms, baseline)
    new = dict(previous, **updates)
    for key in ("rooms","side"):
        if "lock_"+key in new and key in new and new["lock_"+key] != new[key]:
            raise InvalidReply("Modification incompatible avec le verrou. Annulez d’abord la modification précédente.")
    changed = {"section"} | (updates.keys() & residential.OPTIONS.keys())
    if "garage" in updates:
        changed.update(("garage","impact","impact_source","survey","void","corner"))
    if "rooms" in updates:
        changed.add("rooms")
    if "site" in updates:
        changed.update(("site", "street"))
        if "street" not in updates:
            new.pop("street", None)
    if "street" in updates:
        changed.add("street")
    if "court" in updates:
        changed.update(("court", "slash"))
    if "side" in updates:
        changed.add("side")
    if updates.keys() & {"site", "street", "court", "side"}:
        changed.update(("impact", "impact_source", "survey", "void", "corner"))
        # The new survey can interrupt replay before the preference questions.
        # Retain explicit choices, never consent or a survey confirmation.
        for answer in answers:
            key = answer["key"]
            if key in residential.OPTIONS and answer["value"] in residential.OPTIONS[key]:
                new.setdefault(key, answer["value"])
    if updates.keys() & residential.OPTIONS.keys():
        for answer in answers:
            if answer["key"] == "side" and answer["value"] in ("left", "right"):
                new.setdefault("side", answer["value"])
    # The impact question may interrupt replay before the bedroom question.
    # Carry the previously confirmed count, independent of changed geometry.
    if updates.keys() & {"site", "street", "court", "side"} and "rooms" not in new:
        for answer in answers:
            if answer["key"] == "rooms":
                count = answer["value"].strip()
                n = int(count) if count.isdigit() else parse(count).get("bedrooms")
                if n and 1 <= n <= 99:
                    new["rooms"] = str(n)
    retained = {a["key"]: a for a in answers if a["key"] not in changed}
    replayed = []
    # Keep only replies valid for the actual question under the changed brief.
    for _ in range(17):
        result, _ = Conversation(text, replayed, document, lang, balanced,
                                 impact=impact, adjustments=new).run()
        q = result.get("question")
        if not q or q["key"] not in retained:
            break
        candidate = replayed + [retained.pop(q["key"])]
        try:
            Conversation(text, candidate, document, lang, balanced,
                         impact=impact, adjustments=new).run()
        except InvalidReply:
            break
        replayed = candidate
    return new, replayed
