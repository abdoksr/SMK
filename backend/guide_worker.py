"""One disposable PDFium process per request. No API secrets in the child."""
import json
import sys


def read(data, args):
    import lot_document
    import guide_rules
    if args:
        return lot_document.crop(data, int(args[0]), json.loads(args[1]))
    result = lot_document.extract_document(data)
    rules = guide_rules.extract(result["pages"])
    if len(rules) > 140:
        raise lot_document.DocumentError("PDF_LIMIT", "Trop de règles. Isolez la zone concernée.")
    pages = sorted({x["page"] for x in result["warnings"]})
    warnings = ["Extraction indicative. Confirmez la ligne sur le tableau original."]
    en = ["Provisional extraction. Check the row on the original table."]
    if pages:
        suffix = " · p. " + ", ".join(map(str, pages))
        warnings.append("Lecture partielle ou incertaine"+suffix)
        en.append("Partial or uncertain reading"+suffix)
    repeated = sorted({(x["number"], x["page"]) for x in result["lots"] if "duplicate" in x["flags"]})
    if repeated:
        suffix = " · " + ", ".join(f"{n} (p. {page})" for n, page in repeated[:10])
        warnings.append("Numéros répétés"+suffix)
        en.append("Repeated numbers"+suffix)
    result = dict(pages=result["count"], lots=result["lots"], warnings=warnings, warnings_en=en, rules=rules)
    return json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (480*1024**2,)*2)
        resource.setrlimit(resource.RLIMIT_CPU, (95, 98))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    from lot_document import DocumentError, MAX_BYTES
    try:
        sys.stdout.buffer.write(read(sys.stdin.buffer.read(MAX_BYTES+1), sys.argv[1:]))
    except DocumentError as error:
        sys.stdout.buffer.write(str(error).encode())
        raise SystemExit(2) from None
