"""Group 9 Med-HALT testing tools (ECE/ENE 59500).

The package is split by job so each piece can be read and tested on its own:

    config        settings fixed by the prompt protocol
    items         loading and checking the items file from Syeda
    client        talking to the Purdue GenAI Studio API (plus a fake for dry runs)
    throttle      keeping us under the 20 requests/minute limit
    results_log   the append-only CSV of raw responses
    runner        building the 200 trials and running them with retries
    scoring       pulling the answer letter out of a reply and scoring it
"""
