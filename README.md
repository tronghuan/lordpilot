# LordPilot

App tất cả trong 1 (bản exe chạy trên mọi máy Windows 10/11), giao diện tiếng Việt / tiếng Anh.
Thư mục này **độc lập** với các tool cũ trong repo: không import code ngoài `lordpilot/`.

## Chạy

| | |
|---|---|
| Cài môi trường | `uv sync` (hoặc `python -m venv .venv` rồi `.venv\Scripts\pip install -e . pyinstaller`) |
| Mã nguồn | `.venv\Scripts\python.exe app.py` |
| Đóng gói | bấm đúp `build.bat` -> `dist\LordPilot\LordPilot.exe` + `dist\LordPilot-<bản>.zip` |
| Tự kiểm tra | `LordPilot.exe --selftest` -> `data\logs\selftest.txt` |
| Mở thẳng 1 trang | `app.py --page templates` (home / templates / settings / logs / feature:<id>) |

Người dùng chỉ cần giải nén zip rồi chạy `LordPilot.exe`. Không cần cài Python, Tesseract hay gì khác.

## Tự động gì

- **Tìm game**: game đang chạy > lần trước thấy chạy > bản game mới nhất (registry, shortcut, quét ổ đĩa).
  Game cập nhật sang thư mục số mới (`Game\403383` -> `Game\4xxxxx`) vẫn tìm ra.
- **Ngôn ngữ app**: theo Windows / định dạng vùng / vị trí nhà (Windows tiếng Anh ở Việt Nam -> tiếng Việt).
- **Ngôn ngữ game**: OCR đọc chữ trên màn hình game, đếm cụm từ Việt/Anh (bỏ dòng chat).
  Có ảnh "probe" ở cả 2 ngôn ngữ thì so ảnh trước.
- **Tỉ lệ giao diện**: giao diện game co giãn theo CHIỀU CAO cửa sổ (đo trên ảnh thật: k = 1.00).
  Tỉ lệ đoán = k × cao_cửa_sổ / cao_lúc_chụp_ảnh; khớp 1 ảnh là biết k cho cả cửa sổ.
- **DPI / nhiều màn hình**: per-monitor DPI v2, chụp bằng PrintWindow (không cần đưa game lên trước).
- **Thư mục dữ liệu**: `data\` cạnh exe (mang đi máy khác được); không ghi được -> `%LOCALAPPDATA%\LordPilot`.

## Tính năng đã có (0.2.0)

### ⚔ Săn boss (`features/boss_hunt/`, trang `ui/pages/boss_hunt/`)
- **Tọa độ boss**: dán chữ (nhiều kiểu: `Lv.3 Golem X:687 Y:795`, `382 878 Yêu tinh Vàng`...),
  nhập file **txt / json / csv / Excel (.xlsx)** (tự nhận cột x / y / name / level, không cần cài Excel),
  xuất file json / csv / txt để chia sẻ (kèm số server). Tọa độ hết hạn sau N phút (mặc định 120).
  evonai.app là nguồn **không bắt buộc** (Chrome mở từ app, bot tự bật bộ lọc đúng loại/level).
  VIP + chia sẻ giữa người dùng: "đang phát triển".
- **Tài khoản**: 1 tài khoản = 1 user Windows chạy game; "Thêm từ game đang mở" tự tạo tài khoản.
  Mỗi đạo quân 1-4 chọn loại + level boss. Ô tướng Ready / Waiting (tự chụp, không bắt buộc).
- **Bot** (`engine.py`): ưu tiên loại boss chung mọi tài khoản (level cao trước), tài khoản có đạo
  rảnh gần boss nhất đánh, không đánh trùng boss (`hunted.json`), lỗi nhận ảnh -> làm lại tối đa 3 lần
  rồi bỏ qua (không ghi đã đánh). Đạo bận -> bay kiểm tra nhãn trước vài boss sắp đánh.
- **Nhãn boss**: `assets/templates/<lang>/boss_hunt/labels/<loại>_<level>.png` (vd `golem_3`,
  Pan dùng chung `pan_N`). Chưa có nhãn -> không kiểm tra, bấm thẳng vào boss.
- Log song ngữ (`core.i18n.L(vi, en)`), F12 dừng mọi việc (`core/jobs.py`).
- Chưa chuyển: chế độ nhảy thành theo cụm (K-Means), kiểm tra popup lực chiến (đã tắt ở tool cũ).

### 🚀 Mở game nhiều tài khoản (`features/launcher/`, `ui/pages/launcher_page.py`)
- Mỗi dòng 1 user Windows: Mở / Tắt / Mở lại, mở hàng loạt các dòng đã chọn (cách nhau N giây).
- Mật khẩu mã hoá DPAPI (chỉ user Windows này trên máy này đọc được).
- Nút "Tạo user Windows này": PowerShell `New-LocalUser` chạy quyền admin (Windows hỏi 1 lần),
  mật khẩu không hết hạn, thêm vào nhóm Users theo SID (đúng trên Windows mọi ngôn ngữ).

## Đợt 2 (0.3.0)

Khung chung: `features/common.py` (Session = 1 cửa sổ game: chụp, tìm ảnh qua Vision, click, dừng)
+ `ui/pages/bot_page.py` (trang có Bắt đầu / Dừng, trạng thái, log riêng). Các bot dùng chuột không
chạy cùng lúc (`jobs.mouse_conflict`).

- **🛡 Viking** (`features/viking/`): dùng chung tài khoản + ảnh ô tướng Ready của Săn boss; mỗi tài khoản
  bật/tắt, chế độ (easy/normal/hard/hell), level đánh tiếp / tối đa (bot tự đếm). Ô tướng không nhận ra
  -> dừng tài khoản (không đánh khi thiếu tướng).
- **🎁 Quà VIP hằng ngày** (`features/daily_vip/`): tài khoản = các dòng ở Mở game nhiều tài khoản.
  "Cài lịch chạy tự động" tạo task Windows gọi `LordPilot.exe --daily-vip` (chạy cả khi app tắt, mutex
  chống chạy trùng). Lịch sử: `data/daily_vip/history/<ngày>.csv`.
- **🤝 Tham gia rally** (`features/rallies/`): mọi cửa sổ game, nút xanh/xám phân biệt bằng độ bão hòa,
  tự cuộn (kéo chuột), mở lại màn chiến tranh; SvS: ảnh người tổ chức ở `data/rallies/ralliers/`.
- **💐 Chào Mỹ Nhân** (`features/greet/`): mọi cửa sổ game, chào -> bấm hội thoại -> chờ đếm ngược, dừng ở 10/10.

OCR (`core/ocr.py`): RapidOCR mặc định phóng ảnh nhỏ lên cạnh 736 px (vùng 70x320 mất 7 s) -> đặt
`det_limit_type="max"`, bỏ bước xoay chữ: đọc "Hành quân 2/5" còn ~0.5 s.

## Đợt 3 (0.4.0)

- **🎲 Quay tướng** (`features/tavern/`): engine quay-tuong chuyển sang Vision (mọi tỉ lệ 0.5-1.5 đã thử trên ảnh
  thật), trạng thái ở `data/tavern/state.json`. Ảnh nút là bản tiếng Anh (`en/tavern`), icon/chân dung ở `common/`.
- **🛒 Chợ Đen** (`features/black_market/`): 6 ô hàng định vị theo nút Làm mới (người dùng chụp) + số đo tool cũ
  (cửa sổ 1369); món = ảnh icon / ô giá (`common/black_market/items/`); mặc định CHỈ THỬ.
- **🖱 Click Maker** (`features/clicker/`): hồ sơ cùng định dạng tool cũ (nhập được), vị trí trên game nhớ theo cửa sổ.
- **Thông báo** (`core/notify.py`): âm thanh + Telegram dùng chung (cài ở trang Cài đặt); Quay tướng, Chợ Đen,
  Quà VIP gửi tin.

## Ảnh mẫu

```
assets/templates/<vi|en|common>/<tính năng>/<tên>.png       ảnh đi kèm app
data/my_templates/<vi|en>/<tính năng>/<tên>.png             ảnh người dùng chụp (ưu tiên)
<tên>__2.png, <tên>__3.png                                  bản phụ của cùng 1 ảnh mẫu
assets/templates/refs.json, data/my_templates/meta.json     kích thước cửa sổ lúc chụp
assets/templates/manifest.json                              mô tả (vi, en) + ảnh probe
```

Ảnh `vi/` hiện tại được CHÉP từ các tool cũ (ảnh gốc không bị sửa). Ảnh tướng riêng của người chơi
(`Ready.png`, thư mục tài khoản) không đóng gói - mỗi người tự chụp trong app.

## Cấu trúc

```
app.py                điểm chạy
version.py            tên + phiên bản
core/                 dùng chung: paths, settings, i18n+strings, game_locator, windows, capture,
                      matcher (nhiều tỉ lệ), vision, templates, game_lang, ocr, hotkeys, logs,
                      context (kiểm tra máy), selftest
features/catalog.py   danh sách tính năng + đợt phát hành
ui/                   cửa sổ chính, các trang, công cụ chụp ảnh
```
