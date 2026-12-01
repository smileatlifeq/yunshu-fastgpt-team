"""Collect service failures while removing generated credentials from CI output."""

import json
from pathlib import Path
import re
import subprocess

import configure

values = configure.read_settings()
sensitive = [values[key] for key in configure.SECRET_KEYS]
accounts = configure.ROOT / 'private/smoke-accounts.json'
if accounts.exists():
    sensitive += [row['password'] for row in json.loads(accounts.read_text())]
result = subprocess.run(['docker', 'compose', '--project-directory', str(configure.ROOT),
                         '-f', str(configure.ROOT / 'compose.yaml'), 'logs', '--no-color', '--tail', '100'],
                        capture_output=True, text=True)
text = result.stdout + result.stderr
containers = configure.compose(['ps', '--all', '--quiet'], capture=True).split()
for container in containers:
    state = subprocess.run(['docker', 'inspect', '--format', '{{json .State}}', container],
                           capture_output=True, text=True)
    text += '\n' + state.stdout + state.stderr
for value in sensitive:
    text = text.replace(value, '<redacted>')
text = re.sub(r'(?i)(bearer\s+)[^\s"\']+', r'\1<redacted>', text)
text = re.sub(r'[A-Za-z0-9_-]{40,}', '<long-value-redacted>', text)
(configure.ROOT / 'diagnostics.txt').write_text(text, encoding='utf-8')
print(text)
