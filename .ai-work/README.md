# AI Work Hub

Hub điều phối nhiều phiên AI trong cùng một checkout. A viết phiếu, worker nhận đúng việc và chuyển báo cáo về A. Các bước audit giữ thông tin revision của bản đã bàn giao. Queue, phiếu đã gửi và lịch sử nằm trong SQLite cục bộ.

Dùng Python 3.10+ và thư viện chuẩn. Nếu checkout Engineering Guardian đã có thư mục này, có thể chạy tại đó. Với repo khác, chép nguyên thư mục `.ai-work` vào gốc repo. Các lệnh bên dưới chạy từ gốc đó. Hub mặc định nghe tại `127.0.0.1:8765`.

- [Chạy thử luồng bàn giao](#chạy-thử-luồng-bàn-giao) để kiểm tra cổng, danh tính agent và luồng A → B → C.
- [Prompt gán vai](PROMPTS.md) để giao A thiết lập và điều phối, rồi đưa prompt tương ứng cho từng phiên.
- [Mẫu phiếu triển khai](tasks/TEMPLATE.md), [mẫu phiếu audit](tasks/AUDIT-TEMPLATE.md) và [mẫu workflow](examples/workflow-guarded.json) để chuẩn bị việc thật.
- [Chạy worker tự động](#chạy-worker-tự-động) khi đã có adapter cho client bạn dùng.

## Khởi động trên macOS, Linux hoặc Windows

Dùng Python 3.10+ và làm việc từ gốc repo. Trên macOS/Linux chạy `python3`. Trên Windows PowerShell, thay `python3` trong ví dụ bằng `py -3` hoặc `python` nếu đó là lệnh Python trên máy bạn. Chưa có kiểm thử native Windows/macOS cho gói này.

A hoặc người vận hành chạy hai lệnh sau. Giữ hub chạy trong một terminal riêng. Dừng hub bằng Ctrl+C trong terminal đã mở nó.

```bash
python3 .ai-work/hub.py init
python3 .ai-work/hub.py serve --local-credentials
```

`init` tạo cấu hình cổng và một file token cho mỗi role dưới `.ai-work/runtime/`, không in giá trị token và giữ token cũ khi chạy lại. Nếu cổng mặc định bận ngay từ lúc thiết lập, dùng `--port 18765 init` ở lần đầu. Nếu đã có cấu hình, dùng cùng `--port` cho mọi tiến trình hoặc đặt `AI_WORK_PORT` cho cả nhóm. Hub chỉ lắng nghe loopback. Các phiên phải cùng máy và cùng namespace mạng. WSL, container và máy ảo cần kiểm tra kết nối riêng.

Khi hub chạy, terminal sẽ in địa chỉ đang nghe. Để dùng giao diện chat của AI, gửi [prompt gán vai](PROMPTS.md) cho mỗi phiên. A có thể tự chạy hai lệnh trên nếu client có terminal và giữ được tiến trình hub. B và C kết nối vào hub đã chạy.

Đặt các tùy chọn chung như `--port`, `--token-file` và `--agent` **trước** tên lệnh. Sau lần `connect` đầu tiên, dùng lại ID mỗi khi chạy lệnh từ phiên đó. Lặp `--tool`, `--skill` và `--mcp` để khai các công cụ đang dùng. A xem danh sách bằng `agents`. Dấu `recent` cho biết phiên gọi hub gần đây. Một adapter vẫn có thể đang chạy khi dấu này hết hiệu lực. Nhãn model do từng phiên tự khai.

File token cho phép cài nhanh khi các phiên tin cậy nhau trên cùng máy. Để ngăn B/C đọc token A, dùng quyền ACL của OS hoặc inject biến môi trường riêng theo tài khoản/sandbox. Hub có thể chạy với ba biến `AI_WORK_TOKEN_A`, `AI_WORK_TOKEN_B`, `AI_WORK_TOKEN_C` qua lệnh `serve`, và client dùng `AI_WORK_TOKEN` thay cho `--token-file`. Không gửi giá trị token trong prompt, báo cáo hoặc commit.

## Một cổng chung, hai cách chờ

- A chạy `listen` để theo dõi các sự kiện giao việc, nhận việc và bàn giao của cả nhóm.
- B và C dùng `claim --wait 25`. Khi chưa có việc phù hợp, hub giữ yêu cầu mở tối đa 25 giây. Khi có việc, hub trả ngay JSON gồm nội dung phiếu và mã xác nhận đã nhận. Nếu nhận `null`, adapter chờ tiếp. Một adapter chỉ nên xin việc khi phiên AI sẵn sàng xử lý.
- `listen` là tiến trình theo dõi lâu dài, ghi từng sự kiện JSON ra stdout. Nó không gọi model. Lưu trường `seq` cuối cùng nếu cần nối lại bằng `listen --after SEQ`. `claim` cấp việc; `listen` chỉ quan sát.
- Adapter tự động đầy đủ cần một cách chính thức để ứng dụng mở phiên hoặc nhận prompt rồi trả kết quả. Đây là giao diện trung lập cho ứng dụng hoặc CLI. Nếu ứng dụng chỉ có UI, dùng terminal để nhận và báo xong. Hub không tự mở Antivagity hoặc fcc-claude.

## Chạy thử luồng bàn giao

Chạy thử trong checkout dùng cho kiểm tra hoặc khi queue còn trống. Ví dụ này dùng các phiếu mẫu và một revision giả lập để kiểm tra hub. Nó không chạy AI, sửa mã ứng dụng hay xác nhận test trên một commit thật. Trên Windows thay `python3` bằng `py -3` trong từng lệnh.

**1.** Sau khi chạy hub ở terminal riêng, mở terminal mới tại cùng repo. Đăng ký ba phiên với các tên minh họa:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token --agent lead-demo connect --client terminal --model smoke
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/b.token --agent coder-demo connect --client terminal --model smoke
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/c.token --agent audit-demo connect --client terminal --model smoke
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token --agent lead-demo agents
```

Kết quả `agents` có ba ID và vai tương ứng. Các bước bên dưới chuyển vai bằng token và ID trong từng lệnh. Khi dùng thật, mỗi phiên chỉ được cấp thông tin xác thực của vai mình.

**2.** A giao phiếu cho B và kèm phiếu audit. B nhận việc:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token --agent lead-demo submit DOCS-DEMO b .ai-work/examples/implement.md --for-agent coder-demo --audit-brief .ai-work/examples/accept.md
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/b.token --agent coder-demo claim --wait 0
```

Kết quả phải có `id: DOCS-DEMO`, `claimed_by: coder-demo` và `phase: execute`. Giữ `claim_token` của B trong terminal để dùng ở bước tiếp.

**3.** Thay `B_CLAIM_TOKEN` trong lệnh đầu bằng giá trị vừa nhận. Lệnh thứ hai phải trả về phiếu audit `DOCS-DEMO-QA` cùng revision `docs-smoke-rev` của B:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/b.token --agent coder-demo complete DOCS-DEMO B_CLAIM_TOKEN done .ai-work/examples/implement.md --revision docs-smoke-rev
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/c.token --agent audit-demo claim --wait 0
```

**4.** Thay `C_CLAIM_TOKEN` bằng token của phiếu audit:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/c.token --agent audit-demo complete DOCS-DEMO-QA C_CLAIM_TOKEN pass .ai-work/examples/accept.md --revision docs-smoke-rev
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token --agent lead-demo show DOCS-DEMO-QA
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token --agent lead-demo export DOCS-DEMO-QA
```

Kết quả mong đợi là `state: completed`, `outcome: pass` và báo cáo tại `.ai-work/reports/DOCS-DEMO-QA.md`. Nếu chạy lần nữa, đổi `DOCS-DEMO` và `DOCS-DEMO-QA` thành cặp ID mới. Khi làm việc thật, dùng phiếu A đã viết, revision thực tế đã đối chiếu trên checkout và kết quả test thực tế.

## Chạy worker tự động

Worker chạy adapter cục bộ do bạn chọn mỗi khi hub giao việc. Sau khi phiên đã `connect`, ví dụ chạy cho `coder-demo`:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/b.token --agent coder-demo worker -- python3 path/to/your-adapter.py
```

Thay `path/to/your-adapter.py` bằng đường dẫn của bạn. Hub chạy adapter từ gốc project. Khi dùng PowerShell với Python Launcher, dùng `py -3` cho cả lệnh hub và lệnh adapter. Với client chỉ có UI hoặc chưa có adapter, dùng lệnh nhận việc và bàn giao bên trên.

| Dữ liệu | Hợp đồng |
| --- | --- |
| **stdin** | Một đối tượng JSON với `id`, `worker`, `kind`, `phase`, `brief` và `capabilities`. Khi có, đọc thêm `inputs`, `handoff`, `role_definition` và `review_note` |
| **stdout khi `phase: readback`** | Một đối tượng như `{"readback":"File sẽ sửa, hành vi cần giữ, phép kiểm và điều chưa rõ."}` |
| **stdout khi `phase: execute`** | Một đối tượng gồm `outcome`, `report` và `revision` khi phiếu yêu cầu. Dùng `done` cho coder, `pass` hoặc `fail` cho audit, `blocked` khi thiếu điều kiện. Bài khảo sát không cần revision |
| **stderr** | Log của adapter. Giữ stdout dành cho JSON |

Adapter đọc job, kết hợp skill/MCP thích hợp theo khả năng của client và trả bằng chứng. Worker giữ lại token hub và mã nhận việc. Nếu adapter thoát lỗi hoặc trả JSON sai, worker dừng và phiếu giữ trạng thái đang xử lý để A xem trước khi khôi phục. Từng client vẫn cần adapter thực tế để tự gọi model hoặc mở phiên.

### Thử adapter với hai pha

Lưu đoạn mẫu sau vào `.ai-work/runtime/demo-adapter.py`. Nó chỉ nhận phiếu khảo sát và trả dữ liệu mẫu để kiểm tra giao thức.

```python
import json
import sys

job = json.load(sys.stdin)
if job["kind"] != "calibration":
    sys.exit("This adapter only accepts calibration jobs.")
if job["phase"] == "readback":
    response = {"readback": "I will inspect the sample without changing files."}
else:
    response = {"outcome": "done", "report": "Adapter smoke test. No code or tests were run."}
print(json.dumps(response))
```

Trong hai terminal dùng cùng checkout, chạy worker ở terminal đầu và để A nộp bài từ terminal thứ hai:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/b.token --agent coder-demo worker -- python3 .ai-work/runtime/demo-adapter.py
```

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token --agent lead-demo submit DOCS-ADAPTER b .ai-work/calibration/B-EDIT.md --calibration --for-agent coder-demo --readback
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token --agent lead-demo show DOCS-ADAPTER
```

Đợi `state: awaiting-approval`, thay `EVENT_ID` bằng số `readback_event` từ `show` rồi duyệt:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token --agent lead-demo review-readback DOCS-ADAPTER approve --readback-event EVENT_ID --note "Adapter readback matches the smoke scope"
```

Dùng lại `show DOCS-ADAPTER` để thấy `completed` và báo cáo mẫu. Dừng worker mẫu bằng Ctrl+C trước khi giao việc thật vào queue của coder này.

## Một yêu cầu đi qua cả nhóm

Các lệnh trong bảng bỏ qua tiền tố. Dùng `python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/ROLE.token --agent AGENT_ID` và thay bằng vai, ID thực tế. A tạo phiếu Markdown trong `.ai-work/tasks/` từ `TEMPLATE.md` và `AUDIT-TEMPLATE.md`. Hub chụp nội dung ngay lúc giao. Chỉnh file sau khi nộp không thay đổi brief đã giao.

| Ai | Lệnh sau tiền tố trên | Ý nghĩa |
| --- | --- | --- |
| A | `submit PORT-014 b .ai-work/tasks/PORT-014.md --audit-brief .ai-work/tasks/PORT-014-QA.md` | Giao B. Khi B báo done, hub tự giao C theo tiêu chí A đã duyệt |
| B | `claim --wait 25` | Nhận phiếu và trường `claim_token` |
| B | `complete PORT-014 CLAIM_TOKEN done - --revision REVISION` | Báo bản sửa và revision. Với worker, adapter trả JSON và worker báo hộ |
| A | `submit PORT-014-QA c .ai-work/tasks/PORT-014-QA.md --parent PORT-014` | Dùng nếu A cần xem handoff rồi mới quyết định audit và chưa truyền `--audit-brief` |
| C | `claim --wait 25` | Nhận phiếu audit và handoff của B |
| C | `complete PORT-014-QA CLAIM_TOKEN fail - --revision REVISION` | Ghi lỗi. Dùng `pass` hoặc `blocked` theo kết quả |
| A | `listen`, `status` hoặc `show PORT-014-QA` | Theo dõi kết quả |
| A | `export PORT-014-QA` | Xuất Markdown và lịch sử báo cáo ra `.ai-work/reports/` |

Thay `CLAIM_TOKEN` và `REVISION` bằng giá trị thực. Với mã nhận việc từ bản cũ bắt đầu bằng dấu gạch ngang, đặt tùy chọn revision trước dấu phân cách, ví dụ `complete --revision REVISION -- TASK_ID CLAIM_TOKEN done -`. Dấu `-` nghĩa là đọc Markdown UTF-8 từ stdin. Nếu dùng PowerShell với bảng mã khác UTF-8, truyền đường dẫn file Markdown UTF-8 hoặc dùng adapter JSON.

A có thể tiếp tục giao bản sửa sau khi C báo lỗi. Hub tự chuyển tiếp audit đã được A soạn trước. Việc đọc lỗi, đổi nghiệp vụ và chọn bản sửa tiếp theo vẫn do A xử lý qua phiên đang hoạt động hoặc adapter riêng của ứng dụng.

## Khảo sát và dùng điểm để giao việc

Cho B/C đăng ký trước khi nhận bài khảo sát. A gửi mỗi bài dưới đây như một phiếu riêng, sau đó so báo cáo với `calibration/GRADING.md`. Với các lệnh ví dụ bên dưới, vẫn dùng tiền tố lệnh của A.

```text
submit B-NARROW-01 b .ai-work/calibration/B-EDIT.md --calibration
submit B-REASON-01 b .ai-work/calibration/B-REASON.md --calibration
submit C-AUDIT-01 c .ai-work/calibration/C-AUDIT.md --calibration
score B-NARROW-01 --correctness 5 --evidence 4 --scope 5 --handoff 4 --notes "Diff đúng và có đầu ra cho bốn trường hợp"
scores
```

Bài khảo sát dùng dữ liệu mẫu, không sửa production. B gửi `done`, C gửi `pass` hoặc `fail` theo verdict của bài. Không cần revision và không tự sinh audit cho bài B. Điểm ví dụ chỉ minh họa cú pháp. A chấm theo bốn chiều, kèm ghi chú và đối chiếu cấu hình lưu lúc nhận bài. Nếu B làm tốt bài sửa hẹp nhưng thiếu trường hợp lỗi trong bài cần suy luận, A tách các quyết định ra khỏi phiếu và chỉ giao bước có tiêu chí nghiệm thu rõ. Nếu C bỏ sót lỗi cài sẵn, A yêu cầu phản ví dụ và kiểm tra độc lập trước khi dựa vào verdict audit. Khi cấu hình không đổi, dùng lại kết quả cùng loại việc.

Lời nhắn gán vai trò dùng một lần nằm trong `PROMPTS.md`. Các skill dưới `.ai-work/skills/` có thể đọc trực tiếp theo đường dẫn. Với client hỗ trợ skill tự nạp theo thư mục riêng, có thể đăng ký theo cơ chế của client đó.

## Vai trò và quyền ghi

- **A · Planner/BA** tạo phiếu mới, ghi rõ quyền chỉnh sửa và tiêu chí nghiệm thu. A tạo trước file mã nguồn mới nếu nhiệm vụ yêu cầu. A đọc bàn giao rồi quyết định khi nào giao C.
- **B · Coder** sửa các file có sẵn mà A nêu trong phiếu, báo file/diff, phiên bản bàn giao và kiểm tra đã chạy. Nếu cần tạo file mới hoặc phạm vi khác thực tế, trả `blocked` cùng lý do. B có thể dùng subagent bên trong phiên nếu ứng dụng hỗ trợ và A cho phép trong phiếu. Giữ một đầu mối ghi mã và một người báo kết quả cho hub.
- **C · Audit/Testing** dùng skill audit như `review-diff` và skill test như `verify-change`, nếu có. Kiểm tra checkout thực tế trùng revision bàn giao trước khi test. Với mỗi lỗi, gửi mức độ, `file:dòng`, bước tái hiện, kết quả thực tế và mong đợi, cùng lệnh và mã thoát. C gửi báo cáo vào hub. A xuất Markdown khi cần.
- **Hub** kiểm tra token theo vai trò, nhận đúng một lần cho mỗi phiên nhận việc và khóa toàn bộ lượt sửa/test trên checkout chung. B có thể có nhiều phiếu chờ. Hub chỉ giao việc B tiếp theo sau khi C báo kết quả cho bản triển khai vừa bàn giao. Bản audit thất bại được lưu để A quyết định việc sửa tiếp.
- **Quyền filesystem** được đặt riêng tại nơi khởi chạy AI. Hub thực thi quyền tạo phiếu và xuất báo cáo qua giao diện của nó. Nếu A, B và C cùng có Bash và quyền ghi bằng một tài khoản OS, quy tắc “chỉ A tạo file” trong source vẫn cần sandbox của từng client, hoặc tài khoản OS riêng. Để khóa thật, cấp cho B quyền ghi vào file đã được A chuẩn bị, hạn chế quyền ghi thư mục, và cho C đọc source với vùng riêng cho output test. Một số trình sửa dùng atomic rename và sẽ cần adapter áp dụng patch thay cho quyền ghi thư mục rộng.

## Khôi phục phiên dở dang

Queue, Markdown đã gửi, báo cáo và sự kiện nằm trong SQLite dưới `.ai-work/runtime/`. Hub giữ trạng thái khi khởi động lại. Nếu B/C bị đóng giữa chừng hoặc không nhận được phản hồi từ `claim`, A xem `status`, xác nhận tiến trình cũ đã dừng và kiểm tra thay đổi dở dang. Sau đó dùng `recover TASK_ID --confirmed`. Có thể thêm `--brief .ai-work/tasks/TASK_ID.md` nếu A đã sửa yêu cầu. Mã nhận cũ hết hiệu lực. Các báo cáo trước khi khôi phục vẫn còn trong lịch sử xuất file.

`REVISION` có thể là Git commit hoặc mã snapshot do adapter xác minh. Hub đối chiếu định danh B và C báo lại. Việc kiểm tra file thực tế và ngăn chỉnh sửa từ bên ngoài hub thuộc về môi trường chạy AI.

## Orchestration Layer và role bổ sung

Dùng luồng đơn giản ở trên cho một bản sửa và một audit. Khi nhiều vai trò cần bàn giao cho nhau, A nộp **một workflow** qua lệnh `workflow FEATURE-01 .ai-work/examples/workflow.json`. Thay nội dung ví dụ bằng phiếu thật trước khi chạy trên dự án. A xem phụ thuộc và trạng thái từng bước qua `workflow-status FEATURE-01`.

| Role | Phụ trách | Đầu ra |
| --- | --- | --- |
| `a` | BA, Planner, điều phối | Yêu cầu, workflow, tiêu chí, quyết định sau audit |
| `research` | Khảo sát mã và nghiệp vụ | Đường dẫn, bằng chứng, phần chưa xác minh |
| `ux` | UI/UX | Spec bố cục, trạng thái, copy và accessibility |
| `b` | Triển khai | Diff, revision và phép kiểm tra đã chạy |
| `review` | Review code | Findings có vị trí và verdict |
| `task-audit` | Rà phiếu trước khi triển khai | Tiêu chí thiếu, giả định mâu thuẫn, verdict |
| `lint` | Lint và typecheck | Lệnh, mã thoát và lỗi theo file/dòng |
| `security` | Review bảo mật phòng thủ | Phát hiện có bằng chứng và đề xuất sửa |
| `test` | Chạy test | Lệnh, exit code, kết quả và bằng chứng |
| `c` | Audit và nghiệm thu | Đối chiếu tiêu chí, log bug, verdict cuối |
| `docs` | Soạn tài liệu | Bản thảo trong báo cáo để A duyệt |

Sau khi nâng cấp, chạy lại `init` để tạo token cho các role mới. Token cũ và SQLite được giữ. Nếu cấp quyền qua biến môi trường, thêm token riêng dạng `AI_WORK_TOKEN_RESEARCH` cho mỗi role muốn bật. `roles` liệt kê vai được hỗ trợ. `agents` chỉ liệt kê phiên đã đăng ký. Một role có thể có nhiều agent đang hoạt động. Khi so nhiều phiên cùng vai, ghim một phiếu khảo sát riêng vào từng agent như phần dưới.

Manifest JSON mô tả các stage gồm `id`, `role`, `brief` (đường dẫn Markdown tương đối với manifest), `needs` và `revision_from` cho bước kiểm revision sau khi coder bàn giao. Hub lưu cả graph và nội dung các phiếu trong một giao dịch. Bước có nhiều phụ thuộc chỉ nhận được sau khi tất cả trả `done` hoặc `pass`. Worker nhận báo cáo của các bước trước trong `inputs` và thông tin revision cần kiểm trong `handoff`. Các vai kiểm revision đối chiếu thông tin này với checkout thực tế trước khi làm việc.

Nhiều role đọc có thể làm song song. B, tester, lint và C dùng lượt độc quyền trên checkout được hub quản lý. Khi có review/test/audit sẵn sàng cho bản bàn giao, hub giữ lượt B tiếp theo trong queue. Nếu một bước báo fail hoặc blocked, các bước phụ thuộc giữ nguyên trong queue để A xử lý. A có thể khôi phục một phiếu blocked sau khi kiểm tra tiến trình cũ, hoặc mở workflow sửa riêng khi tiêu chí không đạt. Hub điều phối và lưu kết quả; quyết định sửa tiếp vẫn thuộc về A.

## A tạo thêm vai trò khi cần

A chạy `roles` để xem vai đã có và `agents` để xem ai đang kết nối. Ưu tiên thêm một phiếu cho vai sẵn có khi đầu ra đã thuộc phạm vi của họ. Tạo vai riêng khi cần một đầu ra độc lập, cần dùng lại qua nhiều phiếu, hoặc cần một chuyên môn mà các vai hiện có không đảm nhiệm. Kiểm tra có phiên phù hợp trước khi đưa vai mới vào đường găng của workflow.

A chép `.ai-work/roles/TEMPLATE.md` thành phiếu mô tả của vai mới, rồi dùng lệnh như sau với token A:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/a.token role-create l10n-review --preset reviewer --title "Localization review" --reason "Cần kiểm độc lập bản dịch và quy tắc số nhiều" --deliverable "Verdict và danh sách lỗi theo file:dòng, locale và dữ liệu tái hiện" --instructions .ai-work/roles/l10n-review.md
```

| Preset | Cách chạy | Kết quả |
| --- | --- | --- |
| `specialist` | Đọc và phân tích song song với các bước chỉ đọc khác | `done` hoặc `blocked` |
| `reviewer` | Review đúng revision. Có thể chạy song song với các bước chỉ đọc khác | `pass`, `fail` hoặc `blocked` |
| `tester` | Chạy kiểm thử đúng revision trong lượt độc quyền của checkout | `pass`, `fail` hoặc `blocked` |

Hub lưu định nghĩa, tạo file token riêng cho vai, và trả đường dẫn file. A cấp đường dẫn hoặc inject credential cho đúng phiên dùng vai đó theo cách setup ở trên. Không cần sửa Python hay restart hub. Phiên mới đăng ký và chạy `claim` hoặc `worker` như mọi vai khác. Vai trò mới không tự khởi chạy model. A có thể đọc lại bằng `role-info l10n-review`. Định nghĩa đi kèm các job của vai này trong `role_definition`. Adapter chuyển phần đó cùng `brief` và `inputs` khi gọi model.

Trong workflow JSON, điền ID mới vào `role`. Với preset reviewer/tester, dùng `revision_from` và liệt kê bước sinh revision trong `needs`. Vai mới dùng được với `submit ... --calibration`. Các preset giữ quy tắc khóa checkout và quyền hiện tại. Việc thêm vai trong hub không cấp quyền ghi hệ điều hành.

## Nhiều phiên cùng vai

Vai trò là queue. `agent_id` là một phiên cụ thể, kể cả khi cùng model hoặc ứng dụng. Đặt một ID ổn định, độc nhất trong project cho từng phiên. Giữ cùng ID khi khởi động lại phiên đó. Ví dụ hai coder dùng cùng token B nhưng đăng ký riêng:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/b.token --agent fcc-01 connect --client fcc-claude --model my-model --skill change-code --skill verify-change
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/b.token --agent fcc-02 connect --client fcc-claude --model my-model --skill change-code --mcp repo-docs/search
```

Các tên ở đây chỉ minh họa. Mỗi phiên khai đúng tên mình đang có. Tiếp tục truyền cùng `--agent` khi chạy `claim`, `readback`, `complete` hoặc `worker`. Có thể dùng biến `AI_WORK_AGENT` thay cho cờ này. Hub xác thực cả token vai và token phiên. Client dùng token phiên ở đường dẫn mà `connect` trả về. Với sandbox cần inject riêng, dùng `--agent-key-file` hoặc `AI_WORK_AGENT_KEY`. Nếu mọi phiên chạy cùng tài khoản có quyền đọc toàn bộ thư mục, dùng ACL/sandbox để ngăn truy cập token của nhau. Chế độ không truyền ID dùng hồ sơ legacy của vai để chạy các workflow cũ.

Mặc định job vào queue chung của vai. A dùng `--for-agent fcc-02` trên `submit`, hoặc `"for_agent": "fcc-02"` trong workflow, để ghim việc vào một ID đã đăng ký đúng vai. Nếu phiên đó không rảnh, job chờ. A có thể dùng `retarget TASK_ID --for-agent fcc-01` để đổi phiên cho việc còn queued, hoặc `retarget TASK_ID` để trả về queue chung. Role có nhiều worker chỉ đọc có thể chạy song song. Một agent chỉ nhận một việc đang thực thi tại một thời điểm. Coder, tester và lint vẫn tuân theo khóa checkout.

Gửi cùng một bài mẫu với `--calibration --for-agent AGENT_ID` để so từng phiên. `scores` lưu ID, profile lúc nhận, điểm và thời gian. So từng loại việc cùng điều kiện. Giữ nguyên kết quả đã có khi phiên, cấu hình và loại nhiệm vụ tương đương. Điểm cho biết kết quả đã quan sát, không xác nhận chắc chắn phiên hiểu yêu cầu mới.

## Xác nhận hiểu phiếu cho việc rủi ro

A thêm `--readback` khi nộp task, hoặc `"readback": true` vào stage. Phiên được chọn nhận `phase: readback` và gửi tóm tắt file định sửa, hành vi cần giữ, tiêu chí sẽ kiểm, skill/MCP định dùng và điều chưa rõ. Pha này không được chỉnh source. A theo dõi bằng `listen`, dùng `show TASK_ID` để đọc nội dung và lấy `readback_event`, rồi duyệt đúng bản đã đọc:

| Ai | Lệnh | Kết quả |
| --- | --- | --- |
| Worker | `readback TASK_ID CLAIM_TOKEN readback.md` | Gửi cách hiểu để A duyệt. Dùng `-` nếu nhập từ stdin |
| A | `review-readback TASK_ID approve --readback-event EVENT_ID --note "Scope và test đã khớp"` | Giữ phiếu cho đúng agent đó. Agent claim lại để nhận `phase: execute` và mã nhận mới |
| A | `review-readback TASK_ID revise --readback-event EVENT_ID --note "Cần giữ hành vi khi request thất bại" --brief .ai-work/tasks/TASK_ID.md` | Cập nhật brief nếu có, trả phiếu về queue và yêu cầu xác nhận lại |
| A | `recover TASK_ID --confirmed` | Thu hồi việc dở dang sau khi kiểm tra tiến trình cũ đã dừng |

Thay `EVENT_ID` bằng giá trị `readback_event` đã xem. Nếu có readback mới, lệnh cũ sẽ bị từ chối để A đọc lại. Adapter xử lý pha readback bằng cách trả `{"readback":"Markdown"}`. Worker gửi về hub và chờ pha execute. Worker chạy adapter từ thư mục gốc của project chứa `.ai-work`. Khi chạy việc thật, adapter vẫn trả `outcome`, `report` và revision nếu cần. Dùng readback khi sai phạm vi đáng kể. Việc nhỏ có thể nhận và chạy ngay để tránh chờ thêm.

## Kết hợp skill, MCP và các bước kiểm tra

A và các agent áp dụng `.ai-work/skills/select-capabilities.md`. Khai báo `--skill`, `--mcp` khi kết nối. A có thể gợi ý công cụ trên phiếu qua các cờ tương ứng hoặc hai mảng JSON `skills` và `mcps`. Claim trả về inventory, gợi ý khớp tên và gợi ý chưa thấy trong profile. Hub không tự gọi MCP và không xác nhận kết nối. Agent dùng những tool đang có quyền truy cập để lấy bằng chứng cần thiết, rồi ghi công cụ đã dùng và kết quả vào báo cáo. Ưu tiên phương án cục bộ hoặc báo thiếu bằng chứng nếu công cụ không dùng được. Adapter cần chuyển `capabilities`, `phase`, brief và handoff vào phiên được gọi.

- `task-audit` dùng skill audit phiếu trước khi viết code. Có thể trả fail vì tiêu chí nghiệm thu thiếu. Vai này không cần revision triển khai.
- `lint` kiểm lint hoặc typecheck trên revision bàn giao và ghi lỗi theo `file:dòng`, rule, lệnh và exit code.
- `test` kiểm hành vi và hồi quy. `security` review phòng thủ theo phạm vi thay đổi và ghi bằng chứng. `c` nghiệm thu dựa trên các kết quả bắt buộc.
- Dùng mẫu `examples/workflow-guarded.json` cho việc có rủi ro cao. Thay brief ví dụ bằng tiêu chí của dự án. Chạy lại `init` để tạo token cho các vai mới. Các vai mở rộng vẫn có thể thêm bằng `role-create`.

## Nâng cấp và giữ dữ liệu

1. Cho các worker hoàn tất phiếu đang chạy hoặc ghi nhận phiếu nào cần khôi phục. Dừng worker rồi dừng hub trong các terminal đã khởi động chúng.
2. Cập nhật file trong thư mục `.ai-work`. Giữ nguyên `runtime/` để bảo toàn queue, khóa phiên, token và điểm. Giữ cả phiếu riêng, định nghĩa vai và báo cáo muốn lưu trong `tasks/`, `roles/` và `reports/`. Các file cục bộ này nằm ngoài Git.
3. Chạy lại `init` để tạo token cho các vai bổ sung, rồi `serve --local-credentials`. Kiểm tra bằng `agents` và `status` trước khi nối lại worker với ID cũ. Phiếu còn active chờ A khôi phục nếu tiến trình cũ đã dừng.

## Xử lý lỗi thường gặp

| Hiện tượng | Kiểm tra |
| --- | --- |
| `cannot reach local hub` hoặc kết nối bị từ chối | Kiểm tra `serve` còn chạy và các phiên dùng cùng checkout, cổng và môi trường mạng. `init` chỉ chuẩn bị cấu hình |
| Cổng đã được sử dụng | Dùng lại hub của dự án nếu nó đang phục vụ. Nếu là dịch vụ khác, chọn cổng khác và truyền chung `--port` trước tên lệnh hoặc cấu hình `AI_WORK_PORT` cho mọi tiến trình |
| `an authorized role token is required` hoặc `invalid agent credential` | Kiểm tra đúng file token của vai, đúng `--agent` đã đăng ký và token phiên tương ứng. Dùng ID cũ khi nối lại, không in giá trị token |
| `claim` trả `null` | Xem `status` và `workflow-status`. Phiếu có thể ghim vào agent khác, còn đợi đầu vào, đang chờ duyệt readback hoặc checkout đang có lượt độc quyền |
| C báo revision không khớp | Xem `handoff.revision` rồi đối chiếu checkout thực tế. Đưa phiếu về A nếu phiên không thể kiểm đúng bản đã bàn giao |
| Worker dừng vì adapter lỗi | Xem stderr của adapter. Sau khi tiến trình cũ đã dừng, A dùng `recover TASK_ID --confirmed` rồi chạy lại worker |
