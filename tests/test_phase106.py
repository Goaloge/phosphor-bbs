"""Der Balken in den gerahmten Listen hat seine eigene Farbe, nicht die des Rahmens (0.58.0)."""
import asyncio_quiet  # noqa: F401

import re
import unittest

from test_phase103 import ListFirstTests
from test_phase24 import raw_until


class FramedBarTests(ListFirstTests):
    async def test_the_selected_row_of_the_area_list_has_a_background(self):
        self.board()
        c = await self.login("")
        c.send("M")
        await raw_until(c, "Messages")
        c.send("A")
        raw = await raw_until(c, "Liste")                 # endet unmittelbar vor dem Namen des Bretts, der auf dem Balken steht
        row = raw[-120:]
        self.assertTrue(re.search(r"\x1b\[(?:[0-9]+;)*4[1-7]m", row), repr(row))      # Hintergrundfarbe vor der Zeile


if __name__ == "__main__":
    unittest.main()
