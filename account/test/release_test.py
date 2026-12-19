from pathlib import Path
import unittest,tempfile,os,sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import latest
class Check(unittest.TestCase):
 def test_new_build(self):
  for published,expected in [('1.5.5','true'),('1.5.6','false')]:
   with tempfile.TemporaryDirectory() as temp:
    out=Path(temp)/'output'
    with patch.dict(os.environ,{'GITHUB_REPOSITORY':'example/repo','GITHUB_OUTPUT':str(out)}),patch.object(latest,'get',side_effect=[dict(tag_name='1.5.5',draft=False,prerelease=False),dict(sha='b'*40),[dict(tag_name=published,draft=False,prerelease=False)]]):
     latest.check()
    self.assertIn('version=1.5.6',out.read_text())
    self.assertIn('build='+expected,out.read_text())
if __name__=='__main__': unittest.main()
