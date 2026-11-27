import os
import sqlite3
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from dotenv import load_dotenv
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
DB_PATH = os.getenv("DB_PATH", "vietanh_bot.sqlite3")
BANK_NAME = os.getenv("BANK_NAME", "NGAN_HANG")
BANK_ACCOUNT = os.getenv("BANK_ACCOUNT", "SO_TAI_KHOAN")
BANK_OWNER = os.getenv("BANK_OWNER", "TEN_CHU_TAI_KHOAN")
SUPPORT_TEXT = os.getenv("SUPPORT_TEXT", "Liên hệ quản trị viên để được hỗ trợ.")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

MENU = ReplyKeyboardMarkup(
    [
        [KeyboardButton("💳 Nạp tiền"), KeyboardButton("🔑 Mua key")],
        [KeyboardButton("♻️ Gia hạn key"), KeyboardButton("🗑 Xóa key")],
        [KeyboardButton("🎁 Key Free"), KeyboardButton("📋 Danh sách key")],
        [KeyboardButton("💰 Số dư ví"), KeyboardButton("🤖 AI Hỗ trợ")],
    ],
    resize_keyboard=True
)

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT,
            balance INTEGER NOT NULL DEFAULT 0, total_deposit INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            price INTEGER NOT NULL, description TEXT DEFAULT '', active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS inventory(
            id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL,
            secret TEXT NOT NULL UNIQUE, status TEXT NOT NULL DEFAULT 'available',
            owner_id INTEGER, sold_at TEXT,
            FOREIGN KEY(product_id) REFERENCES products(id)
        );
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL, inventory_id INTEGER NOT NULL,
            price INTEGER NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS payments(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL, transfer_note TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL,
            approved_by INTEGER
        );
        CREATE TABLE IF NOT EXISTS user_keys(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            inventory_id INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY(inventory_id) REFERENCES inventory(id)
        );
        """)
        count = c.execute("SELECT COUNT(*) n FROM products").fetchone()["n"]
        if count == 0:
            c.execute("INSERT INTO products(name,price,description) VALUES(?,?,?)",
                      ("Key mẫu", 399, "Sản phẩm mẫu — hãy thay bằng key hợp pháp của bạn."))

def money(n):
    return f"{int(n):,}".replace(",", ".") + "đ"

def is_admin(user_id):
    return user_id in ADMIN_IDS

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    with db() as c:
        c.execute("""INSERT INTO users(user_id,username,full_name,created_at)
                     VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                     username=excluded.username, full_name=excluded.full_name""",
                  (u.id, u.username or "", u.full_name or "", datetime.now().isoformat()))
    await update.message.reply_text(
        f"⚡ Chào mừng {u.first_name} đến với VIETANH KEY BOT!\n"
        "Hệ thống bán key tự động. Chọn chức năng ở menu bên dưới.",
        reply_markup=MENU
    )

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    with db() as c:
        row = c.execute("SELECT balance,total_deposit FROM users WHERE user_id=?", (uid,)).fetchone()
        keys = c.execute("SELECT COUNT(*) n FROM user_keys WHERE user_id=? AND active=1", (uid,)).fetchone()["n"]
    if not row:
        await start(update, context); return
    await update.message.reply_text(
        f"💰 THÔNG TIN SỐ DƯ VÍ\n"
        f"━━━━━━━━━━━━━━\n"
        f"👤 Khách hàng: {update.effective_user.full_name}\n"
        f"🆔 ID tài khoản: {uid}\n"
        f"💵 Số dư khả dụng: {money(row['balance'])}\n"
        f"📈 Tổng đã nạp: {money(row['total_deposit'])}\n"
        f"🔑 Key đang hoạt động: {keys}",
        reply_markup=MENU
    )

async def products(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as c:
        rows = c.execute("""
        SELECT p.*, (SELECT COUNT(*) FROM inventory i WHERE i.product_id=p.id AND i.status='available') stock
        FROM products p WHERE p.active=1 ORDER BY p.id
        """).fetchall()
    if not rows:
        await update.message.reply_text("Hiện chưa có sản phẩm.", reply_markup=MENU); return
    buttons = [[InlineKeyboardButton(
        f"{r['name']} — {money(r['price'])} (Kho: {r['stock']})",
        callback_data=f"buy:{r['id']}"
    )] for r in rows]
    await update.message.reply_text(
        "🔑 CHỌN LOẠI KEY MUỐN MUA TỰ ĐỘNG\n━━━━━━━━━━━━━━\n"
        + "\n".join(f"🌐 {r['name']}\n• Giá: {money(r['price'])} / Key | Kho: {r['stock']}" for r in rows)
        + "\n\n👇 Chọn sản phẩm bên dưới:",
        reply_markup=InlineKeyboardMarkup(buttons)
    )

async def buy_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    try: pid = int(q.data.split(":")[1])
    except Exception: return
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        p = c.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
        u = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
        inv = c.execute("SELECT * FROM inventory WHERE product_id=? AND status='available' ORDER BY id LIMIT 1", (pid,)).fetchone()
        if not p or not u:
            c.rollback(); await q.message.reply_text("Không tìm thấy tài khoản hoặc sản phẩm."); return
        if not inv:
            c.rollback(); await q.message.reply_text("Kho key hiện đã hết."); return
        if u["balance"] < p["price"]:
            c.rollback(); await q.message.reply_text(f"Số dư không đủ. Giá key: {money(p['price'])}. Hãy nạp tiền trước."); return
        now = datetime.now().isoformat()
        c.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (p["price"], uid))
        c.execute("UPDATE inventory SET status='sold',owner_id=?,sold_at=? WHERE id=? AND status='available'", (uid, now, inv["id"]))
        c.execute("INSERT INTO orders(user_id,product_id,inventory_id,price,created_at) VALUES(?,?,?,?,?)",
                  (uid, pid, inv["id"], p["price"], now))
        c.execute("INSERT INTO user_keys(user_id,inventory_id,created_at) VALUES(?,?,?)", (uid, inv["id"], now))
        c.commit()
    await q.message.reply_text(
        f"✅ MUA KEY THÀNH CÔNG\n━━━━━━━━━━━━━━\n"
        f"📦 Sản phẩm: {p['name']}\n🔑 Key của bạn:\n`{inv['secret']}`\n"
        f"💵 Đã trừ: {money(p['price'])}\n\nHãy giữ key an toàn.",
        parse_mode="Markdown", reply_markup=MENU
    )

async def deposit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not context.args:
        await update.message.reply_text("Cú pháp: /nap <số_tiền>\nVí dụ: /nap 50000", reply_markup=MENU); return
    try: amount = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Số tiền không hợp lệ."); return
    if amount < 1000 or amount > 50000000:
        await update.message.reply_text("Số tiền phải từ 1.000đ đến 50.000.000đ."); return
    note = f"VA{uid}{int(datetime.now().timestamp())}"[-24:]
    with db() as c:
        c.execute("INSERT INTO payments(user_id,amount,transfer_note,created_at) VALUES(?,?,?,?)",
                  (uid, amount, note, datetime.now().isoformat()))
        pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
    await update.message.reply_text(
        f"💳 ĐƠN NẠP TIỀN #{pid}\n━━━━━━━━━━━━━━\n"
        f"🏦 Ngân hàng: {BANK_NAME}\n"
        f"👤 Chủ tài khoản: {BANK_OWNER}\n"
        f"🔢 Số tài khoản: {BANK_ACCOUNT}\n"
        f"💵 Số tiền: {money(amount)}\n"
        f"📝 Nội dung chuyển khoản: `{note}`\n\n"
        "Đơn đang chờ xác nhận. Ví chỉ được cộng sau khi giao dịch được xác minh. "
        "Không gửi mật khẩu, OTP hoặc thông tin đăng nhập ngân hàng cho bot.",
        parse_mode="Markdown", reply_markup=MENU
    )
    for admin in ADMIN_IDS:
        try:
            await context.bot.send_message(admin, f"Đơn nạp #{pid}: user {uid}, {money(amount)}, nội dung {note}\nDuyệt: /approve {pid}")
        except Exception: pass

async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Bạn không có quyền."); return
    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text("Cú pháp: /approve <payment_id>"); return
    pid = int(context.args[0])
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        p = c.execute("SELECT * FROM payments WHERE id=? AND status='pending'", (pid,)).fetchone()
        if not p:
            c.rollback(); await update.message.reply_text("Không có đơn chờ duyệt."); return
        c.execute("UPDATE payments SET status='approved',approved_by=? WHERE id=?", (update.effective_user.id, pid))
        c.execute("UPDATE users SET balance=balance+?,total_deposit=total_deposit+? WHERE user_id=?",
                  (p["amount"], p["amount"], p["user_id"]))
        c.commit()
    await update.message.reply_text(f"Đã duyệt đơn #{pid}, cộng {money(p['amount'])}.")
    try: await context.bot.send_message(p["user_id"], f"✅ Đã xác nhận nạp {money(p['amount'])}. Hãy dùng /start để tiếp tục mua key.")
    except Exception: pass

async def mykeys(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as c:
        rows = c.execute("""
        SELECT uk.id, i.secret, p.name, uk.active, uk.created_at
        FROM user_keys uk JOIN inventory i ON i.id=uk.inventory_id
        JOIN products p ON p.id=i.product_id
        WHERE uk.user_id=? ORDER BY uk.id DESC
        """, (update.effective_user.id,)).fetchall()
    if not rows:
        await update.message.reply_text("Bạn chưa có key nào.", reply_markup=MENU); return
    msg = "📋 DANH SÁCH KEY CỦA BẠN\n━━━━━━━━━━━━━━\n"
    for r in rows:
        msg += f"\n#{r['id']} — {r['name']}\n🔑 `{r['secret']}`\nTrạng thái: {'Đang hoạt động' if r['active'] else 'Đã xóa'}\n"
    await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=MENU)

async def delete_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Cú pháp: /xoakey <mã_key_trong_danh_sách>"); return
    kid = int(context.args[0])
    with db() as c:
        cur = c.execute("UPDATE user_keys SET active=0 WHERE id=? AND user_id=? AND active=1",
                        (kid, update.effective_user.id))
    if cur.rowcount:
        await update.message.reply_text("Đã ẩn key khỏi danh sách của bạn. Việc này không thu hồi key ở hệ thống nhà cung cấp.")
    else:
        await update.message.reply_text("Không tìm thấy key đang hoạt động.")

async def free_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🎁 Hiện chưa có chương trình key miễn phí. Theo dõi thông báo từ quản trị viên nhé.", reply_markup=MENU)

async def extend_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "♻️ Gia hạn key\nChức năng gia hạn cần API chính thức của nhà cung cấp key. "
        "Hiện bot ghi nhận yêu cầu qua hỗ trợ; chưa tự gia hạn hoặc trừ tiền.",
        reply_markup=MENU
    )

async def support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤖 AI HỖ TRỢ\n" + SUPPORT_TEXT, reply_markup=MENU)

async def admin_add_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    if len(context.args) < 2:
        await update.message.reply_text('Cú pháp: /addproduct <giá> <tên sản phẩm>\nVí dụ: /addproduct 399 Voh oainam.net'); return
    try: price = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Giá phải là số nguyên VND."); return
    name = " ".join(context.args[1:])
    with db() as c: c.execute("INSERT INTO products(name,price) VALUES(?,?)", (name, price))
    await update.message.reply_text(f"Đã thêm sản phẩm {name} — {money(price)}.")

async def admin_add_keys(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Cú pháp: /addkeys <product_id> <key1> <key2> ..."); return
    pid = int(context.args[0]); secrets = context.args[1:]
    added = 0
    with db() as c:
        if not c.execute("SELECT 1 FROM products WHERE id=?", (pid,)).fetchone():
            await update.message.reply_text("Không tìm thấy product_id."); return
        for secret in secrets:
            try:
                c.execute("INSERT INTO inventory(product_id,secret) VALUES(?,?)", (pid, secret)); added += 1
            except sqlite3.IntegrityError: pass
    await update.message.reply_text(f"Đã nhập {added}/{len(secrets)} key vào kho.")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    with db() as c:
        users = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        sold = c.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"]
        revenue = c.execute("SELECT COALESCE(SUM(price),0) n FROM orders").fetchone()["n"]
        pending = c.execute("SELECT COUNT(*) n FROM payments WHERE status='pending'").fetchone()["n"]
    await update.message.reply_text(f"📊 THỐNG KÊ\nNgười dùng: {users}\nKey đã bán: {sold}\nDoanh thu bán key: {money(revenue)}\nĐơn nạp chờ duyệt: {pending}")

async def menu_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    t = (update.message.text or "").strip()
    if t == "💰 Số dư ví": await balance(update, context)
    elif t == "🔑 Mua key": await products(update, context)
    elif t == "💳 Nạp tiền":
        await update.message.reply_text("Nhập lệnh /nap <số tiền> để tạo đơn nạp. Ví dụ: /nap 50000", reply_markup=MENU)
    elif t == "📋 Danh sách key": await mykeys(update, context)
    elif t == "🗑 Xóa key":
        await update.message.reply_text("Nhập /xoakey <ID> theo danh sách key để ẩn key khỏi danh sách.")
    elif t == "♻️ Gia hạn key": await extend_key(update, context)
    elif t == "🎁 Key Free": await free_key(update, context)
    elif t == "🤖 AI Hỗ trợ": await support(update, context)

def main():
    if not TOKEN:
        raise SystemExit("Thiếu BOT_TOKEN. Hãy tạo file .env theo mẫu .env.example.")
    init_db()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("nap", deposit))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CommandHandler("mykeys", mykeys))
    app.add_handler(CommandHandler("xoakey", delete_key))
    app.add_handler(CommandHandler("addproduct", admin_add_product))
    app.add_handler(CommandHandler("addkeys", admin_add_keys))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CallbackQueryHandler(buy_callback, pattern=r"^buy:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, menu_router))
    log.info("VIETANH KEY BOT is starting...")
    app.run_polling()

if __name__ == "__main__":
    main()
