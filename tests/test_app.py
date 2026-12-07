from io import BytesIO
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from backend.app import create_app
from backend.retrieval import Retriever, generate_ollama


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path/'test.db')) as c:
        yield c


def put(client,text='Annual leave requests must be approved by your manager at least 14 days in advance.',**extra):
    return client.post('/api/documents',data=extra,files={'file':('handbook.txt',text.encode(),'text/plain')})


def ask(client,question='How many days in advance should I request annual leave?',**extra):
    return client.post('/api/query',json={'question':question,**extra})


def test_upload_search_and_evidence(client):
    doc=put(client).json()
    result=ask(client).json()
    assert result['mode']=='extractive'
    source=result['sources'][0]
    assert source['document_id']==doc['id'] and source['version']==1
    assert '14 days' in source['text']
    evidence=client.get('/api/sources/'+source['id']).json()
    assert evidence['text']==source['text'] and evidence['active']==1


def test_duplicate_is_idempotent_with_whitespace_normalisation(client):
    first=put(client).json()
    repeated=put(client,'Annual leave requests must be approved by your manager\n at least 14 days in advance.').json()
    assert repeated['id']==first['id'] and repeated['status']=='duplicate'
    assert len(client.get('/api/documents').json())==1


def test_update_replaces_active_content_and_preserves_auditable_history(client):
    first=put(client).json()
    old_source=ask(client).json()['sources'][0]['id']
    new_text='Annual leave requests must be approved by your manager at least 7 days in advance.'
    updated=put(client,new_text,document_id=first['id'],expected_version='1').json()
    assert updated['version']==2
    result=ask(client).json()
    assert all(s['version']==2 and '14 days' not in s['text'] for s in result['sources'])
    assert '7 days' in result['sources'][0]['text']
    assert client.get('/api/sources/'+old_source).json()['active']==0
    assert [r['version'] for r in client.get(f"/api/documents/{first['id']}/history").json()]==[2,1]
    retry=put(client,new_text,document_id=first['id'],expected_version='1').json()
    assert retry['status']=='unchanged' and retry['version']==2


def test_stale_writer_cannot_overwrite_newer_version(client):
    doc=put(client).json()
    assert put(client,'Current policy: annual leave needs seven days notice.',document_id=doc['id'],expected_version='1').status_code==200
    stale=put(client,'Stale draft: annual leave needs zero days notice.',document_id=doc['id'],expected_version='1')
    assert stale.status_code==409
    assert len(client.get(f"/api/documents/{doc['id']}/history").json())==2


def test_duplicate_update_conflict_leaves_original_unchanged(client):
    a=put(client,'Expense reimbursements are limited to 80 euros.').json()
    b=put(client).json()
    assert put(client,'Expense reimbursements are limited to 80 euros.',document_id=b['id'],expected_version='1').status_code==409
    assert len(client.get('/api/documents').json())==2
    assert client.get(f"/api/documents/{b['id']}/history").json()[0]['version']==1


def test_delete_removes_every_revision_and_sources(client):
    doc=put(client).json()
    old_source=ask(client).json()['sources'][0]['id']
    put(client,'Annual leave needs seven days notice.',document_id=doc['id'],expected_version='1')
    assert client.delete('/api/documents/'+doc['id']).status_code==200
    assert ask(client).json()['sources']==[]
    assert client.get('/api/sources/'+old_source).status_code==404
    with client.app.state.store.db() as conn:
        assert conn.execute('SELECT count(*) FROM revisions').fetchone()[0]==0
        assert conn.execute('SELECT count(*) FROM chunks').fetchone()[0]==0


def test_no_match_does_not_invent_an_answer(client):
    put(client)
    result=ask(client,'Quantum superconducting qubits').json()
    assert result['mode']=='no_match' and result['sources']==[]


def test_scoped_query_cannot_leak_other_documents(client):
    a=put(client,'Expense reimbursement is capped at 80 euros.').json()
    b=put(client).json()
    result=ask(client,'Expense reimbursement',document_id=b['id']).json()
    assert result['sources']==[]
    assert ask(client,document_id='missing').status_code==404


@pytest.mark.parametrize('name,raw',[('script.exe',b'hello'),('bad.txt',b'\xff'),('empty.txt',b''),('fake.pdf',b'not pdf'),('binary.txt',b'a\x00b')])
def test_invalid_uploads_are_rejected_without_writes(client,name,raw):
    response=client.post('/api/documents',files={'file':(name,raw)})
    assert response.status_code==400
    assert client.get('/api/documents').json()==[]


def test_upload_size_limit(client):
    assert client.post('/api/documents',files={'file':('large.txt',b'x'*(5*1024*1024+1))}).status_code==413


def test_pdf_page_citations(client):
    buffer=BytesIO();pdf=canvas.Canvas(buffer)
    pdf.drawString(40,700,'Welcome to the handbook.');pdf.showPage()
    pdf.drawString(40,700,'Expense reimbursement has a limit of 120 euros.');pdf.save()
    response=client.post('/api/documents',files={'file':('policy.pdf',buffer.getvalue(),'application/pdf')})
    assert response.status_code==200
    result=ask(client,'Expense reimbursement limit').json()
    assert result['sources'][0]['page']==2
    assert '120 euros' in result['sources'][0]['text']


def test_empty_pdf_rejected(client):
    buffer=BytesIO();pdf=canvas.Canvas(buffer);pdf.showPage();pdf.save()
    assert client.post('/api/documents',files={'file':('scan.pdf',buffer.getvalue())}).status_code==400


def test_local_mode_never_uses_generation_provider(client,monkeypatch):
    def forbidden(*args,**kwargs):
        raise AssertionError('Network must not be used')
    monkeypatch.setattr('urllib.request.urlopen',forbidden)
    put(client)
    assert ask(client).status_code==200
    monkeypatch.delenv('PF_OLLAMA_MODEL',raising=False)
    assert ask(client,generation='ollama').status_code==503


def test_question_validation(client):
    for q in ['', '   ', 'x'*1001]:
        assert ask(client,q).status_code==422
    assert ask(client,generation='unknown').status_code==422


def test_restart_persists_library(tmp_path):
    path=tmp_path/'persist.db'
    with TestClient(create_app(path)) as c:
        put(c)
    with TestClient(create_app(path)) as c:
        assert len(c.get('/api/documents').json())==1
        assert ask(c).json()['sources']


def test_concurrent_duplicate_ingestion_is_serialised(tmp_path):
    store=create_app(tmp_path/'concurrent.db').state.store
    def upload(_):
        return store.ingest('policy','policy.txt',[(1,'Annual leave policy: request 14 days in advance.')])
    with ThreadPoolExecutor(max_workers=4) as executor:
        results=list(executor.map(upload,range(4)))
    assert len({r['id'] for r in results})==1
    assert sum(r['status']=='created' for r in results)==1


class StubEmbedder:
    def embed(self,texts):
        return [np.array([1.,0.]) if 'leave' in t else np.array([0.,1.]) for t in texts]
    def query_embed(self,question):
        return [np.array([1.,0.])]


def test_semantic_cache_cannot_resurrect_stale_chunks():
    retriever=Retriever('semantic',StubEmbedder())
    old={'id':'doc:v1:c0','text':'leave requires 14 days'}
    new={'id':'doc:v2:c0','text':'leave requires 7 days'}
    assert retriever.search([old],'holiday')[0]['id']==old['id']
    assert retriever.search([new],'holiday')[0]['id']==new['id']
    assert old['id'] not in retriever.cache
    assert retriever.search([],'holiday')==[]


@pytest.mark.parametrize('answer,citations,valid',[
    ('Request 14 days in advance [S1].',['S1'],True),
    ('Unsupported [S99].',['S99'],False),
    ('No inline reference.',['S1'],False),
    ('Wrong list [S1].',['S2'],False),
])
def test_generated_citation_validation(monkeypatch,answer,citations,valid):
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,*args):return json.dumps({'response':json.dumps({'answer':answer,'citations':citations})}).encode()
    monkeypatch.setattr('urllib.request.urlopen',lambda *a,**k:Response())
    if valid:
        assert generate_ollama('leave',[{'text':'Request leave 14 days in advance.'}],'test')[0]==answer
    else:
        with pytest.raises(ValueError):
            generate_ollama('leave',[{'text':'Request leave 14 days in advance.'}],'test')
