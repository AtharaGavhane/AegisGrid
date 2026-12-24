import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import (
    create_engine, Column, Integer, String, Float, Boolean,
    Text, DateTime, ForeignKey, Numeric, UniqueConstraint
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from dotenv import load_dotenv
load_dotenv()
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./aegisgrid.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


class Hospital(Base):
    __tablename__ = "hospitals"
    hospital_id = Column(Integer, primary_key=True, index=True)
    facility_name = Column(String(255), nullable=False, unique=True)
    city_name = Column(String(100), default="Pune")
    zone_name = Column(String(100), index=True)
    ward_name = Column(String(100))
    zone_no = Column(String(20), default="")
    ward_no = Column(String(20), default="")
    facility_type = Column(String(120), default="Hospital")
    facility_class = Column(String(50), default="Public")
    pharmacy_available = Column(String(20), default="Unknown")
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    doctors_count = Column(Integer, default=0)
    nurses_count = Column(Integer, default=0)
    midwives_count = Column(Integer, default=0)
    emergency_beds_total = Column(Integer, default=0)
    total_facility_beds = Column(Integer, default=0)
    monthly_footfall = Column(Integer, default=0)
    ambulance_service = Column(String(20), default="No")
    created_at = Column(DateTime, default=datetime.utcnow)

    icu_beds = relationship("ICUBed", back_populates="hospital", cascade="all, delete-orphan")



class ICUBed(Base):
    __tablename__ = "icu_beds"
    __table_args__ = (UniqueConstraint("hospital_id", "bed_type", name="uq_hosp_bed"),)
    bed_id = Column(Integer, primary_key=True, index=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.hospital_id", ondelete="CASCADE"), nullable=False)
    bed_type = Column(String(50), nullable=False)
    total_beds = Column(Integer, nullable=False)
    available_beds = Column(Integer, nullable=False)
    has_ventilator = Column(Boolean, default=False)
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    hospital = relationship("Hospital", back_populates="icu_beds")


class Ambulance(Base):
    __tablename__ = "ambulances"
    ambulance_id = Column(Integer, primary_key=True, index=True)
    vehicle_code = Column(String(50), unique=True, nullable=False)
    hospital_id = Column(Integer, ForeignKey("hospitals.hospital_id", ondelete="SET NULL"), nullable=True)
    ambulance_type = Column(String(50), nullable=False)
    status = Column(String(30), default="AVAILABLE", index=True)
    current_lat = Column(Float, nullable=False)
    current_lon = Column(Float, nullable=False)
    last_ping = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class IncidentReport(Base):
    __tablename__ = "incident_reports"
    incident_id = Column(Integer, primary_key=True, index=True)
    incident_code = Column(String(40), unique=True, nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    incident_type = Column(String(80), nullable=False)
    severity_level = Column(Integer, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    zone_name = Column(String(100))
    status = Column(String(30), default="OPEN", index=True)
    reported_at = Column(DateTime, default=datetime.utcnow)


class RoadClosure(Base):
    __tablename__ = "road_closures"
    closure_id = Column(Integer, primary_key=True, index=True)
    road_name = Column(String(255), unique=True, nullable=False)
    reason = Column(String(150))
    center_lat = Column(Float, nullable=False)
    center_lon = Column(Float, nullable=False)
    radius_km = Column(Float, default=0.5)
    is_active = Column(Boolean, default=True)
    reported_at = Column(DateTime, default=datetime.utcnow)


class DispatchLog(Base):
    __tablename__ = "dispatch_logs"
    dispatch_id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, ForeignKey("incident_reports.incident_id", ondelete="CASCADE"), nullable=False)
    hospital_id = Column(Integer, ForeignKey("hospitals.hospital_id"))
    ambulance_id = Column(Integer, ForeignKey("ambulances.ambulance_id"))
    bed_type_reserved = Column(String(50))
    distance_km = Column(Float)
    surge_risk_pct = Column(Float)
    ai_rationale = Column(Text)
    sop_reference = Column(Text)
    approved_by = Column(String(100))
    dispatch_status = Column(String(30), default="PENDING_HITL")
    created_at = Column(DateTime, default=datetime.utcnow)
    approved_at = Column(DateTime, nullable=True)


class AuditEvaluation(Base):
    __tablename__ = "audit_evaluations"
    eval_id = Column(Integer, primary_key=True, index=True)
    dispatch_id = Column(Integer, ForeignKey("dispatch_logs.dispatch_id", ondelete="CASCADE"), nullable=False)
    groundedness_score = Column(Numeric(4, 2))
    safety_score = Column(Numeric(4, 2))
    sop_citation_match = Column(Boolean, default=False)
    evaluated_at = Column(DateTime, default=datetime.utcnow)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
