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
- **Mọi màn hình / máy** (`client.rescue`): ảnh mẫu không khớp ở tỉ lệ đã học -> 1a) quét dày quanh tỉ lệ
  đoán theo chiều cao cửa sổ (bỏ qua hệ số đã học - có thể sai, vd Step1 chứa số tọa độ nên dò thô hay lạc),
  1b) dò mọi tỉ lệ, 2) đọc chữ nút (Step5 Tiến hành/Go, Step11 Hành quân/March, Step12 Xác nhận/Confirm;
  Step7/Step8 cùng "Tấn công" nên không dùng). Mỗi ảnh tối đa 1 lần / 120 s. Ô tướng Ready/Waiting và
  nhãn boss: chưa khớp lần nào -> dò dải rộng rồi nhớ tỉ lệ. Bước lỗi -> lưu ảnh `boss_hunt_<user>_<bước>_<WxH>.png`.
- **Kiểm tra màn hình** (`diag.py`, không click): màn hình / DPI / kích thước, Step1 + tỉ lệ so với đoán,
  bảng Hành quân, đủ ảnh mẫu / ô tướng / nhãn. Tự chạy lần đầu mỗi tài khoản ở 1 kích thước cửa sổ
  (`data/boss_hunt/screen_checks.json`) + nút "Kiểm tra màn hình"; báo cáo `data/boss_hunt/screen_check/<user>.txt`.
  Giả lập (ảnh bản đồ 1920x991 phóng ra 1280/1366/1536/2560, tỉ lệ học sai k=0.7): 5/5 cỡ đạt.
- Log song ngữ (`core.i18n.L(vi, en)`), F12 dừng mọi việc (`core/jobs.py`).
- Chưa chuyển: chế độ nhảy thành theo cụm (K-Means), kiểm tra popup lực chiến (đã tắt ở tool cũ).

### 🚀 Mở game nhiều tài khoản (`features/launcher/`, `ui/pages/launcher_page.py`)
- Mỗi dòng 1 user Windows: Mở / Tắt / Mở lại, mở hàng loạt các dòng đã chọn (cách nhau N giây).
- Mật khẩu mã hoá DPAPI (chỉ user Windows này trên máy này đọc được).
- Nút "Tạo user Windows này": PowerShell `New-LocalUser` chạy quyền admin (Windows hỏi 1 lần),
  mật khẩu không hết hạn, thêm vào nhóm Users theo SID (đúng trên Windows mọi ngôn ngữ).
  Tạo xong thì tạo luôn profile `C:\Users\<user>` (chạy ngầm `cmd /c exit` bằng user đó, `LOGON_WITH_PROFILE`).
- TẠM TẮT (`COPY_GAME_DATA = False`, chưa đúng ý người dùng). Mở lần đầu user khác (từ trang này): chưa có profile -> tạo; chưa có tài nguyên game -> copy
  `%LOCALAPPDATA%\Temp\topgamesinc\Evony_ The King's Return` (Unity temporaryCachePath, 2-9GB) của user
  hiện tại sang (robocopy quyền admin, bỏ `DownloadTemp`, đổi chủ sở hữu thành user kia, % tiến độ đọc từ
  log `data/logs/copy_<user>.log`). KHÔNG copy LocalLow / registry (thông tin đăng nhập tài khoản game).
  Từ chối quyền admin -> `cache_skip`, không hỏi lại. Quà VIP / Theo dõi bóng tự mở game thì không copy (không ai bấm UAC).

## Tự cập nhật (0.5.0)

- Repo công khai https://github.com/tronghuan/lordpilot: code + GitHub Release (gói zip) + `remote_config.signed.json`.
- App đọc cấu hình đã ký (`core/remote.py`, Ed25519, **khoá chung với Quay Tướng** `%USERPROFILE%\.quaytuong\config_signing_key.pem`)
  từ GitHub raw, dự phòng jsDelivr; mỗi 30 phút + nút Cài đặt -> Kiểm tra cập nhật.
- `update.min_version` mới hơn bản đang dùng = **bắt buộc**: hộp thoại không đóng được (Cập nhật / Thoát), bot bị dừng.
  `kill_switch.enabled` = khoá app (chỉ Thoát).
- `core/updater.py` (chuyển từ Quay Tướng): tải, so SHA-256 + kích thước, thay exe + `_internal`, selftest với thư mục
  dữ liệu thử riêng, mở bản mới `--post-update` chờ `started_ok.json`, lỗi -> khôi phục bản cũ. Log `_update/update.log`.
  Thử thật trên bản cài thử: 0.5.0 -> 0.5.1 OK (~25 s), gói sai SHA bị từ chối, bản mới lỗi selftest -> khôi phục.
- Phát hành: tăng `version.py` -> `build.bat` -> `..\.venv\Scripts\python.exe tools\publish.py --notes-vi "..." --notes-en "..." [--force] --publish`
  (`--force` = bắt buộc). Khoá khẩn cấp: sửa `kill_switch` trong `remote_config.json` rồi chạy lại publish (không cần build).
- Thông báo / link cộng đồng (0.5.2): `links` (nút cố định trên thanh đầu + Trang chủ, vd Nhóm Zalo LordPilot) và
  `popups` (once/always, start/end, min/max_version, title/text/image/button) trong `remote_config.json`;
  đăng bằng `tools\publish.py --config-only --publish` (không cần build). Đã xem lưu ở `data/remote_seen.json`.
- Chạy selftest để kiểm tra build: `Start-Process dist\LordPilot\LordPilot.exe -ArgumentList --selftest -Wait`
  (exe dạng cửa sổ: gọi `& exe` thì PowerShell KHÔNG chờ -> dễ đọc nhầm selftest.txt cũ).

## Hướng dẫn người dùng (0.5.3)

- **Mở đầu** (`ui/welcome.py`): người mới (chưa có `welcome_done`, chưa trả lời thống kê) -> 6 bước: ngôn ngữ, tìm game,
  thống kê, 1 hay nhiều tài khoản, chức năng dùng trước, nhóm cộng đồng -> mở thẳng trang đã chọn + hướng dẫn của nó.
  Mở lại: Cài đặt -> "Xem lại hướng dẫn mở đầu".
- **Hướng dẫn từng tính năng** (`ui/guide.py`, nội dung `assets/guides/guides.json` + ảnh `assets/guides/img`,
  `_en` = ảnh giao diện tiếng Anh): bảng mở cạnh cửa sổ chính (chuẩn bị / các bước có ảnh / lỗi hay gặp / video /
  nhóm cộng đồng). Lần đầu vào trang -> thẻ nhắc "Lần đầu dùng? Xem hướng dẫn"; đã xem -> nút nhỏ "📖 Hướng dẫn".
  Có cho: Săn boss, Mở game nhiều tài khoản, Rally, Theo dõi bóng. Video: để trống = nút "sắp có".
- **Sửa nội dung không cần build** (`core/guides.py`): sửa guides.json (TĂNG "version"), ảnh mới đặt tên mới, rồi
  `tools\publish.py --config-only --publish` -> cấu hình đã ký mang version + SHA-256 -> app tải bản mới (đúng mã).
  `.gitattributes`: guides.json `-text` để byte trên GitHub đúng SHA-256.
- Ảnh minh hoạ chụp từ app với DỮ LIỆU MẪU (Player1-4), không phải tài khoản thật.

## Mọi màn hình / mọi máy (dùng chung)

- **`core/rescue.py`** - ảnh mẫu không khớp ở tỉ lệ đã học -> 1a) quét dày quanh tỉ lệ đoán theo chiều cao cửa sổ,
  1b) dò mọi tỉ lệ, 2) đọc chữ nút + màu nền quanh chữ giống ảnh mẫu (Lab, lệch <= 30; nhiều chỗ cùng chữ -> chọn
  chỗ màu giống nhất). Chữ: `WORDS` khai báo tay, hoặc tự OCR từ chính ảnh mẫu (chỉ ảnh 1 dòng chữ); `NO_TEXT`:
  nút trùng chữ nút khác / chứa tên nhân vật. Mỗi (cửa sổ, ảnh) tối đa 1 lần / 120 s; tầng 1 thấy -> nhớ tỉ lệ.
  Gắn ở `Session.find` (Rally, Viking, Quà VIP, Mỹ Nhân, Theo dõi bóng), Săn boss (`client.rescue`), Chợ đen
  (`find`), Quay tướng (nút Làm mới - mốc, chỉ dò tỉ lệ). Giả lập chữ + màu: 9/9 (đúng màu / đổi màu bị từ chối /
  2 chỗ cùng chữ, ở 1366 / 1920 / 2560).
- **`core/screen_check.py`** - kiểm tra màn hình (không click): màn hình / DPI / phóng to, thiếu ảnh mẫu, ảnh mẫu
  đang thấy @ tỉ lệ (dò trên ảnh thu nhỏ, 2-7 s). Tự chạy qua `jobs.before_run` lần đầu mỗi tính năng ở 1 kích thước
  cửa sổ (`data/screen_checks.json`), nút "Kiểm tra màn hình" trên mọi trang bot (trừ Auto click); báo cáo
  `data/screen_check/<tính năng>_<user>.txt` + ảnh chụp. Săn boss dùng bản riêng `features/boss_hunt/diag.py`.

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

## 0.4.1

- **Quay tướng**: mua xong game quay về bảng nhưng tướng vừa tuyển vẫn hiện ("Recruited") -> bot bỏ qua tới lần
  làm mới sau; trang tướng không còn nút Buy -> bấm X (`common/tavern/Back.png`) về bảng thay vì dừng.
- **Báo cáo Telegram cho mọi bot** (`core/report.py`, cài ở trang Cài đặt): bot bắt đầu / dừng (kết quả + cảnh báo
  gần nhất), bot chết vì lỗi (kèm ảnh game), log ERROR (tối đa 1 tin / 10 phút / bot), báo cáo định kỳ (mặc định
  60 phút), lệnh `/status` (báo cáo + ảnh mọi cửa sổ game) và `/stop` (dừng mọi bot) - chỉ nhận từ đúng Chat ID.
  Chợ Đen báo từng món mua thật. `jobs.listeners` nhận sự kiện start / end của mọi việc.
- **Mở game nhiều tài khoản**: nút "Thêm nhiều" liệt kê user Windows có sẵn trên máy (tự tích nhóm cùng tên gốc như
  `kenvin.no1..99`), nhập 1 mật khẩu chung, app thử đăng nhập (`LogonUser`) để báo user nào sai mật khẩu; "Chọn tất cả",
  "Tắt mọi game" (mọi user), đếm "Đang chạy x/y"; mở game lỗi sai mật khẩu -> dòng đó hiện "⚠ mật khẩu sai".
- **Tham gia rally - chỉ đưa 1 lính** (bật mặc định, công tắc ở trang Tham gia rally): ở màn chọn quân, nhấn icon
  chọn quân (`common/rallies/icon-{quyenluc,motlinh,daydu}`) tới nhóm "Một Người Lính", nhấn nút đó
  (`vi/rallies/btn-motlinh`) -> phải thành "Đặt lại" (`btn-datlai`) với icon giữ nguyên mới Hành quân; không được -> không
  hành quân, quay lại. Nút tìm trong dải bên phải icon ở đúng tỉ lệ của icon. Tool cũ `join_rallies/` sửa giống hệt
  (`config.ONE_SOLDIER`).
- **🕊 Theo dõi bóng** (`features/bubble/`, trang `ui/pages/bubble_page.py`, tính năng mới): mọi cửa sổ game.
  Kiểm tra ngầm (không chuột) mỗi N phút: icon con chim cạnh icon buff (`common/bubble/{8hours,1day,3days}` cùng hình,
  phân loại bằng màu Lab), thấy icon buff mà không có chim -> không có bóng. Đọc giờ: bấm chim (hoặc buff) -> bảng
  `vi/bubble/detail` (so 105 dòng trên, bỏ dòng giờ) -> OCR `23:58:57` / `2d 23:59:59` -> `back`; chỉ đọc khi cần và khi
  không có bot dùng chuột khác. Giờ hết lưu `data/bubble/state.json`, UI đếm ngược từng giây. Cảnh báo (âm thanh +
  Telegram, nhắc lại mỗi M phút): còn < 12 giờ (mặc định), bóng 8 giờ luôn cảnh báo, không có bóng, mất bóng trước giờ hết
  (kèm ảnh). `/status` có thêm dòng bóng. `BotPage.exclusive = False`: chạy song song bot dùng chuột khác.
- **Theo dõi bóng - sửa sau lần chạy thật**:
  - Bảng chi tiết khác nhau theo cỡ cửa sổ (chữ xuống dòng, thanh tiến độ, nút "Tăng lực Thành"), nên không so ảnh
    `detail` nữa. Bot OCR vùng dưới icon (tính theo % cửa sổ) và tìm chữ "Thỏa thuận / Đình chiến" + giờ. Định dạng giờ
    `2d 02:39` (ngày + giờ:phút) hoặc `23:58:57`.
  - Bảng không mở thì bấm thêm 1 lần.
  - Đóng bảng: Back -> ESC -> bấm lại icon, mỗi bước kiểm tra bảng còn mở không.
  - Loại bóng phân biệt bằng góc màu (hue) Lab: 8h -37°, 1 ngày 65°, 3 ngày 89°. Cách này không đổi khi màn bị làm tối
    hay icon to / nhỏ.
- **Theo dõi bóng - tự mở game để kiểm tra** (`auto_open`, `every_h` = 6, `max_games` = 3, `accounts` chọn từng tài khoản):
  - Tài khoản lấy từ trang Mở game nhiều tài khoản, chỉ những tài khoản có mật khẩu (hoặc user đang dùng).
  - Mở game cho tài khoản tới hạn khi game của nó đang tắt. Tới hạn (`next_due`) là sớm nhất trong 3 mốc:
    - 6 giờ sau lần kiểm tra cuối;
    - lúc bóng còn đúng ngưỡng cảnh báo;
    - ngay sau giờ hết.
  - Mở tối đa 3 game cùng lúc (đang load song song), kiểm tra lần lượt từng game:
    - chờ vào màn hình chính, đóng quảng cáo bằng `daily_vip.Claimer.close_popup`;
    - đọc giờ, rồi `close_game`.
  - Game mở sẵn chỉ kiểm tra, không tắt.
  - Nút "Kiểm tra ngay" (tất cả / từng dòng) bấm lúc nào cũng được; đếm lại 6 giờ từ lúc đó.
  - Mở lỗi -> `retry_at` + 30 phút.
  - Có bot dùng chuột khác hoặc màn hình đang khóa -> hoãn.
  - Game đang tắt vẫn nhắc theo giờ đã biết (`remind_offline`).
  - Xong mỗi lượt gửi Telegram tóm tắt.
- **Rally - tìm nút "Hành quân" mọi cỡ màn hình**: ảnh mẫu ở tỉ lệ đã nhớ -> dò MỌI tỉ lệ (>= 0.78) -> OCR nửa dưới
  tìm "Hành quân" / "March" (bỏ dấu cách vì OCR hay dính chữ) + nền quanh chữ đúng màu nút (vàng cam, hue 9-25) -> chỉ màu
  nền (khối vàng cam hình chữ nhật rộng / cao 2.2-4.5). Không thấy -> lưu ảnh `rallies_*_no_march`. Icon chọn quân cũng
  dò mọi tỉ lệ khi không khớp.
- **Phóng to cửa sổ game** (`core/layout.py`, bật / tắt ở Cài đặt `game.auto_maximize`):
  - Lúc mở app: ghi log các màn hình, rồi phóng to mọi cửa sổ evony.exe trên màn hình đang đứng.
  - Trước mỗi bot dùng chuột: hook `jobs.before_run`, chạy trong luồng của bot.
  - Cửa sổ game mới: `layout.watch()` gọi mỗi 5 giây, mỗi cửa sổ phóng to 1 lần.
  - Quà VIP: `windows.on_window_ready` gọi khi `wait_window_of_user` thấy cửa sổ.
- **Thống kê ẩn danh** (`core/telemetry.py`, hỏi đồng ý lần đầu mở app, tắt / bật + mã máy ở Cài đặt): gửi lên Worker
  dùng chung với Quay Tướng (`quay-tuong/server/worker`, bảng `lp_events`, file `src/lordpilot.js` + `src/lordpilot.html`).
  Trang xem: `<worker>/lordpilot` (cùng ADMIN_TOKEN với `/dashboard`): tổng quan, từng chức năng, lỗi, ảnh mẫu hay trượt,
  bảng người dùng (mỗi máy 1 dòng) + chi tiết từng máy. Mã máy lưu ở `%LOCALAPPDATA%\LordPilot\install_id.txt`.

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
