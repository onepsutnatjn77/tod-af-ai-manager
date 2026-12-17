SCRIPT HIỆN HÀNH: v6.1 (08-11-2026)
Dùng 4 Library: Tách nền / Xóa vật thể / Gửi sang AI Manager / Nhận ảnh từ Manager, đều v6.1. Đã kiểm thử tọa độ ảnh trong suốt, lệch gốc, xoay và phóng; bản v6 cũ có lỗi kéo hình và chỉ giữ làm lịch sử.
Bật File System + Network cho từng script mới. Xem AGENT.md và quick_shots\v61 cho kết quả kiểm thử. Thông báo MCP/Library chưa lưu trong ghi chú cũ bên dưới đã được thay thế bằng bản v6.1 này.

AFFINITY AI MANAGER — BẢN 3 WEBVIEW
Bật: start_manager.vbs hoặc dist\AffinityAIManager\AffinityAIManager.exe. Giữ cả thư mục _internal.
Giao diện web chạy trong cửa sổ exe, không mở trình duyệt và không cần CDN. Máy cần Microsoft Edge WebView2 Runtime.
Gửi sang AI Manager v6: mở bảng sửa ảnh trong Manager. Nhận ảnh từ Manager v6: nhận dự phòng.
Tách nền v6: chạy nhanh, không mở bảng sửa; giữ và ẩn nguồn. Xóa vật thể v6: chọn vùng vật thể trước, giữ nguồn.
Model/nhà cung cấp/mặc định đều đổi trong Manager. Model tự nạp khi cần; thanh % là ước tính, stage và trạng thái sẵn sàng lấy từ máy chủ.
Cấp File System + Network cho từng script và đúng Desktop trong Settings > Scripting của Affinity.
Không đổi script Gửi/Nhận hiện có. .afscript phải Export Script từ Library, không đổi đuôi .js.
Rollback: D:\affinity-dev\ai-manager_v2_20261108\ROLLBACK_v2.bat. Bản 1 vẫn giữ riêng.
Client ZIP chứa mã LAN nhưng không chứa khóa API: không chia sẻ công khai.
Khóa API không được tải vào giao diện; ô trống giữ khóa đã lưu. Kiểm tra cấu hình không gọi tạo ảnh.
Xem AGENT.md để biết kiến trúc, test, giới hạn và lịch sử.

TEST EXE: 6 mục, tooltip, editor/khung kéo/cọ, nạp-gỡ model, hàng đợi và phản hồi UI đều đạt.
Tác vụ nhanh thử bằng ảnh mô phỏng 700×480: BiRefNet 1,98 giây; LaMa 5,64 giây (model ban đầu chưa nạp, cache đĩa ấm). Không gọi dịch vụ trả phí.
Hai script nhanh chưa lưu được Library: Affinity MCP 6767 ngừng phản hồi. Chưa xác minh lại bước tự đặt ảnh trong Affinity.
Khi MCP bật lại, đăng ký bằng .library.json đi kèm; xem AGENT.md. Không cần đổi cặp Gửi/Nhận v6 cũ.
Lenovo-Ruka đang offline nên chưa chép/kiểm thử trên máy đó.
Ảnh giao diện: C:\Users\Admin\affinity-dev\ui3_shots\.


UI3.1 — KHAY HỆ THỐNG / PROMPT / ZOOM
Chạy start_manager.vbs (mở lại sẽ hiện cửa sổ đang chạy, không tạo bản thứ hai).
Bấm X mặc định thu xuống khay; bấm đúp biểu tượng để mở. Menu có Tạm dừng / gỡ model và Thoát hẳn.
Đổi cách đóng trong Cài đặt. Thoát hẳn dừng Manager, không tự giết GPU helper độc lập.
Tiến độ nổi không giành focus, có thể thu thành vòng tròn.
Kho prompt: lịch sử 500 mục, Prompt hay dùng, nhập JSON/TXT (mỗi dòng một prompt), xuất JSON.
Dữ liệu tại data\prompts.json trên máy này; không đi theo gói client ZIP.
Xem trước: cuộn để zoom tại con trỏ; Xem/pan để kéo; trong công cụ giữ Space hoặc kéo chuột giữa/phải. Vừa khung /100% để đặt lại.
Scripts v6.1 không đổi, không cần import lại. Có can nhiễu collector Affinity trong kiểm thử: xem AGENT.md; chưa kết luận watcher độc lập/Library context. Không tự khởi động lại Affinity.
Rollback v3: D:\affinity-dev\ai-manager_v3_20261108\ROLLBACK_v3.bat; đợi việc xong trước khi chạy.
