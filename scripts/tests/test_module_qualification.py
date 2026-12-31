import copy
import importlib.util
import pathlib
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('qualification', pathlib.Path(__file__).resolve().parents[1] / 'check-module-qualification.py')
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)


class ModuleQualification(unittest.TestCase):
    def test_core_paths_fail_closed(self):
        for path in ('modules/field_wallet/src/a.cpp', q.UI+'src/FieldWalletBackend.cpp',
                     q.UI+'src/FieldWalletBackend.rep', q.UI+'flake.lock', q.UI+'cli/foo.cpp',
                     'sdk/cpp/include/field/client.hpp', 'ci/linux-all-routes-e2e.sh',
                     'scripts/demo/mock.py', 'unreviewed/new-code'):
            with self.subTest(path=path):
                self.assertFalse(q.permitted_change(path, None))
        for path in (q.UI+'src/qml/FieldWalletView.qml', q.UI+'tests/account_ui/tst_accounts.qml',
                     'sdk/cpp/examples/testimonial-demo/src/testimonial.cpp',
                     'sdk/cpp/examples/testimonial-demo/ui/src/TestimonialView.qml',
                     'programs/testimonial-v2/src/lib.rs', 'docs/GETTING_STARTED.md'):
            self.assertTrue(q.permitted_change(path, None))

    def test_versions_only(self):
        p=q.UI+'metadata.json'
        versions={'base': b'{"version":"0.2.0","dependencies":["field_wallet"]}',
                  'head': b'{"version":"0.2.1","dependencies":["field_wallet"]}'}
        self.assertTrue(q.permitted_change(p,lambda w,p:versions[w]))
        versions['head']=b'{"version":"0.2.1","dependencies":[]}'
        self.assertFalse(q.permitted_change(p,lambda w,p:versions[w]))
        p=q.UI+'src/FieldWalletPlugin.h'
        versions={'base':b'abc return QStringLiteral("0.2.0"); xyz','head':b'abc return QStringLiteral("0.2.1"); xyz'}
        self.assertTrue(q.permitted_change(p,lambda w,p:versions[w]))
        versions['head']+=b' privileged_change();'
        self.assertFalse(q.permitted_change(p,lambda w,p:versions[w]))

    def test_actual_tree_changes(self):
        with tempfile.TemporaryDirectory() as d:
            repo=pathlib.Path(d)
            def git(*args): return subprocess.check_output(['git','-C',d,*args],stderr=subprocess.DEVNULL).decode().strip()
            git('init');git('config','user.name','fixture');git('config','user.email','fixture@example.com')
            core=repo/'modules/field_wallet/core.cpp';core.parent.mkdir(parents=True);core.write_text('core')
            ui=repo/q.UI/'src/qml/view.qml';ui.parent.mkdir(parents=True);ui.write_text('old')
            git('add','.');git('commit','-m','base');base=git('rev-parse','HEAD')
            ui.write_text('new');git('add','.');git('commit','-m','UI only');head=git('rev-parse','HEAD')
            self.assertTrue(q.core_unchanged(repo,base,head))
            core.unlink();git('add','-A');git('commit','-m','delete core');head=git('rev-parse','HEAD')
            self.assertFalse(q.core_unchanged(repo,base,head))

    def test_job_not_just_workflow_success(self):
        rev='a'*40; workflow,job=q.MODULE_TESTS['field_wallet_ui']
        run={'head_sha':rev,'head_branch':'main','path':'.github/workflows/'+workflow,'status':'completed','conclusion':'success','event':'push','id':43}
        jobs={'jobs':[{'name':job,'conclusion':'success','status':'completed'}]}
        self.assertTrue(q.valid_run(run,rev,workflow,job,lambda _:jobs))
        for bad in ('skipped','failure','cancelled','neutral'):
            jobs['jobs'][0]['conclusion']=bad
            self.assertFalse(q.valid_run(run,rev,workflow,job,lambda _:jobs))
        jobs['jobs'][0]['conclusion']='success'
        for k,v in [('head_sha','b'*40),('head_branch','other'),('path','wrong'),('event','pull_request'),('conclusion','failure')]:
            changed=copy.deepcopy(run);changed[k]=v
            self.assertFalse(q.valid_run(changed,rev,workflow,job,lambda _:jobs))

    def test_module_jobs_exact(self):
        self.assertEqual(set(q.MODULE_TESTS),{'field_wallet_ui','testimonial','testimonial_ui'})
        self.assertEqual(len({w for w,_ in q.MODULE_TESTS.values()}),3)


if __name__ == '__main__':
    unittest.main()
