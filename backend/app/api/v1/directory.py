from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.core.database import get_db
from app.models.agent import Agent
from app.models.customer import Customer
from app.models.ticket import Ticket

router = APIRouter(prefix="/directory", tags=["Agents & Customer Directory"])

class AgentAvailabilityUpdate(BaseModel):
    is_available: bool

@router.get("/agents")
def list_agents(db: Session = Depends(get_db)):
    agents = db.query(Agent).all()
    results = []
    for a in agents:
        ticket_count = db.query(Ticket).filter(
            Ticket.assigned_agent_id == a.id,
            Ticket.status.in_(["OPEN", "IN_PROGRESS", "ESCALATED"]),
        ).count()
        results.append({
            "id": a.id,
            "name": a.name,
            "email": a.email,
            "skills": a.skills,
            "max_capacity": a.max_capacity,
            "current_workload": ticket_count,
            "is_available": a.is_available,
            "is_on_call": a.is_on_call,
            "utilization_rate": round((ticket_count / a.max_capacity) * 100, 1) if a.max_capacity > 0 else 0.0,
        })
    return results

@router.patch("/agents/{agent_id}/availability")
def toggle_agent_availability(
    agent_id: int, 
    req: AgentAvailabilityUpdate, 
    db: Session = Depends(get_db)
):
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent.is_available = req.is_available
    db.commit()
    db.refresh(agent)
    return {"id": agent.id, "name": agent.name, "is_available": agent.is_available}

@router.get("/customers")
def list_customers(db: Session = Depends(get_db)):
    customers = db.query(Customer).all()
    results = []
    for c in customers:
        t_count = db.query(Ticket).filter(Ticket.customer_id == c.id).count()
        results.append({
            "id": c.id,
            "name": c.name,
            "email": c.email,
            "phone": c.phone,
            "account_tier": c.account_tier,
            "status": c.status,
            "total_tickets": t_count,
        })
    return results
