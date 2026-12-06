import calendar
import sys
from datetime import date, datetime, timedelta

from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   url_for)
from flask_login import (LoginManager, current_user, login_required,
                         login_user, logout_user)
from sqlalchemy import func, or_

import config
from models import (METHODS, STATUSES, Admin, Category, Customer, Order,
                    OrderItem, Payment, Product, db)

app = Flask(__name__)
app.config.from_object(config)
db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "আগে লগইন করুন।"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(Admin, int(user_id))


@app.template_filter("taka")
def taka(value):
    return "৳{:,.0f}".format(value or 0)


@app.context_processor
def inject_globals():
    alerts = 0
    if current_user.is_authenticated:
        alerts = sum(1 for o in Order.query.all() if o.due > 0)
    return dict(today=date.today(), alert_count=alerts, STATUSES=STATUSES, METHODS=METHODS)


# ---------------------------------------------------------------- helpers
def to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def business_totals():
    sales = db.session.query(func.coalesce(func.sum(OrderItem.qty * OrderItem.price), 0)) \
        .join(Order, Order.id == OrderItem.order_id).filter(Order.status != "Cancelled").scalar()
    paid = db.session.query(func.coalesce(func.sum(Payment.amount), 0)) \
        .join(Order, Order.id == Payment.order_id).filter(Order.status != "Cancelled").scalar()
    sales, paid = float(sales), float(paid)
    return sales, paid, max(sales - paid, 0)


def sales_series(days):
    """চার্টের জন্য (লেবেল, বিক্রির পরিমাণ) তালিকা।"""
    today = date.today()
    data = {}
    if days <= 90:
        start = datetime.combine(today - timedelta(days=days - 1), datetime.min.time())
        for i in range(days):
            data[(start + timedelta(days=i)).strftime("%b %d")] = 0
        fmt = "%b %d"
    else:
        keys = []
        for i in range(11, -1, -1):
            mm, yy = today.month - i, today.year
            while mm <= 0:
                mm += 12
                yy -= 1
            keys.append((yy, mm))
            data[f"{calendar.month_abbr[mm]} {yy}"] = 0
        start = datetime(keys[0][0], keys[0][1], 1)
        fmt = "%b %Y"
    orders = Order.query.filter(Order.order_date >= start, Order.status != "Cancelled").all()
    for o in orders:
        key = o.order_date.strftime(fmt)
        if key in data:
            data[key] += o.total
    return list(data.keys()), list(data.values())


def set_status(order, new_status):
    old = order.status
    if old == new_status:
        return True
    if new_status == "Cancelled" and old != "Cancelled":
        for i in order.items:
            i.product.stock += i.qty
    elif old == "Cancelled" and new_status != "Cancelled":
        for i in order.items:
            if i.product.stock < i.qty:
                return False
        for i in order.items:
            i.product.stock -= i.qty
    order.status = new_status
    return True


# ---------------------------------------------------------------- login
@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = Admin.query.filter_by(username=username).first()
        if admin and admin.check_password(password):
            login_user(admin)
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("ইউজার নেম বা পাসওয়ার্ড ভুল হয়েছে।", "danger")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("আপনি লগআউট হয়েছেন।", "success")
    return redirect(url_for("login"))


# ---------------------------------------------------------------- dashboard
@app.route("/")
@login_required
def dashboard():
    sales, paid, due = business_totals()
    month_start = datetime.combine(date.today().replace(day=1), datetime.min.time())
    stats = dict(
        customers=Customer.query.count(),
        products=Product.query.count(),
        orders=Order.query.count(),
        sales=sales,
        due=due,
        new_customers=Customer.query.filter(Customer.created_at >= month_start).count(),
        new_orders=Order.query.filter(Order.order_date >= month_start).count(),
        low_stock=Product.query.filter(Product.stock <= 5).count(),
    )
    recent_customers = Customer.query.order_by(Customer.id.desc()).limit(3).all()
    recent_orders = Order.query.order_by(Order.id.desc()).limit(3).all()
    return render_template("dashboard.html", stats=stats,
                           recent_customers=recent_customers, recent_orders=recent_orders)


@app.route("/api/sales")
@login_required
def api_sales():
    days = request.args.get("days", 30, type=int)
    labels, values = sales_series(days)
    return jsonify(labels=labels, values=values)


@app.route("/search")
@login_required
def search():
    q = request.args.get("q", "").strip()
    customers, products = [], []
    if q:
        like = f"%{q}%"
        customers = Customer.query.filter(or_(Customer.name.ilike(like), Customer.phone.ilike(like))).all()
        products = Product.query.filter(Product.name.ilike(like)).all()
    return render_template("search.html", q=q, customers=customers, products=products)


# ---------------------------------------------------------------- customers
@app.route("/customers")
@login_required
def customers():
    q = request.args.get("q", "").strip()
    query = Customer.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Customer.name.ilike(like), Customer.phone.ilike(like),
                                 Customer.address.ilike(like)))
    return render_template("customers.html", customers=query.order_by(Customer.id.desc()).all(), q=q)


def save_customer(customer):
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    if not name or not phone:
        flash("নাম ও ফোন নম্বর অবশ্যই দিতে হবে।", "danger")
        return False
    customer.name = name
    customer.phone = phone
    customer.email = request.form.get("email", "").strip()
    customer.address = request.form.get("address", "").strip()
    customer.note = request.form.get("note", "").strip()
    return True


@app.route("/customers/add", methods=["GET", "POST"])
@login_required
def customer_add():
    if request.method == "POST":
        c = Customer()
        if save_customer(c):
            db.session.add(c)
            db.session.commit()
            flash("নতুন কাস্টমার যোগ হয়েছে।", "success")
            return redirect(url_for("customer_detail", cid=c.id))
    return render_template("customer_form.html", customer=None)


@app.route("/customers/<int:cid>")
@login_required
def customer_detail(cid):
    c = db.get_or_404(Customer, cid)
    orders = sorted(c.orders, key=lambda o: o.id, reverse=True)
    return render_template("customer_detail.html", customer=c, orders=orders)


@app.route("/customers/<int:cid>/edit", methods=["GET", "POST"])
@login_required
def customer_edit(cid):
    c = db.get_or_404(Customer, cid)
    if request.method == "POST":
        if save_customer(c):
            db.session.commit()
            flash("কাস্টমারের তথ্য আপডেট হয়েছে।", "success")
            return redirect(url_for("customer_detail", cid=c.id))
    return render_template("customer_form.html", customer=c)


@app.route("/customers/<int:cid>/delete", methods=["POST"])
@login_required
def customer_delete(cid):
    c = db.get_or_404(Customer, cid)
    if c.orders:
        flash("এই কাস্টমারের অর্ডার আছে, তাই মোছা যাবে না। আগে অর্ডারগুলো মুছুন।", "danger")
        return redirect(url_for("customer_detail", cid=cid))
    db.session.delete(c)
    db.session.commit()
    flash("কাস্টমার মুছে ফেলা হয়েছে।", "success")
    return redirect(url_for("customers"))


# ---------------------------------------------------------------- products
@app.route("/products")
@login_required
def products():
    q = request.args.get("q", "").strip()
    cat = request.args.get("category", type=int)
    query = Product.query
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    if cat:
        query = query.filter(Product.category_id == cat)
    return render_template("products.html", products=query.order_by(Product.id.desc()).all(),
                           categories=Category.query.order_by(Category.name).all(), q=q, cat=cat)


def save_product(p):
    name = request.form.get("name", "").strip()
    if not name:
        flash("প্রোডাক্টের নাম দিতে হবে।", "danger")
        return False
    p.name = name
    p.category_id = request.form.get("category_id", type=int)
    p.price = to_float(request.form.get("price"))
    p.stock = request.form.get("stock", 0, type=int)
    return True


@app.route("/products/add", methods=["GET", "POST"])
@login_required
def product_add():
    if request.method == "POST":
        p = Product()
        if save_product(p):
            db.session.add(p)
            db.session.commit()
            flash("নতুন প্রোডাক্ট যোগ হয়েছে।", "success")
            return redirect(url_for("products"))
    return render_template("product_form.html", product=None,
                           categories=Category.query.order_by(Category.name).all())


@app.route("/products/<int:pid>/edit", methods=["GET", "POST"])
@login_required
def product_edit(pid):
    p = db.get_or_404(Product, pid)
    if request.method == "POST":
        if save_product(p):
            db.session.commit()
            flash("প্রোডাক্ট আপডেট হয়েছে।", "success")
            return redirect(url_for("products"))
    return render_template("product_form.html", product=p,
                           categories=Category.query.order_by(Category.name).all())


@app.route("/products/<int:pid>/delete", methods=["POST"])
@login_required
def product_delete(pid):
    p = db.get_or_404(Product, pid)
    if OrderItem.query.filter_by(product_id=pid).first():
        flash("এই প্রোডাক্ট অর্ডারে ব্যবহার হয়েছে, তাই মোছা যাবে না। স্টক ০ করে রাখতে পারেন।", "danger")
    else:
        db.session.delete(p)
        db.session.commit()
        flash("প্রোডাক্ট মুছে ফেলা হয়েছে।", "success")
    return redirect(url_for("products"))


@app.route("/categories/add", methods=["POST"])
@login_required
def category_add():
    name = request.form.get("name", "").strip()
    if name and not Category.query.filter(func.lower(Category.name) == name.lower()).first():
        db.session.add(Category(name=name))
        db.session.commit()
        flash("ক্যাটাগরি যোগ হয়েছে।", "success")
    else:
        flash("ক্যাটাগরির নাম খালি বা আগে থেকেই আছে।", "danger")
    return redirect(request.referrer or url_for("products"))


@app.route("/categories/<int:cid>/delete", methods=["POST"])
@login_required
def category_delete(cid):
    c = db.get_or_404(Category, cid)
    if c.products:
        flash("এই ক্যাটাগরিতে প্রোডাক্ট আছে, তাই মোছা যাবে না।", "danger")
    else:
        db.session.delete(c)
        db.session.commit()
        flash("ক্যাটাগরি মুছে ফেলা হয়েছে।", "success")
    return redirect(url_for("products"))


# ---------------------------------------------------------------- orders
@app.route("/orders")
@login_required
def orders():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    query = Order.query.join(Customer)
    if q:
        query = query.filter(or_(Customer.name.ilike(f"%{q}%"), Customer.phone.ilike(f"%{q}%")))
    if status in STATUSES:
        query = query.filter(Order.status == status)
    return render_template("orders.html", orders=query.order_by(Order.id.desc()).all(), q=q, status=status)


@app.route("/orders/add", methods=["GET", "POST"])
@login_required
def order_add():
    customers_list = Customer.query.order_by(Customer.name).all()
    products_list = Product.query.filter(Product.stock > 0).order_by(Product.name).all()
    if request.method == "POST":
        customer = db.session.get(Customer, request.form.get("customer_id", type=int) or 0)
        lines = []
        for pid, qty in zip(request.form.getlist("product_id"), request.form.getlist("qty")):
            try:
                pid, qty = int(pid), int(qty)
            except ValueError:
                continue
            product = db.session.get(Product, pid)
            if product and qty > 0:
                lines.append((product, qty))
        needed = {}
        for product, qty in lines:
            needed[product.id] = needed.get(product.id, 0) + qty
        error = None
        if not customer:
            error = "কাস্টমার সিলেক্ট করুন।"
        elif not lines:
            error = "কমপক্ষে একটা প্রোডাক্ট যোগ করুন।"
        else:
            for product, _ in lines:
                if needed[product.id] > product.stock:
                    error = f"{product.name} এর স্টক কম আছে (স্টক: {product.stock})।"
                    break
        if error:
            flash(error, "danger")
        else:
            status = request.form.get("status", "Pending")
            order = Order(customer_id=customer.id, status=status if status in STATUSES[:3] else "Pending",
                          note=request.form.get("note", "").strip())
            for product, qty in lines:
                order.items.append(OrderItem(product_id=product.id, qty=qty, price=product.price))
                product.stock -= qty
            db.session.add(order)
            db.session.flush()
            paid = min(max(to_float(request.form.get("paid")), 0), order.total)
            if paid > 0:
                order.payments.append(Payment(amount=paid, method=request.form.get("method", "Cash"),
                                              note="অর্ডারের সময় জমা"))
            db.session.commit()
            flash("নতুন অর্ডার তৈরি হয়েছে।", "success")
            return redirect(url_for("order_detail", oid=order.id))
    return render_template("order_form.html", customers=customers_list, products=products_list,
                           selected=request.args.get("customer_id", type=int))


@app.route("/orders/<int:oid>")
@login_required
def order_detail(oid):
    return render_template("order_detail.html", order=db.get_or_404(Order, oid))


@app.route("/orders/<int:oid>/status", methods=["POST"])
@login_required
def order_status(oid):
    order = db.get_or_404(Order, oid)
    new_status = request.form.get("status")
    if new_status in STATUSES:
        if set_status(order, new_status):
            db.session.commit()
            flash("অর্ডারের স্ট্যাটাস বদলানো হয়েছে।", "success")
        else:
            flash("স্টক কম থাকায় স্ট্যাটাস বদলানো গেল না।", "danger")
    return redirect(url_for("order_detail", oid=oid))


@app.route("/orders/<int:oid>/delete", methods=["POST"])
@login_required
def order_delete(oid):
    order = db.get_or_404(Order, oid)
    if order.status != "Cancelled":
        for i in order.items:
            i.product.stock += i.qty
    db.session.delete(order)
    db.session.commit()
    flash("অর্ডার মুছে ফেলা হয়েছে।", "success")
    return redirect(url_for("orders"))


# ---------------------------------------------------------------- sales
@app.route("/sales")
@login_required
def sales():
    start = request.args.get("from", "")
    end = request.args.get("to", "")
    query = Order.query.filter(Order.status != "Cancelled")
    try:
        if start:
            query = query.filter(Order.order_date >= datetime.strptime(start, "%Y-%m-%d"))
        if end:
            query = query.filter(Order.order_date < datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1))
    except ValueError:
        flash("তারিখ ঠিকভাবে দিন।", "danger")
    rows = query.order_by(Order.id.desc()).all()
    product_sales = {}
    for o in rows:
        for i in o.items:
            r = product_sales.setdefault(i.product.name, [0, 0])
            r[0] += i.qty
            r[1] += i.subtotal
    product_sales = sorted(product_sales.items(), key=lambda x: x[1][1], reverse=True)
    totals = dict(total=sum(o.total for o in rows), paid=sum(o.paid for o in rows),
                  due=sum(o.due for o in rows), count=len(rows))
    return render_template("sales.html", rows=rows, product_sales=product_sales,
                           totals=totals, start=start, end=end)


# ---------------------------------------------------------------- payments
@app.route("/payments")
@login_required
def payments():
    due_orders = [o for o in Order.query.order_by(Order.id.desc()).all() if o.due > 0]
    history_rows = Payment.query.order_by(Payment.paid_on.desc()).limit(100).all()
    return render_template("payments.html", due_orders=due_orders, payments=history_rows,
                           total_due=sum(o.due for o in due_orders))


@app.route("/payments/add", methods=["POST"])
@login_required
def payment_add():
    order = db.get_or_404(Order, request.form.get("order_id", type=int) or 0)
    amount = to_float(request.form.get("amount"))
    if amount <= 0:
        flash("সঠিক টাকার পরিমাণ দিন।", "danger")
    elif amount > order.due:
        flash(f"বাকি আছে মাত্র {order.due:,.0f} টাকা, এর বেশি জমা নেওয়া যাবে না।", "danger")
    else:
        db.session.add(Payment(order_id=order.id, amount=amount,
                               method=request.form.get("method", "Cash"),
                               note=request.form.get("note", "").strip()))
        db.session.commit()
        flash("পেমেন্ট জমা হয়েছে।", "success")
    return redirect(request.referrer or url_for("payments"))


# ---------------------------------------------------------------- history
@app.route("/history")
@login_required
def history():
    cid = request.args.get("customer_id", type=int)
    query = OrderItem.query.join(Order).filter(Order.status != "Cancelled")
    if cid:
        query = query.filter(Order.customer_id == cid)
    items = query.order_by(Order.order_date.desc()).limit(300).all()
    return render_template("history.html", items=items, cid=cid,
                           customers=Customer.query.order_by(Customer.name).all())


# ---------------------------------------------------------------- reports
@app.route("/reports")
@login_required
def reports():
    sales_total, paid_total, due_total = business_totals()
    labels, values = sales_series(365)
    month_rows = list(zip(labels, values))[::-1]
    top_products = db.session.query(Product.name, func.sum(OrderItem.qty), func.sum(OrderItem.qty * OrderItem.price)) \
        .join(OrderItem, OrderItem.product_id == Product.id).join(Order, Order.id == OrderItem.order_id) \
        .filter(Order.status != "Cancelled").group_by(Product.name) \
        .order_by(func.sum(OrderItem.qty * OrderItem.price).desc()).limit(5).all()
    top_customers = db.session.query(Customer.name, Customer.phone, func.sum(OrderItem.qty * OrderItem.price)) \
        .join(Order, Order.customer_id == Customer.id).join(OrderItem, OrderItem.order_id == Order.id) \
        .filter(Order.status != "Cancelled").group_by(Customer.id, Customer.name, Customer.phone) \
        .order_by(func.sum(OrderItem.qty * OrderItem.price).desc()).limit(5).all()
    due_customers = sorted([c for c in Customer.query.all() if c.total_due > 0],
                           key=lambda c: c.total_due, reverse=True)
    status_counts = {s: Order.query.filter_by(status=s).count() for s in STATUSES}
    low_stock = Product.query.filter(Product.stock <= 5).order_by(Product.stock).all()
    return render_template("reports.html", sales_total=sales_total, paid_total=paid_total,
                           due_total=due_total, month_rows=month_rows, labels=labels, values=values,
                           top_products=top_products, top_customers=top_customers,
                           due_customers=due_customers, status_counts=status_counts, low_stock=low_stock)


# ---------------------------------------------------------------- settings
@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        if request.form.get("action") == "profile":
            username = request.form.get("username", "").strip()
            other = Admin.query.filter(Admin.username == username, Admin.id != current_user.id).first()
            if not username or other:
                flash("ইউজার নেম খালি বা অন্য কেউ ব্যবহার করছে।", "danger")
            else:
                current_user.username = username
                current_user.full_name = request.form.get("full_name", "").strip() or "Admin"
                db.session.commit()
                flash("প্রোফাইল আপডেট হয়েছে।", "success")
        else:
            old = request.form.get("old_password", "")
            new = request.form.get("new_password", "")
            confirm = request.form.get("confirm_password", "")
            if not current_user.check_password(old):
                flash("বর্তমান পাসওয়ার্ড ভুল হয়েছে।", "danger")
            elif len(new) < 6:
                flash("নতুন পাসওয়ার্ড কমপক্ষে ৬ অক্ষরের হতে হবে।", "danger")
            elif new != confirm:
                flash("নতুন পাসওয়ার্ড দুইবার একই হয়নি।", "danger")
            else:
                current_user.set_password(new)
                db.session.commit()
                flash("পাসওয়ার্ড বদলানো হয়েছে।", "success")
        return redirect(url_for("settings"))
    return render_template("settings.html")


# ---------------------------------------------------------------- start
def init_db():
    with app.app_context():
        db.create_all()
        if not Admin.query.first():
            admin = Admin(username="admin", full_name="Admin")
            admin.set_password("admin123")
            db.session.add(admin)
        if not Category.query.first():
            for name in ["Wire & Cable", "Switch & Socket", "Light & Bulb", "Fan", "Others"]:
                db.session.add(Category(name=name))
        db.session.commit()


if __name__ == "__main__":
    try:
        init_db()
    except Exception as error:
        print("\n❌ PostgreSQL ডাটাবেজের সাথে কানেক্ট হতে পারেনি।")
        print("১) PostgreSQL চালু আছে কি না দেখুন")
        print("২) pgAdmin-এ mr_electric_crm নামে ডাটাবেজ আছে কি না দেখুন")
        print("৩) config.py ফাইলে ইউজার নেম ও পাসওয়ার্ড ঠিক আছে কি না দেখুন")
        print("\nআসল এরর:", error)
        sys.exit(1)
    print("\n✅ ডাটাবেজ কানেক্টেড! ব্রাউজারে খুলুন: http://127.0.0.1:5000")
    print("লগইন: admin / admin123\n")
    app.run(debug=True, use_reloader=False)
