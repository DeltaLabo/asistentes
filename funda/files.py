"""Private immutable document files; metadata alone never marks an upload complete."""
import hashlib
from io import BytesIO
from pathlib import Path
import re
import unicodedata

MAX_BYTES = 5 * 1024 * 1024
PATH_PATTERN = r'data/documents/([a-f0-9]{64})\.(pdf|png|jpg)'


def profile_document_name(data, student, kind, meta):
    """Stable initials/collision number from original profiles, including retirees."""
    from funda.ledger import entities
    suffix = {'enrollment': 'matricula', 'identity': 'cedula'}[kind]
    person = entities(data, 'student').get(student, {})
    if person.get('staff_id'):
        code = re.sub(r'[^A-Za-z0-9_-]', '', person['staff_id'])
        if not code:
            raise ValueError('El código Staff no es válido para el nombre del documento.')
        validate_metadata(meta)
        return f'{code}_{suffix}{Path(meta["path"]).suffix}'
    counts = {}
    for event in data['events']:
        if event['kind'] != 'student' or not event.get('name'):
            continue
        name = unicodedata.normalize('NFKD', event['name']).encode('ascii', 'ignore').decode()
        initials = ''.join(word[0] for word in re.findall(r'[A-Za-z]+', name)).upper() or 'EST'
        index = counts.get(initials, 0)
        counts[initials] = index + 1
        if event['id'] == student:
            validate_metadata(meta)
            return f'{initials}{index}_{suffix}{Path(meta["path"]).suffix}'
    raise ValueError('El perfil del documento no existe.')


def document_name(meta):
    from funda.references import reference
    names = reference('assets/document-names.json')
    return names.get(meta['sha256'], meta['name'])


def document_reference(meta, default):
    name = document_name(meta)
    if re.fullmatch(r'EIE-\d+-\d{4}\.pdf', name, flags=re.IGNORECASE):
        return Path(name).stem
    return default


def validate_metadata(meta):
    match = re.fullmatch(PATH_PATTERN, meta.get('path', ''))
    if not match or match[1] != meta.get('sha256') or not 0 < meta.get('size', 0) <= MAX_BYTES:
        raise ValueError('La referencia del archivo no es válida.')


def prepare_file(name, raw):
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError('El archivo debe contener datos y pesar como máximo 5 MB.')
    ext = Path(name).suffix.lower().replace('.jpeg', '.jpg')
    if ext == '.pdf':
        from pypdf import PdfReader
        try:
            reader = PdfReader(BytesIO(raw))
            if not raw.startswith(b'%PDF-') or reader.is_encrypted or not reader.pages:
                raise ValueError('Invalid PDF')
        except Exception:
            raise ValueError('Use un PDF válido y sin contraseña.') from None
        mime = 'application/pdf'
    elif ext in ('.png', '.jpg'):
        from PIL import Image
        try:
            with Image.open(BytesIO(raw)) as img:
                actual = img.format
                img.verify()
            if actual != ('PNG' if ext == '.png' else 'JPEG'):
                raise ValueError('Wrong format')
        except Exception:
            raise ValueError('La imagen no es válida o no corresponde a su extensión.') from None
        mime = 'image/png' if ext == '.png' else 'image/jpeg'
    else:
        raise ValueError('Use PDF, PNG o JPG.')
    fingerprint = hashlib.sha256(raw).hexdigest()
    meta = dict(path=f'data/documents/{fingerprint}{ext}', sha256=fingerprint,
                size=len(raw), name=Path(name.replace('\\', '/')).name, mime=mime)
    return meta


def verify_bytes(meta, raw):
    validate_metadata(meta)
    if len(raw) != meta['size'] or hashlib.sha256(raw).hexdigest() != meta['sha256']:
        raise ValueError('El contenido del archivo no coincide con su referencia.')
    return raw
