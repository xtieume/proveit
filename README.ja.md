<div align="center">

<img src="docs/media/logo.svg" width="88" height="88" alt="Proveit">

# Proveit

**エージェントが「完了」と言った。なら証明させよう。**

Proveit は、コーディングエージェントが要件をテストに落とし込み、そのテストで不具合を検出できるか確かめるためのツールです。

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

<a href="README.md">English</a> · <a href="README.vi.md">Tiếng Việt</a> · <strong>日本語</strong>

<a href="https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-ja.mp4"><img src="docs/media/proveit-ja.gif" width="800" alt="音声付きの動画を見る"></a>

[音声付きの動画を見る](https://cdn.jsdelivr.net/gh/xtieume/proveit@67695681c56aa01aff64342491efffce9241bc58/docs/media/proveit-ja.mp4)

</div>

テストが通っても、肝心の結果を確かめているとは限りません。割引処理の戻り値の型しか見ていなければ、割引を取り除いてもテストは通ります。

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

Claude Code では `/reload-plugins` を実行します。Codex では新しいセッションを開きます。

**Cursor、Antigravity、OpenCode、Gemini CLI、Devin CLI、Kimi Code、Hermes Agent、Muse、Pi、Factory Droid、GitHub Copilot CLI、Qwen Code** でも使えます。ツール別の手順やスキル単体での導入は、[インストールガイド](docs/install.md)を参照してください。

## 使い方を選ぶ

| やりたいこと | 入力するコマンド | 得られるもの |
| --- | --- | --- |
| 目の前のタスクを終える | `/proveit:goalrun` | 要件ごとのチェック |
| 新しいプロジェクトを始める | `/proveit:goalrun-harness` | 技術構成に合う手順 |
| 既存のプロジェクトに導入する | `/proveit:goalrun-harness` | 既存の環境を活かす手順 |

Codex では `/proveit:` を `$` に置き換えてください。

### 目の前のタスクを終える

要件 ID ごとに、実行できるチェックを用意できます。ハーネスの事前設定は不要です。この例をエージェントのチャット欄に貼り付けてください。

```text
/proveit:goalrun 注文一覧にCSV出力を追加
```

[Goalrun](.agents/skills/goalrun/SKILL.md) は完了と判断する前に、意図的に入れた不具合をテストが検出できるか確かめます。作業中のファイルを直接変更し、試行ごとに元の内容に戻します。

## プロジェクトのどのタスクにも、検証の手順を

エージェントやセッションが変わっても、同じ手順で検証し、レビューできます。Goalrun は目の前のタスクにその手順を適用します。[Goalrun Harness](.agents/skills/goalrun-harness/SKILL.md) で一度プロジェクトに組み込めば、機能を依頼するたびに手順を伝える必要がなくなります。

### 新しいプロジェクトを始める

プロジェクトのルール、開発工程ごとのスキル、機能仕様のひな形を最初から用意できます。使う技術スタックをエージェントに伝えてください。

```text
/proveit:goalrun-harness unittestを使う新規Pythonプロジェクトにハーネスを設定
```

### 既存のプロジェクトに導入する

今のルール、スキル、テストコマンド、CI を活かせます。エージェントは既存の設定を読み、同じ役割のルールとスキルを紐づけます。テスト、ビルド、lint のコマンドを再利用し、足りない部分を補います。

```text
/proveit:goalrun-harness このプロジェクトにハーネスを設定
```

### 翌日からの使い方

普段どおり **パスワード再設定機能を追加** と入力します。エージェントはプロジェクトの手順に沿って進めます。

1. 受け入れ条件を仕様にまとめ、要件ごとに ID を付ける。
2. 各要件のテストを書き、想定した理由で失敗することを確かめる。
3. パスワード再設定機能を実装し、関連するテストを再実行する。
4. プロジェクトで必須のチェックを実行し、仕込んだ不具合をテストが検出するか確かめる。
5. 検証した差分をレビューする。

<details>
<summary>GitHub 向けの既定のセットアップで追加されるファイル</summary>

- **プロジェクトのルールと開発工程ごとのスキル**
  `.agents/rules/`、`.agents/skills/`
- **開発手順、チェック設定、インデックス、検証ツール**
  `.harness/workflow.md`、`.harness/profile.json`、`.harness/index.json`、`.harness/tools/`、`.harness/verify.sh`、`scripts/harness`
- **機能仕様のひな形**
  `docs/specs/_template.md`
- **Issue と PR のひな形、CI のチェック、ローカルの pre-push フック**
  `.github/ISSUE_TEMPLATE/feature.yml`、`.github/PULL_REQUEST_TEMPLATE.md`、`.github/workflows/description.yml` / `.github/workflows/harness.yml`、`.githooks/pre-push`

</details>

独自のハーネスがある、またはルールとスキルが合計 20 個以上あるプロジェクトでは、Proveit のプロファイル、ツール、手順書を `.harness/proveit/` に配置します。`./.harness/proveit/harness status` で準備状況を確認します。既存のルール、仕様、CI、フック、テンプレートはプロジェクトが管理します。

セットアップは、エージェントがプロジェクトのコマンドを接続し、一連の手順が機能することを確かめて完了です。テストがまだない場合、機能の検証には実行できるチェックが必要です。Goalrun は macOS と Linux で動作します。Windows では直接実行できません。

## Goalrun の実行例

最初のテストは、割引処理の戻り値の型しか確認していません。Goalrun が割引を無効にしてもテストは通り、判定は **HOLLOW** になります。割引後の金額を厳密に確認するように直すと、同じ不具合を検出でき、判定が **VERIFIED** に変わります。

<p align="center">
  <img src="docs/media/terminal.png" width="800" alt="HOLLOW と VERIFIED を順に表示する Goalrun の実行結果">
</p>

<details>
<summary>HTML レポートを開く</summary>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/report-ja-dark.png">
    <img src="docs/media/report-ja-light.png" width="800" alt="割引デモの Goalrun HTML レポート">
  </picture>
</p>

</details>

Goalrun では、名前付きの実行とチェックポイントを別のエージェントに引き継げます。HTML レポートには判定や前回からの変更が表示され、チェックごとにスクリーンショットやログを添付できます。英語とベトナム語の表示を同梱しており、翻訳ファイルで他の言語にも対応できます。

## その他のスキル

| スキル | できること |
| --- | --- |
| [`normalize`](.agents/skills/normalize/SKILL.md) | 曖昧な依頼を、完了条件と相談が必要な条件を明示した開発用のプロンプトに整えます。 |
| [`testcase`](.agents/skills/testcase/SKILL.md) | 仕様や承認済みの Figma デザインからテストケースを作成し、抜けを確認して、自動化できるケースを実装します。 |
| [`docs-review`](.agents/skills/docs-review/SKILL.md) | ドキュメントを仕様と照合し、判定の根拠となる行を示します。 |
| [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | ログイン済みのブラウザーから Notion ページや Slack スレッドを取得し、コメントや添付ファイルも含めて Markdown にまとめます。 |

## ドキュメント

[インストールガイド](docs/install.md) · [アーキテクチャ](docs/how-it-works.md) · [実行・引き継ぎ・レポート](docs/runs-and-reports.md) · [コントリビューション](docs/contributing.md) · [ライセンス](LICENSE)
