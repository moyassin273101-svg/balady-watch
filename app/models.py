"""Database schema for Balady Watch (multi-tenant license tracker)."""
from datetime import date, datetime
from sqlalchemy import (Column, Date, DateTime, ForeignKey, Integer, String,
                        Text, create_engine)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
import os

DB_URL = os.getenv("DATABASE_URL", "sqlite:///balady_watch.db")
engine = create_engine(DB_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

LICENSE_TYPES = ["balady", "civil_defense", "commercial_register", "signboard", "other"]


class Company(Base):
    __tablename__ = "companies"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    branches = relationship("Branch", back_populates="company")


class Branch(Base):
    __tablename__ = "branches"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    code = Column(String, nullable=False)
    name = Column(String, nullable=False)
    city = Column(String)
    municipality = Column(String)
    manager_name = Column(String)
    manager_phone = Column(String)
    company = relationship("Company", back_populates="branches")
    licenses = relationship("License", back_populates="branch")


class License(Base):
    __tablename__ = "licenses"
    id = Column(Integer, primary_key=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    type = Column(String, nullable=False)          # one of LICENSE_TYPES
    number = Column(String)
    issue_date = Column(Date)
    expiry_date = Column(Date, nullable=False)
    status = Column(String, default="active")      # active / renewing / expired
    source_file = Column(String)
    branch = relationship("Branch", back_populates="licenses")
    alerts = relationship("Alert", back_populates="license")

    def days_left(self, today: date | None = None) -> int:
        return (self.expiry_date - (today or date.today())).days


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    license_id = Column(Integer, ForeignKey("licenses.id"), nullable=False)
    level = Column(String, nullable=False)         # info / warn / escalate / critical
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    license = relationship("License", back_populates="alerts")


class RenewalJob(Base):
    __tablename__ = "renewal_jobs"
    id = Column(Integer, primary_key=True)
    license_id = Column(Integer, ForeignKey("licenses.id"), nullable=False)
    status = Column(String, default="queued")      # queued / waiting_approval / done / failed
    log = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


def init_db():
    Base.metadata.create_all(engine)
