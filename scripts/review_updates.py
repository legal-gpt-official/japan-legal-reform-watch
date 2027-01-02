"""Dated editorial corrections. No changes to verification, publication or translation stamps."""

import re
from datetime import date

# Keyed to the original article revision. Retire with its next substantive review.
CORRECTIONS = {
    ("dc-pension-digital-procedures-2026", "2026-11-01"): {
        "date": "2026-12-28",
        "source": "https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&Mode=1&id=495260238",
        "deadline_override": ("raw-0f915389da50170d", "2026-11-25T23:59:00+09:00"),
        "title": "確定拠出年金の電子手続｜改正省令公布と募集期限の訂正",
        "ja": "意見募集の正しい締切は2026年11月25日23時59分（日本時間）です。厚生労働省令第165号は同年12月18日に公布されました。以下の案段階の説明や旧期限と異なる場合は、この訂正を優先してください。施行日は公布日と区別し、附則をご確認ください。",
        "en": "Comments closed at 23:59 JST on 25 November 2026. Ministry of Health, Labour and Welfare Ordinance No. 165 was promulgated on 18 December 2026. This supersedes the earlier deadline and proposal status below. Check the supplementary provisions for commencement.",
        "zh-Hans": "意见征集于2026年11月25日23时59分（日本时间）截止。厚生劳动省令第165号于同年12月18日公布。 下文所列旧截止时间及草案状态以本更正为准。施行日期请另查附则。"
    },
    ("national-health-insurance-child-levy-2026-draft", "2026-11-02"): {
        "date": "2026-12-28",
        "source": "https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCM1040&Mode=1&id=495260237",
        "deadline_override": ("raw-0a26803b7f7d2536", "2026-11-26T00:00:00+09:00"),
        "title": "子どもの国保均等割軽減等｜整備省令公布と募集期限の訂正",
        "ja": "意見募集の正しい締切は2026年11月26日午前0時（日本時間）です。厚生労働省令第161号は同年12月9日に公布されました。以下の案段階の説明や旧期限と異なる場合は、この訂正を優先してください。施行日は公布日と区別し、附則をご確認ください。",
        "en": "Comments closed at 00:00 JST on 26 November 2026. Ministry of Health, Labour and Welfare Ordinance No. 161 was promulgated on 9 December 2026. This supersedes the earlier deadline and proposal status below. Check the supplementary provisions for commencement.",
        "zh-Hans": "意见征集于2026年11月26日零时（日本时间）截止。厚生劳动省令第161号于同年12月9日公布。 下文所列旧截止时间及草案状态以本更正为准。施行日期请另查附则。"
    },
    ("working-tax-social-insurance-relief-2026-bill", "2026-11-30"): {
        "source": "https://www.shugiin.go.jp/internet/itdb_gian.nsf/html/gian/keika/1DE377A.htm",
        "related": "https://www.shugiin.go.jp/internet/itdb_gian.nsf/html/gian/keika/1DE342E.htm",
        "title": "就業者の税・社会保険料負担軽減法案｜参議院でも否決",
        "ja": "参第3号は2026年12月14日に参議院で否決されました。就業者負担軽減支援金を含む別の閣法は12月18日に法律第102号として公布されました。",
        "en": "Councillors rejected Bill No. 3 on 14 December 2026. A separate government bill including worker benefits became Act No. 102, promulgated on 18 December.",
        "zh-Hans": "参议院于2026年12月14日否决了参第3号法案。另含就业者减负补助金的内阁法案已于12月18日作为第102号法律公布。",
    },
    ("export-control-2026-october-draft", "2026-10-26"): {
        "source": "https://public-comment.e-gov.go.jp/pcm/1040?CLASSNAME=PCM1040&Mode=1&id=595320041",
        "title": "輸出管理規制の改正｜貨物・技術に関する意見募集結果と公布",
        "ja": "2026年12月18日公布。提出意見を踏まえた修正があります。対象貨物・技術、例外と施行日は公布文でご確認ください。",
        "en": "Export control changes were promulgated on 18 December 2026 with revisions after consultation. Check the final scope and effective dates.",
        "zh-Hans": "相关规定于2026年12月18日公布，已根据意见作出修改。受管制货物和技术、例外及施行日期请核对公布文本。",
    },
    ("lithium-battery-waste-fire-standards-2026", "2026-11-11"): {
        "source": "https://public-comment.e-gov.go.jp/pcm/1040?CLASSNAME=PCM1040&Mode=1&id=195260074",
        "title": "リチウム蓄電池廃棄物の火災防止｜処理基準に関する政令公布",
        "ja": "廃棄物処理法施行令の改正は2026年12月23日公布。別の省令案の確定状況や施行日は、この公布情報だけでは判断できません。",
        "en": "The amended waste management Cabinet Order was promulgated on 23 December 2026. Verify the separate ministerial proposal independently.",
        "zh-Hans": "废弃物处理法施行令的修订已于2026年12月23日公布。不能据此判断另一项省令草案是否已确定或何时施行。",
    },
    ("osh-chemical-label-sds-2026-draft", "2026-10-26"): {
        "source": "https://public-comment.e-gov.go.jp/pcm/detail?CLASSNAME=PCMMSTDETAIL&Mode=0&id=495260226",
        "title": "化学物質のラベル表示・SDS交付対象の見直し｜意見募集終了",
        "ja": "化学物質のラベル表示・SDSに関する意見募集は2026年11月20日に終了しました。対象物質の確定と施行は別途確認が必要です。",
        "en": "Comments on chemical labelling and safety data sheets closed on 20 November 2026. Confirm the final substances and effective dates separately.",
        "zh-Hans": "化学品标签与安全数据表的意见征集已于2026年11月20日结束。最终物质清单和施行日期须另行核实。",
    },
    ("privacy-security-guidance-2026-draft", "2026-10-30"): {
        "source": "https://www.ppc.go.jp/aboutus/minutes/2026/20261216/",
        "title": "個人情報保護ガイドラインの安全管理措置｜意見募集結果の審議資料",
        "ja": "意見募集は2026年11月27日に終了。12月16日の個人情報保護委員会で結果資料が示されました。告示・適用日は別途ご確認ください。",
        "en": "Comments closed on 27 November 2026. The PPC presented results on 16 December. Check notification and application dates separately.",
        "zh-Hans": "意见征集已于2026年11月27日结束。个人信息保护委员会12月16日会议公布了意见征集结果资料。告示和适用日期须另行核实。",
    },
    ("gas-safety-shutoff-advanced-operator-2026", "2026-11-01"): {
        "source": "https://public-comment.e-gov.go.jp/pcm/1040?CLASSNAME=PCM1040&Mode=1&id=595320032",
        "title": "ガス事業法関係省令の改正｜緊急ガス遮断装置の保守管理と保安認定",
        "ja": "経済産業省令第90号・第91号は2026年12月14日公布。提出意見を踏まえた修正があります。適用範囲と施行日は公布文でご確認ください。",
        "en": "METI Ordinances Nos. 90 and 91 were promulgated on 14 December 2026 after revisions. Check the final scope and effective dates.",
        "zh-Hans": "经济产业省令第90号和第91号已于2026年12月14日公布。草案根据意见作了修改。适用范围和施行日期请核对公布文本。",
    },
    ("water-heater-energy-efficiency-2026-order", "2026-10-25"): {
        "source": "https://public-comment.e-gov.go.jp/servlet/Public?CLASSNAME=PCMMSTDETAIL&Mode=0&id=620340015",
        "title": "給湯機器の省エネ規制｜政令と実施基準案の意見募集終了",
        "ja": "政令とは別に実施された給湯機器の省令・判断基準案の意見募集は2026年11月20日に終了しました。基準の確定は別途確認が必要です。",
        "en": "Comments on the separate water heater proposals closed on 20 November 2026. Check final standards separately from the Cabinet Order.",
        "zh-Hans": "热水设备配套省令和判断标准草案的意见征集已于2026年11月20日结束。最终标准须与政令分开确认。",
    },
}


def correction(key, data):
    return CORRECTIONS.get((key, data.get("verified_at")))


_MONTHS = {m: i for i, m in enumerate(
    ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
     "November", "December"), 1)}
_DATE = re.compile(r"\b(\d{1,2}) (" + "|".join(_MONTHS) + r")(?: (20\d\d))?\b")


def retired_corrections(key, data):
    """Corrections written for an earlier revision of this article, oldest first.

    They no longer show once the article is re-verified, so the re-verified body
    has to state what they said (checked by explainers.validate)."""
    current = str(data.get("verified_at") or "")
    return sorted((verified, entry) for (k, verified), entry in CORRECTIONS.items()
                  if k == key and verified < current)


def correction_dates(text):
    """Dates written in an English correction note. A day without a year takes the previous one."""
    out, year = [], None
    for day, month, y in _DATE.findall(text or ""):
        year = int(y) if y else year
        if year:
            out.append(date(year, _MONTHS[month], int(day)))
    return out
