"""Standalone host-owned maintenance intent review (draft v1).

This file uses only the Python standard library; no Einstein service or shared
database. Transport/authentication, grants, catalog admission, deduplication
and transactions belong to the application. A preview NEVER authorizes execution.
"""
import json
import re

_APPS=frozenset(('einstein','wj','enzymech','einstein-for-zotero'))
_OPS=frozenset(('inspect','ensure','repair','update','rollback'))
_ID=re.compile(r'[a-z][a-z0-9_-]{0,63}')
_TOKEN=re.compile(r'[a-f0-9]{32}')
_SHA=re.compile(r'[a-f0-9]{64}')
_MAX=4096
_FIELDS={'schema','app','instance','component','operation','request_id',
         'expected_revision','catalog_sha256'}


def _match(pattern,value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _revision(value):
    return type(value) is int and 0<=value<2**63-1


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key]=value
    return result


def _constant(value):
    raise ValueError('nonfinite constant')


def parse(raw):
    if type(raw) is not bytes or not 0<len(raw)<=_MAX:
        raise ValueError('invalid request size')
    try:
        row=json.loads(raw.decode('utf-8'),object_pairs_hook=_unique,parse_constant=_constant)
    except (ValueError,RecursionError):
        raise ValueError('invalid request JSON') from None
    if (type(row) is not dict or set(row)!=_FIELDS or type(row['schema']) is not int
            or row['schema']!=1 or not _match(_ID,row['app']) or row['app'] not in _APPS
            or not _match(_TOKEN,row['instance']) or not _match(_ID,row['component'])
            or not _match(_ID,row['operation']) or row['operation'] not in _OPS
            or not _match(_TOKEN,row['request_id']) or not _revision(row['expected_revision'])
            or not _match(_SHA,row['catalog_sha256'])):
        raise ValueError('invalid maintenance intent')
    return row


def review(raw,*,owner,source='local',verified_grant=None):
    """Pure advisory result. Owner and source are trusted host inputs.

    A verified grant is an externally authenticated scope tuple, NEVER a
    value copied from the request. No grants are minted or checked by transport
    here. The owner must recheck revision, replay ledger and locks at dispatch.
    """
    def result(status):
        return {'status':status,'execution_allowed':False,'network_allowed':False,
                'owner_mutation':False}
    fields={'app','instance','component','revision','catalog_sha256','state',
            'mode','coordinator_enabled','safe_mode'}
    if (type(owner) is not dict or set(owner)!=fields
            or not _match(_ID,owner['app']) or owner['app'] not in _APPS
            or not _match(_TOKEN,owner['instance']) or not _match(_ID,owner['component'])
            or not _revision(owner['revision']) or not _match(_SHA,owner['catalog_sha256'])
            or owner['state'] not in ('idle','busy','unknown')
            or owner['mode'] not in ('auto','manual','offline')
            or any(type(owner[k]) is not bool for k in ('coordinator_enabled','safe_mode'))
            or source not in ('local','coordinator')):
        raise ValueError('invalid trusted owner context')
    try:
        row=parse(raw)
    except ValueError:
        return result('invalid')
    scope=tuple(row[k] for k in ('app','instance','component','operation','catalog_sha256'))
    if any(row[k]!=owner[k] for k in ('app','instance','component')):
        return result('wrong-owner')
    if source=='coordinator':
        if not owner['coordinator_enabled']:
            return result('coordination-disabled')
        if type(verified_grant) is not tuple or verified_grant!=scope:
            return result('authorization-required')
    if row['catalog_sha256']!=owner['catalog_sha256']:
        return result('catalog-mismatch')
    if row['expected_revision']!=owner['revision']:
        return result('stale')
    if owner['safe_mode'] and row['operation']!='inspect':
        return result('safe-mode')
    # Inspect is read-only. No mutation when any earlier outcome is unresolved,
    # including when a coordinator disappeared and local control is resumed.
    if row['operation']!='inspect' and owner['state']!='idle':
        return result('reconcile-required' if owner['state']=='unknown' else 'busy')
    return result('owner-plan-required')|{'request_id':row['request_id'],
                                         'mode':owner['mode']}
