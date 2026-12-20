# Waste2Worth – Turning Waste into Worth

A Smart Hub-Based Platform for Scrap Collection and Transparent Waste Valuation
(FY MCA Capstone, IMCC Pune – Group 33).

**Stack:** Python, Django 5.2 LTS, Django REST Framework, MySQL, HTML5/CSS3/JavaScript.

## Module status

| Module | Owner | Status |
|---|---|---|
| M1 User Authentication & Role Management | Pradnya | Done (this branch) |
| M2 Customer / User | Pradnya | Done (this branch) |
| M3 Collection Hub | Anjali | Placeholder dashboard |
| M4 Scrap Collector | Anjali | Placeholder dashboard |
| M5 Administrator | Anjali | Placeholder dashboard |

## Folder structure

```text
Waste2Worth-sem1/
├── backend/
│   ├── manage.py
│   ├── waste2worth/            # project settings + root urls
│   └── accounts/               # Module 1
│       ├── models.py           # User + Customer/ScrapCollector/CollectionHub/Admin/HubCollector
│       ├── forms.py            # registration + login validation
│       ├── views.py            # pages and dashboards
│       ├── urls.py             # URL routes
│       ├── decorators.py       # role-based access control
│       ├── services.py         # approve / reject logic (shared with M3 and M5)
│       ├── admin.py            # Django admin (temporary approval screen)
│       ├── tests.py            # 36 automated tests
│       ├── migrations/
│       └── management/commands/seed_demo.py
│   ├── catalog/                # shared reference data: scrap materials + rates (Admin manages)
│   │   ├── models.py, services.py, admin.py, tests.py
│   │   └── management/commands/seed_materials.py
│   └── customers/              # Module 2
│       ├── models.py           # PickupRequest, RequestItem, RequestPhoto, RequestStatusLog
│       ├── forms.py            # Sell / Donate request form
│       ├── services.py         # create request, hub search, change status (shared with M3/M4)
│       ├── views.py, urls.py, admin.py
│       └── tests.py            # 41 automated tests
├── frontend/
│   ├── templates/              # base.html, home.html, accounts/, dashboards/, partials/
│   └── static/                 # css/, js/, images/
├── docs/MODULE1_GUIDE.md       # how Module 1 works
├── docs/MODULE2_GUIDE.md       # how Module 2 works + demo script + hand-over to Anjali
├── .env.example                # copy to .env
├── requirements.txt
└── README.md
```

## Setup (Windows PowerShell)

```powershell
# 1. virtual environment + packages
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. settings: copy the template, then put your MySQL password in .env
copy .env.example .env

# 3. create the database (MySQL command line or Workbench)
#    CREATE DATABASE IF NOT EXISTS waste2worth_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

# 4. create tables + demo data, then start the server
cd backend
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open http://127.0.0.1:8000/

**No MySQL on the machine?** Set `DB_ENGINE=sqlite` in `.env` as an emergency fallback only; the project database is MySQL.

### Upgrading from the previous copy of the project

Nothing needs to be reset. Copy the new files over the old ones (keep your `.git`, `.venv` and `.env`), then:

```powershell
cd backend
python manage.py migrate        # adds the scrap_material/material_rate/pickup_request... tables
python manage.py seed_demo      # adds sample materials, rates and a second demo hub
```

The migration removes the unused draft tables of the first Module 2 attempt (`scrap_request` and its items).

## Demo accounts (created by `seed_demo`)

| Role | Email | Password |
|---|---|---|
| Admin | admin@waste2worth.com | Admin@12345 |
| Collection Hub | hub@waste2worth.com | Hub@12345 |
| Collection Hub (2nd) | hub2@waste2worth.com | Hub2@12345 |
| Scrap Collector | collector@waste2worth.com | Collector@12345 |
| Customer | customer@waste2worth.com | Customer@12345 |

Django admin (temporary approval screen): http://127.0.0.1:8000/django-admin/ (log in as the Admin).

## Tests

```powershell
cd backend
python manage.py test            # all modules (77 tests)
```

## Git workflow

Each member works on their own branch (`Pradnya`, `anjali`) and merges into `main` through a pull request.
Never commit `.env`, `.venv/` or `db.sqlite3` (already in `.gitignore`).
