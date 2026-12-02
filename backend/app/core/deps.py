from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.clock import SystemClock
from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.agent import Agent
from app.models.customer import Customer
from app.models.system import AuditLog
from app.models.user import User

bearer = HTTPBearer(auto_error=False)

ROLE_ACCESS = {"customer": ["public", "customer"], "agent": ["public", "customer", "agent"], "admin": ["public", "customer", "agent", "internal"]}


@dataclass
class AuthUser:
    id: int
    email: str
    role: str
    customer_id: Optional[int] = None
    agent_id: Optional[int] = None
    auth_disabled: bool = False


def _deny(db: Session, request: Request, code: int, detail: str, actor: str = "anonymous"):
    db.add(AuditLog(event_type="ACCESS_DENIED", actor_id=actor, resource_type="endpoint",
                    resource_id=f"{request.method} {request.url.path}", details={"status": code, "detail": detail},
                    ip_address=request.client.host if request.client else None, created_at=SystemClock.get_now()))
    db.commit()
    raise HTTPException(status_code=code, detail=detail)


def get_current_user(request: Request, creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
                     db: Session = Depends(get_db)) -> AuthUser:
    if not settings.AUTH_ENABLED:
        return AuthUser(id=0, email="auth-disabled@local", role="admin", auth_disabled=True)
    if not creds:
        _deny(db, request, 401, "Authentication required")
    try:
        payload = decode_access_token(creds.credentials)
        user = db.query(User).filter(User.id == int(payload["sub"])).first()
    except (JWTError, KeyError, ValueError):
        _deny(db, request, 401, "Invalid or expired token")
    if not user or not user.is_active:
        _deny(db, request, 401, "User not found or inactive")
    cust = db.query(Customer).filter(Customer.user_id == user.id).first()
    agent = db.query(Agent).filter(Agent.user_id == user.id).first()
    return AuthUser(id=user.id, email=user.email, role=user.role,
                    customer_id=cust.id if cust else None, agent_id=agent.id if agent else None)


def require_roles(*roles: str):
    def checker(request: Request, user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)) -> AuthUser:
        if user.role not in roles:
            _deny(db, request, 403, f"Role '{user.role}' is not allowed to perform this action", actor=user.email)
        return user
    return checker
