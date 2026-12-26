"""Disposable isolated drawing reader. JSON only; inputs never persisted."""
import json
import sys

if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(480*1024**2,)*2)
        resource.setrlimit(resource.RLIMIT_CPU,(30,33))
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    from impact_document import extract, ImpactError, MAX_BYTES
    try:
        output=extract(sys.stdin.buffer.read(MAX_BYTES+1))
        sys.stdout.buffer.write(json.dumps(output,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode())
    except ImpactError as error:
        sys.stdout.buffer.write(str(error).encode())
        raise SystemExit(2) from None
