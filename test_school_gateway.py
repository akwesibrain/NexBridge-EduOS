import json
import sys
import unittest
from unittest.mock import patch
from contextlib import closing
from http.client import HTTPConnection
import serve
import test_school_workflows as fixture
from school_jarvis_gateway import JarvisGateway, GatewayError, dpapi, MODEL

class GatewayTests(unittest.TestCase):
    def test_privacy_and_rate_limit(self):
        calls=[]
        gateway=JarvisGateway(lambda:"synthetic-key",lambda key,keywords,system:calls.append((keywords,system)) or "attendance")
        self.assertTrue(gateway.status()["configured"])
        for payload in ({"keywords":"show John attendance"},{"keywords":"attendance 123"},{"keywords":"attendance","key":"abc"},{"question":"attendance"}):
            with self.assertRaises(GatewayError) as ctx:gateway.classify(payload)
            self.assertEqual(ctx.exception.status,400)
        self.assertEqual(calls,[])
        for _ in range(5):self.assertEqual(gateway.classify({"keywords":"show attendance"})["intent"],"attendance")
        with self.assertRaises(GatewayError) as ctx:gateway.classify({"keywords":"attendance"})
        self.assertEqual(ctx.exception.status,429)
        self.assertEqual(len(calls),5)
    def test_no_key_or_invalid_answer(self):
        gateway=JarvisGateway(lambda:"",lambda *_:self.fail("unexpected network"))
        self.assertFalse(gateway.status()["configured"])
        with self.assertRaises(GatewayError) as ctx:gateway.classify({"keywords":"fees"})
        self.assertEqual(ctx.exception.status,503)
        gateway=JarvisGateway(lambda:"synthetic",lambda *_:"change records")
        self.assertEqual(gateway.classify({"keywords":"fees"})["intent"],"unsupported")
    @unittest.skipUnless(sys.platform=="win32","DPAPI is Windows-only")
    def test_encryption_round_trip(self):
        dummy=b"synthetic-do-not-store"
        ciphertext=dpapi(dummy,True)
        self.assertNotIn(dummy,ciphertext)
        self.assertEqual(dpapi(ciphertext,False),dummy)

class GatewayRoutes(unittest.TestCase):
    setUp=fixture.LocalWorkflows.setUp
    request=fixture.LocalWorkflows.request
    admin=fixture.LocalWorkflows.admin
    portal=fixture.LocalWorkflows.portal
    def test_authenticated_server_only_ai(self):
        calls=[]
        gateway=JarvisGateway(lambda:"synthetic-secret",lambda key,keywords,system:calls.append(keywords) or "weekly")
        self.addCleanup(patch.stopall)
        patch.object(serve,"jarvis_gateway",gateway).start()
        status,route="/api/admin/jarvis-ai","/api/admin/jarvis-intent"
        self.request(status,status=401)
        self.request(route,data={"keywords":"weekly"},status=401)
        family=self.portal("family@nexbridge.example")
        self.request(route,cookie=family,data={"keywords":"weekly"},status=401)
        cookie=self.admin()
        _,body=self.request(status,cookie=cookie)
        self.assertEqual(json.loads(body),{"configured":True,"model":MODEL,"mode":"local-demo"})
        self.assertNotIn("synthetic-secret",body)
        _,body=self.request(route,cookie=cookie,data={"keywords":"school weekly briefing"})
        self.assertEqual(json.loads(body)["intent"],"weekly")
        self.assertNotIn("synthetic-secret",body)
        self.request(route,cookie=cookie,data={"keywords":"John 123"},status=400)
        with closing(HTTPConnection(self.host,timeout=10)) as con:
            con.request("POST",route,body=json.dumps({"keywords":"weekly"}),headers={"Cookie":cookie,"Origin":"https://example.com","Content-Type":"application/json"})
            self.assertEqual(con.getresponse().status,403)
        self.assertEqual(calls,["school weekly briefing"])
        self.request("/demo/end",cookie=cookie,form={},status=303)
        self.request(route,cookie=cookie,data={"keywords":"weekly"},status=401)
