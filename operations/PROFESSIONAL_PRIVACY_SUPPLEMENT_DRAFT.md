# JLRW Professional プライバシーポリシー追記案（未発効）
現行プライバシーポリシー第2・3・5・6項との整合を確認し、JLRW固有の説明を
追記する。現行の事業者表示、開示請求窓口等を維持する。

## 提供・契約管理に係る取扱い（案）
Japan Legal Reform Watch Professional の契約管理、決済、配信、サポート及び
不具合対応のため、Stripeで登録されたメールアドレス、契約状態、契約プラン、
選択分野、言語設定及び配信状況等の必要な情報を取り扱います。
カード番号等は決済事業者が処理し、当サイトでは保持しません。
決済・契約管理にStripe、メールの配信にResendを利用します。
GitHub Actionsによる処理では契約管理・配信のために必要な範囲で情報を取り扱い、
顧客のメールアドレス・契約識別子その他の個人情報を公開GitHubに保存・掲載
しないよう管理します。公開ログには個人を特定しない集計値のみを記録します。
国外での取扱いについては適用される個人情報保護法令に従い必要な措置を講じます。
ダッシュボード、決済完了画面及び提供開始後のProfessional紹介ページでは、
Cloudflare Web Analyticsを利用してページ閲覧を集計します。現在の計測用コードは
Cookieを使用しない方式であり、契約識別子・メールアドレスを計測用に付加しません。
閲覧数は契約成立や支払いの確認には使用しません。

## 公開前に確定が必要な事項
- Stripe、Resend、GitHubの実際の契約主体、処理国、委託範囲、保存期間、
  再委託先、削除・安全管理の条件。外国第三者提供の該当性と法的根拠。
- 外国の制度・継続的措置等について必要な情報提供ができること。
- メール配信ログ、問い合わせ記録、例外復旧用の非公開台帳の保存・削除方針。
- 国外利用者に対する追加適用法の確認。包括的な同意や形式的な記述だけで
  適法性を判断しない。
現行公開ページは未変更。承認前に追記を公開しない。

## 2026-12-01 確認事項
- Cloudflareの実際の処理データ・契約主体・再委託先・保存期間を含める。
- 外国第三者提供に該当する場合は、個人情報保護法28条の適用要件と例外・相当措置・本人への情報提供を実態に即して判定する。
  https://www.ppc.go.jp/personalinfo/legal/guidelines_offshore/
  https://www.ppc.go.jp/all_faq_index/faq1-q10-24/
- 未確認事項を確定済みの措置として公表しない。

## 2026-12-01 外部事業者の公開資料による一次評価（契約の確認ではない）
- Stripe: Japan向け公開契約主体資料、DPA、プライバシー資料を確認。
  決済・不正防止・法令遵守等では独立した管理者としての取扱いもあり、
  すべてを委託とみなさない。日本アカウントの実契約・適用版と移転関係を確認。
  https://stripe.com/legal/privacy-center
  https://stripe.com/en-jp/legal/dpa
  https://stripe.com/jp/legal/dta
  https://stripe.com/privacy
- Resend: Plus Five Five, Inc.の利用条件、DPA、再委託先一覧、セキュリティ資料。
  主たる処理は米国。送信リージョンと保存場所は別。Free/Pro/Scaleでは
  メール及びログ30日との公表情報。実契約プランと例外、設定を確認。
  https://resend.com/legal/terms-of-service
  https://resend.com/legal/dpa
  https://resend.com/legal/subprocessors
  https://resend.com/security/gdpr
- GitHub: ホスト型ランナーはジョブ終了後に破棄されるがログは残る。
  公開リポジトリに顧客情報を出さない設計と、ログ・artifact・cache・
  runner内の処理を区別。契約形態に応じDPAの適用有無を確認。
  https://docs.github.com/en/code-security/reference/security-incident-response/investigation-tools
  https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement
  https://docs.github.com/en/site-policy/privacy-policies/github-subprocessors
  https://github.com/customer-terms
- Cloudflare: Web Analyticsについては個人データを収集・使用しない旨の
  公表説明、クエリ文字列を記録しない旨のFAQを確認。DNS/CDN等の
  その他の処理や実際の計測設定まで同じとは判断しない。
  https://developers.cloudflare.com/web-analytics/about/
  https://developers.cloudflare.com/web-analytics/faq/
- Jetpack: 機能別プライバシー説明。Stats等が有効な場合のIP・URL等の
  処理と管理用連携・同期を区別。実際の有効機能は未確認。
  https://jetpack.com/support/privacy/
  https://jetpack.com/support/for-your-privacy-policy/
- APPI: 法23条・25条（安全管理・委託先監督）、28条（外国第三者提供）、
  32条（保有個人データに関する公表等）に即し、実契約、データの流れ、
  所在国・制度、同意又は基準適合体制等の根拠と継続確認を整理する。
  DPAやGDPR対応だけで日本法の基準適合体制が成立するとは断定しない。
  https://laws.e-gov.go.jp/law/415AC0000000057
  https://www.ppc.go.jp/personalinfo/legal/guidelines_offshore/
  https://www.ppc.go.jp/all_faq_index/faq1-q10-24/
公開資料の調査は完了。実際の契約・設定・法的根拠は未確定。契約者情報や
非公開契約書は公開リポジトリに添付しない。無料公開サイトの計測と
有料配信処理の双方を区別する。
