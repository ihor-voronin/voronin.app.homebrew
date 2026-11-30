"""Keeps query strings out of uvicorn's access log: the search text of the catalog, `return_to`, and any id in a
query never reach the container log. Installed by `homebrew.main` (the image's `CMD` stays plain `uvicorn`)."""

import logging

LOGGER = "uvicorn.access"


class StripQuery(logging.Filter):
    """uvicorn logs `'%s - "%s %s HTTP/%s" %d'` with `args = (client, method, path_with_query, version, status)`."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


def install_access_log_filter() -> None:
    """Idempotent."""
    logger = logging.getLogger(LOGGER)
    if not any(isinstance(f, StripQuery) for f in logger.filters):
        logger.addFilter(StripQuery())
