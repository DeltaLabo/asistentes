"""Read explicit audited ownership corrections without rewriting original events."""
import copy


def project_records(data):
    transfers = [e for e in data['events'] if e['kind'] == 'record_reassignment']
    if not transfers:
        return data
    originals = dict(data.get('_reassigned_originals', {}))
    patches = {}
    for transfer in transfers:
        for change in transfer['changes']:
            fields = change['fields']
            if set(fields) - {'student', 'authorization'}:
                raise ValueError('El traslado contiene campos no permitidos.')
            patches.setdefault(change['event'], {}).update(fields)
    events = []
    for event in data['events']:
        if event['id'] in patches:
            originals.setdefault(event['id'], copy.deepcopy(event))
            events.append(dict(event, **patches[event['id']]))
        else:
            events.append(event)
    return dict(data, events=events, _reassigned_originals=originals)


def unproject_records(data):
    originals = data.get('_reassigned_originals', {})
    return {**{k: v for k, v in data.items() if k != '_reassigned_originals'},
            'events': [originals.get(e['id'], e) for e in data['events']]}
