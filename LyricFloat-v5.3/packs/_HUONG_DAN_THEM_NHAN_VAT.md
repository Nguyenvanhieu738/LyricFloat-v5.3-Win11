# Hướng dẫn tự thêm nhân vật pixel vào `packs/`

Bạn có thể tự vẽ (trên Infinite Painter, Aseprite, Piskel...) hoặc thêm sprite sheet pixel của bất kỳ nhân vật yêu thích nào (dùng cá nhân) vào thư mục `packs/`:

1. Tạo một thư mục con mới bên trong `packs/`, ví dụ: `packs/pikachu_custom/`.
2. Chép sprite sheet PNG (nền trong suốt, viền pixel sắc nét — tránh làm mờ/bóng bán trong suốt) vào thư mục đó:
   - **Cách A (dải ngang — khuyên dùng):** `idle.png` (ví dụ 4 frame 32×32 nối ngang thành ảnh `128×32`) và `dance.png` (6 frame nối ngang thành `192×32`).
   - **Cách B (từng ảnh rời):** Đặt nhiều file ảnh `idle_0.png`, `idle_1.png`... rồi khai báo `"files": ["idle_0.png", "idle_1.png"]` thay cho `"file"` + `"count"`.
3. Chép `_template_manifest.json` vào thư mục mới, đổi tên thành **`manifest.json`** rồi sửa:
   - `id`, `name`, `frame_width`, `frame_height`, `count` cho khớp ảnh của bạn.
   - `scale`: `1` (giữ nguyên cỡ), `2` (phóng đôi nét căng), `3` (phóng ba).
   - `anchor`: `"pill_top"` (đứng trên mép thanh lời), `"pill_left"` (bên trái câu hát), `"corner_right"` (góc phải).
   - `palette`: tùy chọn màu chữ/nền đồng bộ với nhân vật (có thể bật/tắt trong Kho → Màu sắc).
4. Mở **LyricFloat v5** → Chuột phải icon `♪` ở Taskbar → **Kho nhân vật & hoạt ảnh...** → bấm **Làm mới kho** là nhân vật mới hiện ngay!

*Mẹo kỹ thuật cho Windows:* Tránh dùng đúng mã màu RGB `(1, 1, 1)` (`#010101`) bên trong nhân vật vì app dùng màu này làm nền xuyên suốt; hãy dùng `#181825` hoặc `#1A1A1A` làm viền đen.
