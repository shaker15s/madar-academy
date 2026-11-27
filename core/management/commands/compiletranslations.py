"""
Compile ``locale/*/LC_MESSAGES/django.po`` into ``django.mo``.

Why not Django's ``compilemessages``? It shells out to GNU gettext's
``msgfmt``, which is missing on many Windows machines and slim build
images. This command does the same job in ~50 lines of pure Python, so
``build.sh`` works anywhere Python runs. It supports the subset of the PO
format we use: ``msgid`` / ``msgstr`` with multi-line strings and comments.
"""

import ast
import struct
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


def parse_po(text: str) -> dict[str, str]:
    """Return {msgid: msgstr}. Untranslated entries (empty msgstr) are skipped."""
    messages: dict[str, str] = {}
    msgid = msgstr = None
    current = None  # which field the continuation lines belong to

    def flush():
        """Store the entry just finished (called before the next msgid and at the end)."""
        if msgid is not None and msgstr:
            messages[msgid] = msgstr

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("msgid "):
            flush()
            msgid, msgstr, current = ast.literal_eval(line[6:]), "", "id"
        elif line.startswith("msgstr "):
            msgstr, current = ast.literal_eval(line[7:]), "str"
        elif line.startswith('"'):  # continuation of the previous field
            chunk = ast.literal_eval(line)
            if current == "id":
                msgid += chunk
            else:
                msgstr += chunk
    flush()
    return messages


def write_mo(messages: dict[str, str], path: Path) -> None:
    """Write a GNU .mo file (little-endian, no hash table)."""
    keys = sorted(messages)  # the format requires msgids sorted
    ids = b"".join(k.encode() + b"\0" for k in keys)
    strs = b"".join(messages[k].encode() + b"\0" for k in keys)

    header_size = 7 * 4
    table_size = len(keys) * 8
    ids_start = header_size + 2 * table_size
    strs_start = ids_start + len(ids)

    id_table, str_table = [], []
    id_offset = str_offset = 0
    for key in keys:
        encoded_id, encoded_str = key.encode(), messages[key].encode()
        id_table += [len(encoded_id), ids_start + id_offset]
        str_table += [len(encoded_str), strs_start + str_offset]
        id_offset += len(encoded_id) + 1
        str_offset += len(encoded_str) + 1

    # Header: magic number, version, string count, offsets of both tables, (unused) hash table.
    header = struct.pack("<7I", 0x950412DE, 0, len(keys), header_size, header_size + table_size, 0, 0)
    path.write_bytes(
        header
        + struct.pack(f"<{len(id_table)}I", *id_table)
        + struct.pack(f"<{len(str_table)}I", *str_table)
        + ids
        + strs
    )


class Command(BaseCommand):
    """Management command: `python manage.py compiletranslations`."""
    help = "Compile .po translation files to .mo without needing GNU gettext."

    def handle(self, *args, **options):
        """Compile every .po file found under settings.LOCALE_PATHS, writing the .mo next to it."""
        for locale_dir in settings.LOCALE_PATHS:
            for po_path in Path(locale_dir).glob("*/LC_MESSAGES/*.po"):
                messages = parse_po(po_path.read_text(encoding="utf-8"))
                write_mo(messages, po_path.with_suffix(".mo"))
                language = po_path.parent.parent.name
                summary = f"{po_path.name} ({language}): {len(messages)} messages"
                self.stdout.write(self.style.SUCCESS(summary))
