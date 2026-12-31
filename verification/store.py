"""SQLite persistence and the review state transition."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN
        ('queued','processing','pending_review','approved','rejected','failed')),
    created_at TEXT NOT NULL,
    document_type TEXT,
    result TEXT,
    preview BLOB,
    error TEXT,
    finalized_at TEXT,
    CHECK ((status = 'approved') = (finalized_at IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS audit (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id),
    time TEXT NOT NULL,
    stage TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_job_sequence ON audit(job_id, sequence);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'audit entries are append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'audit entries are append-only'); END;
"""


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class StateConflict(Exception):
    pass


class Store:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def initialize(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)
            for row in db.execute("SELECT id FROM jobs WHERE status IN ('queued','processing')"):
                self._fail(db, row["id"], "pipeline", "Interrupted by a restart. Upload again.")
        self.path.chmod(0o600)

    @staticmethod
    def _event(db, job_id, stage, action, detail):
        db.execute(
            "INSERT INTO audit(job_id,time,stage,action,detail) VALUES (?,?,?,?,?)",
            (job_id, timestamp(), stage, action, json.dumps(detail)),
        )

    def create(self, byte_count):
        job_id = uuid4().hex
        with self.connect() as db:
            db.execute("INSERT INTO jobs(id,status,created_at) VALUES (?,'queued',?)",
                       (job_id, timestamp()))
            self._event(db, job_id, "intake", "queued", {"bytes": byte_count})
        return job_id

    def start(self, job_id):
        with self.connect() as db:
            db.execute("UPDATE jobs SET status='processing' WHERE id=? AND status='queued'",
                       (job_id,))

    def event(self, job_id, stage, action, detail):
        with self.connect() as db:
            self._event(db, job_id, stage, action, detail)

    def pending(self, job_id, document_type, result, preview):
        with self.connect() as db:
            db.execute(
                """UPDATE jobs SET status='pending_review', document_type=?, result=?, preview=?
                WHERE id=? AND status='processing'""",
                (document_type, json.dumps(result), preview, job_id),
            )
            self._event(db, job_id, "review", "pending", {"decision": "review required"})

    def _fail(self, db, job_id, stage, error):
        changed = db.execute(
            """UPDATE jobs SET status='failed', error=?
            WHERE id=? AND status IN ('queued','processing')""",
            (error, job_id),
        ).rowcount
        if changed:
            self._event(db, job_id, stage, "failed", {"decision": error})

    def fail(self, job_id, stage, error):
        with self.connect() as db:
            self._fail(db, job_id, stage, error)

    def job(self, job_id):
        with self.connect() as db:
            row = db.execute(
                """SELECT id,status,created_at,document_type,result,error,finalized_at,
                preview IS NOT NULL AS has_preview FROM jobs WHERE id=?""",
                (job_id,),
            ).fetchone()
        if row is None:
            return None
        job = dict(row)
        job["result"] = json.loads(job["result"]) if job["result"] else None
        return job

    def preview(self, job_id):
        with self.connect() as db:
            row = db.execute("SELECT preview FROM jobs WHERE id=?", (job_id,)).fetchone()
            return row["preview"] if row else None

    def events(self, job_id, after=0):
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM audit WHERE job_id=? AND sequence>? ORDER BY sequence",
                (job_id, after),
            ).fetchall()
        return [{**row, "detail": json.loads(row["detail"])} for row in rows]

    def decide(self, job_id, decision):
        status = {"approve": "approved", "reject": "rejected"}[decision]
        with self.connect() as db:
            changed = db.execute(
                """UPDATE jobs SET status=?, finalized_at=?, preview=NULL
                WHERE id=? AND status='pending_review'""",
                (status, timestamp() if status == "approved" else None, job_id),
            ).rowcount
            if not changed:
                raise StateConflict("This submission is no longer awaiting review.")
            self._event(db, job_id, "review", status, {"decision": decision})
        return self.job(job_id)
