"""Lange Namen in Lightbar-Listen: gekürzt mit „»“, unter dem Balken als Laufschrift."""
import asyncio

from phosphor import listview

long = "CD: Night Owls CD-ROM | Ausgabe 004"
line = "|15" + listview.field(long, 20) + "|07 99"
cut = listview.expand(line)
assert cut == "|15CD: Night Owls CD-R»|07 99", cut
assert listview.visible_len(cut) == 23
assert listview.expand(line, mark="") == "|15CD: Night Owls CD-RO|07 99"
assert listview.expand(line, 0) == "|15CD: Night Owls CD-RO|07 99"
assert "|PI" in listview.expand(line, 10)                        # Striche im Namen bleiben geschützt
assert listview.visible_len(listview.expand(line, 7)) == 23
assert listview.field("kurz", 8) == "kurz    " and listview.field("kurz", 8, pad=False) == "kurz"
assert listview.field("a\x01b\x04c", 8, pad=False) == "abc"


class Term:
    async def read_key(self):
        await asyncio.sleep(2.0)
        return "ENTER"


async def moving():
    seen = []

    async def paint(offset):
        seen.append(offset)

    key = await listview._key_while_moving(Term(), paint)
    assert key == "ENTER" and seen and seen == sorted(set(seen)), seen


asyncio.run(moving())
print("PHASE 169 OK")
