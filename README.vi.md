<p align="right">
  <a href="README.md">English</a> · <strong>Tiếng Việt</strong> · <a href="README.ja.md">日本語</a>
</p>

# proveit

**Agent báo xong? Bắt nó chứng minh.**

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

`proveit` là bộ skill cho các coding agent (Claude Code, Codex, ZCode, Cursor, Antigravity, Gemini CLI và nhiều host khác). Nó chốt từng requirement bằng một ID, biến mỗi cái thành test thật trên framework của chính repo, build tới khi toàn bộ ledger exit 0 — rồi **cố tình làm hỏng code** để chứng minh từng test thật sự bắt được đúng con bug nó canh.

[Bắt đầu](#bắt-đầu) · [Ví dụ bắt test rỗng](#bắt-một-test-rỗng) · [Cách hoạt động](#cách-hoạt-động) · [Danh sách skill](#danh-sách-skill) · [Cài đặt](#cài-đặt) · [Sơ đồ kiến trúc](docs/how-it-works.vi.md)

## Bắt đầu

Cài plugin (ví dụ Claude Code; [host khác xem bên dưới](#cài-đặt)):

```bash
claude plugin marketplace add xtieume/proveit
claude plugin install proveit@proveit-marketplace
```

Sau đó trong repo của bạn:

1. Đưa agent một spec: *"viết test case cho spec.md"*.
2. Giao phần build: *"/goalrun build tính năng export, chạy tới khi xong"*.

> [!TIP]
> Trên Claude Code, mở đầu bằng `/goal` để agent tự chạy tiếp tới khi điều kiện đạt:
>
> `/goal /goalrun build tính năng export — xong khi --verify toàn ledger exit 0 và bằng chứng còn hiệu lực`
>
> Nghĩ là việc đã xong rồi? Hỏi *"cái này xong thật chưa?"* — `goalrun` kiểm lại theo ledger và chỉ rõ từng dòng còn đỏ.

## Bắt một test rỗng

Test xanh không đồng nghĩa code đã được bảo vệ. Một test chỉ kiểm tra kiểu trả về vẫn xanh ngay cả khi tính năng bị hỏng.

Dưới đây là kết quả thật từ `goalrun.py --verify` với quy tắc giảm giá 10% (`REQ-DISC-01`). Ledger cài chủ đích một lỗi (`return int(subtotal_cents * 0.9)` -> `return subtotal_cents`) rồi chạy lại bộ test:

```text
$ python3 "$GOALRUN" --run discount-demo --token "$TOKEN" --verify
REQ-DISC-01  PASS  Apply 10% discount when subtotal >= 100 — OK

1 break row(s); a check takes 0.3s–0.3s; proof ≈ 0.6s
HOLLOW REQ-DISC-01 — check still passed after break; it does not test what it claims

NOT DONE — the ledger is not proven
```

Test (`assertIsInstance(total_cents(12000), int)`) vẫn xanh trên code hỏng, nên `goalrun` đánh dấu `HOLLOW` (exit 1) và khôi phục nguyên trạng file từng byte một. Khi thay bằng `assertEqual(total_cents(12000), 10800)`:

```text
$ python3 "$GOALRUN" --run discount-demo --token "$TOKEN" --verify
REQ-DISC-01  PASS  Apply 10% discount when subtotal >= 100 — OK

1 break row(s); a check takes 0.2s–0.2s; proof ≈ 0.5s
VERIFIED REQ-DISC-01 — FAILED (failures=1)

DONE — the ledger passes and every break was caught
```

Chỉ test đỏ đúng lý do mới được tính. `--verify` bắt `HOLLOW` (vẫn pass khi đã cài bug), `CRASHED` (chương trình sập trước khi test đánh giá), `RAN NOTHING` (không test nào chạy) và `FLAKY` (đỏ không lặp lại) — tất cả đều exit 1.

## Cách hoạt động

Mỗi chặng bàn giao danh sách ID tường minh sang chặng sau và báo lỗi thẳng thay vì im lặng cho qua. Dùng riêng từng chặng hoặc nối cả ba:

| Chặng | Skill | Đầu ra |
| ----- | ----- | ------ |
| 1. Yêu cầu | `docs-review` | Các ID `REQ-` nguyên tử, mỗi cái là một câu hỏi có/không kèm trích dẫn dòng gốc |
| 2. Test | `testcase` | Các ID `TC-` truy về một `REQ-`, implement bằng framework test của chính repo |
| 3. Build & chứng minh | `goalrun` | Implement từng phase tới khi ledger exit 0 và `--verify` chứng minh mọi check đều biết cắn |

Xem [Các skill này làm việc thế nào](docs/how-it-works.vi.md) với bốn sơ đồ Mermaid về dây chuyền, cách quyết định một dòng, kiểm chứng đột biến và bàn giao giữa các agent.

## Danh sách skill

Mỗi skill dẫn tới file `SKILL.md` tham chiếu (điều kiện kích hoạt, workflow, flag, script).

| Nhóm | Skill | Vai trò | Kích hoạt |
| ---- | ----- | ------- | --------- |
| Build | [`goalrun-harness`](.agents/skills/goalrun-harness/SKILL.md) | Thiết lập thư mục tính năng, quy tắc và bộ skill vòng đời từ lập kế hoạch tới PR/MR, CI và phát hành (GitHub hoặc GitLab) | *"thiết lập khung kiểm thử cho dự án này"* |
| Build | [`goalrun`](.agents/skills/goalrun/SKILL.md) | Biến mục tiêu thành ledger check, giao từng phase cho subagent độc lập build, không báo xong khi chưa exit 0; cũng kiểm tra lại việc đã báo xong | *"làm X, chạy tới khi xong"*, *"cái này xong thật chưa?"* |
| Build | [`normalize`](.agents/skills/normalize/SKILL.md) | Viết lại prompt đời thường lan man thành prompt kỹ thuật gọn với tiêu chí hỏi lại và tiêu chí xong rõ ràng | *"chuẩn hóa prompt này cho /goalrun"* |
| Kiểm chứng | [`testcase`](.agents/skills/testcase/SKILL.md) | Sinh test case từ spec hoặc Figma, tự tấn công tìm case sót, implement case tự động hóa được và lập báo cáo lỗi cho case fail | *"viết test case cho…"* |
| Kiểm chứng | [`docs-review`](.agents/skills/docs-review/SKILL.md) | Đối chiếu tài liệu với spec, mỗi kết luận kèm trích dẫn dòng | *"review docs theo spec.md"* |
| Thu thập | [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | Kéo trang Notion và thread Slack (nội dung, toàn bộ comment, file đính kèm) về markdown qua browser đang đăng nhập | *"đọc trang Notion này"*, *"lấy thread Slack này"* |

Mọi script chỉ dùng stdlib của Python 3 hoặc Node, không cần cài thêm trừ `playwright-cdp` (`cd .agents/skills/playwright-cdp/scripts && npm install`).

## Cài đặt

**Claude Code**

```bash
claude plugin marketplace add xtieume/proveit
claude plugin install proveit@proveit-marketplace
```

**Codex app / CLI**

```bash
codex plugin marketplace add xtieume/proveit
codex plugin add proveit@proveit-marketplace
```

**ZCode**

```bash
zcode plugin marketplace add xtieume/proveit
zcode plugin install proveit@proveit-marketplace
```

Cũng đã đóng gói sẵn cho **Cursor, Antigravity, OpenCode, Gemini CLI, Devin CLI, Kimi Code, Hermes Agent, Muse, Pi, Factory Droid, GitHub Copilot CLI và Qwen Code**, cùng hướng dẫn cài riêng từng skill và symlink native. Xem đầy đủ tại [Hướng dẫn cài đặt](docs/install.md).

## Run độc lập, bàn giao và báo cáo

Mỗi mục tiêu là một run có tên nằm trong `.testcases/runs/<id>/` (ngoài git). Nhiều agent có thể bàn giao công việc qua token của `init`, `resume`, `checkpoint`, `release`, và lệnh `goalrun report` xuất một trang HTML độc lập kèm lịch sử đối chiếu và bằng chứng từ `$GOALRUN_ARTIFACTS` (`IMG`, `VID`, `LOG`, `API`, `FILE`, `PDF`).

Xem chi tiết lệnh và tùy chọn tại [Runs, handoff, and reports](docs/runs-and-reports.md).

## Đóng góp

Xem [Contributing and repository layout](docs/contributing.md) để nắm quy ước chung, cách thêm skill mới (`python3 scripts/sync_plugins.py`), cơ chế tự động tăng version khi release và sơ đồ thư mục.

## Giấy phép

[MIT](LICENSE)
