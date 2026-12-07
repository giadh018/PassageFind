"""Local development browser check. Uses a fresh browser, temporary DB, fictional sample docs."""
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import httpx
import uvicorn
from playwright.sync_api import sync_playwright, expect
from backend.app import create_app

ROOT=Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory() as temp:
        app=create_app(Path(temp)/'ui.db',mode='semantic')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,log_level='error'))
        worker=threading.Thread(target=server.run,daemon=True);worker.start()
        url=f'http://127.0.0.1:{port}'
        for _ in range(100):
            try:
                if httpx.get(url+'/api/health',trust_env=False).status_code==200:break
            except httpx.TransportError:pass
            time.sleep(.05)
        errors=[]
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.getenv('PF_CHROMIUM','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
                page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
                page.on('pageerror',lambda err:errors.append(str(err)))
                page.goto(url);expect(page.get_by_text('SEMANTIC SEARCH',exact=True)).to_be_visible()
                ROOT.joinpath('screenshots').mkdir(exist_ok=True)
                page.screenshot(path=str(ROOT/'screenshots/01-workspace.png'),full_page=True)
                def upload(filename,title):
                    page.get_by_label('Document title',exact=True).fill(title)
                    page.locator('input[type=file]').set_input_files(str(ROOT/'samples'/filename))
                    page.get_by_role('button',name='Add document',exact=True).click()
                    expect(page.get_by_role('status')).to_contain_text('ready to search')
                page.get_by_role('button',name='＋ Add a document',exact=True).click()
                upload('team-handbook-v1.txt','Team handbook')
                page.get_by_label('What would you like to find?').fill('How far ahead should I ask for time off?')
                page.get_by_role('button',name='Find answers').click()
                expect(page.locator('.source-card')).to_contain_text('14 days')
                expect(page.locator('.source-card')).to_contain_text('v1')
                page.screenshot(path=str(ROOT/'screenshots/02-sourced-results.png'),full_page=True)
                page.get_by_label('What would you like to find?').fill('A changed but unsent question')
                with page.expect_download() as download:
                    page.get_by_role('button',name='Export note').click()
                saved=Path(download.value.path()).read_text()
                assert 'How far ahead should I ask for time off?' in saved and 'A changed but unsent question' not in saved
                page.get_by_role('button',name='Update',exact=True).click()
                page.locator('input[type=file]').set_input_files(str(ROOT/'samples/team-handbook-v2.txt'))
                page.get_by_role('button',name='Save new version',exact=True).click()
                expect(page.get_by_role('status')).to_contain_text('version 2')
                page.get_by_label('What would you like to find?').fill('How far ahead should I ask for time off?')
                page.get_by_role('button',name='Find answers').click()
                expect(page.locator('.source-card')).to_contain_text('7 days')
                expect(page.locator('.source-card')).not_to_contain_text('14 days')
                page.get_by_role('button',name='History',exact=True).click()
                expect(page.get_by_role('dialog')).to_contain_text('Version 2 · current')
                expect(page.get_by_role('dialog')).to_contain_text('Version 1')
                page.screenshot(path=str(ROOT/'screenshots/03-version-history.png'),full_page=True)
                page.get_by_role('button',name='Close history').click()
                page.get_by_role('button',name='＋ Add a document',exact=True).click()
                page.locator('input[type=file]').set_input_files(str(ROOT/'samples/team-handbook-v2.txt'))
                page.get_by_role('button',name='Add document',exact=True).click()
                expect(page.get_by_role('status')).to_contain_text('Duplicate')
                expect(page.locator('.document')).to_have_count(1)
                page.set_viewport_size({'width':390,'height':844})
                page.screenshot(path=str(ROOT/'screenshots/04-mobile.png'),full_page=True)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.get_by_role('button',name='Delete',exact=True).click()
                page.get_by_role('button',name='Delete document',exact=True).click()
                expect(page.get_by_role('status')).to_contain_text('deleted')
                expect(page.locator('.document')).to_have_count(0)
                # React escapes hostile document content instead of treating it as markup.
                with httpx.Client(base_url=url,trust_env=False) as client:
                    client.post('/api/documents',data={'title':'<img src=x onerror=alert(1)>'},
                      files={'file':('safe.txt',b'Annual leave policy <script>window.pwned=1</script> requires seven days notice.')})
                page.reload()
                expect(page.locator('.document strong')).to_have_text('<img src=x onerror=alert(1)>')
                assert page.locator('.document img').count()==0
                assert errors==[],errors
                print(json.dumps({'ui':'PASS','flows':['upload','semantic paraphrase','source excerpt','markdown export','version replacement','history','deduplication','mobile width','delete','HTML escaping'],'page_errors':errors}))
                browser.close()
        finally:
            server.should_exit=True;worker.join(timeout=5)


if __name__=='__main__':main()
