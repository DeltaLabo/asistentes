"""Authenticated, hash-checked document batches delivered only to the browser."""
import base64
import json
from uuid import uuid4

from funda.eligibility import appointments, documents
from funda.files import document_name, profile_document_name, verify_bytes
from funda.store import local_file, StoreError


def load_documents(data, student, authorization, term, store):
    appointment = appointments(data, student).get(authorization)
    if not appointment:
        raise StoreError('El acuerdo no corresponde al estudiante seleccionado.')
    dossier = documents(data, student, authorization, term)
    selected = [(dossier[kind]['file'], label, kind) for kind, label in
                [('enrollment', 'Matrícula'), ('identity', 'Identificación')] if kind in dossier]
    selected.append((appointment['file'], 'Acuerdo', None))
    result = []
    for meta, label, kind in selected:
        raw = store.read_file(meta) if store else local_file(meta)
        try:
            verify_bytes(meta, raw)
        except ValueError as error:
            raise StoreError(str(error)) from None
        name = profile_document_name(data, student, kind, meta) if kind else document_name(meta)
        result.append(dict(name=name, mime=meta['mime'], data=raw, label=label))
    return result


def batch_html(files):
    # Only our own script executes. User filenames are JSON-encoded and '<' is
    # escaped so they cannot close the script element. File bytes are base64.
    payload = json.dumps([dict(name=f['name'], mime=f['mime'],
        content=base64.b64encode(f['data']).decode('ascii')) for f in files], ensure_ascii=True).replace('<', chr(92) + 'u003c')
    marker = 'documents_' + uuid4().hex
    return f'''<div id="{marker}"></div><script>
(() => {{
  const marker = document.getElementById("{marker}");
  const files = {payload};
  files.forEach((file, index) => setTimeout(() => {{
    if (!marker || !marker.isConnected) return;
    const bytes = Uint8Array.from(atob(file.content), c => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], {{type: file.mime}}));
    const link = document.createElement("a");
    link.href = url;
    link.download = file.name;
    link.style.display = "none";
    marker.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }}, index * 900));
}})();
</script>'''
