<p align="right">
  <a href="README.md">English</a> · <a href="README.vi.md">Tiếng Việt</a> · <strong>日本語</strong>
</p>

# proveit

**エージェントが「完了」と言った。なら証明させろ。**

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fxtieume%2Fproveit%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=6c63ff&style=flat-square)](.claude-plugin/plugin.json)
[![CI](https://github.com/xtieume/proveit/actions/workflows/test.yml/badge.svg)](https://github.com/xtieume/proveit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/github/license/xtieume/proveit?color=2ea043&style=flat-square)](LICENSE)

`proveit` はコーディングエージェント（Claude Code、Codex、ZCode、Cursor、Antigravity、Gemini CLI など）向けのスキル集です。すべての要件に ID を割り当て、リポジトリ自身のフレームワークで実テストへ落とし込み、レジャーが exit 0 になるまで実装を続けます。そして最後に**わざとコードを壊し**、各テストが守るべきバグを本当に検知できることを証明します。

[はじめに](#はじめに) · [空テストの検知例](#空のテストを暴く) · [仕組み](#仕組み) · [スキル一覧](#スキル一覧) · [インストール](#インストール) · [アーキテクチャ](docs/how-it-works.md)

## はじめに

プラグインをインストールします（Claude Code の例。[その他のホストは下記参照](#インストール)）。

```bash
claude plugin marketplace add xtieume/proveit
claude plugin install proveit@proveit-marketplace
```

続けてリポジトリ内で実行します。

1. 仕様書をエージェントへ渡します：*「spec.md のテストケースを書いて」*。
2. 実装を任せます：*「/goalrun export 機能を完了するまで止めずに実装して」*。

> [!TIP]
> Claude Code では `/goal` を先頭に付けると、完了条件を満たすまで自動で反復します。
>
> `/goal /goalrun build the export feature — done when whole-ledger --verify exits 0 with current evidence`
>
> すでに終わったと思っている作業も、*「これ本当に完了している？」*と聞けば `goalrun` がレジャーと突き合わせて赤い項目を洗い出します。

## 空のテストを暴く

テストが緑でも、コードが守られているとは限りません。戻り値の型だけを見るようなテストは、機能が壊れても緑のまま通過します。

以下は 10% 割引ルール（`REQ-DISC-01`）に対して `goalrun.py --verify` を実行した実際の出力です。レジャーが意図的にバグ（`return int(subtotal_cents * 0.9)` -> `return subtotal_cents`）を埋め込んで再実行します。

```text
$ python3 "$GOALRUN" --run discount-demo --token "$TOKEN" --verify
REQ-DISC-01  PASS  Apply 10% discount when subtotal >= 100 — OK

1 break row(s); a check takes 0.3s–0.3s; proof ≈ 0.6s
HOLLOW REQ-DISC-01 — check still passed after break; it does not test what it claims

NOT DONE — the ledger is not proven
```

テスト（`assertIsInstance(total_cents(12000), int)`）が壊れたコードでも通ってしまったため、`goalrun` は `HOLLOW`（exit 1）で却下し、ファイルをバイト単位で元に戻しました。アサーションを `assertEqual(total_cents(12000), 10800)` に書き換えると次の結果になります。

```text
$ python3 "$GOALRUN" --run discount-demo --token "$TOKEN" --verify
REQ-DISC-01  PASS  Apply 10% discount when subtotal >= 100 — OK

1 break row(s); a check takes 0.2s–0.2s; proof ≈ 0.5s
VERIFIED REQ-DISC-01 — FAILED (failures=1)

DONE — the ledger passes and every break was caught
```

正しい理由で落ちるテストだけを証拠として認めます。`--verify` は `HOLLOW`（破壊後もパス）、`CRASHED`（読み込み前にクラッシュ）、`RAN NOTHING`（テスト未実行）、`FLAKY`（失敗が再現しない）をすべて exit 1 で検知します。

## 仕組み

各ステージが明示的な ID を次へ受け渡し、黙って通過せず失敗を表面化します。単独でも 3 段階を連結しても使えます。

| ステージ | スキル | 生成物 |
| ------- | ----- | ------ |
| 1. 要件化 | `docs-review` | 出典行つき・Yes/No 判定可能な原子的 `REQ-` ID |
| 2. テスト | `testcase` | `REQ-` に紐づく `TC-` ID と、リポジトリのフレームワークで実装した実テスト |
| 3. 実装＆証明 | `goalrun` | レジャーが exit 0 になり、`--verify` で全チェックがバグを検知すると証明されるまでの段階的実装 |

パイプライン、1 行の判定フロー、破壊検証、エージェント間引き継ぎの 4 つの Mermaid 図は [How these skills work](docs/how-it-works.md)（英語）を参照してください。

## スキル一覧

各スキル名はリファレンスである `SKILL.md`（トリガー・手順・フラグ・スクリプト）へリンクしています。

| 分類 | スキル | 役割 | トリガー例 |
| ---- | ----- | ---- | ------- |
| 実装 | [`goalrun-harness`](.agents/skills/goalrun-harness/SKILL.md) | 計画・テストから PR/MR・CI・リリースまで GitHub / GitLab 向けの機能フォルダ・規約・スキルを構築 | *「このプロジェクトを Goalrun 用にセットアップして」* |
| 実装 | [`goalrun`](.agents/skills/goalrun/SKILL.md) | ゴールをレジャー化し、独立サブエージェントで段階的に実装。exit 0 まで完了と言わず、既存作業の監査も実行 | *「X を完了するまで止めずに作って」*、*「これ本当に完了している？」* |
| 実装 | [`normalize`](.agents/skills/normalize/SKILL.md) | 長く雑多な依頼文を、エスカレーション条件と完了基準つきの簡潔な技術プロンプトへ整形 | *「このプロンプトを /goalrun 用に整形して」* |
| 検証 | [`testcase`](.agents/skills/testcase/SKILL.md) | 仕様書や Figma からテストケースを作成し、抜け漏れを自己攻撃したうえで自動テスト実装とバグ起票を実施 | *「…のテストケースを書いて」* |
| 検証 | [`docs-review`](.agents/skills/docs-review/SKILL.md) | 仕様書とドキュメントを突き合わせて監査し、全判定に出典行を付与 | *「spec.md に対してドキュメントをレビューして」* |
| 取得 | [`playwright-cdp`](.agents/skills/playwright-cdp/SKILL.md) | ログイン済みブラウザ経由で Notion ページや Slack スレッド（本文・全コメント・添付）を Markdown 化 | *「この Notion ページを読んで」*、*「この Slack スレッドを取得して」* |

スクリプトはすべて Python 3 または Node 標準ライブラリのみで動作します。追加インストールが必要なのは `playwright-cdp` のみです（`cd .agents/skills/playwright-cdp/scripts && npm install`）。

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

**Cursor、Antigravity、OpenCode、Gemini CLI、Devin CLI、Kimi Code、Hermes Agent、Muse、Pi、Factory Droid、GitHub Copilot CLI、Qwen Code** 向けパッケージ、単体スキル導入、ネイティブシンボリックリンク手順は [Installation guide](docs/install.md) を参照してください。

## 独立ラン・引き継ぎ・レポート

各ゴールは git 管理外の `.testcases/runs/<id>/` に保存されます。`init`・`resume`・`checkpoint`・`release` のリーストークンで別エージェントへ作業を引き継げ、`goalrun report` は差分履歴と `$GOALRUN_ARTIFACTS` の証跡（`IMG`、`VID`、`LOG`、`API`、`FILE`、`PDF`）を含む単一 HTML レポートを生成します。

コマンドとオプションの詳細は [Runs, handoff, and reports](docs/runs-and-reports.md) を参照してください。

## コントリビュート

ハウスルール、新規スキルの追加手順（`python3 scripts/sync_plugins.py`）、自動バージョニング、ディレクトリ構成は [Contributing and repository layout](docs/contributing.md) を参照してください。

## ライセンス

[MIT](LICENSE)
