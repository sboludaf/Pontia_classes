"""Prueba las funciones copiables de Lab 1 sin SDK, red ni cuenta de AWS."""
import base64
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import types
import unittest
from unittest.mock import patch


class Table:
    def __init__(self):
        self.items = {}

    def put_item(self, *, Item):
        assert type(Item.get("grade", 0)) in (int, Decimal)
        self.items[Item["id"]] = Item

    def scan(self, *, Limit):
        items = list(self.items.values())[:Limit]
        return {"Items": items, "Count": len(items)}


class TestFunctionUrls(unittest.TestCase):
    def setUp(self):
        self.table = Table()
        boto3 = types.SimpleNamespace(
            resource=lambda _: types.SimpleNamespace(Table=lambda _: self.table)
        )
        guide = Path(__file__).resolve().parents[1] / "Laboratorio 1.md"
        blocks = re.findall(r"```python\n(.*?)\n```", guide.read_text(), re.S)
        self.assertEqual(len(blocks), 2)
        handlers = []
        with patch.dict(sys.modules, {"boto3": boto3}), patch.dict(
            "os.environ", {"TABLE_NAME": "synthetic-notes"}
        ):
            for code in blocks:
                namespace = {}
                exec(compile(code, str(guide), "exec"), namespace)
                handlers.append(namespace["lambda_handler"])
        self.write, self.read = handlers

    def event(self, method, **kwargs):
        return {"version": "2.0", "requestContext": {"http": {"method": method}}, **kwargs}

    def test_roundtrip(self):
        rows = []
        for n, grade in enumerate((8.5, 0, None)):
            data = {"name": f"Prueba {n}", "note": f"Nota ficticia {n}"}
            if grade is not None:
                data["grade"] = grade
            encode = n == 1
            body = json.dumps(data)
            if encode:
                body = base64.b64encode(body.encode()).decode()
            result = self.write(
                self.event("POST", body=body, isBase64Encoded=encode), None
            )
            self.assertEqual(result["statusCode"], 201)
            pk = json.loads(result["body"])["id"]
            self.assertEqual(data, {k: v for k, v in self.table.items[pk].items()
                                    if k not in ("id", "created_at")})
            rows.append((pk, grade))
        result = self.read(self.event("GET"), None)
        received = {x["id"]: x for x in json.loads(result["body"])["items"]}
        for pk, grade in rows:
            if grade is None:
                self.assertNotIn("grade", received[pk])
            else:
                self.assertEqual(received[pk]["grade"], grade)
                self.assertIn(type(received[pk]["grade"]), (int, float))
        for limit in (1, 2):
            result = self.read(self.event("GET", queryStringParameters={"limit": str(limit)}), None)
            self.assertEqual(json.loads(result["body"])["count"], limit)

    def test_invalid_requests(self):
        for body in ("{", "[]", '{"name":"X","note":"Y","grade":true}',
                     '{"name":"X","note":"Y","grade":11}'):
            self.assertEqual(self.write(self.event("POST", body=body), None)["statusCode"], 400)
        self.assertEqual(self.write(self.event("POST", body="@@", isBase64Encoded=True), None)["statusCode"], 400)
        self.assertEqual(self.write(self.event("GET"), None)["statusCode"], 405)
        self.assertEqual(self.read(self.event("POST"), None)["statusCode"], 405)
        for limit in ("0", "51", "1.5", "foo"):
            self.assertEqual(self.read(self.event("GET", queryStringParameters={"limit": limit}), None)["statusCode"], 400)
        self.assertFalse(self.table.items)

    def test_direct_console_events(self):
        result = self.write({"name": "Sintético", "note": "Invocación directa"}, None)
        self.assertEqual(201, result["statusCode"])
        self.assertEqual(1, json.loads(self.read({"limit": 1}, None)["body"])["count"])


if __name__ == "__main__":
    unittest.main()
