"""Audit indépendant de la répartition des surfaces du banc SMK, sans réseau.

Depuis la racine du dépôt, avec les dépendances du backend :
    python scripts/verify_diversity.py
    python scripts/verify_diversity.py dossier_de_plans

Le second mode lit les sorties brutes nommées 01s1.json, 01b2.json, etc.
(indice du cas sur deux chiffres, mode s/b, rang de la variante). Un fichier
manquant n'est jamais remplacé par une génération. Un refus reste hors des
mesures de diversité et ne modifie en rien le score de test_puissance_smk.py.
Sortie 1 si une série attendue manque, est incomplète ou contient un doublon.
Le seuil de 10 % décrit les écarts entre variantes, sans effet sur ce statut.
"""

import argparse
import json
import sys
from collections import defaultdict
from itertools import combinations, product
from pathlib import Path

from shapely import Polygon, union_all
from shapely.affinity import scale

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_puissance_smk import (
    CASES,
    architecture_engine,
    brief_interpreter,
    dimension_faults,
)


def layouts(plan):
    """Comparer les quatre réflexions du même rectangle, en millimètres."""
    center = (round(plan["width"] * 1000) / 2, round(plan["depth"] * 1000) / 2)
    shapes = [(c["role"], Polygon(c["polygon"])) for c in plan["cells"]]
    if not shapes or any(not p.is_valid or p.area <= 0 for _, p in shapes):
        raise ValueError("Pièce sans contour valide")
    for sx, sy in product((1, -1), repeat=2):
        parts = defaultdict(list)
        for role, shape in shapes:
            parts[role].append(scale(shape, sx, sy, origin=center))
        # La clé exacte garde les cloisons entre pièces de même usage. Elle
        # ignore les noms, l'ordre des sommets et les points droits superflus.
        key = tuple(
            sorted(
                (role, p.normalize().simplify(0).normalize().wkb)
                for role, group in parts.items()
                for p in group
            )
        )
        yield key, {role: union_all(group) for role, group in parts.items()}


def changed(a, b):
    """Part utile non commune par usage, après la meilleure superposition.

    Une chambre reste une chambre, quel que soit son numéro. Le dénominateur
    est la plus grande des deux surfaces utiles mesurées sur les contours.
    """
    first = a[0][1]
    second = b[0][1]
    total = max(
        sum(p.area for p in first.values()), sum(p.area for p in second.values())
    )
    common = first.keys() & second.keys()
    best = max(
        sum(first[k].intersection(other[k]).area for k in common) for _, other in b
    )
    return (total - best) / total


def series(plans):
    options = [list(layouts(plan)) for plan in plans]
    distinct = len({min(key for key, _ in images) for images in options})
    gaps = [changed(a, b) for a, b in combinations(options, 2)]
    return distinct, gaps


def load(folder, prefix, text, width, depth, balanced):
    if folder is not None:
        files = [p for i in (1, 2, 3) if (p := folder / f"{prefix}{i}.json").is_file()]
        return [json.loads(f.read_text(encoding="utf-8")) for f in files], []
    parsed = brief_interpreter.analyse(text, "fr")
    if dimension_faults(parsed.get("envelope"), width, depth):
        raise ValueError(f"{prefix} : enveloppe mal interprétée")
    report, plans = architecture_engine.evaluate(
        text,
        parsed["rooms"],
        {
            "width": width,
            "depth": depth,
            "wall": 0.25,
            "partition": 0.1,
            "min_door": 0.8,
        },
        "fr",
        balanced=balanced,
    )
    return plans, [i["id"] for i in report["issues"]]


def check(folder, balanced):
    mode = "équilibré" if balanced else "standard"
    complete = unique = separated = pairs = missing = 0
    for index, (name, _, expected, text, width, depth) in enumerate(CASES, 1):
        if expected != "plan":
            continue
        prefix = f"{index:02}{'b' if balanced else 's'}"
        plans, issues = load(folder, prefix, text, width, depth, balanced)
        if len(plans) != 3:
            missing += 1
            print(prefix, name, f"— {len(plans)} variante(s) sur 3", *issues)
            continue
        distinct, gaps = series(plans)
        complete += 1
        unique += distinct == 3
        # Convention de comparaison pour l'audit, sans arrondir avant le seuil.
        count = sum(gap >= 0.10 for gap in gaps)
        separated += count == 3
        pairs += count
        print(prefix, name, f"— {distinct}/3 distinctes —", *(f"{x:.2%}" for x in gaps))
    print(
        f"{mode} — {complete} trios, {missing} série(s) incomplète(s), "
        f"{unique}/{complete} sans doublon miroir, {separated}/{complete} "
        f"avec écarts ≥ 10 % sur les 3 paires, {pairs}/{3 * complete} paires ≥ 10 %"
    )
    return complete > 0 and missing == 0 and complete == unique


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path)
    args = parser.parse_args()
    results = [check(args.folder, balanced) for balanced in (False, True)]
    raise SystemExit(0 if all(results) else 1)
