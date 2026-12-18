"""Run the first four stages without importing numeric module names by hand."""
from importlib import import_module

from core.schemas import RunContext

from ._pipeline import ORDER


def prepare_application(*, run_id: str, raw_query: str) -> RunContext:
    context = RunContext(run_id=run_id, raw_query=raw_query)
    for number, name in enumerate(ORDER[:4], 1):
        module = import_module(f".{number:02d}_{name}", __name__)
        context = module.run(context)
        if context.status != "SUCCESS":
            break
    return context
