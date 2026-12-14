"""Allow direct edits without a candidate and retain the editor's identity."""
from sqlalchemy import text


def upgrade(connection):
    if connection.dialect.name == "postgresql":
        connection.execute(text("ALTER TABLE incident_revisions ALTER COLUMN candidate_id DROP NOT NULL"))
        connection.execute(text("ALTER TABLE incident_revisions ADD COLUMN actor TEXT"))
        return

    # SQLite cannot change a column's nullability in place.
    connection.exec_driver_sql("""
        CREATE TABLE incident_revisions_new (
            id VARCHAR(36) PRIMARY KEY NOT NULL,
            incident_id VARCHAR(36) NOT NULL REFERENCES incidents(id),
            candidate_id VARCHAR(36) UNIQUE REFERENCES candidates(id),
            reason TEXT NOT NULL, before_snapshot JSON NOT NULL,
            after_snapshot JSON NOT NULL, evidence JSON NOT NULL,
            created_at DATETIME NOT NULL, actor TEXT
        )
    """)
    columns = "id, incident_id, candidate_id, reason, before_snapshot, after_snapshot, evidence, created_at"
    connection.exec_driver_sql(f"INSERT INTO incident_revisions_new ({columns}) SELECT {columns} FROM incident_revisions")
    connection.exec_driver_sql("DROP TABLE incident_revisions")
    connection.exec_driver_sql("ALTER TABLE incident_revisions_new RENAME TO incident_revisions")
    connection.exec_driver_sql("CREATE INDEX ix_incident_revisions_incident_id ON incident_revisions (incident_id)")
