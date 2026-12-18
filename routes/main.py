"""
routes/main.py - Public storefront, shopping cart and checkout routes.
"""

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from config import CATEGORIES
from services.store import (
    StorageError,
    filter_items,
    get_item,
    get_order,
    list_items,
    save_order,
)

main_bp = Blueprint("main", __name__)


# ---------------- HELPER FUNCTIONS ----------------

@main_bp.app_template_filter("format_inr")
def format_inr(value):
    """Format rupee amounts using Indian numbering."""
    try:
        amount = int(round(float(value)))
    except (TypeError, ValueError):
        return "₹0"

    sign = "-" if amount < 0 else ""
    digits = str(abs(amount))

    if len(digits) <= 3:
        return f"{sign}₹{digits}"

    last_three = digits[-3:]
    rest = digits[:-3]
    groups = []

    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]

    if rest:
        groups.append(rest)

    formatted_rest = ",".join(reversed(groups))
    return f"{sign}₹{formatted_rest},{last_three}"


def get_stock(item):
    """Return a safe non-negative stock quantity."""
    try:
        return max(0, int(item.get("stock", 0)))
    except (TypeError, ValueError):
        return 0


@main_bp.app_context_processor
def inject_globals():
    """Make shared values available in every template."""
    cart = session.get("cart", {})

    try:
        cart_count = sum(int(qty) for qty in cart.values())
    except (TypeError, ValueError, AttributeError):
        cart_count = 0

    return {
        "categories": CATEGORIES,
        "storage_mode": current_app.config.get("STORAGE_MODE", "json"),
        "cart_count": cart_count,
    }


@main_bp.app_template_global("item_image")
def item_image(item):
    """Resolve an item's image path."""
    raw = str(item.get("image") or "").strip()

    if raw.startswith(("http://", "https://", "/static/")):
        return raw

    filename = raw or "placeholder.svg"
    return url_for("static", filename=f"images/{filename}")


CATEGORY_IMAGES = {
    "Necklaces": "necklace.svg",
    "Earrings": "earrings.svg",
    "Bangles": "bangles.svg",
    "Rings": "rings.svg",
    "Maang Tikka": "maang_tikka.svg",
    "Waist Belts": "waist_belt.svg",
}


# ---------------- HOMEPAGE ----------------

@main_bp.route("/")
def home():
    """Render the homepage."""
    selected_category = request.args.get("category", "").strip()

    if selected_category not in CATEGORIES:
        selected_category = ""

    try:
        all_items = list_items()
    except StorageError as exc:
        flash(str(exc), "error")
        all_items = []

    category_cards = []

    for name in CATEGORIES:
        count = sum(
            1 for item in all_items
            if item.get("category") == name
        )

        category_cards.append({
            "name": name,
            "count": count,
            "image": CATEGORY_IMAGES.get(name, "placeholder.svg"),
        })

    if selected_category:
        display_items = [
            item for item in all_items
            if item.get("category") == selected_category
        ]
    else:
        featured = [
            item for item in all_items
            if item.get("featured")
        ]
        display_items = featured if featured else all_items[:8]

    return render_template(
        "index.html",
        category_cards=category_cards,
        items=display_items,
        selected_category=selected_category,
    )


# ---------------- CATEGORY PAGE ----------------

@main_bp.route("/category/<name>")
def category_view(name):
    """Show jewellery in one category."""
    if name not in CATEGORIES:
        return render_template("404.html"), 404

    sort = request.args.get("sort", "").strip()

    try:
        items = filter_items(category=name, sort=sort)
    except StorageError as exc:
        flash(str(exc), "error")
        items = []

    return render_template(
        "category.html",
        category=name,
        selected_category=name,
        items=items,
        sort=sort,
    )


# ---------------- SEARCH ----------------

@main_bp.route("/search")
def search():
    """Search and filter jewellery."""
    query = request.args.get("q", "").strip()
    selected_category = request.args.get("category", "").strip()

    if selected_category not in CATEGORIES:
        selected_category = ""

    sort = request.args.get("sort", "").strip()

    try:
        items = filter_items(
            query=query,
            category=selected_category,
            sort=sort,
        )
    except StorageError as exc:
        flash(str(exc), "error")
        items = []

    return render_template(
        "search.html",
        query=query,
        selected_category=selected_category,
        sort=sort,
        items=items,
    )


@main_bp.route("/api/search")
def api_search():
    """API for live JavaScript search suggestions."""
    query = request.args.get("q", "").strip()
    selected_category = request.args.get("category", "").strip()

    if selected_category not in CATEGORIES:
        selected_category = ""

    if not query:
        return jsonify([])

    try:
        matches = filter_items(
            query=query,
            category=selected_category,
        )[:6]
    except StorageError as exc:
        return jsonify({"error": str(exc)}), 503

    return jsonify([
        {
            "id": item.get("id", ""),
            "name": item.get("name", ""),
            "category": item.get("category", ""),
            "price": item.get("price", 0),
            "formatted_price": format_inr(item.get("price", 0)),
            "image_url": item_image(item),
        }
        for item in matches
    ])


# ---------------- SHOPPING CART ----------------

@main_bp.route("/cart")
def view_cart():
    """Display shopping cart items and total."""
    cart = session.get("cart", {})
    cart_items = []
    subtotal = 0

    for item_id, quantity in cart.items():
        try:
            item = get_item(item_id)
            quantity = int(quantity)
        except (StorageError, TypeError, ValueError):
            continue

        if not item or quantity <= 0:
            continue

        stock = get_stock(item)

        if stock <= 0:
            continue

        quantity = min(quantity, stock)

        price = float(item.get("price", 0))
        item_total = price * quantity
        subtotal += item_total

        cart_items.append({
            **item,
            "id": item_id,
            "quantity": quantity,
            "item_total": item_total,
            "image": item_image(item),
        })

    return render_template(
        "cart.html",
        cart_items=cart_items,
        subtotal=subtotal,
        total=subtotal,
    )


@main_bp.route("/cart/add/<item_id>", methods=["POST"])
def add_to_cart(item_id):
    """Add a product without exceeding available stock."""
    try:
        item = get_item(item_id)
    except StorageError as exc:
        flash(str(exc), "error")
        return redirect(url_for("main.home"))

    if not item:
        flash("Jewellery item not found.", "error")
        return redirect(url_for("main.home"))

    stock = get_stock(item)

    if stock <= 0:
        flash("Sorry, this item is out of stock.", "warning")
        return redirect(request.referrer or url_for("main.home"))

    cart = session.get("cart", {})

    try:
        current_quantity = int(cart.get(item_id, 0))
    except (TypeError, ValueError):
        current_quantity = 0

    if current_quantity >= stock:
        flash(
            f"Only {stock} units of {item.get('name', 'this item')} are available.",
            "warning",
        )
    else:
        cart[item_id] = current_quantity + 1
        session["cart"] = cart
        session.modified = True

        flash(
            f"{item.get('name', 'Item')} added to your cart!",
            "success",
        )

    return redirect(request.referrer or url_for("main.home"))


@main_bp.route("/cart/update", methods=["POST"])
def update_cart():
    """Update quantities without exceeding available stock."""
    cart = session.get("cart", {})
    updated_cart = {}
    messages = []

    for item_id, old_quantity in cart.items():
        try:
            item = get_item(item_id)
        except StorageError:
            continue

        if not item:
            continue

        stock = get_stock(item)

        if stock <= 0:
            messages.append(
                f"{item.get('name', 'An item')} is out of stock and was removed."
            )
            continue

        try:
            quantity = int(
                request.form.get(f"quantity_{item_id}", old_quantity)
            )
        except (TypeError, ValueError):
            quantity = int(old_quantity)

        if quantity <= 0:
            continue

        if quantity > stock:
            quantity = stock
            messages.append(
                f"{item.get('name', 'An item')}: quantity adjusted to available stock ({stock})."
            )

        updated_cart[item_id] = quantity

    session["cart"] = updated_cart
    session.modified = True

    if messages:
        for message in messages:
            flash(message, "warning")
    else:
        flash("Your cart has been updated.", "success")

    return redirect(url_for("main.view_cart"))


@main_bp.route("/cart/remove/<item_id>", methods=["POST"])
def remove_from_cart(item_id):
    """Remove one product from the cart."""
    cart = session.get("cart", {})
    cart.pop(item_id, None)

    session["cart"] = cart
    session.modified = True

    flash("Item removed from your cart.", "success")
    return redirect(url_for("main.view_cart"))


# ---------------- CHECKOUT ----------------

@main_bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    """Collect customer details and place an order."""
    cart = session.get("cart", {})

    if not cart:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("main.view_cart"))

    cart_items = []
    order_items = []
    subtotal = 0

    for item_id, quantity in cart.items():
        try:
            item = get_item(item_id)
            quantity = int(quantity)
        except (StorageError, TypeError, ValueError):
            continue

        if not item or quantity <= 0:
            continue

        stock = get_stock(item)

        if stock < quantity:
            flash(
                f"Only {stock} units of {item.get('name', 'an item')} are available. Please update your cart.",
                "warning",
            )
            return redirect(url_for("main.view_cart"))

        price = float(item.get("price", 0))
        item_total = price * quantity
        subtotal += item_total

        cart_items.append({
            **item,
            "id": item_id,
            "quantity": quantity,
            "item_total": item_total,
            "image": item_image(item),
        })

        order_items.append({
            "product_id": item_id,
            "name": item.get("name", ""),
            "category": item.get("category", ""),
            "price": price,
            "quantity": quantity,
            "item_total": item_total,
            "image": item.get("image", ""),
        })

    if not cart_items:
        session["cart"] = {}
        flash("Your cart has no valid products.", "warning")
        return redirect(url_for("main.view_cart"))

    if request.method == "POST":
        customer_name = request.form.get("customer_name", "").strip()
        mobile = request.form.get("mobile", "").strip()
        address = request.form.get("address", "").strip()

        if not customer_name or not mobile or not address:
            flash("Please fill in all customer details.", "error")

        elif not mobile.isdigit() or len(mobile) != 10:
            flash("Please enter a valid 10-digit mobile number.", "error")

        else:
            order_data = {
                "customer_name": customer_name,
                "mobile": mobile,
                "address": address,
                "items": order_items,
                "subtotal": subtotal,
                "total": subtotal,
                "status": "Pending",
            }

            try:
                saved_order = save_order(order_data)

                session["cart"] = {}
                session.modified = True

                return redirect(
                    url_for(
                        "main.order_confirmation",
                        order_id=saved_order["order_id"],
                    )
                )

            except (StorageError, ValueError, KeyError) as exc:
                flash(f"Unable to place order: {exc}", "error")

    return render_template(
        "checkout.html",
        cart_items=cart_items,
        subtotal=subtotal,
        total=subtotal,
    )


# ---------------- ORDER CONFIRMATION ----------------

@main_bp.route("/order/<order_id>")
def order_confirmation(order_id):
    """Display order confirmation."""
    try:
        order = get_order(order_id)
    except StorageError as exc:
        flash(str(exc), "error")
        return redirect(url_for("main.home"))

    if not order:
        return render_template("404.html"), 404

    return render_template(
        "order_confirmation.html",
        order=order,
    )


# ---------------- HEALTH CHECK ----------------

@main_bp.route("/health")
def health():
    """Lightweight application health check."""
    return jsonify({
        "status": "ok",
        "storage_mode": current_app.config.get("STORAGE_MODE", "json"),
    })