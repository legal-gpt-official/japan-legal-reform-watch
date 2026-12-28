import copy
from datetime import date, timedelta
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import work_editions as w

DAY = date(2026,12,29)
I = "raw-0000000000000001"
RAW = {"id":I, "title_ja":"新制度の公表", "source_url":"https://www.meti.go.jp/news/test",
       "raw_content_hash":"a"*64, "first_seen_at":str(DAY), "source_type":"ministry_html",
       "source_name":"METI", "published_at":str(DAY)}
E = {"en": {"title_en":"New filing procedure", "summary_en":"The ministry announced a new filing procedure.",
            "business_impact_en":"Applicants must use the new form.", "recommended_action_en":"Check the form before filing."},
     "ja":{"summary_ja":"新しい申請手続を公表。","business_impact_ja":"様式が変わる。","recommended_action_ja":"申請前に担当者が様式を確認。"},
     "zh":{"title":"新的申请手续","summary":"公布新申请手续。","business_impact":"申请表有变。","recommended_action":"申请前核对表格。"},
     "sources":[RAW["source_url"]],"provisions":"申請要領第1項","unverified":"なし","evidence":"official_text",
     "review_note":"対象と期日を原文と照合済み","impact_level":"High","impact_reason":"申請に新しい必須様式","confidence":"high",
     "written_at":str(DAY+timedelta(days=1)),"raw_content_hash":RAW["raw_content_hash"]}


class Rules(unittest.TestCase):
    def test_early_and_late(self):
        self.assertFalse(w.eligible(RAW,E,DAY))
        self.assertFalse(w.eligible(RAW,dict(E,written_at=str(DAY)),DAY))
        self.assertTrue(w.eligible(RAW,E,DAY+timedelta(days=1)))
        self.assertTrue(w.eligible(RAW,E,DAY+timedelta(days=30)))
        self.assertFalse(w.eligible(dict(RAW,raw_content_hash="b"*64),E,DAY+timedelta(days=1)))

    def test_duplicate_refused(self):
        with self.assertRaises(ValueError):
            w.index([RAW, RAW])
        with tempfile.TemporaryDirectory() as tmp:
            for key in ('a','b'):
                (Path(tmp)/f"2026-12-30-{key}.json").write_text(json.dumps({I:E}))
            with self.assertRaises(ValueError):
                w.edition_files(Path(tmp))

    def test_provider_blocks_and_order(self):
        path = ROOT/'.github/workflows'
        s=(path/'daily-update.yml').read_text()
        for step in ('english_ai','japanese_ai','chinese_ai'):
            self.assertIn('id: '+step+'\n        if: ${{ false }}',s)
        for p in path.glob("*.yml"):
            src=p.read_text()
            if p.name!='daily-update.yml' and any(k in src for k in ('secrets.OPENAI_API_KEY','secrets.ANTHROPIC_API_KEY')):
                self.assertIn('    if: ${{ false }}\n    runs-on:',src,p.name)
        order=['python scripts/build_public_data.py','python scripts/work_editions.py','python scripts/quality_gate.py --mode',
               'python scripts/work_editions.py --verify','name: Build public pages','name: Commit and push updated data',
               'python scripts/request_pages_deployment.py','python scripts/work_live_gate.py','python scripts/send_alert_digests.py']
        self.assertEqual([s.index(x) for x in order],sorted(s.index(x) for x in order))
        late=(path/'work-catchup.yml').read_text()
        for x in ('send_alert_digests','API_KEY','fetch_updates.py'):
            self.assertNotIn(x,late)


class Release(unittest.TestCase):
    def produce(self, editions, old=None, days=1, strict=False):
        import summarize_updates as su
        import translate_updates as tu
        row=w.build.build_public_item(RAW,str(DAY),45,str(DAY))
        with patch.object(su,'provider_client',side_effect=AssertionError), patch.object(tu,'provider_client',side_effect=AssertionError):
            return w.assemble([row],old or {},{I:RAW},{},copy.deepcopy(editions),DAY+timedelta(days=days),{},tu.default_cache(),strict)

    def test_queue_and_recovery(self):
        for ed,days in (({},1),({I:E},0),({I:dict(E,raw_content_hash='c'*64)},1)):
            out,queue=self.produce(ed,days=days)
            self.assertEqual(out,[])
            self.assertEqual(queue[0]['id'],I)
        out,q=self.produce({I:E},strict=True)
        self.assertFalse(q)
        self.assertEqual(out[0]['impact_level'],'High')
        self.assertEqual(out[0]['first_seen_at'],str(DAY))
        self.assertEqual(out[0]['work_published_at'],E['written_at'])
        w.verify(out,{}, {I:E},{I:RAW},[])
        again,_=self.produce({I:E},w.index(out),days=7)
        self.assertEqual(again,out)
        out[0].pop('translations')
        with self.assertRaises(ValueError):
            w.verify(out,{}, {I:E},{I:RAW},[])

    def test_incomplete_or_untrusted(self):
        for bad in (dict(E,confidence="low"),dict(E,impact_level="Critical"),dict(E,ja={}),
                    dict(E,sources=["https://example.com"]),dict(E,review_note=""),dict(E,zh={})):
            with self.assertRaises(ValueError):
                self.produce({I:bad},strict=True)
        with self.assertRaises(ValueError):
            w.validate(I,E,dict(RAW,source_type='law_api'))

    def test_retention(self):
        from send_alert_digests import select_new_items,next_state
        today=DAY+timedelta(days=10)
        item=dict(RAW,work_published_at=str(today))
        self.assertFalse(select_new_items([RAW],set(),today))
        for n in range(7):
            self.assertEqual(select_new_items([item],set(),today+timedelta(days=n)),[item])
        state=set(next_state([item],set(),[I],today))
        self.assertEqual(state,{I})
        self.assertFalse(select_new_items([item],state,today+timedelta(days=1)))
        self.assertFalse(select_new_items([item],set(),today+timedelta(days=7)))

    def test_verify_live(self):
        import work_live_gate as live
        for code,content,expected in [(200,b'new',True),(200,b'old',False),(503,b'new',False)]:
            reply=MagicMock()
            reply.__enter__.return_value=reply
            reply.status_code=code
            reply.iter_content.return_value=[content]
            with patch.object(Path,'read_bytes',return_value=b'new'):
                self.assertEqual(live.matches('data/example.json',lambda *a,**kw:reply),expected)

    def test_peak_day_holds_today_and_releases_only_reviewed(self):
        import translate_updates as tu
        raw = {}
        rows = []
        entries = {}
        today = DAY + timedelta(days=1)
        for n in range(150):
            i = f"raw-{n:016x}"
            r = dict(RAW, id=i, first_seen_at=str(today if n>=120 else DAY))
            raw[i] = r
            rows.append(w.build.build_public_item(r,str(today),45,str(today)))
            if n < 110:
                entries[i] = E
        public, q = w.assemble(rows,{},raw,{},entries,today,{},tu.default_cache(),True)
        self.assertEqual(set(w.index(public)),set(entries))
        self.assertEqual(set(w.index(q)),set(raw)-set(entries))
        self.assertEqual(len(q),40)
        w.verify(public,{},entries,raw,q)

    def test_mail_checkpoint_is_isolated(self):
        s=(ROOT/'.github/workflows/daily-update.yml').read_text().split('name: Save confirmed digest state')[1].split('- name:')[0]
        self.assertIn('git commit --only',s)
        self.assertIn('-- data/alert_digest_state.json',s)
        self.assertNotIn('git add',s)

    def test_research_is_version_bound_and_separate(self):
        import work_research as research
        import official_source_evidence as source
        law = dict(RAW,id="raw-0000000000000002",source_type="law_api")
        cache = {I:dict(source_url=RAW["source_url"],raw_hash=RAW["raw_content_hash"],
                        extraction_version=source.EXTRACTION_VERSION,documents=[{"excerpt":"old"}])}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(research.prepare([law, RAW],cache,str(DAY),folder),([law["id"]],[]))
            path = folder / (I+".json")
            self.assertTrue(w.read(path)["documents"])
            newer = dict(RAW,raw_content_hash="d"*64)
            self.assertEqual(research.prepare([newer],cache,str(DAY),folder),([],[I]))
            self.assertNotIn("documents",w.read(path))
            self.assertFalse((folder/(law["id"]+".json")).exists())
            with self.assertRaises(ValueError):
                research.prepare([dict(RAW,id="../invalid")],cache,str(DAY),folder)

    def test_expired_text_does_not_block_other_editions_or_go_to_mail(self):
        from send_alert_digests import select_new_items
        import quality_audit as qa
        old = w.index(self.produce({I:E})[0])
        with patch.object(qa,"audit",return_value={"found":{"ja_stale_open":[I]}}):
            with self.assertRaises(ValueError):
                self.produce({I:E},old,2,strict={I})
            public, queue = self.produce({I:E},old,2,strict=set())
        self.assertTrue(public[0]["work_withheld"])
        self.assertNotIn("summary_ja", public[0])
        self.assertNotIn("translations", public[0])
        self.assertEqual(queue[0]["reason"],"audit:ja_stale_open")
        self.assertEqual(select_new_items(public,set(),DAY+timedelta(days=2)),[])
