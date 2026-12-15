"""Pure maintenance planning for a previously reviewed component catalog.

No network, execution or installation. Compatibility is exact membership in
reviewed component API / platform / runtime tuples, not a version guess.
"""
import re

_ID=re.compile(r'[a-z][a-z0-9_-]{0,63}')
_VERSION=re.compile(r'(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})')
_SHA=re.compile(r'[a-f0-9]{64}')


def _match(p,v):
    return type(v) is str and p.fullmatch(v) is not None


def _version(v):
    if not _match(_VERSION,v):
        raise ValueError('invalid version')
    return tuple(map(int,v.split('.')))


def plan(component,*,api,platform,runtime,catalog,revoked,active=None,
         health='missing',mode='manual',repair=True,update=False,
         requested=False,cache=frozenset(),safe_mode=False):
    """One decision, no implicit retry or execution authority."""
    if (not _match(_ID,component) or not _match(_ID,api) or not _match(_ID,platform)
            or not _match(_ID,runtime) or mode not in ('manual','auto','offline')
            or health not in ('missing','healthy','broken','unknown')
            or any(type(x) is not bool for x in (repair,update,requested,safe_mode))
            or type(catalog) is not tuple or len(catalog)>256
            or any(type(s) is not frozenset or len(s)>256 or any(not _match(_SHA,x) for x in s)
                   for s in (revoked,cache))):
        raise ValueError('invalid maintenance policy')
    if active is not None and not _match(_SHA,active):
        raise ValueError('invalid active identity')
    if (active is None)!=(health=='missing'):
        raise ValueError('inconsistent observation')
    matches=[]
    seen=set()
    versions=set()
    for row in catalog:
        if (type(row) is not dict or set(row)!={'component','api','platform','runtime','version','digest'}
                or any(not _match(_ID,row[k]) for k in ('component','api','platform','runtime'))
                or not _match(_SHA,row['digest'])):
            raise ValueError('invalid catalog row')
        v=_version(row['version'])
        scope=tuple(row[k] for k in ('component','api','platform','runtime'))
        key=(*scope,v)
        if row['digest'] in seen or key in versions:
            raise ValueError('ambiguous catalog')
        seen.add(row['digest'])
        versions.add(key)
        if scope==(component,api,platform,runtime) and row['digest'] not in revoked:
            matches.append((v,row['digest']))
    matches.sort(reverse=True)
    known={digest:version for version,digest in matches}
    usable=active in known and health=='healthy'
    result={'component':component,'active_usable':usable,'target':None,
            'network_allowed':False,'execution_allowed':False}
    def out(status,target=None,network=False):
        return result|{'status':status,'target':target,'network_allowed':network}
    if safe_mode:
        return out('safe-mode')
    if health=='unknown':
        return out('reconcile-required')
    if not matches:
        return out('no-compatible-candidate')
    if usable and (not update or matches[0][0]<=known[active]):
        return out('healthy')
    if not usable and not repair and not requested:
        return out('repair-disabled')
    # Prefer rebuilding the same compatible version on damage, not upgrading
    # unless user enabled updates. Revoked/incompatible old versions excluded.
    target=active if health=='broken' and active in known and not update else matches[0][1]
    if mode=='manual' and not requested:
        return out('review-required',target)
    if target not in cache:
        if mode=='offline':
            return out('cache-missing',target)
        return out('acquire-required',target,True)
    return out('stage-required',target)
