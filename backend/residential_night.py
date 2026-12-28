"""Décalage du seuil de nuit par rapport à l'escalier, en millimètres."""
from shapely.errors import GEOSException

from comfort import bed_offset
from residential_edit import second_front


def offset(plate, room, landing, left, right):
    """Décaler dans la première chambre, côté opposé à la volée.

    Reprendre les dimensions exactes du mobilier en inversant le côté
    d'appui du lit et du placard. La fenêtre centrée reste en place.
    Laisser au tracé d'origine les baies en retour sur cour et l'accès
    à la seconde rue si le lit pourrait le condamner.
    """
    log = getattr(plate, "night_edits", None)
    if (log is None or not plate.index or left != plate.a or right == plate.right
            or right > plate.hall_end or not plate.site.reception):
        return False
    side = second_front.get()
    if side and ((side == "left") != plate.site.left):
        return False
    original = left + 100
    # Réservation de porte = passage + deux montants de 50 mm.
    start = right - 100 - (plate.door + 100)
    if start < plate.core or original >= plate.core:
        return False
    change = dict(room=plate.cells[room]["name"], shift_mm=start-original)
    log.append(change)
    plate.hinged(room, landing, start, plate.low, -1, opposite=True)
    plate.item(room, "bed", left+30, plate.a+bed_offset(plate.low-plate.a, 580, 225), 1950, 1400)
    plate.item(room, "wardrobe", left, plate.low-580, 1300, 580)
    plate.plan["night_offset"] = change
    return True


def checked_option(build, *args, **kwargs):
    """En cas d'échec, reprendre exactement le même candidat non décalé.

    Pas de partage entre requêtes. Un seul essai de repli, avec tous les
    contrôles initiaux sur le niveau, les accès et la superposition.
    """
    edits = []
    try:
        result = build(*args, **kwargs, night_edits=edits)
    except (ValueError, ArithmeticError, GEOSException):
        if not edits:
            raise
    else:
        if not edits or result[0] is not None:
            return result
    return build(*args, **kwargs, night_edits=None)
