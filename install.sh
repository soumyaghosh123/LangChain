#!/usr/bin/env bash
# LangChain project setup
# Run from the project folder:  bash install.sh
set -e
cd "$(dirname "$0")"

# 1. Create virtual environment with Python 3.14
uv venv --python 3.14

# 2. Activate it (Windows Git Bash uses Scripts/, Linux/macOS use bin/)
if [ -f .venv/Scripts/activate ]; then
  source .venv/Scripts/activate
else
  source .venv/bin/activate
fi

# 3. Install LangChain + model providers + helpers
uv pip install -U langchain langchain-google-genai langchain-groq langchain-deepseek python-dotenv requests

# 4. Install Playwright
uv pip install -U playwright

# 5. Download the Chromium browser for Playwright
uv run playwright install chromium

# ---------------- Ollama (run models locally, no API key) ----------------
# 6. Install the LangChain Ollama integration
uv pip install -U langchain-ollama

# 7. Install the Ollama app if it is not already installed
if ! command -v ollama >/dev/null 2>&1; then
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) winget install --id Ollama.Ollama -e ;;   # Windows (Git Bash)
    Darwin*)              brew install ollama ;;                   # macOS
    *)                    curl -fsSL https://ollama.com/install.sh | sh ;;  # Linux
  esac
  echo "Ollama installed. If 'ollama' is not found, open a new terminal and re-run this script."
fi

# 8. Download a model (change the name to any model from https://ollama.com/library)
#    The Ollama server must be running: the Windows/macOS app starts it automatically;
#    otherwise run 'ollama serve' in another terminal.
if command -v ollama >/dev/null 2>&1; then
  ollama pull llama3.2
  ollama list
fi

echo "Setup complete."
