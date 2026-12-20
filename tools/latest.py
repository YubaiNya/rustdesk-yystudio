"""Find a newer, non-prerelease version. No secrets needed in compiler jobs."""
import json,os,re,subprocess
def get(path):
 return json.loads(subprocess.check_output(['gh','api','repos/'+path]))
def version(tag):
 if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',tag): raise ValueError('Unrecognised stable tag')
 return tuple(map(int,tag.split('.')))
def check():
 stable=get('rustdesk/rustdesk/releases/latest')
 v=stable['tag_name']
 if stable['draft'] or stable['prerelease'] or version(v)<(1,5,5):raise ValueError('Not a supported stable release')
 ref=get('rustdesk/rustdesk/commits/'+v)['sha']
 if not re.fullmatch('[0-9a-f]{40}',ref):raise ValueError('bad ref')
 # YYStudio uses a distinct patch number, preserving monotonic updates.
 prefix,patch=v.rsplit('.',1)
 v=f'{prefix}.{int(patch)+2}'
 repo=os.environ['GITHUB_REPOSITORY']
 releases=get(repo+'/releases?per_page=100')
 published=[version(x['tag_name']) for x in releases if not x['draft'] and not x['prerelease']]
 if any(tag>version(v) for tag in published):raise SystemExit('Upstream rollback requires review')
 do_build=version(v) not in published
 # Stop repeated compute after a failed build. A manual run can retry the same version.
 if os.environ.get('GITHUB_EVENT_NAME')=='schedule' and do_build:
  prev=get(repo+'/actions/workflows/build.yml/runs?per_page=80')['workflow_runs']
  for run in prev:
   if (v=='1.5.7' and str(run['id'])!=os.environ['GITHUB_RUN_ID'] and
       run['head_sha']==os.environ['GITHUB_SHA'] and run['conclusion']=='success'
       and run['event'] in ('push','workflow_dispatch')):
    print('The YLink acceptance build already exists.')
    do_build=False
    break
   if str(run['id'])==os.environ['GITHUB_RUN_ID'] or run['conclusion'] not in ('failure','timed_out'):continue
   if run['created_at']>stable['published_at'] and run['head_sha']==os.environ['GITHUB_SHA']:
    print('A previous build needs review. Re-run manually after correcting the issue.')
    do_build=False
    break
 print('Upstream',v,ref,'build',do_build)
 with open(os.environ['GITHUB_OUTPUT'],'a') as f:
  print('version='+v,'ref='+ref,'build='+str(do_build).lower(),sep='\n',file=f)
if __name__=='__main__':check()

