import os
from functools import wraps
from datetime import datetime, timedelta
import telebot
from telebot import types
import psycopg2
from psycopg2 import Error


# Environment variables are configured in Vercel.
BOT_TOKEN = os.environ.get("BOT_TOKEN")
DB_URI = os.environ.get("DB_URI")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN is not set in Vercel Environment Variables")
if not DB_URI:
    raise ValueError("DB_URI is not set in Vercel Environment Variables")
if not ADMIN_USERNAME or not ADMIN_PASSWORD:
    raise ValueError("ADMIN_USERNAME and ADMIN_PASSWORD must be set")

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

user_sessions = {}


def check_login(chat_id):
    return user_sessions.get(chat_id, False)


def login_required(func):
    @wraps(func)
    def wrapper(message, *args, **kwargs):
        if not check_login(message.chat.id):
            bot.send_message(message.chat.id, "لطفاً ابتدا وارد سیستم شوید.", reply_markup=login_menu())
            return
        return func(message, *args, **kwargs)
    return wrapper


def get_db_connection():
    try:
        # Neon PostgreSQL requires SSL.
        return psycopg2.connect(DB_URI, sslmode="require")
    except Error as e:
        print(f"خطا در اتصال به پایگاه داده Neon: {e}")
        return None


def login_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton("ورود به سیستم"))
    return markup


def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    buttons = [
        "نمایش غذاها",
        "نمایش کارکنان",
        "ثبت مشتری",
        "ثبت سفارش",
        "نمایش سفارش‌ها",
        "تغییر وضعیت سفارش",
        "خروج از سیستم"
    ]
    markup.add(*(types.KeyboardButton(text) for text in buttons))
    return markup


@bot.message_handler(commands=["start", "login"])
def start_command(message):
    if check_login(message.chat.id):
        send_welcome(message)
        return

    bot.send_message(
        message.chat.id,
        "به سیستم مدیریت رستوران RestoraBot خوش آمدید!\nبرای ادامه وارد سیستم شوید:",
        reply_markup=login_menu()
    )


@bot.message_handler(func=lambda message: message.text == "ورود به سیستم")
def ask_for_username(message):
    msg = bot.send_message(
        message.chat.id,
        "نام کاربری مدیر را وارد کنید:",
        reply_markup=types.ReplyKeyboardRemove()
    )
    bot.register_next_step_handler(msg, process_username)


def process_username(message):
    username = (message.text or "").strip()
    msg = bot.send_message(message.chat.id, "رمز عبور را وارد کنید:")
    bot.register_next_step_handler(msg, process_password, username)


def process_password(message, username):
    password = (message.text or "").strip()
    chat_id = message.chat.id

    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        user_sessions[chat_id] = True
        bot.send_message(chat_id, "ورود موفقیت‌آمیز بود!")
        send_welcome(message)
    else:
        bot.send_message(chat_id, "نام کاربری یا رمز عبور اشتباه است.", reply_markup=login_menu())


@bot.message_handler(commands=["menu", "help"])
@login_required
def send_welcome(message):
    bot.send_message(
        message.chat.id,
        "پنل مدیریت رستوران\nیکی از گزینه‌های زیر را انتخاب کنید:",
        reply_markup=main_menu()
    )


@bot.message_handler(func=lambda message: message.text == "خروج از سیستم")
@login_required
def logout_command(message):
    user_sessions.pop(message.chat.id, None)
    bot.send_message(
        message.chat.id,
        "با موفقیت از سیستم خارج شدید.",
        reply_markup=login_menu()
    )

@bot.message_handler(func=lambda message: message.text == "نمایش غذاها")
@login_required
def show_foods(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT food_id, food_name, price, category, is_available
            FROM foods
            ORDER BY category, food_name;
        """)
        foods = cur.fetchall()

        if not foods:
            bot.send_message(message.chat.id, "هیچ غذایی ثبت نشده است.")
            return

        response = "🍽️ منوی رستوران:\n\n"
        for food in foods:
            status = "موجود" if food[4] else "ناموجود"
            response += (
                f"کد غذا: {food[0]}\n"
                f"نام غذا: {food[1]}\n"
                f"قیمت: {food[2]}\n"
                f"دسته‌بندی: {food[3]}\n"
                f"وضعیت: {status}\n"
                + "-" * 25 + "\n"
            )
        bot.send_message(message.chat.id, response)
    except Error as e:
        bot.send_message(message.chat.id, f"خطا در دریافت غذاها: {e}")
    finally:
        if cur:
            cur.close()
        conn.close()


@bot.message_handler(func=lambda message: message.text == "نمایش کارکنان")
@login_required
def show_employees(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT employee_id, first_name, last_name, phone, position
            FROM employees
            ORDER BY employee_id;
        """)
        employees = cur.fetchall()

        if not employees:
            bot.send_message(message.chat.id, "هیچ کارمندی ثبت نشده است.")
            return

        response = "👥 فهرست کارکنان:\n\n"
        for employee in employees:
            response += (
                f"کد کارمند: {employee[0]}\n"
                f"نام: {employee[1]} {employee[2]}\n"
                f"تلفن: {employee[3]}\n"
                f"سمت: {employee[4]}\n"
                + "-" * 25 + "\n"
            )
        bot.send_message(message.chat.id, response)
    except Error as e:
        bot.send_message(message.chat.id, f"خطا در دریافت کارکنان: {e}")
    finally:
        if cur:
            cur.close()
        conn.close()


@bot.message_handler(func=lambda message: message.text == "ثبت مشتری")
@login_required
def add_customer_command(message):
    msg = bot.send_message(message.chat.id, "نام مشتری را وارد کنید:")
    bot.register_next_step_handler(msg, process_customer_first_name)


def process_customer_first_name(message):
    first_name = (message.text or "").strip()
    if not first_name:
        bot.send_message(message.chat.id, "نام نمی‌تواند خالی باشد.")
        return

    msg = bot.send_message(message.chat.id, "نام خانوادگی مشتری را وارد کنید:")
    bot.register_next_step_handler(msg, process_customer_last_name, first_name)


def process_customer_last_name(message, first_name):
    last_name = (message.text or "").strip()
    if not last_name:
        bot.send_message(message.chat.id, "نام خانوادگی نمی‌تواند خالی باشد.")
        return

    msg = bot.send_message(message.chat.id, "شماره تلفن مشتری را وارد کنید:")
    bot.register_next_step_handler(msg, save_customer, first_name, last_name)


def save_customer(message, first_name, last_name):
    phone = (message.text or "").strip()
    if not phone:
        bot.send_message(message.chat.id, "شماره تلفن نمی‌تواند خالی باشد.")
        return

    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO customers (first_name, last_name, phone)
            VALUES (%s, %s, %s)
            RETURNING customer_id;
        """, (first_name, last_name, phone))
        customer_id = cur.fetchone()[0]
        conn.commit()
        bot.send_message(message.chat.id, f"مشتری با موفقیت ثبت شد.\nکد مشتری: {customer_id}")
    except Error as e:
        conn.rollback()
        bot.send_message(message.chat.id, f"خطا در ثبت مشتری: {e}")
    finally:
        if cur:
            cur.close()
        conn.close()


@bot.message_handler(func=lambda message: message.text == "ثبت سفارش")
@login_required
def add_order_command(message):
    msg = bot.send_message(message.chat.id, "کد مشتری را وارد کنید:")
    bot.register_next_step_handler(msg, process_order_customer)


def process_order_customer(message):
    value = (message.text or "").strip()
    if not value.isdigit():
        bot.send_message(message.chat.id, "کد مشتری باید عدد باشد.")
        return

    customer_id = int(value)
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("SELECT customer_id FROM customers WHERE customer_id = %s", (customer_id,))
        if cur.fetchone() is None:
            bot.send_message(message.chat.id, "مشتری با این کد پیدا نشد.")
            return
    except Error as e:
        bot.send_message(message.chat.id, f"خطا: {e}")
        return
    finally:
        if cur:
            cur.close()
        conn.close()

    msg = bot.send_message(message.chat.id, "کد کارمند مسئول سفارش را وارد کنید:")
    bot.register_next_step_handler(msg, process_order_employee, customer_id)


def process_order_employee(message, customer_id):
    value = (message.text or "").strip()
    if not value.isdigit():
        bot.send_message(message.chat.id, "کد کارمند باید عدد باشد.")
        return

    employee_id = int(value)
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("SELECT employee_id FROM employees WHERE employee_id = %s", (employee_id,))
        if cur.fetchone() is None:
            bot.send_message(message.chat.id, "کارمند با این کد پیدا نشد.")
            return
    except Error as e:
        bot.send_message(message.chat.id, f"خطا: {e}")
        return
    finally:
        if cur:
            cur.close()
        conn.close()

    msg = bot.send_message(message.chat.id, "کد غذا را وارد کنید. برای دیدن کدها، نمایش غذاها را بزنید:")
    bot.register_next_step_handler(msg, process_order_food, customer_id, employee_id)


def process_order_food(message, customer_id, employee_id):
    value = (message.text or "").strip()
    if not value.isdigit():
        bot.send_message(message.chat.id, "کد غذا باید عدد باشد.")
        return

    food_id = int(value)
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT food_name, price
            FROM foods
            WHERE food_id = %s AND is_available = TRUE;
        """, (food_id,))
        food = cur.fetchone()
        if food is None:
            bot.send_message(message.chat.id, "غذا پیدا نشد یا در حال حاضر موجود نیست.")
            return
    except Error as e:
        bot.send_message(message.chat.id, f"خطا: {e}")
        return
    finally:
        if cur:
            cur.close()
        conn.close()

    msg = bot.send_message(message.chat.id, f"غذای انتخاب‌شده: {food[0]}\nتعداد را وارد کنید:")
    bot.register_next_step_handler(msg, save_order, customer_id, employee_id, food_id, food[1], food[0])


def save_order(message, customer_id, employee_id, food_id, price, food_name):
    value = (message.text or "").strip()
    if not value.isdigit() or int(value) < 1:
        bot.send_message(message.chat.id, "تعداد باید عددی بزرگ‌تر از صفر باشد.")
        return

    quantity = int(value)
    subtotal = price * quantity
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO orders (customer_id, employee_id, status, total_amount)
            VALUES (%s, %s, 'Preparing', %s)
            RETURNING order_id;
        """, (customer_id, employee_id, subtotal))
        order_id = cur.fetchone()[0]

        cur.execute("""
            INSERT INTO order_details (order_id, food_id, quantity, subtotal)
            VALUES (%s, %s, %s, %s);
        """, (order_id, food_id, quantity, subtotal))

        conn.commit()
        bot.send_message(
            message.chat.id,
            f"سفارش با موفقیت ثبت شد!\n"
            f"شماره سفارش: {order_id}\n"
            f"غذا: {food_name}\n"
            f"تعداد: {quantity}\n"
            f"مبلغ کل: {subtotal}\n"
            f"وضعیت: Preparing"
        )
    except Error as e:
        conn.rollback()
        bot.send_message(message.chat.id, f"خطا در ثبت سفارش: {e}")
    finally:
        if cur:
            cur.close()
        conn.close()


@bot.message_handler(func=lambda message: message.text == "نمایش سفارش‌ها")
@login_required
def show_orders(message):
    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT
                o.order_id,
                c.first_name || ' ' || c.last_name AS customer_name,
                e.first_name || ' ' || e.last_name AS employee_name,
                f.food_name,
                od.quantity,
                od.subtotal,
                o.status,
                o.order_date,
                o.total_amount
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            JOIN employees e ON o.employee_id = e.employee_id
            JOIN order_details od ON o.order_id = od.order_id
            JOIN foods f ON od.food_id = f.food_id
            ORDER BY o.order_date DESC
            LIMIT 20;
        """)
        orders = cur.fetchall()

        if not orders:
            bot.send_message(message.chat.id, "هنوز سفارشی ثبت نشده است.")
            return

        response = "📋 آخرین سفارش‌های رستوران:\n\n"
        for order in orders:
            order_date = order[7].strftime("%Y-%m-%d %H:%M") if order[7] else "-"
            response += (
                f"شماره سفارش: {order[0]}\n"
                f"مشتری: {order[1]}\n"
                f"کارمند: {order[2]}\n"
                f"غذا: {order[3]}\n"
                f"تعداد: {order[4]}\n"
                f"مبلغ: {order[5]}\n"
                f"وضعیت: {order[6]}\n"
                f"تاریخ: {order_date}\n"
                + "-" * 25 + "\n"
            )
            if len(response) > 3500:
                bot.send_message(message.chat.id, response)
                response = ""
        if response:
            bot.send_message(message.chat.id, response)
    except Error as e:
        bot.send_message(message.chat.id, f"خطا در دریافت سفارش‌ها: {e}")
    finally:
        if cur:
            cur.close()
        conn.close()


@bot.message_handler(func=lambda message: message.text == "تغییر وضعیت سفارش")
@login_required
def update_order_command(message):
    msg = bot.send_message(message.chat.id, "شماره سفارش را وارد کنید:")
    bot.register_next_step_handler(msg, process_update_order_id)


def process_update_order_id(message):
    value = (message.text or "").strip()
    if not value.isdigit():
        bot.send_message(message.chat.id, "شماره سفارش باید عدد باشد.")
        return

    msg = bot.send_message(
        message.chat.id,
        "وضعیت جدید را وارد کنید:\nPreparing\nReady\nDelivered"
    )
    bot.register_next_step_handler(msg, save_order_status, int(value))


def save_order_status(message, order_id):
    status = (message.text or "").strip()
    if status not in ("Preparing", "Ready", "Delivered"):
        bot.send_message(message.chat.id, "وضعیت نامعتبر است. فقط Preparing، Ready یا Delivered مجاز است.")
        return

    conn = get_db_connection()
    if conn is None:
        bot.send_message(message.chat.id, "خطا در اتصال به پایگاه داده.")
        return

    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE orders
            SET status = %s
            WHERE order_id = %s
            RETURNING order_id;
        """, (status, order_id))
        if cur.fetchone() is None:
            bot.send_message(message.chat.id, "سفارشی با این شماره پیدا نشد.")
            return
        conn.commit()
        bot.send_message(message.chat.id, f"وضعیت سفارش {order_id} به {status} تغییر کرد.")
    except Error as e:
        conn.rollback()
        bot.send_message(message.chat.id, f"خطا در تغییر وضعیت سفارش: {e}")
    finally:
        if cur:
            cur.close()
        conn.close()


@app.route("/", methods=["GET"])
def home():
    return "RestoraBot is running", 200


@app.route("/webhook", methods=["POST"])
def telegram_webhook():
    if WEBHOOK_SECRET:
        received_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if received_secret != WEBHOOK_SECRET:
            return "Forbidden", 403

    update = types.Update.de_json(request.get_data().decode("utf-8"))
    bot.process_new_updates([update])
    return "OK", 200


if WEBHOOK_URL:
    if not WEBHOOK_URL.startswith("https://"):
        WEBHOOK_URL = "https://" + WEBHOOK_URL
    webhook_options = {"url": WEBHOOK_URL.rstrip("/") + "/webhook"}
    if WEBHOOK_SECRET:
        webhook_options["secret_token"] = WEBHOOK_SECRET
    bot.set_webhook(**webhook_options)
