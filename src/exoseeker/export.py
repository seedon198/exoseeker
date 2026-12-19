"""Copy verified validation packages to human-readable names without clobbering."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .store import sha, sync_dir
from .supplement import package


def export(store, directory):
    dest = Path(directory)
    dest.mkdir(parents=True, exist_ok=True)
    with store.db() as db:
        rows = db.execute("""SELECT j.tic,j.id,r.manifest FROM runs r JOIN jobs j USING(id)
            WHERE j.state='completed' ORDER BY r.created""").fetchall()
    for tic, key, manifest in rows:
        archive = package(store, key)
        digest = hashlib.sha256(archive).hexdigest()
        sectors = "-".join(str(p["sector"]) for p in json.loads(manifest)["products"])
        output = dest / f"control-TIC{tic}-S{sectors}-{digest[:12]}.zip"
        if output.exists():
            if sha(output) != digest:
                raise FileExistsError(output)
        else:
            with NamedTemporaryFile(dir=dest) as f:
                f.write(archive)
                f.flush()
                os.fsync(f.fileno())
                if sha(Path(f.name)) != digest:
                    raise ValueError("Invalid evidence package")
                os.link(f.name, output)
                sync_dir(dest)
        yield output
