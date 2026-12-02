"""Read-only consent validation shared by manual and automatic authentication.

The hashes detect inconsistent local records; they are not signatures or identity proof.
"""
import datetime
import hashlib
import json
from pathlib import Path
import re
import uuid


def document(text):
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if len(text.encode('utf-8')) > 131072:
        raise ValueError('notice too large')
    versions = [line[len('文档版本：'):] for line in text.split('\n') if line.startswith('文档版本：')]
    if not versions or not re.fullmatch(r'[0-9A-Za-z._-]{1,64}', versions[0]):
        raise ValueError('invalid notice version')
    return text, versions[0], hashlib.sha256(text.encode('utf-8')).hexdigest()


def receipt_hash(value):
    fields = ['ZUT Campus Consent Receipt v1', value['id'], value['decision'], value['documentVersion'],
              value['documentSHA256'], value['acceptedAt'], value['appVersion']]
    if not all(isinstance(field, str) for field in fields):
        raise ValueError('invalid record fields')
    return hashlib.sha256(('\n'.join(fields) + '\n').encode('utf-8')).hexdigest()


def accepted(root):
    try:
        root = Path(root)
        raw = (root/'consent.json').read_bytes()
        if len(raw) > 262144:
            return False
        value = json.loads(raw)
        if not isinstance(value, dict) or type(value.get('schema')) is not int or value['schema'] != 1 or value.get('decision') != 'agree':
            return False
        uuid.UUID(value['id'])
        datetime.datetime.fromisoformat(value['acceptedAt'].replace('Z', '+00:00'))
        if not re.fullmatch(r'[0-9A-Za-z._-]{1,64}', value['appVersion']):
            return False
        current = document((root/'notice.txt').read_text(encoding='utf-8'))
        saved = document(value['documentText'])
        return (saved == current and value['documentVersion'] == current[1] and value['documentSHA256'] == current[2]
                and value['receiptSHA256'] == receipt_hash(value))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False
