"""Review-only future Stripe checkout copy; not imported by live billing setup.

Keep existing submit/consent text untouched until the coordinated launch.
No API client, external requests or credentials.
"""
from __future__ import annotations
TERMS = "https://legal-gpt.com/japan-legal-reform-watch-terms/"
PORTAL = "https://billing.stripe.com/p/login/cNiaEYa927jv7H36WW3cc00"
DISCLOSURE = "https://legal-gpt.com/commerce-disclosur/"

def checkout_candidate(language: str, plan: str) -> dict:
    if plan not in ("monthly","yearly") or language not in ("en","ja","zh-Hans"):
        raise ValueError("unsupported plan/language")
    price = {
        "en": ("USD 19/month","USD 190/year"),
        "ja": ("月額19米ドル","年額190米ドル"),
        "zh-Hans": ("每月19美元","每年190美元"),
    }[language][plan=="yearly"]
    if language=="ja":
        text = (f"{price}。申込時に決済し、解約まで同じ周期で自動更新。"
                "追加税なし（決済通貨・金額は画面で確認）。日次メールは次回更新から対象情報のある朝（日本時間）に配信。"
                "月次英文PDF・Excelは決済確認後の最初の月初契約確認から原則毎月1日に配信し、遡及提供なし。"
                "日次は日英中（言語設定不明・翻訳未提供時は英語の場合あり）、月次は英語。"
                "更新前までに契約管理ページで解約すれば次回以降課金なし。現期間末まで有効、利用者都合の途中解約は原則日割返金なし。"
                "法的助言ではありません。法令上の権利は制限しません。"
                f"[販売条件]({DISCLOSURE})・[契約管理]({PORTAL})。")
        consent=f"Japan Legal Reform Watch Professionalの[利用規約]({TERMS})に同意します。"
    elif language=="zh-Hans":
        text=(f"{price}。首次结账时扣款，此后按相同周期自动续费，直至取消。"
              "标价不另加税；实际币种及金额以结账页面为准。每日简报从下一次更新开始，仅在有内容的日本时间上午发送。"
              "月度英文PDF及Excel从付款确认后首次月初订阅检查开始，原则上每月1日发送，不补发历史月份。"
              "每日简报可为日、英、简体中文；设置不明或译文缺失时可能使用英文。月度资料仅英文。"
              "续费前通过订阅管理取消则不再续费，本计费期末生效；主动中途取消原则上不按比例退款。"
              "不构成法律建议，不限制法定权利。"
              f"[销售条件（日文）]({DISCLOSURE})・[订阅管理]({PORTAL})。")
        consent=f"我同意 Japan Legal Reform Watch Professional 的[服务条款]({TERMS}#jlrw-terms-en)（英文参考译文，以日文为准）。"
    else:
        text=(f"{price}, charged at checkout and renewed at the same interval until cancelled. "
              "No tax added to the stated price; confirm actual currency and amount at checkout. "
              "Daily briefings start with the next update on JST mornings with reportable content. "
              "English monthly PDF/Excel starts at the first eligible month-start check after payment, normally on day 1; no back issues. "
              "Daily EN/JA/ZH with English fallback; monthly English only. Cancel via the portal before renewal to avoid the next charge; "
              "access lasts through the billing period. No ordinary prorated refund on voluntary cancellation. "
              "Not legal advice; statutory rights unaffected. "
              f"[Sales conditions (Japanese)]({DISCLOSURE}) · [Manage subscription]({PORTAL}).")
        consent=f"I agree to the [Terms of Service]({TERMS}#jlrw-terms-en) of Japan Legal Reform Watch Professional."
    return {"consent_collection":{"terms_of_service":"required"},"custom_text":{
            "submit":{"message":text},"terms_of_service_acceptance":{"message":consent}}}
