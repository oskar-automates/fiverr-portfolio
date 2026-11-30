"""docbot: a small RAG engine. Documents in, answers with sources out."""

from .bot import ANSWERED, ERROR, HANDOFF, NO_ANSWER, Answer, Bot
from .config import ConfigError, load_config
from .index import Index, build_index

__all__ = ["Answer", "Bot", "Index", "build_index", "load_config", "ConfigError",
           "ANSWERED", "NO_ANSWER", "HANDOFF", "ERROR"]
__version__ = "1.0.0"
