"""Opt-in Moroccan residential programme for the guided courtyard house.

Recognise only declared preferences. There is no inference from the client's
name, city, or language. Full-clause matching is required for follow-up edits.
"""
import re

from guide_rules import norm


OPTIONS = {
    "reception": {
        "moroccan": ("Salon marocain avec sedaris", "Moroccan salon with sedari seating"),
        "both": ("Salon marocain et séjour familial", "Moroccan salon and family room"),
        "modern": ("Séjour moderne", "Modern living room"),
    },
    "kitchen": {
        "open": ("Cuisine ouverte", "Open kitchen"),
        "closed": ("Cuisine fermée", "Closed kitchen"),
        "courtyard": ("Cuisine fermée avec accès direct à la cour", "Closed kitchen with direct courtyard access"),
        "semi": ("Cuisine semi-ouverte", "Semi-open kitchen"),
    },
    "privacy": {
        "yes": ("Protéger l’axe de l’entrée", "Screen the entrance axis"),
        "no": ("Sans exigence particulière", "No specific requirement"),
    },
}
TITLES = {
    "reception": ("Réception", "Reception"),
    "kitchen": ("Cuisine", "Kitchen"),
    "privacy": ("Intimité", "Privacy"),
}
QUESTIONS = {
    "reception": ("Comment souhaites-tu recevoir les invités ?", "How would you like to welcome guests?"),
    "kitchen": ("Quelle cuisine souhaites-tu ?", "Which kitchen layout do you prefer?"),
    "privacy": ("Faut-il protéger les pièces de vie du regard depuis la porte sur rue ?",
                "Should the living spaces be screened from the street entrance?"),
}
HINTS = {
    "reception": ("Le séjour familial occupe une pièce distincte à l’étage.",
                  "A separate family room occupies an upstairs room."),
    "kitchen": ("L’accès direct comporte une porte de cuisine sur la cour à son niveau de départ.",
                "Direct access requires a kitchen door onto the court at its base level."),
    "privacy": ("Contrôle dans l’axe de la porte uniquement. Les vues obliques restent à étudier.",
                "Checks the doorway axis only. Review oblique views separately."),
}

_MOROCCAN = r"(?:salon marocain(?: avec (?:des )?sedd?aris?)?|sedd?aris?|moroccan salon(?: with sedari seating)?)"
_FAMILY = r"(?:(?:sejour|salon|espace) familial|family room)"
_DIRECT = r"(?:(?:avec |et )?(?:un |une )?(?:acces|porte|sortie)(?: directe?)? (?:sur|a|vers) la cour|donnant sur la cour)"
# Longest matches first: 'cuisine fermée avec accès direct...' is one request.
_SIGNALS = {
    "reception": {
        "both": rf"{_MOROCCAN} (?:et|avec|and|\+) (?:un )?{_FAMILY}",
        "moroccan": _MOROCCAN,
        "modern": r"(?:(?:salon|sejour) (?:moderne|europeen|contemporain)|modern living room)",
    },
    "kitchen": {
        "courtyard": rf"(?:cuisine(?: fermee)?,? {_DIRECT}(?: depuis la cuisine)?|closed kitchen with direct courtyard access)",
        "semi": r"(?:cuisine semi[ -]ouverte|semi[ -]open kitchen)",
        "closed": r"(?:cuisine (?:fermee|separee)|closed kitchen)",
        "open": r"(?:cuisine ouverte|open kitchen)",
    },
    "privacy": {
        "no": r"(?:sans exigence (?:particuliere|d'intimite)|no specific requirement)",
        "yes": r"(?:(?:preserver|proteger|respecter) l'intimite(?: familiale)?|entree (?:preservant l'intimite|protegee|discrete)|intimite familiale|proteger l'axe de l'entree|screen the entrance axis|privacy)",
    },
}
PATTERNS = {key: re.compile(r"\b(?:"+"|".join(f"(?P<{name}>{rx})" for name,rx in choices.items())+r")\b")
            for key, choices in _SIGNALS.items()}


def edit(clause):
    for key, pattern in PATTERNS.items():
        match = pattern.fullmatch(clause)
        if match:
            return {key: match.lastgroup}
    return {}


def read(phrase, adjustments):
    """Return explicit settings, conflicts and the switch for guided questions."""
    chosen, conflicts = {}, set()
    for key, pattern in PATTERNS.items():
        if key in adjustments:
            chosen[key] = adjustments[key]
            continue
        values = {m.lastgroup for m in pattern.finditer(phrase)}
        if key == "reception" and values == {"moroccan"} and re.search(rf"\b{_FAMILY}\b", phrase):
            values = {"both"}
        if len(values) > 1:
            conflicts.add(key)
        elif values:
            chosen[key] = values.pop()
    active = bool(re.search(r"\b(?:marocain(?:e)?|moroccan)\b", phrase) or conflicts or
                  chosen.keys() & {"privacy", "reception"} or chosen.get("kitchen") in ("closed", "courtyard", "semi")
                  or "kitchen" in adjustments)
    return chosen, conflicts, active


def court_side(phrase):
    """Auto-answer only a side that unambiguously describes the courtyard."""
    match = re.search(r"\b(?:cour|patio|courtyard)\b(?: (?:de |of )?\d+(?:[.,]\d+)?\s*m?"
                      r"\s*(?:x|\*|sur|by|/)\s*\d+(?:[.,]\d+)?\s*m?)? "
                      r"(?:(?:au fond|a l'arriere|rear|back) )?(?:a )?(gauche|droite|left|right)\b", phrase)
    if match:
        return "left" if match[1] in ("left", "gauche") else "right"


def unsupported(phrase, t):
    if re.search(r"\b(?:appartements?|logements?|studios?|habitations?) (?:independants?|separes?|autonomes?|(?:par|a chaque) (?:etage|niveau))\b|"
                 r"\b(?:independent (?:flats?|apartments?)|(?:flat|apartment) (?:per|on each) (?:floor|level))\b", phrase):
        return t("Un appartement indépendant par étage exige des accès et équipements privatifs. "
                 "Le modèle guidé dessert un seul logement. Utilisez le programme détaillé par niveau.",
                 "Independent apartments need separate entrances and facilities. This model serves one home. Use the detailed floor brief.")
    if re.search(r"\b(?:garage|parking|stationnement)\b", WITHOUT_CAR.sub("", phrase)):
        return t("Garage ou stationnement hors du gabarit R+2. Étudier l’accès voiture et la place nécessaire avant le tracé.",
                 "A garage or parking space needs a separate vehicle access and space study before drafting.")
    if (re.search(rf"\b{_DIRECT}\b", PATTERNS["kitchen"].sub("", phrase))
            or re.search(r"\b(?:sans|pas de) (?:sejour|salon|espace) familial\b|"
                         r"\b(?:entree|porte d'entree) (?:a )?(?:gauche|droite)\b|"
                         r"\b(?:salon marocain|sedd?aris?) (?:en u|pour \d+|\d+ places)\b|"
                         r"\b(?:salon marocain|(?:salon|sejour|espace) familial|cuisine (?:fermee|ouverte)) "
                         r"(?:au |a l'|en )?(?:rdc|rez|etage|r\+|premier etage|deuxieme etage)", phrase)):
        return t("Emplacement, capacité ou accès spécifique hors du modèle. Précisez la distribution dans le programme détaillé.",
                 "Specific position, capacity or access outside the model. Use the detailed brief.")
    if re.search(rf"\bcuisine (?:semi[ -])?ouverte {_DIRECT}\b|\b(?:open kitchen with direct courtyard access|"
                 r"entree en chicane|deux salons marocains|"
                 r"salon marocain et salon (?:europeen|moderne)|sans cuisine|sans salon|sans sedaris?|"
                 r"pas (?:de |d'|une? )?(?:salon|cuisine|sedari)|(?:cuisine|salon) (?:au|a l') ?(?:rdc|rez|etage|r\+))\b", phrase):
        return t("Cette disposition précise du salon, de la cuisine ou de l’entrée nécessite le programme détaillé. "
                 "Aucune substitution automatique.", "Use the detailed brief for this layout. No automatic substitution.")
    return None


WITHOUT_CAR = re.compile(r"\b(?:sans|pas de|no|without) (?:garage|parking|stationnement)\b")
SITE_AREA = re.compile(r"\b(?:terrain|parcelle|site|plot) (?:de |of )?(\d+(?:[.,]\d+)?)\s*m2\b")
STREET = re.compile(r"\b(?:facade sur rue|facade principale|street frontage) "
                    r"(?:(?:orientee?|exposee?) )?(?:(?:au |vers (?:l')?|a l'|plein |facing ))?"
                    r"(nord|sud|est|ouest|north|south|east|west)\b(?![- ](?:est|ouest|east|west)\b)")
CARDINALS = {"nord":"north", "sud":"south", "ouest":"west", "est":"east"}


def site_checks(conv, size, remainder):
    """Compare areas to the complete site, including unbuilt setbacks."""
    from decimal import Decimal
    t = conv.t
    areas = SITE_AREA.findall(remainder)
    if areas:
        area = Decimal(str(size[0])) * Decimal(str(size[1]))
        if conv.shape:
            from parcel_geometry import lot_outline
            try:
                area = Decimal(str(lot_outline(conv.shape, size, t).plot.area)) / 1_000_000
            except ValueError as exc:
                conv.block(str(exc))
        for raw in areas:
            if Decimal(raw.replace(",", ".")) != area:
                measured = format(area.normalize(), "f")
                conv.block(t(f"La surface annoncée de {raw} m² contredit les dimensions du terrain. "
                             f"Le contour donne {measured.replace('.', ',')} m².",
                             f"The stated area of {raw} m² conflicts with the plot dimensions. "
                             f"The parcel outline gives {measured} m²."))
    values = {CARDINALS.get(s, s) for s in STREET.findall(remainder)}
    source = (conv.impact or {}).get("fields", {}).get("street_orientation")
    if len(values) > 1 or values and source and source not in values:
        conv.block(t("Orientations de façade contradictoires. Vérifiez le plan d’impact.",
                     "Conflicting frontage orientations. Check the site plan."))
    if values:
        conv.front = values.pop()
        direction = next(k for k,v in CARDINALS.items() if v == conv.front)
        conv.say(t(f"Façade sur rue vers le {direction}" if direction in ("nord","sud") else
                   f"Façade sur rue vers l’{direction}", f"Street frontage facing {conv.front}"))
        conv.warn(t("Orientation déclarée, à vérifier sur le relevé. Aucun calcul thermique.",
                    "User-supplied orientation. Check against the survey. No thermal simulation."))
    return STREET.sub(" ", SITE_AREA.sub(" ", WITHOUT_CAR.sub(" ", remainder)))


def annotate_frontage(conv, floors):
    """Count real bay positions. A second exposure does not prove through ventilation."""
    front = getattr(conv, "front", None)
    if not front:
        return
    for p in floors:
        street = {o["a"] for o in p["openings"] if o["kind"] == "window" and not o["b"] and o["box"][1] == 0}
        names = [c["name"] for c in p["cells"] if c["number"] in street]
        p["quality"].update(frontage=front, street_window_rooms=names)


def collect(conv, bedrooms, commercial):
    t = conv.t
    values, conflicts, active = read(conv.phrase, conv.adjustments)
    if not conv.profile_requested:
        return None
    if conflicts:
        fields = ", ".join(t(*TITLES[k]) for k in sorted(conflicts))
        conv.block(t("Préférences contradictoires. Précisez un choix pour ", "Conflicting preferences. Specify one option for ")+fields)
    if conv.units == "family":
        conv.say(t("Habitat marocain · logement familial" if not commercial else "Habitat marocain · commerce et logement",
                   "Moroccan house · family home" if not commercial else "Moroccan house · shop and home"))
    else:
        conv.say(t("Habitat marocain · logements indépendants", "Moroccan housing · independent homes"))
    for key, options in OPTIONS.items():
        if conv.units != "family":
            options = {k:v for k,v in options.items() if k not in ("both","courtyard")}
        if key not in values:
            reply = conv.ask(key, t(*QUESTIONS[key]), [(v, t(*label)) for v, label in options.items()], t(*HINTS[key]))
            value = norm(reply)
            if key == "privacy":
                value = {"oui":"yes","non":"no"}.get(value, value)
            values[key] = edit(value).get(key, value)
        choice = values[key]
        conv.require(choice in options, t("Choisissez une des options proposées pour ", "Choose a listed option for ")+t(*TITLES[key]))
        conv.say(t(*options[choice]))
        if choice == "both" and bedrooms > (1 if commercial or conv.garage else 3)+2*(conv.fields.get("storeys",2)-2):
            conv.block(t(f"Le séjour familial et {bedrooms} chambres dépassent la capacité de cette distribution. "
                         "Conservez les chambres avec un seul salon ou reprenez le programme détaillé.",
                         f"The family room and {bedrooms} bedrooms exceed this layout. Choose a single living room or use a detailed brief."))
    if values["privacy"] == "yes":
        conv.warn(t(*HINTS["privacy"]))
    conv.warn(t("Vérifier sur site les vues voisines, le soleil, les protections solaires et l’aération de la cour.",
                "Check facing windows, sun, shading and courtyard ventilation on site."))
    return dict(values, privacy=values["privacy"] == "yes")
