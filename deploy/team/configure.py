"""Create private settings and bootstrap a new, isolated HTTP team deployment."""

import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


ROOT = Path(__file__).resolve().parent
SECRET_KEYS = (
    'MONGO_PASSWORD', 'PG_PASSWORD', 'REDIS_PASSWORD', 'MINIO_PASSWORD',
    'AIPROXY_DB_PASSWORD', 'AIPROXY_TOKEN', 'PLUGIN_TOKEN', 'CODE_SANDBOX_TOKEN',
    'ROOT_KEY', 'FILE_TOKEN_KEY', 'AES256_SECRET_KEY', 'INVOKE_TOKEN_SECRET',
    'INITIAL_ROOT_PASSWORD',
)
IMAGE_KEYS = {
    'mongo': 'MONGO_IMAGE', 'vector': 'PGVECTOR_IMAGE', 'redis': 'REDIS_IMAGE',
    'minio': 'MINIO_IMAGE', 'plugin': 'PLUGIN_IMAGE',
    'code_sandbox': 'CODE_SANDBOX_IMAGE', 'aiproxy': 'AIPROXY_IMAGE',
}


def read_settings(root=ROOT):
    """Read generated literal settings; values deliberately contain no shell syntax."""
    return dict(line.split('=', 1) for line in (root / '.env').read_text(encoding='utf-8').splitlines()
                if line and not line.startswith('#') and '=' in line)


def write_private(path, value, exclusive=False):
    """Persist private installation state without logging its contents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x' if exclusive else 'w', encoding='utf-8', newline='\n') as output:
        os.chmod(path, 0o600)
        output.write(value)


def save_settings(values, root=ROOT):
    write_private(root / '.env', ''.join(f'{key}={value}\n' for key, value in values.items()))


def validate_location(url, port, bind):
    """Accept one exact HTTP origin and a literal IPv4 bind address."""
    origin = urllib.parse.urlsplit(url)
    if (origin.scheme != 'http' or not origin.hostname or origin.username or origin.password
            or origin.path or origin.query or origin.fragment or origin.port != port
            or any(char.isspace() for char in url) or any(char in url for char in '$#\\')):
        raise ValueError('Use an exact HTTP origin including the port, without a path or trailing slash')
    if not 1024 <= port <= 65535 or ipaddress.ip_address(bind).version != 4:
        raise ValueError('Use an IPv4 bind address and an unprivileged port')


def initialize(args, root=ROOT):
    """Generate secrets once; keep the first boot private until root is activated."""
    if (root / '.env').exists() or (root / 'private/installation.json').exists():
        raise ValueError('This installation already has settings; existing credentials were preserved')
    url = args.url or f'http://127.0.0.1:{args.port}'
    validate_location(url, args.port, args.bind)
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,45}', args.project):
        raise ValueError('Use a unique lowercase Compose project name')
    lock = json.loads((root / 'images.lock.json').read_text(encoding='utf-8'))
    image = args.image or lock['fastgpt'].get('image')
    if not image or any(char.isspace() for char in image) or '$' in image:
        raise ValueError('No verified main image is recorded; use an explicitly tested --image')
    values = {
        'COMPOSE_PROJECT_NAME': args.project, 'FASTGPT_IMAGE': image,
        'PUBLIC_URL': url, 'HTTP_PORT': str(args.port), 'BIND_ADDRESS': '127.0.0.1',
        'YUNSHU_ADMIN_TEAM_ID': '', 'YUNSHU_TEAM_COLLABORATION_ENABLED': 'true',
        'MINIO_USER': 'yunshu_admin',
    }
    for name, key in IMAGE_KEYS.items():
        values[key] = lock['dependencies'][name]['image']
    values.update({key: secrets.token_hex(24) for key in SECRET_KEYS})
    state = {'project': args.project, 'requested_bind': args.bind, 'started': False,
             'root_activated': False, 'team_id': None}
    write_private(root / '.env', ''.join(f'{key}={value}\n' for key, value in values.items()), exclusive=True)
    write_private(root / 'private/installation.json', json.dumps(state, indent=2) + '\n', exclusive=True)
    print('Private settings created. Run python configure.py start to install and activate the instance.')


def compose(arguments, root=ROOT, capture=False):
    """Target only this bundle's Compose project; never use external deployment files."""
    result = subprocess.run(['docker', 'compose', '--project-directory', str(root), '-f',
                             str(root / 'compose.yaml'), *arguments], cwd=root,
                            text=True, capture_output=capture)
    if result.returncode:
        raise RuntimeError('Team deployment Compose operation failed')
    return result.stdout if capture else None


class NativeClient:
    """Use the configured public origin over the loopback bootstrap connection."""

    def __init__(self, values):
        self.origin = values['PUBLIC_URL']
        self.base = 'http://127.0.0.1:' + values['HTTP_PORT']
        self.cookie_name = 'yunshu_team_session'
        self.token = None
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(self, method, path, body=None, origin=None):
        headers = {'Content-Type': 'application/json', 'Origin': origin or self.origin,
                   'Host': urllib.parse.urlsplit(self.origin).netloc, 'fastgpt-web-request': 'true'}
        if self.token:
            headers['Cookie'] = self.cookie_name + '=' + self.token
        request = urllib.request.Request(self.base + path, method=method, headers=headers,
                                         data=json.dumps(body).encode() if body is not None else None)
        try:
            response = self.opener.open(request, timeout=90)
        except urllib.error.HTTPError as error:
            response = error
        return response.status, json.load(response)

    def checked(self, method, path, body=None):
        status, result = self.request(method, path, body)
        if status != 200 or result.get('code') != 200:
            raise RuntimeError(f'Native API rejected {path.split("?")[0]} (HTTP {status}, code {result.get("code")})')
        return result.get('data')

    def login(self, username, password):
        pre = self.checked('GET', '/api/support/user/account/preLogin?' + urllib.parse.urlencode({'username': username}))
        result = self.checked('POST', '/api/support/user/account/loginByPassword', {
            'username': username, 'password': hashlib.sha256(password.encode()).hexdigest(), 'code': pre['code'],
        })
        self.token = result['token']
        return result


def start(root=ROOT):
    """Bootstrap only this newly generated instance, then expose the requested bind."""
    values = read_settings(root)
    statepath = root / 'private/installation.json'
    state = json.loads(statepath.read_text(encoding='utf-8'))
    if state['project'] != values['COMPOSE_PROJECT_NAME']:
        raise ValueError('The Compose project changed; refusing to attach a different data set')
    if values.get('YUNSHU_ADMIN_TEAM_ID') and values['YUNSHU_ADMIN_TEAM_ID'] != state['team_id']:
        raise ValueError('The bound team changed; refusing to enlarge or replace its sharing scope')
    if not state['started']:
        volumes = subprocess.check_output(['docker', 'volume', 'ls', '--filter',
                    'label=com.docker.compose.project=' + state['project'], '--format', '{{.Name}}'], text=True)
        if volumes.strip():
            raise ValueError('This project already has data volumes. Use a new project name or a verified restore procedure')
        state['started'] = True
        write_private(statepath, json.dumps(state, indent=2) + '\n')
    compose(['up', '-d', '--wait', '--wait-timeout', '300'], root)
    if not state['root_activated']:
        client = NativeClient(values)
        for attempt in range(60):
            try:
                try:
                    login = client.login('root', values['INITIAL_ROOT_PASSWORD'])
                except RuntimeError:
                    login = client.login('root', '123456')
                if login['user']['status'] != 'active':
                    client.checked('POST', '/api/support/user/account/password/activate',
                                   {'newPsw': hashlib.sha256(values['INITIAL_ROOT_PASSWORD'].encode()).hexdigest()})
                    client.login('root', values['INITIAL_ROOT_PASSWORD'])
                break
            except (RuntimeError, urllib.error.URLError, OSError):
                if attempt == 59:
                    raise RuntimeError('Root activation failed; the first-boot listener remains on loopback') from None
                time.sleep(2)
        team = client.checked('GET', '/api/yunshu/team')['currentTeamId']
        state.update(root_activated=True, team_id=team)
        write_private(statepath, json.dumps(state, indent=2) + '\n')
    existing = values.get('YUNSHU_ADMIN_TEAM_ID')
    if existing and existing != state['team_id']:
        raise ValueError('The bound team changed; refusing to enlarge or replace its sharing scope')
    values.update(YUNSHU_ADMIN_TEAM_ID=state['team_id'], BIND_ADDRESS=state['requested_bind'])
    save_settings(values, root)
    compose(['up', '-d', '--no-deps', '--wait', '--wait-timeout', '180', 'fastgpt-app'], root)
    print('Team instance ready at ' + values['PUBLIC_URL'] + '. Login: root; password is INITIAL_ROOT_PASSWORD in the private .env file.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('--url')
    init.add_argument('--port', type=int, default=8084)
    init.add_argument('--bind', default='127.0.0.1')
    init.add_argument('--project', default='yunshu-team')
    init.add_argument('--image', help='Explicit build/test image; normal deployments use images.lock.json')
    commands.add_parser('start')
    args = parser.parse_args()
    try:
        initialize(args) if args.command == 'init' else start()
    except (ValueError, RuntimeError, FileNotFoundError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
