import unittest
from bounded_json import parse_request, MAX_BYTES, MAX_DEPTH, MAX_NODES


class Wire(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_request('{"sample":"合成","items":[1,true,null,1.5]}'.encode()), {"sample": "合成", "items": [1, True, None, 1.5]})

    def test_duplicate_nested(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":{"b":1,"b":2}}', b'{"a":1,"\\u0061":2}'):
            self.reject(raw)

    def reject(self, raw):
        with self.assertRaisesRegex(ValueError, "^rejected input$"):
            parse_request(raw)

    def test_encoding_and_root(self):
        for raw in (b'\xff', b'\xef\xbb\xbf{}', b'"text"', b'null', b'{"a":"\\ud800"}', b'{"\\udfff":1}', b'{}{}', "{}"):
            self.reject(raw)

    def test_number_limits(self):
        for token in (b'NaN', b'Infinity', b'-Infinity', b'1e999', b'9223372036854775808', b'-9223372036854775809'):
            self.reject(b'[' + token + b']')
        self.assertEqual(parse_request(b'[-9223372036854775808,9223372036854775807]'), [-2**63, 2**63-1])

    def test_structure_bounds(self):
        self.reject(b' ' * (MAX_BYTES+1))
        self.reject(b'[' * MAX_DEPTH + b'0' + b']' * MAX_DEPTH)
        self.reject(b'[' + b'0,' * MAX_NODES + b'0]')
        self.reject(b'[' * 2000 + b']' * 2000)

    def test_no_echo(self):
        self.reject(b'{"synthetic-secret":')
