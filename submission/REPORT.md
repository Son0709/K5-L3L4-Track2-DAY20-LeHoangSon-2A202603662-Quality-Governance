# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng "Nguồn số liệu".

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Q01 có 32 lỗi (`HOLD`), Q02 có 8 (`HOLD`), Q03 có 9 (`QUARANTINE`), Q04 có 27 (`QUARANTINE`), Q05 có 162 (`WARN`); Q06 có 60 `bad_ids` nhưng vẫn `PASS` vì tỷ lệ đạt ngưỡng. Nếu đổi action của Q05 từ `WARN` sang `HOLD`, các lỗi Q05 sẽ nâng mức xử lý lên chặn; Q06 vẫn `PASS` vì rule không FAIL. Đối soát Gold theo nhóm ngày–vùng–tiền tệ giúp phát hiện sai lệch bị bù trừ khi chỉ so tổng toàn lô. Trong `results/gate.json`, nhóm NORTH ngày 2026-12-03 lệch 460.000 so với 700.000 VND; riêng O-1042 là 240.000 so với 480.000 VND nên gate trả `HOLD / GROUP_MISMATCH`.

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Dòng Q01 có `raw_ref=order_events.jsonl#L817` ghi đơn O-00141, `source_seq=2`, số tiền 261.500 VND (`data/integration/order_events.jsonl`, dòng 817). Giá trị này đúng kiểu số nguyên, đúng miền dương và không bị Q04 gắn lỗi, nhưng sổ `payments_ledger.csv` ghi O-00141/seq 2 là 261.000 VND, lệch 500 VND. Q04 chỉ kiểm tra validity (kiểu/miền), không thể chứng minh giá trị phản ánh giao dịch thật; đó là bài toán accuracy. Hệ thống thực tế cần đối chiếu với nguồn có thẩm quyền như sổ thanh toán/settlement hoặc xác nhận giao dịch từ hệ thống thanh toán, có khóa đối chiếu và phiên bản giao dịch rõ ràng.

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

JUnit cho thấy đổi tên trong minor bị chặn bởi `BREAKING_REQUIRES_MAJOR` vì xóa `status` và thêm `order_status` đều là breaking change; major nhưng thiếu phê duyệt bị chặn bởi `MISSING_CONSUMER_APPROVAL`. Trường hợp major có phê duyệt đạt `MIGRATION_VERIFIED` và fixture migration PASS, nghĩa là alias/chuyển đổi đã được kiểm chứng. Tôi đề xuất phát hành `2.0.0`, duy trì song song `status` và `order_status` trong 30 ngày, chỉ bỏ cột cũ sau khi cả ba consumer (`revenue_dashboard`, `cancel_training_set`, `orders_agent`) xác nhận chuyển đổi. RACI theo `contracts/ownership.yaml`: `orders_owner` = A; `orders_steward` và `platform_custodian` = R; `privacy_officer` = C; các consumer là C và phải approve. Nếu triển khai S2, dùng `datacontract-cli` để kiểm tra/lint hợp đồng và chạy kiểm tra tương thích trong CI, không thay thế bước phê duyệt consumer.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Run ID của `normalize_orders` là `7924f02e-8cad-5692-bb04-7b3993fccb16`. Đường phụ thuộc được truy vết là `source.orders/status` → `bronze.order_events/after.status` → `silver.orders/status` → `serving.orders_agent/order_status`. Ở deck, coverage `2/3` chỉ xác nhận hai cạnh cuối nên tác động tới view mới là `POSSIBLE_IMPACT`, chưa đủ khẳng định toàn bộ nguồn gốc. Cần sự kiện lineage thành công (COMPLETE) có column-lineage facet ghi cạnh còn thiếu `source.orders/status` → `bronze.order_events/after.status`; `full/impact.json` có đủ cạnh, coverage `3/3` và xác nhận `CONFIRMED_IMPACT`.

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

`req-01` được ALLOW (`ALLOW_REGION`), trả một dòng O-1042 và gọi SQL một lần; `req-03` bị DENY (`REGION_DENIED`), trả rỗng và không gọi SQL (`results/audit.jsonl`, `results/access.json`). Bộ kiểm PII có TP=78, FP=0, FN=0 và `errors=[]` trong lần chạy này; điều đó không bảo đảm detector không thể bỏ sót dữ liệu ngoài tập kiểm. Nhãn `restricted` trên họ tên, email, điện thoại và số định danh tạo lớp kiểm soát hợp đồng bổ sung, để chính sách phân quyền/che dữ liệu vẫn áp dụng khi detector nhận diện sai; cần bảo vệ cả `customer_id` vì có thể liên kết với hồ sơ cá nhân. View không xuất họ tên, điện thoại, số định danh hay `customer_id`, đồng thời che email và thay PII trong `delivery_note`; tuy vậy mã đơn/email che vẫn có thể liên kết với dữ liệu khác. Theo Luật 91/2025/QH15 Điều 2 khoản 1, 11; Điều 3 khoản 2–4 và Điều 14 khoản 1, 3, dữ liệu phải được xử lý đúng mục đích, chính xác, bảo vệ và lưu trong thời gian phù hợp; Nghị định 356/2025/NĐ-CP Điều 3 khoản 1, 7, 11 xác định các dữ liệu định danh liên quan. Tôi đề xuất giữ quarantine tối đa 30 ngày để đối soát/phát lại rồi xóa an toàn khi hết mục đích; đây là chính sách vận hành đề xuất, không thay thế nghĩa vụ lưu hồ sơ vi phạm hoặc legal hold theo trường hợp áp dụng.
