"""Portfolio business rules, PDPA owner handling, Unit 360° aggregation, and Rent-Roll Importer."""
from __future__ import annotations

import csv
import io
import sqlite3
from datetime import date, timedelta
from urllib.parse import quote

import qrcode
from openpyxl import load_workbook

from db.connection import session
from repositories import audit_repo, finance_repo, maintenance_repo, operations_repo, portfolio_repo
from services import security
from services.errors import AppError

PROPERTY_TYPES = ("commercial", "retail", "residential", "mixed")
UNIT_STATUSES = ("occupied", "vacant", "expiring_90d", "renovation", "maintenance")
ENTITY_TYPES = ("individual", "corporate")

_HEADER_ALIASES = {
    "property_code": {"property_code", "prop_code", "building_code", "project_code"},
    "property_name": {"property_name", "building_name", "project_name", "property"},
    "unit_code": {"unit_code", "unit", "unit_no", "unit_number", "lot_no"},
    "floor": {"floor", "level"},
    "zone": {"zone", "wing", "block"},
    "category": {"category", "unit_type", "type"},
    "sqft": {"sqft", "area_sqft", "size_sqft", "area"},
    "base_rent_rm": {"base_rent_rm", "rent_rm", "monthly_rent", "base_rent", "rental_rm"},
    "service_charge_rm": {"service_charge_rm", "service_charge", "sc_rm"},
    "owner_name": {"owner_name", "owner", "landlord"},
    "owner_email": {"owner_email", "email"},
    "owner_phone": {"owner_phone", "phone", "contact"},
}


def list_properties() -> list[dict]:
    return portfolio_repo.list_properties()


def create_property(data: dict, actor: dict, ip: str = "") -> dict:
    code = security.sanitize_cell(data.get("code", "")).upper()
    name = security.sanitize_cell(data.get("name", ""))
    prop_type = (data.get("property_type") or "commercial").strip().lower()
    if not code or len(code) > 30:
        raise AppError(422, "Property code is required (max 30 chars).", "INVALID_CODE")
    if not name:
        raise AppError(422, "Property name is required.", "INVALID_NAME")
    if prop_type not in PROPERTY_TYPES:
        raise AppError(422, "Invalid property type.", "INVALID_TYPE")
    total_floors = int(data.get("total_floors") or 1)
    mgmt_rate = float(data.get("management_fee_rate") or 0.0)
    if total_floors < 1 or mgmt_rate < 0:
        raise AppError(422, "Invalid floors or management fee rate.", "INVALID_VALUE")

    with session(write=True) as con:
        if portfolio_repo.get_property_by_code(con, code):
            raise AppError(409, f"Property code '{code}' already exists.", "DUPLICATE_CODE")
        pid = portfolio_repo.create_property(
            con,
            code=code,
            name=name,
            property_type=prop_type,
            address=security.sanitize_cell(data.get("address", "")),
            city=security.sanitize_cell(data.get("city", "Shah Alam")),
            total_floors=total_floors,
            management_fee_rate=round(mgmt_rate, 2),
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="property_created",
            resource_type="property",
            resource_id=pid,
            detail_redacted=f"code={code}",
            ip=ip,
        )
        return portfolio_repo.get_property(con, pid)


def update_property(property_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    clean: dict = {}
    if "name" in data and data["name"] is not None:
        clean["name"] = security.sanitize_cell(data["name"])
    if "property_type" in data and data["property_type"] is not None:
        pt = str(data["property_type"]).strip().lower()
        if pt not in PROPERTY_TYPES:
            raise AppError(422, "Invalid property type.", "INVALID_TYPE")
        clean["property_type"] = pt
    if "address" in data and data["address"] is not None:
        clean["address"] = security.sanitize_cell(data["address"])
    if "city" in data and data["city"] is not None:
        clean["city"] = security.sanitize_cell(data["city"])
    if "total_floors" in data and data["total_floors"] is not None:
        if int(data["total_floors"]) < 1:
            raise AppError(422, "Total floors must be >= 1.", "INVALID_VALUE")
        clean["total_floors"] = int(data["total_floors"])
    if "management_fee_rate" in data and data["management_fee_rate"] is not None:
        if float(data["management_fee_rate"]) < 0:
            raise AppError(422, "Management fee rate must be >= 0.", "INVALID_VALUE")
        clean["management_fee_rate"] = round(float(data["management_fee_rate"]), 2)
    if "status" in data and data["status"] is not None:
        if data["status"] not in ("active", "inactive"):
            raise AppError(422, "Invalid property status.", "INVALID_STATUS")
        clean["status"] = data["status"]

    with session(write=True) as con:
        if not portfolio_repo.get_property(con, property_id):
            raise AppError(404, "Property not found.", "NOT_FOUND")
        portfolio_repo.update_property(con, property_id, clean)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="property_updated",
            resource_type="property",
            resource_id=property_id,
            ip=ip,
        )
        return portfolio_repo.get_property(con, property_id)


def delete_property(property_id: int, actor: dict, ip: str = "") -> dict:
    """Admin-only hard delete of a property and its units; blocked while leases or other records depend on it."""
    with session(write=True) as con:
        existing = portfolio_repo.get_property(con, property_id)
        if not existing:
            raise AppError(404, "Property not found.", "NOT_FOUND")
        lease_count = portfolio_repo.count_leases_for_property(con, property_id)
        if lease_count:
            raise AppError(
                409,
                f"Cannot delete property '{existing['code']}': {lease_count} lease(s) still reference its units. End or remove those leases first.",
                "DEPENDENT_RECORDS_EXIST",
            )
        unit_ids = portfolio_repo.list_unit_ids_for_property(con, property_id)
        try:
            for uid in unit_ids:
                portfolio_repo.delete_unit(con, uid)
            portfolio_repo.delete_property(con, property_id)
        except sqlite3.IntegrityError:
            raise AppError(
                409,
                f"Cannot delete property '{existing['code']}': dependent records (invoices, work orders, bookings or permits) still reference it.",
                "DEPENDENT_RECORDS_EXIST",
            )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="property_deleted",
            resource_type="property",
            resource_id=property_id,
            detail_redacted=f"code={existing['code']} units_deleted={len(unit_ids)}",
            ip=ip,
        )
        return {"id": property_id, "code": existing["code"], "units_deleted": len(unit_ids)}


def list_owners() -> list[dict]:
    return portfolio_repo.list_owners()


def create_owner(data: dict, actor: dict, ip: str = "") -> dict:
    full_name = security.sanitize_cell(data.get("full_name", ""))
    entity_type = (data.get("entity_type") or "individual").strip().lower()
    if not full_name:
        raise AppError(422, "Owner full name is required.", "INVALID_NAME")
    if entity_type not in ENTITY_TYPES:
        raise AppError(422, "Entity type must be individual or corporate.", "INVALID_TYPE")
    raw_id = str(data.get("id_number") or "").strip()
    raw_bank = str(data.get("bank_account") or "").strip()

    with session(write=True) as con:
        oid = portfolio_repo.create_owner(
            con,
            full_name=full_name,
            entity_type=entity_type,
            id_number_masked=security.mask_id(raw_id, entity_type),
            id_number_enc=security.encrypt_pii(raw_id),
            email=security.sanitize_cell(data.get("email", "")),
            phone=security.sanitize_cell(data.get("phone", "")),
            bank_name=security.sanitize_cell(data.get("bank_name", "")),
            bank_account_masked=security.mask_bank(raw_bank),
            bank_account_enc=security.encrypt_pii(raw_bank),
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="owner_created",
            resource_type="owner",
            resource_id=oid,
            ip=ip,
        )
        return portfolio_repo.get_owner(con, oid)


def update_owner(owner_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    with session(write=True) as con:
        existing = portfolio_repo.get_owner(con, owner_id)
        if not existing:
            raise AppError(404, "Owner not found.", "NOT_FOUND")
        entity_type = (data.get("entity_type") or existing["entity_type"]).strip().lower()
        if entity_type not in ENTITY_TYPES:
            raise AppError(422, "Invalid entity type.", "INVALID_TYPE")
        clean: dict = {"entity_type": entity_type}
        for k in ("full_name", "email", "phone", "bank_name"):
            if k in data and data[k] is not None:
                clean[k] = security.sanitize_cell(data[k])
        if data.get("id_number"):
            raw_id = str(data["id_number"]).strip()
            clean["id_number_masked"] = security.mask_id(raw_id, entity_type)
            clean["id_number_enc"] = security.encrypt_pii(raw_id)
        if data.get("bank_account"):
            raw_bank = str(data["bank_account"]).strip()
            clean["bank_account_masked"] = security.mask_bank(raw_bank)
            clean["bank_account_enc"] = security.encrypt_pii(raw_bank)

        portfolio_repo.update_owner(con, owner_id, clean)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="owner_updated",
            resource_type="owner",
            resource_id=owner_id,
            ip=ip,
        )
        return portfolio_repo.get_owner(con, owner_id)


def list_units(property_id: int | None = None, occupancy_status: str | None = None, search: str = "") -> list[dict]:
    if occupancy_status and occupancy_status not in UNIT_STATUSES:
        raise AppError(422, "Invalid occupancy status filter.", "INVALID_STATUS")
    return portfolio_repo.list_units(property_id=property_id, occupancy_status=occupancy_status, search=search)


def create_unit(data: dict, actor: dict, ip: str = "") -> dict:
    property_id = int(data["property_id"])
    unit_code = security.sanitize_cell(data.get("unit_code", "")).upper()
    if not unit_code:
        raise AppError(422, "Unit code is required.", "INVALID_UNIT_CODE")
    status = (data.get("occupancy_status") or "vacant").strip().lower()
    if status not in UNIT_STATUSES:
        raise AppError(422, "Invalid occupancy status.", "INVALID_STATUS")
    sqft = float(data.get("sqft") or 0.0)
    base_rent = float(data.get("base_rent_rm") or 0.0)
    sc = float(data.get("service_charge_rm") or 0.0)
    if sqft < 0 or base_rent < 0 or sc < 0:
        raise AppError(422, "Area and RM amounts must be >= 0.", "INVALID_AMOUNT")

    owner_id = data.get("owner_id")
    with session(write=True) as con:
        if not portfolio_repo.get_property(con, property_id):
            raise AppError(404, "Property not found.", "PROPERTY_NOT_FOUND")
        if owner_id is not None and not portfolio_repo.get_owner(con, int(owner_id)):
            raise AppError(404, "Owner not found.", "OWNER_NOT_FOUND")
        if portfolio_repo.get_unit_by_code(con, property_id, unit_code):
            raise AppError(409, f"Unit '{unit_code}' already exists in this property.", "DUPLICATE_UNIT")

        uid = portfolio_repo.create_unit(
            con,
            property_id=property_id,
            owner_id=int(owner_id) if owner_id is not None else None,
            unit_code=unit_code,
            floor=security.sanitize_cell(data.get("floor", "")),
            zone=security.sanitize_cell(data.get("zone", "")),
            category=security.sanitize_cell(data.get("category", "commercial")),
            sqft=round(sqft, 2),
            base_rent_rm=round(base_rent, 2),
            service_charge_rm=round(sc, 2),
            occupancy_status=status,
            notes=security.sanitize_cell(data.get("notes", "")),
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="unit_created",
            resource_type="unit",
            resource_id=uid,
            detail_redacted=f"unit={unit_code}",
            ip=ip,
        )
        return portfolio_repo.get_unit(con, uid)


def update_unit(unit_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    clean: dict = {}
    for k in ("floor", "zone", "category", "notes"):
        if k in data and data[k] is not None:
            clean[k] = security.sanitize_cell(data[k])
    if "unit_code" in data and data["unit_code"] is not None:
        clean["unit_code"] = security.sanitize_cell(data["unit_code"]).upper()
    if "occupancy_status" in data and data["occupancy_status"] is not None:
        st = str(data["occupancy_status"]).strip().lower()
        if st not in UNIT_STATUSES:
            raise AppError(422, "Invalid occupancy status.", "INVALID_STATUS")
        clean["occupancy_status"] = st
    for num_k in ("sqft", "base_rent_rm", "service_charge_rm"):
        if num_k in data and data[num_k] is not None:
            val = float(data[num_k])
            if val < 0:
                raise AppError(422, f"{num_k} must be >= 0.", "INVALID_AMOUNT")
            clean[num_k] = round(val, 2)

    with session(write=True) as con:
        existing = portfolio_repo.get_unit(con, unit_id)
        if not existing:
            raise AppError(404, "Unit not found.", "NOT_FOUND")
        if "owner_id" in data:
            oid = data["owner_id"]
            if oid is not None and not portfolio_repo.get_owner(con, int(oid)):
                raise AppError(404, "Owner not found.", "OWNER_NOT_FOUND")
            clean["owner_id"] = int(oid) if oid is not None else None
        portfolio_repo.update_unit(con, unit_id, clean)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="unit_updated",
            resource_type="unit",
            resource_id=unit_id,
            ip=ip,
        )
        return portfolio_repo.get_unit(con, unit_id)


def delete_unit(unit_id: int, actor: dict, ip: str = "") -> dict:
    """Admin-only hard delete of a unit; blocked while leases or other records depend on it."""
    with session(write=True) as con:
        existing = portfolio_repo.get_unit(con, unit_id)
        if not existing:
            raise AppError(404, "Unit not found.", "NOT_FOUND")
        lease_count = portfolio_repo.count_leases_for_unit(con, unit_id)
        if lease_count:
            raise AppError(
                409,
                f"Cannot delete unit '{existing['unit_code']}': {lease_count} lease(s) still reference it. End or remove those leases first.",
                "DEPENDENT_RECORDS_EXIST",
            )
        try:
            portfolio_repo.delete_unit(con, unit_id)
        except sqlite3.IntegrityError:
            raise AppError(
                409,
                f"Cannot delete unit '{existing['unit_code']}': dependent records (invoices, work orders, bookings or permits) still reference it.",
                "DEPENDENT_RECORDS_EXIST",
            )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="unit_deleted",
            resource_type="unit",
            resource_id=unit_id,
            detail_redacted=f"unit={existing['unit_code']} property_id={existing['property_id']}",
            ip=ip,
        )
        return {"id": unit_id, "unit_code": existing["unit_code"], "property_id": existing["property_id"]}


def get_unit_360(unit_id: int) -> dict:
    data = portfolio_repo.get_unit_360_raw(unit_id)
    if not data:
        raise AppError(404, "Unit not found.", "NOT_FOUND")
    deposits = data["deposits"]
    by_type = {"security": 0.0, "utility": 0.0, "renovation": 0.0}
    for d in deposits:
        sign = 1.0 if d["entry_type"] == "received" else -1.0
        by_type[d["deposit_type"]] = round(by_type.get(d["deposit_type"], 0.0) + sign * float(d["amount_rm"]), 2)
    data["deposit_summary_rm"] = {**by_type, "total_held_rm": round(sum(by_type.values()), 2)}
    return data


def portal_qr_png(unit_id: int, base_url: str) -> bytes:
    """Render a scannable QR PNG pointing at the public tenant portal for this unit."""
    data = portfolio_repo.get_unit_360_raw(unit_id)
    if not data:
        raise AppError(404, "Unit not found.", "NOT_FOUND")
    unit_code = quote(str(data["unit"]["unit_code"]), safe="")
    url = f"{(base_url or '').rstrip('/')}/portal/{unit_code}"
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _map_header(raw_headers: list[object]) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for idx, h in enumerate(raw_headers):
        norm = str(h or "").strip().lower().replace(" ", "_").replace("-", "_")
        for canonical, aliases in _HEADER_ALIASES.items():
            if norm in aliases:
                mapping[idx] = canonical
                break
    return mapping


def _parse_rows(file_bytes: bytes, filename: str) -> list[dict]:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == ".csv":
        try:
            text = file_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise AppError(422, "CSV file must be UTF-8 encoded.", "INVALID_CSV")
        rows = list(csv.reader(io.StringIO(text)))
    elif ext == ".xlsx":
        try:
            wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
            ws = wb.active
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            wb.close()
        except Exception:
            raise AppError(422, "Could not parse Excel (.xlsx) workbook.", "INVALID_XLSX")
    else:
        raise AppError(422, "Only .xlsx and .csv files are supported.", "UNSUPPORTED_FILE")

    if len(rows) < 2:
        raise AppError(422, "Spreadsheet must contain a header row and at least one data row.", "EMPTY_FILE")

    col_map = _map_header(rows[0])
    if "property_code" not in col_map.values() or "unit_code" not in col_map.values():
        raise AppError(
            422,
            "Header must include property_code and unit_code columns.",
            "MISSING_COLUMNS",
        )

    parsed: list[dict] = []
    for row_num, raw_row in enumerate(rows[1:], start=2):
        if not any(v is not None and str(v).strip() != "" for v in raw_row):
            continue
        item: dict = {"row_number": row_num}
        for idx, canonical in col_map.items():
            val = raw_row[idx] if idx < len(raw_row) else None
            item[canonical] = val
        parsed.append(item)
    return parsed


def _parse_nonneg(value: object, field: str) -> float:
    if value is None or str(value).strip() == "":
        return 0.0
    try:
        num = float(str(value).replace(",", "").strip())
    except ValueError:
        raise ValueError(f"{field} must be numeric")
    if num < 0:
        raise ValueError(f"{field} cannot be negative")
    return round(num, 2)


def import_rent_roll(file_bytes: bytes, filename: str, actor: dict, *, dry_run: bool = True, ip: str = "") -> dict:
    if len(file_bytes) > 10 * 1024 * 1024:
        raise AppError(413, "Import file exceeds 10 MB limit.", "FILE_TOO_LARGE")

    raw_rows = _parse_rows(file_bytes, filename)
    preview: list[dict] = []
    errors: list[dict] = []

    for r in raw_rows:
        rn = r["row_number"]
        prop_code = security.sanitize_cell(r.get("property_code", "")).upper()
        prop_name = security.sanitize_cell(r.get("property_name", "")) or prop_code
        unit_code = security.sanitize_cell(r.get("unit_code", "")).upper()
        if not prop_code or not unit_code:
            errors.append({"row": rn, "error": "property_code and unit_code are required"})
            continue
        try:
            sqft = _parse_nonneg(r.get("sqft"), "sqft")
            rent = _parse_nonneg(r.get("base_rent_rm"), "base_rent_rm")
            sc = _parse_nonneg(r.get("service_charge_rm"), "service_charge_rm")
        except ValueError as exc:
            errors.append({"row": rn, "error": str(exc)})
            continue

        preview.append(
            {
                "row": rn,
                "property_code": prop_code,
                "property_name": prop_name,
                "unit_code": unit_code,
                "floor": security.sanitize_cell(r.get("floor", "")),
                "zone": security.sanitize_cell(r.get("zone", "")),
                "category": security.sanitize_cell(r.get("category", "commercial")) or "commercial",
                "sqft": sqft,
                "base_rent_rm": rent,
                "service_charge_rm": sc,
                "owner_name": security.sanitize_cell(r.get("owner_name", "")),
                "owner_email": security.sanitize_cell(r.get("owner_email", "")),
                "owner_phone": security.sanitize_cell(r.get("owner_phone", "")),
            }
        )

    if dry_run or errors:
        return {
            "dry_run": dry_run,
            "committed": False,
            "total_rows": len(raw_rows),
            "valid_count": len(preview),
            "error_count": len(errors),
            "errors": errors,
            "preview": preview[:50],
        }

    created_props = 0
    created_owners = 0
    created_units = 0
    updated_units = 0

    with session(write=True) as con:
        for row in preview:
            prop = portfolio_repo.get_property_by_code(con, row["property_code"])
            if not prop:
                pid = portfolio_repo.create_property(
                    con,
                    code=row["property_code"],
                    name=row["property_name"],
                    property_type="commercial",
                    address="",
                    city="Shah Alam",
                    total_floors=1,
                    management_fee_rate=0.0,
                )
                created_props += 1
            else:
                pid = prop["id"]

            owner_id = None
            if row["owner_name"]:
                owner = portfolio_repo.find_owner_by_name_or_email(con, row["owner_name"], row["owner_email"])
                if not owner:
                    owner_id = portfolio_repo.create_owner(
                        con,
                        full_name=row["owner_name"],
                        entity_type="individual",
                        id_number_masked="",
                        id_number_enc="",
                        email=row["owner_email"],
                        phone=row["owner_phone"],
                        bank_name="",
                        bank_account_masked="",
                        bank_account_enc="",
                    )
                    created_owners += 1
                else:
                    owner_id = owner["id"]

            existing_unit = portfolio_repo.get_unit_by_code(con, pid, row["unit_code"])
            if existing_unit:
                portfolio_repo.update_unit(
                    con,
                    existing_unit["id"],
                    {
                        "owner_id": owner_id if owner_id is not None else existing_unit["owner_id"],
                        "floor": row["floor"],
                        "zone": row["zone"],
                        "category": row["category"],
                        "sqft": row["sqft"],
                        "base_rent_rm": row["base_rent_rm"],
                        "service_charge_rm": row["service_charge_rm"],
                    },
                )
                updated_units += 1
            else:
                portfolio_repo.create_unit(
                    con,
                    property_id=pid,
                    owner_id=owner_id,
                    unit_code=row["unit_code"],
                    floor=row["floor"],
                    zone=row["zone"],
                    category=row["category"],
                    sqft=row["sqft"],
                    base_rent_rm=row["base_rent_rm"],
                    service_charge_rm=row["service_charge_rm"],
                    occupancy_status="vacant",
                    notes="",
                )
                created_units += 1

        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="rent_roll_imported",
            resource_type="portfolio",
            detail_redacted=f"props={created_props} owners={created_owners} units_new={created_units} units_upd={updated_units}",
            ip=ip,
        )

    return {
        "dry_run": False,
        "committed": True,
        "total_rows": len(raw_rows),
        "valid_count": len(preview),
        "error_count": 0,
        "errors": [],
        "created_properties": created_props,
        "created_owners": created_owners,
        "created_units": created_units,
        "updated_units": updated_units,
    }


def get_dashboard_summary() -> dict:
    cutoff = (date.today() + timedelta(days=90)).isoformat()
    summary = portfolio_repo.get_portfolio_summary(cutoff)
    summary.update(maintenance_repo.get_maintenance_metrics())
    summary.update(operations_repo.get_operations_metrics())
    summary.update(finance_repo.get_finance_metrics())
    return summary
