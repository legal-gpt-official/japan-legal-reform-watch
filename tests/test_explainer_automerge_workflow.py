"""Guard the privileged safe-auto-merge workflow against JS syntax regressions.

The PR checks run this offline with Node (installed on GitHub-hosted runners).
No external GitHub API calls and no actual merges are performed.
"""
from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/explainer-safe-automerge.yml"


def github_script() -> str:
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    candidates = [i for i, line in enumerate(lines) if line.strip() == "script: |"]
    if len(candidates) != 1:
        raise AssertionError("Expected exactly one inline github-script JavaScript block")
    out = []
    for line in lines[candidates[0] + 1:]:
        if not line.strip():
            out.append("")
        elif line.startswith("            "):
            out.append(line[12:])
        else:
            break
    if not out:
        raise AssertionError("No auto-merge JavaScript")
    return "\n".join(out) + "\n"


class SafeAutoMergeWorkflowTests(unittest.TestCase):
    def test_javascript_parses_before_release(self):
        result = subprocess.run(
            ["node", "--input-type=module", "--check"],
            input="async function githubScript(github, context, core) {\n" + github_script() + "\n}\n",
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_approval_and_sha_pinned_ci_guard(self):
        source = github_script()
        for fragment in (
            "legal-content-verified",
            "pr.head.sha",
            "checks[0].conclusion !== 'success'",
            "j.conclusion === 'success'",
            "sha:pr.head.sha",
            "pr.draft",
            "pr.head.repo?.full_name",
            "createWorkflowDispatch",
            "publish-explainer-pages.yml",
        ):
            self.assertIn(fragment, source)

    def test_default_branch_owner_comment_only(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("  pull_request_target:", workflow)
        self.assertIn("  issue_comment:\n    types: [created]", workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertIn("github.event.comment.author_association == 'OWNER'", workflow)
        self.assertIn("format('{0}', github.event.sender.id) == '262509054'", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn('cron: "10 */4 * * *"', workflow)

    def test_comment_requests_are_owner_only_and_sha_bound(self):
        source = github_script()
        harness = """
          const source = SCRIPT_SOURCE;
          const AsyncFunction = Object.getPrototypeOf(async function(){}).constructor;
          const fn = new AsyncFunction("github","context","core",source);
          const owner="legal-gpt-official", repo="japan-legal-reform-watch";
          const head="a".repeat(40), other="b".repeat(40);
          const pr={number:17, state:"open", draft:false, base:{ref:"main"},
            head:{sha:head, repo:{full_name:owner+"/"+repo}}, labels:[{name:"legal-content-verified"}]};
          const c={id:22,body:"JLRW_MERGE_VERIFIED "+head,user:{type:"User",id:262509054},author_association:"OWNER"};
          const event={action:"created",sender:{id:262509054},issue:{number:17,state:"open",pull_request:{}},comment:c};
          let saved={...c,issue_url:"https://api.github.com/repos/"+owner+"/"+repo+"/issues/17"};
          const calls=[], dispatches=[];
          const gh={rest:{
            issues:{getComment:async()=>({data:saved})},
            pulls:{get:async()=>({data:pr}),list:()=>{},listFiles:()=>{},merge:async(a)=>{calls.push(a);return {data:{merged:true}};}},
            actions:{listWorkflowRunsForRepo:()=>{},listJobsForWorkflowRun:()=>{},listWorkflowRuns:async()=>({data:{workflow_runs:[]}}),
              createWorkflowDispatch:async(a)=>{dispatches.push(a);}}
          },paginate:async function(action){
            if(action===this.rest.pulls.list)throw Error("Comment must never scan unrelated PRs");
            if(action===this.rest.pulls.listFiles)return [{filename:"data/explainers/sample.json"}];
            if(action===this.rest.actions.listWorkflowRunsForRepo)return [{id:1,name:"Pull request checks",head_sha:head,status:"completed",conclusion:"success",created_at:"2026-12-10T00:00:00Z"}];
            if(action===this.rest.actions.listJobsForWorkflowRun)return [{name:"tests",conclusion:"success"}];
            throw Error("Unexpected API");
          }};
          const run=async()=>fn(gh,{repo:{owner,repo},eventName:"issue_comment",payload:event},{info:()=>{},warning:()=>{}});
          await run();
          if(calls.length!==1||calls[0].pull_number!==17||calls[0].sha!==head||dispatches.length!==2)throw Error("Valid command failed");
          calls.length=0;dispatches.length=0;
          event.sender.id=8;await run();event.sender.id=262509054;
          c.author_association="MEMBER";await run();c.author_association="OWNER";
          c.user.type="Bot";await run();c.user.type="User";
          c.body="JLRW_MERGE_VERIFIED "+other;saved={...saved,body:c.body};await run();
          c.body="JLRW_MERGE_VERIFIED "+head;saved={...saved,body:"edited"};await run();
          saved={...saved,body:c.body,issue_url:saved.issue_url.replace("/17","/18")};await run();
          saved={...saved,issue_url:saved.issue_url.replace("/18","/17")};
          pr.draft=true;await run();pr.draft=false;
          pr.labels=[];await run();pr.labels=[{name:"legal-content-verified"}];
          c.body+=" extra";saved={...saved,body:c.body};await run();
          if(calls.length||dispatches.length)throw Error("Rejected command caused a write");
        """.replace("SCRIPT_SOURCE", json.dumps(source))
        result = subprocess.run(["node", "--input-type=module"], input=harness,
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_pinned_review_gate_is_opt_in_and_applies_to_all_paths(self):
        source = github_script()
        harness = """
          const source=SCRIPT_SOURCE;
          const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
          const fn=new AsyncFunction("github","context","core",source);
          const owner="legal-gpt-official",repo="japan-legal-reform-watch";
          const head="a".repeat(40), old="b".repeat(40);
          const pr={number:17,state:"open",draft:false,base:{ref:"main"},
            head:{sha:head,repo:{full_name:owner+"/"+repo}},labels:[{name:"legal-content-verified"}]};
          const stamp="2026-12-10T08:00:00Z";
          const pin={id:9,body:"JLRW_MERGE_VERIFIED "+head,user:{type:"User",id:262509054},
            author_association:"OWNER",issue_url:"https://api.github.com/repos/"+owner+"/"+repo+"/issues/17",
            created_at:stamp,updated_at:stamp};
          let rows=[],saved=pin;
          const calls=[];
          const gh={rest:{
            pulls:{get:async()=>({data:pr}),list:()=>{},listFiles:()=>{},merge:async(a)=>{calls.push(a);return {data:{merged:true}};}},
            issues:{listComments:()=>{},getComment:async()=>({data:saved})},
            actions:{listWorkflowRunsForRepo:()=>{},listJobsForWorkflowRun:()=>{},listWorkflowRuns:async()=>({data:{workflow_runs:[]}}),
            createWorkflowDispatch:async()=>{}}
          },paginate:async function(action){
            if(action===this.rest.pulls.list)return [pr];
            if(action===this.rest.pulls.listFiles)return [{filename:"data/explainers/mock.json"}];
            if(action===this.rest.actions.listWorkflowRunsForRepo)return [{id:1,name:"Pull request checks",head_sha:head,status:"completed",conclusion:"success",created_at:stamp}];
            if(action===this.rest.actions.listJobsForWorkflowRun)return [{name:"tests",conclusion:"success"}];
            if(action===this.rest.issues.listComments)return rows;
            throw Error("Unexpected API");
          }};
          const run=async(eventName)=>fn(gh,{repo:{owner,repo},eventName},{info:()=>{},warning:()=>{}});
          delete process.env.JLRW_REQUIRE_PINNED_REVIEW;
          await run("schedule");
          if(calls.length!==1)throw Error("Legacy Muse path changed");
          calls.length=0;process.env.JLRW_REQUIRE_PINNED_REVIEW="true";
          for(const trigger of ["schedule","workflow_run","workflow_dispatch"])await run(trigger);
          rows=[{...pin,body:"JLRW_MERGE_VERIFIED "+old}];await run("schedule");
          rows=[{...pin,user:{type:"User",id:7}}];await run("schedule");
          rows=[{...pin,updated_at:"2026-12-10T08:01:00Z"}];await run("schedule");
          rows=[pin];saved={...pin,body:"revoked"};await run("schedule");
          if(calls.length)throw Error("Unpinned or changed review merged");
          saved=pin;
          await run("schedule");await run("workflow_run");await run("workflow_dispatch");
          if(calls.length!==3||calls.some(c=>c.sha!==head))throw Error("Exact head review not accepted");
        """.replace("SCRIPT_SOURCE", json.dumps(source))
        result = subprocess.run(["node", "--input-type=module"], input=harness,
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_policy_with_mocked_github_api(self):
        source = github_script()
        # Run the real script through mocked API methods. A labelled, same-repo,
        # non-draft PR with an exact head SHA and successful tests may merge;
        # stale CI, draft, foreign code and no label must never merge.
        harness = """
          const source = SCRIPT_SOURCE;
          const AsyncFunction = Object.getPrototypeOf(async function(){}).constructor;
          const calls = [];
          const dispatches = [];
          const head = "1111111111111111111111111111111111111111";
          let ciHead = head;
          let failPublish = false;
          let pending = [];
          let lookupFails = false;
          let revokeBeforeMerge = false;
          let ciConclusion = "success";
          let changedFiles = [{filename:"data/explainers/mock.json"}];
          const pr = {
            number: 999, draft: false, state: "open",
            base: {ref:"main"}, head: {sha:head, repo:{full_name:"unit/repo"}},
            labels:[{name:"legal-content-verified"}]
          };
          const github = {
            rest: {
              pulls:{
                list:()=>{},listFiles:()=>{},
                get:async()=>({data:revokeBeforeMerge ? {...pr, labels:[]} : pr}),
                merge:async(args)=>{calls.push(args);return {data:{merged:true}};}
              },
              actions:{
                listWorkflowRunsForRepo:()=>{},listJobsForWorkflowRun:()=>{},
                listWorkflowRuns:async()=>{if(lookupFails)throw Error("lookup failed");return {data:{workflow_runs:pending}};},
                createWorkflowDispatch:async(args)=>{dispatches.push(args); if(failPublish && args.workflow_id==="publish-explainer-pages.yml")throw Error("publish dispatch failed");}
              }
            },
            paginate:async function(action) {
              if(action===this.rest.pulls.list)return [pr];
              if(action===this.rest.pulls.listFiles)return changedFiles;
              if(action===this.rest.actions.listWorkflowRunsForRepo)return [{
                id:777,name:"Pull request checks",head_sha:ciHead,
                conclusion:ciConclusion,status:"completed",created_at:"2026-11-12T00:00:00Z"
              }];
              if(action===this.rest.actions.listJobsForWorkflowRun)return [{name:"tests",conclusion:"success"}];
              throw Error("Unexpected API");
            }
          };
          const fn=new AsyncFunction("github","context","core",source);
          const run=async()=>fn(github,{repo:{owner:"unit",repo:"repo"}},{info:()=>{},warning:()=>{}});
          await run();
          if(calls.length!==1 || calls[0].sha!==head)throw Error("Valid PR should merge once at exact head");
          if(dispatches.length!==2 || dispatches[0].workflow_id!=="publish-explainer-pages.yml" || dispatches[1].workflow_id!=="explainer-pipeline.yml")throw Error("Successful merge must dispatch Publish and ledger exactly once each");
          dispatches.length=0;
          calls.length=0;
          failPublish=true;
          let failed=false;
          try { await run(); } catch(e) { failed=true; }
          if(!failed || calls.length!==1 || dispatches.length!==2 || dispatches[1].workflow_id!=="explainer-pipeline.yml")throw Error("Failed Publish dispatch must still trigger ledger recovery");
          failPublish=false;
          dispatches.length=0;
          calls.length=0;
          pending=[{status:"pending",head_branch:"main",path:".github/workflows/publish-explainer-pages.yml"}];
          await run();
          if(calls.length!==1||dispatches.length!==1||dispatches[0].workflow_id!=="explainer-pipeline.yml")
            throw Error("Pending publisher should coalesce while preserving ledger");
          dispatches.length=0; calls.length=0;
          pending[0].status="in_progress";
          await run();
          if(dispatches.length!==2)throw Error("Active publisher may have checked out before merge");
          dispatches.length=0; calls.length=0;
          lookupFails=true;
          await run();
          if(dispatches.length!==2)throw Error("Uncertain publisher lookup must not suppress dispatch");
          lookupFails=false; pending=[];
          dispatches.length=0;
          calls.length=0;
          pr.labels=[];
          await run();
          if(calls.length || dispatches.length)throw Error("Unlabelled PR merged or published");
          pr.labels=[{name:"legal-content-verified"}];
          revokeBeforeMerge=true;
          await run();
          if(calls.length || dispatches.length)throw Error("Revoked review label accepted");
          revokeBeforeMerge=false;
          pr.draft=true;
          await run();
          if(calls.length || dispatches.length)throw Error("Draft PR merged or published");
          pr.draft=false;
          pr.head.repo.full_name="fork/repo";
          await run();
          if(calls.length || dispatches.length)throw Error("Foreign PR merged or published");
          pr.head.repo.full_name="unit/repo";
          ciHead="2222222222222222222222222222222222222222";
          await run();
          if(calls.length || dispatches.length)throw Error("Stale-head CI was accepted");
          ciHead=head;
          ciConclusion="failure";
          await run();
          if(calls.length || dispatches.length)throw Error("Failed CI was accepted");
          ciConclusion="success";
          changedFiles=[{filename:"data/explainers/mock.json"},{filename:".github/workflows/unsafe.yml"}];
          await run();
          if(calls.length || dispatches.length)throw Error("Mixed code and dossier files were accepted");
        """.replace("SCRIPT_SOURCE", json.dumps(source))
        result = subprocess.run(
            ["node", "--input-type=module"],
            input=harness, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
