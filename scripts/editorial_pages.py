"""Localized copy and article provenance for the public reform explainers."""
from html import escape

import explainers as ex
from alert_common import clean_text
from review_updates import correction

DIRECTORIES = {"en": "areas/explainers-en/", "ja": "areas/explainers-ja/", "zh-Hans": "areas/explainers-zh/"}
LANGUAGES = {"en": "English", "ja": "日本語", "zh-Hans": "简体中文"}
HISTORY = "https://github.com/legal-gpt-official/japan-legal-reform-watch/commits/main/data/"

COPY = {
    "en": {
        "heading": "Japan legal reform explainers",
        "title": "Japan legal reforms by topic | Business impact and effective dates",
        "description": "Explore changes to Japanese law by topic. Check who is affected, when provisions take effect and which Japanese government sources to consult.",
        "toc": "Browse by topic", "back": "Back to topics", "checked": "Text checked",
        "policy": "How we write, check and update explainers",
        "steps": (
            ("Sources and authorship", "Japan Legal Reform Watch by LegalOS uses AI to prepare explainers from Japanese legislation, Diet records, ministry documents and consultation materials. The English article is the source for both translations. Original Japanese official texts take precedence."),
            ("What review covers", "We check scope, exceptions, dates, numerical thresholds and the difference between legal obligations and practical suggestions. Automated checks compare article versions and flag possible inconsistencies. An AI check does not certify review by a lawyer."),
            ("Reading the dates", "The check date applies to the article text. It is separate from publication and commencement dates. Later developments may appear in a dated note before the article is revised. File histories include technical edits. Check the linked official sources before acting."),
        ),
        "by": "AI-assisted drafting", "review": "Review of visible sections", "ai": "AI check",
        "human": "Human review recorded", "mixed": "Review varies by section", "log": "Revision history",
        "original": "English article", "translation": "Translations", "added": "Update",
        "nav": "Browse all Japan legal reform explainers", "guide": "Business guide",
        "hint": "Check the original sources for the legal stage, effective dates and transitional provisions.",
    },
    "ja": {
        "heading": "日本の法改正解説一覧", "title": "日本の法改正解説一覧｜分野別・企業の実務対応 — Japan Legal Reform Watch",
        "description": "日本の法改正や法案、意見募集の背景、企業への影響と実務対応を分野別に解説。最終確認日とともに、各制度の解説から法令や所管省庁の一次資料を確認できます。",
        "toc": "分野別目次", "back": "分野別目次に戻る", "checked": "本文確認日",
        "policy": "執筆・審査・更新方針",
        "steps": (
            ("執筆と出典", "Japan Legal Reform Watch（LegalOS）は、法令、国会の議案情報、所管省庁の公表資料、意見募集資料などをもとにAIを活用して解説を作成します。英語正本から日本語・簡体字中国語版を作成し、法的な判断では日本語の公的原典を優先します。"),
            ("確認の範囲", "対象者、例外、日付、数値、義務と実務上の提案の区別を確認します。自動検査では原稿と翻訳の版の一致や記載の矛盾を調べます。AIによる確認は弁護士による審査を意味しません。"),
            ("日付と訂正", "本文確認日は、記事の公開日や法令の公布日・施行日とは異なります。新しい公的資料が出た場合、本文の再審査に先立って日付付きの追記を表示することがあります。ファイルの変更履歴には技術的な修正も含みます。実務上の判断には各記事の一次資料をご確認ください。"),
        ),
        "by": "AIによる執筆支援", "review": "表示部分の審査", "ai": "AI確認",
        "human": "人による審査記録あり", "mixed": "項目別に確認方法が異なります", "log": "変更履歴",
        "original": "英語正本", "translation": "日中翻訳", "added": "追記",
        "nav": "分野別に日本語の法改正解説を探す", "guide": "論点別ガイド",
        "hint": "法案・公布・施行の区別と経過措置は各解説の一次資料をご確認ください。",
    },
    "zh-Hans": {
        "heading": "日本法律法规修订解读", "title": "日本法律法规修订解读｜企业合规、适用范围与施行日期",
        "description": "按主题查阅日本法律法规修订、法案及公开征求意见的中文解读，了解受影响的企业、施行日期和实务要点，并查阅日本官方原文。",
        "toc": "按主题查找", "back": "返回主题目录", "checked": "正文核实日期",
        "policy": "撰写、审核与更新说明",
        "steps": (
            ("撰写与来源", "Japan Legal Reform Watch（LegalOS）借助人工智能，根据日本法令、国会议案记录、主管部门文件及公开征求意见材料撰写解读。日文版和简体中文版均以英文稿为基础。法律内容以日本官方日文原文为准。"),
            ("审核范围", "核查适用范围、例外、日期、数值以及法定义务与实务建议的区别。自动检查用于比对译文版本并提示可能存在的差异。人工智能核查不代表律师已审核。"),
            ("日期与更正", "正文核实日期与文章发布日期、法令公布日及施行日各有不同。出现新的官方资料时，可能先标注更新日期和进展，再复核正文。文件修改记录也包括技术性调整。作出实务判断前请查阅所列官方原文。"),
        ),
        "by": "辅助撰写工具", "review": "已显示部分的审核方式", "ai": "人工智能核查",
        "human": "有人工审核记录", "mixed": "各部分审核方式不同", "log": "修改记录",
        "original": "英文稿", "translation": "日文及中文译稿", "added": "更新",
        "nav": "按主题查看日本法律法规修订解读", "guide": "企业实务指南",
        "hint": "请查阅日本官方原文，区分法案、公布和施行，并确认过渡安排。",
    },
}


def policy(lang):
    copy = COPY[lang]
    return ('<section id="editorial-policy" class="area-page-section"><h2>' + copy["policy"] + '</h2>'
            + "".join(f"<h3>{h}</h3><p>{p}</p>" for h, p in copy["steps"]) + "</section>")


def switcher(paths, lang):
    if len(paths) < 2:
        return ""
    return '<nav class="area-nav" aria-label="Language">' + " · ".join(
        f'<a href="../../{escape(path)}" lang="{code}">{LANGUAGES[code]}</a>'
        for code, path in paths.items() if code != lang) + '</nav>'


def provenance(entry, lang):
    copy = COPY[lang]
    author = {"claude": "Claude", "muse": "Muse", "chatgpt": "ChatGPT"}.get(
        clean_text(entry.data.get("author")).lower())
    details = [f'{copy["by"]} · {author}'] if author else []
    # The validator downgrades outdated human reviews. Never use the raw author or notes.
    states = {entry.report.review.get(key) for key in entry.visible}
    if states and states <= {"ai_checked", "human_reviewed"}:
        kind = "mixed" if len(states) > 1 else ("ai" if "ai_checked" in states else "human")
        details.append(f'{copy["review"]} · {copy[kind]}')
    change = correction(entry.dossier_id, entry.data)
    if change:
        stamp = escape(change.get("date", "2026-12-23"))
        details.append(f'{copy["added"]} <time datetime="{stamp}">{stamp}</time>')
    prefix = "../../" if lang == "en" else "../../../"
    details.append(f'<a href="{prefix}{DIRECTORIES[lang]}#editorial-policy">{copy["policy"]}</a>')
    if ex.DOSSIER_ID_PATTERN.fullmatch(entry.dossier_id):
        links = [f'<a href="{HISTORY}explainers/{entry.dossier_id}.json">{copy["original"]}</a>']
        if lang != "en":
            links.append(f'<a href="{HISTORY}explainer_locales/{entry.dossier_id}.json">{copy["translation"]}</a>')
        details.append(copy["log"] + " · " + " / ".join(links))
    return '<p class="explainer-refs" data-nosnippet>' + " ｜ ".join(details) + "</p>"

# Question order matches the three editorial topic groups in each Japanese guide.
GUIDE_COPY = {
    "en": {
        "energy-ja": ("Japan energy and renewable power regulations",
            "Find the rules relevant to planning, running and retiring power assets in Japan.",
            ("What should developers check before siting or replacing a power plant?",
             "Which rules affect electricity investment and equipment safety?",
             "What changes when panels or batteries become waste?")),
        "employment-ja": ("Japan employment law and social insurance",
            "For HR and payroll teams tracking workplace rules, insurance coverage and retirement benefits in Japan.",
            ("Which changes affect working conditions and safety?",
             "Who is covered by insurance and how are benefits changing?",
             "Which pension and retirement procedures are changing?")),
        "compliance-ja": ("Japan investment screening, trade and data protection",
            "Review Japanese rules relevant to a proposed investment, commercial agreement or use of personal data.",
            ("Which investments and exports require closer review?",
             "Which contracts or trading terms may need attention?",
             "What should teams check before using or securing personal data?")),
    },
    "zh-Hans": {
        "energy-ja": ("日本能源与可再生能源法规",
            "从项目选址、建设到运营和退役，按发电项目阶段查找日本法规修订解读。",
            ("发电站选址或改建前应核查哪些条件？", "电力投资和设备安全涉及哪些制度？", "废弃光伏组件和电池的处理规则有哪些变化？")),
        "employment-ja": ("日本劳动法与社会保险制度",
            "面向在日企业的人事和薪酬部门，梳理劳动条件、参保手续和待遇变化。",
            ("劳动条件和工作场所安全有哪些变化？", "参保范围及保险待遇有何调整？", "养老金和退休待遇的手续有哪些变化？")),
        "compliance-ja": ("日本投资审查、交易合规与个人信息保护",
            "从对日投资、出口管理、商业合同和个人信息使用等场景查找企业合规要点。",
            ("哪些投资和出口交易需要重点核查？", "合同和交易条件是否需要调整？", "使用个人信息时应关注哪些安全管理措施？")),
    },
}

STAGES = {
    "under_consideration": ("政府で検討中", "政府研究中"),
    "bill_submitted": ("国会提出済み", "已提交日本国会"),
    "diet_deliberation": ("国会審議中", "日本国会审议中"),
    "lapsed": ("審議未了・廃案", "未审结，法案失效"),
    "rejected": ("否決", "已被否决"),
    "promulgated_commencement_unconfirmed": ("公布済み・施行日未確認", "已公布，施行日期未确认"),
    "withdrawn": ("撤回", "已撤回"),
    "enacted": ("成立・未公布", "已获通过，尚未公布"),
    "promulgated": ("公布済み・未施行", "已公布，尚未施行"),
    "partially_in_force": ("一部施行済み", "部分施行"),
    "in_force": ("施行済み", "已施行"),
    "public_comment_open": ("意見募集中", "征求意见中"),
    "public_comment_closed": ("意見募集終了", "意见征集已结束"),
    "comment_results_published": ("意見募集結果公表済み", "已公布意见征集结果"),
    "not_adopted": ("不採用", "未采纳"),
    "published": ("公表済み・未適用", "已发布，尚未适用"),
    "in_effect": ("適用済み", "已适用"),
}
INSTRUMENTS = {
    "statute": ("法律", "日本法律"), "cabinet_order": ("政令", "政令"),
    "ministerial_ordinance": ("省令", "省令"), "notice": ("告示", "告示"),
    "guideline": ("ガイドライン", "指南"), "other": ("複数の法令等・その他", "多种文件或其他"),
}

# Only shown when the dated correction for the same article version is active.
CORRECTED_HEADLINES = {
    "dc-pension-digital-procedures-2026": (
        "Japan’s defined contribution pensions — ordinance promulgated, consultation deadline corrected",
        "日本确定缴费养老金电子手续｜修订省令公布及意见征集截止时间更正"),
    "national-health-insurance-child-levy-2026-draft": (
        "Japan’s National Health Insurance — ordinance promulgated, consultation deadline corrected",
        "日本国民健康保险儿童均等分摊额减免等｜省令公布及意见征集截止时间更正"),
    "working-tax-social-insurance-relief-2026-bill": (
        "Japan’s worker tax relief bill rejected — separate benefit law promulgated",
        "日本参议院否决就业者减负法案，另有补助金相关法律公布"),
    "export-control-2026-october-draft": (
        "Japan’s December 2026 export control changes for goods and technology",
        "日本公布出口管制修订规定｜货物与技术"),
    "lithium-battery-waste-fire-standards-2026": (
        "Japan promulgates Cabinet Order on lithium battery waste and fire prevention",
        "日本公布废弃锂蓄电池防火处理标准相关政令"),
    "osh-chemical-label-sds-2026-draft": (
        "Japan’s chemical labelling and safety data sheet proposals — consultation closed",
        "日本化学品标签与安全数据表（SDS）修订草案已结束征求意见"),
    "privacy-security-guidance-2026-draft": (
        "Japan’s data security guidelines — consultation results on proposed safeguards",
        "日本个人信息保护指南｜安全管理措施征求意见结果"),
    "gas-safety-shutoff-advanced-operator-2026": (
        "Japan’s gas safety ordinances — emergency shutoff devices and operator certification",
        "日本公布燃气安全相关省令｜紧急切断装置与运营商认证"),
    "water-heater-energy-efficiency-2026-order": (
        "Japan’s water heater efficiency rules — consultation on implementing standards closed",
        "日本热水设备节能规定｜配套标准草案已结束征求意见"),
}


def headline(entry, lang):
    change = correction(entry.dossier_id, entry.data)
    if change:
        if lang == "ja":
            return change["title"]
        if entry.dossier_id in CORRECTED_HEADLINES:
            return CORRECTED_HEADLINES[entry.dossier_id][int(lang == "zh-Hans")]
    return clean_text(entry.data.get("title_en"))
