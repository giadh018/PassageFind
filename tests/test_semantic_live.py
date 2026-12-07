"""Opt-in test with actual downloaded ONNX weights, not a mocked embedding."""
import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend.app import create_app


@pytest.mark.skipif(os.getenv('PF_TEST_SEMANTIC')!='1',reason='Opt in to download/run the real embedding model')
def test_real_model_paraphrase_version_update_and_no_match(tmp_path):
    root=Path(__file__).resolve().parents[1]
    with TestClient(create_app(tmp_path/'live.db',mode='semantic')) as client:
        first=client.post('/api/documents',files={'file':('team.txt',(root/'samples/team-handbook-v1.txt').read_bytes())}).json()
        client.post('/api/documents',files={'file':('engineering.txt',(root/'samples/engineering-notes.txt').read_bytes())})
        def query(q):
            return client.post('/api/query',json={'question':q}).json()
        assert '14 days' in query('How far ahead should I ask for time off?')['sources'][0]['text']
        assert query('How do I fix a broken spaceship warp drive?')['mode']=='no_match'
        assert client.post('/api/documents',data={'document_id':first['id'],'expected_version':'1'},
          files={'file':('team-v2.txt',(root/'samples/team-handbook-v2.txt').read_bytes())}).status_code==200
        result=query('How far ahead should I ask for time off?')
        assert result['sources'] and all(s['version']==2 for s in result['sources'])
        assert '7 days' in result['sources'][0]['text'] and '14 days' not in result['sources'][0]['text']
