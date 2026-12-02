from fastapi import APIRouter, Depends, HTTPException, Request
import re
import secrets
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.clock import SystemClock
from app.core.config import settings
from app.core.signup_codes import get_code
from app.models.agent import Agent
from app.core.database import get_db
from app.core.deps import AuthUser, get_current_user
from app.core.security import create_access_token, get_password_hash, is_legacy_hash, verify_password
from app.models.customer import Customer
from app.models.system import AuditLog
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/login")
def login(req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.strip().lower()).first()
    ok = bool(user and user.is_active and verify_password(req.password, user.hashed_password))
    db.add(AuditLog(event_type="LOGIN_SUCCESS" if ok else "LOGIN_FAILED", actor_id=req.email[:100], resource_type="auth",
                    ip_address=request.client.host if request.client else None, created_at=SystemClock.get_now()))
    if not ok:
        db.commit()
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    if is_legacy_hash(user.hashed_password):
        user.hashed_password = get_password_hash(req.password)
    db.commit()
    cust = db.query(Customer).filter(Customer.user_id == user.id).first()
    return {"access_token": create_access_token(user.id, user.role), "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role,
                     "customer_id": cust.id if cust else None}}


@router.get("/me")
def me(user: AuthUser = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "role": user.role, "customer_id": user.customer_id,
            "agent_id": user.agent_id, "auth_enabled": not user.auth_disabled}


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


class RegisterRequest(BaseModel):
    full_name: str
    email: str
    password: str
    role: str = "customer"
    access_code: str = ""


@router.post("/register", status_code=201)
def register(req: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    name, email = req.full_name.strip(), req.email.strip().lower()
    if not 2 <= len(name) <= 80:
        raise HTTPException(status_code=400, detail="Name must be 2 to 80 characters")
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise HTTPException(status_code=400, detail="Enter a valid email address")
    if len(req.password) < 8 or not re.search(r"[A-Za-z]", req.password) or not re.search(r"\d", req.password):
        raise HTTPException(status_code=400, detail="Password needs at least 8 characters, with a letter and a number")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists. Try signing in.")
    role = req.role.strip().lower()
    if role not in ("customer", "agent", "admin"):
        raise HTTPException(status_code=400, detail="Account type must be customer, agent or admin")
    if role != "customer":
        expected = get_code(role)
        if not secrets.compare_digest(req.access_code.strip().encode(), expected.encode()):
            db.add(AuditLog(event_type="STAFF_SIGNUP_DENIED", actor_id=email, resource_type="user", details={"role": role},
                            ip_address=request.client.host if request.client else None, created_at=SystemClock.get_now()))
            db.commit()
            raise HTTPException(status_code=403, detail="Wrong access code. The code is printed in the backend terminal when the server starts, and saved in backend/data/staff_signup_codes.json.")
    user = User(email=email, full_name=name, role=role, is_active=True, hashed_password=get_password_hash(req.password))
    db.add(user)
    db.flush()
    cust = None
    if role == "customer":
        cust = Customer(user_id=user.id, name=name, email=email)
        db.add(cust)
    elif role == "agent":
        db.add(Agent(user_id=user.id, name=name, email=email, skills=["General"], max_capacity=5))
    db.add(AuditLog(event_type="ACCOUNT_REGISTERED", actor_id=email, resource_type="user", resource_id=str(user.id),
                    ip_address=request.client.host if request.client else None, created_at=SystemClock.get_now()))
    db.commit()
    return {"access_token": create_access_token(user.id, user.role), "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role, "customer_id": cust.id if cust else None}}
