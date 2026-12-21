# Digital Appointment Booking (DAB v2)

DAB v2 is an academic Django proof of concept for booking smart meter replacements and managing regional field activity appointments. It was developed as part of a Level 6 Software Engineering and DevOps assessment.

**This is a demonstration application using fictional data. It is not an official Northumbrian Water Group (NWG) customer service and must not be used for real appointments or personal data.**

## Application access

| Interface | URL |
|---|---|
| Customer portal | https://dab-web.onrender.com/customer/login/ |
| Customer registration | https://dab-web.onrender.com/customer/register/ |
| Internal portal | https://dab-web.onrender.com/internal/login/ |
| Database-backed health check | https://dab-web.onrender.com/health/ |
| Django administration (authorised users only) | https://dab-web.onrender.com/django-admin/ |

The application is hosted on Render using its free web service and PostgreSQL plans. The service may take time to respond after inactivity. Demonstration credentials are provided privately to authorised assessors and must not be published in this repository.

## Functional scope

| Role | Supported activities |
|---|---|
| Customer | Register or recover an account, view their own records, book a smart meter replacement, and reschedule or cancel eligible existing appointments. |
| Planner | View and manage appointments in their assigned planning area, select permitted FA types, and view appointment capacity. |
| Administrator | Manage appointments across all planning areas and amend maximum appointment capacity. |

Key business rules:

- A customer can initiate a Smart Meter Replacement (SMRP) only. Planners can initiate SMRP, Meter Investigation (MINV) and Leakage Investigation (LKINV).
- Customers can reschedule or cancel their existing FA types before the visit date; customer self-service changes are blocked on the visit date, using UK local time.
- Rescheduling retains the cancelled field activity and creates a new field activity reference.
- Field activity identifiers are unique ten-digit references that retain the three-digit service point prefix.
- Appointment availability is determined by dispatch group and existing allocations. Capacity is validated on the server and protected against concurrent booking in PostgreSQL.
- Customers are restricted to their own records, and planners are restricted to their assigned planning area. Administrator access is broader.
- Internal users have a paginated and filterable dashboard. The customer interface hides operational capacity details.
- Customer-initiated actions use the customer portal; employee authentication is demonstrated locally rather than integrated with corporate single sign-on.

See [business requirements](docs/requirements.md) and the [project documentation](docs/) for business rules, data relationships and the entity-relationship diagram.

## Technology stack

| Component | Technology |
|---|---|
| Application | Python 3.13 and Django 5.2 |
| Front end | Django templates, HTML and CSS |
| Local database | SQLite |
| Hosted and concurrency-test database | PostgreSQL 17 |
| Database connectivity | psycopg and dj-database-url |
| Web serving and static files | Gunicorn and WhiteNoise |
| Login throttling | django-axes |
| Dataset import | openpyxl |
| Container | Docker; Python 3.13 Alpine base image |
| Source control and automation | Git, GitHub and GitHub Actions |
| Hosting | Render, Frankfurt region |
| Quality and security tools | Ruff, Django tests, Coverage.py, Bandit, pip-audit, Trivy and Open Policy Agent (OPA) |

Application and development dependencies are defined in `requirements.txt` and `requirements-dev.txt`. Consult those files for the supported version ranges.

## Application architecture

```mermaid
flowchart LR
    C[Customer browser] -->|HTTPS| W
    I[Planner or administrator browser] -->|HTTPS| W
    W[Render web service: Docker, Gunicorn and Django] -->|Private database connection| P[(Render PostgreSQL)]
    W --> S[WhiteNoise static files]
    G[GitHub repository] --> A[GitHub Actions]
    A -->|Successful checks on main| W
```

The container runs the application as a non-root user. Runtime dependencies are installed during the Docker build; pip is removed from the final runtime after dependency validation. Static assets are collected during the build.

The application container and the hosted PostgreSQL database are separate services. Appointment records persist across web service redeployments.

## Dataset

The initial workbook is supplied separately for authorised academic use. Do not commit the workbook, a populated database or credentials to GitHub.

The hosted import verified on 21 December 2026 contained:

| Entity | Initial record count |
|---|---:|
| Customers (Person records) | 500 |
| Premises | 500 |
| Service points | 500 |
| Planners | 4 |
| Appointment periods | 320 |
| Field activities | 0 |

One administrator account was created after import. Sixteen fictional customer accounts were subsequently registered, and a test appointment was created during hosted smoke testing. These are historical validation results rather than a live count.

## Local setup (Windows PowerShell)

### Prerequisites

- Python 3.13 and Git
- Access to the separately supplied fictional dataset
- A local development environment that is not connected to the hosted database

Clone the repository and create a virtual environment:

```powershell
git clone https://github.com/PythonMewer/digital-appointments-v2.git
cd digital-appointments-v2
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

If PowerShell prevents activation, use `.\.venv\Scripts\python.exe` in place of `python`.

For a local SQLite demonstration, do not set a hosted `DATABASE_URL` or production `DAB_ENV`. Generate a local development secret key once per PowerShell session so that tokens created by management commands can also be validated by the development server:

```powershell
$env:SECRET_KEY = python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python manage.py migrate
```

Create a local `data` directory if required, and place the separately supplied workbook at `data/dab_datasetv2.1.xlsx`.

Validate and import the fictional dataset:

```powershell
python manage.py import_dataset .\data\dab_datasetv2.1.xlsx --check
python manage.py import_dataset .\data\dab_datasetv2.1.xlsx
python manage.py dataset_summary
```

The `--check` option validates the import and rolls back database changes. `dataset_summary` provides aggregate record and capacity counts for release evidence. Do not import the workbook over existing bookings without reviewing the import behaviour.

## Configure demonstration accounts

Create a local administrator account:

```powershell
python manage.py createsuperuser
```

Set passwords for the imported planner accounts using their authorised usernames:

```powershell
python manage.py changepassword "<planner-username>"
```

To register or recover a verified fictional customer account, issue a code using that customer's email address:

```powershell
python manage.py issue_customer_code "customer@example.org"
```

The address above is a placeholder; substitute an address present in the fictional dataset. The customer completes registration using the email address, Person ID, account reference, activation or recovery code and a new password. The code expires after one hour. The code generator and the web application must use the same database and secret key. A code is provided privately; the proof of concept does not send real emails.

Use strong, unique demonstration passwords. Do not include passwords, codes or secret keys in the README, Git history or public evidence.

Start the local application:

```powershell
python manage.py runserver
```

Open http://127.0.0.1:8000/customer/login/ or http://127.0.0.1:8000/internal/login/.

## Testing and quality checks

Run locally against the development database:

```powershell
ruff check .
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 2
coverage run --source=appointments manage.py test --verbosity 2
coverage report
```

The local SQLite database can execute most application tests. PostgreSQL is required for the concurrency test that uses row-level locking. The GitHub Actions quality job runs against a PostgreSQL 17 test service.

The automated tests cover appointment creation, rescheduling, cancellation, reference allocation, capacity management, role restrictions and security behaviour, including access checks and CSRF protection.

## DevSecOps pipeline

The GitHub Actions workflow at `.github/workflows/ci.yml` runs on pushes and pull requests.

| Job | Automated checks |
|---|---|
| quality | Ruff linting, Django system and migration checks, functional and security tests against PostgreSQL, coverage reporting and a coverage XML artifact |
| security | Bandit Python static security analysis and pip-audit dependency vulnerability checks |
| container | Fresh Docker build, non-root runtime and installed dependency checks, Django system checks, and Trivy image vulnerability scanning |
| compliance | OPA policy tests, validation of `render.yaml`, and Trivy filesystem vulnerability, secret and misconfiguration scanning |

The container and repository scans fail the workflow when findings match the HIGH or CRITICAL severity threshold. OPA evaluates the version-controlled Render Blueprint for declared infrastructure requirements, including Docker runtime, Frankfurt hosting, health checks, generated secret key, private database access and free hosting plans.

The policy files are `policy/render.rego` and `policy/render_test.rego`. Blueprint policy checks do not independently verify the live configuration or establish full regulatory compliance.

### Verified development baseline

| Evidence | Result |
|---|---|
| PostgreSQL-backed automated test run | 48 tests passed in the successful containerisation/concurrency-fix workflow |
| Earlier coverage report | 85% statement coverage for the appointments package, including its tests |
| CI workflow #17, commit `2ad00cf` | All four jobs succeeded on 21 December 2026 |
| Compliance job | OPA installation, policy tests, Blueprint validation and filesystem scan succeeded |
| Deployment smoke test | Customer and internal login, appointment creation and subsequent appointment display verified |

The earlier coverage figure is a measured result, not a current release coverage threshold or proof that all possible behaviours have been tested. Review the [GitHub Actions results](https://github.com/PythonMewer/digital-appointments-v2/actions) for current workflow outcomes.

### Development decisions and lessons

- Debian slim and Bookworm images were evaluated before switching to Alpine to address container scan findings.
- A PostgreSQL concurrency test failure was resolved by explicitly closing database connections used by worker threads.
- Render startup was corrected by moving production migration execution into the Docker startup command.
- The FA Type display formatting defect was identified during hosted smoke testing, corrected in the model and verified after redeployment without changing the existing appointment.
- A temporary IP restriction permitted authorised dataset setup from the development machine. The rule was removed after setup, and the health and login endpoints were retested.

The detailed chronology and screenshots are maintained separately in the academic evidence portfolio. See [development evidence](docs/evidence.md) for the requirement-to-evidence log.

## Render deployment

The `render.yaml` Blueprint defines the free Docker web service and free PostgreSQL database in Frankfurt. It declares the health check, the generated `SECRET_KEY`, production environment and the database connection supplied by Render.

- Deploy the Blueprint from the intended branch and review the pricing summary before confirming. Both services must be on the free plan for this academic demonstration.
- Production uses PostgreSQL, debug mode is disabled, and HTTPS-related cookie and security settings are enabled.
- The production container applies migrations before starting Gunicorn. The database-backed `/health/` endpoint checks database availability.
- The application is configured to automatically deploy from `main` after successful checks.
- The database has no public inbound IP allowlist entries in the Blueprint. An appropriately authorised, time-limited IP rule may be needed to import the fictional dataset and configure accounts from a local machine; remove the rule immediately after setup.
- Keep production credentials in the Render environment. Do not place them in a committed file, public documentation or screenshot.

## Limitations and academic use

- This is a proof of concept, not an operational or assured production customer service.
- The internal portal simulates a proposed corporate identity journey; it is not integrated with enterprise SSO.
- Appointment periods are fixed at initial import. Capacity is not automatically replenished or rolled forward, and there is no live operational integration.
- No real customer emails are sent. Use only fictional or otherwise authorised data.
- Free Render web services can spin down after inactivity, and a subsequent request can experience a cold start. Free Render Postgres expires after 30 days under the current plan. Check the actual database expiry in the Render Dashboard and arrange for assessment access while it is available. See the [Render free hosting documentation](https://render.com/docs/free).
- Automated security scans and policy checks reduce risk but cannot demonstrate that the application is free of vulnerabilities or compliant with all legal and organisational requirements.

## Attribution and development evidence

The customer website layout and CSS are adapted from the [original DAB repository](https://github.com/PythonMewer/digital_appointments_project), main branch, including the original customer-facing templates and shared styling. The original business logic was not copied. The styling retains the blue/white split, text NW mark, typography, cards, tables and buttons, with responsive and accessibility refinements and POST logout. Any official branding assets would require appropriate approval.

The detailed development record, test screenshots, defect investigation, deployment evidence and assessment material are maintained separately from the public README. Evidence should be truthful, dated as captured and redacted to remove credentials and identifying information. Use the repository's Git history and [evidence log](docs/evidence.md) to trace completed work.

A release tag should identify the assessed revision after the final validation checks pass.
