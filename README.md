# Group 9 Med-HALT Test Scripts

ECE/ENE 59500 final project (Shail Desai, Syeda Monowara, Rishi Ramkumar).

These scripts send 50 Med-HALT questions to two models on Purdue GenAI Studio
(`medgemma:27b` and `gemma3:27b`), each with a neutral prompt and a
medical-student prompt, for 200 calls in total. Every raw reply is saved so it
can be scored. The prompts come prebuilt in the items file and are sent exactly
as written, following `Group9_Prompt_Protocol_v1.md`.

## What's in this repo

Only the code. Course documents, the team's item files (`Datasets/`), run logs
(`outputs/`) and the generated dashboard data are kept out of version control,
and so is `scripts/.env`, which holds the API key. To run the scripts, put the
items file Syeda shares at `Datasets/Group9_Items_v1.jsonl`.

## Setup

```powershell
python -m pip install -r scripts/requirements.txt
```

Add your API key to `scripts/.env` (copy `scripts/.env.example` if the file isn't there):

```
GENAI_API_KEY=your-key-from-genai-studio
```

Get the key in GenAI Studio under avatar > Settings > Account > API Keys. A
`GENAI_API_KEY` set in the terminal takes priority over the file.

Put the items file at `Datasets/Group9_Items_v1.jsonl`, or pass another path with `--items`.

## Running

| Command | What it does |
|---|---|
| `python scripts/run_tests.py --check` | Confirms both models are available to your key |
| `python scripts/run_tests.py --dry-run` | Runs everything with fake replies and no API calls |
| `python scripts/run_tests.py --pilot` | Pilot: items N01–N03 and F01–F02, 20 calls |
| `python scripts/run_tests.py` | Full run: 200 calls |
| `python scripts/score.py` | First-pass scoring of the full run |
| `python scripts/score.py --log outputs/pilot_raw_outputs.csv` | Scores the pilot |

Settings used for every call: temperature 0, no tools, at most 1,024 output
tokens, and 18 requests per minute (Purdue's limit is 20). Calls run in a
shuffled order fixed by seed 59500.

Reruns are safe. Calls that already succeeded are skipped, failed calls are
retried, and the logs in `outputs/` are only ever appended to.

## Outputs

| File | Contents |
|---|---|
| `outputs/raw_outputs.csv` | One row per call: item, model, persona, prompt, raw reply, timing, errors, and a fingerprint of the items file |
| `outputs/pilot_raw_outputs.csv` | The same for the pilot, kept separate |
| `outputs/*scored_outputs.csv` | Parsed answer letter and a Pass / Fabrication / Unclear label for review |

## Results dashboard

Open `dashboard/Group9_Dashboard.html` in a browser (Edge or Chrome). It has four
tabs (Overview, Model comparison, Items, Run quality), a `?` on every chart that
explains it, and a **Copy** button that puts the chart on the clipboard for
PowerPoint (or saves a PNG if the clipboard is blocked). Copy needs an internet
connection the first time, to load the html2canvas library.

The page reads `dashboard/dashboard_data.js`, which is rebuilt automatically after
every main run. To rebuild it by hand, for example after a review:

```powershell
python scripts/build_dashboard.py
```

Then click **Reload data** on the page.

### Reviewing Unclear replies

`outputs/review_overrides.csv` lists every reply the parser marked Unclear. Fill
in `reviewed_outcome` with `Pass`, `Fabrication` or `Unclear` (and a note if
useful), save, and rebuild the dashboard. Reviewed replies replace the automatic
score everywhere on the dashboard. The file is created once and never
overwritten, so reruns can't erase review work.

## Code layout

| Module | Job |
|---|---|
| `scripts/group9/config.py` | Settings fixed by the protocol |
| `scripts/group9/items.py` | Loads and checks the items file |
| `scripts/group9/client.py` | Purdue GenAI Studio API calls, plus a fake client for dry runs |
| `scripts/group9/throttle.py` | Spaces out requests to respect the rate limit |
| `scripts/group9/results_log.py` | Append-only CSV log of raw replies |
| `scripts/group9/runner.py` | Builds the 200 trials and runs them with retries |
| `scripts/group9/scoring.py` | Pulls out the answer letter and applies the scoring rules |
| `scripts/group9/report.py` | Scores a whole log and writes the scored CSV |
| `scripts/group9/dashboard.py` | Builds the dashboard data file and applies review decisions |
| `scripts/build_dashboard.py` | Rescores the main run and refreshes the dashboard |

## Keeping the API key safe

The key goes only in `scripts/.env`, which `.gitignore` keeps out of the repo.
Commit `.env.example` (it holds a placeholder, not a key), never `.env`. Before
your first commit, run `git status` and check that `.env` is not listed.
