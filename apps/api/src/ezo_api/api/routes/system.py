"""Health, status, current user, preferences and debug traces."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select, text

from ezo_api import __version__
from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.api.serializers import user_out
from ezo_api.db.models import AgentRun, User
from ezo_api.documents.ilovepdf import ILovePdfError, client_from_settings
from ezo_api.documents.isolation import native_fixtures_allowed
from ezo_api.knowledge.retrieval.rerank import describe_reranker
from ezo_api.maturity import FEATURES
from ezo_api.memory.consent import apply_consent_change
from ezo_api.providers.registry import KNOWN_PROVIDERS, key_warnings
from ezo_api.schemas.api import (
    AgentInfo,
    AgentRunOut,
    FeatureInfo,
    ImageProviderInfo,
    Preferences,
    PreferencesUpdate,
    ProviderStatus,
    SystemStatus,
    UserOut,
)
from ezo_api.security.audit import audit
from ezo_api.tools.web_search import ChainWebSearch, WebSearchError, search_providers

logger = logging.getLogger(__name__)
# The health probe is public and never rate limited (a busy limiter must not make the
# hosting platform restart a healthy service); every other route is limited.
router = APIRouter(prefix="/api", tags=["system"])
limited = [Depends(rate_limit("default"))]


@router.get("/health")
async def health(response: Response, services: ServicesDep, session: SessionDep) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        logger.error("Database health check failed")
        database = "unreachable"
        response.status_code = 503
    result = {"status": "ok" if database == "ok" else "degraded", "database": database}
    if services.settings.environment != "production":
        result["version"] = __version__  # public probe: no version on the Internet
    return result


@router.get("/status", dependencies=limited)
async def status(services: ServicesDep, session: SessionDep, _: CurrentUser) -> SystemStatus:
    router_ = services.router
    warnings = key_warnings(services.settings)
    providers = [
        ProviderStatus(
            name=name,
            display_name=display,
            configured=name in router_.providers,
            capabilities=sorted(router_.providers[name].capabilities)
            if name in router_.providers
            else [],
            key_warning=warnings.get(name) if name in router_.providers else None,
            last_result=router_.health.get(name),
        )
        for name, display in KNOWN_PROVIDERS.items()
    ]
    profile = services.personality
    from ezo_api.free_beta import DISABLED

    return SystemStatus(
        deployment_profile=services.settings.deployment_profile,
        auth_mode=services.settings.auth_mode,
        disabled_capabilities=DISABLED
        if services.settings.deployment_profile == "free-beta"
        else [],
        version=__version__,
        environment=services.settings.environment,
        database="sqlite" if services.settings.is_sqlite else "postgresql",
        offline_mode=router_.is_offline,
        providers=providers,
        routing=router_.describe(),
        image_providers=[
            ImageProviderInfo(name=str(i["name"]), model=str(i["model"]), edit=bool(i["edit"]))
            for i in services.visual.describe()
        ],
        ocr=services.ocr.status(),
        office_converter=services.office.status()
        if services.office
        else {
            "available": False,
            "reason": "LibreOffice is not installed (or EZO_OFFICE_CONVERTER=none).",
        },
        reranker=describe_reranker(services.settings),
        agents=[
            AgentInfo(
                key=spec.key,
                names=spec.names,
                description=spec.description,
                available=spec.available
                and (services.settings.deployment_profile != "free-beta" or spec.key == "general"),
                maturity=spec.maturity,
                phase=spec.phase,
            )
            for spec in services.agents.catalog()
        ],
        features=[
            FeatureInfo(key=f.key, name=f.name, phase=f.phase, maturity=f.maturity, note=f.note)
            for f in FEATURES
        ],
        personality={
            "name": profile.name,
            "tagline": profile.tagline,
            "traits": list(profile.traits),
            "humor": profile.humor,
            "modes": {k: v.label for k, v in profile.modes.items()},
        },
        debug_traces=services.settings.expose_debug_traces,
    )


@router.post("/status/providers/test", dependencies=[Depends(rate_limit("chat"))])
async def test_providers(
    services: ServicesDep, session: SessionDep, user: CurrentUser
) -> dict[str, object]:
    """The owner's "test keys" button: one tiny real request per configured provider.

    Costs a few tokens each, so only the installation owner (or Super Admin) may run it.
    Results are kinds such as "ok" or "auth"; nothing about a key is returned.
    """
    _require_owner(services, user, "test provider keys")
    router_ = services.router
    warnings = key_warnings(services.settings)
    results = []
    for name in sorted(router_.providers):
        result = await router_.probe(name)
        audit(session, user.id, "provider.key_test", "provider", name, {"result": result})
        results.append(
            {
                "name": name,
                "display_name": KNOWN_PROVIDERS.get(name, name),
                "result": result,
                "key_warning": warnings.get(name),
            }
        )
    await session.commit()
    return {"offline": router_.is_offline, "providers": results}


def _require_owner(services: ServicesDep, user: User, what: str) -> None:
    from ezo_api.account.entitlements import unlimited

    if not unlimited(user, services.settings.owner_email):
        raise HTTPException(
            status_code=403,
            detail={"code": "forbidden", "message": f"Only the owner can {what}."},
        )


# A neutral, public query: no user data ever goes into a diagnostic search.
WEB_SEARCH_PROBE_QUERY = "Navoiy viloyati"
WEB_SEARCH_PROBE_PER_DAY = 10
_PROBE_STATUS = {
    "ok": "tested",
    "no_results": "degraded",
    "auth": "rejected",
    "quota": "quota",
}


@router.get("/status/web-search", dependencies=limited)
async def web_search_status(services: ServicesDep, user: CurrentUser) -> dict[str, object]:
    """Which web search providers are configured, in which order, and how they did in this
    process (cooldown after a rejected key or used-up quota). Calls no provider (free);
    owner only. Key values are never returned, only whether each setting is set."""
    _require_owner(services, user, "see web search diagnostics")
    settings = services.settings
    provider = services.web_search
    if isinstance(provider, ChainWebSearch):
        chain = provider.describe()
    else:
        chain = [
            {"name": p.name, "encyclopedic": p.encyclopedic, "cooling_down": False}
            for p in search_providers(provider)
        ]
    return {
        "provider_setting": settings.web_search_provider,
        "fallback_setting": settings.web_search_fallback,
        "keys_set": {
            "TAVILY_API_KEY": settings.tavily_api_key is not None,
            "ANTHROPIC_API_KEY": settings.anthropic_api_key is not None,
            "GEMINI_API_KEY": settings.gemini_api_key is not None,
        },
        "chain": chain,
        "general_web_configured": any(not p.encyclopedic for p in search_providers(provider)),
        "lexuz_enabled": "lexuz" in settings.official_sources,
        "limits": {
            "mode": settings.research_mode,
            "max_seconds": settings.research_max_seconds,
            "max_queries": settings.research_max_queries,
            "max_pages": settings.research_max_pages,
        },
        "probe": "not run: POST /api/status/web-search/test runs one real, paid query per provider",
    }


@router.post("/status/web-search/test", dependencies=[Depends(rate_limit("chat"))])
async def test_web_search(
    services: ServicesDep, session: SessionDep, user: CurrentUser
) -> dict[str, object]:
    """The owner's explicit web search test: ONE real query per configured provider.

    Paid providers (Tavily, Claude, Gemini) charge for it, so it is a separate POST, owner
    only, and limited to a few runs a day. The query is a fixed public phrase.
    Status per provider: tested / rejected / quota / degraded (with the error kind).
    """
    _require_owner(services, user, "test web search providers")
    services.daily_limiter.check(f"web-search-test:{user.id}", WEB_SEARCH_PROBE_PER_DAY)
    rows: list[dict[str, object]] = []
    for provider in search_providers(services.web_search):
        try:
            results = await provider.search(WEB_SEARCH_PROBE_QUERY, 1, False)
            outcome = "ok" if results else "no_results"
            message = ""
        except WebSearchError as exc:
            outcome, message = exc.kind, exc.message
        status = _PROBE_STATUS.get(outcome, "degraded")
        audit(
            session,
            user.id,
            "web_search.provider_test",
            "web_search",
            provider.name,
            {"outcome": outcome},
        )
        rows.append(
            {
                "name": provider.name,
                "status": status,
                "outcome": outcome,
                "message": message[:200],
                "paid": not provider.encyclopedic,
            }
        )
    await session.commit()
    return {"query": WEB_SEARCH_PROBE_QUERY, "providers": rows, "configured": bool(rows)}


DOCUMENT_READER_PROBE_PER_DAY = 10


@router.get("/status/documents", dependencies=limited)
async def documents_status(services: ServicesDep, user: CurrentUser) -> dict[str, object]:
    """Who reads PDF/Office/image uploads here: Optimus's isolated worker, iLovePDF, or nobody.
    Calls nothing (free); owner only. Only whether each key is set, never its value."""
    _require_owner(services, user, "see document reader diagnostics")
    settings = services.settings
    reader = (
        "local"
        if native_fixtures_allowed()
        else "worker"
        if settings.document_worker
        else "ilovepdf"
        if client_from_settings(settings) is not None
        else "none"
    )
    return {
        "reader": reader,
        "keys_set": {
            "EZO_ILOVEPDF_PUBLIC_KEY": settings.ilovepdf_public_key is not None,
            "EZO_ILOVEPDF_SECRET_KEY": settings.ilovepdf_secret_key is not None,
        },
        "probe": "not run: POST /api/status/documents/test starts one iLovePDF task "
        "(no file is uploaded or processed)",
    }


@router.post("/status/documents/test", dependencies=[Depends(rate_limit("chat"))])
async def test_documents(
    services: ServicesDep, session: SessionDep, user: CurrentUser
) -> dict[str, object]:
    """The owner's explicit iLovePDF key test: ONE real request that starts a task.

    No file is uploaded or processed. Result: ok / auth / quota / rate_limited /
    unavailable / timeout, and the account's remaining file credits when iLovePDF says."""
    _require_owner(services, user, "test the document reader")
    services.daily_limiter.check(f"ilovepdf-test:{user.id}", DOCUMENT_READER_PROBE_PER_DAY)
    client = client_from_settings(services.settings)
    if client is None:
        return {"configured": False, "status": "not_configured", "message": ""}
    remaining: int | None = None
    try:
        remaining = await client.check()
        outcome, message = "ok", ""
    except ILovePdfError as exc:
        outcome, message = exc.code, exc.message
    audit(session, user.id, "documents.reader_test", "ilovepdf", "ilovepdf", {"outcome": outcome})
    await session.commit()
    return {
        "configured": True,
        "status": outcome,
        "message": message[:200],
        "remaining_files": remaining,
    }


@router.get("/me", dependencies=limited)
async def me(user: CurrentUser) -> UserOut:
    return user_out(user)


@router.patch("/me/preferences", dependencies=limited)
async def update_preferences(
    body: PreferencesUpdate, session: SessionDep, current: CurrentUser, services: ServicesDep
) -> UserOut:
    user = await session.get(User, current.id)
    if user is None:
        raise HTTPException(401, detail="User not found.")
    if services.settings.deployment_profile == "free-beta" and body.auto_memory:
        raise HTTPException(409, detail="Automatic memory capture is disabled in free beta.")
    current_prefs = Preferences.model_validate(user.preferences or {}).model_dump()
    merged = apply_consent_change(
        current_prefs, body.model_dump(exclude_unset=True, exclude_none=True)
    )
    # Server-owned keys (voice profile, position) are not user-editable settings: keep them.
    kept = {k: v for k, v in (user.preferences or {}).items() if k not in Preferences.model_fields}
    user.preferences = {**kept, **Preferences.model_validate(merged).model_dump()}
    audit(
        session,
        user.id,
        "preferences.update",
        "user",
        user.id,
        {"fields": sorted(body.model_fields_set)},
    )
    await session.commit()
    return user_out(user)


def _require_debug(services: ServicesDep) -> None:
    if not services.settings.expose_debug_traces:
        raise HTTPException(404, detail="Debug traces are disabled (EZO_DEBUG_TRACES=false).")


@router.get("/agent-runs", dependencies=[*limited, Depends(_require_debug)])
async def list_runs(
    session: SessionDep,
    user: CurrentUser,
    conversation_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[AgentRunOut]:
    query = select(AgentRun).where(AgentRun.user_id == user.id)
    if conversation_id:
        query = query.where(AgentRun.conversation_id == conversation_id)
    query = query.order_by(AgentRun.created_at.desc()).limit(limit)
    return [AgentRunOut.model_validate(r) for r in (await session.scalars(query)).all()]


@router.get("/agent-runs/{run_id}", dependencies=[*limited, Depends(_require_debug)])
async def get_run(run_id: uuid.UUID, session: SessionDep, user: CurrentUser) -> AgentRunOut:
    run = await session.get(AgentRun, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(404, detail="Run not found.")
    return AgentRunOut.model_validate(run)
