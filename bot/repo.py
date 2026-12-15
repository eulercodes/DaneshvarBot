"""All database access. Every query on private data is scoped by user id in SQL."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date

from psycopg_pool import AsyncConnectionPool

from . import colmap, scoring
from . import schema as S
from . import validation as V
from .models import Professor
from .text import norm_country, norm_org, norm_person

PROFESSOR_FIELDS = (
    "title",
    "faculty",
    "department",
    "eng_field",
    "research_area",
    "keywords",
    "profile_url",
    "lab_url",
    "scholar_url",
    "email",
    "email_source_url",
)


@dataclass
class UserRec:
    id: int
    chat_id: int
    username: str | None
    role: str
    banned: bool
    timezone: str
    digest_enabled: bool
    digest_hour: int
    digest_minute: int
    weights: dict | None
    consented: bool

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_staff(self) -> bool:
        return self.role in {"moderator", "admin"}

    @property
    def scoring_weights(self) -> scoring.Weights:
        return scoring.Weights.from_json(self.weights)


@dataclass
class Reviewed:
    """Outcome of a moderation action, used to notify the submitter."""

    kind: str
    id: int
    label: str
    submitter_id: int | None
    submitter_chat: int | None
    note: str = ""


@dataclass
class QueueItem:
    kind: str  # p professor, u university, c change request
    id: int
    data: dict = field(default_factory=dict)


def _like(token: str) -> str:
    return "%" + token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _user(row: dict) -> UserRec:
    return UserRec(
        id=row["id"],
        chat_id=row["chat_id"],
        username=row["username"],
        role=row["role"],
        banned=row["banned"],
        timezone=row["timezone"],
        digest_enabled=row["digest_enabled"],
        digest_hour=row["digest_hour"],
        digest_minute=row["digest_minute"],
        weights=row["weights"],
        consented=row["consented_at"] is not None,
    )


VISIBLE = """(p.status = 'approved' OR p.created_by = %(uid)s OR EXISTS (
    SELECT 1 FROM trackings tv WHERE tv.professor_id = p.id AND tv.user_id = %(uid)s))
    AND p.status <> 'rejected'"""


PROGRAM_VISIBLE = """(g.status = 'approved' OR g.created_by = %(uid)s OR EXISTS (
    SELECT 1 FROM trackings tg WHERE tg.program_id = g.id AND tg.user_id = %(uid)s))
    AND g.status <> 'rejected'"""


class Repo:
    def __init__(self, pool: AsyncConnectionPool, admin_ids: frozenset[int] = frozenset()):
        self.pool = pool
        self.admin_ids = admin_ids

    async def _one(self, sql: str, params=None) -> dict | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute(sql, params)
            return await cur.fetchone()

    async def _all(self, sql: str, params=None) -> list[dict]:
        async with self.pool.connection() as conn:
            cur = await conn.execute(sql, params)
            return await cur.fetchall()

    async def _exec(self, sql: str, params=None) -> int:
        async with self.pool.connection() as conn:
            cur = await conn.execute(sql, params)
            return cur.rowcount

    # ------------------------------------------------------------------ users
    async def upsert_user(
        self, user_id: int, chat_id: int, username: str | None, tz: str, hour: int, minute: int
    ) -> UserRec:
        role = "admin" if user_id in self.admin_ids else "user"
        row = await self._one(
            """
            INSERT INTO users (id, chat_id, username, role, timezone, digest_hour, digest_minute)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                chat_id = EXCLUDED.chat_id, username = EXCLUDED.username, last_seen_at = now(),
                role = CASE WHEN %s THEN 'admin' ELSE users.role END
            RETURNING *
            """,
            (user_id, chat_id, username, role, tz, hour, minute, user_id in self.admin_ids),
        )
        return _user(row)

    async def get_user(self, user_id: int) -> UserRec | None:
        row = await self._one("SELECT * FROM users WHERE id = %s", (user_id,))
        return _user(row) if row else None

    async def count_users(self) -> int:
        return (await self._one("SELECT count(*) AS n FROM users"))["n"]

    async def update_user(self, user_id: int, **fields) -> None:
        allowed = {"timezone", "digest_enabled", "digest_hour", "digest_minute", "consented_at"}
        sets, params = [], []
        for key, value in fields.items():
            if key == "weights":
                sets.append("weights = %s::jsonb")
                params.append(None if value is None else json.dumps(value))
            elif key in allowed:
                if key == "consented_at":
                    sets.append("consented_at = now()")
                    continue
                sets.append(f"{key} = %s")
                params.append(value)
            else:
                raise ValueError(f"cannot update {key}")
        if sets:
            await self._exec(f"UPDATE users SET {', '.join(sets)} WHERE id = %s", (*params, user_id))

    async def digest_users(self) -> list[UserRec]:
        rows = await self._all(
            "SELECT * FROM users WHERE digest_enabled AND NOT banned AND consented_at IS NOT NULL"
        )
        return [_user(r) for r in rows]

    async def delete_user(self, user_id: int) -> None:
        """Remove the account and every private tracking. Public submissions stay, anonymised."""
        await self.audit(user_id, "user_deleted", "user", user_id)
        await self._exec("DELETE FROM users WHERE id = %s", (user_id,))

    async def find_user(self, ref: str) -> UserRec | None:
        ref = ref.strip()
        if ref.lstrip("-").isdigit():
            return await self.get_user(int(ref))
        row = await self._one("SELECT * FROM users WHERE lower(username) = lower(%s)", (ref.lstrip("@"),))
        return _user(row) if row else None

    async def set_role(self, actor: int, target: int, role: str) -> bool:
        if role not in {"user", "moderator"} or target in self.admin_ids:
            return False
        n = await self._exec("UPDATE users SET role = %s WHERE id = %s AND role <> 'admin'", (role, target))
        if n:
            await self.audit(actor, f"role_{role}", "user", target)
        return bool(n)

    async def set_banned(self, actor: int, target: int, banned: bool, reason: str = "") -> bool:
        if target in self.admin_ids:
            return False
        n = await self._exec(
            "UPDATE users SET banned = %s WHERE id = %s AND role <> 'admin'", (banned, target)
        )
        if n:
            await self.audit(actor, "ban" if banned else "unban", "user", target, {"reason": reason})
        return bool(n)

    async def staff(self) -> list[UserRec]:
        rows = await self._all("SELECT * FROM users WHERE role IN ('moderator', 'admin') ORDER BY role, id")
        return [_user(r) for r in rows]

    async def audit(
        self,
        actor: int | None,
        action: str,
        entity: str | None = None,
        entity_id: int | None = None,
        detail: dict | None = None,
    ) -> None:
        await self._exec(
            "INSERT INTO audit_log (actor, action, entity, entity_id, detail) VALUES (%s, %s, %s, %s, %s::jsonb)",
            (actor, action, entity, entity_id, json.dumps(detail) if detail else None),
        )

    # ---------------------------------------------------------------- catalog
    async def search_professors(
        self, user_id: int, query: str, limit: int = 8, university_id: int | None = None
    ) -> list[dict]:
        tokens = [t for t in query.casefold().split() if t][:5]
        if not tokens:
            return []
        clauses, params = [], {"uid": user_id, "limit": limit, "uni": university_id}
        if university_id is not None:
            clauses.append("p.university_id = %(uni)s")
        for i, tok in enumerate(tokens):
            params[f"t{i}"] = _like(tok)
            clauses.append(
                f"(p.search_text LIKE %(t{i})s OR lower(u.name) LIKE %(t{i})s OR lower(u.country) LIKE %(t{i})s)"
            )
        return await self._all(
            f"""
            SELECT p.id, p.name, p.status, u.name AS university, u.country,
                   ARRAY(SELECT t.track FROM trackings t WHERE t.professor_id = p.id AND t.user_id = %(uid)s) AS tracked
            FROM professors p JOIN universities u ON u.id = p.university_id
            WHERE {VISIBLE} AND {" AND ".join(clauses)}
            ORDER BY (p.status = 'approved') DESC, p.name
            LIMIT %(limit)s
            """,
            params,
        )

    async def get_catalog_professor(self, user_id: int, pid: int) -> dict | None:
        return await self._one(
            f"""
            SELECT p.id, p.name, p.title, p.faculty, p.department, p.eng_field, p.research_area, p.keywords,
                   p.profile_url, p.lab_url, p.scholar_url,
                   CASE WHEN p.email_verified OR p.created_by = %(uid)s THEN p.email END AS email,
                   p.email_verified, p.citations, p.h_index, p.i10_index, p.metrics_checked_on,
                   p.metrics_source, p.openalex_id,
                   p.funding_available, p.fully_funded, p.ra, p.ta, p.fellowship, p.position_available,
                   p.status, u.id AS university_id, u.name AS university, u.country, u.status AS university_status,
                   (p.created_by = %(uid)s) AS mine,
                   COALESCE((SELECT json_agg(json_build_object('tid', t.id, 'track', t.track) ORDER BY t.track)
                             FROM trackings t WHERE t.professor_id = p.id AND t.user_id = %(uid)s), '[]'::json) AS tracked
            FROM professors p JOIN universities u ON u.id = p.university_id
            WHERE p.id = %(pid)s AND {VISIBLE}
            """,
            {"uid": user_id, "pid": pid},
        )

    async def search_universities(self, user_id: int, query: str, limit: int = 6) -> list[dict]:
        tokens = [t for t in query.casefold().split() if t][:4]
        if not tokens:
            return []
        clauses, params = [], {"uid": user_id, "limit": limit}
        for i, tok in enumerate(tokens):
            params[f"t{i}"] = _like(tok)
            clauses.append(f"(u.name_norm LIKE %(t{i})s OR lower(u.country) LIKE %(t{i})s)")
        return await self._all(
            f"""
            SELECT u.id, u.name, u.country, u.status FROM universities u
            WHERE u.status <> 'rejected'
              AND (u.status = 'approved' OR u.created_by = %(uid)s OR EXISTS (
                    SELECT 1 FROM professors p JOIN trackings t ON t.professor_id = p.id
                    WHERE p.university_id = u.id AND t.user_id = %(uid)s))
              AND {" AND ".join(clauses)}
            ORDER BY (u.status = 'approved') DESC, u.name LIMIT %(limit)s
            """,
            params,
        )

    async def university_name(self, user_id: int, university_id: int) -> str | None:
        rows = await self.search_universities_by_id(user_id, university_id)
        return rows["name"] if rows else None

    async def search_universities_by_id(self, user_id: int, university_id: int) -> dict | None:
        return await self._one(
            """
            SELECT u.id, u.name FROM universities u
            WHERE u.id = %(uni)s AND u.status <> 'rejected' AND (u.status = 'approved' OR u.created_by = %(uid)s
              OR EXISTS (SELECT 1 FROM professors p JOIN trackings t ON t.professor_id = p.id
                         WHERE p.university_id = u.id AND t.user_id = %(uid)s))
            """,
            {"uid": user_id, "uni": university_id},
        )

    async def find_university(self, user_id: int, name: str, country: str = "") -> int | None:
        """Best visible university match by normalised name (and country when given)."""
        rows = await self._all(
            """
            SELECT u.id FROM universities u
            WHERE u.name_norm = %(n)s AND u.status <> 'rejected'
              AND (%(c)s = '' OR lower(u.country) = %(c)s OR u.country = '')
              AND (u.status = 'approved' OR u.created_by = %(uid)s OR EXISTS (
                    SELECT 1 FROM professors p JOIN trackings t ON t.professor_id = p.id
                    WHERE p.university_id = u.id AND t.user_id = %(uid)s))
            ORDER BY (u.status = 'approved') DESC, u.id LIMIT 1
            """,
            {"n": norm_org(name), "c": norm_country(country), "uid": user_id},
        )
        return rows[0]["id"] if rows else None

    async def find_professor(self, user_id: int, university_id: int, name: str) -> int | None:
        rows = await self._all(
            f"""
            SELECT p.id FROM professors p
            WHERE p.university_id = %(uni)s AND p.name_norm = %(n)s AND {VISIBLE} LIMIT 1
            """,
            {"uni": university_id, "n": norm_person(name), "uid": user_id},
        )
        return rows[0]["id"] if rows else None

    async def professors_of(self, user_id: int, university_id: int, limit: int = 30) -> list[dict]:
        return await self._all(
            f"""
            SELECT p.id, p.name, p.status, u.name AS university, u.country,
                   ARRAY(SELECT t.track FROM trackings t WHERE t.professor_id = p.id AND t.user_id = %(uid)s) AS tracked
            FROM professors p JOIN universities u ON u.id = p.university_id
            WHERE p.university_id = %(uni)s AND {VISIBLE}
            ORDER BY p.name LIMIT %(limit)s
            """,
            {"uid": user_id, "uni": university_id, "limit": limit},
        )

    async def create_university(
        self, user: UserRec, name: str, country: str, website: str | None = None
    ) -> tuple[int, bool]:
        status = "approved" if user.is_staff else "pending"
        row = await self._one(
            """
            INSERT INTO universities (name, name_norm, country, website, status, created_by, reviewed_by, reviewed_at)
            VALUES (%s, %s, %s, %s, %s, %s, CASE WHEN %s = 'approved' THEN %s END,
                    CASE WHEN %s = 'approved' THEN now() END)
            ON CONFLICT (name_norm, lower(country)) WHERE status <> 'rejected' DO NOTHING
            RETURNING id
            """,
            (
                V.text(name, 160),
                norm_org(name),
                V.text(country, 80),
                website,
                status,
                user.id,
                status,
                user.id,
                status,
            ),
        )
        if row:
            return row["id"], True
        existing = await self._one(
            "SELECT id FROM universities WHERE name_norm = %s AND lower(country) = lower(%s) AND status <> 'rejected'",
            (norm_org(name), V.text(country, 80)),
        )
        return existing["id"], False

    async def create_professor(
        self, user: UserRec, university_id: int, name: str, fields: dict[str, str | None]
    ) -> tuple[int, bool]:
        """Create a pending professor, or return the existing one with the same name at the university."""
        status = "approved" if user.is_staff else "pending"
        cols = {k: (fields.get(k) or None) for k in PROFESSOR_FIELDS}
        has_proof = bool(cols["email"] and cols["email_source_url"])
        names = ", ".join(PROFESSOR_FIELDS)
        marks = ", ".join(["%s"] * len(PROFESSOR_FIELDS))
        row = await self._one(
            f"""
            INSERT INTO professors (university_id, name, name_norm, {names}, status, created_by,
                                    reviewed_by, reviewed_at, email_verified)
            VALUES (%s, %s, %s, {marks}, %s, %s,
                    CASE WHEN %s = 'approved' THEN %s END, CASE WHEN %s = 'approved' THEN now() END, %s)
            ON CONFLICT (university_id, name_norm) WHERE status <> 'rejected' DO NOTHING
            RETURNING id
            """,
            (
                university_id,
                V.text(name, 120),
                norm_person(name),
                *cols.values(),
                status,
                user.id,
                status,
                user.id,
                status,
                user.is_staff and has_proof,
            ),
        )
        if row:
            return row["id"], True
        existing = await self._one(
            "SELECT id FROM professors WHERE university_id = %s AND name_norm = %s AND status <> 'rejected'",
            (university_id, norm_person(name)),
        )
        return existing["id"], False

    async def submission_block(self, user: UserRec, daily_limit: int, pending_cap: int) -> str | None:
        """Return a message when the user may not submit more public entries right now."""
        if user.is_staff:
            return None
        row = await self._one(
            """
            SELECT
              (SELECT count(*) FROM professors WHERE created_by = %(u)s AND created_at > now() - interval '1 day')
            + (SELECT count(*) FROM universities WHERE created_by = %(u)s AND created_at > now() - interval '1 day')
            + (SELECT count(*) FROM programs WHERE created_by = %(u)s AND created_at > now() - interval '1 day')
            + (SELECT count(*) FROM change_requests WHERE submitted_by = %(u)s AND created_at > now() - interval '1 day')
              AS recent,
              (SELECT count(*) FROM professors WHERE created_by = %(u)s AND status = 'pending')
            + (SELECT count(*) FROM universities WHERE created_by = %(u)s AND status = 'pending')
            + (SELECT count(*) FROM programs WHERE created_by = %(u)s AND status = 'pending')
            + (SELECT count(*) FROM change_requests WHERE submitted_by = %(u)s AND status = 'pending')
              AS pending
            """,
            {"u": user.id},
        )
        if row["pending"] >= pending_cap:
            return f"You already have {row['pending']} submissions waiting for review. Please wait for moderators to catch up."
        if row["recent"] >= daily_limit:
            return "You reached today's submission limit. Please try again tomorrow."
        return None

    # --------------------------------------------------------------- trackings
    async def track(self, user_id: int, pid: int, track: str) -> tuple[int, bool] | None:
        """Start tracking a visible professor. Returns (tracking id, created) or None if not visible."""
        if track not in S.TRACKS:
            raise ValueError(track)
        visible = await self._one(
            f"SELECT 1 AS ok FROM professors p WHERE p.id = %(pid)s AND {VISIBLE}",
            {"uid": user_id, "pid": pid},
        )
        if not visible:
            return None
        row = await self._one(
            """
            INSERT INTO trackings (user_id, professor_id, track) VALUES (%s, %s, %s)
            ON CONFLICT (user_id, professor_id, track) DO NOTHING RETURNING id
            """,
            (user_id, pid, track),
        )
        if row:
            return row["id"], True
        existing = await self._one(
            "SELECT id FROM trackings WHERE user_id = %s AND professor_id = %s AND track = %s",
            (user_id, pid, track),
        )
        return existing["id"], False

    @staticmethod
    def _professor(row: dict, weights: scoring.Weights) -> Professor:
        data = colmap.tracked_data(row)
        track = row["track"]
        score = scoring.overall(data, track, weights)
        data[S.COL_OVERALL] = "" if score is None else f"{score:g}"
        data[S.COL_AUTO_PRIORITY] = scoring.priority(score)
        return Professor(
            track=track, tid=row["tid"], data=data, pid=row["pid"], gid=row["gid"], uid=row["p_university_id"]
        )

    async def list_trackings(self, user_id: int, weights: scoring.Weights) -> list[Professor]:
        rows = await self._all(colmap.TRACKED_SELECT + " WHERE t.user_id = %s ORDER BY t.id", (user_id,))
        profs = [self._professor(r, weights) for r in rows]
        scores = [p.overall for p in profs if p.overall is not None]
        for p in profs:
            if p.overall is not None:
                p.data[S.COL_RANK] = str(1 + sum(1 for s in scores if s > p.overall))
        return profs

    async def get_tracking(self, user_id: int, tid: int, weights: scoring.Weights) -> Professor | None:
        row = await self._one(colmap.TRACKED_SELECT + " WHERE t.user_id = %s AND t.id = %s", (user_id, tid))
        return self._professor(row, weights) if row else None

    async def update_tracking(self, user_id: int, tid: int, changes: dict[str, str]) -> list[str] | None:
        sets, params, written = [], [], []
        for col, value in changes.items():
            spec = colmap.PRIVATE.get(col)
            if spec is None:
                continue
            db, kind = spec
            sets.append(f"{db} = %s")
            params.append(colmap.from_text(kind, value))
            written.append(col)
        if not sets:
            return []
        row = await self._one(
            f"UPDATE trackings SET {', '.join(sets)}, updated_at = now() WHERE id = %s AND user_id = %s RETURNING id",
            (*params, tid, user_id),
        )
        return written if row else None

    async def untrack(self, user_id: int, tid: int) -> bool:
        return bool(await self._exec("DELETE FROM trackings WHERE id = %s AND user_id = %s", (tid, user_id)))

    # -------------------------------------------------------- change requests
    async def create_change_request(
        self,
        user_id: int,
        pid: int,
        code: str | None,
        new_value: str | None,
        source_url: str | None,
        reason: str | None,
    ) -> int | None:
        visible = await self._one(
            f"SELECT 1 AS ok FROM professors p WHERE p.id = %(pid)s AND {VISIBLE}",
            {"uid": user_id, "pid": pid},
        )
        if not visible:
            return None
        if code is not None and code not in V.EDITABLE:
            raise ValueError(code)
        row = await self._one(
            """
            INSERT INTO change_requests (entity, entity_id, field, new_value, source_url, reason, submitted_by)
            VALUES ('professor', %s, %s, %s, %s, %s, %s) RETURNING id
            """,
            (pid, code, new_value, source_url, V.text(reason, 500) or None, user_id),
        )
        return row["id"]

    async def create_program_change(
        self,
        user_id: int,
        gid: int,
        code: str | None,
        new_value: str | None,
        source_url: str | None,
        reason: str | None,
    ) -> int | None:
        visible = await self._one(
            f"SELECT 1 AS ok FROM programs g WHERE g.id = %(gid)s AND {PROGRAM_VISIBLE}",
            {"uid": user_id, "gid": gid},
        )
        if not visible:
            return None
        if code is not None and code not in V.PROGRAM_EDITABLE:
            raise ValueError(code)
        row = await self._one(
            """
            INSERT INTO change_requests (entity, entity_id, field, new_value, source_url, reason, submitted_by)
            VALUES ('program', %s, %s, %s, %s, %s, %s) RETURNING id
            """,
            (gid, code, new_value, source_url, V.text(reason, 500) or None, user_id),
        )
        return row["id"]

    # -------------------------------------------------------------- moderation
    _PENDING_SQL = """
        SELECT 'p' AS kind, id, created_at FROM professors WHERE status = 'pending'
        UNION ALL
        SELECT 'g', id, created_at FROM programs WHERE status = 'pending'
        UNION ALL
        SELECT 'u', u.id, u.created_at FROM universities u WHERE u.status = 'pending'
           AND NOT EXISTS (SELECT 1 FROM professors p WHERE p.university_id = u.id AND p.status = 'pending')
           AND NOT EXISTS (SELECT 1 FROM programs g WHERE g.university_id = u.id AND g.status = 'pending')
        UNION ALL
        SELECT 'c', id, created_at FROM change_requests WHERE status = 'pending'
    """

    async def queue_count(self) -> int:
        row = await self._one(f"SELECT count(*) AS n FROM ({self._PENDING_SQL}) q")
        return row["n"]

    async def next_queue_item(self) -> QueueItem | None:
        row = await self._one(f"SELECT kind, id FROM ({self._PENDING_SQL}) q ORDER BY created_at, id LIMIT 1")
        return await self.queue_item(row["kind"], row["id"]) if row else None

    async def queue_item(self, kind: str, item_id: int) -> QueueItem | None:
        if kind == "p":
            data = await self._one(
                """
                SELECT p.*, u.name AS university, u.country, u.status AS university_status,
                       s.username AS submitter_name, s.id AS submitter,
                       (SELECT count(*) FROM professors o WHERE o.university_id = p.university_id
                          AND o.status = 'approved') AS colleagues
                FROM professors p JOIN universities u ON u.id = p.university_id
                LEFT JOIN users s ON s.id = p.created_by WHERE p.id = %s
                """,
                (item_id,),
            )
        elif kind == "g":
            data = await self._one(
                """
                SELECT g.*, u.name AS university, u.country, u.status AS university_status,
                       s.username AS submitter_name, s.id AS submitter
                FROM programs g JOIN universities u ON u.id = g.university_id
                LEFT JOIN users s ON s.id = g.created_by WHERE g.id = %s
                """,
                (item_id,),
            )
        elif kind == "u":
            data = await self._one(
                "SELECT u.*, s.username AS submitter_name, s.id AS submitter FROM universities u "
                "LEFT JOIN users s ON s.id = u.created_by WHERE u.id = %s",
                (item_id,),
            )
        elif kind == "c":
            data = await self._change_item(item_id)
        else:
            return None
        return QueueItem(kind, item_id, data) if data else None

    async def _change_item(self, cid: int) -> dict | None:
        c = await self._one(
            "SELECT c.*, s.username AS submitter_name, s.id AS submitter FROM change_requests c "
            "LEFT JOIN users s ON s.id = c.submitted_by WHERE c.id = %s",
            (cid,),
        )
        if not c:
            return None
        fields = V.editable_for(c["entity"])
        column = fields[c["field"]][1] if c["field"] in fields else ""
        if c["entity"] == "professor":
            ctx = await self._one(
                "SELECT p.name AS subject, u.name AS university, p.status AS subject_status, "
                "to_jsonb(p) ->> %s::text AS old_value "
                "FROM professors p JOIN universities u ON u.id = p.university_id WHERE p.id = %s",
                (column, c["entity_id"]),
            )
        else:
            ctx = await self._one(
                "SELECT g.name || CASE WHEN g.intake <> '' THEN ' (' || g.intake || ')' ELSE '' END AS subject, "
                "u.name AS university, g.status AS subject_status, to_jsonb(g) ->> %s::text AS old_value "
                "FROM programs g JOIN universities u ON u.id = g.university_id WHERE g.id = %s",
                (column, c["entity_id"]),
            )
        if not ctx:
            return None
        return {**c, **ctx, "professor": ctx["subject"]}

    async def _submitter(self, user_id: int | None) -> tuple[int | None, int | None]:
        if user_id is None:
            return None, None
        row = await self._one("SELECT id, chat_id FROM users WHERE id = %s", (user_id,))
        return (row["id"], row["chat_id"]) if row else (None, None)

    async def approve(
        self, kind: str, item_id: int, reviewer: int, *, drop_email: bool = False
    ) -> Reviewed | None:
        if kind == "p":
            row = await self._one(
                """
                UPDATE professors SET status = 'approved', reviewed_by = %s, reviewed_at = now(), updated_at = now(),
                    email_verified = (NOT %s) AND email IS NOT NULL AND email_source_url IS NOT NULL,
                    email = CASE WHEN %s THEN NULL ELSE email END,
                    email_source_url = CASE WHEN %s THEN NULL ELSE email_source_url END
                WHERE id = %s AND status = 'pending' RETURNING name, created_by, university_id
                """,
                (reviewer, drop_email, drop_email, drop_email, item_id),
            )
            if not row:
                return None
            await self._approve_university(reviewer, row["university_id"])
            label, by, entity = row["name"], row["created_by"], "professor"
        elif kind == "g":
            row = await self._one(
                "UPDATE programs SET status = 'approved', reviewed_by = %s, reviewed_at = now(), updated_at = now() "
                "WHERE id = %s AND status = 'pending' RETURNING name, created_by, university_id",
                (reviewer, item_id),
            )
            if not row:
                return None
            await self._approve_university(reviewer, row["university_id"])
            label, by, entity = row["name"], row["created_by"], "program"
        elif kind == "u":
            row = await self._one(
                "UPDATE universities SET status = 'approved', reviewed_by = %s, reviewed_at = now() "
                "WHERE id = %s AND status = 'pending' RETURNING name, created_by",
                (reviewer, item_id),
            )
            if not row:
                return None
            label, by, entity = row["name"], row["created_by"], "university"
        elif kind == "c":
            return await self._approve_change(item_id, reviewer)
        else:
            return None
        await self.audit(
            reviewer, "approve", entity, item_id, {"drop_email": drop_email} if drop_email else None
        )
        sid, chat = await self._submitter(by)
        return Reviewed(kind, item_id, label, sid, chat)

    async def _approve_university(self, reviewer: int, university_id: int) -> None:
        await self._exec(
            "UPDATE universities SET status = 'approved', reviewed_by = %s, reviewed_at = now() "
            "WHERE id = %s AND status = 'pending'",
            (reviewer, university_id),
        )

    async def _approve_change(self, cid: int, reviewer: int) -> Reviewed | None:
        item = await self._one("SELECT * FROM change_requests WHERE id = %s AND status = 'pending'", (cid,))
        if not item:
            return None
        note = ""
        label = "your report"
        program = item["entity"] == "program"
        table = "programs" if program else "professors"
        target = await self._one(f"SELECT name, status FROM {table} WHERE id = %s", (item["entity_id"],))
        if item["field"] is not None:
            label = f"your edit to {target['name']}" if target else "your edit"
            _, column, validator, _needs = V.editable_for(item["entity"])[item["field"]]
            if not target or target["status"] != "approved":
                note = "the entry is no longer in the catalog"
                await self._finish_change(cid, "rejected", reviewer, note)
            else:
                value = validator(item["new_value"]) or None
                extra, params = "", []
                if program:
                    if column == "deadline":
                        value = date.fromisoformat(value) if value else None
                        extra = ", deadline_source_url = %s"
                        params = [item["source_url"]]
                    extra += ", reviewed_by = %s, reviewed_at = now()"
                    params.append(reviewer)
                elif column == "email":
                    extra = ", email_source_url = %s, email_verified = %s"
                    params = [item["source_url"], bool(value and item["source_url"])]
                elif column in {"h_index", "citations", "i10_index"}:
                    extra = ", metrics_checked_on = %s, metrics_source = 'user'"
                    params = [date.today()]
                await self._exec(
                    f"UPDATE {table} SET {column} = %s{extra}, updated_at = now() WHERE id = %s",
                    (value, *params, item["entity_id"]),
                )
                await self._finish_change(cid, "approved", reviewer, "")
        else:
            await self._finish_change(cid, "approved", reviewer, "")
        await self.audit(reviewer, "approve", "change_request", cid)
        sid, chat = await self._submitter(item["submitted_by"])
        return Reviewed("c", cid, label, sid, chat, note)

    async def _finish_change(self, cid: int, status: str, reviewer: int, note: str) -> None:
        await self._exec(
            "UPDATE change_requests SET status = %s, reviewed_by = %s, reviewed_at = now(), review_note = %s "
            "WHERE id = %s",
            (status, reviewer, note or None, cid),
        )

    async def reject(self, kind: str, item_id: int, reviewer: int, note: str = "") -> Reviewed | None:
        table = {"p": "professors", "g": "programs", "u": "universities"}.get(kind)
        if table:
            row = await self._one(
                f"UPDATE {table} SET status = 'rejected', reviewed_by = %s, reviewed_at = now(), review_note = %s "
                "WHERE id = %s AND status = 'pending' RETURNING name, created_by",
                (reviewer, note or None, item_id),
            )
            label = row and row["name"]
            by = row and row["created_by"]
        elif kind == "c":
            row = await self._one(
                "SELECT submitted_by FROM change_requests WHERE id = %s AND status = 'pending'", (item_id,)
            )
            if row:
                await self._finish_change(item_id, "rejected", reviewer, note)
            label, by = "your suggestion", row and row["submitted_by"]
        else:
            return None
        if not row:
            return None
        entity = {"p": "professor", "g": "program", "u": "university", "c": "change_request"}[kind]
        await self.audit(reviewer, "reject", entity, item_id, {"note": note} if note else None)
        sid, chat = await self._submitter(by)
        return Reviewed(kind, item_id, label, sid, chat, note)

    async def hide_professor(self, reviewer: int, pid: int, note: str = "") -> bool:
        """Remove an approved professor from the catalog (existing trackings keep working privately)."""
        return await self._hide("professors", reviewer, pid, note)

    async def hide_program(self, reviewer: int, gid: int, note: str = "") -> bool:
        return await self._hide("programs", reviewer, gid, note)

    async def _hide(self, table: str, reviewer: int, item_id: int, note: str) -> bool:
        n = await self._exec(
            f"UPDATE {table} SET status = 'rejected', reviewed_by = %s, reviewed_at = now(), review_note = %s "
            "WHERE id = %s AND status = 'approved'",
            (reviewer, note or None, item_id),
        )
        if n:
            await self.audit(
                reviewer,
                "hide",
                table[:-1] if table != "universities" else "university",
                item_id,
                {"note": note} if note else None,
            )
        return bool(n)

    # ---------------------------------------------------------------- programs
    async def search_programs(
        self, user_id: int, query: str, track: str | None = None, limit: int = 8
    ) -> list[dict]:
        tokens = [t for t in query.casefold().split() if t][:5]
        if not tokens:
            return []
        clauses, params = [], {"uid": user_id, "limit": limit, "track": track}
        for i, tok in enumerate(tokens):
            params[f"t{i}"] = _like(tok)
            clauses.append(
                f"(g.name_norm LIKE %(t{i})s OR lower(u.name) LIKE %(t{i})s OR lower(u.country) LIKE %(t{i})s "
                f"OR lower(g.intake) LIKE %(t{i})s)"
            )
        return await self._all(
            f"""
            SELECT g.id, g.name, g.track, g.intake, g.deadline, g.status, u.name AS university, u.country
            FROM programs g JOIN universities u ON u.id = g.university_id
            WHERE {PROGRAM_VISIBLE} AND (%(track)s::text IS NULL OR g.track = %(track)s::text)
              AND {" AND ".join(clauses)}
            ORDER BY (g.status = 'approved') DESC, g.deadline NULLS LAST, g.name LIMIT %(limit)s
            """,
            params,
        )

    async def programs_of(
        self, user_id: int, university_id: int, track: str | None = None, limit: int = 12
    ) -> list[dict]:
        return await self._all(
            f"""
            SELECT g.id, g.name, g.track, g.intake, g.deadline, g.status, u.name AS university, u.country
            FROM programs g JOIN universities u ON u.id = g.university_id
            WHERE g.university_id = %(uni)s AND {PROGRAM_VISIBLE}
              AND (%(track)s::text IS NULL OR g.track = %(track)s::text)
            ORDER BY (g.status = 'approved') DESC, g.deadline NULLS LAST, g.name LIMIT %(limit)s
            """,
            {"uid": user_id, "uni": university_id, "track": track, "limit": limit},
        )

    async def get_program(self, user_id: int, gid: int) -> dict | None:
        return await self._one(
            f"""
            SELECT g.*, u.name AS university, u.country, (g.created_by = %(uid)s) AS mine
            FROM programs g JOIN universities u ON u.id = g.university_id
            WHERE g.id = %(gid)s AND {PROGRAM_VISIBLE}
            """,
            {"uid": user_id, "gid": gid},
        )

    async def create_program(
        self, user: UserRec, university_id: int, track: str, name: str, fields: dict[str, str | None]
    ) -> tuple[int, bool]:
        """Create a pending program, or return the existing one with the same name, degree and intake."""
        if track not in S.TRACKS:
            raise ValueError(track)
        status = "approved" if user.is_staff else "pending"
        name = V.text(name, 160)
        intake = V.text(fields.get("intake"), 40)
        deadline = fields.get("deadline") or None
        row = await self._one(
            """
            INSERT INTO programs (university_id, name, name_norm, track, intake, deadline, deadline_source_url, url,
                                  language_test, requirements, tuition, funding_info, status, created_by,
                                  reviewed_by, reviewed_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    CASE WHEN %s = 'approved' THEN %s END, CASE WHEN %s = 'approved' THEN now() END)
            ON CONFLICT (university_id, name_norm, track, lower(intake)) WHERE status <> 'rejected' DO NOTHING
            RETURNING id
            """,
            (
                university_id,
                name,
                norm_org(name),
                track,
                intake,
                date.fromisoformat(deadline) if deadline else None,
                fields.get("deadline_source_url") if deadline else None,
                fields.get("url"),
                V.text(fields.get("language_test"), 120) or None,
                V.text(fields.get("requirements"), 500) or None,
                V.text(fields.get("tuition"), 200) or None,
                V.text(fields.get("funding_info"), 300) or None,
                status,
                user.id,
                status,
                user.id,
                status,
            ),
        )
        if row:
            return row["id"], True
        existing = await self._one(
            "SELECT id FROM programs WHERE university_id = %s AND name_norm = %s AND track = %s "
            "AND lower(intake) = lower(%s) AND status <> 'rejected'",
            (university_id, norm_org(name), track, intake),
        )
        return existing["id"], False

    async def link_program(self, user_id: int, tid: int, gid: int | None) -> bool:
        """Point a tracking at a program of the same university and degree (None unlinks)."""
        if gid is None:
            return bool(
                await self._exec(
                    "UPDATE trackings SET program_id = NULL, updated_at = now() WHERE id = %s AND user_id = %s",
                    (tid, user_id),
                )
            )
        return bool(
            await self._exec(
                f"""
                UPDATE trackings t SET program_id = %(gid)s, updated_at = now()
                WHERE t.id = %(tid)s AND t.user_id = %(uid)s AND EXISTS (
                    SELECT 1 FROM programs g JOIN professors p ON p.id = t.professor_id
                    WHERE g.id = %(gid)s AND g.university_id = p.university_id AND g.track = t.track
                      AND {PROGRAM_VISIBLE})
                """,
                {"gid": gid, "tid": tid, "uid": user_id},
            )
        )

    # ------------------------------------------------------------- OpenAlex
    async def set_openalex(self, actor: int | None, pid: int, author, works) -> bool:
        """Link a professor to an OpenAlex author and store its metrics and top papers."""
        async with self.pool.connection() as conn, conn.transaction():
            cur = await conn.execute(
                """
                UPDATE professors SET openalex_id = %s, openalex_checked_at = now(),
                    citations = COALESCE(%s, citations), h_index = COALESCE(%s, h_index),
                    i10_index = COALESCE(%s, i10_index), metrics_checked_on = CURRENT_DATE,
                    metrics_source = 'openalex', updated_at = now()
                WHERE id = %s AND status = 'approved' RETURNING id
                """,
                (author.id, author.citations, author.h_index, author.i10_index, pid),
            )
            if not await cur.fetchone():
                return False
            ids = [w.id for w in works]
            await conn.execute(
                "DELETE FROM papers WHERE professor_id = %s AND work_id <> ALL(%s)", (pid, ids)
            )
            for w in works:
                await conn.execute(
                    """
                    INSERT INTO papers (professor_id, work_id, title, year, citations, url)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (professor_id, work_id) DO UPDATE SET
                        title = EXCLUDED.title, year = EXCLUDED.year, citations = EXCLUDED.citations,
                        url = EXCLUDED.url, fetched_at = now()
                    """,
                    (pid, w.id, w.title, w.year, w.citations, w.url),
                )
        if actor is not None:
            await self.audit(actor, "link_openalex", "professor", pid, {"author": author.id})
        return True

    async def clear_openalex(self, actor: int, pid: int) -> bool:
        """Unlink; keeps the last metrics (now marked as manual) but removes fetched papers."""
        async with self.pool.connection() as conn, conn.transaction():
            cur = await conn.execute(
                "UPDATE professors SET openalex_id = NULL, openalex_checked_at = NULL, metrics_source = 'user' "
                "WHERE id = %s AND openalex_id IS NOT NULL RETURNING id",
                (pid,),
            )
            if not await cur.fetchone():
                return False
            await conn.execute("DELETE FROM papers WHERE professor_id = %s", (pid,))
        await self.audit(actor, "unlink_openalex", "professor", pid)
        return True

    async def due_openalex(self, days: int, limit: int) -> list[dict]:
        return await self._all(
            """
            SELECT id, openalex_id FROM professors
            WHERE openalex_id IS NOT NULL AND status = 'approved'
              AND (openalex_checked_at IS NULL OR openalex_checked_at < now() - make_interval(days => %s))
            ORDER BY openalex_checked_at NULLS FIRST LIMIT %s
            """,
            (days, limit),
        )

    async def postpone_openalex(self, pid: int, retry_in_days: int, refresh_days: int) -> None:
        """After a failed refresh, retry later instead of hammering the API every day."""
        await self._exec(
            "UPDATE professors SET openalex_checked_at = now() - make_interval(days => %s) WHERE id = %s",
            (max(0, refresh_days - retry_in_days), pid),
        )

    async def papers_for(self, user_id: int, pid: int, limit: int = 3) -> list[dict]:
        return await self._all(
            f"""
            SELECT pa.title, pa.year, pa.citations, pa.url FROM papers pa
            JOIN professors p ON p.id = pa.professor_id
            WHERE pa.professor_id = %(pid)s AND {VISIBLE}
            ORDER BY pa.citations DESC, pa.year DESC NULLS LAST LIMIT %(limit)s
            """,
            {"uid": user_id, "pid": pid, "limit": limit},
        )

    async def catalog_stats(self) -> dict:
        """Public numbers about the shared catalog. Contains nothing about any user."""
        totals = await self._one(
            """
            SELECT (SELECT count(*) FROM professors WHERE status = 'approved') AS professors,
                   (SELECT count(*) FROM universities WHERE status = 'approved') AS universities,
                   (SELECT count(DISTINCT lower(country)) FROM universities
                     WHERE status = 'approved' AND country <> '') AS countries,
                   (SELECT count(*) FROM professors
                     WHERE status = 'approved' AND reviewed_at > now() - interval '7 days') AS new_week,
                   (SELECT count(*) FROM professors WHERE status = 'approved' AND openalex_id IS NOT NULL) AS linked
            """
        )
        totals["top_countries"] = await self._all(
            """
            SELECT u.country, count(*) AS n FROM professors p JOIN universities u ON u.id = p.university_id
            WHERE p.status = 'approved' AND u.country <> '' GROUP BY u.country ORDER BY n DESC, u.country LIMIT 5
            """
        )
        return totals

    async def stats(self) -> dict:
        row = await self._one(
            """
            SELECT (SELECT count(*) FROM users) AS users,
                   (SELECT count(*) FROM professors WHERE status = 'approved') AS professors,
                   (SELECT count(*) FROM universities WHERE status = 'approved') AS universities,
                   (SELECT count(*) FROM programs WHERE status = 'approved') AS programs,
                   (SELECT count(*) FROM trackings) AS trackings
            """
        )
        row["pending"] = await self.queue_count()
        return row
