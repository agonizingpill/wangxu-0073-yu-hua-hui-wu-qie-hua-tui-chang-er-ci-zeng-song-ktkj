"""Versioned appearance curves, fitted and published atomically per variety/keeping group."""
from core.errors import DomainError
from domain import weibull_appearance


def lock_group(conn, variety, keeping):
    conn.execute(
        "INSERT INTO curve_groups(variety,keeping) VALUES (%s,%s) ON CONFLICT DO NOTHING",
        (variety, keeping),
    )
    return conn.execute(
        "SELECT * FROM curve_groups WHERE variety=%s AND keeping=%s FOR UPDATE",
        (variety, keeping),
    ).fetchone()


def publish(conn, variety, keeping, correction=None):
    group = lock_group(conn, variety, keeping)
    rows = conn.execute(
        "SELECT ref,duration_hours,lost_display FROM appearance_trials "
        "WHERE variety=%s AND keeping=%s ORDER BY ref",
        (variety, keeping),
    ).fetchall()
    try:
        shape, scale, censored, digest = weibull_appearance.fit(rows)
    except DomainError as exc:
        raise DomainError(exc.status, f"Group {variety}/{keeping} cannot be published: {exc.detail}") from None
    version = group["current_version"]+1
    curve = conn.execute(
        "INSERT INTO appearance_curves(variety,keeping,version,shape,scale_hours,censored_count,"
        "trial_count,training_digest,correction) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (variety, keeping, version, shape, scale, censored, len(rows), digest, correction),
    ).fetchone()
    conn.execute(
        "UPDATE curve_groups SET current_version=%s WHERE variety=%s AND keeping=%s",
        (version, variety, keeping),
    )
    return curve


def current_or_bootstrap(conn, variety, keeping):
    group = lock_group(conn, variety, keeping)
    if group["current_version"] == 0:
        return publish(conn, variety, keeping)
    return conn.execute(
        "SELECT * FROM appearance_curves WHERE variety=%s AND keeping=%s AND version=%s",
        (variety, keeping, group["current_version"]),
    ).fetchone()


def pinned(conn, variety, keeping, version):
    row = conn.execute(
        "SELECT * FROM appearance_curves WHERE variety=%s AND keeping=%s AND version=%s",
        (variety, keeping, version),
    ).fetchone()
    if row is None:
        raise DomainError(409, "The appearance curve version pinned at order time is unavailable")
    return row
