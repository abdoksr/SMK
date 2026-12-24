"""SMK P10. Frozen, synthetic single-level briefs and external expectations."""

from dataclasses import dataclass
from hashlib import sha256
import json

if __package__:
    from .housing_samples import Sample, flat
else:
    from housing_samples import Sample, flat


@dataclass(frozen=True)
class Brief(Sample):
    # Side of a fixed north setback, clear width and depth in mm.
    cut: tuple[str, int, int] = ("", 0, 0)

    @property
    def text(self):
        text = super().text
        if not self.cut[0]:
            return text
        side, w, h = self.cut
        shape = "U" if side == "central" else "L"
        return (f"Forme en {shape}. Retrait {side} de {w} x {h} mm.\n"
                + text + "\n- Cuisine ouverte sur le séjour.")


def _samples():
    def build(prefix, title, cases):
        for i, (w, h, rooms, opts) in enumerate(cases, 1):
            yield Brief(f"{prefix}{i}", f"{title} {i}", (w, h), rooms, **opts)

    opposite = dict(entrance="sud", lounge="nord")
    yield from build("A", "T2 compact", [
        (9.15, 7.2, flat(4, 22, 8, 13, 5, 1.5, 3.5), {}),
        (6.85, 9.85, flat(4, 21, 8, 13, 5, 2, 5), {}),
        (10.8, 6.2, flat(4, 22, 8.5, 13, 5, 2, 3.5), opposite),
        (9.3, 7.1, flat(4, 23, 8, 12, 5, 1.5, 3.5), dict(entrance="est")),
        (7.2, 9.2, flat(4, 20, 8, 13, 5, 2, 5), dict(entrance="ouest")),
        (9.5, 7.3, flat(4, 22, 9, 13, 5, 2, 4), dict(free_text=(
            "Je souhaite un T2 de 9,5 m sur 7,3 m avec une entrée de 4 m², un séjour de 22 m², "
            "une cuisine de 9 m², une chambre de 13 m², une salle de bain de 5 m², un WC de 2 m² "
            "et un dégagement de 4 m². Murs extérieurs de 25 cm et cloisons de 10 cm. "
            "Entrée au nord. Séjour au sud."))),
    ])
    yield from build("B", "T3 orienté", [
        (12.2, 7.7, flat(5, 26, 10, 13, 12, 6, 2, 7), opposite),
        (8.7, 10.8, flat(5, 25, 10, 14, 12, 6, 2, 7), {}),
        (9.8, 9.6, flat(5, 24, 11, 14, 12, 6, 2, 7), dict(entrance="ouest")),
        (11.2, 8.4, flat(5, 25, 11, 14, 12, 6, 2, 7), dict(entrance="est")),
        (10.8, 8.9, flat(5, 27, 10, 14, 12, 6, 2, 7), {}),
        (12.4, 7.85, flat(5, 27, 11, 14, 12, 6, 2, 7), opposite),
    ])
    yield from build("C", "T4 familial", [
        (13.2, 8.4, flat(5, 28, 12, 16, 12, 11, 6, 2, 8), {}),
        (13.4, 8.35, flat(5, 29, 12, 16, 12, 11, 6, 2, 8), opposite),
        (12.8, 8.7, flat(5, 28, 11, 15, 13, 12, 6, 2, 8), dict(entrance="est")),
        (11.6, 9.5, flat(5, 27, 11, 15, 13, 12, 6, 2, 8), dict(entrance="ouest")),
        (10, 11.4, flat(6, 28, 11, 15, 13, 12, 6, 2, 9), {}),
        (14, 8.2, flat(5, 30, 12, 16, 13, 11, 6, 2, 8), {}),
    ])
    party = dict(party_walls=("est", "ouest"))
    yield from build("D", "Maisons en bande et en angle", [
        (8.8, 10.7, flat(5, 25, 10, 14, 12, 6, 2, 7), party),
        (11.7, 8.1, flat(5, 25, 10, 14, 13, 6, 2, 7), dict(entrance="est", party_walls=("ouest",))),
        (12.4, 7.6, flat(5, 26, 10, 13, 12, 6, 2, 7), dict(entrance="ouest", party_walls=("est",))),
        (9.5, 7, flat(4, 22, 8, 13, 5, 2, 4), party),
        (13.4, 8.25, flat(5, 28, 12, 16, 12, 11, 6, 2, 8), party),
        (9.4, 10.1, flat(5, 26, 10, 14, 12, 6, 2, 7), party | opposite),
    ])
    yield from build("E", "Deux pièces d’eau", [
        (12.95, 8.03, flat(5, 26, 10, 13, 12, 6, 2, 7, 4, wet=True), {}),
        (12.85, 8.05, flat(5, 25, 10, 14, 12, 6, 2, 7, 4, wet=True), opposite),
        (12.6, 8, flat(5, 26, 10, 13, 12, 6, 2, 7, 4, wet=True), {}),
        (13, 7.95, flat(5, 26, 10, 13, 12, 6, 2, 7, 4, wet=True), dict(seats=4)),
        (12.75, 8.2, flat(5, 27, 10, 13, 12, 6, 2, 7, 5, wet=True), {}),
        (13.15, 8, flat(5, 26, 10, 14, 12, 6, 2, 7, 4, wet=True), opposite),
    ])
    def court(living, parent=16, area=16):
        return flat(5, living, 13, parent, 13, 12, 8, 3, 12, area, patio=True)
    villa = dict(patio=True)
    yield from build("F", "Villa marocaine à cour centrale", [
        (12, 12, court(31), villa | dict(seats=4)),
        (12.1, 12, court(31), villa | dict(seats=6)),
        (11.9, 12.1, court(30), villa | opposite),
        (12.2, 12, court(32, 17), villa),
        (12, 12.25, court(31, area=17), villa),
        (11.9, 11.9, court(29, area=15), villa),
    ])
    def recess(side, w, h):
        return dict(cut=(side, w, h))
    yield from build("G", "Terrain avec retrait", [
        (11, 9.1, flat(5, 19, 9, 14, 12, 6, 4, 10), recess("nord-est", 2900, 2000)),
        (11.1, 9, flat(5, 19, 9, 14, 12, 6, 4, 10), recess("nord-ouest", 3000, 2000)),
        (11, 9, flat(5, 19, 9, 14, 12, 6, 4, 10), recess("central", 2800, 2100)),
        (11.2, 9, flat(5, 20, 9, 14, 12, 6, 4, 10), recess("central", 3200, 1800)),
        (11.3, 9.1, flat(5, 20, 9, 14, 13, 6, 4, 10), recess("nord-est", 3000, 2200)),
        (11.1, 9, flat(5, 18, 10, 14, 12, 6, 4, 10), recess("nord-ouest", 2800, 2200)),
    ])
    yield from build("H", "Repas et séparation de la cuisine", [
        (9.2, 7.2, flat(4, 22, 8, 13, 5, 2, 4), dict(seats=6)),
        (10.25, 6.55, flat(4, 22, 8, 13, 5, 2, 4, enclosed=True), dict(seats=4)),
        (12.1, 7.8, flat(5, 26, 10, 14, 12, 6, 2, 7, enclosed=True), dict(seats=6)),
        (12, 8, flat(5, 27, 10, 14, 12, 6, 2, 7), opposite | dict(seats=6)),
        (13, 8.65, flat(5, 29, 12, 16, 12, 11, 6, 2, 8, enclosed=True), dict(seats=6)),
        (13.2, 8.55, flat(5, 30, 12, 16, 12, 11, 6, 2, 8), dict(seats=6)),
    ])
    capacity = dict(refusal="CAPACITY")
    contradiction = dict(extra="Cuisine ouverte sur le séjour.", refusal="KITCHEN_CONFLICT")
    yield from build("I", "Capacité et contradictions", [
        (7.6, 7.6, flat(4, 23, 9, 14, 5, 2, 4), capacity),
        (8.7, 9.6, flat(5, 27, 11, 14, 12, 6, 2, 7), capacity),
        (11, 8.7, flat(5, 29, 12, 16, 12, 11, 6, 2, 8), capacity),
        (9.4, 7.1, flat(4, 22, 8, 13, 5, 2, 4, enclosed=True), contradiction),
        (12.1, 7.9, flat(5, 26, 10, 14, 12, 6, 2, 7, enclosed=True), contradiction),
        (12.9, 8.8, flat(5, 29, 12, 16, 12, 11, 6, 2, 8, enclosed=True), contradiction),
    ])
    small = flat(4, 23, 8, 12, 5, 2, 4)
    yield from build("J", "Relevés et demandes incomplètes", [
        (9.3, 7.3, small, dict(extra="Conserver les murs existants.", refusal="SCOPE")),
        (9.6, 7.1, small, dict(extra="Conserver les colonnes.", refusal="SCOPE")),
        (9.4, 7.3, small, dict(extra="Forme en L. Retrait de 15 x 2 m.", refusal="FOOTPRINT")),
        (9.5, 7.1, small, dict(extra="Forme en U. Retrait de 2 x 10 m.", refusal="FOOTPRINT")),
        (0, 0, (), dict(free_text="Une maison de plain-pied avec un grand patio à Marrakech.", refusal="MISSING")),
        (0, 0, (), dict(free_text="T3 de 11 m sur 8 m, avec deux chambres, une cuisine et un séjour.",
                       refusal="MISSING")),
    ])


SAMPLES = tuple(_samples())


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def reserved():
    """Deterministic stratified split, independent of any generated plan."""
    selected = set()
    for group in sorted({s.code[0] for s in SAMPLES}):
        pool = sorted((s for s in SAMPLES if s.code[0] == group), key=lambda s: digest("SMK10/" + s.text))
        selected.update(s.code for s in pool[:2 if group in "FG" else 1])
    return frozenset(selected)


RESERVED = reserved()
FINGERPRINT = digest(json.dumps(
    [(s.code, s.text, s.rooms, s.size, s.refusal, s.code in RESERVED) for s in SAMPLES],
    ensure_ascii=False, separators=(",", ":")))
