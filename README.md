# SupervisorLink

A prototype web app for the final-year-project supervisor/idea matching
problem: staff manage areas of interest and project ideas on their profile;
students browse and search staff profiles to find a supervisor and project.

## Requirements

- Python 3.8+
- Jinja2 (`pip install -r requirements.txt`) -- the only third-party
  dependency. Everything else (routing, sessions, password hashing,
  the database layer) is built on Python's standard library, on purpose,
  so the prototype has a minimal, auditable dependency footprint.

## Running it

```bash
pip install -r requirements.txt
python3 app.py
```

Then open http://localhost:5000 in a browser. A `supervisorlink.db` sqlite
file is created automatically on first run.

## Running the tests

```bash
python3 -m unittest tests.test_app -v
```

23 tests, no external test framework required.

## Project structure

- `db.py` -- sqlite3 persistence layer (schema + CRUD functions)
- `security.py` -- password hashing (PBKDF2) and session tokens
- `sessions.py` -- in-memory server-side session store
- `webcore.py` -- minimal WSGI routing/request/response toolkit
- `models.py` -- presentation-layer view objects used by templates
- `app.py` -- route handlers and the WSGI application factory
- `templates/`, `static/` -- Jinja2 templates and CSS
- `tests/` -- automated test suite (unittest + a small custom WSGI test client)

## Author
Ben Tigere - UP2240530
