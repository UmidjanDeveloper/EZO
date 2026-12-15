"""ORM models. Importing this package registers every table on `Base.metadata`."""

from ezo_api.db.models.artifacts import (
    Artifact,
    ArtifactVersion,
    StoryAsset,
    StoryNarration,
    StoryProject,
    StoryScene,
    StoryTimeline,
)
from ezo_api.db.models.career import CareerProfile
from ezo_api.db.models.chancery import Appeal, GovTask, Meeting
from ezo_api.db.models.conversation import Conversation, Message
from ezo_api.db.models.decisions import Decision, DecisionWatch
from ezo_api.db.models.dispatch import Dispatch, DispatchDelivery
from ezo_api.db.models.district import (
    DistrictAssignment,
    DistrictMember,
    DistrictNotice,
    DistrictProgress,
    DistrictProject,
)
from ezo_api.db.models.document_jobs import DocumentJob, DocumentJobPublication
from ezo_api.db.models.jarvis import (
    JarvisAuthorization,
    JarvisDevice,
    JarvisTask,
    JarvisTaskStep,
    TelegramInboxMessage,
    TelegramInvite,
    TelegramRecipient,
)
from ezo_api.db.models.knowledge import (
    DocumentRevision,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
    LongDocPart,
    OcrPage,
    VectorEntry,
)
from ezo_api.db.models.learning import (
    KnowledgeLibrary,
    LearnedSource,
    SourceRefreshBlob,
    SourceRefreshPolicy,
    SourceRefreshRun,
)
from ezo_api.db.models.memory import Memory
from ezo_api.db.models.missions import ResearchMission
from ezo_api.db.models.observability import (
    AgentRun,
    AuditLog,
    EvalRun,
    RuntimeChange,
    ToolCall,
)
from ezo_api.db.models.official import LegalDocument, LegalRevision, OfficialSyncRun
from ezo_api.db.models.organization import OrganizationAsset, OrganizationProfile
from ezo_api.db.models.personal import PersonalGoal
from ezo_api.db.models.project import Project
from ezo_api.db.models.schedule import ScheduledJob, ScheduledRun
from ezo_api.db.models.skills import Skill, SkillRun
from ezo_api.db.models.student import StudentRawRevision
from ezo_api.db.models.study import StudentLearningPath, StudyCard, StudyReview
from ezo_api.db.models.translation import GlossaryTerm
from ezo_api.db.models.twin import AreaFeature, AreaObservation
from ezo_api.db.models.user import (
    EmailCode,
    StepUpGrant,
    UsageEvent,
    User,
    UserAvatar,
    UserInvite,
    UserToken,
)

__all__ = [
    "AgentRun",
    "Appeal",
    "AreaFeature",
    "AreaObservation",
    "Artifact",
    "ArtifactVersion",
    "AuditLog",
    "CareerProfile",
    "Conversation",
    "Decision",
    "DecisionWatch",
    "Dispatch",
    "DispatchDelivery",
    "DistrictAssignment",
    "DistrictMember",
    "DistrictNotice",
    "DistrictProgress",
    "DistrictProject",
    "DocumentJob",
    "DocumentJobPublication",
    "DocumentRevision",
    "EmailCode",
    "EvalRun",
    "GlossaryTerm",
    "GovTask",
    "JarvisAuthorization",
    "JarvisDevice",
    "JarvisTask",
    "JarvisTaskStep",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "KnowledgeLibrary",
    "KnowledgeSource",
    "LearnedSource",
    "LegalDocument",
    "LegalRevision",
    "LongDocPart",
    "Meeting",
    "Memory",
    "Message",
    "OcrPage",
    "OfficialSyncRun",
    "OrganizationAsset",
    "OrganizationProfile",
    "PersonalGoal",
    "Project",
    "ResearchMission",
    "RuntimeChange",
    "ScheduledJob",
    "ScheduledRun",
    "Skill",
    "SkillRun",
    "SourceRefreshBlob",
    "SourceRefreshPolicy",
    "SourceRefreshRun",
    "StepUpGrant",
    "StoryAsset",
    "StoryNarration",
    "StoryProject",
    "StoryScene",
    "StoryTimeline",
    "StudentLearningPath",
    "StudentRawRevision",
    "StudyCard",
    "StudyReview",
    "TelegramInboxMessage",
    "TelegramInvite",
    "TelegramRecipient",
    "ToolCall",
    "UsageEvent",
    "User",
    "UserAvatar",
    "UserInvite",
    "UserToken",
    "VectorEntry",
]
