"""Banc d'essai de l'assistant plans SMK.

Usage (depuis la racine du dépôt SMK, dépendances du backend installées) :
    python test_puissance_smk.py

Aucun réseau, aucune base de données, aucun envoi. Produit rapport_puissance.csv.
Le script contrôle la géométrie lui-même, sans se fier au score du moteur.
Il lit les dimensions dans le texte, vérifie les accès, et lance chaque cas
dans les deux modes du moteur (standard et équilibré).
"""
import csv
import io
import sys
import time
from pathlib import Path

backend = next((p for p in (Path("backend"), Path(".")) if (p / "architecture_engine.py").exists()), None)
if backend is None:
    sys.exit("Lance ce script depuis la racine du dépôt SMK.")
sys.path.insert(0, str(backend.resolve()))

import ezdxf
from shapely.geometry import LineString, Polygon, box

import architecture_engine
import architecture_files
import brief_interpreter

T2 = [("Entrée", 4), ("Séjour", 22), ("Cuisine", 8), ("Chambre", 12),
      ("Salle de bain", 5), ("WC", 1.5), ("Dégagement", 3.5)]
T3 = [("Entrée", 5), ("Séjour", 26), ("Cuisine", 10), ("Chambre 1", 13), ("Chambre 2", 12),
      ("Salle de bain", 6), ("WC", 2), ("Dégagement", 7)]
T4 = [("Entrée", 5), ("Séjour", 28), ("Cuisine", 12), ("Chambre parentale", 16), ("Chambre 2", 12),
      ("Chambre 3", 11), ("Salle de bain", 6), ("WC", 2), ("Dégagement", 8)]
NORTH = "- Entrée au nord.\n- Séjour au sud.\n"


def brief(width, depth, rooms, constraints=NORTH):
    lines = "".join(f"- {name} : {area} m²\n" for name, area in rooms)
    return (f"Enveloppe extérieure : {width} m x {depth} m.\n"
            "Murs extérieurs : 25 cm. Cloisons : 10 cm.\n"
            f"Programme (surfaces utiles) :\n{lines}Contraintes :\n{constraints}")


# (identifiant, niveau, attendu, texte, largeur, profondeur)
CASES = []


def add(cid, level, width, depth, rooms, constraints=NORTH, expected="plan"):
    CASES.append((cid, level, expected, brief(width, depth, rooms, constraints), width, depth))


add("T2 9x7,2", 1, 9, 7.2, T2)
add("T3 12x7,8", 1, 12, 7.8, T3)
add("T4 13x8,5", 1, 13, 8.5, T4)
add("T2 peu profond 10x6,5", 2, 10, 6.5, T2)
add("T2 long 11x6", 2, 11, 6, T2)
add("T3 carré 10x9,3", 2, 10, 9.3, T3)
add("T3 profond 8,5x11", 2, 8.5, 11, T3)
add("T3 entrée sud", 2, 12, 7.8, T3, "- Entrée au sud.\n- Séjour au nord.\n")
add("T3 entrée est", 3, 12, 7.8, T3, "- Entrée à l'est.\n")
add("T3 cuisine fermée", 3, 12, 7.8, [("Cuisine fermée" if n == "Cuisine" else n, a) for n, a in T3])
add("T3 deux salles d'eau", 3, 13, 8, T3 + [("Salle d'eau", 4)])
add("T3 avec bureau", 3, 13, 8, T3 + [("Bureau", 8)])
add("Impossible 100 m² dans 8x8", 4, 8, 8, T4, expected="refus")
add("Impossible chambres de 40 m²", 4, 12, 7.8,
    [(n, 40 if n.startswith("Chambre") else a) for n, a in T3], expected="refus")

CASES += [
    ("Langage libre avec dimensions", 5, "plan",
     "Je voudrais un T2 de 9 m sur 7,2 m avec une entrée de 4 m², un séjour de 22 m², une cuisine "
     "ouverte de 8 m², une chambre de 12 m², une salle de bain de 5 m², un WC de 1,5 m² et un "
     "dégagement de 3,5 m². L'entrée au nord.", 9, 7.2),
    ("Demande incomplète", 5, "refus", "Fais-moi un joli appartement lumineux.", 10, 8),
]


def shapes(items):
    return [Polygon(item) for item in items]


def control(plan, width, depth):
    """Contrôles indépendants du moteur. Retourne la liste des défauts."""
    faults = []
    cells = shapes(c["polygon"] for c in plan["cells"])
    walls = shapes(plan["geometry"]["walls"])
    envelope = box(0, 0, width * 1000, depth * 1000)

    if any(not p.is_valid for p in cells):
        faults.append("polygone invalide")
    if any(a.intersection(b).area > 100 for i, a in enumerate(cells) for b in cells[i + 1:]):
        faults.append("pièces qui se chevauchent")
    if any(p.difference(envelope).area > 100 for p in cells + walls):
        faults.append("hors enveloppe")

    for cell, shape in zip(plan["cells"], cells):
        gap = abs(shape.area / 1e6 - cell["requested"]) / cell["requested"]
        if gap > 0.05:
            faults.append(f"{cell['name']} : écart {gap:.0%}")

    for o in plan["openings"]:
        if o["kind"] == "door" and o["clear"] < 800:
            faults.append(f"porte de {o['clear']} mm")

    windows = [box(*o["box"]) for o in plan["openings"] if o["kind"] == "window"]
    for cell, shape in zip(plan["cells"], cells):
        if cell["role"] in ("bedroom", "living") and not any(shape.distance(w) <= 260 for w in windows):
            faults.append(f"{cell['name']} sans fenêtre")

    objects = shapes(o["polygon"] for o in plan["objects"])
    if any(o.intersection(w).area > 100 for o in objects for w in walls):
        faults.append("équipement dans un mur")

    kinds = {o["kind"] for o in plan["objects"]}
    for needed in ("fridge", "dining_table", "bed", "toilet", "shower"):
        if needed not in kinds:
            faults.append(f"équipement absent : {needed}")

    raw = architecture_files.dxf(plan, "fr").decode("utf-8")
    doc = ezdxf.read(io.StringIO(raw))
    if doc.header.get("$INSUNITS") != 4:
        faults.append("DXF sans unité mm")
    if doc.audit().errors:
        faults.append("DXF : erreurs d'audit")
    surfaces = list(doc.modelspace().query('LWPOLYLINE[layer=="SMK-SURFACES"]'))
    if len(surfaces) != len(cells) or not all(s.closed for s in surfaces):
        faults.append("DXF : contours de pièces incomplets")
    return faults


def reachable(links, start, through=None):
    """Pièces atteignables. Si `through` est donné, seules ces pièces se traversent."""
    seen, todo = {start}, [start]
    while todo:
        room = todo.pop()
        if through is not None and room != start and room not in through:
            continue
        for other in links.get(room, ()):
            if other not in seen:
                seen.add(other)
                todo.append(other)
    return seen


def access_faults(plan):
    """Vérifie sur la géométrie chaque passage déclaré, puis les parcours depuis l'entrée."""
    cells = {c["number"]: c for c in plan["cells"]}
    shape = {n: Polygon(c["polygon"]) for n, c in cells.items()}
    links, faults, entrance = {}, [], False
    for o in plan["openings"]:
        if o["kind"] not in ("door", "open"):
            continue
        x0, y0, x1, y1 = o["box"]
        passage = box(x0, y0, x1, y1) if o["kind"] == "door" else LineString([(x0, y0), (x1, y1)])
        ends = [n for n in (o["a"], o["b"]) if n in cells]
        if any(shape[n].distance(passage) > 1 for n in ends):
            faults.append("passage déclaré mais non adjacent")
            continue
        if len(ends) == 2:
            a, b = ends
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
        elif ends and cells[ends[0]]["role"] == "entry":
            entrance = True

    start = next((n for n, c in cells.items() if c["role"] == "entry"), None)
    if start is None or not entrance:
        return faults + ["pas de porte d'entrée vérifiée"]
    everywhere = reachable(links, start)
    circulation = {n for n, c in cells.items() if c["role"] in ("entry", "corridor")}
    direct = reachable(links, start, circulation)
    for n, c in cells.items():
        if n not in everywhere:
            faults.append(f"{c['name']} inaccessible")
        elif c["role"] == "bedroom" and n not in direct:
            faults.append(f"{c['name']} : accès par le séjour, la cuisine ou une autre pièce")
    return faults


def dimension_faults(read, width, depth):
    """Compare l'enveloppe lue dans le texte aux dimensions demandées."""
    if not read or not read.get("width") or not read.get("depth"):
        return ["dimensions non lues dans le texte"]
    if abs(read["width"] - width) > 0.001 or abs(read["depth"] - depth) > 0.001:
        return [f"dimensions mal lues : {read['width']} x {read['depth']} m"]
    return []


def run(case, balanced):
    cid, level, expected, text, width, depth = case
    start = time.perf_counter()
    try:
        analysis = brief_interpreter.analyse(text, "fr")
        read = analysis.get("envelope")
        misread = dimension_faults(read, width, depth) if expected == "plan" else []
        # Les dimensions de référence servent seulement à poursuivre les contrôles
        # quand la lecture échoue ; l'échec de lecture reste compté comme un défaut.
        used = (width, depth) if misread or expected == "refus" else (read["width"], read["depth"])
        report, plans = architecture_engine.evaluate(
            text, analysis["rooms"],
            dict(width=used[0], depth=used[1], wall=0.25, partition=0.1, min_door=0.8),
            "fr", balanced=balanced)
        if plans:
            faults = misread + sorted({f for plan in plans
                                        for f in control(plan, width, depth) + access_faults(plan)})
            if expected == "refus":
                status, detail = "ECHEC", "plan généré alors qu'un refus était attendu"
            else:
                status, detail = ("DEFAUT", " ; ".join(faults)) if faults else ("REUSSI", f"{len(plans)} variantes")
        else:
            detail = " ; ".join(misread + [i["message"] for i in report["issues"][:2]]) or "aucune explication"
            status = "REUSSI" if expected == "refus" else "ECHEC"
    except Exception as error:  # un plantage est un échec, même pour un refus attendu
        status, detail = "PLANTAGE", f"{type(error).__name__}: {error}"
    return dict(mode="équilibré" if balanced else "standard", cas=cid, niveau=level, attendu=expected, statut=status,
                secondes=round(time.perf_counter() - start, 2), detail=detail)


def main():
    results = []
    for balanced in (False, True):
        print(f"\n=== Mode {'équilibré' if balanced else 'standard'} ===")
        for case in CASES:
            r = run(case, balanced)
            results.append(r)
            print(f"{r['statut']:<9} N{r['niveau']}  {r['cas']:<32} {r['secondes']:>6}s  {r['detail'][:110]}")

    with open("rapport_puissance.csv", "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=results[0].keys(), delimiter=";")
        writer.writeheader()
        writer.writerows(results)

    print("\nNiveaux : 1 courant, 2 formes, 3 typologies, 4 refus, 5 langage")
    for mode in ("standard", "équilibré"):
        rows = [r for r in results if r["mode"] == mode]
        levels = []
        for level in sorted({r["niveau"] for r in rows}):
            group = [r for r in rows if r["niveau"] == level]
            levels.append(f"N{level} {sum(r['statut'] == 'REUSSI' for r in group)}/{len(group)}")
        passed = sum(r["statut"] == "REUSSI" for r in rows)
        print(f"  {mode:<10} {passed}/{len(rows)} ({passed / len(rows):.0%})  |  {', '.join(levels)}")


if __name__ == "__main__":
    main()
