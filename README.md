# Báo cáo dự án: Chatbot hỏi đáp pháp luật lao động Việt Nam

Chatbot dùng kỹ thuật RAG (truy xuất tài liệu rồi mới sinh câu trả lời) để tra cứu quy định hợp đồng lao động. Câu trả lời bám văn bản đã nạp, có trích điều luật, và viết bằng tiếng Việt.

## 1. Mục tiêu

Giúp người lao động và doanh nghiệp hỏi một tình huống cụ thể rồi nhận lại quy định tương ứng, thay vì tự tìm trong cả bộ luật.

Hệ thống chỉ được trả lời từ tài liệu đã nạp. Mỗi câu trả lời phải nêu điều, khoản hoặc văn bản nguồn. Câu nằm ngoài kho tài liệu thì từ chối, không bịa số ngày, mức lương hay mức phạt.

## 2. Phạm vi

- Hỏi đáp trên Văn bản hợp nhất Bộ luật Lao động (18/VBHN-VPQH, 12/02/2026).
- Tra cứu toàn văn từng Điều qua mục lục, không qua mô hình sinh.
- Trả lời theo vai người hỏi: người lao động, doanh nghiệp, hoặc trung lập.
- Tìm kiếm lai: vector và từ khóa, gộp bằng Reciprocal Rank Fusion; hiểu câu gõ không dấu, viết tắt và câu hỏi nối tiếp.
- Giao diện chat nhiều phiên, kèm nguồn trích dẫn. API có lọc theo loại văn bản và năm (giao diện chưa có ô lọc).

## 3. Người dùng

| Vai | Việc cần làm | Hệ thống hỗ trợ thêm |
|---|---|---|
| Người lao động | Tra quyền, thời hạn báo trước, lương, nghỉ phép; biết làm gì khi bị vi phạm | Khung "Nếu quyền lợi của bạn bị vi phạm": công đoàn, Thanh tra lao động, hòa giải viên, Hội đồng trọng tài, Tòa án, thời hiệu |
| Doanh nghiệp, nhân sự | Kiểm tra nghĩa vụ, thủ tục đúng luật, rủi ro nếu làm sai | Khung thủ tục kỷ luật, nội dung nội quy, chấm dứt hợp đồng |
| Chung | Hỏi không nêu mình là bên nào | Câu trả lời trung lập, nêu quyền và nghĩa vụ của cả hai bên |

Mỗi cuộc hỏi đáp giữ một vai từ câu đầu đến hết; muốn đổi vai thì mở cuộc mới. Các khung hỗ trợ là nội dung cố định, không do AI viết, và mỗi dòng đã được kiểm tra với nguyên văn Điều luật.

Câu trả lời là tra cứu, không thay tư vấn pháp lý.

## 4. Cách hệ thống trả lời

1. **Chuẩn hóa câu hỏi.** Viết tắt được mở rộng (NLĐ, HĐLĐ, BHXH, ko, đc). Câu gõ không dấu được thêm dấu dựa trên chính văn bản luật ("nguoi lao dong" thành "người lao động").
2. **Tra cứu Điều.** Câu chỉ hỏi "Điều 35 nói gì?" (kể cả "dieu 35 noi gi") trả nguyên văn Điều từ mục lục, không gọi mô hình sinh.
3. **Bộ nhớ đệm.** Câu hỏi lượt đầu đã trả lời trước đó (cùng vai, cùng chỉ mục, cùng mô hình) được trả lại ngay.
4. **Tìm kiếm.** Qdrant tìm các đoạn gần nghĩa, BM25 tìm các đoạn trùng từ khóa, hai danh sách gộp bằng RRF (`k = 60`). Nếu không đoạn nào đạt cosine 0,45 (`VECTOR_MIN_SCORE`), hệ thống từ chối ngay mà không gọi mô hình sinh.
5. **Câu hỏi nối tiếp.** Ở lượt sau, hệ thống tìm bằng cả câu hiện tại và câu trước ghép với câu hiện tại, rồi gộp kết quả. Câu ghép phải đạt ngưỡng cao hơn (0,58) để câu lạc đề không lọt qua nhờ chữ của câu trước.
6. **Bổ sung theo vai.** Tùy chủ đề câu hỏi (tranh chấp, kỷ luật, nội quy, chấm dứt hợp đồng), hệ thống thêm tối đa 3 Điều liên quan vào ngữ cảnh. Chủ đề được nhận bằng từ khóa cộng so sánh với 60 câu mẫu.
7. **Sinh câu trả lời.** Prompt yêu cầu ba phần (quy định áp dụng, căn cứ pháp lý, lưu ý thực tiễn), nêu đúng số liệu trong tài liệu và đánh dấu nguồn `[1]`, `[2]`. Đầu ra giới hạn 900 token và 90 giây; khi đang stream mà câu trả lời lặp lại chính nó thì dừng.
8. **Hiển thị.** Giao diện hiện câu trả lời, thẻ nguồn (bấm để mở toàn văn Điều) và khung hỗ trợ theo vai. Câu từ chối không hiện nguồn.

## 5. Công nghệ và cấu hình

| Lớp | Công nghệ |
|---|---|
| Giao diện | Next.js 14, TypeScript, Tailwind |
| API | FastAPI, LangChain |
| Mô hình sinh | Local: Ollama `qwen2.5:3b` (khai báo trong `.env`). Cloud: Gemini `gemini-3.8-flash` |
| Vector | Qdrant file trên đĩa, hoặc Qdrant Cloud khi có `QDRANT_URL` |
| Từ khóa | BM25 ghi ra file pickle; ở chế độ cloud dựng trong RAM lúc khởi động |

Có hai cấu hình tìm kiếm:

| | Mặc định trong code | Cấu hình đã đánh giá (khuyên dùng) |
|---|---|---|
| Embedding | `keepitreal/vietnamese-sbert` | `AITeamVN/Vietnamese_Embedding` |
| Từ khóa | BM25 từ đơn | BM25 thêm cặp từ (`BM25_BIGRAMS=true`) |
| Số đoạn đưa vào prompt | 5 | 8 (`TOP_K=8`) |
| Chỉ mục | `backend/storage/` | dựng sẵn trong gói `build/hf-space` |

Mọi số liệu ở mục 8 đo trên cấu hình khuyên dùng. Đổi embedding thì phải dựng lại chỉ mục, vì vector của hai mô hình không dùng chung được.

Trên máy dev, Ollama chạy mô hình trên GPU (RTX 4050, 6 GB) với ngữ cảnh 4096 token và giữ mô hình trong bộ nhớ 30 phút. Khi backend khởi động, mô hình và các bộ nhớ đệm được nạp sẵn ở luồng nền (khoảng 1 phút); `/api/v1/health` báo `ready` khi xong.

## 6. Dữ liệu

Một file: 18-vbhn-vpqh.pdf, bản scan 86 trang Văn bản hợp nhất Bộ luật Lao động. Chữ được OCR một lần (Tesseract, 300 dpi), lưu theo từng trang, rồi cắt lại theo Điều. Tái lập chỉ mục không cần OCR lại: `backend/scripts/reindex_from_ocr.py`.

Kết quả chỉ mục: **596 đoạn**, gồm 216 Điều theo đúng thứ tự và 6 đoạn ghi chú. Mỗi đoạn mang metadata nguồn, loại văn bản, năm, số Điều và tiêu đề Điều. Mục lục 17 chương được dựng lại từ chính các đoạn này.

OCR trên Windows cần Tesseract và Poppler.

## 7. Chức năng đã có

**Hỏi đáp**
- Hỏi đáp tiếng Việt, trả lời ba phần, trích nguồn `[n]`; bấm chip nguồn để tới thẻ nguồn.
- Ba vai người hỏi, khóa theo cuộc hỏi đáp; câu hỏi gợi ý riêng cho từng vai.
- Khung hỗ trợ cố định theo vai và chủ đề.
- Hiểu câu không dấu, viết tắt, câu hỏi nối tiếp.
- Từ chối không gọi mô hình khi không có đoạn nào đủ gần, kể cả câu lạc đề ở lượt sau.

**Tra cứu**
- Mục lục theo chương: tìm theo số hoặc từ khóa, lọc theo đối tượng.
- Xem toàn văn Điều; "Điều N" trong văn bản là link mở Điều đó.
- "Điều N nói gì?" trả nguyên văn, không qua mô hình sinh.

**Vận hành**
- Nhiều phiên chat, lưu trong `localStorage` của trình duyệt.
- Upload PDF, DOCX, TXT và ảnh trên máy dev; PDF scan đi qua OCR. Tắt trên bản public.
- Giới hạn câu hỏi 2.000 ký tự và lịch sử 20 tin nhắn; tối đa 10 câu hỏi mỗi phút cho mỗi IP; lỗi trả về client là thông báo chung.
- Giới hạn đầu ra, chặn vòng lặp, nạp sẵn mô hình, bộ nhớ đệm câu trả lời.
- Cảnh báo trên giao diện public: câu hỏi được xử lý qua dịch vụ AI bên ngoài.

## 8. Kết quả đánh giá

### Bộ câu hỏi

| Bộ | Nội dung | Script |
|---|---|---|
| Golden 100 câu | 25 dễ, 30 trung bình, 25 khó, 20 ngoài phạm vi; 25 câu giữ riêng làm tập kiểm tra | `eval_rag.py` |
| Theo vai, 27 câu | 10 người lao động, 12 doanh nghiệp, 5 câu chung | `eval_rag.py --golden persona_set.json` |
| Định tuyến | 80 câu gán chủ đề (60 dev, 20 kiểm tra) và 20 câu tra cứu Điều | `eval_routing.py` |
| Nhiều lượt | 15 câu nối tiếp, 5 câu đổi chủ đề, 8 câu lạc đề ở lượt 2 | `eval_multiturn.py` |
| Cách hỏi khác | 80 câu golden viết lại: không dấu, viết tắt, kiểu chat | `eval_robustness.py` |
| Độ trễ | 12 câu qua kênh stream như giao diện | `eval_latency.py` |

### Kết quả hiện tại

| Hạng mục | Kết quả |
|---|---|
| Sinh câu trả lời, golden 100 câu | **81/100** (dev 63/75, kiểm tra 18/25) |
| Dễ / trung bình / khó | 24/25, 22/30, 15/25 |
| Từ chối đúng, 20 câu ngoài phạm vi | 20/20 |
| Truy xuất, 80 câu trong phạm vi | 74/80 tìm đủ Điều cần, MRR 0,96 |
| Câu không dấu / viết tắt / kiểu chat | 80/80 · 49/49 · 80/80 |
| Câu nối tiếp tìm đúng Điều | 13/15 |
| Câu lạc đề ở lượt 2 bị từ chối | 8/8 |
| Nhận chủ đề (tập kiểm tra) | tranh chấp 0,86 / 0,86, chấm dứt hợp đồng 0,75 / 0,75 (độ chính xác / độ phủ) |
| Test backend / kiểm thử giao diện | 84/84 · 25/25 |

### Tốc độ

| Hạng mục | Kết quả |
|---|---|
| Golden: trung vị / 95% câu / chậm nhất | 5,0 s · 10,7 s · 13 s |
| 12 câu qua stream: trung vị / 95% câu | 2,7 s · 5,7 s |
| Chữ đầu tiên hiện ra (trung vị) | 0,8 s |
| Câu hỏi lặp lại (bộ nhớ đệm) | gần như tức thì |
| Tra cứu Điều / từ chối ngoài phạm vi | 0,03 s / 0,12 s |
| Câu đầu tiên sau khi khởi động | 1,9 s (trước khi nạp sẵn: khoảng 75 s) |

### Diễn biến

| Mốc | Sinh (golden 100) | Truy xuất | Ghi chú |
|---|---|---|---|
| Chỉ mục cũ 618 đoạn (đảo trang, lẫn chú thích) | 68 | 73/80 | cách chấm cũ |
| Chỉ mục 596 đoạn sau khi OCR lại | 77 | 75/80 | cách chấm cũ |
| `vietnamese-sbert`, top 5, cách chấm mới | 77 | 62/80 tìm đủ Điều, MRR 0,83 | cách chấm mới: câu khó phải tìm đủ mọi Điều |
| AITeamVN + BM25 cặp từ, top 8 | 77 | 74/80, MRR 0,96 | câu ngoài phạm vi bị chặn ở bước tìm kiếm: 9/20 thành 19/20 |
| Prompt trung lập khi không chọn vai | 82 | 74/80 | |
| Ngữ cảnh 4096, sửa lỗi review | 80 | 74/80 | |
| Giới hạn đầu ra, chặn vòng lặp | 81 | 74/80 | câu chậm nhất 3 giờ thành 13 s |

## 9. Chạy trên máy

```bash
# Backend (cần Ollama với qwen2.5:3b tại 127.0.0.1:11434)
cd backend && python -m uvicorn app.main:app --port 8000

# Giao diện: http://localhost:3000
cd frontend && npm run dev

# Kiểm thử
cd backend && python -m pytest
cd frontend && npx tsc --noEmit && npm run lint && npm run e2e
```

Các biến cấu hình nằm trong `backend/.env.example`. Hướng dẫn API, định dạng stream và cấu hình chi tiết: `backend/README.md`.

## 10. Hạn chế và việc còn mở

- **Từ chối nhầm câu tình huống cụ thể.** Ví dụ "Tôi bị phạt 500 nghìn vì đi muộn…" bị từ chối dù Điều 127 xếp đầu, vì cosine 0,398 thấp hơn ngưỡng 0,45. Cách hỏi chung hơn thì qua được.
- **Chất lượng mô hình nhỏ.** `qwen2.5:3b` vẫn có lúc thêm lời khuyên không có trong tài liệu hoặc lan man. Khung hỗ trợ cố định bù phần nơi hỗ trợ và thủ tục.
- **Chỉ một văn bản.** Chưa có nghị định, thông tư hướng dẫn, nên chưa có mẫu văn bản (nội quy, quyết định kỷ luật); khung doanh nghiệp chỉ đưa danh sách nội dung bắt buộc.
- **Thiếu Điều 76–79** do bản scan thiếu trang.
- **Chưa có:** chế độ đối chiếu tình huống với điều kiện của từng Điều, metadata hiệu lực văn bản, đánh giá bằng mô hình chấm có hiệu chỉnh (cần quota Gemini).
