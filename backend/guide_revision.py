"""Deterministic, complete-clause follow-up edits for the guided R+2 study."""
import re

from guide_rules import norm
import residential_brief as residential

NUMBER = r"\d{1,3}(?:[.,]\d{1,3})?"
PAIR = rf"({NUMBER})\s*m?\s*(?:x|\*|sur|by)\s*({NUMBER})\s*(?:m(?:etres?)?)?"
SIDE = r"(?:au fond (?:a )?|a l'arriere (?:a )?|a |rear |back )?(gauche|droite|left|right)"
CONNECT = r"\s*(?:(?:de|a|du|en|mesure|mesurant|fait|est|is|of|to)\s+|[:=]\s*)?"
WORDS = "une deux trois quatre cinq one two three four five".split()
PREFIX = re.compile(r"^(?:svp[, ]+|je (?:veux|voudrais|souhaite|prefere|aimerais) +|"
                     r"j'aimerais +|peux.tu +|(?:finalement|plutot) +|"
                     r"(?:mets|mettre|passe|passer|change|changer|modifie|modifier|deplace|deplacer|"
                     r"agrandis|agrandir|reduis|reduire|choisis|choisir|ajuste|ajuster) +"
                     r"(?:(?:a|au|la|le|les|l') +)?|(?:change|move|set|make|use|i want|i'd like) +|"
                     r"(?:la|le|les|the) +|(?:une?|a) +(?=cour\b|courtyard\b|terrain\b|cuisine\b|salon\b|entree\b|patio\b))")


class InvalidReply(ValueError):
    pass


def size_value(groups):
    return tuple(float(x.replace(",", ".")) for x in groups)


def canonical(groups):
    a, b = size_value(groups)
    return f"{a:g} × {b:g} m"


def validate_adjustments(values):
    if not isinstance(values, dict) or set(values)-{"site","court","side","rooms","street","garage"}-residential.OPTIONS.keys():
        raise InvalidReply("Modifications non reconnues. / Unsupported changes.")
    clean = {}
    for key, value in values.items():
        if not isinstance(value, str) or not 1 <= len(value) <= 80:
            raise InvalidReply("Modification invalide. / Invalid change.")
        if key in residential.OPTIONS and value in residential.OPTIONS[key]:
            clean[key] = value
        elif key == "garage" and value in ("0", "1", "2"):
            clean[key] = value
        elif key in ("site", "court"):
            m = re.fullmatch(PAIR, norm(value))
            if not m or min(size_value(m.groups())) <= 0:
                raise InvalidReply("Deux cotes positives sont requises. / Two positive dimensions required.")
            clean[key] = canonical(m.groups())
        elif key == "side" and value in ("left", "right"):
            clean[key] = value
        elif key == "rooms" and re.fullmatch(r"[1-9]\d?", value):
            clean[key] = value
        elif key == "street" and re.fullmatch(NUMBER, value) and float(value.replace(",", ".")) > 0:
            clean[key] = f"{float(value.replace(',', '.')):g}"
        else:
            raise InvalidReply("Modification invalide. / Invalid change.")
    return clean


def parse_change(message, current_rooms=None):
    """Recognise complete clauses, so unsupported instructions cannot be lost."""
    result = {}
    # Keep compound preferences together without swallowing trailing instructions.
    for clause in re.split(r"\s*(?:;|,(?!\d)|\b(?:et|and)\b(?! (?:un )?(?:(?:salon|sejour|espace) familial|family room|acces direct)))\s*",
                           norm(message.replace("\n", ";"))):
        s = clause.strip(" .,!?:")
        for _ in range(6):
            v = PREFIX.sub("", s, count=1).strip()
            if v == s:
                break
            s = v
        s = re.sub(r"\s+(?:stp|svp|s'il te plait|please)$", "", s).strip()
        item = residential.edit(s)
        if re.fullmatch(r"(?:(?:un|a) )?(?:garage simple|single garage)",s):
            item["garage"] = "1"
        elif re.fullmatch(r"(?:(?:un|a) )?(?:garage double|double garage)",s):
            item["garage"] = "2"
        elif residential.WITHOUT_CAR.fullmatch(s):
            item["garage"] = "0"
        relative = re.fullmatch(r"(ajoute|ajouter|rajoute|rajouter|retire|retirer|supprime|supprimer|add|remove) +"
                                r"(\d{1,2}|"+"|".join(WORDS)+r") +(?:chambres?|bedrooms?)", s)
        room = re.fullmatch(r"(?:(?:nombre de chambres?|chambres?|bedrooms?)"+CONNECT+r")?(\d{1,2}|"
                            +"|".join(WORDS)+r")(?:\s+(?:chambres?|bedrooms?))?", s)
        if relative:
            if current_rooms is None:
                raise InvalidReply("Indiquez le nombre total de chambres souhaité. / Give the total bedroom count.")
            value = relative[2]
            delta = int(value) if value.isdigit() else WORDS.index(value) % 5 + 1
            item["rooms"] = str(current_rooms + delta if relative[1].startswith(("aj","raj","add")) else current_rooms-delta)
        elif room and re.search(r"chambre|bedroom", s):
            n = room[1]
            item["rooms"] = n if n.isdigit() else str(WORDS.index(n) % 5 + 1)
        elif m := re.fullmatch(r"(?:terrain|lot|parcelle|site|enveloppe|plot)"+CONNECT+PAIR, s):
            item["site"] = canonical(m.groups())
        elif m := re.fullmatch(r"(?:cour|patio|courtyard)"+CONNECT+PAIR+r"(?:\s+"+SIDE+r")?", s):
            item["court"] = canonical(m.groups()[:2])
            if m[3]:
                item["side"] = "left" if m[3] in ("gauche", "left") else "right"
        elif m := re.fullmatch(r"(?:cour|patio|courtyard)\s+"+SIDE, s):
            item["side"] = "left" if m[1] in ("gauche", "left") else "right"
        elif m := re.fullmatch(r"(?:facade(?: sur rue)?|street frontage|frontage)"+CONNECT+
                               rf"({NUMBER})\s*m?", s):
            item["street"] = m[1].replace(",", ".")
        if not item or any(k in result and result[k] != v for k, v in item.items()):
            raise InvalidReply(residential.unsupported(s, lambda fr, en: fr) or
                               "Consigne non reconnue ou contradictoire. Essayez « 2 chambres », "
                               "« une cour de 3 × 4 m au fond à droite » ou « cuisine fermée ».")
        result.update(item)
    return validate_adjustments(result)
