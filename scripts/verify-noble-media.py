#!/usr/bin/env python3
"""Independent, read-only Noble image / release DEB comparison. Never extract, mount or run guest code."""
import sys
sys.dont_write_bytecode = True
import argparse, collections, datetime, email.utils, hashlib, io, json, os, re, subprocess, tarfile
from pathlib import Path
import zstandard as zstd
ROOT = Path(os.environ.get("OMARCHY_VERIFY_REPO", "."))
REPO = 'https://github.com/Audrey-cn/omarchy-android'
DESK = "usr/lib/omarchy-android/desktop/"
STATE = "var/lib/omarchy-android/desktop-updater/"
DOC = "usr/share/doc/omarchy-image/"
PACK = "omarchy-android-desktop"
CHROME = 'opt/omarchy-chromium128/'
RUNTIME = {'browser':(CHROME,'opt/omarchy-node/'), 'graphics':('opt/omarchy-graphics/',)}
ARCH = 'rootfs.tar.zst'
TABLES = {'packages.tsv','package-sources.tsv','apt-indexes.tsv','apt-remaining.txt','upstream-components.tsv','LICENSES.md'}
IMAGES = TABLES | {'catalog.json','image.json','source.json','browser-sources.json',ARCH}
OMACOM = '9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c'
CONFIG = {'usr/lib/os-release','etc/apt/sources.list','etc/apt/sources.list.d/omarchy-mozilla.list',
          'etc/apt/sources.list.d/tailscale.list','root/.local/share/omarchy/.git/HEAD',
          'var/lib/dpkg/status', STATE+'current.json', 'etc/resolv.conf',
          *(f'usr/share/doc/omarchy-{k}-runtime/manifest.json' for k in RUNTIME)}
PROTECTED = re.compile(r'^(?:home/|etc/ssh/ssh_host_|etc/ssl/private/|etc/apt/auth\.conf(?:$|\.d/)|var/lib/(?:tailscale/|systemd/random-seed$)|root/(?:\.(?:ssh|aws|azure|kube|codex|hermes|claude|mozilla|docker|pki)/|\.gnupg/(?:private-keys-v1\.d/|secring\.gpg)|\.config/(?:gh/hosts\.yml|chromium/|google-chrome/|gcloud/)|\.(?:netrc|git-credentials|npmrc|bash_history|zsh_history|env)$)|\.omarchy-system-qa-)')
def check(ok,msg):
    if not ok: raise ValueError(msg)
def equal(actual,expected,what):
    check(actual==expected, 'mismatch: '+what)
def hashb(b): return hashlib.sha256(b).hexdigest()
def unique(pairs):
    out={}
    for k,v in pairs:
        check(k not in out,'duplicate JSON key')
        out[k]=v
    return out
def obj(data):
    parsed=json.loads(data,object_pairs_hook=unique)
    check(type(parsed) is dict,'expected JSON object')
    return parsed
def regular(p):
    check(p.is_file() and not p.is_symlink(), 'missing regular '+p.name)
    return p
def get(p,limit=16<<20):
    check(regular(p).stat().st_size<=limit,'oversize input '+p.name)
    return p.read_bytes()
def safe(n):
    return n and not n.startswith('/') and not set(n.split('/')) & {'','.','..'} and '\x00' not in n
def source(sha,paths):
    refs=[sha+':'+p for p in paths]
    env=dict(os.environ,GIT_NO_LAZY_FETCH='1',GIT_NO_REPLACE_OBJECTS='1')
    data=subprocess.check_output(['git','-C',str(ROOT),'cat-file','--batch'],input=('\n'.join(refs)+'\n').encode(),env=env)
    stream=io.BytesIO(data)
    out={}
    for p in paths:
        header=stream.readline().split()
        check(len(header)==3 and header[1]==b'blob','missing git input '+p)
        out[p]=stream.read(int(header[2]))
        equal(stream.read(1),b'\n','git read '+p)
    check(not stream.read(),'unparsed git result')
    return out
def sums(directory,expected,name='SHA256SUMS'):
    hashes={}
    for line in get(directory/name).decode('ascii').splitlines():
        m=re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9._+-]+)',line)
        check(m and m[2] not in hashes and m[2] in expected,'invalid checksum manifest '+name)
        hashes[m[2]]=m[1]
    equal(set(hashes),expected,name+' file list')
    for n in expected-{ARCH}:
        equal(hashb(get(directory/n)),hashes[n],n+' sha256')
    return hashes

class Reader:
    """Bounded single-frame Zstd decoder. Check actual EOF and hash compressed bytes as read."""
    def __init__(self,f,limit):
        self.f,self.limit=f,limit
        self.d=zstd.ZstdDecompressor(max_window_size=1<<27).decompressobj()
        self.sha=hashlib.sha256()
        self.total=0
        self.buffer=bytearray()
    def read(self,n):
        check(0<n<=8<<20,'unexpected stream request')
        while len(self.buffer)<n and not self.d.eof:
            block=self.f.read(1<<16)
            check(block,'truncated zstd stream')
            self.sha.update(block)
            buf=self.d.decompress(block)
            self.total+=len(buf)
            check(self.total<=self.limit,'excessive tar stream size')
            self.buffer.extend(buf)
        out=bytes(self.buffer[:n])
        del self.buffer[:n]
        return out
    def finish(self):
        check(self.d.eof and not self.buffer and not self.d.unused_data and not self.f.read(1),'unexpected zstd data')
        return self.sha.hexdigest()

def inspect_tar(path,unpacked,expected):
    check(0<unpacked<=64*(1<<30),'invalid declared unpacked size')
    seen=set()
    values,meta,headers,execs={},{},{},set()
    total=0
    counter=collections.Counter()
    with regular(path).open('rb') as f:
        r=Reader(f,unpacked+(1<<30))
        with tarfile.open(fileobj=r,mode='r|',bufsize=1<<18) as tar:
            while (m:=tar.next()) is not None:
                tar.members.clear()
                n=m.name
                check(safe(n) and n not in seen and len(seen)<1000000,'unsafe or duplicate tar entry')
                if not seen: check(n=='.tiny.yaml' and m.isfile(),'first entry must be .tiny.yaml')
                seen.add(n)
                check(not n.startswith(('dev/','proc/','sys/','run/','tmp/')),'host mount or temporary file in tar')
                if m.isdir():
                    counter['directories']+=1
                    continue
                check(not PROTECTED.match(n),'unexpected personal state, service credentials or key material')
                if m.issym():
                    check(bool(m.linkname) and m.size==0, 'invalid symlink')
                    values[n]='link:'+m.linkname
                    counter['symlinks']+=1
                    continue
                check(m.isfile() and m.size>=0,'tar has hardlink or special member')
                total+=m.size
                check(total<=unpacked,'archive exceeds declared bytes')
                counter['files']+=1
                if m.mode & 0o111:execs.add(n)
                if n in CONFIG:
                    check(m.size<=16<<20,'oversize internal metadata '+n)
                    meta[n]=bytearray()
                stream=tar.extractfile(m)
                digest=hashlib.sha256()
                first=True
                scoped=n.startswith(('root/','etc/ssh/','usr/local/etc/','var/lib/omarchy-android/'))
                tail=b''
                while block:=stream.read(1<<19):
                    if first:
                        if n.startswith(('opt/','usr/local/bin/')):headers[n]=block[:20]
                        first=False
                    if scoped:
                        check(not re.search(rb'(?:^|\n)-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----',tail+block),'private key material in image configuration')
                        tail=block[-80:]
                    digest.update(block)
                    if n in meta:meta[n].extend(block)
                values[n]=digest.hexdigest()
            padding=0
            while trailing:=tar.fileobj.read(1<<18):
                check(not trailing.strip(b'\0'),'nonzero trailing tar bytes')
                padding+=len(trailing)
            check(padding>=512 and r.total%512==0,'incomplete tar terminator')
        equal(r.finish(),expected,'rootfs.tar.zst sha256')
    equal(total,unpacked,'unpacked bytes')
    for n in seen:
        parent=n.rpartition('/')[0]
        while parent:
            check(parent not in values,'non-directory entry used as tar parent')
            parent=parent.rpartition('/')[0]
    equal(set(meta),CONFIG,'required internal metadata')
    return values,{k:bytes(v) for k,v in meta.items()},headers,execs,dict(counter)

def tar_records(blob):
    out={}
    with tarfile.open(fileobj=io.BytesIO(blob),mode='r:gz') as t:
        for member in t:
            name=member.name.removeprefix('./')
            check((name=='.' and member.isdir() or safe(name)) and name not in out and member.uid==member.gid==0 and not member.mode&0o7000,'invalid desktop archive entry')
            if member.isdir(): continue
            check(member.isfile() and member.size<16<<20 and len(out)<1000,'invalid desktop archive member')
            check(not name.startswith(DESK+'bin/') or member.mode&0o111,'nonexecutable desktop program')
            out[name]=t.extractfile(member).read()
    return out
def inspect_deb(raw):
    f=io.BytesIO(raw)
    equal(f.read(8),b'!<arch>\n','ar magic')
    parts={}
    for name in ('debian-binary','control.tar.gz','data.tar.gz'):
        head=f.read(60)
        equal(head[:16].decode().strip().rstrip('/'),name,'ar member')
        equal(head[58:],b'\x60\n','ar magic')
        size=int(head[48:58])
        check(0<size<=len(raw),'ar size')
        parts[name]=f.read(size)
        equal(len(parts[name]),size,'ar bytes')
        if size%2:equal(f.read(1),b'\n','ar padding')
    equal(parts['debian-binary'],b'2.0\n','deb format')
    check(not f.read(),'extra ar bytes')
    control=tar_records(parts['control.tar.gz'])
    equal(set(control),{'control'},'control archive')
    return dict(row.split(': ',1) for row in control['control'].decode().splitlines()),tar_records(parts['data.tar.gz'])
def check_desktop(d,sha,release):
    version=release['version']
    filename=f'{PACK}_{version}_all.deb'
    check(re.fullmatch(r'\d+\.\d+\.\d+',version),'release version')
    hashes=sums(d,{filename,'desktop-component.json'})
    equal([x.name for x in d.glob('*.deb')],[filename],'desktop release DEB list')
    sums(d,{'omarchy-component-update'},'bootstrap-sha256.txt')
    cat=obj(get(d/'desktop-component.json'))
    raw=get(d/filename)
    equal(cat,dict(schema=1,package=PACK,version=version,filename=filename,
          sha256=hashb(raw),size=len(raw),changes=release['changes'],source_commit=sha,
          compatibility=dict(os='ubuntu',codename='noble',architecture='arm64',runtime_kinds=['proot','chroot'],min_apk_version_code=64,min_runtime_api=1)),'desktop-component.json')
    control,files=inspect_deb(raw)
    equal((control['Package'],control['Architecture'],control['Version']),(PACK,'all',version),'DEB control')
    deps=[x.strip() for x in control['Depends'].split(',')]
    manifest=obj(files[DESK+'manifest.json'])
    tracked=manifest['files']
    check(all(safe(n) for n in tracked),'manifest path')
    equal(set(files),{DESK+n for n in tracked}|{DESK+'manifest.json'},'private payload names')
    equal(manifest,dict(package=PACK,version=version,source_commit=sha,depends=control['Depends'],files={n:hashb(files[DESK+n]) for n in tracked}),'internal DEB manifest')
    docs=obj(get(d/'release-verification.json'))
    entry=dict(kind='desktop',version=version,package=PACK,architecture='all',privatePrefixes=[DESK.rstrip('/')],payloadEntries=len(tracked),depends=deps,sha256=hashes)
    equal(docs,dict(schema=1,sourceSha=sha,version=version,components=[entry],sha256=hashes),'desktop verification receipt')
    owner=obj(source(sha,['core/config/component-ownership.json'])['core/config/component-ownership.json'])
    mapping={'ownership.json':'core/config/component-ownership.json','LICENSE':'LICENSE','LICENSES.md':'LICENSES.md'}
    for cmd in owner['commands']: mapping['bin/'+cmd.rsplit('/',1)[-1]]=cmd
    for name in tracked:
        if name.startswith('defaults/'):mapping[name]='core/config/'+name[len('defaults/'):]
    for name in ('defaults/sway/config','defaults/fcitx5/profile','defaults/theme-backgrounds.json','bin/omarchy-component-update'):
        check(name in mapping,'missing command or default '+name)
    paths=source(sha,list(mapping.values()))
    equal({name:hashb(paths[git_name]) for name,git_name in mapping.items()},tracked,'DEB vs Git payload')
    equal(get(d/'omarchy-component-update'),files[DESK+'bin/omarchy-component-update'],'standalone updater vs DEB')
    return cat,{n:hashb(b) for n,b in files.items()}

def table(data,columns,header=None):
    rows=data.decode().splitlines()
    if header: equal(rows.pop(0),header,'TSV header')
    result={}
    for line in rows:
        row=line.split('\t')
        check(len(row)==columns and all(row) and row[0] not in result,'bad or duplicate TSV entry')
        result[row[0]]=tuple(row[1:])
    check(result,'empty TSV')
    return result

def config_tables(i,version,graphics):
    binary=table(get(i/'packages.tsv'),2)
    packages={name:v[0] for name,v in binary.items()}
    src=table(get(i/'package-sources.tsv'),4)
    equal({n:v[0] for n,v in src.items()},packages,'binary/source package inventory')
    for n,v in ((PACK,version),('omarchy-browser-runtime','1.0.0'),('omarchy-graphics-runtime','1.0.0')):
        equal(packages[n],v,n+' version')
    required='base-files apt dpkg openssh-server wayvnc tailscale firefox ffmpeg waybar wofi swaybg alacritty tmux fcitx5 python3-gi libqrencode4 libzbar0t64'.split()
    check(set(required)<={p.split(':')[0] for p in packages},'required Ubuntu desktop packages')
    indexes=table(get(i/'apt-indexes.tsv'),3,'index\tsha256\tdate')
    expected={f'ports.ubuntu.com_ubuntu-ports_dists_{suite}_InRelease' for suite in ('noble','noble-updates','noble-security')}
    expected.update(('pkgs.tailscale.com_stable_ubuntu_dists_noble_InRelease','packages.mozilla.org_apt_dists_mozilla_InRelease'))
    equal(set(indexes),expected,'APT index suites and repositories')
    for digest,date in indexes.values():
        check(re.fullmatch(r'[0-9a-f]{64}',digest) and email.utils.parsedate_to_datetime(date).year>=2024,'invalid APT index receipt')
    check(len(set(v[0] for v in indexes.values()))==len(indexes),'duplicate APT source hash')
    remaining=get(i/'apt-remaining.txt').decode()
    check(not re.search(r'^(?:Inst|Purg|Remv) ',remaining,re.M),'unapplied APT changes')
    m=re.search(r'^0 upgraded, 0 newly installed, 0 to remove and (\d+) not upgraded\.$',remaining,re.M)
    check(m,'missing clean APT simulation result')
    upstream=table(get(i/'upstream-components.tsv'),3,'component\tversion\tupstream source')
    sources={item['id']:(item['version'],item['url']) for item in graphics['sources']}
    sources.update(omarchy=(OMACOM,'https://github.com/omacom/omarchy'),
         JetBrainsMonoNerdFont=('v3.5.1','https://github.com/ryanoasis/nerd-fonts/releases/download/v3.5.1/JetBrainsMono.tar.xz'),
         lazygit=('v0.69.0','https://github.com/jesseduffield/lazygit/releases/download/v0.69.0/lazygit_0.69.0_linux_arm64.tar.gz'),
         tailscale=(packages['tailscale'],'https://pkgs.tailscale.com/stable/ubuntu'))
    equal(upstream,sources,'versions and upstream source URLs')
    return src,indexes,int(m[1]),packages
def status_packages(data):
    installed={}
    for section in data.decode().strip().split('\n\n'):
        fields=dict(line.split(': ',1) for line in section.splitlines() if ': ' in line and not line.startswith((' ','\t')))
        state=fields['Status']
        if state.endswith((' config-files',' not-installed')): continue
        check(state.endswith(' ok installed'),'unexpected package status')
        name,version,arch=fields['Package'],fields['Version'],fields['Architecture']
        check(arch in ('arm64','all'),'unexpected package architecture')
        m=re.fullmatch(r'([^ ]+)(?: \(([^()]+)\))?',fields.get('Source',name))
        check(m,'invalid dpkg source')
        key=name+(':'+arch if fields.get('Multi-Arch')=='same' else '')
        check(key not in installed,'duplicate package status')
        installed[key]=(version,m[1],m[2] or version)
    return installed

def run(image,desktop,sha,historical=False):
    check(re.fullmatch('[a-f0-9]{40}',sha),'full source SHA required')
    check(all(p.is_dir() and not p.is_symlink() for p in (image,desktop)),'artifact directories missing')
    equal({p.name for p in image.iterdir()},IMAGES|{'SHA256SUMS'},'image artifact files')
    hashes=sums(image,IMAGES)
    runtime_sha=sha
    if historical:
        equal(sha,'05731198d43feb3cafbfb0d22e301935ee329e5f','historical test commit')
        equal(hashes[ARCH],'7b2919c9436fa63df6d0bde3a6e77eb97ed1d996cebb787a2422652907b05dcf','historical test archive')
        runtime_sha='6c8d51b24f4c657328692d0fad7cb21090bf23a3'
    git=source(sha,['scripts/desktop-release.json','scripts/browser-bundle-sources.json','scripts/graphics-sources.json',
                    'apps/android/container/omarchy.tiny.yaml','LICENSE','LICENSES.md','apps/android/COPYING','core/config/sway/config','core/config/fcitx5/profile'])
    release=obj(git['scripts/desktop-release.json'])
    locks={'browser':git['scripts/browser-bundle-sources.json'],'graphics':git['scripts/graphics-sources.json']}
    cat,payload=check_desktop(desktop,sha,release)
    tag='desktop-ubuntu24-'+sha[:12]
    img=obj(get(image/'image.json'))
    size=regular(image/ARCH).stat().st_size
    check(0<size<2**31 and type(img['unpackedBytes']) is int,'archive size')
    equal(img,dict(id=tag,name='Ubuntu 24.04 · Omarchy '+sha[:12],abi='arm64-v8a',minAppVersionCode=64,
          bytes=size,unpackedBytes=img['unpackedBytes'],sha256=hashes[ARCH],sourceSha=sha,componentSourceSha=sha,
          urls=[REPO+'/releases/download/'+tag+'/'+ARCH]),'image.json')
    equal(obj(get(image/'catalog.json')),dict(schemaVersion=1,images=[img]),'image catalog')
    browser=obj(get(image/'browser-sources.json'))
    b_lock=obj(locks['browser'])
    for key in ('sources','bundleId','platform','schemaVersion','versions','activation'):
        equal(browser[key],b_lock[key],'browser '+key)
    equal(browser['sourceSha'],runtime_sha,'browser source')
    equal(browser['sourceManifestSha256'],hashb(locks['browser']),'browser source lock')
    src=dict(repository=REPO,sourceSha=sha,componentSourceSha=sha,runtimeSourceSha=runtime_sha,sourceUrl=REPO+'/tree/'+sha,
             browserBundle=browser['bundleId'],browserVersions=browser['versions'],browserSourceManifest='browser-sources.json',
             ubuntuPackages='packages.tsv',upstreamComponents='upstream-components.tsv',packageSources='package-sources.tsv',
             aptIndexes='apt-indexes.tsv',aptRemaining='apt-remaining.txt',licenseFiles=[DOC.rstrip('/'),'usr/share/doc',
                 'usr/share/common-licenses','opt/omarchy-chromium128','opt/omarchy-node'],
             desktop=dict(version=cat['version'],sha256=cat['sha256']),buildMethod='debootstrap')
    if historical:
        src.update(buildMethod='refresh',baseImageSha256='9702d76bfb57b78978be256015e8416c4ee4db63df543323c6074733cf77b29c')
    equal(obj(get(image/'source.json')),src,'complete source receipt')
    pkg,idx,held,packages=config_tables(image,cat['version'],obj(locks['graphics']))
    print('Verified release metadata, source commit, package tables and DEB. Reading all archive members.',file=sys.stderr,flush=True)
    files,b,headers,exes,counter=inspect_tar(image/ARCH,img['unpackedBytes'],hashes[ARCH])
    def digest(name,want):
        equal(files.get(name),want,'image member '+name)
    for n in TABLES:digest(DOC+n,hashes[n])
    for n,p in {'.tiny.yaml':'apps/android/container/omarchy.tiny.yaml',DOC+'LICENSE':'LICENSE',DOC+'LICENSES.md':'LICENSES.md',
                DOC+'COPYING':'apps/android/COPYING','root/.config/sway/config':'core/config/sway/config',
                'root/.config/fcitx5/profile':'core/config/fcitx5/profile'}.items():digest(n,hashb(git[p]))
    digest(CHROME+'source-manifest.json',hashes['browser-sources.json'])
    digest('etc/machine-id',hashb(b''))
    digest('var/lib/dbus/machine-id','link:/etc/machine-id')
    digest('etc/os-release','link:../usr/lib/os-release')
    os_release=dict(x.split('=',1) for x in b['usr/lib/os-release'].decode().splitlines() if '=' in x)
    equal(tuple(os_release[k].strip('"') for k in ('ID','VERSION_ID','VERSION_CODENAME')),('ubuntu','24.04','noble'),'OS release')
    equal(b['root/.local/share/omarchy/.git/HEAD'].strip().decode(),OMACOM,'upstream Omarchy HEAD')
    equal(b['etc/resolv.conf'].decode().splitlines(),['nameserver '+a for a in ('223.5.5.5','119.29.29.29','8.8.8.8','1.1.1.1')],'clean DNS')
    equal({n for n in files if n.startswith('etc/apt/sources.list')},{n for n in CONFIG if n.startswith('etc/apt/sources.list')},'APT files')
    equal(b['etc/apt/sources.list'].decode().replace('https://','http://').splitlines(),
          ['deb http://ports.ubuntu.com/ubuntu-ports '+suite+' main restricted universe multiverse' for suite in ('noble','noble-updates','noble-security')],'Ubuntu source definitions')
    for name,repo in (('omarchy-mozilla.list','https://packages.mozilla.org/apt mozilla main'),('tailscale.list','https://pkgs.tailscale.com/stable/ubuntu noble main')):
        line=b['etc/apt/sources.list.d/'+name].decode().strip()
        check('\n' not in line and 'signed-by=' in line and line.endswith(repo),'vendor source '+name)
    actual=status_packages(b['var/lib/dpkg/status'])
    if actual!=pkg:
        diff=sorted(n for n in actual.keys()|pkg.keys() if actual.get(n)!=pkg.get(n))
        raise ValueError(f'dpkg and package/source TSV mismatch in {len(diff)} packages: {diff[:5]}')
    equal(obj(b[STATE+'current.json']),cat,'installed desktop receipt')
    cache=STATE+cat['sha256']+'.deb'
    digest(cache,cat['sha256'])
    check({n for n in files if n.startswith(STATE)}<={STATE+'current.json',STATE+'lock',cache},'unexpected desktop state or backup')
    check(not {n for n in files if n.startswith(DESK)}-set(payload),'untracked installed desktop files')
    links=0
    for n,h in payload.items():
        digest(n,h)
        if n.startswith(DESK+'bin/'):
            check(n in exes,'nonexecutable '+n)
            launcher='usr/local/'+n[len(DESK):]
            if launcher.rsplit('/',1)[1] in ('omarchy-chromium','omarchy-playwright128') or not files.get(launcher,'').startswith('link:'):
                digest(launcher,h)
                check(launcher in exes,'nonexecutable '+launcher)
            else:digest(launcher,'link:/'+n)
            links+=1
    runtime_files={}
    for kind,prefixes in RUNTIME.items():
        root=f'usr/share/doc/omarchy-{kind}-runtime/'
        name=root+'manifest.json'
        manifest=obj(b[name])
        for key,val in dict(sourceSha=runtime_sha,version='1.0.0',architecture='arm64',os='ubuntu',osVersion='24.04',
                   package='omarchy-'+kind+'-runtime',runtimeApi=1,minAppVersionCode=64,sources=obj(locks[kind])['sources']).items():
            equal(manifest[key],val,kind+' manifest '+key)
        digest(root+'sources.json',hashb(locks[kind]))
        tracked=manifest['files']
        check(root+'legacy.json.xz' in tracked and root+'copyright' in tracked,kind+' provenance files missing')
        for n,h in tracked.items():
            check(n.startswith(prefixes+(root,)) and safe(n),kind+' manifest path')
            digest(n,h)
        check(not {n for n in files if n.startswith(prefixes+(root,))}-{name}-set(tracked),kind+' untracked runtime files')
        runtime_files[kind]=len(tracked)
    for cmd in ('sway','swaymsg','swaybar','swaynag'):
        digest('usr/local/bin/'+cmd,'link:/opt/omarchy-graphics/bin/'+cmd)
    for n in ('usr/local/bin/lazygit','opt/omarchy-graphics/bin/sway','opt/omarchy-graphics/bin/swaymsg',
              'opt/omarchy-graphics/bin/swaybar','opt/omarchy-graphics/bin/swaynag',
              'opt/omarchy-node/node-v24.15.0-linux-arm64/bin/node',CHROME+'browsers/chromium-1129/chrome-linux/chrome'):
        h=headers[n]
        check(n in exes and h[:7]==b'\x7fELF\x02\x01\x01' and h[18:20]==b'\xb7\x00','ARM64 executable '+n)
    return dict(result='PASS',scope='historical QA only' if historical else 'clean Noble installation media',sourceSha=sha,id=tag,
                bytes=size,unpackedBytes=img['unpackedBytes'],sha256=hashes[ARCH],archive=counter,
                os=os_release['PRETTY_NAME'].strip('"'),desktop=src['desktop'],desktopPayload=len(payload)-1,
                desktopLaunchers=links,recoveryMatchesRelease=True,runtimeEntries=runtime_files,runtimeSha=runtime_sha,
                packages=len(pkg),packageVersions={n:packages[n] for n in ('base-files','apt','dpkg','firefox','tailscale','waybar','wofi')},
                aptIndexes=idx,aptPlannedChanges=0,aptNotUpgraded=held,omarchy=OMACOM,pristineMachineId=True,
                credentialCheck='No flagged host, user, SSH, session or private key material in checked locations.',
                artifactHashes=hashes)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image',type=Path)
    parser.add_argument('desktop',type=Path)
    parser.add_argument('sha')
    parser.add_argument('--historical-qa',action='store_true',help='Only for the pinned prior 1.0.36 QA sample')
    args=parser.parse_args()
    try:
        result=run(args.image,args.desktop,args.sha,args.historical_qa)
    except Exception as e:
        print('FAIL',type(e).__name__,str(e)[:260],file=sys.stderr)
        sys.exit(1)
    print(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True))
