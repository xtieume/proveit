<div align="center">

<img src="docs/media/logo.svg" width="88" height="88" alt="Proveit">

# Proveit

**Agent báo xong? Bắt nó chứng minh.**

Proveit giúp agent lập trình chuyển yêu cầu thành test rồi kiểm tra xem test có thật sự bắt được lỗi hay không.

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

<a href="README.md">English</a> · <strong>Tiếng Việt</strong> · <a href="README.ja.md">日本語</a>

<a href="https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-vi.mp4"><img src="docs/media/proveit-vi.gif" width="800" alt="Xem video có âm thanh"></a>

[Xem video có âm thanh](https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-vi.mp4)

</div>

Test vẫn có thể xanh dù bỏ sót kết quả bạn cần kiểm tra. Nếu test chỉ xét kiểu dữ liệu trả về, bỏ luôn phần giảm giá thì test vẫn qua.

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

Trong Claude Code, chạy `/reload-plugins`. Với Codex, mở phiên mới.

Bạn cũng có thể dùng **Cursor, Antigravity, OpenCode, Gemini CLI, Devin CLI, Kimi Code, Hermes Agent, Muse, Pi, Factory Droid, GitHub Copilot CLI và Qwen Code**. Xem [hướng dẫn cài đặt](docs/install.md) cho từng công cụ hoặc để cài riêng từng skill.

## Chọn cách bắt đầu

| Bạn muốn | Gõ | Bạn nhận được |
| --- | --- | --- |
| Làm xong một việc | `/proveit:goalrun` | Kiểm tra cho việc đó |
| Bắt đầu dự án mới | `/proveit:goalrun-harness` | Quy trình theo stack |
| Áp dụng vào dự án có sẵn | `/proveit:goalrun-harness` | Dùng lại công cụ và quy tắc |

Trong Codex, thay `/proveit:` bằng `$`.

### Làm xong một việc

Có ngay các phép kiểm tra chạy được, gắn với mã yêu cầu. Bạn có thể dán lệnh này vào ô chat mà không cần thiết lập harness cho dự án.

```text
/proveit:goalrun Thêm chức năng xuất CSV ở trang đơn hàng
```

Trước khi báo xong, [Goalrun](.agents/skills/goalrun/SKILL.md) thử xem test có bắt được lỗi cố ý hay không. Nó sửa trực tiếp tệp đang làm rồi khôi phục nội dung gốc sau mỗi lần thử.

## Đưa việc kiểm chứng vào quy trình của cả dự án

Dù đổi agent hay mở phiên mới, bạn vẫn dùng cùng một quy trình kiểm tra và review. Goalrun giữ kỷ luật đó cho từng việc. [Goalrun Harness](.agents/skills/goalrun-harness/SKILL.md) thiết lập quy trình một lần trong dự án để bạn không phải nhắc lại từng bước khi giao tính năng.

### Bắt đầu dự án mới

Có sẵn quy tắc dự án, skill cho từng bước phát triển và mẫu đặc tả tính năng ngay từ đầu. Cho agent biết stack bạn định dùng.

```text
/proveit:goalrun-harness Thiết lập dự án Python mới dùng unittest
```

### Áp dụng vào dự án có sẵn

Giữ lại quy tắc, skill, lệnh test và CI đang dùng. Agent đọc những gì đã có, gắn quy tắc và skill tương đương vào quy trình, dùng lại lệnh test, build và lint, rồi bổ sung phần còn thiếu.

```text
/proveit:goalrun-harness Thiết lập harness cho dự án này
```

### Ngày hôm sau

Gõ **Thêm chức năng đặt lại mật khẩu** như khi giao việc bình thường. Agent sẽ làm theo quy trình của dự án.

1. Viết đặc tả với tiêu chí nghiệm thu và mã cho từng yêu cầu.
2. Viết test chạy được cho từng yêu cầu và xác nhận test thất bại đúng lý do.
3. Làm chức năng đặt lại mật khẩu rồi chạy lại các test liên quan.
4. Chạy các bước kiểm tra bắt buộc của dự án và xác nhận test bắt được lỗi cố ý.
5. Review phần thay đổi đã qua kiểm chứng.

<details>
<summary>Tệp tạo sẵn theo thiết lập mặc định trên GitHub</summary>

- **Quy tắc dự án và skill cho từng bước phát triển**
  `.agents/rules/` và `.agents/skills/`
- **Quy trình, cấu hình kiểm tra, chỉ mục và công cụ xác minh**
  `.harness/workflow.md`, `.harness/profile.json`, `.harness/index.json`, `.harness/tools/`, `.harness/verify.sh` và `scripts/harness`
- **Mẫu đặc tả tính năng**
  `docs/specs/_template.md`
- **Mẫu issue và PR, kiểm tra CI và hook pre-push cục bộ**
  `.github/ISSUE_TEMPLATE/feature.yml`, `.github/PULL_REQUEST_TEMPLATE.md`, `.github/workflows/description.yml` / `.github/workflows/harness.yml` và `.githooks/pre-push`

</details>

Khi dự án đã có harness riêng, hoặc có từ 20 quy tắc và skill trở lên, Proveit dùng `.harness/proveit/` cho hồ sơ, công cụ và hướng dẫn quy trình. Kiểm tra mức độ sẵn sàng bằng `./.harness/proveit/harness status`. Dự án giữ quy tắc, đặc tả, CI, hook và mẫu hiện có.

Thiết lập chỉ xong khi agent đã nối các lệnh của dự án và chạy thử quy trình. Nếu dự án chưa có test, bạn vẫn cần phép kiểm tra chạy được để xác minh tính năng. Goalrun chạy trên macOS và Linux. Goalrun không chạy trực tiếp trên Windows.

## Một lần chạy Goalrun thực tế

Ban đầu, test giảm giá chỉ xét kiểu dữ liệu trả về. Goalrun vô hiệu hóa phần giảm giá, test vẫn qua và Goalrun báo **HOLLOW**. Khi test kiểm tra đúng giá sau giảm, nó bắt được cùng lỗi đó và nhận kết quả **VERIFIED**.

<p align="center">
  <img src="docs/media/terminal.png" width="800" alt="Kết quả Goalrun từ HOLLOW đến VERIFIED">
</p>

<details>
<summary>Mở báo cáo HTML</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/report-vi-dark.png">
    <img src="docs/media/report-vi-light.png" width="800" alt="Báo cáo HTML của phiên kiểm chứng giảm giá">
  </picture>
</p>

</details>

Goalrun có thể bàn giao phiên chạy có tên cùng điểm dừng cho agent khác. Báo cáo HTML hiển thị kết quả và thay đổi giữa các lần chạy, đồng thời cho phép gắn ảnh chụp và log vào từng phép kiểm tra. Báo cáo có sẵn nhãn tiếng Anh và tiếng Việt, và nhận tệp dịch cho ngôn ngữ khác.

## Các skill khác

| Skill | Công dụng |
| --- | --- |
| [`normalize`](.agents/skills/normalize/SKILL.md) | Viết lại yêu cầu còn mơ hồ thành prompt kỹ thuật với tiêu chí hoàn thành và điều kiện cần báo lại rõ ràng. |
| [`testcase`](.agents/skills/testcase/SKILL.md) | Lập và rà ca kiểm thử từ đặc tả hoặc thiết kế Figma đã duyệt, rồi triển khai các ca có thể tự động hóa. |
| [`docs-review`](.agents/skills/docs-review/SKILL.md) | Đối chiếu tài liệu với đặc tả và dẫn dòng làm căn cứ cho từng kết luận. |
| [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | Lấy trang Notion và luồng Slack, gồm bình luận và tệp đính kèm, dưới dạng Markdown qua trình duyệt đã đăng nhập. |

## Tài liệu

[Hướng dẫn cài đặt](docs/install.md) · [Kiến trúc](docs/how-it-works.vi.md) · [Phiên chạy, bàn giao và báo cáo](docs/runs-and-reports.md) · [Đóng góp](docs/contributing.md) · [Giấy phép](LICENSE)
