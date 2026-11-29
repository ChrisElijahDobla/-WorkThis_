import os
import secrets
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, Response, send_file
import datetime
import json
from Database import DatabaseManager
from Services import AuthService, APIService, PlanEngine, ProgressiveEngine, AdminService, FTUEService, FallbackService, FileService, FallbackTemplateRuleError
from FetchVar import WORKOUTS_PER_DAY, format_day_workouts, ensure_seven_day_meals, ensure_seven_day_workouts, build_workout_rotation, classify_routine
from werkzeug.utils import secure_filename


app = Flask(__name__, template_folder="webpages", static_folder="static")
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "workthis_secret_key_change_in_production")
app.jinja_env.filters["format_day_workouts"] = format_day_workouts


DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "Betterced.3115",
    "port": 3306,
    "database": "wthis_db"
}

db_mgr = DatabaseManager(DB_CONFIG)
auth_svc = AuthService(db_mgr)
api_svc = APIService(
    exercisedb_key=os.environ.get("EXERCISEDB_API_KEY", "3ea5e7feffmsh706e4cafb7a3d4bp1e8d56jsn57f356bd9096"),
    spoonacular_key=os.environ.get("SPOONACULAR_API_KEY", "4373a31a22144e7fb798d31ae006a11c")
)
file_svc = FileService(db_mgr)
plan_engine = PlanEngine(db_mgr, api_svc)
prog_engine = ProgressiveEngine(db_mgr)
admin_svc = AdminService(db_mgr)
ftue_svc = FTUEService(db_mgr)

GOAL_LABELS = {"lose": "Weight loss", "gain": "Weight gain", "maintain": "Maintenance"}


def hydrate_saved_plans(rows):
    """Attaches parsed routines, meals, and goal labels to Saved_plan query rows for day inspection."""
    hydrated = []
    for row in rows:
        item = dict(row)
        try:
            w_data = json.loads(item.get("workout_details") or "{}")
        except (TypeError, ValueError):
            w_data = {}
        try:
            d_data = json.loads(item.get("diet_details") or "{}")
        except (TypeError, ValueError):
            d_data = {}

        item["routines"] = ensure_seven_day_workouts(w_data.get("routines", []))
        item["meals"] = ensure_seven_day_meals(d_data.get("meals", []))
        item["macros"] = d_data.get("macros", {"protein": 0, "carbs": 0, "fat": 0})
        goal_code = item.get("target_goal", "maintain")
        item["goal_label"] = GOAL_LABELS.get(goal_code, goal_code.capitalize())
        item["date_label"] = item["date_assigned"].strftime("%Y-%m-%d") if item.get("date_assigned") else ""
        hydrated.append(item)
    return hydrated


def build_sparkline(metrics_list):
    """Computes SVG coordinates in Python so zero data processing lives in JS."""
    recent = metrics_list[-12:]
    weights = [float(m["user_weight"]) for m in recent]
    if len(weights) < 2:
        return None
    mn, mx = min(weights), max(weights)
    span = (mx - mn) or 1.0
    W, H, n = 300, 110, len(weights)
    pts = [
        (round(i / (n - 1) * (W - 24) + 12, 1), round(H - 22 - (w - mn) / span * (H - 44), 1))
        for i, w in enumerate(weights)
    ]
    line = " ".join(f"{x},{y}" for x, y in pts)
    area = f"12,{H - 8} {line} {W - 12},{H - 8}"
    return {
        "pts": pts,
        "line": line,
        "area": area,
        "last": pts[-1],
        "min_w": mn,
        "max_w": mx,
        "count": n,
        "first_w": weights[0],
        "latest_w": weights[-1]
    }


@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = request.args.get("error")
    mode = request.args.get("mode", "login")

    if request.method == "POST":
        action = request.form.get("action", "login")
        email = request.form.get("email", "").strip()
        password = request.form.get("pw", "")

        if action == "register":
            name = request.form.get("name", "").strip()
            confirm_pw = request.form.get("confirm_pw", "")
            agreed_terms = bool(request.form.get("agree_terms"))
            mode = "register"
            if not name:
                error = "Name is required for registration."
            elif not agreed_terms:
                error = "You must agree to the Terms of Service and Privacy Policy to create an account."
            else:
                reg_error = auth_svc.register_user(
                    email, password, confirm_pw, name, agreed_terms=agreed_terms
                )
                if reg_error:
                    error = reg_error
                else:
                    user = auth_svc.authenticate_user(email, password)
                    session["user_id"] = user["user_id"]
                    session["role"] = user["role"]
                    session["name"] = user["first_name"]
                    return redirect(url_for("calculator"))
        else:
            mode = "login"
            user = auth_svc.authenticate_user(email, password)
            if user:
                session["user_id"] = user["user_id"]
                session["role"] = user["role"]
                session["name"] = user["first_name"]
                return redirect(url_for("admin") if user["role"] == "admin" else url_for("dashboard"))
            error = "Email or password is incorrect."

    return render_template("login.html", error=error, mode=mode)

@app.route("/auth/github")
def github_login():
    state = secrets.token_urlsafe(24)
    session["github_oauth_state"] = state
    redirect_uri = url_for("github_callback", _external=True)
    auth_url = auth_svc.get_github_authorize_url(redirect_uri, state)

    if not auth_url:
        return redirect(url_for("login", error="GitHub OAuth keys are not configured on the server."))
    return redirect(auth_url)


@app.route("/auth/github/callback")
def github_callback():
    expected_state = session.pop("github_oauth_state", None)
    if not expected_state or request.args.get("state") != expected_state:
        return redirect(url_for("login", error="GitHub login session expired. Please try again."))

    code = request.args.get("code")
    if not code:
        return redirect(url_for("login", error="GitHub sign-in was canceled."))

    redirect_uri = url_for("github_callback", _external=True)
    profile = auth_svc.exchange_github_code(code, redirect_uri)
    if not profile:
        return redirect(url_for("login", error="Could not retrieve a verified email from GitHub."))

    user, is_new = auth_svc.login_or_register_oauth(profile["email"], profile["name"])
    session["user_id"] = user["user_id"]
    session["role"] = user["role"]
    session["name"] = user["first_name"]

    if is_new:
        return redirect(url_for("calculator"))
    return redirect(url_for("admin") if user["role"] == "admin" else url_for("dashboard"))


@app.context_processor
def inject_ftue():
    if "user_id" in session and session.get("role") != "admin":
        has_pending = bool(session.get("pending_plan"))
        return {"ftue": ftue_svc.get_ftue_state(session["user_id"], has_pending_plan=has_pending)}
    return {"ftue": None}


@app.route("/ftue/dismiss", methods=["POST"])
def dismiss_ftue():
    if "user_id" in session:
        ftue_svc.mark_complete(session["user_id"])
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/api/exercise-image/<exercise_id>")
def api_exercise_image(exercise_id):
    """Streams and caches ExerciseDB GIF bytes securely without exposing RapidAPI credentials."""
    if "user_id" not in session:
        return "", 401
    media = api_svc.fetch_exercise_image_bytes(exercise_id)
    if not media:
        return "", 404
    img_bytes, mimetype = media
    return Response(
        img_bytes,
        mimetype=mimetype,
        headers={"Cache-Control": "public, max-age=86400"}
    )


@app.route("/api/day-preview", methods=["POST"])
def api_day_preview():
    """Backend-only proxy that fetches and caches ExerciseDB & Spoonacular visuals + specifics."""
    if "user_id" not in session:
        return jsonify({"error": "Authentication required"}), 401

    payload = request.get_json(silent=True) or {}

    raw_workouts = payload.get("workouts")
    if not isinstance(raw_workouts, list) or not raw_workouts:
        single_w = str(payload.get("workout", "")).strip()
        raw_workouts = [single_w] if single_w else []

    raw_meals = payload.get("meals")
    if not isinstance(raw_meals, list) or not raw_meals:
        single_m = str(payload.get("meal", "")).strip()
        raw_meals = [single_m] if single_m else []

    try:
        daily_kcal = int(payload.get("calories", 0) or 0)
    except (TypeError, ValueError):
        daily_kcal = 0

    workout_payloads = [
        api_svc.get_exercise_details(api_svc.parse_workout_step(str(w)))
        for w in raw_workouts[:WORKOUTS_PER_DAY]
    ]

    meal_payloads = [
        api_svc.get_meal_recipe_details(
            api_svc.parse_meal_step(str(m), daily_kcal=daily_kcal),
            daily_kcal=daily_kcal,
        )
        for m in raw_meals
    ]

    return jsonify({
        "workouts": workout_payloads,
        "workout": workout_payloads[0] if workout_payloads else None,
        "meals": meal_payloads,
        "meal": meal_payloads[0] if meal_payloads else None,
    })


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    conn = db_mgr.get_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT * FROM User_metric WHERE user_id = %s ORDER BY metric_id ASC", (user_id,))
        metrics = cursor.fetchall()

        cursor.execute("""
            SELECT sp.saved_plan_id, sp.date_assigned, wp.target_goal, wp.workout_details, dp.calories_daily, dp.diet_details
            FROM Saved_plan sp
            JOIN Workout_plan wp ON sp.workout_id = wp.workout_id
            JOIN Diet_plan dp ON sp.diet_id = dp.diet_id
            WHERE sp.user_id = %s ORDER BY sp.saved_plan_id DESC
        """, (user_id,))
        raw_saved_plans = cursor.fetchall()
        saved_plans = hydrate_saved_plans(raw_saved_plans)

        prog_data = prog_engine.get_current_step(user_id)
        latest_metric = metrics[-1] if metrics else None
        first_metric = metrics[0] if metrics else None

        delta = 0.0
        if latest_metric and first_metric:
            delta = round(float(latest_metric["user_weight"]) - float(first_metric["user_weight"]), 1)

        active_plan = None
        if saved_plans:
            active = saved_plans[0]
            goal_code = active["target_goal"]
            cat_label = latest_metric["user_bmi_category"] if latest_metric else "Normal weight"
            active_plan = {
                "tdee": active["calories_daily"],
                "macros": active["macros"],
                "goal_code": goal_code,
                "goal_label": GOAL_LABELS.get(goal_code, goal_code.capitalize()),
                "meals": active["meals"],
                "routines": active["routines"],
                "tip": PlanEngine.get_coach_tip(cat_label, goal_code)
            }

        today_str = datetime.datetime.now().strftime("%A, %B %d")
        spark_data = build_sparkline(metrics)

        return render_template(
            "dashboard.html",
            page="dashboard",
            user_name=session.get("name"),
            today_str=today_str,
            latest=latest_metric,
            metrics=metrics,
            saved_plans=saved_plans,
            goal_labels=GOAL_LABELS,
            delta=delta,
            prog_data=prog_data,
            active_plan=active_plan,
            spark=spark_data
        )
    finally:
        cursor.close()
        conn.close()


@app.route("/calculator", methods=["GET", "POST"])
def calculator():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    error = None
    if request.method == "POST":
        try:
            w = float(request.form.get("w", 0))
            h = float(request.form.get("h", 0))
            age = int(request.form.get("age", 0))
            sex = request.form.get("sex", "f")
            goal = request.form.get("goal", "lose")
            days = int(request.form.get("days", 4))

            preview = plan_engine.generate_preview_plan(w, h, age, sex, goal, days)
            session["pending_plan"] = preview
            return redirect(url_for("plan"))
        except ValueError as ve:
            error = str(ve)

    notice = session.pop("rejected_notice", None)
    draft = session.pop("draft_inputs", None)

    conn = db_mgr.get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM User_metric WHERE user_id = %s ORDER BY metric_id DESC LIMIT 1", (user_id,))
        latest = cursor.fetchone()
        cursor.execute("SELECT gender FROM User WHERE user_id = %s", (user_id,))
        u = cursor.fetchone()
        return render_template(
            "calculator.html",
            page="calculator",
            latest=latest,
            user=u,
            draft=draft,
            notice=notice,
            error=error
        )
    finally:
        cursor.close()
        conn.close()


@app.route("/plan")
def plan():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    pending_plan = session.get("pending_plan")
    preview_view = None
    if pending_plan:
        goal_code = pending_plan["inputs"]["goal"]
        preview_view = {
            "inputs": pending_plan["inputs"],
            "metrics": pending_plan["metrics"],
            "goal_code": goal_code,
            "goal_label": GOAL_LABELS.get(goal_code, goal_code.capitalize()),
            "macros": pending_plan["diet_rec"]["macros"],
            "meals": ensure_seven_day_meals(pending_plan["diet_rec"]["meals"]),
            "routines": pending_plan["workout_rec"]["routines"],
            "tip": pending_plan["tip"],
            "source": pending_plan.get("source", "Recommendation Engine")
        }

    conn = db_mgr.get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM User_metric WHERE user_id = %s ORDER BY metric_id DESC LIMIT 1", (user_id,))
        latest_metric = cursor.fetchone()

        cursor.execute("""
            SELECT sp.saved_plan_id, wp.target_goal, wp.workout_details, dp.calories_daily, dp.diet_details
            FROM Saved_plan sp
            JOIN Workout_plan wp ON sp.workout_id = wp.workout_id
            JOIN Diet_plan dp ON sp.diet_id = dp.diet_id
            WHERE sp.user_id = %s ORDER BY sp.saved_plan_id DESC LIMIT 1
        """, (user_id,))
        saved_plan = cursor.fetchone()

        active_plan = None
        if saved_plan:
            diet_details = json.loads(saved_plan["diet_details"])
            workout_details = json.loads(saved_plan["workout_details"])
            goal_code = saved_plan["target_goal"]
            cat_label = latest_metric["user_bmi_category"] if latest_metric else "Normal weight"
            active_plan = {
                "tdee": saved_plan["calories_daily"],
                "goal_code": goal_code,
                "goal_label": GOAL_LABELS.get(goal_code, goal_code.capitalize()),
                "macros": diet_details.get("macros", {"protein": 0, "carbs": 0, "fat": 0}),
                "meals": ensure_seven_day_meals(diet_details.get("meals", [])),
                "routines": ensure_seven_day_workouts(workout_details.get("routines", [])),
                "tip": PlanEngine.get_coach_tip(cat_label, goal_code)
            }

        prog_data = prog_engine.get_current_step(user_id)

        return render_template(
            "plan.html",
            page="plan",
            preview=preview_view,
            latest=latest_metric,
            active_plan=active_plan,
            prog_data=prog_data
        )
    finally:
        cursor.close()
        conn.close()


@app.route("/plan/confirm", methods=["POST"])
def confirm_plan():
    if "user_id" not in session:
        return redirect(url_for("login"))

    pending = session.pop("pending_plan", None)
    if pending:
        plan_engine.commit_saved_plan(session["user_id"], pending)
        return redirect(url_for("dashboard"))

    return redirect(url_for("plan"))


@app.route("/plan/reject", methods=["POST"])
def reject_plan():
    if "user_id" not in session:
        return redirect(url_for("login"))

    pending = session.pop("pending_plan", None)
    if pending and "inputs" in pending:
        session["draft_inputs"] = pending["inputs"]
    session["rejected_notice"] = "Recommended plan rejected — nothing was saved to your account. Adjust your measurements, goal, or workout days below."
    return redirect(url_for("calculator"))


@app.route("/profile", methods=["GET", "POST"])
def profile():
    if "user_id" not in session:
        return redirect(url_for("login"))
    user_id = session["user_id"]
    conn = db_mgr.get_connection()
    cursor = conn.cursor(dictionary=True)
    message = session.pop("profile_message", None)
    error = session.pop("profile_error", None)

    if request.method == "POST":
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        gender = request.form.get("gender")
        cursor.execute(
            "UPDATE User SET first_name = %s, last_name = %s, gender = %s WHERE user_id = %s",
            (first_name, last_name, gender, user_id),
        )
        conn.commit()
        session["name"] = first_name
        message = "Profile details updated successfully."

    try:
        cursor.execute("SELECT * FROM User WHERE user_id = %s", (user_id,))
        user_info = cursor.fetchone()
        cursor.execute("SELECT * FROM User_metric WHERE user_id = %s ORDER BY metric_id DESC", (user_id,))
        metrics = cursor.fetchall()
        cursor.execute(
            """
            SELECT sp.saved_plan_id, sp.date_assigned, wp.target_goal, wp.workout_details, dp.calories_daily, dp.diet_details
            FROM Saved_plan sp
            JOIN Workout_plan wp ON sp.workout_id = wp.workout_id
            JOIN Diet_plan dp ON sp.diet_id = dp.diet_id
            WHERE sp.user_id = %s ORDER BY sp.saved_plan_id DESC
            """,
            (user_id,),
        )
        raw_saved_plans = cursor.fetchall()
        saved_plans = hydrate_saved_plans(raw_saved_plans)

        return render_template(
            "profile.html",
            page="profile",
            user=user_info,
            latest=metrics[0] if metrics else None,
            metrics=metrics,
            saved_plans=saved_plans,
            goal_labels=GOAL_LABELS,
            message=message,
            error=error,
        )
    finally:
        cursor.close()
        conn.close()

@app.route("/export/metrics.csv")
def export_metrics_csv():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    csv_path = file_svc.export_metrics_csv(user_id)
    file_svc.log_event("export", f"User {user_id} exported weight history CSV.")
    return send_file(csv_path, as_attachment=True, download_name="workthis_weight_history.csv")


@app.route("/export/plan.txt")
def export_plan_txt():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    conn = db_mgr.get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT user_bmi_category FROM User_metric WHERE user_id = %s ORDER BY metric_id DESC LIMIT 1", (user_id,))
        latest_metric = cursor.fetchone()

        cursor.execute("""
            SELECT sp.saved_plan_id, sp.date_assigned, wp.target_goal, wp.workout_details, dp.calories_daily, dp.diet_details
            FROM Saved_plan sp
            JOIN Workout_plan wp ON sp.workout_id = wp.workout_id
            JOIN Diet_plan dp ON sp.diet_id = dp.diet_id
            WHERE sp.user_id = %s ORDER BY sp.saved_plan_id DESC LIMIT 1
        """, (user_id,))
        rows = hydrate_saved_plans(cursor.fetchall())
    finally:
        cursor.close()
        conn.close()

    if not rows:
        return redirect(url_for("plan"))

    active = rows[0]
    goal_code = active["target_goal"]
    cat_label = latest_metric["user_bmi_category"] if latest_metric else "Normal weight"
    plan_payload = {
        "tdee": active["calories_daily"],
        "macros": active["macros"],
        "goal_label": GOAL_LABELS.get(goal_code, goal_code.capitalize()),
        "meals": active["meals"],
        "routines": active["routines"],
        "tip": PlanEngine.get_coach_tip(cat_label, goal_code),
    }

    txt_path = file_svc.export_plan_txt(user_id, session.get("name", "Athlete"), plan_payload)
    file_svc.log_event("export", f"User {user_id} exported active plan TXT.")
    return send_file(txt_path, as_attachment=True, download_name="workthis_active_plan.txt")


@app.route("/admin/export-templates")
def admin_export_templates():
    if "user_id" not in session or session.get("role") != "admin":
        return "Access Denied: Admin Privileges Required", 403

    try:
        json_path = file_svc.export_fallback_templates_json()
    except (PermissionError, OSError) as err:
        session["admin_error"] = str(err)
        file_svc.log_event("error", f"Admin {session['user_id']} export failed: {err}")
        return redirect(url_for("admin"))
    else:
        log_err = file_svc.log_event("admin", f"Admin {session['user_id']} exported fallback templates JSON.")
        if log_err:
            session["admin_error"] = log_err
        return send_file(json_path, as_attachment=True, download_name="workthis_fallback_templates.json")
@app.route("/admin/export-log")

def admin_export_log():
    if "user_id" not in session or session.get("role") != "admin":
        return "Access Denied: Admin Privileges Required", 403

    try:
        txt_path = file_svc.export_audit_log_txt()
    except (FileNotFoundError, PermissionError, OSError) as err:
        session["admin_error"] = str(err)
        return redirect(url_for("admin"))
    else:
        file_svc.log_event("admin", f"Admin {session['user_id']} exported audit log TXT.")
        return send_file(txt_path, as_attachment=True, download_name="workthis_audit_log.txt")


@app.route("/admin/import-templates", methods=["POST"])
def admin_import_templates():
    if "user_id" not in session or session.get("role") != "admin":
        return "Access Denied: Admin Privileges Required", 403

    uploaded = request.files.get("template_file")
    if not uploaded or not uploaded.filename:
        session["admin_error"] = "Please select a .json template file before importing."
        return redirect(url_for("admin"))

    if not uploaded.filename.lower().endswith(".json"):
        session["admin_error"] = "Invalid file type. Only .json template backups are accepted."
        return redirect(url_for("admin"))

    safe_name = secure_filename(uploaded.filename)
    saved_path = file_svc.uploads_dir / safe_name

    try:
        uploaded.save(saved_path)
        restored_objs = file_svc.import_fallback_templates_json(saved_path)
    except (FileNotFoundError, PermissionError, ValueError, FallbackTemplateRuleError) as err:
        session["admin_error"] = f"Import rejected: {err}"
        file_svc.log_event("error", f"Template import failed ({safe_name}): {err}")
    else:
        session["admin_message"] = (
            f"Successfully deserialized and restored {len(restored_objs)} WorkoutPlan template(s) from {safe_name}."
        )
        file_svc.log_event("admin", f"Admin {session['user_id']} imported {len(restored_objs)} templates from {safe_name}.")
    finally:
        # Clean up temporary upload artifact regardless of success or failure
        if saved_path.exists():
            try:
                saved_path.unlink()
            except OSError:
                pass

    return redirect(url_for("admin"))

@app.route("/profile/clear_data", methods=["POST"])
def clear_data():
    if "user_id" not in session:
        return redirect(url_for("login"))
    password = request.form.get("confirm_password", "")
    err = auth_svc.clear_user_data(session["user_id"], password)
    if err:
        session["profile_error"] = err
    else:
        session.pop("pending_plan", None)
        session["profile_message"] = "All fitness history, saved plans, and progress steps have been cleared."
    return redirect(url_for("profile"))


@app.route("/profile/delete_account", methods=["POST"])
def delete_account():
    if "user_id" not in session:
        return redirect(url_for("login"))
    password = request.form.get("confirm_password", "")
    err = auth_svc.delete_user_account(session["user_id"], password)
    if err:
        session["profile_error"] = err
        return redirect(url_for("profile"))
    session.clear()
    return redirect(url_for("login"))


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if "user_id" not in session or session.get("role") != "admin":
        return "Access Denied: Admin Privileges Required", 403

    message = session.pop("admin_message", None)
    error = session.pop("admin_error", None)

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "save_template":
                raw_wid = (request.form.get("workout_id") or "").strip()
                wid = int(raw_wid) if raw_wid else None
                goal = request.form.get("target_goal", "lose")
                routines = request.form.get("routines", "")
                admin_svc.save_workout_template(wid, goal, routines)
                message = "Fallback workout template saved."
                file_svc.log_event("admin", f"Admin {session['user_id']} saved fallback template ({goal}).")
            elif action == "delete_template":
                wid = int(request.form.get("workout_id", 0))
                admin_svc.delete_workout_template(wid)
                message = f"Fallback template #{wid} deleted."
                file_svc.log_event("admin", f"Admin {session['user_id']} deleted fallback template #{wid}.")
        except (ValueError, LookupError, FallbackTemplateRuleError) as err:
            error = str(err)
            file_svc.log_event("error", f"Admin template action '{action}' rejected: {err}")

    audit_logs, log_warning = file_svc.read_recent_logs(limit=10)
    if log_warning and not error:
        error = log_warning

    data = admin_svc.get_overview_data()
    diet_by_goal = {dt["target_goal"]: dt for dt in data["diet_templates"]}
    default_kcal_map = {"fallback_lose": 1800, "fallback_maintain": 2100, "fallback_gain": 2500}

    for wt in data["workout_templates"]:
        raw_routines = wt.get("routines") or []
        if len(raw_routines) >= 21 and len(raw_routines) % WORKOUTS_PER_DAY == 0:
            expanded = ensure_seven_day_workouts(raw_routines)
        else:
            active_cnt = sum(1 for r in raw_routines if classify_routine(r) is not None) or 4
            expanded, _ = build_workout_rotation(
                raw_routines,
                lambda _: None,
                days=min(7, active_cnt),
                exercises_per_day=WORKOUTS_PER_DAY,
            )
        wt["preview_routines"] = expanded

        dt = diet_by_goal.get(wt["target_goal"], {})
        goal_short = wt["target_goal"].replace("fallback_", "")
        raw_meals = dt.get("meals") or FallbackService.STATIC_MEALS.get(
            goal_short, FallbackService.STATIC_MEALS["maintain"]
        )
        wt["preview_meals"] = ensure_seven_day_meals(raw_meals)
        wt["preview_calories"] = dt.get("calories_daily") or default_kcal_map.get(wt["target_goal"], 2000)

    users = data["users"]
    with_bmi = [u for u in users if u["latest_bmi"] is not None]
    avg_bmi = round(sum(float(u["latest_bmi"]) for u in with_bmi) / len(with_bmi), 1) if with_bmi else "—"
    cats = ["Underweight", "Normal weight", "Overweight", "Obese"]
    cat_counts = [sum(1 for u in with_bmi if u["latest_cat"] == c) for c in cats]
    max_cat = max(1, *cat_counts)
    normal_pct = round(cat_counts[1] / len(with_bmi) * 100) if with_bmi else 0

    return render_template(
        "admin.html",
        page="admin",
        message=message,
        error=error,
        audit_logs=audit_logs,
        users=users,
        logs=data["logs"],
        workout_templates=data["workout_templates"],
        diet_templates=data["diet_templates"],
        avg_bmi=avg_bmi,
        normal_pct=normal_pct,
        cats=list(zip(cats, cat_counts)),
        max_cat=max_cat
    )


@app.route("/log_weight", methods=["POST"])
def log_weight():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    try:
        w = float(request.form.get("w", 0))
    except ValueError:
        return redirect(url_for("dashboard"))

    conn = db_mgr.get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM User_metric WHERE user_id = %s ORDER BY metric_id DESC LIMIT 1", (user_id,))
        last = cursor.fetchone()

        cursor.execute("""
            SELECT wp.target_goal, wp.workout_details FROM Saved_plan sp
            JOIN Workout_plan wp ON sp.workout_id = wp.workout_id
            WHERE sp.user_id = %s ORDER BY sp.saved_plan_id DESC LIMIT 1
        """, (user_id,))
        last_plan = cursor.fetchone()
        active_goal = last_plan["target_goal"] if last_plan else "lose"

        prev_days = 4
        if last_plan and last_plan.get("workout_details"):
            try:
                prev_routines = json.loads(last_plan["workout_details"]).get("routines", [])
                if prev_routines and len(prev_routines) % WORKOUTS_PER_DAY == 0:
                    active_chunks = [
                        prev_routines[i : i + WORKOUTS_PER_DAY]
                        for i in range(0, len(prev_routines), WORKOUTS_PER_DAY)
                        if prev_routines[i : i + WORKOUTS_PER_DAY]
                        and not str(prev_routines[i]).lower().startswith("rest")
                    ]
                    if active_chunks:
                        prev_days = max(1, min(7, len(active_chunks)))
            except (TypeError, ValueError):
                pass

        if last:
            h = float(last["user_height"])
            age = int(last["user_age"])
            cursor.execute("SELECT gender FROM User WHERE user_id = %s", (user_id,))
            u = cursor.fetchone()
            gender = u["gender"] if u and u["gender"] else "f"

            plan_engine.log_weight_checkin(user_id, w, h, age, gender, active_goal, prev_days)
    except ValueError:
        pass
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("dashboard"))


@app.route("/undo_weight", methods=["POST"])
def undo_weight():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    conn = db_mgr.get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT metric_id FROM User_metric WHERE user_id = %s ORDER BY metric_id DESC", (user_id,))
        rows = cursor.fetchall()
        if len(rows) > 1:
            cursor.execute("DELETE FROM User_metric WHERE metric_id = %s", (rows[0]["metric_id"],))
            conn.commit()
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("dashboard"))


@app.route("/progressive/next", methods=["POST"])
def progressive_next():
    if "user_id" in session:
        prog_engine.advance_step(session["user_id"])
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(host="localhost", debug=True, port=5000)