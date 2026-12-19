"""Export only current public keys to a private read-only container mount."""
import base64, contextlib, json, os, pathlib, re, sqlite3, sys, tempfile, time
def publish(source, target):
    uri=source.resolve().as_uri()+'?mode=ro'
    with contextlib.closing(sqlite3.connect(uri,uri=True,timeout=3)) as conn:
        conn.execute('PRAGMA query_only=ON')
        peers={str(i):base64.b64encode(pk).decode('ascii') for i,pk in conn.execute('SELECT id,pk FROM peer')
               if isinstance(pk,bytes) and len(pk)==32 and re.fullmatch('[0-9]{6,16}',str(i))}
    fd,temp=tempfile.mkstemp(prefix='.pub-',dir=target.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf8') as f:
            json.dump(peers,f,separators=(',',':'))
            f.flush()
            os.fsync(f.fileno())
        if os.name=='posix':
            os.chmod(temp,0o640)
            if os.getuid()==0:os.chown(temp,0,33)
        os.replace(temp,target)
    finally:
        if os.path.exists(temp):os.unlink(temp)
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--once':
        publish(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
    else:
        root=pathlib.Path('/opt/remote-desktop')
        while True:
            try:publish(root/'rustdesk/hbbs/db_v2.sqlite3',root/'database/yy-public/peers.json')
            except (OSError, sqlite3.Error) as ex:print(type(ex).__name__,file=sys.stderr,flush=True)
            time.sleep(15)
