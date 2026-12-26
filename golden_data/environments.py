"""Explicit database targets; never silently fall back to the application DB."""
import os
from pathlib import Path
from golden_data import initialize

def targets():
    lab = os.environ.get("GOLDEN_DATA_LAB_DB", "").strip()
    production = os.environ.get("GOLDEN_DATA_PRODUCTION_DB", "").strip()
    if not lab or not production:
        raise ValueError("Configure both Golden Data database targets")
    def identity(value):
        if value.startswith(("postgres://","postgresql://")):
            from urllib.parse import urlsplit
            u = urlsplit(value)
            return ("postgres",u.hostname,u.port or 5432,u.path)
        if value == ":memory:" or value.startswith("file:"):
            raise ValueError("Use explicit persistent database paths")
        return ("sqlite",str(Path(value).resolve()))
    if identity(lab)==identity(production):
        raise ValueError("Lab and production must use different databases")
    return {"lab":lab,"production":production}

def initialize_environments():
    for target in targets().values():
        if not target.startswith(("postgres://","postgresql://")):
            Path(target).resolve().parent.mkdir(parents=True,exist_ok=True)
        initialize(target)

if __name__=="__main__":
    initialize_environments()
    print("Golden Data environments initialized")
