# PassageFind: chạy thử và giải thích khi phỏng vấn

## Chạy trên máy của bạn

1. Giải nén ZIP. Mở Terminal tại thư mục `passagefind`.
2. Chạy `bash run.sh` (cần Python 3.11 trở lên).
3. Đợi cài thư viện và tải model lần đầu. Mở `http://127.0.0.1:8000`.
4. Nhìn nhãn góc trên: **SEMANTIC SEARCH** là tìm kiếm bằng embedding chạy local.
5. Muốn tắt server, quay lại Terminal và nhấn Control+C.

Gói tải có giao diện đã build sẵn. Không cần cài Node nếu bạn chỉ chạy thử.

## Kịch bản demo

- Add a document → tải `samples/team-handbook-v1.txt`, đặt tên Team handbook.
- Hỏi `How far ahead should I ask for time off?` → xem nguồn có 14 days, v1, page 1.
- Chọn Update → tải `samples/team-handbook-v2.txt` → hỏi lại → 7 days, v2.
- History → vẫn có hai phiên bản, nhưng tìm kiếm chỉ dùng bản hiện hành.
- Add lại v2 → hệ thống báo Duplicate, không tăng số tài liệu.
- Hỏi `What is the expense reimbursement limit?` → bản mới là 120 euros.
- Export note → tải ghi chú Markdown có câu hỏi và nguồn.
- Delete → xác nhận xoá cả tài liệu và các phiên bản.

Các con số trên là chính sách giả trong tài liệu mẫu, không phải chính sách công ty nào.

## Nói đúng về AI trong dự án

FastEmbed chạy model embedding ONNX ở máy local, biến câu hỏi và đoạn tài liệu thành vector. Chương trình so sánh cosine similarity để lấy đoạn gần nghĩa. Đã chạy thử model thật, không dùng vector giả cho kết quả demo.

Mặc định ở phần RESPONSE là **Source excerpts**: chương trình trả đoạn tài liệu gốc. Đây không phải câu trả lời do LLM sinh ra. Nhờ vậy bạn không cần API key, tài khoản AI hay model sinh văn bản lớn để dùng phần tìm kiếm.

Có adapter nối Ollama để sinh câu trả lời bằng LLM chạy local. Tuy nhiên phần này mới kiểm tra xử lý phản hồi và citation bằng test giả lập; chưa chạy model LLM thực tế end to end. Không nói với HR rằng đã hoàn thành kiểm thử chatbot LLM nếu chưa tự chạy tiếp phần đó.

## Hai quyết định kỹ thuật có thể giải thích

### 1. Không trả nguồn lỗi thời

Vấn đề: nếu chỉ thêm bản mới vào index, cả 14 days và 7 days có thể cùng được lấy ra.

Giải pháp: `documents.current_version` là bản hiện hành. SQL ở `Store.active_chunks()` chỉ JOIN chunks có đúng version đó. ID của mỗi chunk có phiên bản, ví dụ `doc-id:v2:c0`. Bộ nhớ đệm vector không tự chọn tài liệu; nó chỉ nhận ID của các chunk hiện hành do SQLite trả về.

Nơi chỉ code: `backend/store.py` → `ingest()` và `active_chunks()`; `backend/retrieval.py` → `Retriever.search()`.

### 2. Không thêm trùng khi nhập lại

Vấn đề: người dùng bấm hai lần hoặc không nhận được phản hồi nên tải lại cùng tài liệu.

Giải pháp: chuẩn hoá Unicode và khoảng trắng, tính SHA-256 nội dung. Trong transaction `BEGIN IMMEDIATE`, kiểm tra hash trước khi ghi. Hai lần nhập đồng thời được tuần tự hoá; chỉ một lần tạo tài liệu. Với bản cập nhật, `expected_version` giúp phát hiện người dùng đang sửa một phiên bản đã cũ. Tải lại đúng nội dung bản hiện hành thì trả unchanged.

Nơi chỉ code: `backend/store.py` → `canonical()` và `ingest()`; `tests/test_app.py` → test duplicate, stale writer và concurrent ingestion.

## Phần bạn nên tự làm trước khi phỏng vấn

Chạy kịch bản demo, đọc ba file Python backend, đổi nội dung tài liệu mẫu rồi xem kết quả khác thế nào. Thử một câu hỏi không có trong tài liệu và kiểm tra chất lượng tìm kiếm. Việc bạn thực sự chạy, hiểu và chỉnh phần nào mới là ví dụ phù hợp để kể dưới dạng kinh nghiệm cá nhân.

Bản demo được phát triển với sự hỗ trợ đáng kể từ AI. Không nên nhận toàn bộ quá trình triển khai là do tự viết độc lập.
