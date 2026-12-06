from urllib.parse import quote_plus

# ===== PostgreSQL এর তথ্য =====
# পাসওয়ার্ড বা ইউজার নেম ভুল হলে শুধু নিচের লাইনগুলো বদলাবেন
DB_USER = "postgres"
DB_PASSWORD = "your_password_here"
DB_HOST = "localhost"
DB_PORT = "5432"
DB_NAME = "mr_electric_crm"

SECRET_KEY = "mr-electric-crm-secret-key-2026"

SQLALCHEMY_DATABASE_URI = (
    f"postgresql+psycopg2://{DB_USER}:{quote_plus(DB_PASSWORD)}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)
SQLALCHEMY_TRACK_MODIFICATIONS = False
