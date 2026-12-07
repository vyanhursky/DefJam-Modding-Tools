"""Three pinned revisions: integrity, same geometry eligibility, no saved-state writes."""
import copy
import json
import threading
from types import SimpleNamespace
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
import pytest
from defjam_tools.caf_abc_review import abc_review,validate_abc
from defjam_tools.caf_viewer import handler_for
from defjam_tools.texture_workshop import Invalid

A='a'*64; B='r-'+'b'*16; C='r-'+'c'*16; H='d'*64; J='e'*64; O='f'*64
def index():
 return dict(schema=1,corpus_id='test',studies=[dict(id='jeans-test',label='Jeans',cases=[dict(asset=A,name='Jeans 01',resource='TEST',original_sha256=O,current=dict(revision=B,sha256=H),new=dict(revision=C,sha256=J))])])
def fixture(tmp_path):
 snap=dict(candidates={A:[dict(id=B,sha256=H,path='b.png'),dict(id=C,sha256=J,parent=B,path='c.png')]})
 calls=[]
 reader=SimpleNamespace(corpus_id='test',assets={A:dict(original_hash=O,width=256,height=192)},snapshot=lambda:copy.deepcopy(snap),image=lambda a,r,s:calls.append((a,r)))
 v=SimpleNamespace(file=tmp_path/'caf-state.json',reader=reader,catalog=dict(groups=[dict(id='tops',items=[dict(id='jeans',geometry='mesh',styles=[dict(variants=['TEST'])])])],resources={'test':dict(records=[dict(name='main',asset=A,placement=dict(parameters=[1]))])}),state=dict(version=42,queue=[dict(notes='Keep me')]),default_outfit=lambda:dict(slots={}),lock=threading.RLock())
 p=tmp_path/'abc-review.json';p.write_text(json.dumps(index()));return v,snap,calls,p

def test_exact_pins_and_read_only_mapping(tmp_path):
 v,s,c,p=fixture(tmp_path);before=(copy.deepcopy(v.state),copy.deepcopy(s),p.read_bytes());r=abc_review(v)['studies'][0]['cases'][0]
 assert r['available'] and r['slot']=='tops' and r['outfit']['slots']['tops']['item']=='jeans'
 assert r['images']['a'].endswith('/original') and r['images']['b'].endswith(B) and r['images']['c'].endswith(C)
 assert set(c)=={(A,B),(A,C),(A,'original')};assert before==(v.state,s,p.read_bytes())

@pytest.mark.parametrize('change',[
 lambda d:d.update(corpus_id='other'),lambda d:d.update(schema=2),
 lambda d:d['studies'][0].update(id='../escape'),
 lambda d:d['studies'][0]['cases'][0].update(original_sha256='bad'),
 lambda d:d['studies'][0]['cases'][0]['new'].update(revision=B),
 lambda d:d['studies'][0]['cases'][0]['current'].update(sha256='bad'),
 lambda d:d['studies'][0]['cases'].append(copy.deepcopy(d['studies'][0]['cases'][0])),
 ])
def test_invalid_study(change):
 d=index();change(d)
 with pytest.raises(Invalid):validate_abc(d,'test')

@pytest.mark.parametrize('case',['missing','hash','parent','original','mapping','empty-records','bytes'])
def test_changed_pins_fail_closed(tmp_path,case):
 v,s,c,p=fixture(tmp_path)
 if case=='missing':s['candidates'][A].pop()
 if case=='hash':s['candidates'][A][1]['sha256']='0'*64
 if case=='parent':s['candidates'][A][1]['parent']='r-'+'0'*16
 if case=='original':v.reader.assets[A]['original_hash']='0'*64
 if case=='mapping':v.catalog['groups']=[]
 if case=='empty-records':v.catalog['resources']['test']['records']=[]
 if case=='bytes':
  def corrupt(*args):raise Invalid('checksum changed')
  v.reader.image=corrupt
 row=abc_review(v)['studies'][0]['cases'][0];assert not row['available'] and row['reason'] and 'images' not in row

def test_optional_index_symlink(tmp_path):
 v,s,c,p=fixture(tmp_path);p.unlink();assert abc_review(v)['studies']==[]
 other=tmp_path/'other.json';other.write_text(json.dumps(index()));p.symlink_to(other)
 with pytest.raises(Invalid):abc_review(v)

def test_http_resources_do_not_save_state(tmp_path):
 v,s,c,p=fixture(tmp_path);before=(copy.deepcopy(v.state),p.read_bytes());server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(v,'test-token'));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
 try:
  for path in ['/caf-abc','/caf-abc.js','/caf-abc.css','/api/caf/abc']:
   with urlopen(f'http://127.0.0.1:{server.server_port}'+path) as response:
    raw=response.read();assert response.status==200 and raw;assert "connect-src 'self'" in response.headers['Content-Security-Policy']
    if path.endswith('/abc'):assert 'token' not in json.loads(raw)
  assert before==(v.state,p.read_bytes())
 finally:server.shutdown();server.server_close();thread.join()

@pytest.mark.parametrize('count',[21,64,65])
def test_study_history_capacity(tmp_path,count):
 v,s,c,p=fixture(tmp_path);d=index();template=d['studies'][0]
 d['studies']=[dict(copy.deepcopy(template),id=f'history-{i}') for i in range(count)]
 p.write_text(json.dumps(d));before=(copy.deepcopy(v.state),copy.deepcopy(s),p.read_bytes())
 if count>64:
  with pytest.raises(Invalid):abc_review(v)
 else:
  result=abc_review(v)
  assert len(result['studies'])==count
  assert all(x['cases'][0]['available'] for x in result['studies'])
 assert before==(v.state,s,p.read_bytes())
