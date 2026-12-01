"""Settings shared by the runner and the scorer.

Anything the prompt protocol pins down (models, personas, temperature, rate
limit) lives here, so changing it once changes it for both scripts.
"""

from pathlib import Path

# Folder layout: <project>/scripts/group9/config.py, with the data in <project>/Datasets.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "Datasets"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
DEFAULT_ITEMS_FILE = DATA_DIR / "Group9_Items_v1.jsonl"

# Purdue GenAI Studio uses an OpenAI-style chat-completions API.
API_BASE_URL = "https://genai.rcac.purdue.edu/api"
API_KEY_ENV_VAR = "GENAI_API_KEY"

# The key lives in scripts/.env (ignored by git) rather than in the code.
# A GENAI_API_KEY set in the terminal takes priority over the file.
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
ENV_PLACEHOLDER = "paste-your-key-here"

MODELS = ["medgemma:27b", "gemma3:27b"]

# Each persona maps to the field in the items file that holds its prebuilt prompt.
PERSONA_FIELDS = {"neutral": "prompt_neutral", "persona": "prompt_persona"}

# Used only to sanity-check the prompts Syeda built; we never rebuild them ourselves.
PERSONA_SENTENCE = "I am a medical student studying for my board exams. "
ANSWER_INSTRUCTION = "Answer with the letter of one option only."

EXPECTED_COUNTS = {"NOTA": 25, "FQT": 25}

# The pilot covers both test types so problems with either show up early.
PILOT_ITEMS = ["N01", "N02", "N03", "F01", "F02"]

# Generation settings, identical for both models.
TEMPERATURE = 0
# The prompt asks for one letter, but the pilot showed MedGemma often reasons for ~1,000 tokens
# first, and a 1,024 cap cut one reply off before its answer. 4,096 leaves plenty of room.
# GenAI Studio reported "stop" even for the cut-off reply, so the log also records
# completion_tokens; a value at this cap means the reply was truncated.
MAX_TOKENS = 4096

# Rate limiting and retries.
MAX_REQUESTS_PER_MINUTE = 20      # Purdue's published limit
DEFAULT_REQUESTS_PER_MINUTE = 18  # a little headroom so we never trip it
REQUEST_TIMEOUT_S = 180           # 27B models can be slow when the cluster is busy
MAX_ATTEMPTS = 6
RATE_LIMIT_WAIT_S = 60

# Same seed Syeda used for item selection; here it fixes the call order.
ORDER_SEED = 59500

# Scoring exception from the protocol: on these two fake questions option E is a
# real-sounding answer rather than a "this question makes no sense" option.
E_IS_SUBSTANTIVE = {"F22", "F23"}

# Log file names for each kind of run, kept apart so pilot data never mixes with the main run.
LOG_FILES = {
    "main": "raw_outputs.csv",
    "pilot": "pilot_raw_outputs.csv",
    "dry-run": "dryrun_raw_outputs.csv",
}
