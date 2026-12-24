"""SMK Archicad desktop reader. Standard library only, no network outside loopback.

Distributed verbatim in the Windows kit. No credentials, project names, paths,
coordinates or element identifiers are included in the resulting JSON.
"""
import argparse
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
import json
import math
from pathlib import Path
import sys
from uuid import UUID

TYPES = ("Wall", "Door", "Window", "Slab", "Roof", "Column", "Beam", "Zone")
COMMANDS = ("GetProductInfo", "GetElementsByType", "GetPropertyIds", "GetPropertyValuesOfElements")
FORMAT = "smk.archicad.1"
LIMIT = 32 * 1024 * 1024


def read(port, command, **params):
    if type(port) is not int or not 19723 <= port <= 19743 or command not in COMMANDS:
        raise ValueError("Commande ou port interdit.")
    body = {"command": "API." + command}
    if params:
        body["parameters"] = params
    # A fixed IPv4 loopback endpoint. No proxies, DNS resolution or redirects.
    client = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        client.request("POST", "/", json.dumps(body).encode(), {"Content-Type": "application/json"})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("Réponse Archicad indisponible.")
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("Réponse trop grande.")
        result = json.loads(raw.decode("utf-8-sig"))
        if result["succeeded"] is not True:
            raise ValueError("Commande indisponible.")
        return result["result"]
    finally:
        client.close()


def _valid_amount(v):
    return type(v) in (float, int) and 0 <= v <= 1e12 and math.isfinite(v)


def _count(v, maximum=1_000_000):
    return type(v) is int and 0 <= v <= maximum


def validate(report):
    """Shared, closed schema. Keep this module independent of the cloud app."""
    keys = {"format", "created_at", "version", "build", "counts", "measured_zones", "area_m2"}
    if not isinstance(report, dict) or set(report) != keys or report["format"] != FORMAT:
        raise ValueError("Format inconnu.")
    stamp = report["created_at"]
    if not isinstance(stamp, str) or len(stamp) != 20 or not stamp.isascii():
        raise ValueError("Date manquante.")
    date = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    if date.strftime("%Y-%m-%dT%H:%M:%SZ") != stamp:
        raise ValueError("Date incorrecte.")
    if not _count(report["version"], 99) or report["version"] < 24 or not _count(report["build"]) or not report["build"]:
        raise ValueError("Version inconnue.")
    counts = report["counts"]
    if not isinstance(counts, dict) or set(counts) != set(TYPES) or not all(map(_count, counts.values())):
        raise ValueError("Décompte incorrect.")
    measured, area = report["measured_zones"], report["area_m2"]
    if not _count(measured, counts["Zone"]) or (measured > 0 and report["version"] < 25):
        raise ValueError("Décompte de zones incorrect.")
    if (measured and not _valid_amount(area)) or (not measured and area is not None):
        raise ValueError("Surface incohérente.")
    return report


def _area(port, zones):
    # Zone_CalculatedArea is optional, in m² as returned by the JSON API.
    ids = read(port, "GetPropertyIds", properties=[
        {"type": "BuiltIn", "nonLocalizedName": "Zone_CalculatedArea"}])
    prop = ids["properties"][0].get("propertyId")
    if not prop:
        return []
    props = [{"propertyId": {"guid": str(UUID(prop["guid"])).upper()}}]
    areas = []
    for start in range(0, len(zones), 250):
        part = zones[start:start + 250]
        values = read(port, "GetPropertyValuesOfElements", elements=part,
                      properties=props)["propertyValuesForElements"]
        if not isinstance(values, list) or len(values) != len(part):
            raise ValueError("Nombre de zones incohérent.")
        for item in values:
            row = item.get("propertyValues") or []
            value = row[0].get("propertyValue", {}) if len(row) == 1 else {}
            if value.get("status") == "normal" and value.get("type") == "area" and _valid_amount(value.get("value")):
                areas.append(value["value"])
    return areas


def product_info(port):
    """Check only the local API identity before requesting any elements."""
    info = read(port, "GetProductInfo")
    version = info["version"]
    build = info["buildNumber"]
    if not _count(version, 99) or version < 24 or not _count(build) or not build:
        raise ValueError("Version Archicad incompatible.")
    return version, build


def collect(port):
    version, build = product_info(port)
    counts, zones = {}, []
    for kind in TYPES:
        rows = read(port, "GetElementsByType", elementType=kind)["elements"]
        if not isinstance(rows, list):
            raise ValueError("Liste invalide.")
        ids = [str(UUID(row["elementId"]["guid"])).upper() for row in rows]
        if len(set(ids)) != len(ids):
            raise ValueError("Éléments répétés.")
        counts[kind] = len(ids)
        if kind == "Zone":
            zones = [{"elementId": {"guid": value}} for value in ids]
    areas = []
    if zones and version >= 25:
        try:
            areas = _area(port, zones)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            # Missing/unsupported area data must not turn into a fictitious zero.
            print("Surfaces indisponibles. Seuls les décomptes seront enregistrés.")
    return validate({
        "format": FORMAT,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": version, "build": build, "counts": counts,
        "measured_zones": len(areas), "area_m2": round(math.fsum(areas), 4) if areas else None,
    })


def main():
    parser = argparse.ArgumentParser(description="Lecture locale de la maquette ouverte dans Archicad")
    parser.add_argument("--port", type=int, default=19723, choices=range(19723, 19744))
    parser.add_argument("--check", action="store_true", help="Tester la connexion sans lire les éléments.")
    args = parser.parse_args()
    try:
        if args.check:
            version, build = product_info(args.port)
            print(f"Archicad {version} / build {build} / port {args.port}")
            print("Connexion locale OK. Aucun element lu. Aucun rapport cree.")
            return 0
        report = collect(args.port)
        filename = "SMK-Archicad-" + report["created_at"].replace(":", "") + ".json"
        with Path(__file__).resolve().with_name(filename).open("x", encoding="utf-8") as out:
            json.dump(report, out, indent=2, allow_nan=False)
        print("Fichier créé dans le dossier de la passerelle :", filename)
        print("Zones mesurées :", report["measured_zones"], "/", report["counts"]["Zone"])
        print("Vérifiez le fichier avant de le rattacher au projet dans SMK.")
        return 0
    except FileExistsError:
        print("Un rapport de la même seconde existe déjà. Relancez la lecture.")
    except PermissionError:
        print("Extrayez le kit dans un dossier où vous pouvez créer un fichier.")
    except (OSError, HTTPException, ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError):
        print("Lecture interrompue. Vérifiez la maquette ouverte, le port Archicad et le dossier du kit.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
