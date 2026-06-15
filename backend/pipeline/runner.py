"""
Shared pipeline task registry.
Both api/routes.py and api/screens.py import from here to avoid circular imports.
"""
import asyncio
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

# project_id → running asyncio Task
_pipeline_tasks: Dict[int, asyncio.Task] = {}


async def _run_pipeline(
    project_id: int,
    requirement: str,
    screen_paths: list,
    screen_context: Optional[dict] = None,
) -> None:
    """Run the full agent pipeline with its own DB session."""
    from db.database import SessionLocal
    from pipeline.orchestrator import PipelineOrchestrator, _orchestrators

    db = SessionLocal()
    try:
        orchestrator = PipelineOrchestrator(project_id, db, screen_context=screen_context)
        _orchestrators[project_id] = orchestrator
        await orchestrator.run(requirement, screen_paths)
    finally:
        db.close()
        _pipeline_tasks.pop(project_id, None)


async def start_pipeline(
    project_id: int,
    requirement: str,
    screen_paths: list,
    screen_context: Optional[dict] = None,
) -> asyncio.Task:
    """Create and register a cancellable pipeline task."""
    task = asyncio.create_task(
        _run_pipeline(project_id, requirement, screen_paths, screen_context)
    )
    _pipeline_tasks[project_id] = task
    return task


async def _resume_pipeline(
    project_id: int,
    requirement: str,
    screen_paths: list,
    screen_context: Optional[dict] = None,
) -> None:
    """Resume a stopped/failed pipeline from its last checkpoint."""
    from db.database import SessionLocal
    from pipeline.orchestrator import PipelineOrchestrator, _orchestrators

    db = SessionLocal()
    try:
        orchestrator = PipelineOrchestrator(project_id, db, screen_context=screen_context)
        _orchestrators[project_id] = orchestrator
        await orchestrator.resume(requirement, screen_paths)
    finally:
        db.close()
        _pipeline_tasks.pop(project_id, None)


async def resume_pipeline(
    project_id: int,
    requirement: str,
    screen_paths: list,
    screen_context: Optional[dict] = None,
) -> asyncio.Task:
    """Create and register a cancellable resume task."""
    task = asyncio.create_task(
        _resume_pipeline(project_id, requirement, screen_paths, screen_context)
    )
    _pipeline_tasks[project_id] = task
    return task


async def cancel_pipeline(project_id: int) -> None:
    """Cancel the running pipeline for a project, if any."""
    from pipeline.orchestrator import _orchestrators

    task = _pipeline_tasks.get(project_id)
    if task and not task.done():
        task.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=5.0)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass

    _pipeline_tasks.pop(project_id, None)
    _orchestrators.pop(project_id, None)
