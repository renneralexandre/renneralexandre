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
    for name in os.environ.get('ANALYTICS_EXTRA_REPOS', '').replace(',', ' ').split():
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

def snake(dates, now):
    counts = collections.Counter(str(d)[:10] for d in dates)
    start = now - datetime.timedelta(days=364)
    start -= datetime.timedelta(days=(start.weekday()+1)%7)
    weeks = (now-start).days//7+1
    step, size, x0, y0 = 15, 12, 20, 62
    width, height = x0*2+weeks*step, 225
    colors = ['#292e42','#0e4429','#006d32','#26a641','#56d364']
    cells, points, labels = [], [], []
    last_month = None
    for w in range(weeks):
        first = start + datetime.timedelta(days=w*7)
        if first.month != last_month:
            labels.append(f'<text x="{x0+w*step}" y="53" fill="#a9b1d6" font-size="10">{first.strftime("%b")}</text>')
            last_month = first.month
        for d in range(7):
            day = first + datetime.timedelta(days=d)
            if day > now: continue
            n = counts[day.isoformat()]
            level = 0 if not n else 1 if n<3 else 2 if n<8 else 3 if n<20 else 4
            x,y = x0+w*step,y0+d*step
            cells.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="2" fill="{colors[level]}"><title>{day.isoformat()}: {n} commits</title></rect>')
        for d in (range(7) if w%2==0 else range(6,-1,-1)):
            if first+datetime.timedelta(days=d)<=now:
                points.append((x0+w*step+size/2,y0+d*step+size/2))
    route = points + list(reversed(points[:-1]))
    path = 'M '+' L '.join(f'{x:g},{y:g}' for x,y in route)
    import math
    length = sum(math.hypot(x-u,y-v) for (u,v),(x,y) in zip(route,route[1:]))
    # A single continuous stroke, with a static visible fallback.
    tail = 65
    animation = f'<path d="{path}" fill="none" stroke="#bb9af7" stroke-width="9" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{tail} {length-tail}" stroke-dashoffset="0"><animate attributeName="stroke-dashoffset" from="0" to="{-length}" dur="55s" repeatCount="indefinite"/></path>'
    total = sum(n for day,n in counts.items() if start.isoformat()<=day<=now.isoformat())
    active = sum(1 for day,n in counts.items() if n and start.isoformat()<=day<=now.isoformat())
    legend = ''.join(f'<rect x="{width-100+i*15}" y="184" width="12" height="12" rx="2" fill="{c}"/>' for i,c in enumerate(colors))
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"><rect width="100%" height="100%" rx="12" fill="#1a1b26"/><g font-family="Arial,sans-serif"><text x="20" y="29" fill="#7aa2f7" font-size="18" font-weight="bold">Engineering Snake · {total:,} commits · {active} active days</text>{"".join(labels)}{"".join(cells)}{animation}{legend}<text x="20" y="194" fill="#c0caf5" font-size="12">All accessible branches · unique authored commits</text><text x="20" y="212" fill="#a9b1d6" font-size="11">{start.isoformat()} to {now.isoformat()}</text></g></svg>'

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
    cards['snake']=snake(dates,now)
    OUT.mkdir(parents=True,exist_ok=True)
    for name,content in cards.items(): (OUT/(name+'.svg')).write_text(content,encoding='utf-8')

if __name__=='__main__': render(*scan())
