"""Read-only canonical Staff profiles; Fundatec keeps only stable person links."""
import base64
import csv
from io import StringIO
from pathlib import Path
import re
from urllib.parse import quote

import requests

PROFILE_FIELDS = {"nombre":"name", "cedula":"identity", "carne":"reference", "genero":"gender",
                  "telefono":"phone", "e-mail":"email", "banco":"bank", "cuenta":"account",
                  "carrera":"degree", "role":"role", "iban":"iban"}


def identity_key(value):
    return re.sub(r"[^0-9A-Za-z]", "", str(value)).casefold()


def parse_staff(text):
    reader = csv.DictReader(StringIO(text.lstrip("\ufeff")))
    fields = reader.fieldnames or []
    if len(fields) != len(set(fields)) or not {"id", "nombre", "role"}.issubset(fields):
        raise ValueError("El directorio de Staff no tiene las columnas requeridas.")
    people = {}
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("El directorio de Staff contiene una fila incompleta.")
        code = row["id"]
        if (not code.strip() or not row["nombre"].strip() or not row["role"].strip() or code in people
                or any(c in code + row["nombre"] + row["role"] for c in "\r\n\x00")):
            raise ValueError("Staff contiene códigos duplicados o perfiles incompletos.")
        people[code] = {target:row.get(source, "") for source,target in PROFILE_FIELDS.items()} | {"staff_id":code}
    if not people:
        raise ValueError("El directorio de Staff está vacío.")
    for person in people.values():
        person["iban"] = person.get("iban", "") or (person["account"] if person["account"].replace(" ", "").upper().startswith("CR") else "")
    return people


def load_staff():
    from funda.config import setting, staff_token
    from funda.store import StoreError
    token = staff_token()
    if not token:
        local = setting("STAFF_LOCAL_PATH")
        if local and not setting("FUNDATEC_TOKEN"):
            try:
                return parse_staff(Path(local).read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                raise StoreError("No se pudo leer el directorio local de Staff.") from None
        raise StoreError("Configure ASSIST_TOKEN con permiso de lectura en DeltaLabo/staff.")
    repository = setting("STAFF_REPOSITORY", "DeltaLabo/staff")
    branch = setting("STAFF_BRANCH", "main")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise StoreError("Revise STAFF_REPOSITORY.")
    base = "https://api.github.com/repos/" + repository
    def get(path, params=None):
        try:
            r = requests.get(base + path, params=params, headers={"Authorization":"Bearer " + token,
                "Accept":"application/vnd.github+json"}, timeout=(5, 20))
            if r.status_code != 200:
                raise ValueError
            return r.json()
        except (requests.RequestException, ValueError):
            raise StoreError("No se pudo consultar Staff. Revise el permiso de lectura y actualice los datos.") from None
    try:
        sha = get("/git/ref/heads/" + quote(branch, safe="/"))["object"]["sha"]
        body = get("/contents/data/input/staff.csv", {"ref":sha})
        if body.get("encoding") != "base64":
            raise ValueError
        return parse_staff(base64.b64decode(body["content"]).decode("utf-8-sig"))
    except (KeyError, TypeError, ValueError, UnicodeError):
        raise StoreError("El directorio de Staff no tiene un formato válido.") from None


def attach_staff(data, directory=None, links=None):
    from funda.store import StoreError
    directory = load_staff() if directory is None else directory
    if links is None:
        from funda.references import reference
        links = reference("data/staff_links.json")
    people, used = {}, set()
    for entry in data["events"]:
        if entry["kind"] != "student":
            continue
        code = entry.get("staff_id") or links.get(entry["id"])
        if code not in directory or code in used:
            raise StoreError("Falta un vínculo único con Staff. Revise los códigos antes de continuar.")
        used.add(code)
        people[entry["id"]] = directory[code]
    return dict(data, _staff=people, _staff_directory=directory)


def stored_ledger(data):
    """Personal data from Staff is transient and must never be copied to the ledger."""
    from funda.record_reassignments import unproject_records
    return unproject_records({key:value for key,value in data.items() if not key.startswith("_staff")})
