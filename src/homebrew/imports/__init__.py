"""Commands that write to the site outside the HTTP API, through the app's own services (`homebrew.main.wire`).

They run in a one-off container of the deployed image (README, «Open materials»), never inside the app.
"""
