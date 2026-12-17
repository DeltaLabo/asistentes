"""GitHub single-file compare-and-swap persistence, with safe operation retries."""
import base64
import json
import re
import hashlib

import requests

from funda.ledger import append_batch, canonical
from funda.files import validate_metadata, verify_bytes



class StoreError(RuntimeError):
    pass


class Store:
    def __init__(self, token, repository='DeltaLabo/fundatec', branch='main', *, write_guard=None):
        if not re.fullmatch(r'[\w.-]+/[\w.-]+', repository) or not branch.strip():
            raise StoreError('Revise la configuración del repositorio y la rama.')
        self.url = f'https://api.github.com/repos/{repository}/contents/data/ledger.json'
        self.base = f'https://api.github.com/repos/{repository}/contents/'
        self.branch = branch
        self.write_guard = write_guard
        self.session = requests.Session()
        self.session.headers.update(Authorization='Bearer ' + token, Accept='application/vnd.github+json')

    def request(self, method, path=None, **kwargs):
        try:
            return self.session.request(method, self.base + path if path else self.url, timeout=(10, 40), **kwargs)
        except requests.RequestException:
            raise StoreError('No se pudo confirmar la operación. Reintente el mismo registro para recuperarlo sin duplicados.') from None

    def read(self):
        r = self.request('GET', params={'ref': self.branch})
        if not r.ok:
            raise StoreError(f'No se pudo leer el registro (HTTP {r.status_code}). Revise token, repositorio y rama.')
        try:
            body = r.json()
            if body.get('encoding') == 'none':
                # Cumulative report snapshots can grow the ledger past inline-Contents limits.
                raw = self.request('GET', params={'ref': self.branch}, headers={'Accept': 'application/vnd.github.raw+json'})
                if not raw.ok:
                    raise StoreError(f'No se pudo leer el registro completo (HTTP {raw.status_code}).')
                blob_sha = hashlib.sha1(b'blob ' + str(len(raw.content)).encode() + b'\0' + raw.content).hexdigest()
                if blob_sha != body['sha']:
                    raise StoreError('El registro cambió durante la lectura. Actualice o reintente el mismo registro.')
                data = json.loads(raw.content)
            else:
                data = json.loads(base64.b64decode(body['content']))
            if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('events'), list):
                raise ValueError('Unsupported ledger')
            from funda.record_reassignments import project_records
            return project_records(data), body['sha']
        except (ValueError, KeyError, TypeError):
            raise StoreError('El registro remoto no tiene un formato válido.') from None

    def read_file(self, meta):
        validate_metadata(meta)
        r = self.request('GET', path=meta['path'], params={'ref': self.branch},
                         headers={'Accept': 'application/vnd.github.raw+json'})
        if not r.ok:
            raise StoreError(f'No se pudo leer el documento privado (HTTP {r.status_code}).')
        try:
            return verify_bytes(meta, r.content)
        except ValueError as error:
            raise StoreError(str(error)) from None

    def upload_file(self, meta, raw):
        verify_bytes(meta, raw)
        # Files are content-addressed and immutable. An uncertain prior upload can be recovered.
        existing = self.request('GET', path=meta['path'], params={'ref': self.branch})
        if existing.ok:
            expected = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
            if existing.json().get('sha') != expected:
                raise StoreError('El archivo remoto no coincide. No se guardó el expediente.')
            return
        if existing.status_code != 404:
            raise StoreError(f'No se pudo comprobar el archivo (HTTP {existing.status_code}).')
        r = self.request('PUT', path=meta['path'], json={'branch': self.branch,
            'message': 'Store private student document', 'content': base64.b64encode(raw).decode()})
        if not r.ok:
            raise StoreError('No se pudo confirmar la carga. Reintente la misma operación.')

    def save(self, payloads, operation, attachments=None):
        from funda.config import require_write_access
        guard = self.write_guard or require_write_access
        guard(payloads)
        attachments = attachments or {}
        # Store bytes before publishing the metadata that produces the green completeness check.
        uploaded_paths = set()
        for p in payloads:
            if p['kind'] in ('document', 'authorization'):
                meta = p.get('file', {})
                validate_metadata(meta)
                if meta['path'] not in attachments:
                    raise ValueError('Adjunte el archivo al registro.')
                if meta['path'] not in uploaded_paths:
                    self.upload_file(meta, attachments[meta['path']])
                    uploaded_paths.add(meta['path'])
        for _ in range(3):
            guard(payloads)
            data, sha = self.read()
            from funda.staff import attach_staff, stored_ledger
            # Recover an already committed operation before checking current profiles.
            if any(e.get('operation') == operation for e in data['events']):
                append_batch(data, payloads, operation)
                return
            from funda.references import read_reference
            context = attach_staff(data, links=read_reference("data/staff_links.json", self))
            updated = append_batch(context, payloads, operation)
            if updated is data:
                return
            r = self.request('PUT', json={'branch': self.branch, 'sha': sha,
                'message': 'Record student account operation',
                'content': base64.b64encode((canonical(stored_ledger(updated)) + '\n').encode()).decode()})
            if r.ok:
                return
            if r.status_code not in (409, 422):
                raise StoreError(f'No se pudo confirmar el guardado (HTTP {r.status_code}). Reintente el mismo registro.')
        raise StoreError('Otros registros cambiaron el saldo. Reintente el mismo registro.')


def local_read():
    from funda.references import local_json
    data = local_json('data/ledger.json')
    if data.get('version') != 1 or not isinstance(data.get('events'), list):
        raise StoreError('El registro local no tiene un formato válido.')
    from funda.record_reassignments import project_records
    return project_records(data)


def local_file(meta):
    validate_metadata(meta)
    from funda.references import local_root
    try:
        return verify_bytes(meta, (local_root() / meta['path']).read_bytes())
    except (ValueError, OSError) as error:
        raise StoreError('No se pudo leer el documento privado local.') from error
