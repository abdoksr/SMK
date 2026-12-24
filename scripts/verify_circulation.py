"""Audit des accès directs, indépendant de la sélection des variantes.

Depuis la racine du dépôt, avec les dépendances du backend installées :
    python scripts/verify_circulation.py
    python scripts/verify_circulation.py dossier_de_plans

Comme pour verify_diversity, le second mode relit uniquement les JSON bruts
01s1.json, 01s2.json, etc. Les refus attendus sont hors de la mesure. Le code
de sortie vaut 1 si une série attendue manque ou compte moins de trois graphes
distincts. Le score du banc principal reste inchangé.

Un lien est une porte ou un passage déclaré d'au moins 800 mm entre deux
pièces nommées. Les miroirs, les positions et les tronçons répétés ne
comptent pas. Cette mesure ne prouve pas que le trajet complet est praticable.
"""

import argparse
import sys
from collections import Counter
from math import isfinite
from pathlib import Path

DAY = {"kitchen", "living"}
COMMON = DAY | {"entry", "corridor"}


def links(plan):
    """Reconstituer les liaisons sans consulter les notes ni les ID du moteur."""
    names = {0: "Extérieur"}
    rooms = {"Extérieur": "outside"}
    for cell in plan["cells"]:
        number, name = cell["number"], cell["name"]
        if not name or name in rooms or number in names:
            raise ValueError("Nom ou numéro de pièce ambigu")
        names[number] = name
        rooms[name] = cell["role"]
    edges = set()
    for op in plan["openings"]:
        if op["kind"] not in ("door", "open"):
            continue
        if not isfinite(op["clear"]) or op["clear"] < 0:
            raise ValueError("Largeur de passage invalide")
        if op["clear"] >= 800:
            a, b = sorted((names[op["a"]], names[op["b"]]))
            if a == b:
                raise ValueError("Passage vers la même pièce")
            edges.add((op["kind"], a, b))
    if not edges:
        raise ValueError("Plan sans liaison exploitable")
    return rooms, frozenset(edges)


def series(plans):
    """Mesurer les différences par type, par paire de pièces et hors zone jour."""
    if len(plans) != 3:
        raise ValueError("Un trio complet est requis")
    rooms, graphs = zip(*(links(plan) for plan in plans))
    if not rooms[0] == rooms[1] == rooms[2]:
        raise ValueError("Les pièces et leurs usages diffèrent entre les variantes")

    def day_only(a, b):
        roles = {rooms[0][a], rooms[0][b]}
        return roles <= COMMON and bool(roles & DAY)

    changed = sorted(frozenset.union(*graphs) - frozenset.intersection(*graphs))
    pairs = {frozenset((a, b) for _, a, b in graph) for graph in graphs}
    only_day = bool(changed) and all(day_only(a, b) for _, a, b in changed)
    return len(set(graphs)), len(pairs), only_day, changed


def check(folder, balanced):
    # Reprendre uniquement le banc et son lecteur de sorties, jamais son classement.
    from scripts.verify_diversity import CASES, load

    mode = "équilibré" if balanced else "standard"
    counts = Counter()
    missing = day = three_pairs = 0
    for index, (name, _, expected, text, width, depth) in enumerate(CASES, 1):
        if expected != "plan":
            continue
        prefix = f"{index:02}{'b' if balanced else 's'}"
        plans, issues = load(folder, prefix, text, width, depth, balanced)
        if len(plans) != 3:
            missing += 1
            print(prefix, name, f"— {len(plans)} variante(s) sur 3", *issues)
            continue
        distinct, pairs, day_only, changed = series(plans)
        counts[distinct] += 1
        day += day_only
        three_pairs += pairs == 3
        scope = "zone jour seule" if day_only else "autres liaisons"
        if not changed:
            scope = "identiques"
        detail = ", ".join(f"{kind} {a}–{b}" for kind, a, b in changed)
        print(prefix, name, f"— {distinct} graphe(s), {scope}", detail)
    complete = sum(counts.values())
    print(
        f"{mode} — {complete} trios, {missing} série(s) incomplète(s), "
        f"1/2/3 graphes : {counts[1]}/{counts[2]}/{counts[3]}, "
        f"{day}/{counts[2] + counts[3]} variations limitées à la zone jour, "
        f"{three_pairs}/{complete} trios distincts même sans le type de passage"
    )
    return complete > 0 and not missing and counts[3] == complete == three_pairs


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path)
    args = parser.parse_args()
    results = [check(args.folder, balanced) for balanced in (False, True)]
    raise SystemExit(0 if all(results) else 1)
