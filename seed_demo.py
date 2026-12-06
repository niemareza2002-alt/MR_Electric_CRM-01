from datetime import datetime, timedelta

from app import app, init_db
from models import Category, Customer, Order, OrderItem, Payment, Product, db

init_db()

CUSTOMERS = [
    ("Rahim Ahmed", "01712-345678", "Shailkupa, Jhenaidah", "নিয়মিত কাস্টমার"),
    ("Sadia Islam", "01823-456789", "Hospital Gate, Shailkupa", ""),
    ("Tanvir Hasan", "01934-567890", "Kaliganj, Jhenaidah", "বাকিতে কেনে"),
    ("Nusrat Jahan", "01611-223344", "Shailkupa Bazar", ""),
    ("Kamal Hossain", "01755-667788", "Kushtia Road, Shailkupa", "ঠিকাদার"),
    ("Farhana Akter", "01911-889900", "Jhenaidah Sadar", ""),
    ("Mizanur Rahman", "01844-556677", "Maheshpur, Jhenaidah", "ইলেকট্রিশিয়ান"),
]

PRODUCTS = [
    ("Copper Wire 1.5mm (90 yd)", "Wire & Cable", 2200, 40),
    ("Copper Wire 2.5mm (90 yd)", "Wire & Cable", 3400, 35),
    ("Flexible Cable 3-Core (coil)", "Wire & Cable", 4800, 20),
    ("Switch 1-Way", "Switch & Socket", 85, 200),
    ("Socket 3-Pin", "Switch & Socket", 150, 150),
    ("Multi-Plug Board 4-Socket", "Switch & Socket", 420, 60),
    ("LED Bulb 12W", "Light & Bulb", 180, 120),
    ("LED Tube Light 20W", "Light & Bulb", 350, 80),
    ("LED Panel Light 18W", "Light & Bulb", 650, 4),
    ("Ceiling Fan 56 inch", "Fan", 3600, 8),
    ("Table Fan 16 inch", "Fan", 2800, 10),
    ("Exhaust Fan 10 inch", "Fan", 1300, 12),
    ("MCB Circuit Breaker 20A", "Others", 480, 45),
    ("Electrical Tape", "Others", 40, 300),
]

ORDERS = [
    (0, 29, "Delivered", [(0, 2), (3, 10), (4, 6)], 1.0),
    (1, 27, "Delivered", [(9, 1), (6, 4)], 1.0),
    (2, 24, "Delivered", [(1, 1), (12, 4)], 0.5),
    (3, 22, "Delivered", [(7, 6), (6, 8)], 1.0),
    (4, 20, "Delivered", [(10, 2), (5, 3)], 0.6),
    (5, 18, "Cancelled", [(2, 1)], 0.0),
    (0, 15, "Delivered", [(11, 2), (13, 10)], 1.0),
    (6, 12, "Delivered", [(9, 1), (12, 2), (3, 15)], 0.4),
    (1, 10, "Delivered", [(0, 1), (1, 1), (2, 1)], 0.7),
    (2, 8, "Processing", [(7, 10), (6, 12)], 0.5),
    (3, 5, "Delivered", [(5, 4), (4, 8)], 1.0),
    (4, 3, "Processing", [(9, 1), (10, 1)], 0.3),
    (5, 1, "Pending", [(12, 6), (13, 20)], 0.0),
    (0, 0, "Pending", [(6, 10), (7, 4)], 0.5),
]

with app.app_context():
    if Customer.query.count() > 0 or Product.query.count() > 0:
        print("আগে থেকেই কাস্টমার/প্রোডাক্ট আছে, তাই ডেমো যোগ করা হয়নি।")
        raise SystemExit

    customers = []
    for name, phone, address, note in CUSTOMERS:
        c = Customer(name=name, phone=phone, address=address, note=note,
                     created_at=datetime.now() - timedelta(days=30))
        db.session.add(c)
        customers.append(c)
    customers[-1].created_at = datetime.now()
    customers[-2].created_at = datetime.now() - timedelta(days=1)
    customers[-3].created_at = datetime.now() - timedelta(days=2)

    products = []
    for name, cat_name, price, stock in PRODUCTS:
        cat = Category.query.filter_by(name=cat_name).first()
        p = Product(name=name, category_id=cat.id if cat else None, price=price, stock=stock)
        db.session.add(p)
        products.append(p)
    db.session.flush()

    for cust_no, days_ago, status, lines, fraction in ORDERS:
        when = datetime.now() - timedelta(days=days_ago, hours=1)
        order = Order(customer_id=customers[cust_no].id, status=status, order_date=when)
        total = 0
        for prod_no, qty in lines:
            product = products[prod_no]
            order.items.append(OrderItem(product_id=product.id, qty=qty, price=product.price))
            total += qty * product.price
            if status != "Cancelled":
                product.stock -= qty
        paid = round(total * fraction)
        if paid > 0:
            order.payments.append(Payment(amount=paid, method="Cash", note="ডেমো পেমেন্ট", paid_on=when))
        db.session.add(order)

    db.session.commit()
    print("✅ ডেমো তথ্য যোগ হয়েছে: ৭ জন কাস্টমার, ১৪টা প্রোডাক্ট, ১৪টা অর্ডার।")
