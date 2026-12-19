import unittest,sqlite3,tempfile,pathlib,subprocess,sys,json,base64,os
root=pathlib.Path(__file__).resolve().parents[1]
class TestIndex(unittest.TestCase):
 def test_public_index(self):
  with tempfile.TemporaryDirectory() as d:
   key=os.urandom(32);base=pathlib.Path(d)
   original=base/'id.db'
   target=base/'public.json'
   db=sqlite3.connect(original)
   db.execute('create table peer(id text,pk blob,uuid blob,note text)')
   db.executemany("insert into peer values (?,?,randomblob(16),'not public')",[('123123123',key),('abc',key),('222333',b'bad')])
   db.commit()
   db.close()
   run=lambda:subprocess.run([sys.executable,'-B',str(root/'server/public_index.py'),'--once',str(original),str(target)],capture_output=True)
   self.assertEqual(run().returncode,0)
   self.assertEqual(json.loads(target.read_text()),{'123123123':base64.b64encode(key).decode()})
   db=sqlite3.connect(original)
   db.execute("delete from peer")
   db.commit()
   db.close()
   self.assertEqual(run().returncode,0)
   self.assertEqual(target.read_text().strip(),'{}')
   db.close()
if __name__=='__main__':unittest.main()
