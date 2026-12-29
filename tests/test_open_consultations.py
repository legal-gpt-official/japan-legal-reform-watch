from pathlib import Path
import sys
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fetch_updates as fu

S = next(s for s in fu.SOURCES if s["key"] == "egov")
DAY = "2026-12-29"
HTML = """<h2><a href="https://example.org/untrusted">省令案に対する意見募集</a></h2>
<span>募集中</span><dl><dt>案件番号</dt><dd>060261228</dd>
<dt>案の公示日</dt><dd>2026年12月28日</dd>NEW
<dt>受付締切日時</dt><dd>2027年1月26日12時0分</dd></dl>"""


class TestListing(unittest.TestCase):
    def test_strict(self):
        entries = fu.parse_open_cases((HTML*2).encode(), DAY)
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0]['link'], fu.EGOV_OPEN_CASE.format('060261228'))
        self.assertEqual(entries[0]['comment_deadline'], '2027-01-26T12:00:00+09:00')
        for bad in [HTML.replace("募集中","募集終了"), HTML.replace("26日","32日"),
                    HTML.replace('060261228','123'), HTML.replace('2026年','2028年'),
                    HTML + HTML.replace('省令案','別の資料'), '<script>'+HTML+'</script>']:
            self.assertEqual(fu.parse_open_cases(bad.encode(),DAY),[])

    def test_feed_access_denied(self):
        denial = urllib.error.HTTPError(S['url'],403,"Forbidden",{},None)
        prior = {"source_url":fu.EGOV_OPEN_CASE.format('060261228').replace('id=060261228&Mode=0','Mode=0&id=060261228')}
        for old in ([],[prior]):
            with patch.object(fu,'SOURCES',[S]), patch.object(fu,'load_existing',return_value=old), \
                    patch.object(fu,'save_json') as save, patch.object(fu,'save_json_document') as report, \
                    patch.object(fu,'http_get',side_effect=[denial,HTML.encode()]) as get:
                fu.run(10,False,DAY)
            self.assertEqual([c.args[0] for c in get.call_args_list],[S['url'],fu.EGOV_OPEN_LIST])
            row = report.call_args.args[1]['sources'][0]
            self.assertEqual(row['error_type'],'PartialCoverage')
            self.assertEqual(row['new_count'],0 if old else 1)
            self.assertEqual(len(save.call_args.args[1]),1)
            if not old:
                self.assertEqual(save.call_args.args[1][0]['first_seen_at'],DAY)
