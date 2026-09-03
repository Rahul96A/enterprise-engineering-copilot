"""Idempotent synthetic seed. Primary demo: Northstar Energy premature HV-900 valve failure."""

from __future__ import annotations

import os
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from engineering_copilot.auth.security import hash_password
from engineering_copilot.bootstrap import seed_agents, seed_lifecycle_workflow, seed_system_roles
from engineering_copilot.config import get_settings, reset_settings_cache
from engineering_copilot.db.base import Base
from engineering_copilot.db.session import get_sync_engine, get_sync_session_factory, reset_engines
from engineering_copilot.documents.service import upload_document
from engineering_copilot.knowledge.service import upsert_entity, upsert_relationship
from engineering_copilot.models import *  # noqa: F403
from engineering_copilot.shared.ids import new_id

DEMO_PASSWORD = "ChangeMe!Engineering1"
DT = datetime


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def main() -> None:
    reset_settings_cache()
    reset_engines()
    engine = get_sync_engine()
    Base.metadata.create_all(engine)
    with get_sync_session_factory()() as session:
        seed_all(session)
        session.commit()
    print("Seed complete. Demo login:  emma.reed@helios.example  /  ChangeMe!Engineering1")
    print("Organization slug: helios")


def seed_all(session: Session) -> dict[str, UUID]:
    ids: dict[str, UUID] = {}
    helios = _org(session, "Helios Industrial Systems", "helios")
    atlas = _org(session, "Atlas Marine Systems", "atlas")
    meridian = _org(session, "Meridian Aerospace", "meridian")
    ids["helios"] = helios.id
    ids["atlas"] = atlas.id
    ids["meridian"] = meridian.id

    for org in (helios, atlas, meridian):
        seed_system_roles(session, org.id)
        seed_agents(session, org.id)
        seed_lifecycle_workflow(session, org.id)

    users = _helios_users(session, helios.id)
    ids.update({f"user_{k}": v.id for k, v in users.items()})
    _atlas_users(session, atlas.id)
    _meridian_users(session, meridian.id)

    ctx_ids = _helios_engineering(session, helios.id, users)
    ids.update(ctx_ids)
    _atlas_engineering(session, atlas.id)
    _meridian_engineering(session, meridian.id)
    return ids


def _org(session: Session, name: str, slug: str) -> Organization:
    row = session.query(Organization).filter(Organization.slug == slug).first()
    if row:
        return row
    row = Organization(id=new_id(), name=name, slug=slug, status="active", settings={})
    session.add(row)
    session.flush()
    session.add(Workspace(id=new_id(), organization_id=row.id, name="Engineering", slug="engineering"))
    session.flush()
    return row


def _user(session: Session, org_id: UUID, email: str, name: str, role_code: str, super_admin: bool = False) -> User:
    row = session.query(User).filter(User.organization_id == org_id, User.email == email).first()
    if row:
        if row.full_name != name:
            row.full_name = name
        return row
    row = User(
        id=new_id(),
        organization_id=org_id,
        email=email,
        full_name=name,
        password_hash=hash_password(DEMO_PASSWORD),
        status="active",
        is_super_admin=super_admin,
    )
    session.add(row)
    session.flush()
    role = session.query(Role).filter(Role.organization_id == org_id, Role.code == role_code).first()
    if role:
        session.add(UserRole(id=new_id(), organization_id=org_id, user_id=row.id, role_id=role.id))
    session.flush()
    return row


def _helios_users(session: Session, org_id: UUID) -> dict[str, User]:
    return {
        "admin": _user(session, org_id, "ava.chen@helios.example", "Ava Chen", "ORG_ADMIN", super_admin=True),
        "manager": _user(session, org_id, "marcus.holt@helios.example", "Marcus Holt", "ENGINEERING_MANAGER"),
        "engineer": _user(session, org_id, "emma.reed@helios.example", "Rahul Madhav", "ENGINEER"),
        "quality": _user(session, org_id, "nina.okonkwo@helios.example", "Nina Okonkwo", "QUALITY_ENGINEER"),
        "support": _user(session, org_id, "diego.alvarez@helios.example", "Diego Alvarez", "SUPPORT_ENGINEER"),
        "viewer": _user(session, org_id, "priya.shah@helios.example", "Priya Shah", "VIEWER"),
    }


def _atlas_users(session: Session, org_id: UUID) -> None:
    _user(session, org_id, "admin@atlas.example", "Atlas Admin", "ORG_ADMIN")
    _user(session, org_id, "eng@atlas.example", "Jordan Hale", "ENGINEER")


def _meridian_users(session: Session, org_id: UUID) -> None:
    _user(session, org_id, "admin@meridian.example", "Meridian Admin", "ORG_ADMIN")
    _user(session, org_id, "eng@meridian.example", "Samir Patel", "ENGINEER")


def _helios_engineering(session: Session, org_id: UUID, users: dict[str, User]) -> dict[str, UUID]:
    ctx = _DummyCtx(org_id, users["engineer"].id)
    customer = _add(
        session,
        Customer(
            organization_id=org_id,
            code="CUST-NORTHSTAR",
            name="Northstar Energy",
            industry="oil-and-gas",
            region="Gulf of Mexico",
            account_owner="Diego Alvarez",
        ),
    )
    product = _add(
        session,
        Product(
            organization_id=org_id,
            code="HV-900",
            name="HV-900 High-Pressure Control Valve",
            family="Control Valves",
            lifecycle_state="released",
            owner_id=users["manager"].id,
            description="Sour-service control valve for offshore production trees.",
        ),
    )
    pv = _add(
        session,
        Product(
            organization_id=org_id,
            code="PV-210",
            name="PV-210 Pressure Vessel",
            family="Vessels",
            lifecycle_state="released",
        ),
    )
    fm = _add(
        session,
        Product(
            organization_id=org_id,
            code="FM-440",
            name="FM-440 Flow Meter",
            family="Instrumentation",
            lifecycle_state="development",
        ),
    )
    ver_a = _add(
        session,
        ProductVersion(
            organization_id=org_id,
            code="HV-900-A",
            name="HV-900 Rev A",
            product_id=product.id,
            version_label="A",
            released_at=_dt("2024-04-15"),
        ),
    )
    ver_b = _add(
        session,
        ProductVersion(
            organization_id=org_id,
            code="HV-900-B",
            name="HV-900 Rev B",
            product_id=product.id,
            version_label="B",
            released_at=_dt("2024-11-20"),
        ),
    )
    opp = _add(
        session,
        Opportunity(
            organization_id=org_id,
            code="OPP-BRAVO",
            name="Platform Bravo valve replacement",
            customer_id=customer.id,
            product_id=product.id,
            stage="won",
            value_usd=Decimal("2400000"),
        ),
    )
    project = _add(
        session,
        Project(
            organization_id=org_id,
            code="PRJ-BRAVO",
            name="Bravo HV-900 Program",
            product_id=product.id,
            customer_id=customer.id,
            manager_id=users["manager"].id,
            phase="support",
            start_date=date(2023, 11, 1),
        ),
    )
    sys_trim = _add(
        session,
        System(organization_id=org_id, code="SYS-TRIM", name="Trim Assembly", product_id=product.id),
    )
    sys_body = _add(
        session,
        System(organization_id=org_id, code="SYS-BODY", name="Body Assembly", product_id=product.id),
    )
    seat = _add(
        session,
        Component(
            organization_id=org_id,
            code="VS-900",
            name="Valve Seat Assembly",
            product_id=product.id,
            system_id=sys_trim.id,
            part_number="VS-900",
            material="Stellite 6 (Rev A) / 316SS (Rev B)",
            criticality="safety",
            description="Primary sealing seat. Material change in ECO-492.",
        ),
    )
    stem = _add(
        session,
        Component(
            organization_id=org_id,
            code="ST-900",
            name="Valve Stem",
            product_id=product.id,
            system_id=sys_trim.id,
            part_number="ST-900",
            material="17-4PH",
            criticality="critical",
        ),
    )
    packing = _add(
        session,
        Component(
            organization_id=org_id,
            code="PK-900",
            name="Stem Packing",
            product_id=product.id,
            system_id=sys_body.id,
            part_number="PK-900",
            material="Graphite",
            criticality="standard",
        ),
    )
    drawing = _add(
        session,
        Drawing(
            organization_id=org_id,
            code="DWG-VS-900",
            name="Valve Seat Detail Drawing",
            product_id=product.id,
            component_id=seat.id,
            drawing_number="DWG-VS-900",
            drawing_type="detail",
        ),
    )
    rev_a = _add(
        session,
        DrawingRevision(
            organization_id=org_id,
            code="DWG-VS-900-A",
            name="Rev A — Stellite 6 seat",
            drawing_id=drawing.id,
            revision_code="A",
            version_number=1,
            effective_date=date(2024, 4, 15),
            status="RELEASED",
            change_summary="Initial production release. Stellite 6 hardfacing.",
            approved_by_id=users["manager"].id,
            approved_at=_dt("2024-04-12"),
        ),
    )
    rev_b = _add(
        session,
        DrawingRevision(
            organization_id=org_id,
            code="DWG-VS-900-B",
            name="Rev B — 316 stainless seat",
            drawing_id=drawing.id,
            revision_code="B",
            version_number=2,
            effective_date=date(2024, 11, 20),
            supersedes_revision_id=rev_a.id,
            status="RELEASED",
            change_summary="ECO-492 cost reduction: seat material Stellite 6 → 316SS.",
            approved_by_id=users["manager"].id,
            approved_at=_dt("2024-11-18"),
        ),
    )
    drawing.current_revision_id = rev_b.id

    reqs = {}
    for code, name, statement, flags in [
        (
            "REQ-182",
            "Seat pressure-temperature life",
            "The valve seat shall withstand 5000 psi at 400°F continuously for 10 years in sour service without loss of Class V shutoff.",
            [],
        ),
        (
            "REQ-194",
            "MTBF",
            "Mean time between failure of the trim assembly shall be greater than or equal to 50,000 hours.",
            [],
        ),
        (
            "REQ-217",
            "Seat leakage class",
            "Seat leakage shall meet ANSI/FCI 70-2 Class V throughout the qualified life.",
            [],
        ),
        (
            "REQ-088",
            "NACE materials",
            "All wetted metallic materials shall be NACE MR0175 / ISO 15156 compliant for sour service.",
            [],
        ),
        (
            "REQ-044",
            "Maintainability",
            "The seat shall be field-replaceable without removing the valve body from the line.",
            ["vague:field-replaceable"],
        ),
    ]:
        reqs[code] = _add(
            session,
            Requirement(
                organization_id=org_id,
                code=code,
                name=name,
                statement=statement,
                product_id=product.id,
                requirement_type="performance" if code != "REQ-088" else "compliance",
                priority="must",
                verification_method="test",
                acceptance_criteria=statement,
                source="Northstar Energy RFQ / Helios product spec",
                ambiguity_flags=flags,
                status="approved",
            ),
        )

    spec = _add(
        session,
        Specification(
            organization_id=org_id,
            code="SPEC-SEAT-MAT",
            name="Valve Seat Material Specification",
            product_id=product.id,
            spec_type="material",
            body="Rev A: Stellite 6 hardfacing on 316 substrate. Rev B (ECO-492): solid 316SS. Hardness and galling resistance reduced.",
            status="released",
        ),
    )
    test_a = _add(
        session,
        Test(
            organization_id=org_id,
            code="TR-551",
            name="Rev A accelerated seat wear test",
            product_id=product.id,
            requirement_id=reqs["REQ-182"].id,
            test_type="validation",
            procedure="500 hour sand slurry at 400F / 5000 psi.",
            status="complete",
        ),
    )
    _add(
        session,
        TestResult(
            organization_id=org_id,
            code="TR-551-R",
            name="TR-551 pass",
            test_id=test_a.id,
            outcome="pass",
            executed_at=_dt("2024-07-10"),
            summary="Stellite 6 seat wear within 8% of allowance. Class V leakage maintained.",
            drawing_revision_id=rev_a.id,
            status="complete",
        ),
    )
    test_b = _add(
        session,
        Test(
            organization_id=org_id,
            code="TR-612",
            name="Rev B accelerated seat wear test",
            product_id=product.id,
            requirement_id=reqs["REQ-182"].id,
            test_type="validation",
            procedure="Same as TR-551 on 316SS seat.",
            status="complete",
        ),
    )
    _add(
        session,
        TestResult(
            organization_id=org_id,
            code="TR-612-R",
            name="TR-612 conditional pass",
            test_id=test_b.id,
            outcome="conditional",
            executed_at=_dt("2024-10-28"),
            summary="316SS seat exhibited 3.4x wear vs Stellite 6. Leakage approached Class V limit at end of test. Conditional pass with field monitoring.",
            drawing_revision_id=rev_b.id,
            status="complete",
        ),
    )
    ncr118 = _add(
        session,
        NCR(
            organization_id=org_id,
            code="NCR-118",
            name="Premature seat wear — field trial",
            product_id=product.id,
            component_id=seat.id,
            severity="minor",
            summary="2024-09 field trial unit showed early wear marks on Stellite seat after sand production event. Disposition: use as-is; monitor.",
            opened_at=_dt("2024-09-12"),
            status="closed",
            disposition="use_as_is",
        ),
    )
    fail_trial = _add(
        session,
        Failure(
            organization_id=org_id,
            code="FAIL-118",
            name="Early seat wear marks",
            product_id=product.id,
            component_id=seat.id,
            customer_id=customer.id,
            failure_mode="abrasive_wear",
            severity="minor",
            occurred_at=_dt("2024-09-08"),
            root_cause="Sand production transient; Stellite still within life.",
            status="closed",
        ),
    )
    ncr118.failure_id = fail_trial.id
    ncr203 = _add(
        session,
        NCR(
            organization_id=org_id,
            code="NCR-203",
            name="Seat erosion after ECO-492 first production batch",
            product_id=product.id,
            component_id=seat.id,
            severity="major",
            summary="January 2025: first HV-900 Rev B production seats showed erosion and leakage above Class V after 1,400 hours in sandy sour service.",
            opened_at=_dt("2025-01-18"),
            status="open",
            disposition="pending",
        ),
    )
    fail_b = _add(
        session,
        Failure(
            organization_id=org_id,
            code="FAIL-203",
            name="316SS seat erosion",
            product_id=product.id,
            component_id=seat.id,
            customer_id=customer.id,
            failure_mode="erosive_wear",
            severity="major",
            occurred_at=_dt("2025-01-12"),
            root_cause="Material change ECO-492 reduced hardness; TR-612 had already shown 3.4x wear.",
            status="open",
        ),
    )
    ncr203.failure_id = fail_b.id
    capa = _add(
        session,
        CAPA(
            organization_id=org_id,
            code="CAPA-44",
            name="Restore qualified seat material",
            ncr_id=ncr203.id,
            action_type="corrective",
            action="Evaluate reversing ECO-492 seat material to Stellite 6 or qualified equivalent. Stop further 316SS seat shipments to sandy service.",
            owner_id=users["quality"].id,
            due_date=date(2025, 4, 30),
            status="open",
        ),
    )
    eco = _add(
        session,
        ECO(
            organization_id=org_id,
            code="ECO-492",
            name="Seat material cost reduction",
            product_id=product.id,
            change_type="material",
            reason="Reduce unit cost by replacing Stellite 6 hardfacing with solid 316 stainless steel seat.",
            proposed_change="Change DWG-VS-900 Rev A to Rev B. Seat material Stellite 6 → 316SS. Update SPEC-SEAT-MAT and BOM.",
            impact_summary="Affects HV-900 trim, REQ-182, REQ-194, REQ-217, TR-551 baseline, SOP-VALVE-SEAT-INSTALL, Northstar Energy installed base after Nov 2024.",
            status="implemented",
            ncr_id=ncr118.id,
            approved_by_id=users["manager"].id,
            approved_at=_dt("2024-11-18"),
            implemented_at=_dt("2024-11-20"),
        ),
    )
    sop = _add(
        session,
        SOP(
            organization_id=org_id,
            code="SOP-VALVE-SEAT-INSTALL",
            name="HV-900 seat installation",
            product_id=product.id,
            process_area="assembly",
            body="Torque sequence 1-2-3. Inspect seating surface for galling. Rev B 316SS seats require anti-seize on threads. Do not mix Rev A and Rev B seats in the same bill.",
            revision_code="B",
            status="released",
        ),
    )
    supplier = _add(
        session,
        Supplier(
            organization_id=org_id,
            code="SUP-HARDALLOY",
            name="Hardalloy Surfaces Ltd",
            category="hardfacing",
            country="UK",
            approved=True,
        ),
    )
    release_b = _add(
        session,
        Release(
            organization_id=org_id,
            code="REL-HV900-B",
            name="HV-900 production release B",
            product_id=product.id,
            product_version_id=ver_b.id,
            released_at=_dt("2024-11-20"),
            release_type="production",
            status="released",
        ),
    )
    ticket = _add(
        session,
        CustomerTicket(
            organization_id=org_id,
            code="TKT-8841",
            name="Premature valve failure — Platform Bravo",
            customer_id=customer.id,
            product_id=product.id,
            component_id=seat.id,
            failure_id=fail_b.id,
            severity="critical",
            body=(
                "Northstar Energy reports premature failure of HV-900 control valve on Platform Bravo well B-14. "
                "Valve lost Class V shutoff after approximately five months. Sand production present. "
                "Serial appears to be Rev B seat (shipped after November 2024). Request engineering assessment: "
                "what changed, has this failed before, which products/requirements are affected, recommended action."
            ),
            opened_at=_dt("2025-03-04"),
            assigned_to_id=users["support"].id,
            status="open",
        ),
    )
    decision = _add(
        session,
        EngineeringDecision(
            organization_id=org_id,
            code="ED-77",
            name="Select Stellite 6 for sour sandy service",
            product_id=product.id,
            decision="Use Stellite 6 hardfaced seat for HV-900 in sour service with potential sand.",
            context="Northstar Energy wells can produce formation sand. 316SS galls and erodes in slurry.",
            alternatives="316SS solid seat (lower cost); tungsten carbide insert (higher cost, longer lead).",
            reason="Stellite 6 provides required hardness and galling resistance to meet REQ-182 and REQ-217 with NACE-compliant chemistry.",
            decision_maker_id=users["manager"].id,
            decided_at=_dt("2023-12-02"),
            status="active",
        ),
    )
    meeting = _add(
        session,
        Meeting(
            organization_id=org_id,
            code="MTG-DR-492",
            name="ECO-492 design review",
            product_id=product.id,
            meeting_type="design_review",
            held_at=_dt("2024-11-05"),
            attendees=["Marcus Holt", "Rahul Madhav", "Nina Okonkwo"],
            notes="Cost reduction reviewed. TR-612 not yet complete at approval meeting; follow-up promised.",
            decisions="Proceed with 316SS seat pending TR-612. Quality dissent recorded by N. Okonkwo.",
            status="complete",
        ),
    )
    bom = _add(
        session,
        BOM(
            organization_id=org_id,
            code="BOM-HV-900-B",
            name="HV-900 BOM Rev B",
            product_id=product.id,
            product_version_id=ver_b.id,
            revision_code="B",
            status="released",
        ),
    )
    for comp, qty, find in [(seat, 1, "10"), (stem, 1, "20"), (packing, 2, "30")]:
        session.add(
            BOMItem(
                organization_id=org_id,
                bom_id=bom.id,
                component_id=comp.id,
                quantity=Decimal(qty),
                find_number=find,
            )
        )

    # Graph
    nodes = {}

    def node(etype: str, obj, **props):
        n = upsert_entity(
            session,
            organization_id=org_id,
            entity_type=etype,
            source_id=obj.id,
            code=obj.code,
            name=obj.name,
            status=obj.status,
            summary=getattr(obj, "description", None) or getattr(obj, "summary", None) or getattr(obj, "statement", None),
            properties={"date": props.get("date"), **{k: v for k, v in props.items() if k != "date"}},
        )
        nodes[obj.code] = n
        return n

    node("customer", customer)
    node("opportunity", opp)
    node("product", product)
    node("product", pv)
    node("product", fm)
    node("product_version", ver_a, date="2024-04-15")
    node("product_version", ver_b, date="2024-11-20")
    node("project", project)
    node("system", sys_trim)
    node("system", sys_body)
    node("component", seat)
    node("component", stem)
    node("component", packing)
    node("drawing", drawing)
    node("drawing_revision", rev_a, date="2024-04-15")
    node("drawing_revision", rev_b, date="2024-11-20")
    for r in reqs.values():
        node("requirement", r)
    node("specification", spec)
    node("test", test_a, date="2024-07-10")
    node("test", test_b, date="2024-10-28")
    node("ncr", ncr118, date="2024-09-12")
    node("ncr", ncr203, date="2025-01-18")
    node("failure", fail_trial, date="2024-09-08")
    node("failure", fail_b, date="2025-01-12")
    node("capa", capa, date="2025-01-20")
    node("eco", eco, date="2024-11-20")
    node("sop", sop)
    node("supplier", supplier)
    node("release", release_b, date="2024-11-20")
    node("customer_ticket", ticket, date="2025-03-04")
    node("engineering_decision", decision, date="2023-12-02")
    node("meeting", meeting, date="2024-11-05")
    node("bom", bom)

    def rel(a, b, t):
        upsert_relationship(
            session,
            organization_id=org_id,
            from_entity_id=nodes[a].id,
            to_entity_id=nodes[b].id,
            relationship_type=t,
        )

    rel("CUST-NORTHSTAR", "OPP-BRAVO", "CUSTOMER_HAS_OPPORTUNITY")
    rel("OPP-BRAVO", "HV-900", "OPPORTUNITY_FOR_PRODUCT")
    rel("PRJ-BRAVO", "HV-900", "PROJECT_FOR_PRODUCT")
    rel("PRJ-BRAVO", "CUST-NORTHSTAR", "PROJECT_FOR_CUSTOMER")
    rel("HV-900", "HV-900-A", "PRODUCT_HAS_VERSION")
    rel("HV-900", "HV-900-B", "PRODUCT_HAS_VERSION")
    rel("HV-900", "SYS-TRIM", "PRODUCT_HAS_SYSTEM")
    rel("HV-900", "SYS-BODY", "PRODUCT_HAS_SYSTEM")
    rel("SYS-TRIM", "VS-900", "SYSTEM_HAS_COMPONENT")
    rel("SYS-TRIM", "ST-900", "SYSTEM_HAS_COMPONENT")
    rel("SYS-BODY", "PK-900", "SYSTEM_HAS_COMPONENT")
    rel("VS-900", "DWG-VS-900", "COMPONENT_HAS_DRAWING")
    rel("DWG-VS-900", "DWG-VS-900-A", "DRAWING_HAS_REVISION")
    rel("DWG-VS-900", "DWG-VS-900-B", "DRAWING_HAS_REVISION")
    rel("DWG-VS-900-B", "DWG-VS-900-A", "REVISION_SUPERSEDES_REVISION")
    for code in reqs:
        rel("HV-900", code, "PRODUCT_HAS_REQUIREMENT")
    rel("REQ-182", "TR-551", "REQUIREMENT_VALIDATED_BY_TEST")
    rel("REQ-182", "TR-612", "REQUIREMENT_VALIDATED_BY_TEST")
    rel("REQ-182", "ECO-492", "REQUIREMENT_AFFECTED_BY_CHANGE")
    rel("REQ-194", "ECO-492", "REQUIREMENT_AFFECTED_BY_CHANGE")
    rel("REQ-217", "ECO-492", "REQUIREMENT_AFFECTED_BY_CHANGE")
    rel("VS-900", "FAIL-118", "COMPONENT_HAS_FAILURE")
    rel("VS-900", "FAIL-203", "COMPONENT_HAS_FAILURE")
    rel("FAIL-118", "NCR-118", "FAILURE_RELATED_TO_NCR")
    rel("FAIL-203", "NCR-203", "FAILURE_RELATED_TO_NCR")
    rel("NCR-203", "CAPA-44", "NCR_HAS_CAPA")
    rel("NCR-118", "ECO-492", "NCR_RESULTED_IN_ECO")
    rel("ECO-492", "DWG-VS-900-B", "ECO_CHANGED_REVISION")
    rel("ECO-492", "HV-900", "ECO_AFFECTS_PRODUCT")
    rel("ECO-492", "VS-900", "ECO_AFFECTS_COMPONENT")
    rel("ECO-492", "REQ-182", "ECO_AFFECTS_REQUIREMENT")
    rel("ECO-492", "REQ-194", "ECO_AFFECTS_REQUIREMENT")
    rel("ECO-492", "REQ-217", "ECO_AFFECTS_REQUIREMENT")
    rel("ECO-492", "TR-612", "ECO_AFFECTS_TEST")
    rel("ECO-492", "SOP-VALVE-SEAT-INSTALL", "ECO_AFFECTS_SOP")
    rel("ECO-492", "SUP-HARDALLOY", "ECO_AFFECTS_SUPPLIER")
    rel("ECO-492", "REL-HV900-B", "ECO_AFFECTS_RELEASE")
    rel("HV-900", "SOP-VALVE-SEAT-INSTALL", "PRODUCT_HAS_SOP")
    rel("CUST-NORTHSTAR", "TKT-8841", "CUSTOMER_HAS_TICKET")
    rel("TKT-8841", "HV-900", "TICKET_RELATES_TO_PRODUCT")
    rel("TKT-8841", "FAIL-203", "TICKET_RELATES_TO_FAILURE")
    rel("TKT-8841", "VS-900", "TICKET_RELATES_TO_COMPONENT")
    rel("ED-77", "HV-900", "DECISION_RELATES_TO_PRODUCT")
    rel("ED-77", "REQ-182", "DECISION_RELATES_TO_REQUIREMENT")
    rel("ED-77", "VS-900", "DECISION_RELATES_TO_COMPONENT")
    rel("MTG-DR-492", "HV-900", "MEETING_ABOUT_PRODUCT")
    rel("HV-900", "BOM-HV-900-B", "PRODUCT_HAS_BOM")
    rel("BOM-HV-900-B", "VS-900", "BOM_CONTAINS_COMPONENT")

    # Documents — processed inline so search and citations work
    docs = {
        "eco": (
            "ECO-492 Seat Material Cost Reduction.txt",
            "ECO-492\nEngineering Change Order\nProduct: HV-900 High-Pressure Control Valve\n"
            "Change: Seat material Stellite 6 (DWG-VS-900 Rev A) to 316 stainless steel (DWG-VS-900 Rev B).\n"
            "Reason: unit cost reduction.\n"
            "Affected requirements: REQ-182 seat life, REQ-194 MTBF, REQ-217 Class V leakage.\n"
            "Affected tests: TR-551 (Rev A baseline pass), TR-612 (Rev B conditional pass, 3.4x wear).\n"
            "Quality note: N. Okonkwo dissented pending TR-612 completion.\n"
            "Implemented 2024-11-20. Supplier Hardalloy Surfaces Ltd hardfacing no longer required for Rev B.\n",
        ),
        "ncr": (
            "NCR-203 Seat Erosion.txt",
            "NCR-203\nNonconformance Report\nComponent: VS-900 Valve Seat Assembly\n"
            "Failure mode: erosive wear of 316SS seat after ECO-492.\n"
            "Related failure FAIL-203. Related ECO-492. Related prior NCR-118 (Stellite, minor).\n"
            "Corrective action CAPA-44: consider reversing material to Stellite 6.\n"
            "Product HV-900 Rev B. Customer Northstar Energy.\n",
        ),
        "ticket": (
            "TKT-8841 Platform Bravo.txt",
            "Customer Ticket TKT-8841\nCustomer: Northstar Energy\nAsset: Platform Bravo well B-14\n"
            "Product: HV-900 control valve, suspected Rev B seat shipped after November 2024.\n"
            "Issue: premature loss of Class V shutoff after ~5 months with sand production.\n"
            "Questions: What changed? Has this failed before? Which products are affected? "
            "Which requirements are affected? What engineering action is recommended?\n",
        ),
        "decision": (
            "ED-77 Stellite Decision.txt",
            "Engineering Decision ED-77 dated 2023-12-02\n"
            "Decision: Use Stellite 6 hardfaced seat for HV-900 sour sandy service.\n"
            "Reason: hardness and galling resistance required to meet REQ-182 and REQ-217.\n"
            "Alternatives rejected: 316SS (erosive wear), tungsten carbide (cost/lead time).\n"
            "Decision maker: Marcus Holt.\n",
        ),
        "test": (
            "TR-612 Wear Test.txt",
            "Test Report TR-612\nRev B 316SS seat accelerated wear.\n"
            "Result: CONDITIONAL PASS. Wear 3.4 times Rev A Stellite 6 (TR-551).\n"
            "Leakage approached ANSI/FCI 70-2 Class V limit. Field monitoring required.\n"
            "Requirement traced: REQ-182, REQ-217.\nDrawing revision: DWG-VS-900 Rev B.\n",
        ),
        "req": (
            "HV-900 Requirements.txt",
            "HV-900 Requirements Specification\n"
            "REQ-182 The valve seat shall withstand 5000 psi at 400F for 10 years.\n"
            "REQ-194 MTBF of trim assembly >= 50,000 hours.\n"
            "REQ-217 Seat leakage Class V per ANSI/FCI 70-2.\n"
            "REQ-088 Wetted metals NACE MR0175 compliant.\n"
            "REQ-044 Seat shall be field-replaceable.\n",
        ),
    }
    from engineering_copilot.auth.context import TenantContext

    tctx = TenantContext(
        user_id=users["engineer"].id,
        organization_id=org_id,
        email=users["engineer"].email,
        full_name=users["engineer"].full_name,
        permissions={"documents.create", "documents.read", "documents.update", "search.read", "knowledge.read"},
    )
    for key, (filename, body) in docs.items():
        existing = session.query(Document).filter(Document.organization_id == org_id, Document.filename == filename).first()
        if existing:
            continue
        upload_document(
            session,
            tctx,
            filename=filename,
            data=body.encode("utf-8"),
            title=filename.replace(".txt", ""),
            product_id=product.id,
            project_id=project.id,
            process_inline=True,
        )

    # Workflow instance for the Bravo program
    from engineering_copilot.workflow.engine import start_instance

    if not session.query(WorkflowInstance).filter(WorkflowInstance.organization_id == org_id).first():
        try:
            start_instance(
                session,
                tctx if False else _WfCtx(org_id, users["manager"].id, users["manager"].email, users["manager"].full_name),
                workflow_slug="engineering-lifecycle",
                title="HV-900 Bravo lifecycle",
                product_id=product.id,
                project_id=project.id,
            )
        except Exception:
            pass

    if not session.query(FeatureFlag).filter(FeatureFlag.organization_id == org_id, FeatureFlag.key == "demo_scenario").first():
        session.add(
            FeatureFlag(organization_id=org_id, key="demo_scenario", enabled=True, payload={"ticket": "TKT-8841", "eco": "ECO-492"})
        )
    if not session.query(Quota).filter(Quota.organization_id == org_id, Quota.metric == "agent_runs").first():
        session.add(Quota(organization_id=org_id, metric="agent_runs", limit_value=500, period="day", used=0))
    if not session.query(Integration).filter(Integration.organization_id == org_id, Integration.name == "Local inbox").first():
        session.add(
            Integration(
                organization_id=org_id,
                connector_type="filesystem",
                name="Local inbox",
                status="configured",
                config={"root": "./data/inbox"},
                enabled=True,
            )
        )
    session.flush()
    return {
        "product": product.id,
        "ticket": ticket.id,
        "eco": eco.id,
        "ncr203": ncr203.id,
        "customer": customer.id,
        "seat": seat.id,
    }


def _atlas_engineering(session: Session, org_id: UUID) -> None:
    p = _add(session, Product(organization_id=org_id, code="HP-12", name="Hull Pump HP-12", family="Pumps"))
    upsert_entity(
        session, organization_id=org_id, entity_type="product", source_id=p.id, code=p.code, name=p.name, status="active"
    )


def _meridian_engineering(session: Session, org_id: UUID) -> None:
    p = _add(session, Product(organization_id=org_id, code="ACT-9", name="Actuator ACT-9", family="Actuation"))
    upsert_entity(
        session, organization_id=org_id, entity_type="product", source_id=p.id, code=p.code, name=p.name, status="active"
    )


def _add(session: Session, obj):
    existing = (
        session.query(obj.__class__)
        .filter(obj.__class__.organization_id == obj.organization_id, obj.__class__.code == obj.code)
        .first()
    )
    if existing:
        return existing
    if getattr(obj, "id", None) is None:
        obj.id = new_id()
    session.add(obj)
    session.flush()
    return obj


class _DummyCtx:
    def __init__(self, org_id: UUID, user_id: UUID) -> None:
        self.organization_id = org_id
        self.user_id = user_id


class _WfCtx:
    def __init__(self, org_id: UUID, user_id: UUID, email: str, name: str) -> None:
        from engineering_copilot.auth.context import TenantContext

        self._c = TenantContext(
            user_id=user_id,
            organization_id=org_id,
            email=email,
            full_name=name,
            permissions={"workflows.execute", "documents.create", "search.read"},
        )

    def __getattr__(self, item):
        return getattr(self._c, item)

    def require(self, permission: str) -> None:
        self._c.require(permission)

    def has(self, permission: str) -> bool:
        return self._c.has(permission)


if __name__ == "__main__":
    main()
