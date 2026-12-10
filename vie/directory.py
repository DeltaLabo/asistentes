"""Read the authoritative Staff directory without writing or retaining a copy."""
import csv
from io import StringIO
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def parse_directory(text, include_personal=False):
    from vie.data import SCHEMAS
    reader = csv.DictReader(StringIO(text.lstrip("\ufeff")))
    fields = reader.fieldnames or []
    if len(fields) != len(set(fields)) or not {"id", "nombre", "role"}.issubset(fields):
        raise ValueError("Staff directory is missing required columns or has duplicate columns.")
    selected = [field for field in SCHEMAS["staff"] if field != "tipo"] if include_personal else ["id", "nombre", "role"]
    rows, seen = [], set()
    for original in reader:
        if None in original or any(value is None for value in original.values()):
            raise ValueError("Staff directory contains a malformed row.")
        row = {field: original.get(field, "") for field in selected}
        if any(not row[field].strip() or any(c in row[field] for c in "\r\n\x00") for field in ("id", "nombre", "role")) or row["id"] in seen:
            raise ValueError("Staff directory contains missing or duplicate identities.")
        seen.add(row["id"])
        rows.append(row)
    if not rows:
        raise ValueError("Staff directory is empty.")
    return selected, rows


def load_directory(token, repository="DeltaLabo/staff", branch="main", *, local_path="", include_personal=False):
    if token:
        from vie.github_store import VIEStore
        source = VIEStore(token, repository, branch)
        sha = source.head()
        text = source.read("data/input/staff.csv", sha)
    elif local_path:
        text = Path(local_path).read_text(encoding="utf-8-sig")
    else:
        raise ValueError("Configure ASSIST_TOKEN with read access to Staff. For an offline preview only, set STAFF_LOCAL_PATH to the external Staff CSV.")
    return parse_directory(text, include_personal=include_personal)
