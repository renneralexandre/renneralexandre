import os, json, urllib.request, subprocess, tempfile, collections, datetime, html, pathlib, sys
TOKEN=os.environ['SUMMARY_GITHUB_TOKEN']
USER='renneralexandre'
EMAILS={'renner.alexandre@gmail.com'}
OUT=pathlib.Path('assets/analytics')

def api(path):
    req=urllib.request.Request('https://api.github.com'+path,headers={'Authorization':'Bearer '+TOKEN,'Accept':'application/vnd.github+json','User-Agent':'engineering-analytics'})
    with urllib.request.urlopen(req,timeout=60) as r: return json.load(r)

def repos():
    page=1
    while True:
        rows=api(f'/user/repos?visibility=all&affiliation=owner,collaborator,organization_member&per_page=100&page={page}')
        yield from rows
        if len(rows)<100: break
        page+=1

def git(args,env):
    return subprocess.check_output(['git',*args],env=env,stderr=subprocess.DEVNULL,timeout=900)

def scan():
    if api('/user')['login'].lower()!=USER: raise RuntimeError('Token belongs to another account')
    allrepos={r['full_name']:r for r in repos()}
    for name in ['guizox/gymvoice']:
        if name not in allrepos: allrepos[name]=api('/repos/'+name)
    commits={}; langs=collections.Counter(); contributed=0; failed=0
    with tempfile.TemporaryDirectory() as tmp:
        ask=pathlib.Path(tmp)/'askpass.sh'
        ask.write_text('#!/bin/sh\ncase "$1" in *Username*) echo x-access-token;; *) printf "%s\\n" "$SUMMARY_GITHUB_TOKEN";; esac\n'); ask.chmod(0o700)
        env=dict(os.environ,GIT_ASKPASS=str(ask),GIT_TERMINAL_PROMPT='0',GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null')
        for i,(name,r) in enumerate(sorted(allrepos.items())):
            if r.get('size')==0: continue
            try:
                with tempfile.TemporaryDirectory(dir=tmp) as dest:
                    git(['clone','--bare','--filter=blob:none','--quiet','https://github.com/'+name+'.git',dest],env)
                    raw=git(['-C',dest,'log','--branches','--format=%H%x09%ae%x09%aI'],env).decode('utf-8','replace')
                    own={}
                    for line in raw.splitlines():
                        parts=line.split('\t')
                        if len(parts)==3 and parts[1].lower() in EMAILS: own[parts[0]]=parts[2][:10]
                    if own:
                        commits.update(own); contributed+=1
                        langs.update(api('/repos/'+name+'/languages'))
            except (subprocess.SubprocessError,OSError,ValueError):
                failed+=1
                print(f'Repository #{i+1}: scan incomplete',file=sys.stderr)
    if failed: raise RuntimeError(f'{failed} repository scans failed; previous cards preserved')
    return commits,langs,contributed

def svg(title,body,height=260):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="{height}" viewBox="0 0 800 {height}"><rect width="800" height="{height}" rx="12" fill="#1a1b26"/><g font-family="Arial,sans-serif"><text x="28" y="38" fill="#7aa2f7" font-size="22" font-weight="bold">{html.escape(title)}</text>{body}</g></svg>'

def bars(title,items):
    items=list(items); height=max(130,75+36*len(items)); peak=max([v for _,v in items]+[1]); body=''
    for i,(label,v) in enumerate(items):
        y=72+i*36; body+=f'<text x="28" y="{y+14}" fill="#c0caf5" font-size="13">{html.escape(str(label))}</text><rect x="155" y="{y}" width="{480*v/peak:.1f}" height="19" rx="4" fill="#7aa2f7"/><text x="650" y="{y+14}" fill="#c0caf5" font-size="13">{v:,}</text>'
    return svg(title,body,height)

def render(commits,langs,n):
    dates=list(commits.values()); years=collections.Counter(d[:4] for d in dates); months=collections.Counter(d[:7] for d in dates)
    now=datetime.date.today(); recent=[]
    for i in range(11,-1,-1):
        k=now.year*12+now.month-1-i; label=f'{k//12:04d}-{k%12+1:02d}'; recent.append((label,months[label]))
    body=''
    for i,(label,value) in enumerate([('Unique commits',len(commits)),('Repositories',n),('Active days',len(set(dates))) ]):
        x=135+265*i; body+=f'<text x="{x}" y="115" text-anchor="middle" fill="#7aa2f7" font-size="38" font-weight="bold">{value:,}</text><text x="{x}" y="145" text-anchor="middle" fill="#c0caf5" font-size="16">{label}</text>'
    body+=f'<text x="28" y="195" fill="#9aa5ce" font-size="12">All accessible remote branches · author email · unique SHA · {now.isoformat()} UTC</text>'
    cards={'overview':svg('Engineering Analytics',body,220),'yearly':bars('Commits by year',sorted(years.items())),'monthly':bars('Monthly commits · last 12 months',recent),'languages':bars('Repository languages · bytes',langs.most_common(8))}
    OUT.mkdir(parents=True,exist_ok=True)
    for name,content in cards.items(): (OUT/(name+'.svg')).write_text(content,encoding='utf-8')

if __name__=='__main__': render(*scan())
