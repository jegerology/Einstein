"""Compose schedule planning and durable claims; never dispatch or authorize work."""
from schedule_plan import next_check
from task_ledger import claim


def reserve_check(db, policy, *, now, claim_id, safe_mode=False):
    # One fixed job per kind in this reference; policy revisions need migration.
    initial = next_check(policy, now=now, safe_mode=safe_mode)
    if initial['status'] != 'review-required':
        return initial
    if db.in_transaction:
        raise ValueError('caller transaction active')
    job = policy['kind']
    last = db.execute('SELECT MAX(slot) FROM check_claims WHERE job=?', (job,)).fetchone()[0]
    plan = next_check(policy, now=now, last_claimed=last, safe_mode=safe_mode)
    if plan['status'] != 'review-required':
        return plan
    # The read above is advisory; claim rechecks under BEGIN IMMEDIATE.
    outcome = claim(db, job, plan['slot'], claim_id)
    return {**plan, 'status': outcome}
