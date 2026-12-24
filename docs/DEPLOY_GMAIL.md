# Triển khai Encore: thứ tự bắt buộc

## 0. Trước khi làm
- Sao lưu database TiDB (TiDB Cloud > Backup hoặc Export).
- Deploy khi không có người đang mua vé.

## 1. SECRET_KEY (làm TRƯỚC khi deploy code mới)
Backend mới **không khởi động** nếu thiếu `SECRET_KEY` (tối thiểu 32 ký tự).

    python -c "import secrets; print(secrets.token_hex(32))"

Render > service > Environment > thêm `SECRET_KEY`. Cũng thêm vào `backend/.env` khi chạy local.
Đổi key sẽ làm mọi người phải đăng nhập lại.

## 2. Migration TiDB (chạy TRƯỚC khi deploy code mới)
`backend/.env` trỏ tới TiDB, sau đó:

    pip install -r backend/requirements.txt
    python database/migrate.py          # chỉ xem, không thay đổi gì
    python database/migrate.py --apply

- Concert đang `Upcoming` chuyển thành `Draft` (ẩn khỏi khách). Muốn mở bán luôn: thêm `--upcoming-to OnSale`.
- Concert cũ giữ Service Fee 25.000đ. CON01 = Stadium, CON02 = Arena, còn lại = Theater: kiểm tra lại trong Admin.
- Bảng hàng chờ cũ chỉ bị xóa khi thêm `--drop-queue` (không thể hoàn tác).
- Không chạy lại `seed.sql` hay `import_cloud.py` trên database đang dùng.

## 3. Gmail OAuth (cấp lại refresh token)
1. https://console.cloud.google.com > chọn đúng project.
2. APIs & Services > Library > **Gmail API** > Enable.
3. Google Auth Platform (OAuth consent screen): điền Branding; Audience = External.
   **Publishing status phải là "In production"** (Publish app). Ở "Testing", refresh token hết hạn sau 7 ngày,
   nên hãy Publish trước rồi mới tạo token.
4. Data access: thêm scope `https://www.googleapis.com/auth/gmail.send` (chỉ cần scope này).
5. Clients: dùng OAuth client loại **Desktop app** (tạo mới nếu chưa có). Lấy Client ID và Client Secret.
6. Trên máy của bạn: `python backend/get_gmail_token.py`, đăng nhập đúng Gmail gửi thư.
   Nếu Google cảnh báo app chưa xác minh: Advanced > Go to app (chỉ làm với app của chính bạn).
7. Render > Environment, cập nhật cả bốn biến: `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`,
   `GMAIL_REFRESH_TOKEN`, `GMAIL_SENDER_EMAIL` (đúng địa chỉ vừa đăng nhập). Không cần mua domain.

Token cũng bị thu hồi nếu đổi mật khẩu Gmail. Lỗi `invalid_grant` trong log nghĩa là cần làm lại bước 6.

## 4. Deploy Render
Đẩy code lên GitHub (nhớ cả các file đã xóa). Giữ nguyên Root Directory / Start Command đang dùng.
Build: `pip install -r requirements.txt` (theo đường dẫn hiện tại). Sau đó Manual Deploy.
Xóa các biến `SMTP_*`, `RESEND_*`, `MAILJET_*` nếu còn.

## 5. Kiểm tra trên bản deploy
1. Đăng ký bằng một email thật > nhận OTP (xem cả Spam) > đăng nhập. Thử Quên mật khẩu.
2. Admin: tạo concert Arena/Stadium, đặt Service Fee, sửa ngày.
3. Customer: xem artist, ngày, seatmap, giữ ghế (đồng hồ 10 phút), thanh toán.
4. Ticket Checker: chọn concert, nhập mã vé ở My Tickets, check-in, nhập lại (báo đã dùng).
5. Đổi mật khẩu các tài khoản demo (mật khẩu demo từng hiển thị công khai trên trang Help).
