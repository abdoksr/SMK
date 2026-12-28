"""Deterministic, complete-clause follow-up edits for the guided residential study."""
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
    if not isinstance(values, dict) or set(values)-{"site","court","side","rooms","street","garage","salon_m2","rear","lock_rooms","lock_side","lock_stair","lock_court"}-residential.OPTIONS.keys():
        raise InvalidReply("Modifications non reconnues. / Unsupported changes.")
    clean = {}
    for key, value in values.items():
        if not isinstance(value, str) or not 1 <= len(value) <= 80:
            raise InvalidReply("Modification invalide. / Invalid change.")
        if key in residential.OPTIONS and value in residential.OPTIONS[key]:
            clean[key] = value
        elif key == "salon_m2" and re.fullmatch(r"\d{1,3}(?:\.\d{1,4})?", value) and 0 < float(value) < 1000:
            clean[key] = value
        elif ((key == "lock_rooms" and re.fullmatch(r"[1-9]\d?", value))
              or (key == "lock_side" and value in ("left","right","center"))
              or (key in ("lock_stair","lock_court") and re.fullmatch(r"\d{1,6}(?:,\d{1,6}){3}",value))
              or (key == "rear" and value == "yes")):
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


SPECIAL = re.compile(r"\b(?:gard\w*|conserv\w*|verrouill\w*|escalier|keep|lock|stairs?)\b|\b(?:salon|sejour|living room)\b[^,;]*\d\s*m2")


def design_clause(s, baseline):
    """Use an observed value for any delta, and bind explicit locks to the selected option."""
    s = re.sub(r"^(?:je veux |je voudrais |please )", "", s).strip()
    area = re.fullmatch(r"(?:(agrandis|agrandir|augmente|reduis|reduire|diminue|increase|reduce) )?"
                        r"(?:(?:le|the) )?(salon(?: marocain)?|sejour|living room) "
                        rf"(?:(de|a|by|to) )?({NUMBER})\s*m2", s)
    if area:
        value = float(area[4].replace(',', '.'))
        initial = baseline.get('salon_m2')
        if initial is None or value <= 0:
            raise InvalidReply("Choisissez une variante avec un seul séjour et indiquez une surface positive.")
        if area[1]:
            if area[3] not in ('a','to','de','by'):
                raise InvalidReply("Précisez la variation en m² ou la surface finale.")
            up = area[1].startswith(('agr','aug','inc'))
            if area[3] in ('de','by'):
                value = round(initial + (value if up else -value),4)
            elif (value-initial)*(1 if up else -1) <= 0:
                raise InvalidReply("Vérifiez le sens de la modification et la surface finale.")
        out = {'salon_m2':str(value)}
        if 'marocain' in area[2]:
            if baseline.get("reception") not in ("both","moroccan"):
                raise InvalidReply("Cette variante n’a pas de salon marocain. Modifiez le type de salon avant sa surface.")
        return out
    if re.fullmatch(r"(?:(?:deplace|deplacer|mets|place|move) )?(?:l'escalier|escalier|the stairs) (?:vers le fond|au fond|a l'arriere|to the rear)",s):
        return {'rear':'yes'}
    keep = re.fullmatch(r"(?:garde|garder|conserve|conserver|verrouille|keep|lock) (?:(?:le|la|les|the) |l')?(.+)", s)
    if not keep:
        return None
    if not baseline:
        raise InvalidReply("Sélectionnez d’abord une variante à conserver.")
    what = keep[1]
    if what in ('escalier','stairs','position de l\'escalier'):
        return {'lock_stair':baseline['stair']}
    rooms = re.fullmatch(r"(?:(\d{1,2}|"+'|'.join(WORDS)+r") )?(?:chambres?|nombre de chambres|bedrooms?)",what)
    if rooms:
        n = rooms[1]
        count = int(n) if n and n.isdigit() else WORDS.index(n)%5+1 if n else baseline['rooms']
        if count != baseline['rooms']:
            raise InvalidReply("Le nombre à conserver diffère de la variante choisie.")
        return {'lock_rooms': str(count)}
    court = re.fullmatch(r"(?:cour|courtyard|patio)(?: "+SIDE+r")?",what)
    if court and baseline['side']:
        if court[1] and ('left' if court[1] in ('left','gauche') else 'right') != baseline['side']:
            raise InvalidReply("Le côté à conserver diffère du plan choisi. Précisez le déplacement.")
        if what=='patio' and baseline['side']!='center':
            raise InvalidReply("La cour de cette variante n’est pas un patio central.")
        return {'lock_side':baseline['side'], 'lock_court':baseline['court']}
    raise InvalidReply("Verrou non reconnu. Précisez le nombre de chambres, le côté de la cour ou l’escalier.")


def parse_change(message, current_rooms=None, baseline=None):
    """Recognise complete clauses, so unsupported instructions cannot be lost."""
    result = {}
    keep_list = False
    # Keep compound preferences together without swallowing trailing instructions.
    for clause in re.split(r"\s*(?:;|,(?!\d)|\b(?:et|and)\b(?! (?:un )?(?:(?:salon|sejour|espace) familial|family room|acces direct)))\s*",
                           norm(message.replace("\n", ";"))):
        s = clause.strip(" .,!?:")
        if keep_list and s in ("l'escalier", "la cour", "les chambres", "the stairs", "the courtyard"):
            s = "garde "+s
        special = design_clause(s, baseline or {})
        keep_list = bool(special and any(k.startswith("lock_") for k in special))
        if special is not None:
            if any(k in result and result[k] != v for k,v in special.items()):
                raise InvalidReply("Objectifs incompatibles dans la même demande.")
            result.update(special)
            continue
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
