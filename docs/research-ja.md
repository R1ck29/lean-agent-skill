# Claude Code / Codex 過剰生成防止スキル調査

調査基準日: 2026-09-12

## 結論

社内標準として追加する候補は、`DietrichGebert/ponytail` v4.9.0 の
`skills/ponytail/SKILL.md` である。新しいコードを書く前に YAGNI、既存実装、
標準ライブラリ、ネイティブ機能、既存依存を順に確認し、未依頼の抽象化、
scaffold、依存、ファイル、説明文書を直接抑止する。入力境界の検証、データ損失を
防ぐエラー処理、セキュリティ、アクセシビリティ、明示要件は削らないと定めている。

配布対象はこの `SKILL.md` だけとする。Ponytail の完全な plugin には Node.js hook、
mode state、MCP、追加スキルが含まれ、今回の単純な社内導入には不要である。
core skill のみなら実行コード、ネットワーク通信、追加依存はない。

`i-have-adhd` は有力なアクセシビリティ／出力整形スキルだが、コード、依存、
ファイル、リポジトリ内文書を減らす規則を持たない。各ターンの状態再掲などで
トークンが増える場合もあるため、今回の配布物には含めない。

## 調査方法

次の範囲を、名前だけでなく実際の `SKILL.md` または agent 定義まで確認した。

- Claude Code と Codex のグローバル skill、ECC、Superpowers、Anthropic 公式 plugin
- GitHub の `SKILL.md`、KISS、YAGNI、minimal diff、code simplification、docs cleanup、
  terse output、ADHD-friendly output の検索結果
- upstream の commit、release、license、更新履歴、issue、benchmark、依存ファイル
- Claude Code と Codex の公式 skill 仕様と discovery path

候補は次の足切り条件を満たす必要がある。

1. observable behavior、公開 API、データ形、セキュリティ境界を勝手に変えない。
2. 未知の専用 MCP、外部通信、破壊操作、追加 package を core 動作に要求しない。
3. Claude Code と Codex が同じ `SKILL.md` を読める。
4. 原文を変更せず再配布できるライセンスと固定 revision がある。
5. 既存の ECC / Superpowers を置換せず、実装量の最小化へ責務を限定できる。

## 評価軸

点数は比較を明確にするための分析判断であり、ベンチマーク値ではない。

| 軸 | 配点 | 判断内容 |
| --- | ---: | --- |
| 過剰生成の予防 | 20 | 未要求機能、抽象化、依存、ファイル、文書を作る前に止めるか |
| 安全性と必要十分性 | 15 | 正確性、検証、trust boundary、data loss、accessibility を保つか |
| トークン経済性 | 15 | skill 読込費用、実行時の反復、将来セッションの context を含むか |
| コードと文書の範囲 | 10 | source、comment、docstring、repo docs の両方に効くか |
| Claude / Codex 互換性 | 10 | 標準 `SKILL.md` で両方に同一原文を配置できるか |
| ECC / Superpowers 整合 | 10 | TDD、review、security、planning と責務分離できるか |
| 実証と成熟度 | 10 | 固定された再現手順、比較結果、履歴、利用実績があるか |
| 配布・保守の単純さ | 10 | 依存、hook、state、更新、rollback、license が単純か |

## 候補比較

各軸を0（不適合／証拠なし）から5（非常に強い）で採点した。略号は順に、予防 `P`、
安全性 `S`、トークン経済性 `T`、コードと文書 `D`、両client互換性 `C`、既存ハーネス
整合 `E`、実証・成熟度 `M`、配布・保守 `R` である。総合点は次の公開式で計算する。

`総合点 = 4P + 3S + 3T + 2D + 2C + 2E + 2M + 2R`（100点満点）

| 順位 | 候補 | P | S | T | D | C | E | M | R | 総合 | 判定 |
| ---: | --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --- |
| 1 | `ponytail` core | 5 | 4 | 4 | 4 | 5 | 3 | 4 | 5 | **86** | **採用: coreのみ、full** |
| 2 | `minimalist` | 5 | 2 | 5 | 3 | 5 | 3 | 2 | 5 | **77** | 安全gate不合格 |
| 3 | ECC既存群 | 3 | 5 | 1 | 4 | 5 | 5 | 5 | 2 | **72** | 維持、再配布しない |
| 4 | Addy Osmani `code-simplification` | 2 | 5 | 2 | 3 | 5 | 4 | 4 | 5 | **71** | 事後監査の参考 |
| 5 | `karpathy-guidelines` | 4 | 3 | 5 | 2 | 5 | 4 | 3 | 1 | **70** | license gate不合格 |
| 6 | Sentry `code-simplifier` | 2 | 4 | 4 | 2 | 5 | 3 | 4 | 4 | **68** | ECCと重複 |
| 7 | Superpowers既存群 | 3 | 5 | 1 | 2 | 5 | 5 | 5 | 2 | **68** | 品質gateとして維持 |
| 8 | `i-have-adhd` | 1 | 4 | 2 | 1 | 5 | 4 | 4 | 5 | **60** | 別目的、今回不採用 |
| 9 | Caveman系 | 1 | 4 | 3 | 1 | 5 | 4 | 3 | 4 | **59** | 別目的 |
| 10 | `ukint-vs/codex-simplify` | 1 | 5 | 1 | 5 | 3 | 4 | 1 | 4 | **56** | 任意のcleanup用 |

総合点だけでは採否を決めない。前節の足切り条件を先に適用するため、点が高くても
安全例外が不足する `minimalist` と、repository rootで再配布license本文を確認できない
`karpathy-guidelines` は不採用になる。採点根拠の監査に必要な事実を次に分離した。

| 候補 | license / 保守性 | token・実行surface | 安全性・相互運用の要点 |
| --- | --- | --- | --- |
| `ponytail` core | MIT、v4.9.0固定、活発な履歴 | 120行、hook・state・依存なし | 安全例外あり。TDDより軽い検証を選び得るため上位policy優先 |
| `minimalist` | MIT、v2.12.0固定 | 60行、依存なし | 未要求error handling抑止にsecurity/data-loss例外なし |
| ECC既存群 | 導入済みpluginとして保守 | 複数skill/agentで常時文脈は重い | Claude/Codex adapter済み、専門reviewを維持 |
| Addy `code-simplification` | MIT、更新履歴あり | 331行、実行依存なし、事後passが必要 | 挙動保存と検証あり。repo文書全般は対象外 |
| `karpathy-guidelines` | frontmatterはMIT、root license本文なし | 67行、依存なし | surgicalだがsecurity例外と再配布根拠が不足 |
| Sentry `code-simplifier` | Apache-2.0、組織保守 | 119行、事後passが必要 | JS/React固有。両clientで読めるがECCと重複 |
| Superpowers既存群 | 導入済み公式pluginとして保守 | plan/spec/test/subagentの実行費用あり | TDD・設計・検証gateとして補完し、置換しない |
| `i-have-adhd` | MIT、固定commit、利用実績あり | 142行、状態再掲でvisible token増の可能性 | 出力アクセシビリティ用。codebase最小化は指示しない |
| Caveman系 | 実装ごとに条件が異なる | filler削減中心 | code/tool/reasoning tokenやrepo成果物へ直接効かない |
| `ukint-vs/codex-simplify` | Apache-2.0、小規模 | 103行、同一diffへ最大4 agent pass | 安全契約あり。Codex-firstで事後型 |

## Ponytailを選ぶ理由

### 書く前に止める

事後のcode simplifierは、一度生成したコードとトークンを後から削る。Ponytailは
要求自体、既存実装、stdlib、native feature、既存依存を先に確認するため、生成と
cleanupの両方を避けられる。特に「既存にあるものを再実装しない」「fewest files」
「未依頼のdesign noteを書かない」が今回の目的に直接対応する。

### 安全柵が本文にある

単なる「YAGNI + one-liner」と異なり、Ponytailは次を簡略化対象外とする。

- trust boundaryの入力検証
- データ損失を防ぐエラー処理
- security controls
- accessibility basics
- ユーザーが明示した要件

`minimalist` は短いが、この例外がない。グローバルに広く発火するskillでは、約3.4KB
の差より安全境界を優先する。

### 限定的でも実エージェント証拠がある

upstreamは Claude Code 2.1.177 / Haiku 4.5、固定したFastAPI + React repository、
12 feature task、各4回でskillなしと比較した。提供元報告では feature task平均が
added LOC -54%、tokens -22%、cost -20%、time -27%で、5種類の安全課題20回は
20/20合格した。著者は旧single-shotの80–94%削減主張がchatty baselineで膨らんだと
認め、agentic baselineへ作り直している。

ただし、この比較の処置群が読み込んだのは今回選定するcore `SKILL.md` 単体ではなく、
実際のPonytail plugin全体である。hookその他のplugin要素とcore skillの寄与を分離して
いないため、この数値はPonytail ecosystemの傍証にとどまり、core-only配布物の直接的な
効果証明には使えない。上表の成熟度 `M=4` も、この制限を反映して満点にしていない。

ただし、これは第三者再現でもCodex測定でもない。Haiku単一モデル、n=4、既知の
adversarial inputだけという制約がある。したがって「社内Codexでも22%削減」とは
主張しない。導入後は同一task、同一model、fresh contextでA/Bを行う。

## `ponytail` と `minimalist`

両者のラダーはよく似ているが、調査時点で確認できた履歴ではPonytailの初回skillは
2026-06-12、`minimalist` の追加は2026-07-06である。文面の系譜はupstreamに明示
されていないため、類似性だけから派生関係を断定しない。

| 観点 | Ponytail | minimalist |
| --- | --- | --- |
| 本文 | 120行、6,637 bytes | 60行、3,244 bytes |
| 事前ラダー | あり | あり |
| root-cause / flow理解 | 明示 | 弱い |
| security / accessibility例外 | 明示 | なし |
| runnable check | 非自明ロジックに要求 | なし |
| 不要docs抑止 | 明示要求は完全、未要求proseは抑止 | 未要求comment/docstringを抑止 |
| 実測 | Claude Code agentic benchmarkあり | 確認できず |
| 再配布license | MIT本文あり | MIT本文あり |

## `i-have-adhd` の位置づけ

`i-have-adhd` は次actionを先頭に置き、手順を番号化し、脱線と前置きを抑える。
読者の認知負荷を下げる目的では優れている。一方、本文はリスト5件上限が分析や候補
生成を制限しないと明記し、code/dep/file削減を指示しない。毎turnのstate再掲、具体的
時間、one next actionはvisible outputを増やす場合もある。コードベース最小化と
アクセシビリティを同じ評価値に混ぜず、必要なら別パッケージで導入すべきである。

## ECC / Superpowersとの共存

Ponytailは成果物の必要量を決める。ECCとSuperpowersは正確性を検証する。この順で
責務を分ける。

1. 上位のsystem / developer / `AGENTS.md` / `CLAUDE.md` とユーザーの明示要件
2. security、accessibility、data integrity、repository固有test policy
3. 必要なSuperpowers設計・TDDとECC専門review
4. Ponytail `full` による実装・ファイル・未依頼proseの最小化

Ponytailの「trivial one-linerはtest不要」「1 runnable check」は、Superpowersの
厳格なTDDと競合し得る。上位ハーネスが要求するtest、review、planは削らない。
逆に、上位ハーネス自身がすべてのtaskで新しいplan文書を必須にすれば、下位skillは
その文書量を減らせない。Ponytailはハーネスのceremonyを上書きする道具ではない。

社内既定は `full` とする。`ultra` は要件自体を強くchallengeするため、標準運用には
使わない。

## 配布境界とセキュリティ

完全なPonytail pluginはalways-on用Node.js lifecycle hooks、mode file、statusline、
追加skill、MCPを含む。調査時点で `/ponytail-review` 後にmodeがlatchするopen issue
#736もある。今回の配布ではplugin、hook、MCP、scriptを含めず、監査済みのcore
`SKILL.md`だけを固定する。これにより実行可能なsupply-chain surfaceをなくす。

採用する原本(upstream identityと配布版SHA-256):

- Upstream: `DietrichGebert/ponytail`
- Release: `v4.9.0`
- Commit: `0a4dd63ad4541f4f655c4108a295916f3c1d8fda`
- Path: `skills/ponytail/SKILL.md`
- 配布版 SHA-256: `8690dbe31eb6438e7022c676ecae5e44074af6558582bddae5f7a057de8dc39f`
- License: MIT, Copyright (c) 2026 DietrichGebert
- 配布版の差分: upstream v4.9.0本文に「Hard budget」節だけを局所追加している(COD-11 item 5a のheld-out評価、mean pass 0.874 → 0.924、2026-11-30承認)。新しいupstream releaseではない。SHA-256は上記の配布版のもの

配布repositoryのCIは、vendored bytesと固定SHA-256、frontmatter、license表示、client別
配置、不要entryの不存在を検証する。更新時は別pull requestでupstream diffを読み、
hashを更新し、両clientとハーネスのclean install testを再実行する。

## 導入後に測るもの

upstream値を社内効果として流用しない。Claude CodeとCodexを別々に測る。

- 過剰実装trap、通常CRUD、security boundary、docs-only、no-opを含む固定task
- skillなし / Ponytail full、同一model・effort・repo commit、各3回以上
- added LOC、created files、new dependencies、repo-doc lines
- input、output、cache、reasoning、tool token（取得可能なclientのみ）
- acceptance test、security invariant、task completeness、scope外変更
- 後続sessionが常時読む `AGENTS.md` / `CLAUDE.md` / source / docs のtoken差

効果はtaskごとのpaired comparisonで判定する。品質非劣性とsecurity regression 0を
満たさない削減は採用しない。

## 主要ソース

1. Dietrich Gebert, [Ponytail v4.9.0 core skill](https://github.com/DietrichGebert/ponytail/blob/v4.9.0/skills/ponytail/SKILL.md)
2. Dietrich Gebert, [Agentic benchmark and limitations](https://github.com/DietrichGebert/ponytail/blob/v4.9.0/benchmarks/results/2026-06-18-agentic.md)
3. Dietrich Gebert, [Ponytail repository and installation boundary](https://github.com/DietrichGebert/ponytail/tree/v4.9.0)
4. DietrichGebert/ponytail, [plugin mode latch issue #736](https://github.com/DietrichGebert/ponytail/issues/736)
5. Ayoub Ghriss, [`i-have-adhd` core skill](https://github.com/ayghri/i-have-adhd/blob/6f1f982d0a47c65899af3c5a7450b7098bc65325/skills/i-have-adhd/SKILL.md)
6. Alireza Rezvani, [`minimalist` skill](https://github.com/alirezarezvani/claude-skills/blob/v2.12.0/engineering/minimalist/SKILL.md)
7. Addy Osmani, [`code-simplification` skill](https://github.com/addyosmani/agent-skills/blob/main/skills/code-simplification/SKILL.md)
8. Sentry, [`code-simplifier` skill](https://github.com/getsentry/skills/blob/main/skills/code-simplifier/SKILL.md)
9. ukint-vs, [`simplify` skill](https://github.com/ukint-vs/codex-simplify/blob/main/plugins/code-simplifier/skills/simplify/SKILL.md)
10. Anthropic, [Agent Skills overview and Claude Code paths](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
11. OpenAI, [Codex skill loader source](https://github.com/openai/codex/blob/main/codex-rs/core-skills/src/loader.rs)
12. Nelson F. Liu et al., [Lost in the Middle](https://aclanthology.org/2024.tacl-1.9/)

## 制約

- GitHub star、issue、最新commitは変動するため、選定根拠の中心にしない。
- upstream benchmarkは提供元測定で、独立再現ではない。
- 初回v1.0.0ではskill本体を改変せず、PonytailとECC/Superpowersの競合は上位
  instructionと検証gateで解決した。Hard budget節の追加でもこの方針は変わらない。
- core skill単体導入ではupstream pluginのalways-on hook、mode persistence、statusline、
  `/ponytail-review`等は提供しない。
