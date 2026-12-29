"""One disposable, bounded process per drawing. No project data or secrets in argv."""

import sys

if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (420 << 20,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (34, 35))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    from sheet_analysis import process
    from sheet_reader import LIMIT, SheetError

    scale, action, confirmed = sys.argv[1:]
    try:
        data = sys.stdin.buffer.read(LIMIT + 1)
        result = process(data, scale, action, confirmed == "1")
        if action != "review" and (len(result) > (12 << 20) or not result.startswith(b"%PDF-")):
            raise SheetError("PDF de sortie invalide ou supérieur à 12 Mio. Isolez une vue.")
    except SheetError as error:
        sys.stdout.buffer.write(str(error).encode())
        raise SystemExit(2) from None
    sys.stdout.buffer.write(result)
