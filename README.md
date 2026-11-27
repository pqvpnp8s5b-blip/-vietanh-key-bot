# VIETANH KEY BOT

Bot Telegram bán và phân phối **key/mã kích hoạt hợp pháp**. Giao diện menu được bố trí theo ảnh tham khảo.

## 1. Chuẩn bị
- Python 3.10 trở lên
- Một bot Telegram được tạo bằng tài khoản chính thức `@BotFather`
- ID Telegram của bạn để cấu hình quyền admin

## 2. Cài đặt
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

Sao chép `.env.example` thành `.env`, rồi điền:
- `BOT_TOKEN`: token do BotFather cấp. Không gửi token cho người khác.
- `ADMIN_IDS`: ID Telegram của tài khoản admin, có thể nhiều ID cách nhau bằng dấu phẩy.
- Thông tin ngân hàng của chính bạn nếu muốn hiển thị hướng dẫn chuyển khoản.

## 3. Chạy bot
```bash
python bot.py
```
Mở bot Telegram và gửi `/start`.

## 4. Lệnh admin
Các lệnh chỉ hoạt động với ID nằm trong `ADMIN_IDS`:
- `/addproduct 399 Ten san pham` — tạo sản phẩm.
- `/addkeys 1 KEY-A KEY-B KEY-C` — nhập key vào kho của sản phẩm ID 1.
- `/approve 1` — duyệt đơn nạp tiền số 1 sau khi tự kiểm tra giao dịch.
- `/stats` — xem thống kê.

## 5. Lệnh người dùng
- `/nap 50000` — tạo đơn nạp 50.000đ.
- `/mykeys` — xem key đã mua.
- `/xoakey 1` — ẩn key ID 1 khỏi danh sách cá nhân.

## Quan trọng về thanh toán và gia hạn
Bản khởi đầu này **không tự xác minh chuyển khoản**. Đơn nạp ở trạng thái chờ cho đến khi admin kiểm tra giao dịch và dùng `/approve`. Không nên cộng tiền chỉ dựa trên ảnh chụp bill vì ảnh có thể bị chỉnh sửa hoặc dùng lại.

Muốn tự động cộng tiền thật, cần tích hợp API/webhook từ ngân hàng hoặc nhà cung cấp cổng thanh toán có hỗ trợ đối soát. Cần xác minh chữ ký webhook, mã giao dịch duy nhất, số tiền và nội dung chuyển khoản trước khi cộng ví. Không thu thập mật khẩu, OTP hay thông tin đăng nhập ngân hàng.

Chức năng gia hạn và thu hồi key thực sự cần API chính thức của nhà cung cấp key. Nút trong bản này chỉ thông báo giới hạn đó; không giả vờ gia hạn/xóa ở hệ thống bên ngoài.

## Bảo mật
- Không đăng token bot công khai.
- Không đưa key thật vào ảnh chụp màn hình hoặc nhóm chat.
- Sao lưu file SQLite định kỳ.
- Chỉ nhập key mà bạn có quyền phân phối.
