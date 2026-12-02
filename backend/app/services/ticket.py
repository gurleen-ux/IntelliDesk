import re
import uuid
from datetime import datetime, timezone, timedelta, time
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from app.core.clock import SystemClock
from app.core import runtime_config
from app.core.config import settings
from app.models.ticket import Ticket, TicketHistory, Escalation, SLARecord
from app.models.agent import Agent
from app.models.customer import Customer
from app.models.system import Holiday, AuditLog
from app.schemas.ticket import MissingInfoValidation

class PIIMasker:

    @classmethod
    def mask_credit_card(cls, text: str) -> str:
        def replace_card(m):
            num = re.sub(r"[ -]", "", m.group(0))
            return f"**** **** **** {num[-4:]}"
        return re.sub(r"\b(?:\d[ -]*?){13,19}\b", replace_card, text)

    @classmethod
    def mask_phone(cls, text: str) -> str:
        def replace_phone(m):
            digits = re.sub(r"\D", "", m.group(0))
            return f"***-***-{digits[-4:]}" if len(digits) >= 4 else "***-***-****"
        return re.sub(r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b", replace_phone, text)

    @classmethod
    def mask_email(cls, text: str) -> str:
        def replace_email(m):
            local, domain = m.group(1), m.group(2)
            masked_local = f"{local[0]}***" if len(local) > 1 else "***"
            return f"{masked_local}@{domain}"
        return re.sub(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Z|a-z]{2,})\b", replace_email, text)

    @classmethod
    def mask_ssn(cls, text: str) -> str:
        return re.sub(r"\b\d{3}-\d{2}-\d{4}\b", "***-**-6789", text)

    @classmethod
    def mask_all(cls, text: str) -> str:
        if not text:
            return ""
        s = cls.mask_credit_card(text)
        s = cls.mask_ssn(s)
        s = cls.mask_email(s)
        s = cls.mask_phone(s)
        return s

class SLAEngine:

    @classmethod
    def get_holiday_dates(cls, db: Session) -> List[str]:
        return [h.date for h in db.query(Holiday).all()]

    @staticmethod
    def _cfg():
        cfg = runtime_config.get("business_hours_config")
        sh, sm = map(int, cfg["start"].split(":"))
        eh, em = map(int, cfg["end"].split(":"))
        return sh * 60 + sm, eh * 60 + em, set(cfg["days"])

    @staticmethod
    def _at(day: datetime, minutes: int) -> datetime:
        return day.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)

    @classmethod
    def _next_day_start(cls, current: datetime, start_min: int) -> datetime:
        return cls._at(current + timedelta(days=1), start_min)

    @classmethod
    def calculate_deadline(cls, start_dt: datetime, allowed_hours: float, holidays: Optional[List[str]] = None) -> datetime:
        holidays = holidays or []
        start_min, end_min, days = cls._cfg()
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)
        current, remaining = start_dt, allowed_hours * 3600.0
        guard = 0
        while remaining > 0 and guard < 4000:
            guard += 1
            if current.weekday() not in days or current.strftime("%Y-%m-%d") in holidays:
                current = cls._next_day_start(current, start_min)
                continue
            cur_min = current.hour * 60 + current.minute
            if cur_min < start_min:
                current = cls._at(current, start_min)
                continue
            if cur_min >= end_min:
                current = cls._next_day_start(current, start_min)
                continue
            seconds_left = (cls._at(current, end_min) - current).total_seconds()
            if remaining <= seconds_left:
                return current + timedelta(seconds=remaining)
            remaining -= seconds_left
            current = cls._next_day_start(current, start_min)
        return current

    @classmethod
    def calculate_elapsed_business_seconds(cls, start_dt: datetime, end_dt: datetime, holidays: Optional[List[str]] = None) -> float:
        holidays = holidays or []
        start_min, end_min, days = cls._cfg()
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)
        if end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=timezone.utc)
        if end_dt <= start_dt:
            return 0.0
        current, elapsed, guard = start_dt, 0.0, 0
        while current < end_dt and guard < 4000:
            guard += 1
            if current.weekday() not in days or current.strftime("%Y-%m-%d") in holidays:
                current = cls._next_day_start(current, start_min)
                continue
            cur_min = current.hour * 60 + current.minute
            if cur_min < start_min:
                current = cls._at(current, start_min)
                continue
            if cur_min >= end_min:
                current = cls._next_day_start(current, start_min)
                continue
            window_end = min(cls._at(current, end_min), end_dt)
            elapsed += (window_end - current).total_seconds()
            current = cls._next_day_start(current, start_min)
        return elapsed

    @classmethod
    def hours_for_priority(cls, priority: str) -> float:
        return float(runtime_config.get("sla_hours_config").get(priority, 24.0))

    @classmethod
    def recalculate_open_tickets(cls, db: Session, reason: str = "SLA settings changed") -> int:
        now = SystemClock.get_now()
        holidays = cls.get_holiday_dates(db)
        count = 0
        for t in db.query(Ticket).filter(Ticket.status.in_(["OPEN", "IN_PROGRESS", "PENDING_CUSTOMER", "ESCALATED"])).all():
            created = t.created_at if t.created_at.tzinfo else t.created_at.replace(tzinfo=timezone.utc)
            new_hours = cls.hours_for_priority(t.priority)
            t.sla_hours = new_hours
            t.sla_deadline = cls.calculate_deadline(created, new_hours, holidays)
            if t.sla_record:
                t.sla_record.allowed_hours = new_hours
            if not t.sla_breached:
                t.sla_warning_sent = t.sla_warning_sent and (cls.calculate_elapsed_business_seconds(created, now, holidays) >= 0.75 * new_hours * 3600)
            db.add(TicketHistory(ticket_id=t.id, actor_role="system", action="sla_recalculated",
                                 notes=f"{reason}: SLA {new_hours}h, new deadline {t.sla_deadline.isoformat()}", created_at=now))
            count += 1
        db.commit()
        return count

class TicketService:

    PRODUCT_RE = re.compile(r"\b(router|laptop|phone|smartphone|tablet|monitor|printer|camera|headphones?|speaker|keyboard|mouse|charger|modem|smartwatch|tv|television|subscription|license|software|app)\b", re.IGNORECASE)

    @classmethod
    def extract_entities(cls, text: str) -> Dict[str, Any]:
        from app.services.slots import ORDER_RE
        order_match = ORDER_RE.search(text)
        phone_match = re.search(r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b", text)
        email_match = re.search(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b", text)

        product = None
        for prod in ["IntelliCloud", "SmartServer", "QuantumRouter", "CloudBackup", "UltraDisplay"]:
            if prod.lower() in text.lower():
                product = prod
                break
        if not product:
            generic = cls.PRODUCT_RE.search(text)
            product = generic.group(0).lower() if generic else None

        return {
            "order_id": order_match.group(0).upper() if order_match else None,
            "phone": phone_match.group(0) if phone_match else None,
            "email": email_match.group(0) if email_match else None,
            "product": product,
        }

    @classmethod
    def validate_mandatory_information(
        cls, 
        category: str, 
        order_id: Optional[str], 
        description: str,
        contact_info: Optional[str] = None
    ) -> MissingInfoValidation:
        missing = []
        if category in ["Billing", "Refunds", "Shipping"] and not order_id:
            missing.append("order_id")

        if not description or len(description.strip()) < 10:
            missing.append("issue_description")

        if missing:
            prompts = []
            if "order_id" in missing:
                prompts.append("your Order ID (e.g. ORD-12345)")
            if "issue_description" in missing:
                prompts.append("a more detailed description of the problem")

            prompt_msg = f"To submit your ticket, please provide: {' and '.join(prompts)}."
            return MissingInfoValidation(is_valid=False, missing_fields=missing, prompt_message=prompt_msg)

        return MissingInfoValidation(is_valid=True, missing_fields=[], prompt_message=None)

    @classmethod
    def calculate_priority(
        cls, 
        severity: int, 
        sentiment: str, 
        account_tier: str = "standard", 
        waiting_hours: float = 0.0
    ) -> Tuple[str, float]:
        score = severity * 1.5

        if sentiment in ["Frustrated", "Sarcastic", "Negative"]:
            score += 2.0
        elif sentiment == "Urgent":
            score += 2.5

        if account_tier == "enterprise":
            score += 3.0
        elif account_tier == "premium":
            score += 1.5

        score += min(waiting_hours * 0.5, 3.0)

        if score >= 8.5:
            pr = "CRITICAL"
        elif score >= 6.0:
            pr = "HIGH"
        elif score >= 3.5:
            pr = "MEDIUM"
        else:
            pr = "LOW"
        return pr, SLAEngine.hours_for_priority(pr)

    last_routing_note: Optional[str] = None

    @classmethod
    def assign_agent(cls, db: Session, category: str, priority: str = "MEDIUM") -> Optional[Agent]:
        cls.last_routing_note = None
        in_hours = SystemClock.is_business_hours(SystemClock.get_now(), SLAEngine.get_holiday_dates(db))
        available = db.query(Agent).filter(Agent.is_available == True).all()
        if not available:
            cls.last_routing_note = "No agents available: ticket placed in unassigned queue"
            return None
        if not in_hours:
            on_call = [a for a in available if a.is_on_call]
            if priority in ("HIGH", "CRITICAL") and on_call:
                available = on_call
                cls.last_routing_note = "Outside business hours: routed to on-call agent"
            else:
                cls.last_routing_note = "Outside business hours: queued for next working day"
                return None

        def has_capacity(a): return a.current_workload < a.max_capacity
        skilled = [a for a in available if any(category.lower() == s.lower() or category.lower() in s.lower() for s in (a.skills or []))]
        general = [a for a in available if any(s.lower() == "general" for s in (a.skills or []))]
        pool = ([a for a in skilled if has_capacity(a)] or [a for a in general if has_capacity(a)]
                or [a for a in available if has_capacity(a)])
        if not pool:
            cls.last_routing_note = "All available agents are at full capacity: queued"
            return None
        pool.sort(key=lambda a: a.current_workload)
        chosen = pool[0]
        if cls.last_routing_note is None:
            cls.last_routing_note = "Skill match" if chosen in skilled else "No skill match with capacity: routed to fallback agent"
        chosen.current_workload += 1
        db.commit()
        return chosen

    @classmethod
    def check_duplicate_and_grouping(
        cls, 
        db: Session, 
        customer_id: int, 
        title: str, 
        order_id: Optional[str]
    ) -> Tuple[bool, Optional[int], Optional[int]]:
        open_tickets = db.query(Ticket).filter(
            Ticket.customer_id == customer_id,
            Ticket.status.in_(["OPEN", "IN_PROGRESS", "ESCALATED"]),
        ).all()

        for t in open_tickets:
            if order_id and order_id in t.description:
                return True, t.id, None
            if t.title.strip().lower() == title.strip().lower():
                return True, t.id, None

        if open_tickets:
            return False, None, open_tickets[0].id

        return False, None, None

    @classmethod
    def create_ticket(
        cls,
        db: Session,
        customer_id: int,
        title: str,
        description: str,
        category: str = "General",
        conversation_id: Optional[int] = None,
        severity: int = 2,
        customer_impact: int = 2,
        order_id: Optional[str] = None,
        contact_phone: Optional[str] = None,
        contact_email: Optional[str] = None,
        product: Optional[str] = None,
        sentiment: Optional[str] = None,
        evidence: Optional[List[Dict[str, Any]]] = None,
        waiting_hours: float = 0.0,
    ) -> Ticket:
        now = SystemClock.get_now()
        customer = db.query(Customer).filter(Customer.id == customer_id).first()
        account_tier = customer.account_tier if customer else "standard"

        extracted = cls.extract_entities(description)
        order_id = order_id or extracted["order_id"]
        contact_phone = contact_phone or extracted["phone"]
        contact_email = contact_email or extracted["email"]

        is_dup, dup_id, parent_id = cls.check_duplicate_and_grouping(
            db, customer_id, title, order_id
        )

        priority, allowed_hours = cls.calculate_priority(
            severity=severity,
            sentiment=sentiment or ("Negative" if severity >= 4 else "Neutral"),
            account_tier=account_tier,
            waiting_hours=waiting_hours,
        )

        holidays = SLAEngine.get_holiday_dates(db)
        deadline = SLAEngine.calculate_deadline(
            start_dt=now,
            allowed_hours=allowed_hours,
            holidays=holidays,
        )

        assigned_agent = cls.assign_agent(db, category, priority=priority)
        routing_note = cls.last_routing_note
        product = product or extracted.get("product")

        raw_summary = (
            f"Customer: {customer.name if customer else 'Unknown'} | Email: {contact_email or (customer.email if customer else '')} | "
            f"Phone: {contact_phone or (customer.phone if customer else '')} | OrderID: {order_id or 'N/A'}\n"
            f"Issue: {description}"
        )
        masked_summary = PIIMasker.mask_all(raw_summary)

        ticket_num = f"TCK-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        ticket = Ticket(
            ticket_number=ticket_num,
            conversation_id=conversation_id,
            customer_id=customer_id,
            assigned_agent_id=assigned_agent.id if assigned_agent else None,
            title=title,
            description=description,
            category=category,
            priority=priority,
            status="OPEN",
            severity=severity,
            customer_impact=customer_impact,
            sla_hours=allowed_hours,
            sla_deadline=deadline,
            sla_warning_sent=False,
            sla_breached=False,
            handoff_summary_masked=masked_summary,
            order_id=order_id,
            product=product,
            contact_email=contact_email,
            contact_phone=contact_phone,
            evidence=evidence or [],
            sentiment=sentiment,
            routing_note=routing_note,
            parent_ticket_id=parent_id,
            is_duplicate=is_dup,
            duplicate_of_id=dup_id,
            created_at=now,
        )
        db.add(ticket)
        db.flush()

        sla_rec = SLARecord(
            ticket_id=ticket.id,
            policy_name=f"{priority} Tier SLA ({allowed_hours}h)",
            allowed_hours=allowed_hours,
            elapsed_business_seconds=0.0,
            is_75_warning=False,
            is_breached=False,
            created_at=now,
        )
        db.add(sla_rec)

        history_entry = TicketHistory(
            ticket_id=ticket.id,
            actor_id="system",
            actor_role="system",
            action="ticket_created",
            to_state="OPEN",
            notes=f"Created with {priority} priority, routed to {assigned_agent.name if assigned_agent else 'Unassigned Queue'}",
            created_at=now,
        )
        db.add(history_entry)
        db.commit()
        db.refresh(ticket)
        return ticket

    @classmethod
    def check_all_tickets_sla(cls, db: Session) -> Dict[str, int]:
        now = SystemClock.get_now()
        holidays = SLAEngine.get_holiday_dates(db)

        active_tickets = db.query(Ticket).filter(
            Ticket.status.in_(["OPEN", "IN_PROGRESS"]),
        ).all()

        warning_ratio = runtime_config.get("sla_config")["warning_ratio"]
        warnings_sent = 0
        breaches_escalated = 0

        for t in active_tickets:
            created = t.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)

            elapsed_seconds = SLAEngine.calculate_elapsed_business_seconds(
                start_dt=created,
                end_dt=now,
                holidays=holidays,
            )

            total_allowed_seconds = t.sla_hours * 3600.0
            ratio = elapsed_seconds / total_allowed_seconds if total_allowed_seconds > 0 else 1.0

            if ratio >= warning_ratio and not t.sla_warning_sent:
                t.sla_warning_sent = True
                hist = TicketHistory(
                    ticket_id=t.id,
                    actor_role="system",
                    action="sla_75_warning",
                    notes=f"Warning: {int(warning_ratio*100)}% of allowed SLA time consumed ({elapsed_seconds / 3600.0:.1f}h / {t.sla_hours}h)",
                    created_at=now,
                )
                db.add(hist)
                warnings_sent += 1

            if ratio >= 1.0 and not t.sla_breached:
                t.sla_breached = True
                t.status = "ESCALATED"
                hist = TicketHistory(
                    ticket_id=t.id,
                    actor_role="system",
                    action="sla_breach_escalation",
                    from_state="OPEN",
                    to_state="ESCALATED",
                    notes=f"CRITICAL: SLA breached ({elapsed_seconds / 3600.0:.1f}h / {t.sla_hours}h). Automatically escalated.",
                    created_at=now,
                )
                db.add(hist)

                esc = Escalation(
                    ticket_id=t.id,
                    escalation_reason="SLA Deadline Breached",
                    triggered_condition="SLA_BREACH",
                    conversation_summary=f"Ticket #{t.ticket_number} exceeded allowed SLA of {t.sla_hours}h.",
                    priority="CRITICAL",
                    destination="supervisor",
                    status="OPEN",
                    created_at=now,
                )
                db.add(esc)
                breaches_escalated += 1

        db.commit()
        return {"warnings_sent": warnings_sent, "breaches_escalated": breaches_escalated}
