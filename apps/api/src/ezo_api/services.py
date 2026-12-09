"""Application service container, built once at startup."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from ezo_api.academic.scholar import OpenAlexClient, ScholarSearch
from ezo_api.agents.registry import AgentRegistry
from ezo_api.apis.core import ApiHub
from ezo_api.apis.tool import api_tools, build_hub
from ezo_api.artifacts.service import ArtifactService
from ezo_api.auth.local import LocalOwnerAuth
from ezo_api.core.ezo_core import EzoCore
from ezo_api.db.session import Database
from ezo_api.documents.ocr import OCRProvider, build_ocr_provider
from ezo_api.documents.office_convert import OfficeConverter, build_office_converter
from ezo_api.knowledge.embeddings.service import EmbeddingService
from ezo_api.knowledge.fetch import SafeFetcher
from ezo_api.knowledge.ingestion.runner import IngestionRunner
from ezo_api.knowledge.ingestion.service import KnowledgeService
from ezo_api.knowledge.retrieval.rerank import build_reranker
from ezo_api.knowledge.retrieval.retriever import Retriever
from ezo_api.knowledge.vectorstores import VectorStoreResolver
from ezo_api.learning.service import LearningRunner, LearningService
from ezo_api.mail import Mailer
from ezo_api.memory.service import MemoryIndex
from ezo_api.official.sync import OfficialSyncService
from ezo_api.personality.profile import PersonalityProfile, load_personality
from ezo_api.providers.base import ModelProvider
from ezo_api.providers.offline import OfflineProvider
from ezo_api.providers.registry import build_providers
from ezo_api.providers.router import ModelRouter, load_routing_config
from ezo_api.security.rate_limit import SlidingWindowRateLimiter
from ezo_api.settings import Settings
from ezo_api.storage import build_storage
from ezo_api.storage.base import StorageProvider
from ezo_api.story.service import StoryService
from ezo_api.tools.convert_tools import (
    ExtractTablesTool,
    OcrExportTool,
    OfficePdfTool,
    SheetOpsTool,
)
from ezo_api.tools.document_tools import (
    CreateDocumentTool,
    CreatePresentationTool,
    CreateSpreadsheetTool,
    LayoutPdfTool,
    ReadDocumentTool,
)
from ezo_api.tools.ocr_tools import OcrTool
from ezo_api.tools.official_tools import OfficialSearchTool, VerifyOfficialDocumentTool
from ezo_api.tools.pdf_tools import PdfTool
from ezo_api.tools.percentage import PercentageTool
from ezo_api.tools.registry import ToolRegistry
from ezo_api.tools.research_tools import KnowledgeSearchTool, WebFetchTool, WebSearchTool
from ezo_api.tools.visual_tools import CreateGraphicTool, EditImageTool, GenerateImageTool
from ezo_api.tools.web_search import WebSearchProvider, build_web_search
from ezo_api.visual.service import VisualService, build_visual_service
from ezo_api.voice.realtime import RealtimeService, build_realtime_service
from ezo_api.voice.service import VoiceService, build_voice_service


class ConfigurationError(RuntimeError):
    """Startup configuration problem with a human-readable explanation."""


@dataclass(slots=True)
class Services:
    settings: Settings
    db: Database
    auth: LocalOwnerAuth
    router: ModelRouter
    personality: PersonalityProfile
    agents: AgentRegistry
    core: EzoCore
    rate_limiter: SlidingWindowRateLimiter
    daily_limiter: SlidingWindowRateLimiter
    storage: StorageProvider
    embeddings: EmbeddingService
    vectors: VectorStoreResolver
    fetcher: SafeFetcher
    knowledge: KnowledgeService
    ingestion: IngestionRunner
    retriever: Retriever
    web_search: WebSearchProvider | None
    tools: ToolRegistry
    memory_index: MemoryIndex
    voice: VoiceService
    realtime: RealtimeService
    artifacts: ArtifactService
    stories: StoryService
    visual: VisualService
    official: OfficialSyncService
    ocr: OCRProvider
    office: OfficeConverter | None
    scholar: ScholarSearch | None = None
    learning: LearningRunner | None = None
    # Delivery clients for district warnings; None = built from settings when sending.
    # Tests inject fakes here.
    district_telegram: Any = None
    district_sms: Any = None
    apis: ApiHub | None = None
    """Public data APIs (exchange rates, weather, statistics, papers, ...)."""
    mailer: Mailer | None = None
    """Account emails (sign-up confirmation, password reset); built from settings when None.
    Tests inject a fake here."""

    def mail(self) -> Mailer:
        if self.mailer is None:
            self.mailer = Mailer(self.settings)
        return self.mailer


def build_services(
    settings: Settings,
    providers: dict[str, ModelProvider] | None = None,
    web_search: WebSearchProvider | Literal["auto"] | None = "auto",
    fetcher: SafeFetcher | None = None,
    voice: VoiceService | None = None,
    realtime: RealtimeService | None = None,
    visual: VisualService | None = None,
    ocr: OCRProvider | None = None,
    office: OfficeConverter | Literal["auto"] | None = "auto",
    scholar: ScholarSearch | Literal["auto"] | None = "auto",
    storage: StorageProvider | None = None,
) -> Services:
    """Wire everything together. Tests can inject providers, web search, fetcher, voice and
    image providers."""
    if settings.auth_mode == "token" and settings.api_token is None:
        raise ConfigurationError(
            "EZO_AUTH_MODE=token requires EZO_API_TOKEN to be set in .env (any long random string)."
        )
    # A copied secret often ends with a newline; the header value is stripped too.
    token = settings.api_token.get_secret_value().strip() if settings.api_token else None

    routing = load_routing_config(settings.models_config_path)
    personality = load_personality(settings.personality_config_path)
    model_providers = providers if providers is not None else build_providers(settings)
    router = ModelRouter(
        routing,
        model_providers,
        OfflineProvider(
            chunk_delay_seconds=0.02 if settings.environment != "test" else 0.0,
            free_beta=settings.deployment_profile == "free-beta",
        ),
        preferred_provider=settings.preferred_provider,
    )
    agents = AgentRegistry()
    core = EzoCore(
        router=router,
        agents=agents,
        personality=personality,
        timezone=settings.timezone,
        context_message_limit=settings.context_message_limit,
        context_char_budget=settings.context_char_budget,
        max_output_tokens=routing.max_output_tokens,
    )
    db = Database(settings.database_url, small_pool=settings.deployment_profile != "full")
    storage = storage or build_storage(settings)
    embeddings = EmbeddingService(routing.embeddings, model_providers)
    vectors = VectorStoreResolver(settings.vector_store)
    safe_fetcher = fetcher or SafeFetcher(settings.fetch_allow_private_networks)
    ocr_provider = ocr or build_ocr_provider(
        settings.ocr_provider,
        settings.tesseract_cmd,
        settings.ocr_languages,
        timeout_seconds=settings.ocr_timeout_seconds,
        max_pages=settings.ocr_max_pages,
    )
    knowledge = KnowledgeService(
        storage, embeddings, vectors, safe_fetcher, settings.max_upload_bytes, ocr=ocr_provider
    )
    if web_search == "auto":
        web_search = build_web_search(
            settings.web_search_provider,
            settings.tavily_api_key.get_secret_value() if settings.tavily_api_key else None,
            settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None,
            settings.web_search_model,
            settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None,
            settings.web_search_gemini_model,
            fallback=settings.web_search_fallback,
            contact=settings.api_contact,
        )
    memory_index = MemoryIndex(embeddings, vectors)
    services = Services(
        settings=settings,
        db=db,
        auth=LocalOwnerAuth(settings.owner_email, settings.owner_name, token),
        router=router,
        personality=personality,
        agents=agents,
        core=core,
        rate_limiter=SlidingWindowRateLimiter(),
        daily_limiter=SlidingWindowRateLimiter(window_seconds=86_400),
        storage=storage,
        embeddings=embeddings,
        vectors=vectors,
        fetcher=safe_fetcher,
        knowledge=knowledge,
        ingestion=IngestionRunner(knowledge, db.sessionmaker, settings.ingestion_mode),
        retriever=Retriever(embeddings, vectors, build_reranker(settings)),
        web_search=web_search,
        tools=ToolRegistry(
            [
                PercentageTool(),
                KnowledgeSearchTool(),
                WebSearchTool(),
                WebFetchTool(),
                ReadDocumentTool(),
                LayoutPdfTool(),
                CreateDocumentTool(),
                CreateSpreadsheetTool(),
                CreatePresentationTool(),
                GenerateImageTool(),
                EditImageTool(),
                CreateGraphicTool(),
                OfficialSearchTool(),
                PdfTool(),
                OcrTool(),
                OcrExportTool(),
                ExtractTablesTool(),
                SheetOpsTool(),
                OfficePdfTool(),
                VerifyOfficialDocumentTool(),
                *api_tools(),
            ]
        ),
        memory_index=memory_index,
        voice=voice or build_voice_service(settings),
        realtime=realtime or build_realtime_service(settings),
        artifacts=ArtifactService(storage),
        stories=StoryService(),
        visual=visual or build_visual_service(settings),
        official=OfficialSyncService(settings, knowledge, safe_fetcher, storage),
        ocr=ocr_provider,
        office=build_office_converter(
            settings.office_converter, settings.soffice_cmd, settings.office_convert_timeout_seconds
        )
        if office == "auto"
        else office,
        scholar=(
            OpenAlexClient(safe_fetcher, settings.openalex_mailto)
            if settings.scholar_provider == "openalex"
            else None
        )
        if scholar == "auto"
        else scholar,
        learning=LearningRunner(
            LearningService(
                knowledge,
                safe_fetcher,
                db.sessionmaker,
                github_token=settings.github_token.get_secret_value()
                if settings.github_token
                else None,
                enabled=settings.learning_enabled,
            ),
            settings.ingestion_mode,
        ),
    )
    services.apis = build_hub(settings, getattr(safe_fetcher, "_transport", None))
    if settings.deployment_profile == "free-beta":
        if model_providers:
            raise ConfigurationError("Free beta requires offline mode without model providers.")
        services.tools = ToolRegistry()
        services.apis = None
    core.services = services
    core.memory_index = memory_index
    return services
