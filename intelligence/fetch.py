"""Fetch only reviewed bytes into an empty local directory."""

from pathlib import Path
import hashlib, json, sys
import requests

PINS = {
    "champions-league": "abfaeddc2ee3d14f99ecc163c9ddb46cb4d67cef",
    "internationals": "a29e7cc0bbc8da452bf89f35a8f85b1df11f2015",
    "football.json": "d2e7f3a19cc33c927bc094a6206e6251475cfa20",
    "worldcup.json": "80111f3af1dc58cadda66ac90f139cd440ad1dd4",
    "euro.json": "7bbf6309bdda6896d6bb9ca218c1e15eaf418ce3",
    "south-america": "87c56de7a684f1de9e907e22ea09e990284a3e93",
}


def fetch(root):
    for path, (_, _, digest) in json.loads(
        Path(__file__).with_name("files.json").read_text()
    ).items():
        repo, file = path.split("/", 1)
        target = root / path
        if target.exists():
            if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                raise ValueError(path)
            continue
        res = requests.get(
            f"https://raw.githubusercontent.com/openfootball/{repo}/{PINS[repo]}/{file}",
            timeout=30,
        )
        res.raise_for_status()
        if hashlib.sha256(res.content).hexdigest() != digest:
            raise ValueError(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(res.content)


if __name__ == "__main__":
    fetch(Path(sys.argv[1]))
