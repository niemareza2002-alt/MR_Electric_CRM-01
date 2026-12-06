# MR Electric CRM

Customer Relationship Management System for electrical shops.
Student: Mahiya Reza | Batch: Software Engineering 26/11

**Stack:** Python, Flask, PostgreSQL, HTML, CSS, Bootstrap

## Features
Admin login, Dashboard, Customers, Products, Orders, Sales, Payments & Due, Purchase History, Reports & Analytics, Admin Settings.

## How to run
1. Create a PostgreSQL database named `mr_electric_crm`
2. Put your PostgreSQL password in `config.py` (`DB_PASSWORD`)
3. Install packages: `python -m pip install flask flask-sqlalchemy flask-login "sqlalchemy<2.1" pg8000`
4. Run `python app.py` and open http://127.0.0.1:5000
5. Login: `admin` / `admin123`
6. (Optional) Run `python seed_demo.py` once to add demo data
