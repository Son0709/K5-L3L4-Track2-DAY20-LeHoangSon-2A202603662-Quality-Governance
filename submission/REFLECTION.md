# Phản tư kỹ thuật

| Nội dung | Ghi nhận |
|---|---|
| Một quyết định kỹ thuật đã đổi sau phép kiểm. Ghi tên phép kiểm và thay đổi. | Sau phép kiểm quality gate CP2, tiêu đề SQL `-- Q01: ...` làm parser không nhận diện đúng rule; tôi sửa tiêu đề trong quality.sql thành -- Q01 đứng một mình để khớp regex của harness. Sau phép kiểm miền giá trị Q04, tôi sửa tập trạng thái hợp lệ để loại giá trị sai và khớp enum của hợp đồng. |
| Một giới hạn còn lại và tình huống ảnh hưởng đến kết quả. | Detector PII đạt 78 TP, 0 FP, 0 FN trên fixture hiện có, nhưng đây không phải bằng chứng bao phủ mọi cách viết số điện thoại/email hoặc dữ liệu thật. Khi dữ liệu có định dạng mới, viết tắt hay cố tình né detector, PII có thể lọt qua; vì vậy vẫn cần nhãn hợp đồng, phân quyền tối thiểu, che dữ liệu và kiểm tra định kỳ trên mẫu mới. |
| Mức dùng AI theo RULES, công cụ và phần đã dùng nếu có, cùng cách tự kiểm. | Tôi đã dùng ChatGPT để giải thích yêu cầu, rà soát logic và hỗ trợ diễn đạt báo cáo/phản tư; tôi tự kiểm tra số liệu bằng cách đối chiếu các tệp `results/`, `order_events.jsonl`, `payments_ledger.csv`, `ownership.yaml` và `LEGAL_NOTES.md`, rồi chạy các lệnh `run.py check CPn` và `run.py all`. Phần kết luận/đề xuất trong báo cáo là quyết định của tôi và tôi chịu trách nhiệm kiểm chứng trước khi nộp. |
