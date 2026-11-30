import pathlib, subprocess, zipfile, json, hashlib, shutil, tempfile, os
repo=pathlib.Path(__file__).resolve().parents[1]
docs=repo/'image-order-handoff'
refs=json.loads((docs/'SOURCE_REFS.json').read_text())['refs']
out=repo/'ImageOrder_ChatLLM_HANDOFF.zip'
def git(*args):
    return subprocess.check_output(['git','-C',str(repo),*args])
def safe(path):
    name=pathlib.PurePosixPath(path)
    return not name.is_absolute() and '..' not in name.parts and not any(x in {'.git','.gradle','build','__pycache__'} for x in name.parts) and not name.suffix.lower() in {'.p12','.jks','.keystore','.enc','.apk','.aab','.jar','.pem','.key'} and not any(x in name.name.lower() for x in ['password','private-key','secret','credential','.env'])
def snapshot(ref,dest):
    paths=git('ls-tree','-r','--name-only',ref,'image-order-studio','.github/workflows').decode().splitlines()
    paths=[x for x in paths if x.startswith('image-order-studio/') or x.startswith('.github/workflows/image-order')]
    excluded=[]
    for path in paths:
        if not safe(path):
            excluded.append(path);continue
        target=dest/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(git('show',ref+':'+path))
    assert (dest/'image-order-studio/app/src/main/AndroidManifest.xml').is_file()
    return excluded
def zip_dir(src,dest):
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.rglob('*')):
            if f.is_file(): z.write(f,f.relative_to(src).as_posix())
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None
with tempfile.TemporaryDirectory() as tmp:
    stage=pathlib.Path(tmp)/'stage';stage.mkdir()
    for f in docs.iterdir():
        if f.is_file():shutil.copy2(f,stage/f.name)
    excluded={}
    excluded['dev-v2']=snapshot(refs['dev-v2'],stage/'project')
    snaps=stage/'snapshots';snaps.mkdir()
    for name,ref in refs.items():
        if name=='dev-v2':continue
        dest=pathlib.Path(tmp)/name;dest.mkdir()
        excluded[name]=snapshot(ref,dest)
        zip_dir(dest,snaps/(name+'.zip'))
    (stage/'EXPORT_REPORT.json').write_text(json.dumps({'refs':refs,'excluded_paths':excluded,'source_snapshot_only':True,'build_performed':False},indent=2)+'\n')
    files=sorted(f for f in stage.rglob('*') if f.is_file())
    (stage/'SHA256SUMS.txt').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.relative_to(stage).as_posix()+'\n' for f in files))
    zip_dir(stage,out)
    with zipfile.ZipFile(out) as z:
        assert 'project/image-order-studio/app/src/main/java/com/twobornot/imageorder/NativeGalleryActivity.java' in z.namelist()
        assert all('snapshots/'+x+'.zip' in z.namelist() for x in refs if x!='dev-v2')
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            digest,path=line.split('  ',1)
            assert hashlib.sha256(z.read(path)).hexdigest()==digest
        print('PASS: snapshot archive integrity, hashes and required source paths',len(z.namelist()),'files',out.stat().st_size,'bytes')
print('SHA256',hashlib.sha256(out.read_bytes()).hexdigest())
