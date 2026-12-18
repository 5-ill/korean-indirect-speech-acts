"""Synthetic corpus and mocked responses only; never access research transcripts/APIs."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "03_evaluation"))

import run_refusal_api_turns as run
import build_api_review_400 as review


class TurnRunTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.corpus = self.root/'synthetic-corpus'
        selections=[]
        for year,anchors in [(2024,[2,3,4,7]),(2025,[2,3])]:
            directory=self.corpus/str(year)
            directory.mkdir(parents=True)
            raw=[{'speaker_id':s,'form':f'Synthetic {i}'} for i,s in enumerate(['A','A','B','B','B','C','A','A'],1)]
            (directory/'SD-test.json').write_text(json.dumps({'document':[{'id':f'SYNTH{year}.1','utterance':raw}]}),encoding='utf-8')
            selections.append({'year':year,'file':'SD-test.json','dialogue_id':f'SYNTH{year}.1','targets':anchors})
        source=self.root/'source.json'
        source.write_text(json.dumps({'seed':20261119,'selections':selections}),encoding='utf-8')
        exclusions=self.root/'pilot_targets.jsonl'
        exclusions.write_text('',encoding='utf-8')
        self.args=argparse.Namespace(corpus=self.corpus,source_sample=source,seed=20261119,pilot_exclusions=exclusions,
            prompt=run.ROOT/'system_prompt.txt',output=self.root/'run')

    def tearDown(self): self.temp.cleanup()

    def prepared(self): return run.configure(self.args)

    def test_expansion_deduplication_and_frozen_seed(self):
        out,prompt,settings,tasks=self.prepared()
        self.assertEqual(settings['total'],5)
        self.assertEqual(settings['seed'],20261119)
        self.assertEqual([(t['target'],t['target_end']) for t in tasks if t['year']==2024],[(1,2),(3,5),(7,8)])
        target=next(t for t in tasks if t['target']==3)
        self.assertEqual(target['original_targets'],[3,4])
        self.assertEqual(target['target_ids'],[3,4,5])
        self.assertEqual(target['context_ids'],[1,2])
        self.assertNotIn('6. C:',target['input'])
        self.assertEqual(self.prepared()[3],tasks)
        self.args.seed=20261121
        with self.assertRaisesRegex(ValueError,'Seed differs'): self.prepared()

    def test_context_limit_and_missing_speaker(self):
        raw=[{'speaker_id':f'S{i%2}','form':str(i)} for i in range(40)]
        _,context,target=run.make_input(raw,30,31)
        self.assertEqual(context,list(range(11,31)))
        self.assertEqual(target,[31])
        with self.assertRaises(ValueError): list(run.spans([{'form':'missing speaker'}]))

    def test_changed_corpus_is_rejected(self):
        self.prepared()
        path=self.corpus/'2024/SD-test.json'
        data=json.loads(path.read_text())
        data['document'][0]['utterance'][0]['form']='changed'
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'content'): self.prepared()

    @staticmethod
    def response(*_):
        return {'model':run.MODELS['gpt'],'id':'synthetic-response','status':'completed',
                'output':[{'type':'message','content':[{'type':'output_text','text':'{"label":"거절 아님"}'}]}],
                'usage':{'input_tokens':20,'output_tokens':10}}

    def test_no_calls_until_execute_and_resume_without_double_billing(self):
        with patch.object(run,'call_api') as paid, redirect_stdout(io.StringIO()):
            out,prompt,settings,tasks=self.prepared()
            paid.assert_not_called()
        with patch.dict('os.environ',{'OPENAI_API_KEY':'synthetic-key'}), patch.object(run,'call_api',side_effect=self.response) as paid, redirect_stdout(io.StringIO()):
            run.run_provider('gpt',tasks,prompt,settings,out,16)
            self.assertEqual(paid.call_count,5)
            run.run_provider('gpt',tasks,prompt,settings,out,16)
            self.assertEqual(paid.call_count,5)
        records=run.load_checkpoint(out/'gpt',tasks)
        self.assertTrue(all(r['target_end']>=r['target'] for r in records))
        self.assertFalse((out/'gpt/pending_request.json').exists())

    def test_budget_guard_and_unknown_billing_guard(self):
        out,prompt,settings,tasks=self.prepared()
        with patch.dict('os.environ',{'OPENAI_API_KEY':'synthetic-key'}), patch.object(run,'call_api') as paid, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,'spend guard'):
                run.run_provider('gpt',tasks,prompt,settings,out,0.001)
            paid.assert_not_called()
        with patch.dict('os.environ',{'OPENAI_API_KEY':'synthetic-key'}), patch.object(run,'call_api',side_effect=RuntimeError('synthetic network failure')) as paid, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,'network failure'): run.run_provider('gpt',tasks,prompt,settings,out,16)
            with self.assertRaisesRegex(RuntimeError,'unconfirmed paid request'): run.run_provider('gpt',tasks,prompt,settings,out,16)
            self.assertEqual(paid.call_count,1)

    def test_new_review_has_complete_target_range(self):
        out,prompt,settings,tasks=self.prepared()
        for provider in ['gpt','claude']:
            (out/provider).mkdir()
            rows=[{**{k:v for k,v in t.items() if k!='input'},'status':'valid','label':'거절 아님',
                   'prediction':{'label':'거절 아님'},'model':run.MODELS[provider]} for t in tasks]
            (out/provider/'attempts.jsonl').write_text('\n'.join(json.dumps(r) for r in rows),encoding='utf-8')
        with redirect_stdout(io.StringIO()): review.build(out,5)
        manifest=json.loads((out/'review_400_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['seed'],20261120)
        self.assertEqual(manifest['group_counts'],{'3':5})
        self.assertEqual(len(manifest['records']),5)
        for row in manifest['records']:
            self.assertEqual(row['target_ids'],list(range(row['target'],row['target_end']+1)))
            self.assertNotIn('prediction',row)
            self.assertNotIn('input',row)


if __name__=='__main__': unittest.main()
