"""Run one console as its own operating-system process.

    python -m consoles.run computer-a        (from launch_control/)

Every task type the console handles gets a polling thread inside this one process, so one
`kill -9 <pid>` takes the whole console down, exactly like pulling its power cable.
"""

import logging
import os
import signal
import sys
import threading
import time

os.environ["CONDUCTOR_WORKER_ISOLATION"] = "thread"

from conductor.client.automator.task_handler import TaskHandler  # noqa: E402
from conductor.client.configuration.configuration import Configuration  # noqa: E402
from conductor.client.worker.worker import Worker  # noqa: E402

from app.orkes import load_env  # noqa: E402
from consoles.stations import CONSOLES  # noqa: E402


def _stop_with_parent() -> None:
    """Do not outlive the control room app that started this console."""
    parent = os.getppid()
    while os.getppid() == parent:
        time.sleep(1)
    os._exit(0)


def _one_dropped_connection(record: logging.LogRecord) -> bool:
    """Leave out the first failed sign-in after an idle connection was closed: the SDK connects again by itself.

    A second failure in a row, or a refused key, is still printed.
    """
    text = record.getMessage()
    return not ("getting token (attempt 1)" in text and "Protocol error" in text)


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    if name not in CONSOLES:
        raise SystemExit(f"usage: python -m consoles.run <{'|'.join(CONSOLES)}>")
    os.environ["LAUNCH_CONSOLE"] = name
    load_env()
    config = Configuration()
    logging.disable(logging.INFO)
    logging.getLogger(Configuration.get_logging_formatted_name("conductor.client.http.api_client")).addFilter(
        _one_dropped_connection)
    workers = [Worker(task_definition_name=task, execute_function=fn, worker_id=f"{name}-{os.getpid()}",
                      domain=os.environ.get("LAUNCH_DOMAIN") or None,
                      poll_interval=100, poll_timeout=1000, thread_count=8 if task == "launch_try_trajectory" else 2,
                      lease_extend_enabled=False)
               for task, fn in CONSOLES[name].items()]
    handler = TaskHandler(workers=workers, configuration=config, scan_for_annotated_workers=False)
    if "--with-parent" in sys.argv:
        threading.Thread(target=_stop_with_parent, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    handler.start_processes()
    print(f"READY {name} {os.getpid()}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        os._exit(0)


if __name__ == "__main__":
    main()
