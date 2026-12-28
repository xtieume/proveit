<div align="center">

<img src="docs/media/logo.svg" width="88" height="88" alt="Proveit">

# Proveit

実際のテストでコーディングエージェントの成果を検証します。

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

<a href="README.md">English</a> · <a href="README.vi.md">Tiếng Việt</a> · <strong>日本語</strong>

<a href="https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-ja.mp4"><img src="docs/media/proveit-ja.gif" width="800" alt="音声付きの動画を見る"></a>

[音声付きの動画を見る](https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-ja.mp4)

</div>

## 機能

- **形だけのテストを検出。** Goalrun は作業中のファイルに意図的に不具合を入れ、テストで検出できるか確認してから元に戻します。
- **要件とテストを紐づける。** 要件ごとに ID を付け、どのテストが検証するか追跡できます。
- **既存のコマンドを使う。** Goalrun Harness はプロジェクトのテスト・ビルド・lint コマンドを接続し、設定を確認します。
- **仕様やデザインからテストケースを作る。** 仕様書や承認済みの Figma デザインをもとにテストケースを作成できます。
- **作業を引き継ぐ。** 名前付きの実行と進捗のチェックポイントを別のエージェントに渡せます。
- **言語を選んでレポートを読む。** HTML レポートで判定と前回との差分を確認できます。英語とベトナム語の表示文言を同梱し、翻訳ファイルで他の言語にも対応します。
- **証拠を添付する。** スクリーンショットやログなどをテストケースに紐づけ、レポートに表示できます。

## Goalrun の実行例

最初の割引テストは、戻り値の型だけを確認します。Goalrun が割引を無効にしてもテストは通るため、判定は **HOLLOW** です。割引後の金額を厳密に確認するように直すと、同じ不具合を検出して **VERIFIED** になります。

<p align="center">
  <img src="docs/media/terminal.png" width="800" alt="HOLLOW と VERIFIED を順に表示する Goalrun の実行結果">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/report-ja-dark.png">
    <img src="docs/media/report-ja-light.png" width="800" alt="割引デモの Goalrun HTML レポート">
  </picture>
</p>

## 仕組み

<p align="center">
  <img src="docs/media/workflow-ja.png" width="800" alt="要件からテストと検証までの3ステップ">
</p>

## スキル

| スキル | 役割 |
| --- | --- |
| [`goalrun-harness`](.agents/skills/goalrun-harness/SKILL.md) | プロジェクトを調べ、実際のテスト・ビルド・lint コマンドを接続し、セットアップの完了を機械的に確認します。 |
| [`goalrun`](.agents/skills/goalrun/SKILL.md) | ゴールをレジャー化し、独立サブエージェントで段階的に実装。exit 0 まで完了と言わず、既存作業の監査も実行。 |
| [`normalize`](.agents/skills/normalize/SKILL.md) | 長く雑多な依頼文を、エスカレーション条件と完了基準つきの簡潔な技術プロンプトへ整形。 |
| [`testcase`](.agents/skills/testcase/SKILL.md) | 仕様書や Figma からテストケースを作成し、抜け漏れを自己攻撃したうえで自動テスト実装とバグ起票を実施。 |
| [`docs-review`](.agents/skills/docs-review/SKILL.md) | 仕様書とドキュメントを突き合わせて監査し、全判定に出典行を付与。 |
| [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | ログイン済みブラウザ経由で Notion ページや Slack スレッド（本文・全コメント・添付）を Markdown 化。 |

## インストール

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

**Cursor、Antigravity、OpenCode、Gemini CLI、Devin CLI、Kimi Code、Hermes Agent、Muse、Pi、Factory Droid、GitHub Copilot CLI、Qwen Code** にも対応しています。各ツールのコマンドとスキル単体の導入方法は[インストールガイド](docs/install.md)を参照してください。

インストール後、エージェントに `spec.md` のテストケースを作るよう依頼し、実装したい機能を `/goalrun` に渡します。

## ドキュメント

[インストールガイド](docs/install.md) · [構成](docs/how-it-works.md) · [実行・引き継ぎ・レポート](docs/runs-and-reports.md) · [貢献ガイド](docs/contributing.md) · [ライセンス](LICENSE)
