import hashlib
import io
import unittest
from unittest.mock import patch

from scripts import demo_snapshot as demo


class SnapshotDownloadTests(unittest.TestCase):
    def download(self, status, data, content_range=None):
        response = io.BytesIO(data)
        response.status = status
        response.headers = {'Content-Range': content_range}
        destination = io.BytesIO()
        with patch.multiple(demo, OFFSET=3, SIZE=4, ASSET_SIZE=10,
                            SHA256=hashlib.sha256(b'demo').hexdigest()), \
                patch.object(demo, 'urlopen', return_value=response) as opened:
            demo.download_snapshot(destination)
            request = opened.call_args.args[0]
            self.assertEqual(request.get_header('Range'), 'bytes=3-6')
        return destination.getvalue()

    def test_partial_response(self):
        self.assertEqual(self.download(206, b'demo', 'bytes 3-6/10'), b'demo')

    def test_proxy_returns_the_entire_resource(self):
        self.assertEqual(self.download(200, b'xyzdemoxyz'), b'demo')

    def test_mismatched_range_truncation_or_corruption_is_rejected(self):
        for body, header, error in [(b'demo', 'bytes 0-3/10', ValueError),
                                    (b'dem', 'bytes 3-6/10', EOFError),
                                    (b'zero', 'bytes 3-6/10', ValueError)]:
            with self.subTest(body=body, header=header), self.assertRaises(error):
                self.download(206, body, header)
