import io
import json
import wave
import unittest
from http.client import HTTPConnection
from contextlib import closing
from unittest.mock import patch
import serve
from school_jarvis_voice import validate
from school_jarvis_gateway import GatewayError
import test_school_workflows as fixture

def sample():
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000)
        w.writeframes(b'\0\0'*16000)
    return buf.getvalue()

class EmbeddedJarvis(fixture.LocalWorkflows):
    # The parent regression tests are run separately.
    def test_embedded_panel(self):
        self.request('/workspace',status=303)
        admin=self.admin()
        for path in ('/workspace','/school-admin/settings','/school-admin/billing'):
            _,body=self.request(path,cookie=admin)
            self.assertIn('/assets/school-jarvis.js?v=3',body)
        _,body=self.request('/')
        self.assertNotIn('/assets/school-jarvis.js?v=3',body)
    def test_audio_authorization(self):
        path='/api/admin/jarvis-voice'
        self.request(path,status=401)
        family=self.portal('family@nexbridge.example')
        self.request(path,cookie=family,status=401)
        admin=self.admin()
        validate(sample())
        with self.assertRaises(GatewayError):validate(b'broken')
        with patch.object(serve,'jarvis_transcribe',return_value={'text':'show attendance'}) as tr:
            for cookie,origin,expected in [('',self.origin,401),(family,self.origin,401),(admin,'https://example.com',403),(admin,self.origin,200)]:
                with closing(HTTPConnection(self.host,timeout=10)) as con:
                    con.request('POST',path,body=sample(),headers={'Cookie':cookie,'Origin':origin,'Content-Type':'audio/wav'})
                    result=con.getresponse();self.assertEqual(result.status,expected)
                    if expected==200:self.assertEqual(json.loads(result.read())['text'],'show attendance')
            tr.assert_called_once()
    def test_browser(self):
        from playwright.sync_api import sync_playwright, expect
        from school_jarvis_gateway import JarvisGateway
        with patch.object(serve,'jarvis_gateway',JarvisGateway(lambda:'',lambda *_:None)), sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            page=browser.new_page(viewport={'width':1440,'height':900})
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            cookie=self.admin().split('=',1)
            page.context.add_cookies([{'name':cookie[0],'value':cookie[1],'url':self.origin}])
            page.goto(self.origin+'/workspace')
            launcher=page.get_by_role('button',name='Open Jarvis AI')
            expect(launcher).to_be_visible()
            expect(launcher).to_have_text('Jarvis AI')
            button_box=launcher.bounding_box()
            assert button_box['x']>1200 and button_box['y']>820,button_box
            launcher.click()
            panel=page.locator('#school-jarvis-panel')
            assert panel.is_visible()
            box=panel.bounding_box()
            assert box['x']==0 and box['y']==0 and box['width']==1440 and box['height']==900, box
            assert page.locator('.sj-state').inner_text(timeout=5000)
            before=page.url
            panel.get_by_role('button',name='Attendance',exact=True).click()
            panel.locator('.sj-message').last.wait_for()
            expect(panel.locator(".sj-thread")).to_contain_text("EduOS records",timeout=10000)
            panel.get_by_role('textbox',name='Ask Jarvis').fill('What should I do next?')
            panel.get_by_role('button',name='Ask',exact=True).click()
            expect(panel.locator(".sj-thread")).to_contain_text("conversation context",timeout=10000)
            assert page.url==before and len(page.context.pages)==1
            panel.get_by_role('button',name='Close Jarvis').click()
            assert not panel.is_visible()
            expect(launcher).to_be_visible()
            page.goto(self.origin+'/school-admin/settings')
            page.get_by_role('button',name='Open Jarvis AI').click()
            assert panel.is_visible()
            panel.get_by_role('button',name='Fees',exact=True).click()
            expect(panel.locator(".sj-thread")).to_contain_text("outstanding across",timeout=10000)
            page.set_viewport_size({'width':375,'height':720})
            box=panel.bounding_box()
            assert box['x']>=0 and box['x']+box['width']<=375 and box['y']+box['height']<=720
            assert not errors, errors
            page.screenshot(path=str(__import__('pathlib').Path.home()/'AppData'/'Local'/'Temp'/'eduos-jarvis-panel.png'))
            print('Browser verified: same-page icon, attendance, follow-up, settings, fees, phone layout, no errors.')
            browser.close()
