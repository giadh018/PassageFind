"""Atomic document ingestion. Revisions and chunks live in the same SQLite transaction."""
import hashlib
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


def canonical(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()


class StoreError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.db() as conn:
            conn.executescript('''
              CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, current_version INTEGER NOT NULL);
              CREATE TABLE IF NOT EXISTS revisions (
                document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                version INTEGER NOT NULL, digest TEXT NOT NULL, filename TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                PRIMARY KEY(document_id, version));
              CREATE TABLE IF NOT EXISTS chunks (
                id TEXT PRIMARY KEY, document_id TEXT NOT NULL, version INTEGER NOT NULL,
                page INTEGER NOT NULL, ordinal INTEGER NOT NULL, text TEXT NOT NULL,
                FOREIGN KEY(document_id,version) REFERENCES revisions(document_id,version) ON DELETE CASCADE);
              CREATE INDEX IF NOT EXISTS chunk_revision ON chunks(document_id,version);
            ''')

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def list(self):
        with self.db() as conn:
            return [dict(r) for r in conn.execute('''
              SELECT d.id,d.title,d.current_version,r.filename,r.created_at,COUNT(c.id) AS chunks
              FROM documents d JOIN revisions r ON r.document_id=d.id AND r.version=d.current_version
              JOIN chunks c ON c.document_id=d.id AND c.version=d.current_version
              GROUP BY d.id ORDER BY r.created_at DESC,d.id''')]

    def history(self, document_id):
        with self.db() as conn:
            if not conn.execute('SELECT 1 FROM documents WHERE id=?',(document_id,)).fetchone():
                raise StoreError('Document not found',404)
            return [dict(r) for r in conn.execute('''SELECT version,filename,created_at FROM revisions
              WHERE document_id=? ORDER BY version DESC''',(document_id,))]

    def ingest(self, title, filename, pages, document_id=None, expected_version=None):
        # Preserve text/case; normalise whitespace for duplicate comparison only.
        digest = hashlib.sha256(canonical('\n'.join(text for _,text in pages)).encode()).hexdigest()
        blocks = []
        for page, text in pages:
            words = text.split()
            for start in range(0,len(words),140):
                block = ' '.join(words[start:start+180])
                if block:
                    blocks.append((page,block))
                if start+180 >= len(words):
                    break
        if not blocks:
            raise StoreError('No readable text. Scanned PDFs need OCR before uploading.')
        if len(blocks)>400:
            raise StoreError('Document is too long (maximum 400 chunks).')
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            current = None
            if document_id:
                current = conn.execute('SELECT current_version FROM documents WHERE id=?',(document_id,)).fetchone()
                if not current:
                    raise StoreError('Document not found',404)
                # Safe retries are idempotent even if the successful response was lost.
                previous = conn.execute('SELECT digest FROM revisions WHERE document_id=? AND version=?',
                                        (document_id,current['current_version'])).fetchone()
                if previous['digest']==digest:
                    return {'status':'unchanged','id':document_id,'version':current['current_version']}
                if expected_version != current['current_version']:
                    raise StoreError('This document changed. Refresh before updating.',409)
            duplicate = conn.execute('''SELECT d.id,d.current_version FROM documents d JOIN revisions r
              ON r.document_id=d.id AND r.version=d.current_version WHERE r.digest=?''',(digest,)).fetchone()
            if duplicate:
                if document_id:
                    raise StoreError('The same content is already active in another document.',409)
                return {'status':'duplicate','id':duplicate['id'],'version':duplicate['current_version']}
            if current:
                version=current['current_version']+1
                conn.execute('UPDATE documents SET title=?,current_version=? WHERE id=?',(title,version,document_id))
            else:
                count=conn.execute('SELECT count(*) FROM documents').fetchone()[0]
                if count>=50:
                    raise StoreError('Demo limit: 50 documents. Delete an unused document first.')
                document_id=uuid4().hex
                version=1
                conn.execute('INSERT INTO documents VALUES (?,?,?)',(document_id,title,version))
            conn.execute('INSERT INTO revisions(document_id,version,digest,filename) VALUES (?,?,?,?)',
                         (document_id,version,digest,filename))
            conn.executemany('INSERT INTO chunks VALUES (?,?,?,?,?,?)',
              [(f'{document_id}:v{version}:c{i}',document_id,version,page,i,text)
               for i,(page,text) in enumerate(blocks)])
            return {'status':'updated' if current else 'created','id':document_id,'version':version}

    def active_chunks(self, document_id=None):
        with self.db() as conn:
            rows=conn.execute('''SELECT c.*,d.title,r.filename FROM chunks c JOIN documents d
              ON d.id=c.document_id AND d.current_version=c.version JOIN revisions r
              ON r.document_id=c.document_id AND r.version=c.version
              WHERE (? IS NULL OR d.id=?) ORDER BY d.id,c.ordinal''',(document_id,document_id)).fetchall()
            return [dict(r) for r in rows]

    def source(self, chunk_id):
        with self.db() as conn:
            r=conn.execute('''SELECT c.*,d.title,r.filename,(d.current_version=c.version) AS active
              FROM chunks c JOIN documents d ON d.id=c.document_id JOIN revisions r
              ON r.document_id=c.document_id AND r.version=c.version WHERE c.id=?''',(chunk_id,)).fetchone()
            if not r:
                raise StoreError('Source no longer exists',404)
            return dict(r)

    def delete(self, document_id):
        with self.db() as conn:
            if not conn.execute('DELETE FROM documents WHERE id=?',(document_id,)).rowcount:
                raise StoreError('Document not found',404)
