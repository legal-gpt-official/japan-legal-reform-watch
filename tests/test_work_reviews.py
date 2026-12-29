import copy
from datetime import timedelta
import unittest
from test_work_editions import DAY, RAW, I, E
import work_editions as w
import work_reviews as r

TODAY = DAY + timedelta(days=1)
META = {k:v for k,v in dict(E,kind="impact").items() if k in r.META}


class ReviewTests(unittest.TestCase):
    def check(self, entry, protected=False, old=RAW, required=True):
        return r.screen({I:entry}, {I:old} if old else {}, {I:RAW},
                        {I:E} if protected else {}, {}, TODAY, {I} if required else set())

    def test_metadata_only(self):
        self.assertEqual(self.check(META,True),({I:META},{}))
        for bad in (dict(META,ja=E['ja']),dict(META,kind='rewrite'),dict(META,confidence='low'),
                    dict(META,stage_override='Enforcement Action'),dict(META,raw_content_hash="a"),
                    dict(META,written_at=str(DAY)),dict(META,impact_reason=''), dict(META,sources=[])):
            with self.assertRaises(ValueError):
                self.check(bad,True)
        with self.assertRaises(ValueError):
            self.check(META, old=None)
        with self.assertRaises(ValueError):
            self.check(META,old=dict(RAW,work_published_at=str(TODAY)))
        self.assertEqual(self.check(dict(META,raw_content_hash='d'*64), required=False),({},{}))

    def test_history_revision_does_not_become_new(self):
        import translate_updates as tu
        from send_alert_digests import select_new_items
        edited = dict(E,kind='rewrite')
        _,texts=self.check(edited)
        row=w.build.build_public_item(RAW,str(DAY),45,str(DAY))
        out,q=w.assemble([row],{I:copy.deepcopy(row)}, {I:RAW},{},texts,TODAY,{},tu.default_cache(),True,{I})
        self.assertFalse(q)
        r.verify_reviews(w.index(out),{},texts)
        self.assertNotIn("work_published_at",out[0])
        self.assertFalse(select_new_items(out,set(),TODAY+timedelta(days=10)))
        w.verify(out,{},texts,{I:RAW},[])

    def test_screening_never_reclassifies(self):
        item = dict(RAW,stage="Enacted",impact_level="Low")
        screen, handoff = r.build_lists({I:item},{I:RAW},{I:E},{},{},{},{"ja_stale_open":[I]},set(),TODAY)
        self.assertEqual(screen["items"][0]["impact_level"],"Low")
        self.assertTrue(screen["items"][0]["protected"])
        self.assertFalse(handoff["recent_reviewed"])
        item['impact_level']="High"
        screen, handoff = r.build_lists({I:item},{I:RAW},{I:E},{},{I:META},{},{},set(),TODAY)
        self.assertFalse(screen["items"])
        self.assertEqual(handoff["recent_reviewed"][0]["id"], I)
