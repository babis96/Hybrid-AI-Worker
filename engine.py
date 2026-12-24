"""Synthetic-only patch validation; no network or subprocess execution."""
from copy import deepcopy

def apply_patch(document, patch):
    if type(document) is not dict or type(document.get('scripts')) is not dict:
        raise ValueError('invalid document')
    if patch != [{'op':'add','path':'/scripts/test:list','value':'playwright test --list'}]:
        raise ValueError('patch not allowed')
    if 'test:list' in document['scripts']:
        raise ValueError('already applied')
    result = deepcopy(document)
    result['scripts']['test:list'] = patch[0]['value']
    return result
