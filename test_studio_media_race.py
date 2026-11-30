"""An artifact removed before opening must not send a successful response."""
import unittest
from unittest.mock import Mock

from studio import DeskHandler


class MediaOpenRaceTests(unittest.TestCase):
    def test_disappeared_media_is_reported_before_success_headers(self):
        handler = object.__new__(DeskHandler)
        handler.headers = {}
        handler.command = 'GET'
        handler._headers = Mock()
        path = Mock()
        path.suffix = '.mp4'
        path.stat.return_value.st_size = 10
        path.open.side_effect = FileNotFoundError('removed before open')
        with self.assertRaises(FileNotFoundError):
            handler._file(path, 'preview', 'c01')
        handler._headers.assert_not_called()


if __name__ == '__main__':
    unittest.main()
