"""Same-origin MCAD API and frontend hosting."""
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, LargeZipFile
from xml.etree.ElementTree import ParseError

from fastapi import BackgroundTasks, Body, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
from openpyxl.utils.exceptions import InvalidFileException
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .auth_api import auth_router
from .config import Settings
from .db import get_session_factory, make_engine
from .editorial import approve_candidate, create_manual_incident, edit_manual_incident, reject_candidate
from .models import Candidate, CandidateDelivery, Delivery, ImportBatch, Incident, IncidentRevision, Subscriber, TelegramMissedEvent
from .service import ReviewConflict, apply_reviewed_incident_update, candidate_dict, incident_dict, iso, record_direct_revision, revision_dict
from .security import ProtectedRequestsMiddleware
from .telegram_access import AccessPolicy, StalePolicy, access_status, save_access


def create_app(settings=None, engine=None):
    settings = settings or Settings.from_env()
    engine = engine or make_engine(settings.database_url)
    factory = get_session_factory(engine)

    @asynccontextmanager
    async def lifespan(application):
        from .workers import WorkerController, seed_subscriber
        # Migrations are explicit at deployment, never silently mutate schemas here.
        if settings.telegram_chat_id:
            with factory.begin() as session:
                seed_subscriber(session, settings.telegram_chat_id)
        worker = WorkerController(factory, settings) if settings.enable_workers else None
        application.state.worker = worker
        if worker:
            worker.start()
        try:
            yield
        finally:
            if worker:
                worker.stop()

    app = FastAPI(title="MCAD API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(ProtectedRequestsMiddleware, settings=settings, factory=factory)
    app.state.settings, app.state.engine, app.state.session_factory = settings, engine, factory
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST", "PATCH", "PUT"], allow_headers=["Authorization", "Content-Type"])

    def session_dependency():
        with factory() as session:
            yield session

    def require_admin(request: Request):
        principal = require_reviewer(request)
        if principal["role"] != "admin":
            raise HTTPException(403, "Administrator access is required for this action.")
        return principal

    def require_reviewer(request: Request):
        principal = getattr(request.state, "principal", None)
        if principal is None:
            raise HTTPException(401, "Sign in to open the administration workspace.")
        return principal

    def editor_identity(principal=Depends(require_reviewer)):
        return principal.get("email") or "Shared administrator token"

    app.include_router(auth_router(factory, settings, require_admin))

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        if request.url.path.startswith("/api/auth/"):
            return JSONResponse(status_code=422, content={"detail": "Send a valid JSON object."})
        return await request_validation_exception_handler(request, error)

    @app.exception_handler(ReviewConflict)
    async def review_conflict(_request, error):
        return JSONResponse(status_code=409, content={"code": error.code, "detail": str(error)})

    @app.exception_handler(ValueError)
    async def invalid_value(_request, error):
        return JSONResponse(status_code=422, content={"detail": str(error)})

    @app.exception_handler(IntegrityError)
    async def conflicting_record(_request, _error):
        return JSONResponse(status_code=409, content={"detail": "The record conflicts with an existing source identifier."})

    @app.exception_handler(SQLAlchemyError)
    async def database_unavailable(_request, _error):
        # Database URLs, bound values and raw driver errors must never reach users/logs.
        return JSONResponse(status_code=503, content={"detail": "The database is temporarily unavailable."})

    @app.get("/api/health")
    def health(session=Depends(session_dependency)):
        session.execute(text("SELECT 1"))
        total = session.scalar(select(func.count()).select_from(Incident).where(Incident.status == "published"))
        mapped = session.scalar(select(func.count()).select_from(Incident).where(Incident.status == "published", Incident.latitude.is_not(None), Incident.longitude.is_not(None)))
        return {
            "status": "ok", "database": "connected",
            "telegram": {"configured": bool(settings.telegram_bot_token),
                         "pollingEnabled": bool(settings.enable_workers and settings.enable_telegram_polling and settings.telegram_bot_token),
                         "subscriberCount": session.scalar(select(func.count()).select_from(Subscriber).where(Subscriber.active.is_(True))),
                         "pendingDeliveries": session.scalar(select(func.count()).select_from(Delivery).where(Delivery.status.in_(["pending", "retry", "sending"])))
                             + session.scalar(select(func.count()).select_from(CandidateDelivery).where(CandidateDelivery.status.in_(["pending", "retry", "sending"])))},
            "feed": {"enabled": bool(settings.enable_workers and settings.enable_feed_polling),
                     "pendingCandidates": session.scalar(select(func.count()).select_from(Candidate).where(Candidate.status == "pending"))},
            "incidents": {"total": total, "mapped": mapped, "unmapped": total - mapped},
            "imports": {"batches": session.scalar(select(func.count()).select_from(ImportBatch)),
                        "lastImportedAt": iso(session.scalar(select(func.max(ImportBatch.created_at))))},
            "ai": {"serverEnabled": settings.enable_ai_search,
                   "configured": bool(settings.openai_api_key),
                   "automaticPublication": False},
        }

    @app.get("/api/incidents")
    def list_incidents(session=Depends(session_dependency)):
        records = list(session.scalars(select(Incident).where(Incident.status == "published").order_by(Incident.year.desc().nullslast(), Incident.created_at.desc(), Incident.id)))
        mapped = sum(record.latitude is not None and record.longitude is not None for record in records)
        return {"items": [incident_dict(record) for record in records], "meta": {
            "total": len(records), "mapped": mapped, "unmapped": len(records) - mapped,
            "lastUpdated": iso(max((record.updated_at for record in records), default=None)),
        }}

    @app.get("/api/incidents/{incident_id}")
    def get_incident(incident_id: str, session=Depends(session_dependency)):
        record = session.get(Incident, incident_id)
        if record is None or record.status != "published":
            raise HTTPException(404, "Incident not found.")
        result = incident_dict(record, details=True)
        result["reviewVersion"] = record.updated_at.isoformat()
        return result

    @app.post("/api/incidents", dependencies=[Depends(require_admin)])
    def create_incident(payload: dict = Body(...), session=Depends(session_dependency)):
        with session.begin():
            incident, created = create_manual_incident(session, payload)
            result = incident_dict(incident, details=True)
        result["reviewVersion"] = incident.updated_at.isoformat()
        return JSONResponse(result, status_code=201 if created else 200)

    @app.get("/api/admin/incidents/{incident_id}", dependencies=[Depends(require_admin)])
    def get_editable_incident(incident_id: str, session=Depends(session_dependency)):
        incident = session.get(Incident, incident_id)
        if incident is None:
            raise HTTPException(404, "Incident not found.")
        return {**incident_dict(incident, details=True), "reviewVersion": incident.updated_at.isoformat()}

    @app.patch("/api/incidents/{incident_id}", dependencies=[Depends(require_admin)])
    def patch_incident(incident_id: str, payload: dict = Body(...), session=Depends(session_dependency),
                       actor=Depends(editor_identity)):
        values = dict(payload)
        version = values.pop("reviewVersion", None)
        if not isinstance(version, str) or not version:
            raise HTTPException(422, "Open the incident before editing to obtain its review version.")
        with session.begin():
            incident = session.scalar(select(Incident).where(Incident.id == incident_id).with_for_update())
            if incident is None:
                raise HTTPException(404, "Incident not found.")
            previous_version = incident.updated_at
            if version != previous_version.isoformat() or session.execute(update(Incident).where(
                Incident.id == incident_id, Incident.updated_at == previous_version
            ).values(updated_at=previous_version)).rowcount != 1:
                raise ReviewConflict("stale_target", "Another edit was saved. Compare your draft with the latest record.")
            before = incident_dict(incident, details=True)
            edit_manual_incident(session, incident, values)
            if not record_direct_revision(session, incident, before, actor, "Direct administrator edit"):
                incident.updated_at = previous_version
            result = {**incident_dict(incident, details=True), "reviewVersion": incident.updated_at.isoformat()}
        return result

    @app.get("/api/admin/incidents/{incident_id}/revisions", dependencies=[Depends(require_admin)])
    def get_incident_revisions(incident_id: str, session=Depends(session_dependency)):
        incident = session.get(Incident, incident_id)
        if incident is None:
            raise HTTPException(404, "Incident not found.")
        revisions = session.scalars(
            select(IncidentRevision)
            .where(IncidentRevision.incident_id == incident_id)
            .order_by(IncidentRevision.created_at.desc(), IncidentRevision.id.desc())
        )
        return {"items": [revision_dict(revision) for revision in revisions]}

    @app.get("/api/admin/candidates", dependencies=[Depends(require_reviewer)])
    def list_candidates(status: str = "pending", session=Depends(session_dependency)):
        if status not in {"pending", "approved", "rejected", "all"}:
            raise HTTPException(422, "status must be pending, approved, rejected or all")
        query = select(Candidate).order_by(Candidate.first_seen_at.desc())
        if status != "all":
            query = query.where(Candidate.status == status)
        candidates = list(session.scalars(query))
        return {"items": [candidate_dict(candidate) for candidate in candidates], "meta": {"total": len(candidates)}}

    @app.get("/api/admin/catalogs", dependencies=[Depends(require_reviewer)])
    def workbook_catalogs(session=Depends(session_dependency)):
        from .import_workbook import SOURCE_FIELDS
        from .service import camel_case
        batch = session.scalar(select(ImportBatch).order_by(ImportBatch.created_at.desc(), ImportBatch.id).limit(1))
        catalogs = (batch.metadata_json or {}).get("catalogs", {}) if batch else {}
        return {
            "fields": [{"sourceHeader": header, "key": camel_case(key)} for header, key in SOURCE_FIELDS.items()],
            "catalogs": {key: catalogs.get(key, []) for key in ("countries", "impact_areas", "methods", "victim_types")},
            "sourceName": batch.source_name if batch else None,
            "importBatchId": batch.id if batch else None,
        }

    @app.get("/api/admin/candidates/{candidate_id}", dependencies=[Depends(require_reviewer)])
    def get_candidate(candidate_id: str, session=Depends(session_dependency)):
        candidate = session.get(Candidate, candidate_id)
        if candidate is None:
            raise HTTPException(404, "Candidate not found.")
        return candidate_dict(candidate)

    @app.post(
        "/api/admin/candidates/{candidate_id}/relationship",
        dependencies=[Depends(require_reviewer)],
    )
    def resolve_candidate_relationship(
        candidate_id: str,
        payload: dict = Body(...),
        session=Depends(session_dependency),
    ):
        if payload.get("decision") != "new_incident":
            raise HTTPException(
                422, "The supported decision is new_incident."
            )

        reason = payload.get("reason")
        if (
            not isinstance(reason, str)
            or not reason.strip()
            or len(reason) > 2000
        ):
            raise HTTPException(
                422, "Provide a review reason of 1–2000 characters."
            )

        with session.begin():
            candidate = session.scalar(
                select(Candidate)
                .where(Candidate.id == candidate_id)
                .with_for_update()
            )
            if candidate is None:
                raise HTTPException(404, "Candidate not found.")
            if candidate.status != "pending":
                raise HTTPException(
                    409, "Only pending candidates can be reclassified."
                )

            evidence = dict(candidate.evidence or {})
            history = list(evidence.get("relationshipReviews", []))
            history.append({
                "previousType": candidate.relationship_type,
                "previousRelatedIncidentId": candidate.related_incident_id,
                "previousReason": candidate.relationship_reason,
                "decision": "new_incident",
                "reason": reason.strip(),
            })
            evidence["relationshipReviews"] = history

            changed = session.execute(update(Candidate).where(
                Candidate.id == candidate.id,
                Candidate.status == "pending",
                Candidate.relationship_type == candidate.relationship_type,
                Candidate.related_incident_id == candidate.related_incident_id,
            ).values(
                evidence=evidence,
                relationship_type="new_incident",
                related_incident_id=None,
                relationship_reason=reason.strip(),
            ))
            if changed.rowcount != 1:
                raise HTTPException(409, "The report changed during review. Refresh the queue.")

            result = candidate_dict(candidate)

        return result

    @app.post(
        "/api/admin/candidates/{candidate_id}/apply-update",
        dependencies=[Depends(require_reviewer)],
    )
    def apply_candidate_update(
        candidate_id: str,
        actor=Depends(editor_identity),
        payload: dict = Body(...),
        session=Depends(session_dependency),
    ):
        allowed = {"incidentId", "changes", "reason", "reviewVersion", "confirmation", "independentSourcesConfirmed"}
        if set(payload) - allowed:
            raise HTTPException(422, "Unexpected update request fields.")

        incident_id = payload.get("incidentId")
        version = payload.get("reviewVersion")
        changes = payload.get("changes")

        if (
            not isinstance(incident_id, str)
            or not incident_id.strip()
            or len(incident_id) > 36
        ):
            raise HTTPException(422, "Choose a valid incident ID.")

        if (
            not isinstance(version, str)
            or not version.strip()
            or len(version) > 64
        ):
            raise HTTPException(
                422, "Open the incident to obtain its review version."
            )

        if payload.get("confirmation") != {"incidentId": incident_id, "reviewVersion": version}:
            raise HTTPException(
                422, "Confirm the selected incident and its current version. Reload the page if this control is unavailable."
            )

        if not isinstance(changes, dict) or not changes:
            raise HTTPException(
                422, "Provide the specific changes to apply."
            )

        with session.begin():
            incident = apply_reviewed_incident_update(
                session,
                candidate_id,
                incident_id,
                changes,
                payload.get("reason"),
                expected_updated_at=version, actor=actor,
                independent_sources_confirmed=payload.get("independentSourcesConfirmed"),
            )
            result = incident_dict(incident, details=True)
            result["reviewVersion"] = incident.updated_at.isoformat()

        return result

    @app.post("/api/admin/candidates/{candidate_id}/approve", dependencies=[Depends(require_reviewer)])
    def approve_report(candidate_id: str, actor=Depends(editor_identity), payload: dict = Body(...), session=Depends(session_dependency)):
        with session.begin():
            incident = approve_candidate(session, candidate_id, payload, actor=actor)
            return incident_dict(incident, details=True)

    @app.post("/api/admin/candidates/{candidate_id}/reject", dependencies=[Depends(require_reviewer)])
    def reject_report(candidate_id: str, payload: dict = Body(...), session=Depends(session_dependency)):
        with session.begin():
            candidate = reject_candidate(session, candidate_id, payload.get("reason"), payload.get("notes"))
            return {
                "message": "Candidate rejected successfully",
                "candidate_id": candidate.id,
                "status": candidate.status,
                "reason": candidate.rejection_reason,
                "notes": candidate.rejection_notes,
            }

    @app.get("/api/admin/telegram", dependencies=[Depends(require_admin)])
    def telegram_status(session=Depends(session_dependency)):
        access = access_status(session)
        totals = {"sent": 0, "failed": 0, "retry": 0, "pending": 0, "sending": 0}
        last_sent = None
        for model in (Delivery, CandidateDelivery):
            for state, count, latest in session.execute(
                select(model.status, func.count(), func.max(model.sent_at)).group_by(model.status)
            ):
                if state in totals:
                    totals[state] += count
                if state == "sent" and latest and (last_sent is None or latest > last_sent):
                    last_sent = latest
        return {"configured": bool(settings.telegram_bot_token),
                "deliveryEnabled": bool(settings.enable_workers and settings.telegram_bot_token),
                "messageFormat": settings.telegram_message_format,
                "pollingEnabled": bool(settings.enable_workers and settings.enable_telegram_polling and settings.telegram_bot_token),
                "access": access,
                "testChatConfigured": bool(settings.telegram_chat_id),
                "reviewConfigured": bool(settings.enable_workers and settings.telegram_review_enabled),
                "reviewListedUsers": settings.telegram_review_listed_users,
                "activeSubscribers": len(access["subscribedChatIds"]),
                "pendingDeliveries": totals["pending"] + totals["retry"] + totals["sending"],
                "deliveryHistory": {"sent": totals["sent"], "failed": totals["failed"],
                                    "retry": totals["retry"], "lastSentAt": iso(last_sent)}}

    @app.get("/api/admin/telegram/missed-events", dependencies=[Depends(require_admin)])
    def list_missed_events(limit: int = Query(20, ge=1, le=100),
                           offset: int = Query(0, ge=0),
                           session=Depends(session_dependency)):
        # This is deliberately a read-only view of unverified submissions. Do
        # not expose sender IDs, resolve URLs, or create research/alert events.
        statement = select(TelegramMissedEvent).order_by(
            TelegramMissedEvent.created_at.desc(), TelegramMissedEvent.update_id.desc()
        ).offset(offset).limit(limit)
        rows = session.scalars(statement).all()
        total = session.scalar(select(func.count()).select_from(TelegramMissedEvent))
        return {"items": [{"id": str(row.update_id), "sourceUrl": row.source_url,
                           "submittedAt": iso(row.created_at)} for row in rows],
                "total": total, "limit": limit, "offset": offset}

    @app.put("/api/admin/telegram/access", dependencies=[Depends(require_admin)])
    def update_telegram_access(payload: AccessPolicy, confirmEditors: bool = False, session=Depends(session_dependency)):
        try:
            with session.begin():
                if settings.telegram_review_listed_users and not confirmEditors:
                    current = access_status(session)
                    if current["revision"] != payload.revision:
                        raise StalePolicy
                    if set(payload.allowedUserIds) - set(current["allowedUserIds"]):
                        raise HTTPException(422, "Confirm publishing rights for each new editor before saving.")
                return save_access(session, payload)
        except StalePolicy:
            raise HTTPException(409, "Telegram access changed. Reload the current list and review your changes.")

    @app.post("/api/admin/telegram/check", dependencies=[Depends(require_admin)])
    def check_telegram_connection():
        from .workers import TelegramClient
        if not settings.telegram_bot_token:
            raise HTTPException(409, "Set the Telegram bot token on the server first.")
        result = TelegramClient(settings.telegram_bot_token).check_connection()
        if result is None:
            raise HTTPException(502, "Could not verify the bot and webhook status with Telegram.")
        return result

    @app.post("/api/admin/telegram/test", dependencies=[Depends(require_admin)])
    def test_telegram_connection():
        from uuid import uuid4
        from .workers import TelegramClient, claim_lease
        if not settings.telegram_bot_token or not settings.telegram_chat_id:
            raise HTTPException(409, "Set the Telegram bot token and test chat ID on the server first.")
        if not claim_lease(factory, "telegram_test_cooldown", str(uuid4()), seconds=60):
            raise HTTPException(429, "Wait one minute before sending another test notification.")
        result = TelegramClient(settings.telegram_bot_token).send(settings.telegram_chat_id,
            "MCAD test notification: Telegram is connected. This test did not run an AI search or publish an incident.")
        if not result.ok:
            raise HTTPException(502, "Telegram did not accept the test. Check the configured chat and bot access.")
        return {"ok": True, "messageId": result.message_id}

    @app.get("/api/admin/ai-monitor", dependencies=[Depends(require_admin)])
    def ai_monitor_status():
        from .ai_monitor import get_monitor_status
        return get_monitor_status(factory, settings)

    @app.patch("/api/admin/ai-monitor", dependencies=[Depends(require_admin)])
    def configure_ai_monitor(payload: dict = Body(...)):
        from .ai_monitor import AIUnavailable, update_monitor_settings
        try:
            return update_monitor_settings(factory, settings, payload)
        except AIUnavailable as error:
            raise HTTPException(409, str(error)) from None

    @app.post("/api/admin/ai-monitor/runs", dependencies=[Depends(require_admin)],
              responses={202: {"description": "Manual search reserved for background processing."}})
    def request_ai_run(background_tasks: BackgroundTasks, background: bool = False):
        from .ai_monitor import AIUnavailable, _claim, run_monitor_once
        try:
            if background:
                # Reserve the quota slot and lease before acknowledging the request.
                claim = _claim(factory, settings, "manual")
                background_tasks.add_task(run_monitor_once, factory, settings, trigger="manual", _claimed=claim)
                return JSONResponse(status_code=202, content={"id": claim[0], "status": "running"})
            # A sync FastAPI endpoint runs in its thread pool. Merely reading or
            # saving settings never calls this entry point or the Responses API.
            return run_monitor_once(factory, settings, trigger="manual")
        except AIUnavailable as error:
            raise HTTPException(409, str(error)) from None

    @app.post("/api/admin/import-workbook", dependencies=[Depends(require_admin)])
    async def import_workbook_file(request: Request, actor=Depends(editor_identity)):
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type not in {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream"}:
            raise HTTPException(415, "Upload the raw XLSX file with its spreadsheet content type.")
        maximum = 10 * 1024 * 1024
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > maximum:
                    raise HTTPException(413, "The workbook must be at most 10 MiB.")
            except ValueError:
                raise HTTPException(400, "Invalid Content-Length header.") from None
        with TemporaryDirectory(prefix="mcad-import-") as directory:
            workbook = Path(directory) / "MCAD.xlsx"
            size = 0
            with workbook.open("wb") as handle:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > maximum:
                        raise HTTPException(413, "The workbook must be at most 10 MiB.")
                    handle.write(chunk)
            if size == 0:
                raise HTTPException(400, "The uploaded workbook is empty.")
            from .import_workbook import import_workbook
            try:
                summary = await run_in_threadpool(import_workbook, workbook, session_factory=factory, actor=actor)
            except (ValueError, OSError, KeyError, BadZipFile, LargeZipFile, ParseError, InvalidFileException):
                raise HTTPException(422, "The workbook could not be imported. Check its Database and Lists sheets and source columns.") from None
        fields = ["source_rows", "accepted_rows", "quarantined_rows", "mapped_rows", "unmapped_rows", "created_records", "existing_records", "reused_batch", "notification_events_created"]
        from .service import camel_case
        return {camel_case(field): summary.get(field) for field in fields}

    from .prompt_learning import learning_router
    app.include_router(learning_router(factory, settings, require_admin))

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "API route not found.")
        static_root = settings.static_dir.resolve()
        target = (static_root / path).resolve()
        if not target.is_relative_to(static_root):
            raise HTTPException(404, "File not found.")
        if target.is_file():
            # Windows registry MIME mappings can label JavaScript as text/plain.
            # Set the types required by browsers without changing global mappings.
            media_types = {".js": "application/javascript", ".mjs": "application/javascript",
                           ".css": "text/css", ".html": "text/html"}
            return FileResponse(target, media_type=media_types.get(target.suffix.lower()))
        index = static_root / "index.html"
        if index.is_file() and (not path or "." not in path.rsplit("/", 1)[-1]):
            return FileResponse(index, media_type="text/html", headers={"Cache-Control": "no-cache"})
        raise HTTPException(404, "Frontend build not found.")

    return app


app = create_app()
