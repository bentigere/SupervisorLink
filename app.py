"""SupervisorLink -- application wiring: routes, handlers, rendering.

Architecture: a small WSGI application (see webcore.py) sits in front of a
sqlite3 persistence layer (db.py). There is no web framework dependency;
Jinja2 is used purely for HTML templating.
"""

import os

from jinja2 import Environment, FileSystemLoader

import db as db_module
import security
import sessions
from models import AnonymousUser, AreaView, UserView
from webcore import Request, Response, Router, redirect

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")

jinja_env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=True)
router = Router()


# ---------------- Flash messages ----------------

def flash(session, message, category="info"):
    session.setdefault("flashes", []).append((category, message))


def pop_flashes(session, with_categories=True):
    flashes = session.pop("flashes", [])
    return flashes if with_categories else [msg for _, msg in flashes]


def url_for(endpoint, **kwargs):
    if endpoint == "static":
        return f"/static/{kwargs.get('filename', '')}"
    return router.url_for(endpoint, **kwargs)


def render_template(template_name, session, **context):
    template = jinja_env.get_template(template_name)
    html = template.render(
        url_for=url_for,
        get_flashed_messages=lambda with_categories=False: pop_flashes(session, with_categories),
        **context,
    )
    return Response(html)


def get_current_user(session, conn):
    user_id = session.get("user_id")
    if not user_id:
        return AnonymousUser()
    row = db_module.get_user_by_id(conn, user_id)
    if not row:
        return AnonymousUser()
    return UserView.from_row(row, conn=conn, load_relations=True)


def require_login(request, session, conn):
    """Returns (current_user, None) if logged in, or (None, redirect_response)
    if not -- mirrors Flask-Login's @login_required for our protected routes."""
    current_user = get_current_user(session, conn)
    if not current_user.is_authenticated:
        flash(session, "Please log in to access your staff dashboard.", "info")
        return None, redirect(f"{router.url_for('auth.login')}?next={request.path}")
    return current_user, None


# ---------------- Handlers: general ----------------

def home_handler(request, session, conn):
    current_user = get_current_user(session, conn)
    return render_template("home.html", session, current_user=current_user)


def serve_static(path):
    rel_path = path[len("/static/"):]
    full_path = os.path.abspath(os.path.join(STATIC_DIR, rel_path))
    if not full_path.startswith(os.path.abspath(STATIC_DIR)) or not os.path.isfile(full_path):
        return Response("Not Found", status="404 Not Found")
    with open(full_path, "rb") as f:
        content = f.read()
    content_type = "text/css" if full_path.endswith(".css") else "application/octet-stream"
    return Response(content, headers=[("Content-Type", content_type)])


# ---------------- Handlers: auth ----------------

def register_handler(request, session, conn):
    current_user = get_current_user(session, conn)
    if current_user.is_authenticated:
        return redirect(router.url_for("staff.dashboard"))

    name = request.form_get("name").strip()
    title = request.form_get("title").strip()
    email = request.form_get("email").strip().lower()

    if request.method == "POST":
        password = request.form_get("password")
        confirm = request.form_get("confirm_password")

        errors = []
        if not name:
            errors.append("Name is required.")
        if "@" not in email or "." not in email.split("@")[-1]:
            errors.append("Enter a valid email address.")
        elif db_module.get_user_by_email(conn, email):
            errors.append("An account with that email already exists.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters.")
        if password != confirm:
            errors.append("Passwords do not match.")

        if errors:
            for e in errors:
                flash(session, e, "danger")
            return render_template(
                "register.html", session, current_user=current_user,
                name=name, title=title, email=email,
            )

        password_hash = security.hash_password(password)
        db_module.create_user(conn, email, name, title, password_hash)
        flash(session, "Account created. Please log in.", "success")
        return redirect(router.url_for("auth.login"))

    return render_template("register.html", session, current_user=current_user)


def login_handler(request, session, conn):
    current_user = get_current_user(session, conn)
    if current_user.is_authenticated:
        return redirect(router.url_for("staff.dashboard"))

    if request.method == "POST":
        email = request.form_get("email").strip().lower()
        password = request.form_get("password")
        row = db_module.get_user_by_email(conn, email)

        if row and security.verify_password(password, row["password_hash"]):
            session["user_id"] = row["id"]
            flash(session, f"Welcome back, {row['name']}.", "success")
            next_page = request.args_get("next")
            return redirect(next_page or router.url_for("staff.dashboard"))

        flash(session, "Invalid email or password.", "danger")

    return render_template("login.html", session, current_user=current_user)


def logout_handler(request, session, conn):
    session.pop("user_id", None)
    flash(session, "You have been logged out.", "info")
    return redirect(router.url_for("main.home"))


# ---------------- Handlers: staff areas of interest ----------------

def dashboard_handler(request, session, conn):
    current_user, resp = require_login(request, session, conn)
    if resp:
        return resp
    return render_template(
        "dashboard.html", session, current_user=current_user,
        areas=current_user.areas, ideas=current_user.ideas,
    )


def add_area_handler(request, session, conn):
    current_user, resp = require_login(request, session, conn)
    if resp:
        return resp

    if request.method == "POST":
        name = request.form_get("name").strip()
        description = request.form_get("description").strip()
        if not name:
            flash(session, "Area name is required.", "danger")
            return render_template(
                "add_area.html", session, current_user=current_user,
                name=name, description=description,
            )
        db_module.create_area(conn, current_user.id, name, description)
        flash(session, "Area of interest added.", "success")
        return redirect(router.url_for("staff.dashboard"))

    return render_template("add_area.html", session, current_user=current_user)


def edit_area_handler(request, session, conn, area_id):
    current_user, resp = require_login(request, session, conn)
    if resp:
        return resp

    row = db_module.get_area(conn, area_id)
    if row is None:
        return Response("Not Found", status="404 Not Found")
    if row["staff_id"] != current_user.id:
        return Response("Forbidden", status="403 Forbidden")

    area = AreaView.from_row(row)

    if request.method == "POST":
        name = request.form_get("name").strip()
        description = request.form_get("description").strip()
        if not name:
            flash(session, "Area name is required.", "danger")
            area.name, area.description = name, description
            return render_template("edit_area.html", session, current_user=current_user, area=area)
        db_module.update_area(conn, area_id, name, description)
        flash(session, "Area of interest updated.", "success")
        return redirect(router.url_for("staff.dashboard"))

    return render_template("edit_area.html", session, current_user=current_user, area=area)


def delete_area_handler(request, session, conn, area_id):
    current_user, resp = require_login(request, session, conn)
    if resp:
        return resp

    row = db_module.get_area(conn, area_id)
    if row is None:
        return Response("Not Found", status="404 Not Found")
    if row["staff_id"] != current_user.id:
        return Response("Forbidden", status="403 Forbidden")

    db_module.delete_area(conn, area_id)
    flash(session, "Area of interest deleted.", "info")
    return redirect(router.url_for("staff.dashboard"))


# ---------------- Handlers: staff project ideas ----------------

def add_idea_handler(request, session, conn):
    current_user, resp = require_login(request, session, conn)
    if resp:
        return resp
    areas = current_user.areas

    if request.method == "POST":
        title = request.form_get("title").strip()
        description = request.form_get("description").strip()
        area_id_raw = request.form_get("area_id")
        area_id = int(area_id_raw) if area_id_raw else None

        if not title or not description:
            flash(session, "Title and description are required.", "danger")
            return render_template(
                "add_idea.html", session, current_user=current_user, areas=areas,
                title=title, description=description,
            )

        db_module.create_idea(conn, current_user.id, title, description, area_id)
        flash(session, "Project idea added.", "success")
        return redirect(router.url_for("staff.dashboard"))

    return render_template("add_idea.html", session, current_user=current_user, areas=areas)


def edit_idea_handler(request, session, conn, idea_id):
    current_user, resp = require_login(request, session, conn)
    if resp:
        return resp

    row = db_module.get_idea(conn, idea_id)
    if row is None:
        return Response("Not Found", status="404 Not Found")
    if row["staff_id"] != current_user.id:
        return Response("Forbidden", status="403 Forbidden")

    areas = current_user.areas
    area_by_id = {a.id: a for a in areas}
    from models import IdeaView
    idea = IdeaView.from_row(row, area=area_by_id.get(row["area_id"]))

    if request.method == "POST":
        title = request.form_get("title").strip()
        description = request.form_get("description").strip()
        area_id_raw = request.form_get("area_id")
        area_id = int(area_id_raw) if area_id_raw else None

        if not title or not description:
            flash(session, "Title and description are required.", "danger")
            idea.title, idea.description, idea.area_id = title, description, area_id
            return render_template("edit_idea.html", session, current_user=current_user, idea=idea, areas=areas)

        db_module.update_idea(conn, idea_id, title, description, area_id)
        flash(session, "Project idea updated.", "success")
        return redirect(router.url_for("staff.dashboard"))

    return render_template("edit_idea.html", session, current_user=current_user, idea=idea, areas=areas)


def delete_idea_handler(request, session, conn, idea_id):
    current_user, resp = require_login(request, session, conn)
    if resp:
        return resp

    row = db_module.get_idea(conn, idea_id)
    if row is None:
        return Response("Not Found", status="404 Not Found")
    if row["staff_id"] != current_user.id:
        return Response("Forbidden", status="403 Forbidden")

    db_module.delete_idea(conn, idea_id)
    flash(session, "Project idea deleted.", "info")
    return redirect(router.url_for("staff.dashboard"))


# ---------------- Handlers: student-facing browse/search/profile ----------------

def browse_handler(request, session, conn):
    current_user = get_current_user(session, conn)
    query = request.args_get("q").strip()
    staff_members = [
        UserView.from_row(r, conn=conn, load_relations=True)
        for r in db_module.get_all_users(conn)
    ]

    if query:
        matching_ids = db_module.search_staff_ids_by_area(conn, query)
        staff_members = [
            s for s in staff_members
            if query.lower() in s.name.lower() or s.id in matching_ids
        ]

    return render_template(
        "browse.html", session, current_user=current_user,
        staff_members=staff_members, query=query,
    )


def profile_handler(request, session, conn, staff_id):
    current_user = get_current_user(session, conn)
    row = db_module.get_user_by_id(conn, staff_id)
    if row is None:
        return Response("Not Found", status="404 Not Found")
    staff = UserView.from_row(row, conn=conn, load_relations=True)
    return render_template("profile.html", session, current_user=current_user, staff=staff)


# ---------------- Route registration ----------------

router.add("GET", "/", "main.home", home_handler)
router.add("GET", "/register", "auth.register", register_handler)
router.add("POST", "/register", "auth.register", register_handler)
router.add("GET", "/login", "auth.login", login_handler)
router.add("POST", "/login", "auth.login", login_handler)
router.add("GET", "/logout", "auth.logout", logout_handler)
router.add("GET", "/staff/dashboard", "staff.dashboard", dashboard_handler)
router.add("GET", "/staff/areas/add", "staff.add_area", add_area_handler)
router.add("POST", "/staff/areas/add", "staff.add_area", add_area_handler)
router.add("GET", "/staff/areas/<int:area_id>/edit", "staff.edit_area", edit_area_handler)
router.add("POST", "/staff/areas/<int:area_id>/edit", "staff.edit_area", edit_area_handler)
router.add("POST", "/staff/areas/<int:area_id>/delete", "staff.delete_area", delete_area_handler)
router.add("GET", "/staff/ideas/add", "staff.add_idea", add_idea_handler)
router.add("POST", "/staff/ideas/add", "staff.add_idea", add_idea_handler)
router.add("GET", "/staff/ideas/<int:idea_id>/edit", "staff.edit_idea", edit_idea_handler)
router.add("POST", "/staff/ideas/<int:idea_id>/edit", "staff.edit_idea", edit_idea_handler)
router.add("POST", "/staff/ideas/<int:idea_id>/delete", "staff.delete_idea", delete_idea_handler)
router.add("GET", "/browse", "main.browse", browse_handler)
router.add("GET", "/profile/<int:staff_id>", "main.profile", profile_handler)


# ---------------- WSGI application factory ----------------

def create_app(db_path=None):
    """Returns a WSGI callable. Each call gets its own sqlite connection;
    db_path can be overridden (e.g. to an in-memory/temp file) for tests."""
    db_path = db_path or db_module.DB_PATH

    setup_conn = db_module.get_connection(db_path)
    db_module.init_db(setup_conn)
    setup_conn.close()

    def application(environ, start_response):
        request = Request(environ)

        if request.path.startswith("/static/"):
            response = serve_static(request.path)
            start_response(response.status, response.headers)
            body = response.body
            return [body if isinstance(body, bytes) else body.encode("utf-8")]

        session_token = request.cookie_get("session_id")
        session = sessions.get_session(session_token)
        is_new_session = session is None
        if is_new_session:
            session_token, session = sessions.create_session()

        conn = db_module.get_connection(db_path)
        try:
            route, kwargs = router.match(request.method, request.path)
            if route is None:
                response = Response("Not Found", status="404 Not Found")
            else:
                response = route.handler(request, session, conn, **kwargs)
        finally:
            conn.close()

        if is_new_session:
            response.set_cookie("session_id", session_token)

        start_response(response.status, response.headers)
        body = response.body
        return [body if isinstance(body, bytes) else body.encode("utf-8")]

    return application


app = create_app()

if __name__ == "__main__":
    from wsgiref.simple_server import make_server

    with make_server("", 5050, app) as httpd:
        print("SupervisorLink running at http://localhost:5050")
        httpd.serve_forever()

# Author: Ben Tigere (UP2240530)
