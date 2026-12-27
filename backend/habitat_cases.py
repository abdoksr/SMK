"""Frozen P14 inputs, independent of the design implementation. No customer data."""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json

from verify_p13 import CASES as ORIGINAL


@dataclass(frozen=True)
class Case:
    key: str
    text: str
    w: float
    d: float
    beds: int
    court: tuple = (3, 4)
    side: str = "right"
    garage: int = 0
    use: str = "home"
    units: str = "family"
    front: str = ""
    refuse: str = ""
    change: str = ""
    document: bool = False


def corpus():
    for c in ORIGINAL[:9]:
        yield Case("D"+c.name[1:], c.text, c.width, c.depth, 2 if c.change else c.rooms,
                   side="right" if c.change else c.side, change=c.change)
    def brief(key, w, d, n, other, *, court=(3,4), left=False, **kw):
        corner = "gauche" if left else "droite"
        s = (f"Maison marocaine R+2, terrain {w} × {d} m, cour {court[0]} × {court[1]} m "
             f"au fond à {corner}, {n} chambres, {other}.")
        return Case(key,s,w,d,n,court,"left" if left else "right",**kw)
    yield brief("D10", 9,10,3,"salon marocain, cuisine semi-ouverte",court=(3.5,4))
    yield brief("D11", 10,11,4,"séjour moderne, cuisine fermée",left=True,court=(4,4))
    yield brief("D12", 9,11,2,"commerce au RDC, cuisine semi-ouverte, salon marocain",use="shop")
    for i,(w,d,g,n) in enumerate([
            (8,10,1,2),(8.5,11,1,1),(9,10,1,2),(9,11,1,2),(10,11,1,2),(10,12,1,1),
            (9,11,2,2),(10,11,2,2),(10,12,2,2),(11,12,2,1),(9,12,2,2),(10,10,2,2)],1):
        parking = "un garage simple" if g == 1 else "un garage double"
        kitchen = ["cuisine ouverte","cuisine fermée","cuisine semi-ouverte"][i%3]
        living = "salon marocain" if i%2 else "séjour moderne"
        yield brief(f"G{i:02}",w,d,n,f"{parking}, {living}, {kitchen}",left=i%3==1,
                    court=(3.5 if i in (5,9) else 3,4),garage=g)
    for i,(w,d,base) in enumerate([
            (11,11,"home"),(12,11,"home"),(12,12,"home"),(13,12,"home"),
            (11,12,"shop"),(12,12,"shop"),(13,12.5,"shop"),
            (11,12,"garage"),(12,12,"garage"),(13,12,"garage"),
            (12,12,"duplex"),(13,12.5,"duplex")],1):
        request = dict(home="un appartement indépendant par étage",
                       shop="commerce au RDC et un appartement indépendant par étage au-dessus",
                       garage="garage simple au RDC et un appartement indépendant par étage au-dessus",
                       duplex="un duplex et un appartement indépendant")[base]
        yield brief(f"L{i:02}",w,d,2 if base in ("shop","garage") else 3,
                    request+(", séjour moderne" if i%2 else ", salon marocain")+
                    (", cuisine fermée" if i%3==0 else ", cuisine ouverte"),
                    left=bool(i%2),court=(4 if i in (3,7,10) else 3,4),
                    garage=int(base=="garage"),use="shop" if base=="shop" else "home",
                    units="duplex" if base=="duplex" else "flats")
    for i,(w,d) in enumerate([(8,10),(9,11),(9,10),(10,11),(8.5,10.5),(9,11.5),
                              (10,10),(9.5,11),(10,12),(8,10),(9,11),(10,11)],1):
        label,front = [("à l’ouest","west"),("à l’est","east"),("au nord","north"),("au sud","south")][(i-1)%4]
        yield brief(f"C{i:02}",w,d,2+i%2,f"à Marrakech, façade sur rue orientée {label}, "
                    +("salon marocain, cuisine fermée" if i%2 else "séjour moderne, cuisine ouverte")
                    +(", lot 17" if i>=10 else ""),front=front,left=i%3==0,
                    court=(3 if i!=9 else 4,4),document=i>=10)
    for i,(text,pattern) in enumerate([
        ("garage et commerce au RDC","garage.*commerce|commerce.*garage"),
        ("garage triple","trois|triple|deux véhicules|deux places"),
        ("garage double, cour dès le RDC","cour.*(niveau|garage|R\\+1)|garage.*cour"),
        ("un appartement indépendant par étage, 2 chambres au total","chambres|logements"),
        ("façade sur rue ouest et façade sur rue est","orientations"),
        ("cuisine ouverte et cuisine fermée","contradictoires"),
        ("terrain de 97 m²","contredit"),
        ("salon marocain et séjour familial, 4 chambres","familial|réception"),
        ("voie de 10 m, rue de 8 m","largeurs de voie"),
        ("une piscine couverte","gabarit|piscine"),
        ("une cour centrale","gabarit|centrale"),
        ("garage en sous-sol","sous.sol|gabarit")],1):
        yield Case(f"R{i:02}","Maison marocaine R+2 sur terrain 8 × 10 m, cour 3 x 4 m au fond à droite, "
                   + text + ".",8,10,2,refuse=pattern)


CASES = tuple(corpus())
DIGEST = sha256(json.dumps([asdict(c) for c in CASES],sort_keys=True).encode()).hexdigest()
