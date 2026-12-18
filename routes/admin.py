"""
routes/admin.py - Password-protected Admin Dashboard.

Features:
- Admin login and logout
- View jewellery products
- Add, edit and delete products
- View customer orders
- Update order status
"""

from functools import wraps
import hmac
import secrets

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from config import CATEGORIES
from services.store import (
    StorageError,
    delete_item,
    filter_items,
    get_item,
    save_item,
    list_orders,
    update_order_status,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.app_template_global("csrf_token")
def get_csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def _verify_csrf():
    expected = session.get("_csrf_token", "")
    submitted = request.form.get("csrf_token", "")

    if not expected or not submitted or not hmac.compare_digest(
        expected, submitted
    ):
        abort(400, description="Invalid CSRF token. Please refresh and try again.")


def _safe_next_url(target):
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("admin.dashboard")


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(
                url_for("admin.login", next=request.path)
            )
        return view(*args, **kwargs)

    return wrapped


# ADMIN LOGIN

@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("is_admin"):
        return redirect(url_for("admin.dashboard"))

    password_hash = current_app.config.get("ADMIN_PASSWORD_HASH", "")
    admin_configured = bool(password_hash)
    error = None

    if request.method == "POST":
        _verify_csrf()
        submitted = request.form.get("password", "")

        if not admin_configured:
            error = "Admin login is disabled. Set ADMIN_PASSWORD_HASH in .env."

        elif submitted and check_password_hash(password_hash, submitted):
            session.clear()
            session["_csrf_token"] = secrets.token_urlsafe(32)
            session["is_admin"] = True

            flash("Welcome to Admin Dashboard!", "success")

            return redirect(
                _safe_next_url(request.args.get("next", ""))
            )

        else:
            error = "Incorrect password. Please try again."

    return render_template(
        "admin/login.html",
        error=error,
        admin_configured=admin_configured,
    )


# ADMIN LOGOUT

@admin_bp.route("/logout", methods=["POST"])
@admin_required
def logout():
    _verify_csrf()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.home"))


# PRODUCT DASHBOARD

@admin_bp.route("/")
@admin_required
def dashboard():
    query = request.args.get("q", "").strip()
    selected_category = request.args.get("category", "").strip()

    if selected_category not in CATEGORIES:
        selected_category = ""

    try:
        items = filter_items(
            query=query,
            category=selected_category,
        )
    except StorageError as exc:
        flash(str(exc), "error")
        items = []

    return render_template(
        "admin/dashboard.html",
        items=items,
        query=query,
        selected_category=selected_category,
    )


# ADD PRODUCT

@admin_bp.route("/add", methods=["GET", "POST"])
@admin_required
def add():
    if request.method == "POST":
        _verify_csrf()

        try:
            saved = save_item(request.form)
            flash(f'Added "{saved["name"]}".', "success")
            return redirect(url_for("admin.dashboard"))

        except (ValueError, StorageError) as exc:
            flash(str(exc), "error")
            return render_template(
                "admin/product_form.html",
                item=dict(request.form),
                is_edit=False,
            )

    return render_template(
        "admin/product_form.html",
        item=None,
        is_edit=False,
    )


# EDIT PRODUCT

@admin_bp.route("/edit/<item_id>", methods=["GET", "POST"])
@admin_required
def edit(item_id):
    try:
        item = get_item(item_id)
    except StorageError as exc:
        flash(str(exc), "error")
        return redirect(url_for("admin.dashboard"))

    if item is None:
        abort(404)

    if request.method == "POST":
        _verify_csrf()

        try:
            updated = save_item(request.form, item_id=item_id)
            flash(f'Updated "{updated["name"]}".', "success")
            return redirect(url_for("admin.dashboard"))

        except (ValueError, LookupError, StorageError) as exc:
            flash(str(exc), "error")
            form_preview = dict(request.form)
            form_preview["id"] = item_id

            return render_template(
                "admin/product_form.html",
                item=form_preview,
                is_edit=True,
            )

    return render_template(
        "admin/product_form.html",
        item=item,
        is_edit=True,
    )


# DELETE PRODUCT

@admin_bp.route("/delete/<item_id>", methods=["POST"])
@admin_required
def remove(item_id):
    _verify_csrf()

    try:
        deleted = delete_item(item_id)

        if deleted:
            flash("Jewellery item deleted.", "success")
        else:
            flash("Product not found.", "info")

    except StorageError as exc:
        flash(str(exc), "error")

    return redirect(url_for("admin.dashboard"))


# VIEW ALL CUSTOMER ORDERS

@admin_bp.route("/orders")
@admin_required
def orders():
    try:
        all_orders = list_orders()

        all_orders = sorted(
            all_orders,
            key=lambda order: order.get("created_at", ""),
            reverse=True,
        )

    except StorageError as exc:
        flash(str(exc), "error")
        all_orders = []

    return render_template(
        "admin/orders.html",
        orders=all_orders,
    )


# UPDATE ORDER STATUS

@admin_bp.route("/orders/update/<order_id>", methods=["POST"])
@admin_required
def update_status(order_id):
    _verify_csrf()

    new_status = request.form.get("status", "").strip()

    allowed_statuses = [
        "Pending",
        "Confirmed",
        "Shipped",
        "Delivered",
        "Cancelled",
    ]

    if new_status not in allowed_statuses:
        flash("Invalid order status.", "error")
        return redirect(url_for("admin.orders"))

    try:
        updated = update_order_status(order_id, new_status)

        if updated:
            flash(
                f"Order {order_id} updated to {new_status}.",
                "success",
            )
        else:
            flash("Order not found.", "error")

    except (ValueError, StorageError) as exc:
        flash(str(exc), "error")

    return redirect(url_for("admin.orders"))