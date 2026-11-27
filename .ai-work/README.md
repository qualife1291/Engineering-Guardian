# AI Work Hub

Python 3.10+ và thư viện chuẩn. Chép nguyên thư mục `.ai-work` vào repo của bạn. Các lệnh dưới đây chạy từ gốc repo. Hub chỉ nhận kết nối tại `127.0.0.1:8765`. Có thể chọn cổng chung khác bằng `AI_WORK_PORT`.

## Một cổng chung, hai cách chờ

- A chạy `listen` để theo dõi các sự kiện giao việc, nhận việc và bàn giao của cả nhóm.
- B và C dùng `claim --wait 25`. Khi chưa có việc phù hợp, hub giữ yêu cầu mở tối đa 25 giây. Khi có việc, hub trả ngay JSON gồm nội dung phiếu và mã xác nhận đã nhận. Nếu nhận `null`, adapter chờ tiếp. Một adapter chỉ nên xin việc khi phiên AI sẵn sàng xử lý.
- `listen` là tiến trình theo dõi lâu dài, ghi từng sự kiện JSON ra stdout. Nó không gọi model. Lưu trường `seq` cuối cùng nếu cần nối lại bằng `listen --after SEQ`. `claim` cấp việc; `listen` chỉ quan sát.
- Adapter tự động đầy đủ cần một cách chính thức để ứng dụng mở phiên hoặc nhận prompt rồi trả kết quả. Đây là giao diện trung lập cho ứng dụng hoặc CLI. Nếu ứng dụng chỉ có UI, dùng terminal để nhận và báo xong. Hub không tự mở Antivagity hoặc fcc-claude.

## Chạy worker tự động

Với phiên B hoặc C, chạy `python3 .ai-work/hub.py worker -- python3 /path/to/your-adapter.py` sau khi thiết lập token của vai trò. Worker đợi việc, khởi chạy adapter cục bộ do bạn chọn, rồi báo kết quả về hub trước khi nhận việc mới. Adapter nhận một đối tượng JSON trên stdin gồm `id`, `worker`, `brief` và `handoff` nếu đây là audit. Markdown trong `brief` là nội dung giao việc cho AI. Worker giữ token hub và mã nhận việc bên ngoài adapter.

Adapter trả đúng một đối tượng JSON trên stdout, ví dụ `{"outcome":"done","revision":"COMMIT_ID","report":"# Bàn giao\\nCác file đã sửa và kiểm tra đã chạy"}`. Dùng stderr cho log của adapter. Với C, trả `pass`, `fail` hoặc `blocked`. Nếu adapter thoát lỗi hoặc trả JSON sai, worker dừng và giữ phiếu để A kiểm tra trước khi giao lại. Adapter cho từng ứng dụng cần được nối riêng.

## Khởi động trên macOS, Linux hoặc Windows

Dùng Python 3.10+ và làm việc từ gốc repo. Trên macOS/Linux chạy `python3`. Trên Windows PowerShell, thay `python3` trong ví dụ bằng `py -3` hoặc `python` nếu đó là lệnh Python trên máy bạn. Chưa có kiểm thử native Windows/macOS cho gói này.

A hoặc người vận hành chạy hai lệnh sau. Giữ hub chạy trong một terminal riêng. Dừng hub bằng Ctrl+C trong terminal đã mở nó.

```bash
python3 .ai-work/hub.py init
python3 .ai-work/hub.py serve --local-credentials
```

`init` tạo cấu hình cổng và một file token cho mỗi role dưới `.ai-work/runtime/`, không in giá trị token và giữ token cũ khi chạy lại. Nếu cổng mặc định bận ngay từ lúc thiết lập, dùng `--port 18765 init` ở lần đầu. Nếu đã có cấu hình, dùng cùng `--port` cho mọi tiến trình hoặc đặt `AI_WORK_PORT` cho cả nhóm. Hub chỉ lắng nghe loopback. Các phiên phải cùng máy và cùng namespace mạng. WSL, container và máy ảo cần kiểm tra kết nối riêng.

Trong mỗi phiên, dùng token đúng vai. Ví dụ đăng ký B, thay các nhãn bằng cấu hình thực tế:

```bash
python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/b.token connect --client fcc-claude --model actual-model-label --tool Bash --tool Read
```

Đổi sang `a.token` hoặc `c.token` cho A/C. Lặp `--tool` và `--skill` để khai danh sách đang dùng. A chạy `agents` để thấy hồ sơ, lần hoạt động gần nhất và phiếu đang chạy. Dấu `recent` biểu thị có gọi hub gần đây. Phiên đang chạy adapter vẫn có thể hiển thị ít hoạt động. Model là nhãn phiên tự khai.

File token cho phép cài nhanh khi các phiên tin cậy nhau trên cùng máy. Để ngăn B/C đọc token A, dùng quyền ACL của OS hoặc inject biến môi trường riêng theo tài khoản/sandbox. Hub có thể chạy với ba biến `AI_WORK_TOKEN_A`, `AI_WORK_TOKEN_B`, `AI_WORK_TOKEN_C` qua lệnh `serve`, và client dùng `AI_WORK_TOKEN` thay cho `--token-file`. Không gửi giá trị token trong prompt, báo cáo hoặc commit.

## Một yêu cầu đi qua cả nhóm

Các lệnh trong bảng dùng tiền tố `python3 .ai-work/hub.py --token-file .ai-work/runtime/credentials/ROLE.token`. A tạo phiếu Markdown trong `.ai-work/tasks/` từ `TEMPLATE.md` và `AUDIT-TEMPLATE.md`. Hub chụp nội dung ngay lúc giao. Chỉnh file sau khi nộp không thay đổi brief đã giao.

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
| `test` | Chạy test | Lệnh, exit code, kết quả và bằng chứng |
| `c` | Audit và nghiệm thu | Đối chiếu tiêu chí, log bug, verdict cuối |
| `docs` | Soạn tài liệu | Bản thảo trong báo cáo để A duyệt |

Sau khi nâng cấp, chạy lại `init` để tạo token cho các role mới. Token cũ và SQLite được giữ. Nếu cấp quyền qua biến môi trường, thêm token riêng dạng `AI_WORK_TOKEN_RESEARCH` cho mỗi role muốn bật. `roles` liệt kê vai được hỗ trợ. `agents` chỉ liệt kê phiên đã đăng ký. Một role có thể có nhiều agent đang hoạt động. Khi so nhiều phiên cùng vai, ghim một phiếu khảo sát riêng vào từng agent như phần dưới.

Manifest JSON mô tả các stage gồm `id`, `role`, `brief` (đường dẫn Markdown tương đối với manifest), `needs` và `revision_from` với role xác minh. Hub lưu cả graph và nội dung các phiếu trong một giao dịch. Bước có nhiều phụ thuộc chỉ nhận được sau khi tất cả trả `done` hoặc `pass`. Worker nhận báo cáo của các bước trước trong `inputs` và thông tin revision cần kiểm trong `handoff`. Khi role review, test hoặc audit nhận việc, phải kiểm revision trên checkout thực tế.

Nhiều role đọc có thể làm song song. B, tester và C dùng lượt độc quyền trên checkout được hub quản lý. Khi có review/test/audit sẵn sàng cho bản bàn giao, hub giữ lượt B tiếp theo trong queue. Nếu một bước báo fail hoặc blocked, các bước phụ thuộc giữ nguyên trong queue để A xử lý. A có thể khôi phục một phiếu blocked sau khi kiểm tra tiến trình cũ, hoặc mở workflow sửa riêng khi tiêu chí không đạt. Hub điều phối và lưu kết quả; quyết định sửa tiếp vẫn thuộc về A.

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

Khi nâng cấp hub đang chạy, dừng tiến trình cũ, cập nhật file gói, giữ nguyên thư mục `.ai-work/runtime/`, chạy lại `init` và khởi động lại hub. Cấu hình, job và điểm cũ được giữ.
