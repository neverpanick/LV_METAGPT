import datetime
from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    requirement = Column(Text, nullable=False)
    status = Column(String(50), default="pending")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    output_path = Column(String(500), nullable=True)
    plan_data = Column(Text, nullable=True)
    code_data = Column(Text, nullable=True)
    screen_paths = Column(Text, nullable=True)

    # Day 7 — platform selection
    platform = Column(String(40), default="web")
    tech_stack = Column(String(60), default="nextjs_react")
    sub_options = Column(Text, default="{}")
    app_id = Column(String(120), default="")
    version_name = Column(String(40), default="1.0.0")
    version_code = Column(Integer, default=1)
    backend_language = Column(String(40), default="python")
    frontend_language = Column(String(40), default="typescript")
    completed_at = Column(DateTime, nullable=True)

    # Day 10 — mobile build pipeline
    build_data = Column(Text, nullable=True)      # assembled build results JSON
    build_status = Column(String(40), default="")  # "", building, done, failed


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, nullable=False, index=True)
    agent_role = Column(String(100), nullable=False)
    agent_name = Column(String(100), default="")
    message = Column(Text, nullable=False)
    msg_type = Column(String(50), default="message")
    msg_data = Column(Text, default="{}")
    color = Column(String(50), default="gray")
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)


class ScreenSummary(Base):
    __tablename__ = "screen_summaries"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, nullable=False, index=True)
    screen_number = Column(Integer, nullable=False)
    screen_name = Column(String(200), default="")
    image_path = Column(String(500), default="")
    summary_json = Column(Text, default="{}")
    confirmed = Column(Boolean, default=False)
    correction = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)


class AppUnderstandingModel(Base):
    __tablename__ = "app_understanding"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, unique=True, nullable=False, index=True)
    document_json = Column(Text, default="{}")
    questions_json = Column(Text, default="[]")
    answers_json = Column(Text, default="{}")
    confirmed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)


class ProjectFlowchart(Base):
    __tablename__ = "project_flowcharts"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, unique=True, nullable=False, index=True)
    mermaid_code = Column(Text, default="")
    confirmed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)


class AgentSkill(Base):
    __tablename__ = "agent_skills"

    id = Column(Integer, primary_key=True, index=True)
    agent_name = Column(String(100), unique=True, nullable=False, index=True)
    display_name = Column(String(100), nullable=False)
    color = Column(String(50), default="gray")
    system_prompt = Column(Text, nullable=False)
    skills = Column(Text, nullable=False, default="[]")
    custom_instructions = Column(Text, default="")
    tone = Column(String(50), default="professional")
    is_default = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)


class AppSettings(Base):
    """Singleton row (id = 1) holding all user-configurable settings."""
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True)

    # API
    anthropic_api_key = Column(Text, default="")
    default_model = Column(String(80), default="claude-sonnet-4-6")
    max_tokens_per_agent = Column(Integer, default=2048)

    # Build defaults
    default_platform = Column(String(40), default="web")
    default_backend = Column(String(40), default="python")
    default_frontend = Column(String(40), default="typescript")
    flutter_sdk_path = Column(String(500), default="")
    android_sdk_path = Column(String(500), default="")
    default_app_id_prefix = Column(String(120), default="com.yourcompany")

    # Preferences
    theme = Column(String(20), default="system")
    conversation_speed = Column(String(20), default="natural")
    auto_approve_brainstorm = Column(Boolean, default=False)
    max_bug_fix_iterations = Column(Integer, default=2)
    notification_sound = Column(Boolean, default=True)
    save_conversation_history = Column(Boolean, default=True)
    auto_save_interval_secs = Column(Integer, default=60)

    updated_at = Column(DateTime, default=datetime.datetime.utcnow)


class Keystore(Base):
    """A reusable Android signing keystore, keyed by app_id.

    The SAME keystore must sign every Play Store update for a given app, so it is
    created once per app_id and reused across rebuilds and projects.
    """
    __tablename__ = "keystores"

    id = Column(Integer, primary_key=True, index=True)
    app_id = Column(String(160), unique=True, nullable=False, index=True)
    app_name = Column(String(200), default="")
    keystore_path = Column(String(500), nullable=False)
    alias = Column(String(160), nullable=False)
    store_password = Column(String(200), nullable=False)
    key_password = Column(String(200), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class BuildArtifact(Base):
    """One produced build output (debug_apk / release_apk / aab / web) for a project."""
    __tablename__ = "build_artifacts"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, nullable=False, index=True)
    build_type = Column(String(40), nullable=False)   # debug_apk | release_apk | aab | web
    status = Column(String(40), default="pending")    # pending | building | success | failed
    file_path = Column(String(700), default="")
    file_size = Column(String(40), default="")        # human-readable, e.g. "18.7 MB"
    file_size_bytes = Column(Integer, default=0)
    error = Column(Text, default="")
    duration_secs = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)


class IntegrationSuggestion(Base):
    __tablename__ = "integration_suggestions"

    id = Column(Integer, primary_key=True, index=True)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
