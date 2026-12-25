"""Traceable evidence for French subdivision briefs. No project-specific constants."""
import re
import unicodedata


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    return " ".join(s.replace("’", "'").replace("×", "x").split())


def metres(s):
    return float(re.sub(r"\s*m\s*(?=\d)", ".", s.lower()).strip(" m").replace(",", "."))


_HEIGHT = r"\d{1,2}(?:[.,]\d{1,2}\s*m|\s*m\s*\d{1,2}|\s*m)"


def extract(pages):
    """A rule stays scoped to the category, page and passage that established it."""
    found = []
    for page in pages:
        text = norm(page["text"])
        text = re.split(r"article \d+\s*:\s*reglementation specifique au complexe", text)[0]
        if not text:
            continue

        def record(code, m, fr, en, value, kind="", number=None):
            found.append(dict(code=code, label=fr, en=en, value=value, page=page["page"],
                              source=m[0][:260], kind=kind, number=number, read=page["source"]))

        if "hauteur maximale" in text and "constructions" in text:
            for m in re.finditer(rf"({_HEIGHT}),?\s*pour les r\s*\+\s*([1-9])(\s*(?:/?\s*c\b|commerciaux|avec (?:rdc commercial|commerce)))?"
                                 r"\s*,?\s*(?:toutes )?superstructures comprises", text):
                k = "R+" + m[2] + (" C" if m[3] else "")
                value = metres(m[1])
                record("maximum", m, "Plafond avec superstructures", "Cap including rooftop structures",
                       f"{k} · {value:g} m", k, value)
            for m in re.finditer(r"parapets et acroteres.{0,80}?ne depassant pas ("+_HEIGHT+r")", text):
                record("parapet", m, "Tolérance des acrotères", "Parapet allowance", f"{metres(m[1]):g} m")
        for pattern, level, index in (
            (rf"lots [^.;]{{0,60}}avec rdc commercial de ({_HEIGHT}) de hauteur \(hsp\)"
             r".{0,90}?mezzanine.{0,85}?r\+(\d)", 2, 1),
            (rf"immeubles r\+(\d) avec rdc commercial de ({_HEIGHT}) de hauteur \(hsp\).{{0,48}}mezzanine", 1, 2),
        ):
            for m in re.finditer(pattern, text):
                k = "R+" + m[level] + " C"
                h = metres(m[index])
                record("hsp", m, "Commerce avec mezzanine · HSP", "Shop with mezzanine · clear height",
                       f"{k} · {h:g} m", k, h)
        for m in re.finditer(r"terrasses des lots en r\+(\d) seront accessibles.{0,54}?cage d.escalier et "
                             rf"une buanderie de (\d+(?:[.,]\d+)?) m2,.{{0,40}}?totale de ({_HEIGHT})", text):
            area, height = metres(m[2]), metres(m[3])
            record("roof", m, "Terrasse accessible, cage et buanderie", "Accessible roof, stairs and laundry",
                   f"R+{m[1]} · {area:g} m² · {height:g} m", "R+"+m[1]+"*", [area, height])
        for m in re.finditer(r"(?:dimensions des cours.{0,70}?plan (?:de )?masse impact|"
                             r"cours sont implantees.{0,70}?plan d.impact)", text):
            if not any(r["code"] == "impact" and r["page"] == page["page"] for r in found):
                record("impact", m, "Cour à localiser et coter", "Confirm court position and size", "Plan d’impact")
        for m in re.finditer(r"cours des lots commerciaux debuteront au (\d+)(?:er|e|eme) etage", text):
            record("start", m, "Départ de la cour commerciale", "Commercial courtyard starts at",
                   "R+"+m[1], "C", int(m[1]))
        for m in re.finditer(r"murs separatifs des cours.{1,50}?hauteur de ("+_HEIGHT+r")", text):
            record("boundary", m, "Murs séparatifs de cour", "Court walls", f"{metres(m[1]):g} m")
        for m in re.finditer(r"cours donnant sur les pieces non habitables.{1,74}?(\d+)\s*x\s*(\d+) m", text):
            record("reduced", m, "Réduction réservée aux pièces non habitables", "Non-habitable rooms only",
                   f"{m[1]} × {m[2]} m", number=[int(m[1]), int(m[2])])
        for m in re.finditer(r"ordonnancement architectural des groupements.{1,130}?approuve", text):
            record("design", m, "Ordonnancement à vérifier", "Check approved elevations", "Commerce / collectif", "C")
        for m in re.finditer(rf"encorbellements et saillies seront de ({_HEIGHT}) pour les voies de ({_HEIGHT})"
                             rf".{{0,126}}?seront de ({_HEIGHT})", text):
            p1, width, p2 = map(metres, m.groups())
            record("road", m, "Saillies selon largeur de voie", "Projection by street width",
                   f"{width:g} m → {p1:g} m · > {width:g} m → {p2:g} m", number=[width, p1, p2])
        for m in re.finditer(r"representeront les (\d+/\d+) de la facade.{1,100}?minimum de "
                             r"(\d+(?:[,.]\d+)?) m par rapport au mitoyen", text):
            record("projection", m, "Façade et recul du mitoyen", "Frontage and boundary setback",
                   f"{m[1]} · ≥ {metres(m[2]):g} m")
    return found


def applies(k, kind):
    return (not k or not kind or k == kind or (k == "C" and kind.endswith(" C"))
            or (k.endswith("*") and kind.split()[0] == k[:-1]))


def public(rules, lang, kind=None):
    return [dict(label=r["label"] if lang == "fr" else r["en"], value=r["value"], source=r["source"],
                 status="unknown" if r["code"] == "impact" else "review", page=r["page"])
            for r in rules if applies(r["kind"], kind)]


def lookup(rules, code, kind):
    values = [r["number"] for r in rules if r["code"] == code and applies(r["kind"], kind)]
    return values[0] if values and all(v == values[0] for v in values) else None
