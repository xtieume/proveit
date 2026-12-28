<div align="center">

<img src="docs/media/logo.svg" width="88" height="88" alt="Proveit">

# Proveit

Buộc agent lập trình chứng minh kết quả bằng test thật.

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

<a href="README.md">English</a> · <strong>Tiếng Việt</strong> · <a href="README.ja.md">日本語</a>

<a href="https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-vi.mp4"><img src="docs/media/proveit-vi.gif" width="800" alt="Xem video có âm thanh"></a>

[Xem video có âm thanh](https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-vi.mp4)

</div>

## Tính năng

- **Phát hiện test hời hợt.** Goalrun cố ý gây lỗi ngay trong tệp đang làm, chạy lại xem test có bắt được không, rồi khôi phục tệp.
- **Nối test với yêu cầu.** Gắn mã cho từng yêu cầu để biết test nào kiểm tra yêu cầu đó.
- **Dùng lệnh sẵn có.** Goalrun Harness nối các lệnh test, build và lint của dự án rồi kiểm tra thiết lập.
- **Tạo test case từ đặc tả và thiết kế.** Sinh test case từ đặc tả hoặc thiết kế Figma đã duyệt.
- **Bàn giao phiên chạy.** Chuyển phiên có tên và điểm lưu tiến độ cho agent khác.
- **Xem báo cáo theo ngôn ngữ.** Báo cáo HTML hiển thị kết quả và thay đổi giữa các lần chạy. Nhãn có sẵn bằng tiếng Anh và tiếng Việt, các ngôn ngữ khác dùng tệp dịch.
- **Đính kèm bằng chứng.** Gắn ảnh chụp, log và tệp bằng chứng khác với từng test case trong báo cáo.

## Một phiên Goalrun thật

Ban đầu, test giảm giá chỉ kiểm tra kiểu dữ liệu. Goalrun tắt giảm giá mà test vẫn đậu, nên báo **HOLLOW**. Khi test kiểm tra đúng giá sau giảm, nó bắt được cùng lỗi và đạt **VERIFIED**.

<p align="center">
  <img src="docs/media/terminal.png" width="800" alt="Kết quả Goalrun từ HOLLOW đến VERIFIED">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/report-vi-dark.png">
    <img src="docs/media/report-vi-light.png" width="800" alt="Báo cáo HTML của phiên kiểm chứng giảm giá">
  </picture>
</p>

## Quy trình

<p align="center">
  <img src="docs/media/workflow-vi.png" width="800" alt="Ba bước từ yêu cầu đến test và kiểm chứng">
</p>

## Các skill

| Skill | Vai trò |
| --- | --- |
| [`goalrun-harness`](.agents/skills/goalrun-harness/SKILL.md) | Đọc chính dự án để nối các lệnh test, build và lint đang dùng, rồi kiểm tra tự động rằng thiết lập đã hoàn tất. |
| [`goalrun`](.agents/skills/goalrun/SKILL.md) | Biến mục tiêu thành ledger check, giao từng phase cho subagent độc lập build, không báo xong khi chưa exit 0; cũng kiểm tra lại việc đã báo xong. |
| [`normalize`](.agents/skills/normalize/SKILL.md) | Viết lại prompt đời thường lan man thành prompt kỹ thuật gọn với tiêu chí hỏi lại và tiêu chí xong rõ ràng. |
| [`testcase`](.agents/skills/testcase/SKILL.md) | Sinh test case từ spec hoặc Figma, tự tấn công tìm case sót, implement case tự động hóa được và lập báo cáo lỗi cho case fail. |
| [`docs-review`](.agents/skills/docs-review/SKILL.md) | Đối chiếu tài liệu với spec, mỗi kết luận kèm trích dẫn dòng. |
| [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | Kéo trang Notion và thread Slack (nội dung, toàn bộ comment, file đính kèm) về markdown qua browser đang đăng nhập. |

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

Proveit cũng hỗ trợ **Cursor, Antigravity, OpenCode, Gemini CLI, Devin CLI, Kimi Code, Hermes Agent, Muse, Pi, Factory Droid, GitHub Copilot CLI và Qwen Code**. Xem [hướng dẫn cài đặt](docs/install.md) để biết lệnh cho từng công cụ và cách cài từng skill.

Sau khi cài, yêu cầu agent viết test case cho `spec.md`, rồi gọi `/goalrun` kèm tính năng cần làm.

## Tài liệu

[Hướng dẫn cài đặt](docs/install.md) · [Kiến trúc](docs/how-it-works.vi.md) · [Phiên chạy, bàn giao và báo cáo](docs/runs-and-reports.md) · [Đóng góp](docs/contributing.md) · [Giấy phép](LICENSE)
