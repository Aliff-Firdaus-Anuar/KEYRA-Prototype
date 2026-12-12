# Rent Roll Import Guide

> How to load a real PAC portfolio into KEYRA V3 without corrupting the ledger.
> Importer: `backend/app/services/portfolio_service.py` (`import_rent_roll`).
> UI: **Properties** page → **Import Rent Roll**.

---

## 1. Start from the template

| File | Use |
| :--- | :--- |
| [`templates/rent_roll_template.xlsx`](templates/rent_roll_template.xlsx) | Excel template with header styling and a `Notes` sheet |
| [`templates/rent_roll_example.csv`](templates/rent_roll_example.csv) | Five-row CSV example that imports cleanly |
| [`templates/rent_roll_template.csv`](templates/rent_roll_template.csv) | Header-only CSV |

Open the template, delete the example row, paste your real rows, keep the header
row unchanged. Save as `.xlsx` or UTF-8 `.csv`.

---

## 2. Column reference

Header matching is case-insensitive and treats spaces and hyphens as
underscores, so `Unit Code` and `unit-code` both map to `unit_code`.
Unknown columns are ignored, never fatal.

| Column | Required | Accepted aliases | Rule |
| :--- | :---: | :--- | :--- |
| `property_code` | **Yes** | `prop_code`, `building_code`, `project_code` | Stored uppercase. Creates the property if missing |
| `unit_code` | **Yes** | `unit`, `unit_no`, `unit_number`, `lot_no` | Unique inside one property. Stored uppercase |
| `property_name` | No | `building_name`, `project_name`, `property` | Falls back to `property_code` |
| `floor` | No | `level` | Free text, e.g. `Level 3` |
| `zone` | No | `wing`, `block` | Free text, e.g. `Block A` |
| `category` | No | `unit_type`, `type` | Free text, defaults to `commercial` |
| `sqft` | No | `area_sqft`, `size_sqft`, `area` | Number, `>= 0`, defaults to `0` |
| `base_rent_rm` | No | `rent_rm`, `monthly_rent`, `base_rent`, `rental_rm` | Number, `>= 0`, defaults to `0` |
| `service_charge_rm` | No | `service_charge`, `sc_rm` | Number, `>= 0`, defaults to `0` |
| `owner_name` | No | `owner`, `landlord` | Creates an owner record if new |
| `owner_email` | No | `email` | Used to match an existing owner |
| `owner_phone` | No | `phone`, `contact` | Stored as text |

### Number formatting

Write plain digits only: `3500`, `3500.50`. The importer strips commas, so
`3,500` also works. It does **not** strip `RM`, so a cell containing `RM 3,500`
is rejected for that row. Format cells as **Number**, not **Text**, and not as
currency with a symbol prefix.

---

## 3. Import workflow

1. Sign in as `super_admin` (upload and import are admin-only by design).
2. Go to **Properties** → **Import Rent Roll**.
3. Select the file and run **Preview (Dry Run)** first.
4. Read the preview table and the error list. Nothing is written in dry run.
5. Only when `error_count = 0`, run **Import**.

Dry run returns the first 50 valid rows and every error row with its row number,
so a 400-lot rent roll can be corrected in two passes.

### API form (for scripted loads)

```powershell
curl.exe -s -X POST http://127.0.0.1:8030/api/properties/import `
  -b cookies.txt `
  -F "file=@rent_roll.xlsx" `
  -F "dry_run=true"
```

Set `dry_run=false` for the commit call. `super_admin` session cookie required.

---

## 4. What the import does

- Creates missing **properties** (`property_type = commercial`).
- Creates or matches **owners** by name or email.
- Creates **units** with `occupancy_status = vacant`.
- Updates an existing unit when `property_code` + `unit_code` already exist.
  This is what makes re-import safe: fix the spreadsheet, import again.
- Writes one audit row: `rent_roll_imported` with property, owner and unit
  counts. No spreadsheet content is logged.

## 5. What it does **not** do

| Area | Why | Where it is handled |
| :--- | :--- | :--- |
| Tenants and tenancies | A rent roll has no tenant identity or lease dates | **Tenancies** page, or lease PDF extraction |
| Leases and deposit balances | Contract terms are legal records, not spreadsheet rows | **Tenancies** page |
| Invoices, arrears, payments | Money must enter through Finance with reconciliation | **Finance** page |
| Work orders, assets | Separate domain | **Maintenance** page |
| Documents and SOPs | Separate domain | **Vault** / policy learning |

After importing the roll, set the real occupancy by creating tenancies. Until
then every unit reads `vacant`, and occupancy will show 0%.

---

## 6. Common errors and fixes

| Message | Cause | Fix |
| :--- | :--- | :--- |
| `Header must include property_code and unit_code columns.` | Header renamed or translated | Rename the header cell back |
| `property_code and unit_code are required` | Blank cell in a data row | Fill it or delete the row |
| `sqft must be numeric` | `RM`, a dash, or text in a numeric column | Format the cell as Number |
| `base_rent_rm cannot be negative` | Minus sign on a rent value | Correct the source row |
| `Spreadsheet must contain a header row and at least one data row.` | Only headers present | Add data rows |
| `CSV file must be UTF-8 encoded.` | Excel saved as ANSI/Windows-1252 | Save as **CSV UTF-8** |
| `Only .xlsx and .csv files are supported.` | `.xls`, `.xlsm`, or a renamed file | Save as `.xlsx` |
| `Could not parse Excel (.xlsx) workbook.` | Corrupt or password-protected workbook | Re-save without a password |

---

## 7. Pre-commit checklist

- [ ] Dry run shows `error_count = 0` and the row count matches the source.
- [ ] Property codes match the official PAC asset codes, not spreadsheet tabs.
- [ ] Unit codes are the codes tenants see on their notices.
- [ ] Rent and service charge match the signed tenancy schedule, not estimates.
- [ ] Owner emails are real, or left blank.
- [ ] A fresh encrypted backup exists before the commit import.
- [ ] Finance has agreed the imported rent roll matches the billing baseline.

---

## 8. Rollback

The importer has no undo. It is a write to live data. Recovery is a restore:

```powershell
cd "D:\KEYRA V3\backend"
python app/tools/hourly_backup.py            # create a pre-import restore point
python app/tools/restore_data.py --latest    # roll back to the newest archive
```

Take the backup **before** the commit import, not after. An encrypted archive
needs `.backup.key`; a restore of PII columns needs `.pii.key`. Both belong in
the DR safe.
