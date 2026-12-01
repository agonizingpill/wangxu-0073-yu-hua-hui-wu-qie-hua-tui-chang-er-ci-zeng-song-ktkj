"""Supervisor orders that move misrecorded trial samples into the correct group."""
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from core.errors import DomainError
from domain import curves, flower_inventory as flowers

CORRECTION_LOCK = 884302


class CorrectionInput(BaseModel):
    code: flowers.Code
    refs: list[flowers.Code] = Field(min_length=1, max_length=200)
    to_variety: flowers.Variety
    to_keeping: flowers.Keeping


def _payload(conn, row):
    samples = conn.execute(
        "SELECT ref,from_variety,from_keeping FROM correction_samples WHERE correction=%s ORDER BY ref",
        (row["code"],),
    ).fetchall()
    return {"correction": row, "samples": samples, "published": row["published"]}


def load(conn, code):
    row = conn.execute("SELECT * FROM sample_corrections WHERE code=%s", (code,)).fetchone()
    if row is None:
        raise DomainError(404, "Sample correction order missing")
    return _payload(conn, row)


def _summary(curve):
    return {
        "variety": curve["variety"], "keeping": curve["keeping"], "version": curve["version"],
        "shape": curve["shape"], "scale_hours": curve["scale_hours"],
        "censored_count": curve["censored_count"], "trial_count": curve["trial_count"],
        "training_digest": curve["training_digest"],
    }


def apply(conn, data, actor):
    # Serialize corrections so a later one always fits the groups left by earlier ones.
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (CORRECTION_LOCK,))
    existing = conn.execute("SELECT * FROM sample_corrections WHERE code=%s", (data.code,)).fetchone()
    if existing is not None:
        recorded = [s["ref"] for s in conn.execute(
            "SELECT ref FROM correction_samples WHERE correction=%s ORDER BY ref", (data.code,),
        ).fetchall()]
        same = (existing["to_variety"], existing["to_keeping"]) == (data.to_variety, data.to_keeping)
        if not same or recorded != sorted(set(data.refs)):
            raise DomainError(409, "Correction code was already used for a different sample set")
        return _payload(conn, existing), False

    refs = sorted(set(data.refs))
    trials = conn.execute(
        "SELECT ref,variety,keeping FROM appearance_trials WHERE ref=ANY(%s) ORDER BY ref",
        (refs,),
    ).fetchall()
    if len(trials) != len(refs):
        raise DomainError(404, "Every corrected sample must exist in the appearance trials")
    affected = sorted({(t["variety"], t["keeping"]) for t in trials} | {(data.to_variety, data.to_keeping)})
    for trial in trials:
        conn.execute(
            "UPDATE appearance_trials SET variety=%s, keeping=%s WHERE ref=%s",
            (data.to_variety, data.to_keeping, trial["ref"]),
        )
    row = conn.execute(
        "INSERT INTO sample_corrections(code,to_variety,to_keeping,moved,published,created_by) "
        "VALUES (%s,%s,%s,%s,'[]',%s) RETURNING *",
        (data.code, data.to_variety, data.to_keeping, len(refs), actor),
    ).fetchone()
    published = [curves.publish(conn, variety, keeping, correction=data.code) for variety, keeping in affected]
    summaries = [_summary(curve) for curve in published]
    conn.execute(
        "UPDATE sample_corrections SET published=%s WHERE code=%s",
        (Jsonb(summaries), data.code),
    )
    row["published"] = summaries
    for trial in trials:
        conn.execute(
            "INSERT INTO correction_samples(correction,ref,from_variety,from_keeping) VALUES (%s,%s,%s,%s)",
            (data.code, trial["ref"], trial["variety"], trial["keeping"]),
        )
    return _payload(conn, row), True
