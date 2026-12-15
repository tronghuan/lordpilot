"""strings.py - chữ dùng chung của app (vi, en). Tính năng mới đăng ký chữ riêng bằng i18n.register."""

from core.i18n import register

register({
    # ------------------------------------------------------------------ khung
    "nav_home": ("Trang chủ", "Home"),
    "nav_features": ("TÍNH NĂNG", "FEATURES"),
    "nav_tools": ("CÔNG CỤ", "TOOLS"),
    "nav_templates": ("Ảnh mẫu", "Templates"),
    "nav_settings": ("Cài đặt", "Settings"),
    "nav_logs": ("Nhật ký", "Logs"),
    "appearance_system": ("Theo máy", "System"),
    "appearance_dark": ("Tối", "Dark"),
    "appearance_light": ("Sáng", "Light"),
    "stop_key_hint": ("Phím dừng khẩn cấp: {key}", "Emergency stop key: {key}"),
    "log_hotkey": ("Đã bấm phím {key}", "Key {key} pressed"),
    "log_hotkey_stop": ("Đã bấm {key} -> dừng {n} việc đang chạy.", "{key} pressed -> stopping {n} running task(s)."),
    "set_notify": ("Thông báo", "Notifications"),
    "set_sound": ("Phát âm thanh khi bot có việc cần chú ý (tuyển được tướng, bot dừng...)", "Play a sound when a bot needs attention (general recruited, bot stopped...)"),
    "set_tg": ("Gửi tin nhắn Telegram", "Send Telegram messages"),
    "set_tg_hint": ("Tạo bot với @BotFather trên Telegram, dán token vào đây, nhắn 1 tin bất kỳ cho bot rồi bấm \"Lấy Chat ID\".",
                    "Create a bot with @BotFather on Telegram, paste its token here, send it any message, then press \"Get Chat ID\"."),
    "set_tg_detect": ("Lấy Chat ID", "Get Chat ID"),
    "set_tg_test": ("Gửi thử", "Send test"),
    "set_tg_no_chat": ("Chưa thấy tin nhắn nào - nhắn cho bot trước.", "No message yet - message the bot first."),
    "set_tg_test_msg": ("{app}: thông báo hoạt động ✔\nGửi /status để xem báo cáo, /stop để dừng mọi bot.",
                        "{app}: notifications work ✔\nSend /status for a report, /stop to stop every bot."),
    "consent_title": ("Giúp cải thiện {app}", "Help improve {app}"),
    "consent_text": ("App có thể gửi THỐNG KÊ ẨN DANH về cách dùng: mã máy ngẫu nhiên, phiên bản app, Windows, màn hình, "
                     "ngôn ngữ, kích thước cửa sổ game, chức năng nào được dùng, bot chạy bao lâu, kết quả (số boss, "
                     "số tướng tuyển...), lỗi gặp phải, ảnh mẫu nào không khớp.\n\n"
                     "KHÔNG gửi: tên user / máy Windows, tên tài khoản hay nhân vật game, tọa độ, ảnh chụp màn hình, "
                     "mật khẩu, token Telegram.\n\nĐổi lại bất cứ lúc nào ở Cài đặt.",
                     "The app can send ANONYMOUS usage statistics: a random machine code, app version, Windows, screens, "
                     "languages, game window size, which features are used, how long bots run, results (bosses, "
                     "generals recruited...), errors, which templates fail to match.\n\n"
                     "NEVER sent: Windows user / PC names, game account or character names, coordinates, screenshots, "
                     "passwords, Telegram token.\n\nChange this any time in Settings."),
    "consent_yes": ("Đồng ý", "Allow"),
    "consent_no": ("Không", "No thanks"),
    "sc_button": ("Kiểm tra màn hình", "Screen check"),
    "sc_ok": ("Kiểm tra màn hình: {n} cửa sổ game, không thấy vấn đề (chi tiết trong log).",
              "Screen check: {n} game window(s), no problem found (details in the log)."),
    "sc_bad": ("Kiểm tra màn hình thấy {p} vấn đề - xem các dòng ✖ trong log.\n\nẢnh chụp + báo cáo đã lưu (data\\screenshots, data\\screen_check) để gửi lại khi cần.",
               "The screen check found {p} problem(s) - see the ✖ lines in the log.\n\nA screenshot + report were saved (data\\screenshots, data\\screen_check) to send if needed."),
    "sc_no_game": ("Chưa có cửa sổ game nào đang mở.", "No game window is open."),
    "set_auto_maximize": ("Tự phóng to (maximize) cửa sổ game khi mở app, trước khi chạy bot và khi game mới mở - để mọi bot thấy cùng 1 kích thước",
                          "Auto-maximize game windows at app start, before each bot runs and when a game opens - so every bot sees the same size"),
    "set_monitors": ("Màn hình: {list}", "Monitors: {list}"),
    "set_telemetry":("Gửi thống kê ẩn danh (giúp sửa lỗi, cải thiện app)", "Send anonymous statistics (helps fix bugs and improve the app)"),
    "set_machine_code": ("Mã máy (gửi cho người hỗ trợ khi báo lỗi): {code}", "Machine code (give it to support when reporting a bug): {code}"),
    "set_rep_title":("Báo cáo gửi Telegram", "Telegram reports"),
    "set_rep_start_stop": ("Bot bắt đầu / dừng (kèm kết quả và cảnh báo gần nhất)",
                           "Bot started / stopped (with results and latest warnings)"),
    "set_rep_errors": ("Bot gặp lỗi (kèm ảnh game khi bot chết vì lỗi)", "Bot errors (with a game screenshot when a bot crashes)"),
    "set_rep_every": ("Báo cáo định kỳ khi bot đang chạy, mỗi (phút, 0 = tắt)", "Periodic report while a bot runs, every (min, 0 = off)"),
    "set_rep_commands": ("Nhận lệnh từ Telegram: /status (báo cáo + ảnh game), /stop (dừng mọi bot)",
                         "Accept Telegram commands: /status (report + game screenshots), /stop (stop every bot)"),
    "confirm_quit_running": ("Bot đang chạy. Dừng bot và thoát?", "A bot is running. Stop it and quit?"),
    "open_folder": ("📂  Mở thư mục", "📂  Open folder"),
    "cancel": ("Huỷ", "Cancel"),
    "searching": ("Đang tìm…", "Searching…"),
    "build": ("bản", "build"),
    "lang_vi": ("Tiếng Việt", "Vietnamese"),
    "lang_en": ("Tiếng Anh", "English"),

    # ------------------------------------------------------------------ tính năng
    "feat_core": ("Dùng chung", "Shared"),
    "feat_core_desc": ("Ảnh mẫu dùng chung để nhận tỉ lệ và ngôn ngữ game.", "Shared templates used to detect game scale and language."),
    "feat_boss_hunt": ("Săn boss", "Boss hunting"),
    "feat_boss_hunt_desc": ("Tự đánh boss solo bằng nhiều tài khoản, chia boss không trùng, ưu tiên loại/level boss.",
                            "Solo-hunt bosses with many accounts, no duplicate targets, boss type/level priority."),
    "feat_boss_hunt_plan": (
        "• Nguồn tọa độ boss: nhập tay, nhập từ file txt / json / csv / Excel, evonai.app (không bắt buộc), "
        "tài khoản VIP (server).\n"
        "• Mỗi tài khoản Windows = 1 tài khoản game; mỗi đạo quân chọn loại + level boss riêng.\n"
        "• Kiểm tra boss còn sống, đạo quân đã về, giới hạn lực chiến trước khi đánh.",
        "• Boss coordinate sources: manual entry, import from txt / json / csv / Excel, evonai.app (optional), "
        "VIP account (server).\n"
        "• One Windows user = one game account; each army picks its own boss types + levels.\n"
        "• Checks the boss is still there, the army is back and the power limit before attacking."),
    "feat_launcher": ("Mở game nhiều tài khoản", "Multi-account launcher"),
    "feat_launcher_desc": ("Bật/tắt game cho từng tài khoản (mỗi tài khoản 1 user Windows), tạo user Windows cho tài khoản phụ.",
                           "Start/stop the game per account (one Windows user each); create Windows users for extra accounts."),
    "feat_launcher_plan": (
        "• Tạo user Windows cho tài khoản phụ ngay trong app (Windows sẽ hỏi quyền admin 1 lần).\n"
        "• Mật khẩu được mã hoá bằng Windows (DPAPI), chỉ máy này đọc được.\n"
        "• Bật / tắt / khởi động lại game từng tài khoản, ghi chú cho từng tài khoản.",
        "• Create Windows users for extra accounts inside the app (Windows asks for admin once).\n"
        "• Passwords are encrypted by Windows (DPAPI), readable only on this PC.\n"
        "• Start / stop / restart the game per account, notes per account."),
    "feat_viking": ("Viking", "Viking"),
    "feat_viking_desc": ("Tự đánh sự kiện Viking (khó / địa ngục), đếm level, dừng khi đủ.",
                         "Auto-fight the Viking event (hard / hell), counts levels, stops at the target."),
    "feat_daily_vip": ("Quà VIP hằng ngày", "Daily VIP reward"),
    "feat_daily_vip_desc": ("00:05 mỗi ngày tự mở game từng tài khoản, nhận rương VIP rồi đóng game.",
                            "Every day at 00:05 opens each account's game, claims the VIP chest, closes the game."),
    "feat_rallies": ("Tham gia rally", "Join rallies"),
    "feat_rallies_desc": ("Tự tham gia rally đánh boss của liên minh.", "Auto-join alliance boss rallies."),
    "feat_greet": ("Chào Mỹ Nhân", "Greet Beauty"),
    "feat_greet_desc": ("Tự chào Mỹ Nhân trên mọi cửa sổ game đang mở.", "Auto-greet the Beauty on every open game window."),
    "feat_black_market": ("Chợ Đen", "Black Market"),
    "feat_black_market_desc": ("Tự mua món đồ theo danh sách ở Chợ Đen.", "Auto-buy listed items in the Black Market."),
    "feat_tavern": ("Quay tướng", "Tavern spinner"),
    "feat_tavern_desc": ("Làm mới quán rượu tới khi gặp tướng cần tuyển.", "Refresh the tavern until the wanted general appears."),
    "feat_clicker": ("Click Maker", "Click Maker"),
    "feat_clicker_desc": ("Tạo chuỗi click tự động không cần code.", "Build auto-click sequences without code."),
    "feat_bubble": ("Theo dõi bóng", "Truce watch"),
    "feat_bubble_desc": ("Thời gian bong bóng còn lại của mọi game, cảnh báo khi sắp hết / mất bóng.",
                         "Truce (bubble) time left on every game, alerts when it is about to end or is gone."),
    "feat_coord_share":("Chia sẻ tọa độ & VIP", "Coordinate sharing & VIP"),
    "feat_coord_share_desc": ("Chia sẻ tọa độ boss giữa người dùng; tài khoản VIP tự lấy tọa độ từ server.",
                              "Share boss coordinates between users; VIP accounts fetch coordinates from the server."),
    "feat_coord_share_plan": (
        "• Ai có tọa độ (nhập tay, file, tool khác) đều chia sẻ được cho người khác.\n"
        "• Tọa độ gắn với số server (kingdom) của game - chỉ người cùng server mới thấy.\n"
        "• Boss đã bị đánh / hết hạn tự ẩn; người dùng báo boss sai.\n"
        "• Tài khoản VIP: tự lấy tọa độ mới theo bộ lọc boss của bạn.",
        "• Anyone with coordinates (manual, file, other tools) can share them.\n"
        "• Coordinates are tied to the game server (kingdom) - only players on the same server see them.\n"
        "• Killed / expired bosses hide automatically; users can report wrong bosses.\n"
        "• VIP accounts: fetch fresh coordinates matching your boss filter."),
    "feature_soon": ("Đợt {wave} — đang phát triển", "Wave {wave} — in development"),
    "feature_soon_sub": ("Tính năng này đang được chuyển sang app mới. Trong lúc chờ, bạn có thể chuẩn bị ảnh mẫu "
                         "(đặc biệt nếu game của bạn để tiếng Anh).",
                         "This feature is being moved into the new app. Meanwhile you can prepare its templates "
                         "(especially if your game is in English)."),
    "feature_new_sub": ("Tính năng mới, sẽ ra mắt ở bản cập nhật sau.", "A new feature, coming in a later update."),
    "feature_plan": ("Sẽ có", "Coming"),
    "feature_templates": ("Ảnh mẫu của tính năng", "Feature templates"),
    "feature_tpl_line": ("{lang}: có {have}/{total} ảnh", "{lang}: {have}/{total} images"),

    # ------------------------------------------------------------------ trang chủ
    "home_title": ("Chào mừng đến {app}", "Welcome to {app}"),
    "home_sub": ("App tự kiểm tra máy của bạn. Mục nào chưa ổn có nút sửa ngay bên cạnh.",
                 "The app checks your PC automatically. Anything not ready has a fix button next to it."),
    "home_recheck": ("Kiểm tra lại", "Check again"),
    "home_checking": ("Đang kiểm tra máy… (lần đầu đọc chữ trên game mất vài giây)",
                      "Checking your PC… (reading game text takes a few seconds the first time)"),
    "home_all_ok": ("✔ Mọi thứ đã sẵn sàng", "✔ Everything is ready"),
    "home_some_bad": ("Có {n} mục cần xem", "{n} item(s) need attention"),
    "fix_choose_exe": ("Chọn file game…", "Choose game file…"),
    "fix_launch": ("▶  Mở game", "▶  Start game"),
    "fix_restore": ("Mở lại cửa sổ", "Restore window"),
    "fix_templates": ("Tới Ảnh mẫu", "Go to Templates"),
    "fix_capture_probe": ("Chụp ảnh nhận diện", "Capture probe image"),
    "fix_settings": ("Chọn tay", "Choose manually"),
    "exe_invalid": ("Không tìm thấy evony.exe trong thư mục này. Hãy chọn evony.exe hoặc launcher.exe của game.",
                    "No evony.exe found there. Please choose the game's evony.exe or launcher.exe."),
    "launched": ("Đã mở {exe} — chờ game vào màn hình chính rồi bấm Kiểm tra lại",
                 "Started {exe} — wait for the main screen, then press Check again"),

    "chk_installed": ("Game đã cài", "Game installed"),
    "chk_installed_ok": ("{path}\nBản {build} · tìm thấy qua: {source}", "{path}\nBuild {build} · found via: {source}"),
    "chk_installed_fail": ("Không tự tìm thấy game trên máy.", "Could not find the game on this PC."),
    "src_manual": ("bạn chọn", "your choice"),
    "src_running": ("game đang chạy", "running game"),
    "src_last_seen": ("lần trước game chạy", "last running game"),
    "src_registry": ("registry", "registry"),
    "src_shortcut": ("shortcut", "shortcut"),
    "src_scan": ("quét ổ đĩa", "disk scan"),
    "chk_running": ("Cửa sổ game", "Game windows"),
    "chk_running_ok": ("{n} cửa sổ game đang mở:", "{n} game window(s) open:"),
    "chk_running_none": ("Chưa thấy game nào đang mở.", "No game window is open."),
    "chk_window_line": ("• {user}: {w}x{h}, {mon}, {dpi}%", "• {user}: {w}x{h}, {mon}, {dpi}%"),
    "chk_minimized": ("đang thu nhỏ", "minimized"),
    "chk_capture": ("Chụp màn hình game", "Game screenshot"),
    "chk_capture_fail": ("Không chụp được cửa sổ game (ảnh đen). Thử bỏ thu nhỏ cửa sổ game.",
                         "Could not capture the game window (black image). Try restoring the game window."),
    "chk_scale": ("Tỉ lệ giao diện game", "Game UI scale"),
    "chk_scale_est": ("Ước tính {pct}% so với ảnh mẫu gốc — app tự phóng/thu ảnh mẫu theo cửa sổ.",
                      "About {pct}% of the original templates — the app rescales templates per window."),
    "chk_scale_probe": ("Đã xác nhận bằng ảnh nhận diện (khớp {score}).", "Confirmed with the probe image (match {score})."),
    "chk_scale_noprobe": ("Chưa có ảnh nhận diện màn hình chính để xác nhận (không bắt buộc).",
                          "No main-screen probe image to confirm yet (optional)."),
    "chk_window_small": ("Cửa sổ game hơi nhỏ — nên phóng to để nhận ảnh chính xác hơn.",
                         "The game window is small — enlarge it for more reliable recognition."),
    "chk_lang": ("Ngôn ngữ trong game", "In-game language"),
    "chk_lang_manual": ("{lang} (bạn chọn trong Cài đặt)", "{lang} (set in Settings)"),
    "chk_lang_auto": ("{lang} — tự nhận ({method}: Việt {vi} / Anh {en}, {sec}s)",
                      "{lang} — detected ({method}: VI {vi} / EN {en}, {sec}s)"),
    "chk_lang_unsure": ("Chưa chắc chắn — mở màn hình chính của game rồi kiểm tra lại, hoặc chọn tay.",
                        "Not sure — open the game's main screen and check again, or choose manually."),
    "chk_lang_wait": ("Mở game để app tự nhận ngôn ngữ.", "Start the game so the app can detect its language."),
    "chk_templates": ("Ảnh mẫu", "Templates"),
    "chk_tpl_missing": ("Game {lang}: còn thiếu {n} ảnh mẫu (chụp ngay trong app).",
                        "{lang} game: {n} template(s) missing (capture them in the app)."),
    "chk_tpl_ok": ("Đủ ảnh mẫu cho game {lang}.", "All templates present for the {lang} game."),
    "chk_data": ("Thư mục dữ liệu (cài đặt, log, ảnh tự chụp)", "Data folder (settings, logs, your captures)"),

    # ------------------------------------------------------------------ cài đặt
    "settings_sub": ("Thay đổi được lưu ngay.", "Changes are saved immediately."),
    "set_game": ("Game", "Game"),
    "set_game_path": ("File game", "Game file"),
    "set_autodetect": ("⟳  Tự tìm lại", "⟳  Detect again"),
    "set_other_installs": ("Bộ cài khác tìm thấy:", "Other installs found:"),
    "set_game_lang": ("Ngôn ngữ trong game", "In-game language"),
    "game_lang_auto": ("Tự nhận", "Auto-detect"),
    "game_lang_vi": ("Tiếng Việt", "Vietnamese"),
    "game_lang_en": ("Tiếng Anh", "English"),
    "set_game_lang_hint": ("Quyết định bộ ảnh mẫu (vi / en) bot dùng.", "Decides which template set (vi / en) the bot uses."),
    "set_hotkeys": ("Phím tắt", "Hotkeys"),
    "set_stop_key": ("Phím dừng khẩn cấp", "Emergency stop key"),
    "set_stop_key_hint": ("Bấm được cả khi đang ở trong game.", "Works while the game is focused."),
    "set_data": ("Thư mục dữ liệu", "Data folder"),
    "set_about": ("Giới thiệu", "About"),
    "set_about_text": ("{app} {ver}\nCông cụ hỗ trợ chơi game, chạy trên Windows 10/11. Dữ liệu của bạn chỉ nằm trên máy này.",
                       "{app} {ver}\nGame helper for Windows 10/11. Your data stays on this PC."),

    # ------------------------------------------------------------------ chụp ảnh
    "cap_hint": ("Mở đúng màn hình trong game rồi bấm \"Chụp lại\". Kéo chuột khoanh vùng cần lưu "
                 "(vừa khít nút/chữ, tránh phần hay thay đổi như số đếm).",
                 "Open the right screen in the game, then press \"Retake\". Drag to select the area to save "
                 "(tight around the button/text, avoid changing parts like counters)."),
    "cap_retake": ("Chụp lại", "Retake"),
    "cap_preview": ("Vùng đã chọn", "Selection"),
    "cap_save": ("Lưu ảnh", "Save image"),
    "cap_window_gone": ("Cửa sổ game đã đóng.", "The game window was closed."),
    "cap_window_size": ("Cửa sổ game: {w}x{h}", "Game window: {w}x{h}"),
    "cap_sel_size": ("Vùng chọn: {w}x{h}px", "Selection: {w}x{h}px"),

    # ------------------------------------------------------------------ ảnh mẫu
    "tpl_sub": ("Mỗi ảnh mẫu có bản cho game tiếng Việt và tiếng Anh. Ảnh bạn chụp được ưu tiên hơn ảnh đi kèm app.",
                "Each template has a version for the Vietnamese and the English game. Your captures override the bundled ones."),
    "tpl_feature": ("Tính năng:", "Feature:"),
    "tpl_game_lang": ("Game:", "Game:"),
    "tpl_only_missing": ("Chỉ hiện ảnh còn thiếu", "Only missing"),
    "tpl_none_missing": ("Không thiếu ảnh nào 🎉", "Nothing missing 🎉"),
    "tpl_editing": ("đang sửa", "editing"),
    "tpl_missing": ("Chưa có ảnh", "No image"),
    "src_tpl_user": ("Ảnh bạn chụp", "Your capture"),
    "src_tpl_bundled": ("Ảnh đi kèm app", "Bundled image"),
    "src_tpl_common": ("Ảnh chung mọi ngôn ngữ", "Shared by all languages"),
    "tpl_files": ("ảnh", "images"),
    "tpl_ref": ("chụp ở cửa sổ", "captured at"),
    "tpl_capture": ("Chụp từ game ({lang})", "Capture from game ({lang})"),
    "tpl_capture_add": ("Thêm bản phụ", "Add variant"),
    "tpl_from_file": ("Chọn file…", "From file…"),
    "tpl_test": ("Thử tìm trên game", "Test on game"),
    "tpl_reset": ("Dùng lại ảnh gốc", "Restore default"),
    "tpl_reset_confirm": ("Xoá ảnh bạn tự chụp của \"{name}\" và dùng lại ảnh đi kèm app?",
                          "Delete your captures of \"{name}\" and use the bundled image again?"),
    "tpl_saved": ("Đã lưu ✔ — bấm \"Thử tìm trên game\" để kiểm tra.", "Saved ✔ — press \"Test on game\" to verify."),
    "tpl_bad_file": ("Không đọc được ảnh.", "Could not read the image."),
    "tpl_testing": ("Đang tìm…", "Searching…"),
    "tpl_test_line": ("{ok} {user}: khớp {score} ở tỉ lệ {scale}% tại ({x}, {y})",
                      "{ok} {user}: match {score} at scale {scale}% at ({x}, {y})"),
})
