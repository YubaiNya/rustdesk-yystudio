from pathlib import Path
import unittest,tempfile,os,sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import latest
class Check(unittest.TestCase):
 def test_new_build(self):
  for published,expected in [('1.5.6','true'),('1.5.7','false')]:
   with tempfile.TemporaryDirectory() as temp:
    out=Path(temp)/'output'
    with patch.dict(os.environ,{'GITHUB_REPOSITORY':'example/repo','GITHUB_OUTPUT':str(out)}),patch.object(latest,'get',side_effect=[dict(tag_name='1.5.5',draft=False,prerelease=False),dict(sha='b'*40),[dict(tag_name=published,draft=False,prerelease=False)]]):
     latest.check()
    self.assertIn('version=1.5.7',out.read_text())
    self.assertIn('build='+expected,out.read_text())
 def test_first_account_release_needs_acceptance(self):
  import publish
  self.assertFalse(publish.can_release('1.5.6','workflow_run'))
  self.assertTrue(publish.can_release('1.5.6','workflow_dispatch'))
  self.assertFalse(publish.can_release('1.5.7','workflow_run'))
  self.assertTrue(publish.can_release('1.5.7','workflow_dispatch'))
  self.assertEqual(set(publish.expected),{'windows','android'})
if __name__=='__main__': unittest.main()
