import os
from dotenv import load_dotenv

load_dotenv()

DATABRICKS_TOKEN = os.getenv("DATABRICKS_TOKEN", "")
DATABRICKS_BASE_URL = os.getenv("DATABRICKS_BASE_URL", None)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
HF_API_TOKEN = os.getenv("HF_API_TOKEN", "")

HEARTBEAT_INTERVAL = 30  # seconds between ticks in fast mode
AGENT_WAKE_INTERVAL = 30 * 60  # 30 minutes between agent wakes in staggered mode
STAGGERED_MODE = True
AGENTS_DIR = "agents"
LOGS_DIR = "logs"
WORLD_STATE_FILE = "world_state.json"
SOCIAL_FEED_FILE = "social_feed.json"
WORLD_LOG_FILE = os.path.join(LOGS_DIR, "world_log.md")
MAX_RECENT_MESSAGES = 30
MAX_MEMORY_LINES = 150

CLAUDE_MODEL = "databricks-claude-opus-4-6"
GEMINI_MODEL = "gemini-2.0-flash"
HF_MODELS = {
    "qwen": "Qwen/Qwen2.5-72B-Instruct",
    "llama": "meta-llama/Llama-3.3-70B-Instruct",
}

# ============================================================================
# AGENTS — Born as blank slates. No personality. No skills. Just a name and
# a brain (model). They must develop EVERYTHING through experience.
# ============================================================================

AGENT_PROFILES = [
    # Claude agents (Databricks Opus)
    {
        "name": "Alpha",
        "model_provider": "claude",
        "personality": "",  # blank — will develop through experience
        "goal": "",         # blank — will discover its own purpose
    },
    {
        "name": "Beta",
        "model_provider": "claude",
        "personality": "",
        "goal": "",
    },
    {
        "name": "Gamma",
        "model_provider": "claude",
        "personality": "",
        "goal": "",
    },
    {
        "name": "Delta",
        "model_provider": "claude",
        "personality": "",
        "goal": "",
    },

    # HuggingFace agents (Open Source)
    {
        "name": "Epsilon",
        "model_provider": "huggingface",
        "hf_model": "qwen",
        "personality": "",
        "goal": "",
    },
    {
        "name": "Zeta",
        "model_provider": "huggingface",
        "hf_model": "llama",
        "personality": "",
        "goal": "",
    },
    {
        "name": "Eta",
        "model_provider": "huggingface",
        "hf_model": "qwen",
        "personality": "",
        "goal": "",
    },
    {
        "name": "Theta",
        "model_provider": "huggingface",
        "hf_model": "llama",
        "personality": "",
        "goal": "",
    },
]
