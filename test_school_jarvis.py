import json
from contextlib import closing
import unittest
import test_school_workflows as fixture


class JarvisWorkflows(unittest.TestCase):
    setUp = fixture.LocalWorkflows.setUp
    request = fixture.LocalWorkflows.request
    admin = fixture.LocalWorkflows.admin
    portal = fixture.LocalWorkflows.portal

    def test_jarvis_read_only(self):
        route = "/api/admin/jarvis-report"
        self.request(route, status=401)
        self.request(route, cookie=self.portal("family@nexbridge.example"), status=401)
        cookie = self.admin()
        _, body = self.request(route + "?day=" + self.day, cookie=cookie)
        report = json.loads(body)
        self.assertEqual(report["schema_version"], 1)
        self.assertEqual(report["mode"], "local-demo")
        self.assertEqual(report["day"], self.day)
        self.assertNotIn('"students":', body)
        self.assertNotIn('"guardian":', body)
        self.assertNotIn('"payments":', body)
        snapshot = self.store.snapshot(self.day)
        self.assertEqual(sum(c["enrolled"] for c in report["classes"]), len(snapshot["students"]))
        self.assertEqual(report["fees"]["collected_today"], snapshot["collected"])
        self.assertEqual(report["office_queue"], self.store.office_queue())
        # Change a fictional record directly inside our isolated test database.
        with closing(self.store.connection()) as db, db:
            db.execute("UPDATE students SET term_fee=term_fee+12345 WHERE id=(SELECT MIN(id) FROM students)")
        _, body2 = self.request(route + "?day=" + self.day, cookie=cookie)
        self.assertEqual(json.loads(body2)["fees"]["billed"], report["fees"]["billed"] + 12345)
        self.request(route + "?day=invalid", cookie=cookie, status=400)
        self.request(route, cookie=cookie, data={"action":"delete"}, status=404)
        self.request("/demo/end", cookie=cookie, form={}, status=303)
        self.request(route, cookie=cookie, status=401)
