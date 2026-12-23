"""Minimal hash-chained audit log used by auth in Phase 1 (expanded in Phase 6)."""
import hashlib
import json
from app.extensions import db
from app.models import AuditLog


def _canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)


def log_event(action, entity=None, entity_id=None, before=None, after=None,
              actor_id=None, ip=None, commit=False):
    prev = AuditLog.query.order_by(AuditLog.id.desc()).first()
    record = {"action": action, "entity": entity, "entity_id": entity_id,
              "before": before, "after": after, "actor_id": actor_id, "ip": ip}
    prev_hash = prev.hash if prev else ""
    digest = hashlib.sha256((prev_hash + _canonical(record)).encode()).hexdigest()
    row = AuditLog(action=action, entity=entity, entity_id=entity_id,
                   before_json=_canonical(before) if before is not None else None,
                   after_json=_canonical(after) if after is not None else None,
                   actor_id=actor_id, ip=ip, prev_hash=prev_hash or None, hash=digest)
    db.session.add(row)
    if commit:
        db.session.commit()
    return row


def verify_chain():
    """Return (ok, count, first-problem-list)."""
    rows = AuditLog.query.order_by(AuditLog.id).all()
    problems, previous = [], None
    for row in rows:
        before = json.loads(row.before_json) if row.before_json else None
        after = json.loads(row.after_json) if row.after_json else None
        record = {"action": row.action, "entity": row.entity, "entity_id": row.entity_id,
                  "before": before, "after": after,
                  "actor_id": row.actor_id, "ip": row.ip}
        expected_prev = previous.hash if previous else ""
        digest = hashlib.sha256((expected_prev + _canonical(record)).encode()).hexdigest()
        if row.prev_hash != (expected_prev or None) or row.hash != digest:
            problems.append(f"row {row.id}: hash mismatch (tampering detected)")
            break
        previous = row
    return (not problems), len(rows), problems
