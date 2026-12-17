# Affinity AI Manager (`tod-af-ai-manager`)

Ứng dụng desktop (Windows EXE) điều phối AI cho Affinity với giao diện tiếng Việt, khay hệ thống, và **tự động cập nhật qua GitHub Releases**.

## Cài đặt lần đầu trên máy khác

1. Vào mục **[Releases](https://github.com/onepsutnatjn77/tod-af-ai-manager/releases/latest)** và tải file `AffinityAIManager_update.zip`.
2. Giải nén vào một thư mục (ví dụ `D:\AffinityAIManager\`).
3. Chạy `start_manager.vbs` (hoặc `dist\AffinityAIManager\AffinityAIManager.exe`).

## Tự động cập nhật khi có bản mới

- App tự kiểm tra bản mới trên GitHub Releases khi khởi động và định kỳ mỗi 5 phút (hoặc bấm **Kiểm tra cập nhật** trong mục *Cài đặt*).
- Khi có phiên bản mới, hộp thoại thông báo sẽ hiện lên.
- Bấm **Yes**: ứng dụng sẽ tự tải bản mới, kiểm tra toàn vẹn `SHA256`, thoát bản cũ, **tự động cài đè và xóa sạch file cũ** (giữ nguyên `config.json`, `provider_keys.json`, `data/`), rồi tự khởi động lại.

## Phát hành bản mới (dành cho tác giả)

```powershell
cd D:\affinity-dev\ai-manager
D:\affinity-dev\ai-manager-venv\Scripts\python.exe release_github.py --build --version 3.2.2 --title "Tiêu đề" --notes "Ghi chú thay đổi"
```
