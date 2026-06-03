import asyncio
from typing import Dict, Optional, Tuple


class ApprovalGate:
    """asyncio.Event-based pause/resume gate for the planning approval step."""

    def __init__(self) -> None:
        self._event: asyncio.Event = asyncio.Event()
        self._approved: Optional[bool] = None
        self._revision_notes: Optional[str] = None

    async def wait(self) -> Tuple[bool, Optional[str]]:
        await self._event.wait()
        return self._approved, self._revision_notes  # type: ignore[return-value]

    def approve(self) -> None:
        self._approved = True
        self._revision_notes = None
        self._event.set()

    def request_revision(self, notes: str) -> None:
        self._approved = False
        self._revision_notes = notes
        self._event.set()

    def reset(self) -> None:
        self._event.clear()
        self._approved = None
        self._revision_notes = None


_gates: Dict[int, ApprovalGate] = {}


def get_gate(project_id: int) -> ApprovalGate:
    if project_id not in _gates:
        _gates[project_id] = ApprovalGate()
    return _gates[project_id]


def remove_gate(project_id: int) -> None:
    _gates.pop(project_id, None)
