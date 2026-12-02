"""Consent receipts compatible with the Mac canonical hashing format."""
import datetime
import json
import os
from pathlib import Path
import uuid
from notice_core import document, receipt_hash, accepted
from win_platform import ROOT, ASSETS, VERSION


def notice():
    return document((ASSETS / 'notice.txt').read_text(encoding='utf-8'))


def accept(root=ROOT):
    root = Path(root)
    text, version, digest = notice()
    root.mkdir(parents=True, exist_ok=True)
    receipt = dict(schema=1, decision='agree', id=str(uuid.uuid4()), documentVersion=version,
                   documentSHA256=digest, documentText=text,
                   acceptedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
                   appVersion=VERSION)
    receipt['receiptSHA256'] = receipt_hash(receipt)
    history = root / 'consent-history'
    history.mkdir(exist_ok=True)
    raw = json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2)
    (history / (receipt['receiptSHA256'] + '.json')).write_text(raw, encoding='utf-8')
    for name, value in [('notice.txt', text), ('consent.json', raw)]:
        temp = root / (name + '.new')
        temp.write_text(value, encoding='utf-8')
        os.replace(temp, root / name)
    if not accepted(root):
        raise RuntimeError('同意记录未能保存，请检查用户目录的写入权限')
    return receipt


def current(root=ROOT):
    try:
        return accepted(root) and document((Path(root) / 'notice.txt').read_text(encoding='utf-8')) == notice()
    except (OSError, ValueError):
        return False
