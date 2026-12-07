"""Synthetic batch pins and read-only integration; no production art."""
import copy
import json
import threading
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from urllib.request import urlopen

import pytest

from defjam_tools.caf_batch_review import batch_review, composed_assets, validate_index
from defjam_tools.caf_viewer import handler_for
from defjam_tools.texture_workshop import Invalid

A='a'*64
B='b'*64
PIN='c'*64
REV='r-'+'d'*16


def catalog():
    records=[dict(name='main',asset=A,placement=dict(parameters=[1])),
             dict(name='al01',asset=B,placement=dict(parameters=[0])),
             dict(name='aux',asset='e'*64,placement=dict(parameters=[0]))]
    return dict(groups=[dict(items=[dict(styles=[dict(variants=['V2CP_TEST'])])])],resources={'v2cp_test':dict(records=records)})


def index():
    row=dict(asset=A,revision=REV,sha256=PIN,name='Printed top',resource='V2CP_TEST',category='clothing',review_url='http://127.0.0.1:59012/example/review/index.html#'+A)
    return dict(schema=1,corpus_id='test',batches=[dict(id='batch-1',label='Batch one',items=[row])])


def viewer(tmp_path):
    snapshot=dict(candidates={A:[dict(id=REV,sha256=PIN)]},reviews={A+':'+REV:dict(status='approved')})
    v=SimpleNamespace(file=tmp_path/'caf-state.json',catalog=catalog(),lock=threading.RLock(),state=dict(version=3,queue=[dict(asset=A,revision=REV,sha256=PIN,status='needs_work',notes='Keep this note')]))
    v.reader=SimpleNamespace(corpus_id='test',snapshot=lambda:copy.deepcopy(snapshot))
    return v,snapshot


def test_eligibility_excludes_auxiliary_only_maps():
    assert composed_assets(catalog())=={A,B}


@pytest.mark.parametrize('change',[
    lambda d:d.update(corpus_id='other'),
    lambda d:d['batches'][0]['items'][0].update(revision='faithful'),
    lambda d:d['batches'][0]['items'][0].update(sha256='bad'),
    lambda d:d['batches'][0]['items'].append(copy.deepcopy(d['batches'][0]['items'][0])),
    lambda d:d['batches'][0]['items'][0].update(review_url='javascript:alert(1)'),
    lambda d:d['batches'][0]['items'][0].update(review_url='https://example.com/'),
    lambda d:d['batches'][0]['items'][0].update(revision=None),
    lambda d:d['batches'][0]['items'][0].pop('revision'),
    lambda d:d['batches'][0]['items'][0].pop('sha256'),
])
def test_bad_identity_or_links_are_rejected(change):
    d=index();change(d)
    with pytest.raises((Invalid,ValueError)):validate_index(d,'test')


def test_live_status_join_does_not_modify_reviews_queue_or_index(tmp_path):
    v,snapshot=viewer(tmp_path);d=index();p=tmp_path/'batch-review.json';p.write_text(json.dumps(d));before=(copy.deepcopy(v.state),copy.deepcopy(snapshot),p.read_bytes())
    result=batch_review(v);row=result['batches'][0]['items'][0]
    assert row['available'] and row['inspection_status']=='needs_work' and row['inspection_notes']=='Keep this note'
    assert row['art_status']=='approved' and REV in row['caf_url'] and row['image_url'].endswith(REV)
    assert before==(v.state,snapshot,p.read_bytes())
    v.state['queue'][0]['status']='inspected';assert batch_review(v)['batches'][0]['items'][0]['inspection_status']=='inspected'


@pytest.mark.parametrize('case',['held','missing','mismatch','unmapped','queue-mismatch'])
def test_no_fallback_for_unavailable_revision_or_mapping(tmp_path,case):
    v,snapshot=viewer(tmp_path);d=index();r=d['batches'][0]['items'][0]
    if case=='held':r.update(revision=None,sha256=None)
    if case=='missing':snapshot['candidates']={}
    if case=='mismatch':snapshot['candidates'][A][0]['sha256']='f'*64
    if case=='unmapped':v.catalog['groups']=[]
    if case=='queue-mismatch':v.state['queue'][0]['sha256']='f'*64
    (tmp_path/'batch-review.json').write_text(json.dumps(d));row=batch_review(v)['batches'][0]['items'][0]
    assert not row['available'] and row['reason'] and row['caf_url'] is None and row['inspection_status']=='unavailable'


def test_optional_index_and_symlink_guard(tmp_path):
    v,_=viewer(tmp_path);assert batch_review(v)['batches']==[]
    other=tmp_path/'other.json';other.write_text(json.dumps(index()));(tmp_path/'batch-review.json').symlink_to(other)
    with pytest.raises(Invalid):batch_review(v)


def test_http_resources_and_index_are_read_only_and_same_origin(tmp_path):
    v,snapshot=viewer(tmp_path);(tmp_path/'batch-review.json').write_text(json.dumps(index()));before=copy.deepcopy(v.state)
    server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(v,'synthetic-token'));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        for path in ['/caf-batches','/caf-batches.js','/caf-batches.css','/api/caf/batches']:
            with urlopen(f'http://127.0.0.1:{server.server_port}'+path) as response:
                raw=response.read();assert response.status==200 and raw
                assert "connect-src 'self'" in response.headers['Content-Security-Policy']
                if path.endswith('/batches'):assert 'token' not in json.loads(raw)
        assert v.state==before
    finally:server.shutdown();server.server_close();thread.join()
