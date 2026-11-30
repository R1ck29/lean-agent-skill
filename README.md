# Lean Agent Skill

Claude Code / Codex が未要求のコード、依存、ファイル、説明文書を増やすのを抑える
ため、監査済みの [Ponytail](https://github.com/DietrichGebert/ponytail) v4.9.0 core
skill に、測定済みの局所追加「Hard budget」節だけを加えて配布するリポジトリです
(詳細は `PROVENANCE.json`)。hook、MCP、Node.js依存は含みません。

## 署名付きZIPから導入

GitHub の **Releases** から `lean-agent-skill-vX.Y.Z.zip` と同名の `.sha256` を取得します。
default branchの **Code → Download ZIP** ではなく、attestation対象のrelease assetを使用して
ください。展開前にchecksumとbuild provenanceを**両方必ず**確認します。GitHub CLIがない
場合は先に導入し、`gh attestation verify` が成功するまでインストーラーを実行しません。
同じReleaseにあるchecksumだけでは真正性の証明にならないためです。

```bash
shasum -a 256 -c lean-agent-skill-vX.Y.Z.zip.sha256
gh attestation verify lean-agent-skill-vX.Y.Z.zip --repo R1ck29/lean-agent-skill
```

ZIPを展開し、その中でClaude CodeまたはCodexへ次を依頼してください。
`/path/to/company-harness` だけ実際のパスへ置き換えます。

```text
このrelease ZIPのchecksum検証結果、README.md、PROVENANCE.jsonを確認してください。
SKILL.mdは変更せず、
python3 install.py install --global --harness "/path/to/company-harness" を実行し、
続けて同じ引数で check してください。既存ファイルとの衝突時は上書きせず停止して
報告してください。ECC、Superpowers、その他のskillや設定は変更しないでください。
最後に作成・確認したパスだけを報告してください。
```

直接実行する場合:

```bash
python3 install.py install --global --harness "/path/to/company-harness"
python3 install.py check --global --harness "/path/to/company-harness"
```

`--global` は次の2か所へ同一skillを配置します。

- Claude Code: `~/.claude/skills/ponytail/SKILL.md`
- Codex: `~/.agents/skills/ponytail/SKILL.md`

`--harness` は `skills/`、`.claude/skills/`、`.agents/skills/` と、既に存在する
`adapters/{claude,codex}/skills/` へ配置します。設定ファイルやplugin登録は触らないため、
ECCとSuperpowersはそのまま残ります。ハーネス固有の同期checkがある場合は、導入後に
そのリポジトリの手順どおり実行してください。

## 安全性と元に戻す方法

インストーラーはPython 3.8以上の標準ライブラリだけを使い、ネットワークや外部scriptを実行しません。
全配置先を先に検査し、異なる既存ファイル、symlink、共有書込可能な配置先、改変された
配布元を検出すると何も上書きしません。新規ファイルは完成後にatomicかつno-clobberで
公開します。各コピーには監査用receiptを置き、2回目の導入はno-opになります。同じ
ローカルユーザーが導入中に意図的にパスを差し替える敵対的競合は脅威モデル外です。
POSIXでは配置先が現在ユーザー所有かつgroup/other書込不可であることも要求します。
祖先もrootまで検査し、`/tmp`のようにsticky bitで保護された共有directoryだけを許可します。
WindowsではOSのACLを前提とし、同一権限プロセスとの競合防御は保証しません。

```bash
python3 install.py uninstall --global --harness "/path/to/company-harness"
```

アンインストールも、固定hashとreceiptが一致する管理対象だけを削除します。社員が変更した
skillや他のskillは削除しません。

## 運用上の優先順位

Ponytailの既定レベルは `full` です。上位のsystem/developer指示、ユーザーの明示要件、
security、accessibility、data integrity、リポジトリ固有のtest方針を優先してください。
SuperpowersのTDDやECCのreviewを省く目的ではなく、必要な品質gateへ渡す成果物自体を
小さくする目的です。

選定根拠、`i-have-adhd` を含む候補比較、ベンチマークの制約は
[調査報告](docs/research-ja.md)にまとめています。固定したupstreamのrevisionと配布版のSHA-256、
ローカルに追加した「Hard budget」節(2026-11-30承認)は
[`PROVENANCE.json`](PROVENANCE.json)で確認できます。更新はupstream差分を監査し、hashと
全テストを同じpull requestで更新する場合だけ行います。

## 検証

```bash
python3 -m unittest discover -s tests -v
```

Ponytail(原本と局所追加を含む配布版)とこの配布コードはMIT Licenseです。upstreamの著作権表示は
[`LICENSE`](LICENSE)に保持しています。
