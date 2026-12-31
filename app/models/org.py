"""Organisation: companies, regions and branches."""
from sqlalchemy import JSON, Boolean, Column, ForeignKey, Integer, String, UniqueConstraint, true
from sqlalchemy.orm import relationship, synonym

from app.db import Base
from app.models.tenancy import TenantScoped


class Company(TenantScoped, Base):
    __tablename__ = "companies"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    # Commercial Register number. One CR covers several branches: never a branch's key.
    cr_number = Column(String(10))
    branches = relationship("Branch", back_populates="company")


class Region(TenantScoped, Base):
    __tablename__ = "regions"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_regions_tenant_id_code"),)
    id = Column(Integer, primary_key=True)
    code = Column(String(32), nullable=False)
    name = Column(String, nullable=False)
    branches = relationship("Branch", back_populates="region")


class Branch(TenantScoped, Base):
    __tablename__ = "branches"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_branches_tenant_id_code"),)
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    region_id = Column(Integer, ForeignKey("regions.id"), nullable=True)
    code = Column(String, nullable=False)
    name = Column(String, nullable=False)
    city = Column(String)
    municipality = Column(String)
    manager_name = Column(String)
    manager_phone = Column(String)
    # A branch is never deleted (its licenses and cases are history): a closed branch is
    # deactivated. No new case opens and no new license is added for it.
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())
    # Descriptive fields of the owner's master sheet (opening date, showroom state, areas,
    # CR number, license class, signboard size): {key: text}, keys in
    # app.services.master_sheet.ATTRIBUTES. Shown, never used by a rule.
    attributes = Column(JSON)
    masar_branch_name = Column(String(200))   # the branch's name in Masar's list (§j.1)
    company = relationship("Company", back_populates="branches")
    region = relationship("Region", back_populates="branches")
    assets = relationship("Asset", back_populates="branch")
    licenses = synonym("assets")  # pre-v2 name, used by rules and the Streamlit dashboard
