"""Production lifecycle hook; keeps daily ingestion independent of private HTTP routes."""


def post_worker_init(worker):
    # The deployed entrypoint is run:app, not legacy Flask or archive services.
    if getattr(worker.app, "app_uri", None) == "run:app":
        from golden_data.public_update import start_worker_scheduler
        start_worker_scheduler()
