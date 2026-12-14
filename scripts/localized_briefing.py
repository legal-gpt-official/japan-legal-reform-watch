"""Localized daily briefing from existing data only (no translation API).

Missing translations are explicitly marked. Original Japanese titles and
official source links remain available. Monthly documents remain English.
"""
from __future__ import annotations

import html
from typing import Any, Mapping
from urllib.parse import urlencode

from page_l10n import stage_label
from alert_common import public_stage
from alert_common import channel_label, clean_text, comment_deadline_display, safe_http_url, strict_iso_date, summary_is_ai, dashboard_channel_url

LANGUAGES = ("en", "ja", "zh-Hans")
COPY = {
    "ja": {
        "brief": "日次法規制ブリーフィング", "scope": "配信分野", "new": "新規検出",
        "impact": "予備的重要度", "levels": ("高", "中", "低", "未分類"),
        "note": "新規検出日は当サイトの検出日であり、公布日・成立日ではありません。重要度は予備的な評価で、自社への適用関係や法的義務を確定するものではありません。",
        "empty": "対象となる新規検出情報はありません。", "original": "日本語原題", "stage": "法的段階（英語の原データ）",
        "published": "公表日", "summary": "AI概要", "business": "AIによる事業影響", "action": "AIによる推奨確認事項",
        "fallback": "対象言語の分析が未提供のため、英語のAI分析を掲載します。",
        "missing": "実質的なAI分析は未提供です。一次資料をご確認ください。",
        "title_fallback": "中国語題名未提供（日本語原題または英語題名）",
        "source": "公式一次資料", "more": "その他の新規検出情報：ダッシュボードで確認",
        "comments": "パブリックコメント締切（今後7日間）", "no_comments": "該当する締切はありません。",
        "days": "残日数", "milestones": "法規制の進捗・施行日",
        "effective": "e-Gov記録上の施行日", "progress": "関連する公布情報を新規検出",
        "diet_status": "国会審議状況の観測差分（検出日）",
        "milestone_note": "e-Gov記録上の日付は全規定の施行を保証しません。附則・適用関係を原文で確認してください。公布情報との関連付けは限定的で、法案等が全面的に採用されたことを意味しません。審議状況は蓄積した観測値で、実際の議決日ではありません。「提出」は空欄から補われた場合があります。中間の状況や訂正を捕捉できない場合があります。",
        "instrument": "法令番号・議案識別情報", "target": "対象法令等", "earlier": "以前の公式情報",
        "before": "以前の観測", "after": "新たな観測", "overflow": "上限を超える情報はダッシュボード・公式資料でご確認ください。",
        "dashboard": "ダッシュボード", "manage": "契約管理・解約",
        "disclaimer": "一般的な情報提供・モニタリングの補助であり、法律相談、公式翻訳、網羅的な法規制情報ではありません。AI分析や翻訳には誤り・欠落の可能性があります。日本語の公式一次資料を確認してください。",
    },
    "zh-Hans": {
        "brief": "每日法规动态简报", "scope": "订阅领域", "new": "新监测记录",
        "impact": "初步重要程度", "levels": ("高", "中", "低", "未分类"),
        "note": "新监测指本网站首次发现的记录，并非公布或通过日期。重要程度仅供初步筛查，不代表对贵公司的适用性或法定义务判断。",
        "empty": "本次没有符合范围的新监测记录。", "original": "日文原标题", "stage": "法律阶段（英文原始数据）",
        "published": "公布日期", "summary": "AI摘要", "business": "AI业务影响分析", "action": "AI建议核查事项",
        "fallback": "所选语言的分析尚未提供，以下为英文AI分析。",
        "missing": "尚无实质性AI分析，请核查官方原始资料。",
        "title_fallback": "暂无中文标题（显示日文原标题或英文标题）",
        "source": "官方原始资料", "more": "更多新监测记录：请查看仪表板",
        "comments": "公开征求意见截止日期（未来7天）", "no_comments": "暂无符合条件的截止日期。",
        "days": "剩余天数", "milestones": "法规进展与施行日期",
        "effective": "e-Gov记录的施行日期", "progress": "新发现关联公布记录",
        "diet_status": "国会审议状态观测变化（监测日期）",
        "milestone_note": "e-Gov记录日期不代表所有条款均已施行，请核查附则和实际适用范围。公布记录关联范围有限，并不表示草案内容全部获采纳。审议状态来自保留的观测记录，并非实际表决日期。空白状态可能被归为提交，可能遗漏中间状态或更正。",
        "instrument": "法规编号或议案标识", "target": "对象法规等", "earlier": "此前官方记录",
        "before": "此前观测", "after": "新观测", "overflow": "超出显示上限的记录请通过仪表板及官方资料核查。",
        "dashboard": "仪表板", "manage": "管理或取消订阅",
        "disclaimer": "仅供一般信息及监测参考，不构成法律建议、官方翻译或全面法规清单。AI分析及翻译可能存在错误或遗漏，请核查日文官方原始资料。",
    },
}


def session_language(session: Mapping[str, Any] | None) -> str:
    # Payment Link metadata is copied into its Checkout Session. Do not use
    # geolocation, customer name, or browser locale to guess a preference.
    meta = session.get("metadata") if isinstance(session, Mapping) else None
    value = meta.get("jlrw_language") if isinstance(meta, Mapping) else None
    return value if isinstance(value, str) and value in LANGUAGES else "en"


def localized_fields(item: Mapping[str, Any], lang: str) -> tuple[str, tuple[str, str, str], str, bool]:
    original = clean_text(item.get("title_ja"))
    english = clean_text(item.get("title_en"))
    en = tuple(clean_text(item.get(k)) for k in ("summary_en", "business_impact_en", "recommended_action_en"))
    if lang == "ja":
        ja = tuple(clean_text(item.get(k)) for k in ("summary_ja", "business_impact_ja", "recommended_action_ja"))
        if item.get("summary_ja_source") == "claude" and all(ja):
            return original or english or "Untitled record", ja, "local", False
        return original or english or "Untitled record", en if summary_is_ai(item) else ("", "", ""), "fallback" if summary_is_ai(item) else "missing", False
    translations = item.get("translations")
    block = translations.get("zh-Hans") if isinstance(translations, Mapping) else None
    zh_title = clean_text(block.get("title")) if isinstance(block, Mapping) else ""
    zh = tuple(clean_text(block.get(k)) for k in ("summary", "business_impact", "recommended_action")) if isinstance(block, Mapping) else ("", "", "")
    if summary_is_ai(item) and zh_title and all(zh):
        return zh_title, zh, "local", False
    return zh_title or original or english or "Untitled record", en if summary_is_ai(item) else ("", "", ""), "fallback" if summary_is_ai(item) else "missing", not bool(zh_title)


def render_localized(digest, today, manage_url: str, lang: str,
                     ordered_items, bucket_for, buckets, max_items: int,
                     max_deadlines: int) -> tuple[str, str, str]:
    c = COPY[lang]
    label = channel_label(digest.channel, lang)
    subject = f"Japan Legal Reform Watch — {c['brief']} — {label} — {today.isoformat()}"
    # Single source for HTML and plain text; all record strings escaped.
    sections: list[tuple[str, str]] = []
    def line(text: str, kind: str = "p"):
        sections.append((kind, text))
    def link(title: str, value: Any):
        url = safe_http_url(value)
        if url:
            sections.append(("link", title + "\n" + url))
        else:
            line(title + " — URL unavailable")

    line("Japan Legal Reform Watch", "h1")
    line(f"{c['brief']} | {today.isoformat()} (JST) | {c['scope']}: {label}")
    line(f"{c['new']} ({len(digest.new_items)})", "h2")
    line(c["note"])
    counts = {b: 0 for b in buckets}
    for item in digest.new_items:
        counts[bucket_for(item)] += 1
    names = dict(zip(buckets, c["levels"]))
    line(c["impact"] + ": " + " | ".join(f"{names[b]} {counts[b]}" for b in buckets))
    if not digest.new_items:
        line(c["empty"])
    last = None
    for item in ordered_items(digest.new_items)[:max_items]:
        bucket = bucket_for(item)
        if bucket != last:
            line(c["impact"] + " — " + names[bucket], "h3")
            last = bucket
        title, fields, state, untranslated_title = localized_fields(item, lang)
        line(title, "strong")
        if untranslated_title:
            line(c["title_fallback"])
        original = clean_text(item.get("title_ja"))
        if original and original != title:
            line(c["original"] + ": " + original)
        line(c["stage"] + ": " + (stage_label(public_stage(item), lang) or "—"))
        published = strict_iso_date(item.get("published_at"))
        if published:
            line(c["published"] + ": " + published.isoformat())
        if state != "local":
            line(c[state])
        for key, value in zip(("summary", "business", "action"), fields):
            if value:
                line(c[key] + ": " + value)
        link(c["source"], item.get("source_url"))
    if len(digest.new_items) > max_items:
        link(f"{len(digest.new_items)-max_items} | {c['more']}", dashboard_channel_url(digest.channel, newly_detected=True))
    line(f"{c['comments']} ({len(digest.deadlines)})", "h2")
    if not digest.deadlines:
        line(c["no_comments"])
    for item, _, days in digest.deadlines[:max_deadlines]:
        title, _, _, untranslated_title = localized_fields(item, lang)
        line(title, "strong")
        if untranslated_title:
            line(c["title_fallback"])
        line(f"{comment_deadline_display(item.get('comment_deadline'))} | {c['days']}: {days}")
        link(c["source"], item.get("source_url"))
    if len(digest.deadlines) > max_deadlines:
        line(c["overflow"])
    if digest.milestones:
        line(c["milestones"], "h2")
        line(c["milestone_note"])
        for n in digest.milestones[:20]:
            line(f"{c[n.kind]}: {n.day} | {n.title}", "strong")
            line(f"{c['instrument']}: {n.instrument} | {c['target']}: {n.target}")
            if n.kind == "diet_status":
                line(f"{c['before']} {n.previous_observed}: {n.previous_status}")
                line(f"{c['after']} {n.day}: {n.current_status}")
            link(c["source"], n.url)
            if n.related_url:
                link(c["earlier"], n.related_url)
        if len(digest.milestones) > 20:
            line(c["overflow"])
    if digest.features:
        heading = "詳細法改正解説（前日JSTに公開確認済み）" if lang == "ja" else "法规详细解读（前一日本时间日已核验上线）"
        note = "AIによる解説です。公式資料と適用関係をご確認ください。" if lang == "ja" else "AI辅助解读，请核查官方资料及适用范围。"
        line(heading, "h2")
        line(note)
        for feature, rid in digest.features:
            link(f"{feature.title(lang)} | {feature.verified_on}", feature.url(lang, rid))
    dash = dashboard_channel_url(digest.channel)
    link(c["dashboard"], dash + "&" + urlencode({"lang": lang}))
    if safe_http_url(manage_url):
        link(c["manage"], manage_url)
    line(c["disclaimer"])
    text = "\n".join(value for _, value in sections) + "\n"
    blocks = []
    for kind, value in sections:
        if kind == "link":
            label, url = value.split("\n", 1)
            blocks.append(f'<p><a href="{html.escape(url, quote=True)}">{html.escape(label)}</a></p>')
        elif kind == "strong":
            blocks.append(f"<p><strong>{html.escape(value)}</strong></p>")
        else:
            blocks.append(f"<{kind}>{html.escape(value)}</{kind}>")
    body = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1"></head>'
            '<body style="font-family:Arial,sans-serif;line-height:1.6;color:#17334d">'
            '<div style="max-width:680px;margin:auto;padding:20px">'
            + "".join(blocks) + "</div></body></html>")
    return subject, body, text
