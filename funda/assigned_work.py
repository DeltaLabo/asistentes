"""Append-only corrections of agreed work; completed work and money stay frozen."""

from funda.ledger import digest, entities, validate


EDITABLE_FIELDS = {'date', 'description', 'code', 'client', 'context',
                   'quantity', 'unit', 'hours_per_unit', 'hours', 'rate'}


def validate_revision(data, payload):
    current = entities(data, 'quote').get(payload.get('quote'))
    if not current or payload.get('expected_hash') != digest(current):
        raise ValueError('El trabajo asignado cambió. Actualice los datos y vuelva a abrir la edición.')
    if payload.get('student') != current['student']:
        raise ValueError('La edición debe corresponder al estudiante del trabajo asignado.')
    if entities(data, 'student').get(current['student'], {}).get('archived', False):
        raise ValueError('El asistente está retirado. Recupérelo antes de editar sus trabajos.')
    fields = payload.get('fields')
    if not isinstance(fields, dict) or not fields or set(fields) - EDITABLE_FIELDS:
        raise ValueError('Solo puede editar las condiciones del trabajo; el estudiante y la moneda se conservan.')
    if not payload['notes']:
        raise ValueError('Indique el motivo de la edición del trabajo asignado.')
    # Validate as a new agreement, excluding only this assignment and its prior
    # revisions from the duplicate check. All other records remain available.
    context = dict(data, events=[event for event in data['events']
        if event['id'] != current['id'] and not
        (event['kind'] == 'quote_revision' and event['quote'] == current['id'])])
    candidate = dict(current, **fields, actor=payload['actor'], notes=payload['notes'])
    # Do not preserve legacy import provenance as a way to bypass date validation.
    candidate.pop('source', None)
    candidate = validate(context, candidate)
    normalized = {key: value for key, value in candidate.items()
                  if key in EDITABLE_FIELDS or key == 'amount'}
    if all(current.get(key, '') == value for key, value in normalized.items()):
        raise ValueError('No hay cambios en el trabajo asignado para guardar.')
    return dict(kind='quote_revision', quote=current['id'], student=current['student'],
                expected_hash=payload['expected_hash'], fields=normalized,
                actor=payload['actor'], notes=payload['notes'])
