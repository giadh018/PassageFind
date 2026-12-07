from io import BytesIO
import os
from pathlib import Path
import re
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pypdf import PdfReader
from .store import Store, StoreError
from .retrieval import Retriever, generate_ollama

ROOT=Path(__file__).resolve().parents[1]
MAX_BYTES=5*1024*1024


def extract(filename, raw):
    if not raw:
        raise StoreError('The file is empty.')
    if filename.lower().endswith('.txt'):
        try:
            text=raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            raise StoreError('TXT files must use UTF-8 encoding.')
        if '\x00' in text:
            raise StoreError('Binary content is not a text document.')
        return [(1,text)]
    if filename.lower().endswith('.pdf'):
        if not raw.startswith(b'%PDF-'):
            raise StoreError('This is not a valid PDF.')
        try:
            reader=PdfReader(BytesIO(raw))
            if reader.is_encrypted:
                raise StoreError('Password-protected PDFs are not supported.')
            if len(reader.pages)>100:
                raise StoreError('Maximum 100 PDF pages.')
            return [(i+1,p.extract_text() or '') for i,p in enumerate(reader.pages)]
        except StoreError:
            raise
        except Exception:
            raise StoreError('Cannot read this PDF. Try a text-based PDF or UTF-8 TXT.')
    raise StoreError('Upload a PDF or UTF-8 TXT file.')


class Question(BaseModel):
    question: str=Field(min_length=3,max_length=1000)
    document_id: str | None=None
    generation: str='extractive'


def create_app(db_path=None, mode=None, retriever=None):
    app=FastAPI(title='PassageFind',version='0.1.0')
    store=Store(db_path or os.getenv('PF_DB',str(ROOT/'data/knowledge.db')))
    mode=mode or os.getenv('PF_RETRIEVAL','lexical')
    if mode not in ('lexical','semantic'):
        raise ValueError('PF_RETRIEVAL must be lexical or semantic')
    engine=retriever or Retriever(mode)
    app.state.store=store

    @app.exception_handler(StoreError)
    async def store_error(_, exc):
        return JSONResponse({'detail':str(exc)},status_code=exc.status)

    @app.middleware('http')
    async def headers(request,call_next):
        response=await call_next(request)
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
        response.headers['Cache-Control']='no-store'
        return response

    @app.get('/api/health')
    def health():
        return {'status':'ok','retrieval':mode,'ollama_available':bool(os.getenv('PF_OLLAMA_MODEL'))}

    @app.get('/api/documents')
    def documents():
        return store.list()

    @app.get('/api/documents/{doc_id}/history')
    def history(doc_id:str):
        return store.history(doc_id)

    @app.post('/api/documents')
    async def upload(file:UploadFile=File(...),title:str=Form(''),document_id:str | None=Form(None),
                     expected_version:int | None=Form(None)):
        try:
            raw=await file.read(MAX_BYTES+1)
        finally:
            await file.close()
        if len(raw)>MAX_BYTES:
            raise StoreError('Maximum file size is 5 MB.',413)
        filename=Path((file.filename or 'document.txt').replace('\\','/')).name[:160]
        title=title.strip() or Path(filename).stem
        if len(title)>120:
            raise StoreError('Title must be 120 characters or fewer.')
        return store.ingest(title,filename,extract(filename,raw),document_id,expected_version)

    @app.delete('/api/documents/{doc_id}')
    def delete(doc_id:str):
        store.delete(doc_id)
        return {'status':'deleted'}

    @app.get('/api/sources/{source_id}')
    def source(source_id:str):
        return store.source(source_id)

    @app.post('/api/query')
    def query(body:Question):
        question=body.question.strip()
        if len(question)<3:
            raise HTTPException(422,'Enter a question with at least 3 non-space characters.')
        if body.generation not in ('extractive','ollama'):
            raise HTTPException(422,'Unknown answer mode')
        if body.document_id:
            store.history(body.document_id) # Explicit 404 for a stale selection.
        hits=engine.search(store.active_chunks(body.document_id),question)
        sources=[{'citation':f'S{i+1}',**h} for i,h in enumerate(hits)]
        if not hits:
            return {'answer':'No sufficiently matching passage was found. Try a more specific question or upload a relevant document.',
                    'sources':[],'mode':'no_match','retrieval':mode,'citations':[]}
        if body.generation=='ollama':
            model=os.getenv('PF_OLLAMA_MODEL')
            if not model:
                raise HTTPException(503,'Local LLM is not configured. Choose source excerpts instead.')
            try:
                answer,citations=generate_ollama(question,hits,model)
            except Exception:
                raise HTTPException(502,'Local model failed or returned invalid citations. No generated answer was accepted.')
            return {'answer':answer,'citations':citations,'sources':sources,'mode':'ollama','retrieval':mode}
        return {'answer':'Matching source excerpts are shown below. These are retrieved passages, not a generated answer.',
                'citations':[s['citation'] for s in sources],'sources':sources,'mode':'extractive','retrieval':mode}

    dist=ROOT/'frontend/dist'
    if dist.exists():
        app.mount('/assets',StaticFiles(directory=dist/'assets'),name='assets')
        @app.get('/')
        def index():
            return FileResponse(dist/'index.html')
    return app
