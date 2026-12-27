"""The worker program: the documentation's function, run by the SDK as its README shows. All SDK and worker settings are defaults."""
import logging
from conductor.client.automator.task_handler import TaskHandler
from conductor.client.configuration.configuration import Configuration
import charge_worker  # noqa: F401  (registers the decorated function)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    with TaskHandler(configuration=Configuration(), scan_for_annotated_workers=True) as h:
        h.start_processes()
        h.join_processes()
