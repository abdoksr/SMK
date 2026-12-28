"""P15 acceptance on a fixed public corpus and frozen, synthetic P14 briefs.

The whole file is presented to each reader. The regulation reader is
evaluated on ONE declared reference page per file. No legal conclusions.
"""
from pathlib import Path
import argparse
import json
from time import perf_counter

import regulation_catalog as catalogue

# Page index is 1-based. Expected subject is a reading check, separate from
# the file fingerprint or any of the application patterns.
PAGES = {
    "01": (1, "architect"), "04": (1, "التعمير"), "05": (1, "ruine"),
    "08": (1, "incendie"), "10": (1, "rurales"), "11": (1, "travaux"),
    "12": (1, "marchés publics"), "14": (1, "ordre"), "15": (8, "urbanisme"),
    "16": (12, "incendie"), "17": (11, "thermique"), "18": (1, "terre"),
    "19": (3, "parasismique"), "20": (4, "énergétique"), "21": (5, "casablanca"),
    "22": (1, "47-18"), "23": (1, "guichet"), "24": (1, "parasismique"),
    "25": (1, "accessibilit"), "26": (1, "régions"), "27": (1, "provinces"),
    "28": (1, "communes"), "29": (1, "énergétique"), "30": (1, "énergétique"),
    "31": (1, "littoral"), "32": (1, "12-03"), "33": (2, "urbanisme"),
    "34": (10, "énergétique"), "35": (7, "ventilation"), "36": (12, "passages")
}


def reference(data):
    """P14 path, independent of mode and unchanged. No lots returned."""
    import guide_service
    from fastapi import HTTPException
    try:
        result = json.loads(guide_service.worker(data))
    except HTTPException as err:
        return {"read": False, "status": err.status_code}
    return {"read": True, "rules": len(result["rules"])}


def document(key, data, balanced):
    import guide_service
    if key not in PAGES or catalogue.identified(data) != key:
        raise ValueError("Unexpected file")
    page, word = PAGES[key]
    row = dict(mode="balanced" if balanced else "standard", doc=key, page=page)
    start = perf_counter()
    part = guide_service.read_regulation(data, page, 1, "ara" if key=="04" else "fra")
    record = part["pages"][0]
    match = part["matches"][0]
    hits = record["signals"]
    text = " ".join(record["text"].lower().split())
    row.update(total=part["total"], read=bool(record["page"]==page and
               part["total"]==match["pages"] and match["id"]==key and len(text)>100),
               anchor=word in text, source=record["source"], reason=record.get("reason"),
               hints=len(hits), traceable=bool(hits) and all(
                   x["excerpt"] in record["text"] and record["text"].startswith(x["reference"],x["offset"])
                   and not x["verified"] for x in hits))
    # The same PDF reader is shared by both modes. Exercise the real review
    # and selected-source flow too. Do not feed unverified excerpts into a solver.
    req = guide_service.Review(text="Maison R+2, terrain 8 x 10 m, cour 3 x 4 m au fond à droite.",
                               balanced=balanced, territory={"city":"Marrakech", "source_ids":[key]})
    response, _ = guide_service.evaluate(req, "synthetic", {})
    checks = response["regulation"]["checks"]
    expected = "excluded" if key=="21" else "review"
    row.update(scope=any(x["code"]=="source_"+key and x["status"]==expected for x in checks),
               seconds=round(perf_counter()-start,2))
    return row


def housing():
    import guide
    import regulation_checks
    import verify_p14 as frozen

    class WithRegulations(guide.Conversation):
        def run(self):
            result, plans = super().run()
            if plans:
                checks = regulation_checks.assess(
                    {"city":"Marrakech","source_ids":["21"]},result,plans,self.doc,self.impact)
                if (checks["blocking"] or not any(
                        x["code"]=="source_21" and x["status"]=="excluded" for x in checks["checks"])):
                    raise ValueError("Unexpected regulatory outcome")
            return result, plans

    class Mode:
        Conversation = WithRegulations
        revision = staticmethod(guide.revision)
    for balanced in (False,True):
        for case in frozen.CASES:
            yield frozen.run(Mode, case, balanced)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--pdf",type=Path,help="Public corpus, named 01.pdf to 36.pdf (see PAGES)")
    parser.add_argument("--before",action="store_true")
    parser.add_argument("--housing",action="store_true")
    args=parser.parse_args()
    if args.housing:
        for r in housing():
            print(json.dumps(r),flush=True)
    if args.pdf:
        for k in PAGES:
            buf=(args.pdf/(k+".pdf")).read_bytes()
            if args.before:
                print(json.dumps(dict(doc=k,**reference(buf))),flush=True)
            for b in (False,True):
                print(json.dumps(document(k,buf,b)),flush=True)


if __name__=="__main__":
    main()
