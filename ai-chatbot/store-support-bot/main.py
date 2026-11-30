"""Alderbrook store support bot: answers customer questions from the shop's help documents.

    python main.py build            read the documents in sample_data/docs
    python main.py ask "question"   answer one question in the terminal
    python main.py serve            web page with the chat widget on http://127.0.0.1:8000
    python main.py eval             check the bot against eval_questions.json
"""

import sys
from pathlib import Path

from docbot.cli import main

if __name__ == "__main__":
    sys.exit(main(Path(__file__).resolve().parent))
