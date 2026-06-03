import json
import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.database import get_db
from db.models import AgentSkill
from db.seed import AGENT_DEFAULTS

router = APIRouter(prefix="/agents", tags=["agents"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class SkillItem(BaseModel):
    name: str
    expertise: str


class AgentUpdateRequest(BaseModel):
    system_prompt: Optional[str] = None
    skills: Optional[List[SkillItem]] = None
    custom_instructions: Optional[str] = None
    tone: Optional[str] = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _to_dict(a: AgentSkill) -> dict:
    return {
        "agent_name": a.agent_name,
        "display_name": a.display_name,
        "color": a.color,
        "system_prompt": a.system_prompt,
        "skills": json.loads(a.skills or "[]"),
        "custom_instructions": a.custom_instructions or "",
        "tone": a.tone or "professional",
        "is_default": a.is_default,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("")
def list_agents(db: Session = Depends(get_db)):
    agents = db.query(AgentSkill).order_by(AgentSkill.id).all()
    return [_to_dict(a) for a in agents]


@router.get("/{agent_name}")
def get_agent(agent_name: str, db: Session = Depends(get_db)):
    a = db.query(AgentSkill).filter(AgentSkill.agent_name == agent_name).first()
    if not a:
        raise HTTPException(status_code=404, detail="Agent not found")
    return _to_dict(a)


@router.put("/{agent_name}")
def update_agent(agent_name: str, body: AgentUpdateRequest, db: Session = Depends(get_db)):
    a = db.query(AgentSkill).filter(AgentSkill.agent_name == agent_name).first()
    if not a:
        raise HTTPException(status_code=404, detail="Agent not found")
    if body.system_prompt is not None:
        a.system_prompt = body.system_prompt
    if body.skills is not None:
        a.skills = json.dumps([s.model_dump() for s in body.skills])
    if body.custom_instructions is not None:
        a.custom_instructions = body.custom_instructions
    if body.tone is not None:
        a.tone = body.tone
    a.is_default = False
    a.updated_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(a)
    return _to_dict(a)


@router.post("/{agent_name}/reset")
def reset_agent(agent_name: str, db: Session = Depends(get_db)):
    a = db.query(AgentSkill).filter(AgentSkill.agent_name == agent_name).first()
    if not a:
        raise HTTPException(status_code=404, detail="Agent not found")
    defaults = AGENT_DEFAULTS.get(agent_name)
    if not defaults:
        raise HTTPException(status_code=404, detail="No defaults for this agent")
    a.system_prompt = defaults["system_prompt"]
    a.skills = json.dumps(defaults["skills"])
    a.custom_instructions = defaults["custom_instructions"]
    a.tone = defaults["tone"]
    a.is_default = True
    a.updated_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(a)
    return _to_dict(a)
