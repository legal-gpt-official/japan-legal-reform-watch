# Dots 移管手順 — Japan Legal Reform Watch

初版: 2026-12-03 JST。現段階は SHADOW（読取専用）準備。これは移管指示書であり、実行権限を付与する設定ではない。

## 1. 目的・既存基盤

中学受験教材AI自律運営システムと同じく、Dot は運営司令塔、既存の GitHub Actions と既存スクリプトは worker とする。新しい作問・要約・翻訳・公開エンジン、別の運用台帳、重複スケジューラーは作らない。

- 対象: `legal-gpt-official/japan-legal-reform-watch` / `https://updates.legal-gpt.com/`
- 現行の日次収集・要約・翻訳・公開: `.github/workflows/daily-update.yml`。現行 cron と費用制限を維持する。
- 解説運用の正本: `operations/EXPLAINER_OPERATIONS.md`。執筆手順: `operations/CHATGPT_EXPLAINER_TASK_PROMPT_JA.md`。
- 再開点: `data/explainer_pipeline.json`（生成済み台帳）、`data/explainer_queue.json`、案件別の `data/explainer_state/`、`data/explainer_evidence/`。生成台帳を手修正しない。
- 解説の既存 worker: `explainer-evidence.yml`、`pr-checks.yml`、`explainer-safe-automerge.yml`、`publish-explainer-pages.yml`、`verify-live-explainers.yml`、`explainer-pipeline.yml`。
- メール配信・週次 WordPress・アクセス報告は既存処理を利用し、移管中は設定・販売条件・Stripe・顧客データを変更しない。

## 2. 第1段階: Dot の SHADOW 読取試験

既存の運営者と worker は停止しない。Dot は同じ対象を観測するだけとする。

1. 最新 main の SHA、日次更新 run ID と実際の終了状態、公開 manifest の件数、Pages のデプロイと公開表示を照合する。
2. source health state と日次ログから JFTC 等の取得障害、API エラー、言語別バックログ、実測推定費用、品質審査、既存要約の維持件数を読む。独立した source gate の失敗と本体更新の成功を区別する。
3. 解説台帳から repair → resume → investigate → new → update の順で次の候補を選び、証拠不足や HOLD を尊重する。最新 head の CI、審査ラベル、三言語同期、公開証跡を確認し、既存執筆者と二重処理しない。台帳の目標値と実際の所有者指示が相違する場合は記録し、自ら件数・スケジュールを変更しない。
4. 障害時は最小の復旧案と対象 worker、対象コミット、現在状態、復旧後の確認方法を提示する。SHADOW では worker dispatch、書込、PR/label/merge、公開、メール送信、課金変更を実行しない。
5. 報告は観測日時 JST、main SHA、run ID、対象 dossier ID、確認済み／未確認、推奨操作、承認が必要な事項を含める。既存記録で確定できない事実を補わない。認証情報や顧客情報は表示しない。

## 3. 第2段階: 教材側と共通の接続方式を検証

教材プロジェクトで検討している専用 Codex Cloud 環境と限定受付を参考にする。ただし教材側でも Dot 固有認証・都度承認なしの worker 起動は未実証であり、こちらで実証済みとみなさない。

- 同じ設計を再利用しつつ、認証主体・対象リポジトリ・権限・実行記録を教材と分離する。所有者の個人認証や教材の秘密を流用しない。
- まず Dot 自身から専用環境へ接続できるか、秘密を表示せず保持できるか、対象リポジトリの認証主体を識別できるか、承認不要の実行が可能かを確認する。
- 専用短命認証と限定受付が利用可能な場合のみ、操作の許可リスト、対象リポジトリ、現在 head SHA、要求期限、運転世代、再送・排他を検証する。既存 Actions を実行するだけの最小構成とする。GitHub App の作成・秘密発行・権限付与・有料環境起動は別途所有者承認。
- 読取のみの CHECK と、書込を伴うチェック・再起動・公開は区別する。実環境での試験は非公開・非課金・無送信の隔離手順から行う。実証できない権限は無効のままにする。

## 4. 第3段階: 正式切替の条件

専用認証と無人実行、旧運営者との排他、再送・二重公開／配信防止、CI と公開証跡、切戻しを実環境で確認した後、所有者承認で運営司令塔の役割を移管する。SHADOW → ACTIVE の切替は全体で一度に管理し、並行する運営者の書込は許可しない。定期の決定論的 worker は維持する。障害時は旧運営方式に戻せることを確認する。

既存の一次資料・法的ステータス・日付・三言語整合性・人間審査の区別、検証済みラベル、最新 head CI と公開証跡のゲートを緩和しない。Dot は human_reviewed を設定しない。未確認の案件は HOLD。過去の成果物の一括再生成、API 予算増額、不要な Actions 再実行を禁止する。販売・税・配信設定の変更は移管対象外とし、別途承認と検証を要する。

## 5. 初回観測の基準（2026-12-03）

- 日次 run 46926953972: 本体 update は成功、独立 source gate は JFTC HTTP 403 で失敗。英語150件、日本語100件、中国語181件の処理成功、英日中の推定費用合計 1.001117 USD。既存要約5959件維持、脱落0。
- 公開 manifest: 6124件。台帳では12月3日新規1件が merged、pages_deployed/live_verified は0。これは観測時点の台帳値であり、後続の実際の公開証跡を読み直す。
- PR #190 は代替取得経路を main にマージ済み。本番の取得成功は未確認。
- `pull_request_target` の自動マージ起動失敗4件、`workflow_run` 経路は成功あり。根本原因は未確定。監視を緩和しない。
- 旧執筆者の実際の有効状態、Dot 専用環境、無人認証、課金・販売・配信の実動作は未確認。SHADOW で確認するまでは権限切替しない。


## 6. 2026-12-08: 専用認証の隔離CHECK候補

教材側には GitHub App を利用した限定受付と認証済み操作経路の実装が存在する（note-recall-publisher の deploy/dots-browser/operation-pilot.php 等）。こちらの認証は別途実証する。既存の第3・4節の切替条件は維持する。日次収集の正規起動は06:17 JST（PR #199）。

- 新しい dots-auth-check.yml は既定無効。定時起動なし、GitHub token は contents/issues read のみ、秘密・AI・メール・公開・他 worker 起動なし。運転は SHADOW、epoch 1 のまま。
- 所有者が専用 GitHub App をこのリポジトリのみにインストールし、受付で必要な最小権限（Issues write、Metadata read）と専用の短命認証を用意した後に限り、実環境試験を検討する。教材の認証情報は使わない。
- Repository variables JLRW_DOTS_CHECK_ENABLED（true）、JLRW_DOTS_BOT_ID（専用 Bot の数値ID）、JLRW_DOTS_CHECK_GRANT（下記JSON）を所有者が管理する。設定未確認、期限切れ、main変更は拒否。試験後は無効に戻す。
- public Issue を使うため、本文は下記非機密の構造化データだけ。秘密・顧客情報・法務資料を含めない。Issue 作成による GitHub 通知があり得るが、配信サービスは実行しない。
- grant は version=1, operation=CHECK, epoch=1, repository=legal-gpt-official/japan-legal-reform-watch, head=現行mainの40桁SHA, request_id=一意の32桁小文字16進数, issued_at/expires_at=UTC秒精度Z形式（最大30分）。Bot は grant と同一のJSONをタイトル JLRW_DOTS_CHECK_V1 の Issue に送る。イベント時の実行元・Issue現物・最新main・期限を検証し、ログの JLRW_DOTS_CHECK_RECEIPT_V1 を照合する。
- CHECK の成功は認証接続の証拠のみ。dispatch_allowed=false, write_allowed=false。run_attempt > 1 は拒否する。同じgrantの複数Issueを永続claimで防ぐ仕組みは未実装（read-onlyなので本番副作用なし）。本番起動には永続claim、最新権限の再確認、既存workerとの排他・結果照合・旧運営者停止・切戻しを別途実証する。
- 実際の専用App発行、Bot ID、環境変数設定、ブラウザ受付の設置、Dotからの無人実行は未実施。CI成功は実接続の証拠ではない。


## 7. 2026-12-10: 日次復旧の前提となる日付claim（候補）

12月8日の専用CHECKは Issue #202 / run 48015893353 で合格。12月10日のV3同一ブラウザー内認証は合格、別実行・30日/7日条件は未実証。運転は引き続き SHADOW / epoch 1。既存CHECKは無効のまま。

日次workerの既存workflow全体のconcurrencyに加え、admission jobを入口に追加する。JLRW_DAILY_CLAIM_ENABLED と JLRW_DAILY_RECOVERY_ENABLED は未設定/falseを既定とし、前者が無効なら従来の通常起動を維持し、recovery_date付きdispatchは拒否。新しいcronは追加しない。

- 有効化後は同日JSTの初回実行だけ、公開・非機密の軽量タグ refs/tags/jlrw-daily-admission/YYYY-MM-DD をGitHub APIで原子的に新規作成する。更新・削除・自動再利用はしない。タグは試行の証拠であり成功の証拠ではない。
- 同日既存update開始済み（成功/失敗問わず）、再実行、日付不一致、API不明、claim競合は停止する。08:00 JSTより前の復旧は拒否。既存のsource gateと有料API上限・配信条件は変更しない。復旧dispatchは従来の手動実行同様メール配信せず、source health永続化は定時のみ。
- 運用開始後は失敗したclaimを自動解除しない。部分的成功・有料呼出の有無を確認し、所有者判断で別途復旧手順を設計する。手動通常起動も同日一回に制限されるので、有効化前に明示確認する。
- これはworker側の前提実装であり、Dotからの恒常dispatch権限はまだ付与しない。実環境で排他・claim・遅延定時との競合を非課金で実証してから有効化する。


## 8. 限定操作broker候補（2026-12-10）

専用AppのIssues write/Metadata readは変更しない。新規定期起動なし。新規 workflow dots-operations.yml は JLRW_DOTS_OPERATIONS_ENABLED=true, JLRW_DOTS_OPERATIONS_EPOCH=2, 固定Bot ID 366357047, JLRW_DOTS_OPERATIONS_MODE=SHADOW/ACTIVE の全条件でのみ動作する。既定無効、既存CHECKは無効のまま。epoch 2は新しい操作要求形式の世代であり、旧運営者停止や本番移管の実績を意味しない。

- Issue titleは JLRW_DOTS_VERIFY_V1 / JLRW_DOTS_RECOVER_DAILY_V1 の二択。本文は version=1, operation, epoch=2, repository, head, request_id, issued_at, expires_at, date_jst, mode のみ。modeは現在の設定と厳密一致（SHADOW要求をACTIVEに昇格させない）。期限最大30分、現在JST日、最新main SHA、Bot ID、Issue現物一致、初回attemptを検証する。秘密・顧客情報を記載しない。
- VERIFY は両modeで読取専用、日次run履歴の確認に限る（LIVE公開確認や法的品質保証とは異なる）。SHADOW RECOVER_DAILY は適格性の判定のみ、書込権限なし。
- ACTIVE RECOVER_DAILY は両日次guard変数true、08:00以降、今日の日次runが一件もなく、前日以前のactive runもない場合に限定。日付別の永続タグ refs/tags/jlrw-dots-recovery/YYYY-MM-DD を原子的に確保し、main・履歴・Issue現物・時刻を再確認して既存workerへ一回だけdispatchする。worker側の独立claimを必須とする。受付成功はworker成功ではない。
- claim取得後の不明・競合・head変化・dispatch応答不明は再送せず調査。自動タグ削除禁止。ACTIVEへの切替、PHP受付の追加、SHADOWの実環境試験は別途。今のV3ログインを壊さないよう、別実行の認証再確認より前に受付PHPの置換を要求しない。


## 9. 公取委の補完取込（2026-12-10）

既存の日次更新の fetch_updates.py に PR 審査済みの data/jftc_supplement.json を渡す。既存の source_name/source_type と URL 由来 ID、first_seen_at、重複排除を利用し、既存原本を上書きしない。通常取得後に補完するので通常取得を優先。外部URL・HTML・日付不整合・重複・件数超過を拒否する。補完ファイルは公開情報のみ、一次資料本文を実際に読んだ案件をPRで追加する（verified_onは閲覧日、human_reviewedではない）。100件までの小さなバッチを維持し、消化済み行の整理もPRで行う。補完で自動取得障害を正常扱いしない。source_fetch_report.json の supplemental_ingestion は別記録。公取委の通常取得・独立source gate・費用上限・公開品質ゲートは維持。新規cronなし。4件を収録したが日次worker成功と公開は別途確認する。

補完ファイルが不正・読取不能の場合は補完バッチ全体を拒否し、通常収集は続行する。独立source gateで補完エラーを別途検出し、通常取得の健全性と混同しない。回帰試験の固定データは実バッチから分離し、将来の追記・整理が過去の固定日付試験を壊さないようにする。

## 10. 2026-12-10: Museを止めない段階移管と受入条件（現行の優先手順）

現運営者はMuse。所有者指示により現行の制作・公開を継続し、Dotは現時点でSHADOW。第4節の安全条件は維持しつつ、全面停止に先立ち、独立審査と限定された1案件の試験で証跡を得る。以下は権限付与ではなく試験条件である。

1. 12月11日16:00 JSTに別実行で既設V3のLOGIN_VERIFIED_ONLYを再確認する。失敗時は再ログインを要求する前に原因を確認し、Museを維持する。30日/7日の自然失効は別途未実証として記録する。
2. 成功後に、既存V3を上書きせず、別ファイル jlrw-operation-shadow.php を同じ jlrw-session ディレクトリに設置する。初期無効のGETを確認する。専用App・秘密・ログインを再発行しない。所有者がSHADOW限定の受付許可とGitHubのSHADOW / epoch 2を設定した場合だけ、一日一回のVERIFY、必要な場合のみRECOVER_DAILYの適格性判定を試す。旧CHECKは無効、日次claim/recovery有効化は別段階。Issue作成・Bot ID・本文のrequest_id・正確なmain・対応runログのread-only receipt、dispatchなしを確認する。不明時に再送しない。
3. 日次自律復旧の実環境排他実証は解説執筆移管と区別する。SHADOWの成功をACTIVE成功とみなさない。非課金隔離試験と明示承認前には両日次guardを有効化しない。
4. 独立法務審査の試験では、Museの既存原稿の正確なhead・三言語・case file・一次資料を別実行で読む。義務の名宛人・法的性質・施行日・適合基準日・未確定事実を点検し、所見・出典・判定・対象head・作成実行と審査実行の識別情報を別の記録として保存する。審査中は書込・ラベル・公開しない。独立性の証跡がなければ独立審査成功としない。
5. 限定制作試験は既存キューから未着手かつ重複なしの1案件を指定する。Museの対象除外を所有者が確認してから、その案件だけDotへ委ねる。排他が確認できなければ試験しない。既存Draft/PR/HOLD/台帳を引き継ぎ、新たな重複ブランチを作らない。正規case file、一次資料、三言語、別実行の審査、全CI、マージ、Publish/Pages/LIVE、台帳を順に確認する。
6. 全面移管の判断は、限定案件の全工程成功、日次復旧の安全な実証、権限・排他・切戻し、費用・品質の確認後に所有者へ通知する。Museの次の起動前に新規着手を停止し、進行中runの終了・引継ぎを確認してから切替える。未実証の操作を一括有効化しない。失敗時はDotの書込・受付を停止し、未完了run/PRを照合してMuseを再開する。同時書込は禁止する。

将来の自動マージ強化: JLRW_REQUIRE_PINNED_REVIEW=true の場合、既存のlegal-content-verifiedラベルと全CIに加え、現headに対応する所有者の変更されていない `JLRW_MERGE_VERIFIED <40桁SHA>` コメントを定時・CI・手動を含む全自動マージ経路で照合する。これは版拘束であって独立したAI実行の真正性を証明する仕組みではない。別実行の審査証跡を確認した後にだけコメントを投稿する運用とする。所有者アカウントで直接マージする経路を技術的に封鎖するものでもない。変数は未設定/falseを既定とし、Museを変更せずに導入する。正式移管前の実証・承認が必要。追加スケジュール・有料API・App権限の変更なし。

### VERIFYの実行証跡強化（2026-12-10）

日次runの有無だけでは本体の成功を証明できない。12月9日のrun 48239461644は全体failureだが、update 148082653660はsuccess、Source health gate 148086097546はfailure、AI provider health gate 148086100185はskippedだった。VERIFYのreceiptに最大10件の対象runのattempt・実ジョブID・status・conclusionを追加し、updateと独立gateを別々に報告する。取得件数不足、異なるrun、観測中の再実行・状態変化は未確認として拒否する。取得されないジョブはnullであり、成功と推定しない。日次復旧の許可条件は変更せず、VERIFYは両modeで読取専用。追加起動・有料API・認証PHP変更なし。
