"""Off-host scheduled backups. No HTTP endpoint, no persistent restore server."""
import os
from contextlib import contextmanager
from pathlib import Path
import secrets
import socket
import subprocess
from tempfile import TemporaryDirectory
from datetime import datetime, timezone

from cryptography.fernet import Fernet
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError

import backup


def capture(client, names, path, key, *, max_bytes=None):
    """Both portals must belong to one snapshot-capable deployment."""
    if len(set(names.values())) != 2 or set(names) != {"finance", "org"}:
        raise ValueError("Two distinct sources required")
    sources = {k: client[name] for k, name in names.items()}
    if any("users" not in db.list_collection_names() for db in sources.values()):
        raise ValueError("Check source databases")
    hello = client.admin.command("hello")
    if not (hello.get("setName") or hello.get("msg") == "isdbgrid"):
        raise ValueError("Online backups require replica snapshots")
    with client.start_session(snapshot=True) as session:
        backup.save(sources, path, key, session=session, max_bytes=max_bytes)


@contextmanager
def isolated_mongo():
    """Yield a local authenticated (PyMongo client, URI) pair. Never log the URI."""
    with TemporaryDirectory(prefix="smk-verify-") as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        cmd = [os.environ.get("MONGOD", "mongod"), "--dbpath", tmp, "--auth", "--port", str(port),
               "--bind_ip", "127.0.0.1", "--nounixsocket", "--wiredTigerCacheSizeGB", "0.25",
               "--setParameter", "diagnosticDataCollectionEnabled=false",
               "--logpath", str(Path(tmp) / "mongo.log")]
        # The local verifier never needs the source URI, backup key or web secrets.
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env={"PATH": os.environ["PATH"], "HOME": tmp, "LANG": "C.UTF-8"})
        try:
            uri = f"mongodb://127.0.0.1:{port}/?directConnection=true"
            pwd = secrets.token_urlsafe(48)
            with MongoClient(uri, serverSelectionTimeoutMS=500) as local:
                for _ in range(45):
                    if proc.poll() is not None:
                        raise RuntimeError("Test server exited")
                    try:
                        local.admin.command("ping")
                    except ServerSelectionTimeoutError:
                        continue
                    if (proc.poll() is not None or not Path(tmp, "mongod.lock").is_file()
                            or Path(tmp, "mongod.lock").read_text().strip() != str(proc.pid)):
                        raise RuntimeError("Unexpected test process")
                    local.admin.command("createUser", "verification", pwd=pwd, roles=["root"])
                    break
                else:
                    raise RuntimeError("Test server unavailable")
            # token_urlsafe produces only unreserved URI characters.
            auth_uri = f"mongodb://verification:{pwd}@127.0.0.1:{port}/?directConnection=true&authSource=admin"
            with MongoClient(auth_uri, serverSelectionTimeoutMS=4000) as target:
                if target.admin.command("serverStatus")["pid"] != proc.pid:
                    raise RuntimeError("Unexpected restore destination")
                yield target, auth_uri
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def rehearse(path, key):
    """Verify every restored document on an authenticated, disposable local MongoDB."""
    with isolated_mongo() as (target, _):
        targets = {k: target["verify_" + k] for k in ("finance", "org")}
        count = backup.restore(targets, path, key)
        with path.open("rb") as stream:
            collections = [item for _, item in backup.read(stream, Fernet(key)) if item["kind"] == "collection"]
        if backup.inventory(targets) != collections:
            raise ValueError("Restored indexes differ")
        return count


def cycle():
    folder = Path(os.environ["SMK_BACKUP_DIR"])
    if (not folder.is_absolute() or not folder.is_dir() or folder.is_symlink()
            or folder.stat().st_mode & 0o077 or folder.stat().st_uid != os.geteuid()
            or Path(__file__).resolve().parent.parent in folder.resolve().parents
            or folder.resolve() == Path(__file__).resolve().parent.parent):
        raise ValueError("Use a private external directory")
    key = os.environ["SMK_BACKUP_KEY"].encode()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = folder / f"smk-{stamp}-{secrets.token_hex(5)}.smkbackup"
    names = {"finance": os.environ["DB_NAME"], "org": os.environ["DB_NAME_ORG"]}
    with MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=12000) as source:
        capture(source, names, path, key)
    # A failed drill leaves the encrypted archive on disk, never a success marker.
    count = rehearse(path, key)
    with path.with_suffix(".verified").open("x") as marker:
        marker.write(f"{path.name} · {count} documents · UTC {stamp}\n")
    return path.name, count


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, help="Recheck a specific archive without reading the source")
    args = parser.parse_args()
    try:
        if args.verify:
            print("Vérification réussie", rehearse(args.verify, os.environ["SMK_BACKUP_KEY"].encode()))
        else:
            print("Sauvegarde et restauration vérifiées", *cycle())
    except Exception as error:
        raise SystemExit("Vérification interrompue · " + type(error).__name__) from None
