"""Appointment and per-renewal enrollment evidence; independent of account balances."""
from datetime import date
from decimal import Decimal
import re


def events(data, kind):
    return {e['id']: e for e in data['events'] if e['kind'] == kind}


def terms(data):
    # Period corrections append a new version, keeping document links stable by term code.
    return {e['code']: e for e in data['events'] if e['kind'] == 'term'}


def appointments(data, student):
    revoked = {e['authorization'] for e in data['events'] if e['kind'] == 'revoke_authorization'}
    return {key: e for key, e in events(data, 'authorization').items()
            if e['student'] == student and key not in revoked}


def documents(data, student, authorization, term):
    """Reuse the person's latest uploads throughout the same semester."""
    return {e['doc_type']: e for e in data['events'] if e['kind'] == 'document'
            and e['student'] == student and e.get('term') == term}


def pending_dossier(data, student):
    """Snapshot uploads since the previous approval, preserving renewal isolation."""
    pending = {}
    for event in data['events']:
        if event.get('student') != student:
            continue
        if event['kind'] == 'authorization':
            pending.clear()
        elif event['kind'] == 'document' and not event.get('authorization'):
            pending[(event['term'], event['doc_type'])] = event['id']
    return list(pending.values())


def completeness(data, student, authorization, term):
    docs = documents(data, student, authorization, term)
    missing = [label for key, label in [('enrollment', 'Informe de matrícula'), ('identity', 'Identificación')]
               if key not in docs]
    return not missing, missing


def eligibility(data, student, day, currency='CRC', rate=None, require_documents=True, term=None):
    if not day:
        return None, 'Falta la fecha para comprobar la vigencia.'
    date.fromisoformat(day)
    from funda.ledger import entities
    if entities(data, 'student').get(student, {}).get('archived', False):
        return None, 'El asistente está retirado. Recupérelo antes de registrar trabajo o pagos.'
    from funda.staff import identity_key
    current_identity = entities(data, 'student').get(student, {}).get('identity', '')
    original_identity = events(data, 'student').get(student, {}).get('identity', '')
    authorized = [(key, a) for key, a in appointments(data, student).items()
                  if a['start'] <= day <= a['end'] and a['currency'] == currency
                  and identity_key(a.get('authorized_identity', original_identity)) == identity_key(current_identity)]
    if not authorized:
        return None, 'No hay nombramiento aprobado vigente para esta fecha y moneda.'
    matching = [(key, a) for key, a in authorized if rate is None or Decimal(a['rate']) == Decimal(rate)]
    if not matching:
        return None, 'La tarifa no coincide con la tarifa aprobada en el nombramiento.'
    if not require_documents:
        return matching[-1][0], ''
    active_terms = [term] if term in terms(data) else []
    if not active_terms:
        return None, 'Seleccione el año y semestre del informe de matrícula.'
    if int(term[:4]) != int(day[:4]):
        return None, 'El año del informe de matrícula no coincide con el año del pago.'
    for key, a in matching:
        for term in active_terms:
            complete, missing = completeness(data, student, key, term)
            if complete:
                return key, ''
    return None, 'Faltan informe de matrícula y/o identificación para este nombramiento y período.'


def validate_admin(data, p):
    """Return normalized administrative event, or None for a financial event."""
    kind = p['kind']
    if kind == 'term':
        if not re.fullmatch(r'\d{4}-[12]', str(p.get('code', ''))):
            raise ValueError('Use un período como 2026-1 o 2026-2.')
        if bool(p.get('start')) != bool(p.get('end')):
            raise ValueError('Indique ambas fechas del período o deje ambas pendientes.')
        if p.get('start'):
            date.fromisoformat(p['start']); date.fromisoformat(p['end'])
            if p['start'] > p['end']:
                raise ValueError('El inicio del período no puede superar su final.')
            for code, t in terms(data).items():
                if code != p['code'] and t.get('start') and not (p['end'] < t['start'] or p['start'] > t['end']):
                    raise ValueError('Los períodos de matrícula no pueden superponerse.')
        return p
    if kind == 'proposal':
        from funda.proposals import validate_proposal
        return validate_proposal(data, p)
    if kind not in ('authorization', 'document', 'revoke_authorization'):
        return None
    if p.get('student') not in events(data, 'student'):
        raise ValueError('Seleccione un estudiante registrado.')
    if kind == 'authorization':
        for field in ('memo', 'start', 'end', 'rate', 'currency'):
            if not p.get(field):
                raise ValueError('Complete memorando, vigencia, tarifa y moneda del nombramiento aprobado.')
        date.fromisoformat(p['start']); date.fromisoformat(p['end'])
        if p['start'] > p['end']:
            raise ValueError('La fecha inicial supera la fecha final.')
        from funda.ledger import money
        p['rate'] = money(p['rate'])
        if p['currency'] not in ('CRC', 'USD'):
            raise ValueError('Seleccione CRC o USD.')
        if not p.get('approved'):
            raise ValueError('Una propuesta no es un nombramiento aprobado.')
        from funda.files import validate_metadata
        validate_metadata(p.get('file', {}))
        from funda.ledger import entities
        person = entities(data, 'student')[p['student']]
        if not person.get('identity'):
            raise ValueError('Complete la cédula del estudiante según el acuerdo.')
        p['authorized_identity'] = person['identity']
        p['dossier_documents'] = pending_dossier(data, p['student'])
        return p
    authorization = events(data, 'authorization').get(p.get('authorization'))
    pending = kind == 'document' and not p.get('authorization')
    if not pending and (not authorization or authorization['student'] != p['student']):
        raise ValueError('El nombramiento no corresponde al estudiante.')
    if kind == 'revoke_authorization':
        if not p['notes']:
            raise ValueError('Indique el motivo de la suspensión del nombramiento.')
        return p
    if p.get('doc_type') not in ('enrollment', 'identity'):
        raise ValueError('Seleccione informe de matrícula o identificación.')
    if pending:
        p['authorization'] = None
        if not p.get('term'):
            raise ValueError('Seleccione el año y semestre del informe de matrícula.')
    if p.get('term') and p['term'] not in terms(data):
        raise ValueError('El período no está registrado.')
    from funda.files import validate_metadata
    validate_metadata(p.get('file', {}))
    return p
