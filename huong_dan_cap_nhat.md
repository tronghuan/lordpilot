# Cập nhật LordPilot / Updating LordPilot

## Tiếng Việt

LordPilot tự báo khi có bản mới (nút **⬆ Có bản mới** trên thanh trên cùng, hoặc **Cài đặt → Kiểm tra cập nhật**).
Bấm **Cập nhật ngay**: app tải gói, kiểm tra mã SHA-256, tắt, thay bản mới, tự kiểm tra rồi mở lại.
Lỗi ở bất kỳ bước nào thì app tự quay về bản cũ. Dữ liệu của bạn (thư mục `data`) không bị đụng tới.

Nếu tự cập nhật không được (ví dụ app nằm trong `C:\Program Files`, không ghi được), cập nhật bằng tay:

1. Tắt LordPilot.
2. Tải file `LordPilot-<phiên bản>.zip` ở trang [Releases](https://github.com/tronghuan/lordpilot/releases/latest).
3. Giải nén, chép `LordPilot.exe` và thư mục `_internal` **đè** lên thư mục LordPilot cũ.
   **Giữ nguyên thư mục `data`** (cài đặt, tài khoản, ảnh tự chụp).
4. Mở lại LordPilot.

Bản được đánh dấu **bắt buộc**: bản cũ không dùng tiếp được, cần cập nhật trước khi chạy bot.

## English

LordPilot tells you when a new version is out (the **⬆ New version** button at the top, or
**Settings → Check for updates**). Click **Update now**: the app downloads the package, checks its SHA-256,
closes, swaps in the new version, self-tests and reopens. Any failure rolls back to the old version.
Your data (the `data` folder) is never touched.

Manual update (e.g. the app sits in `C:\Program Files` and cannot write there):

1. Close LordPilot.
2. Download `LordPilot-<version>.zip` from [Releases](https://github.com/tronghuan/lordpilot/releases/latest).
3. Unzip and copy `LordPilot.exe` and the `_internal` folder **over** the old LordPilot folder.
   **Keep the `data` folder** (settings, accounts, your templates).
4. Start LordPilot again.

A **required** update means the old version can no longer be used until you update.
