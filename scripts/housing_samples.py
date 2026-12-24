"""Frozen synthetic Moroccan housing requests. No client records or legal rules."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Sample:
    code: str
    title: str
    size: tuple[float, float]
    rooms: tuple[tuple[str, float], ...]
    entrance: str = "nord"
    lounge: str = "sud"
    party_walls: tuple[str, ...] = ()
    seats: int = 0
    patio: bool = False
    extra: str = ""
    free_text: str = ""
    refusal: str = ""

    @property
    def text(self):
        if self.free_text:
            return self.free_text
        w, d = self.size
        kind = "Villa marocaine avec patio" if self.patio else "Logement"
        requirements = [f"Entrée au {self.entrance}." if self.entrance in ("nord", "sud")
                        else f"Entrée à l’{self.entrance}.", f"Séjour au {self.lounge}."]
        if self.patio:
            requirements += ["Patio central à ciel ouvert.", "Cuisine ouverte sur le séjour."]
        if self.seats:
            requirements.append(f"Table à manger de {self.seats} places obligatoire.")
        requirements.extend(f"Façade {side} mitoyenne sans ouverture." for side in self.party_walls)
        if self.extra:
            requirements.append(self.extra)
        return "\n".join([
            f"{kind} de plain-pied.",
            f"Enveloppe extérieure : {w} m x {d} m.",
            "Murs extérieurs : 25 cm. Cloisons : 10 cm.",
            "Programme (surfaces utiles) :",
            *(f"- {name} : {area} m²" for name, area in self.rooms),
            "Contraintes :",
            *(f"- {item}" for item in requirements),
        ])


def flat(*areas, wet=False, patio=False, enclosed=False):
    count = len(areas) - 6 - wet - patio
    if not 1 <= count <= 4:
        raise ValueError("Invalid bedroom count")
    bedrooms = ["Chambre"] if count == 1 else [f"Chambre {i+1}" for i in range(count)]
    names = ["Entrée", "Séjour", "Cuisine fermée" if enclosed else "Cuisine",
             *bedrooms, "Salle de bain", "WC", "Dégagement"]
    if wet:
        names.append("Salle d’eau")
    if patio:
        names.append("Patio")
    return tuple(zip(names, areas, strict=True))


SAMPLES = (
    Sample("MA01", "T2 traversant, lot étroit", (6.6, 10.1),
           flat(4, 20, 8, 13, 5, 2, 4)),
    Sample("MA02", "T2, grande façade et quatre couverts", (10.2, 6.5),
           flat(4, 22, 8, 12.5, 5, 1.5, 3.5), seats=4),
    Sample("MA03", "T2 en français courant", (9.1, 7.3),
           flat(4, 21, 8, 13, 5, 2, 4),
           free_text="Je voudrais un T2 de 9,1 m sur 7,3 m avec une entrée de 4 m², un séjour de 21 m², "
                     "une cuisine de 8 m², une chambre de 13 m², une salle de bain de 5 m², un WC "
                     "de 2 m² et un dégagement de 4 m². Murs extérieurs de 25 cm et cloisons de 10 cm. "
                     "Entrée au nord. Séjour au sud."),
    Sample("MA04", "T3 en bande, deux murs mitoyens", (8.6, 10.9),
           flat(5, 25, 10, 14, 12, 6, 2, 7), party_walls=("est", "ouest")),
    Sample("MA05", "T3 en angle, mur mitoyen ouest", (11.8, 8),
           flat(5, 25, 10, 14, 12, 6, 2, 7), entrance="est", party_walls=("ouest",)),
    Sample("MA06", "T3, cuisine fermée et six couverts", (11.9, 7.9),
           flat(5, 26, 10, 13, 12, 6, 2, 7, enclosed=True), seats=6),
    Sample("MA07", "T3, deux pièces d’eau et accès sud", (13, 8),
           flat(5, 25.5, 10, 13.5, 12, 6, 2, 7, 4, wet=True), entrance="sud", lounge="nord"),
    Sample("MA08", "T3, deux pièces d’eau et façade plus courte", (12.8, 8.12),
           flat(5, 26, 10, 13, 12, 6, 2, 7, 4, wet=True)),
    Sample("MA09", "T3, deux pièces d’eau et programme plus généreux", (12.9, 8),
           flat(5, 27, 10, 13, 12, 6, 2, 7, 5, wet=True)),
    Sample("MA10", "T4 familial, six couverts", (13.1, 8.5),
           flat(5, 28, 12, 16, 12, 11, 6, 2, 8), seats=6),
    Sample("MA11", "T4 familial avec accès ouest", (12.9, 8.65),
           flat(5, 27, 12, 15, 13, 12, 6, 2, 8), entrance="ouest"),
    Sample("MA12", "Villa de trois chambres avec cour centrale", (12.15, 12),
           flat(5, 31, 13, 16, 13, 12, 8, 3, 12, 16, patio=True), patio=True),
    Sample("MA13", "Programme supérieur à l’intérieur disponible", (7.9, 7.4),
           flat(5, 24, 9, 13, 11, 5, 2, 6), refusal="CAPACITY"),
    Sample("MA14", "Cuisine à la fois fermée et ouverte", (11.7, 8),
           flat(5, 25, 10, 13, 12, 6, 2, 7, enclosed=True),
           extra="Cuisine ouverte sur le séjour.", refusal="KITCHEN_CONFLICT"),
    Sample("MA15", "Plateau avec poteaux à conserver sans relevé", (9.4, 7.2),
           flat(4, 22, 8, 13, 5, 2, 4), extra="Conserver les poteaux existants.", refusal="SCOPE"),
    Sample("MA16", "Demande orale incomplète", (0, 0), (),
           free_text="J’aimerais un logement pour ma famille et une petite cour pour recevoir.",
           refusal="MISSING"),
)
