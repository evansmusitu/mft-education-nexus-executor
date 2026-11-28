"""Authority-side readback, not candidate certification. No global clean-room verdict."""
import hashlib,json,pathlib,zipfile,sys,stat,re,os,subprocess,venv,shutil
ROOT=pathlib.Path(sys.argv[1]).resolve()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def norm(n):return re.sub(r'[-_.]+','-',n).lower()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def zread(z,p):return json.loads(z.read(p))
def safe(z):
    require(z.testzip() is None,'CRC')
    names=z.namelist();require(len(names)==len(set(names)),'duplicate members')
    for i in z.infolist():
        p=pathlib.PurePosixPath(i.filename)
        require(not p.is_absolute() and '..' not in p.parts and '\\' not in i.filename and ':' not in i.filename and not stat.S_ISLNK(i.external_attr>>16),'unsafe ZIP path')
    return names
def tree(p):
    return {f.relative_to(p).as_posix():{'sha256':sha(f),'bytes':f.stat().st_size} for f in p.rglob('*') if f.is_file()}
def run(args,log,env=None,cwd=None):
    with (ROOT/log).open('wb') as f:
        r=subprocess.run([str(x) for x in args],stdout=f,stderr=subprocess.STDOUT,env=env,cwd=cwd,timeout=240)
    require(r.returncode==0,log+' exit '+str(r.returncode))
    return (ROOT/log).read_text(encoding='utf8',errors='replace').strip()
r={'schema':'mft.nexus.cr001.retained_substrate_authority_readback.v1','run_id':os.getenv('GITHUB_RUN_ID'),'attempt':os.getenv('GITHUB_RUN_ATTEMPT'),'authority_workflow_commit':os.getenv('GITHUB_SHA'),'historical_lock_modified':False,'global_cleanroom_pass':False,'production_authorized':False,'passed':False}
try:
    require(sys.version_info[:3]==(3,12,10) and os.name=='nt','host')
    kit=ROOT/'kit.zip';require(sha(kit)=='ec524f9dac5814381823dcb5c4acc2fdccec64d90799943e9db2b5aa9a28acc2','kit hash')
    with zipfile.ZipFile(kit) as z:
        safe(z);lock=z.read('requirements.lock');targets=zread(z,'targets.json')
        require(hashlib.sha256(lock).hexdigest()=='11a8ed336b9deb597b20fa13067e36ce67c510b27bfd5635f66b32cee1737480','lock hash')
        require(hashlib.sha256(z.read('probe.py')).hexdigest()=='ff17fc6c738f1bc5d20d768609d576b03f2189c3ebacb2a2f48b46fae44a46b3','probe hash')
    pins={}
    for l in lock.decode().splitlines():
        m=re.fullmatch(r'(.+?)==(\S+) --hash=sha256:([a-f0-9]{64})',l);require(m,'lock grammar')
        n,v,h=m.groups();n=norm(n);require(n not in pins,'duplicate pin');pins[n]=(v,h)
    require(len(pins)==141 and len(targets)==35,'original cardinality')
    graph=ROOT/'graph.zip'
    with zipfile.ZipFile(graph) as z:
        names=safe(z);rec=zread(z,'receipt.json');manifest=zread(z,'wheel_manifest.json');report=zread(z,'pip_install_report.json')
        require(z.read('subset.lock')==lock,'full lock equality')
        require(set(manifest)==set(pins) and len(report['install'])==141,'full graph cardinality')
        require(all((a['version'],a['sha256'])==pins[n] and all(d in pins for d in a['closure_dependencies']) for n,a in manifest.items()),'manifest pins')
        seen={}
        for a in report['install']:
            n=norm(a['metadata']['name']);require(n not in seen,'duplicate install')
            seen[n]=(a['metadata']['version'],a['download_info']['archive_info']['hashes']['sha256'])
        require(seen==pins,'install report exactness')
        require(rec['whole_graph_replayed'] and rec['fresh_offline_install'] and rec['closure_pip_check_passed'] and rec['historical_imports_passed'] and rec['passed_count']==35 and rec['unselected_original_lock_count']==0,'graph verdict')
        require((rec['python'],rec['platform'],rec['machine'])==('3.12.10','Windows','AMD64'),'graph host')
        require(hashlib.sha256(z.read('async_successor.py')).hexdigest()=='11712228bdde131f6eb525acbda84c7353a45edd459a63db134b5257fd1d5ede','harness hash')
        require('FULL_GRAPH_HISTORICAL_IMPORTS_PASS' in z.read('logs/historical-imports.log').decode('utf8',errors='replace'),'historical imports log')
        observed={a['row']:a for a in rec['rows']};require(len(observed)==35 and set(observed)=={t['row'] for t in targets},'role row identity')
        logs={}
        for t in targets:
            a=observed[t['row']];log=z.read('logs/row_%s.log'%t['row']);j=json.loads(log.splitlines()[0])
            require(a['name']==t['name'] and a['version']==t['version'] and a['exit_code']==0 and a['passed'] and j['passed'] and j['actual_version']==t['version'] and a['wheel_sha256']==pins[norm(t['name'])][1],'role log '+str(t['row']))
            if t['row'] in (20,53):require(j['negative_controls_passed']==4 and j['probe_internal_socketpairs']>=1 and j['probe_blocked_events']==0,'async control')
            logs[str(t['row'])]=hashlib.sha256(log).hexdigest()
        r['python']={'archive_sha256':sha(graph),'archive_bytes':graph.stat().st_size,'crc_members':len(names),'all_141_original_pins_match':True,'all_141_install_report_entries_match':True,'all_35_role_logs_pass':True,'log_sha256':logs,'full_graph_replayed':True,'host_libpq':rec['host_libpq'],'wheel_payload_bytes':rec['selected_wheel_bytes'],'payload_retained_by_prior_job':False,'embedded_runtime_fresh_replayed':False}
    expected={'rust':('c9565e606c54dd8f3a89658e9d8e93afe7d158c0452a172ee0e48cd6d760b1f8',147373188,'039cbd3a9a411043a530dbacc812bdb905a5a96aef915b926d3df6bd52d24a35',805725381),'chromium':('dacee95143b76b84c1bca6511972bfcdd663f4af2e390687128895df31b1c031',322758334,'4f4a6e06d4a2233b4cabc2dc99ea7d79b8b93b591ee984a8318f7bcc9cdae4cf',805732515)}
    r['runtimes']={}
    for role,(h,size,old,asset) in expected.items():
        p=ROOT/(role+'.zip');require(sha(p)==h and p.stat().st_size==size,'runtime archive digest')
        manifest=read(ROOT/(role+'-manifest.json'));dest=ROOT/role
        with zipfile.ZipFile(p) as z:
            safe(z);z.extractall(dest)
        require(tree(dest)==manifest,'rehydrated manifest mismatch '+role)
        # Negative control: the same archive must not satisfy the historical digest.
        require(h!=old,'new/old binding confusion')
        r['runtimes'][role]={'asset_id':asset,'archive_sha256':h,'archive_bytes':size,'historical_sha256':old,'historical_archive_recovered':False,'tree_files':len(manifest),'file_manifest_sha256':sha(ROOT/(role+'-manifest.json')),'archive_readback_verified':True,'rehydrated_tree_matches':True}
    env=os.environ.copy();env.update(CARGO_NET_OFFLINE='true',CARGO_HOME=str(ROOT/'empty-cargo'),RUSTC=str(ROOT/'rust/bin/rustc.exe'))
    rv=run([ROOT/'rust/bin/rustc.exe','--version'],'rustc.log',env);cv=run([ROOT/'rust/bin/cargo.exe','--version'],'cargo.log',env)
    require(rv.startswith('rustc 1.82.0 (f6e511eec 2024-10-15)') and cv.startswith('cargo 1.82.0 (8f40fc59f 2024-08-21)'),'toolchain version')
    crate=ROOT/'fresh-crate';(crate/'src').mkdir(parents=True)
    (crate/'Cargo.toml').write_text('[package]\nname="authority_replay"\nversion="0.0.0"\nedition="2021"\n')
    (crate/'src/main.rs').write_text('fn main(){let x: u64=(1..=100).sum();assert_eq!(x,5050);println!("{}",x);}')
    run([ROOT/'rust/bin/cargo.exe','build','--offline'],'rust-build.log',env,crate)
    require(run([crate/'target/debug/authority_replay.exe'],'rust-execute.log',env,crate)=='5050','rust execution')
    r['runtimes']['rust'].update(offline_build_passed=True,explicit_rehydrated_rustc=True,version=rv,cargo_version=cv)
    wh=ROOT/'browser-wheels';require(len(list(wh.glob('*.whl')))==4,'browser wheels cardinality')
    req=ROOT/'browser.lock';browsers=['playwright','greenlet','pyee','typing-extensions']
    req.write_text(''.join(f'{n}=={pins[n][0]} --hash=sha256:{pins[n][1]}\n' for n in browsers))
    require({sha(p) for p in wh.glob('*.whl')}=={pins[n][1] for n in browsers},'browser wheel pins')
    venv.EnvBuilder(with_pip=True).create(ROOT/'venv');py=ROOT/'venv/Scripts/python.exe'
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('PIP_','PYTHON','PLAYWRIGHT_','NEXUS_'))}
    env.update(PIP_CONFIG_FILE=os.devnull,PIP_NO_INDEX='1',PIP_DISABLE_PIP_VERSION_CHECK='1',PLAYWRIGHT_BROWSERS_PATH=str(ROOT/'chromium'))
    run([py,'-I','-m','pip','install','--no-index','--find-links',wh,'--require-hashes','--no-deps','-r',req],'browser-install.log',env)
    run([py,'-I','-m','pip','check'],'browser-pip-check.log',env)
    test=ROOT/'browser-test.py';test.write_text("""from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--disable-background-networking','--disable-component-update','--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND'])
    assert b.version=='151.0.7922.34'
    c=b.new_context(service_workers='block')
    def route(r):
        if r.request.url=='https://authority.invalid/fixture':
            ok='proof=valid' in r.request.headers.get('cookie','')
            r.fulfill(status=200 if ok else 403,body='<main>authority replay</main>' if ok else 'denied',content_type='text/html')
        else:r.abort()
    c.route('**/*',route)
    pg=c.new_page();assert pg.goto('https://authority.invalid/fixture').status==403
    c.add_cookies([{'name':'proof','value':'valid','url':'https://authority.invalid','secure':True,'httpOnly':True}])
    assert pg.goto('https://authority.invalid/fixture').status==200
    assert pg.locator('main').inner_text()=='authority replay'
    try:pg.goto('https://example.invalid/')
    except Exception:pass
    else:raise AssertionError('external route not denied')
    b.close()
print('RETAINED_BROWSER_AUTH_AND_DENIAL_PASS')
""",encoding='utf8')
    require(run([py,'-I',test],'browser-exercise.log',env)=='RETAINED_BROWSER_AUTH_AND_DENIAL_PASS','browser replay')
    r['runtimes']['chromium'].update(browser_version='151.0.7922.34',authenticated_fixture_passed=True,unauthenticated_denied=True,external_route_blocked=True)
    r['passed']=True
except Exception as e:r['error']=type(e).__name__+': '+str(e)
finally:(ROOT/'audit.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf8')
sys.exit(0 if r['passed'] else 2)
