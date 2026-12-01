"""Exercise a fresh Compose installation with two synthetic ordinary members.

Run only against this test bundle's new data. No model provider or production
credentials are used; the workflow actually executes its code node and MCP tool.
"""

import hashlib
import json
from pathlib import Path
import secrets
import sys
import urllib.parse

import configure


def workflow():
    """Build a deterministic start -> code -> reply flow without a model dependency."""
    def node(node_id, kind, name, inputs, outputs):
        return {'nodeId': node_id, 'flowNodeType': kind, 'name': name,
                'inputs': inputs, 'outputs': outputs, 'position': {'x': 0, 'y': 0}}

    def value(key, content, kind='string', render='hidden'):
        return {'key': key, 'label': key, 'value': content, 'valueType': kind, 'renderTypeList': [render]}

    nodes = [
        node('start', 'workflowStart', 'Start',
             [value('userChatInput', '', render='reference')],
             [{'id': 'question', 'key': 'userChatInput', 'label': 'Question', 'valueType': 'string', 'type': 'static'}]),
        node('calc', 'code', 'Isolated code execution', [
            value('codeType', 'js'),
            value('code', 'function main(){ return {result: "YUNSHU-TEAM-" + String(6 * 7)}; }', render='custom'),
            value('system_addInputParam', {}, 'dynamic', 'addInputParam'),
        ], [{'id': 'result', 'key': 'result', 'label': 'Result', 'valueType': 'string', 'type': 'dynamic'}]),
        node('reply', 'answerNode', 'Reply', [value('text', ['calc', 'result'], 'any', 'reference')], []),
    ]
    edges = [{'source': source, 'sourceHandle': source + '-source-right',
              'target': target, 'targetHandle': target + '-target-left'}
             for source, target in [('start', 'calc'), ('calc', 'reply')]]
    return nodes, edges


def main():
    values = configure.read_settings()
    private = configure.ROOT / 'private'
    credentials = private / 'smoke-accounts.json'
    if not credentials.exists():
        configure.write_private(credentials, json.dumps([
            {'username': 'yunshu_docker_member_a', 'name': '部署验收成员A', 'password': secrets.token_hex(20)},
            {'username': 'yunshu_docker_member_b', 'name': '部署验收成员B', 'password': secrets.token_hex(20)},
        ]) + '\n', exclusive=True)
    accounts = json.loads(credentials.read_text())
    root = configure.NativeClient(values)
    root_login = root.login('root', values['INITIAL_ROOT_PASSWORD'])
    checks = {'root_active_login': root_login['user']['status'] == 'active'}
    default_login = configure.NativeClient(values)
    try:
        default_login.login('root', '123456')
        checks['default_root_password_rejected'] = False
    except RuntimeError:
        checks['default_root_password_rejected'] = True
    current = {row['username']: row for row in root.checked('GET', '/api/yunshu/accounts')['items']}
    for account in accounts:
        if account['username'] not in current:
            root.checked('POST', '/api/yunshu/accounts', {
                'username': account['username'], 'name': account['name'], 'role': 'query_user',
                'password': hashlib.sha256(account['password'].encode()).hexdigest(),
            })
    current = {row['username']: row for row in root.checked('GET', '/api/yunshu/accounts')['items']}
    checks['new_members_default_skills_and_mcp'] = all(
        current[account['username']]['permissions']['skills'] and current[account['username']]['permissions']['mcp']
        for account in accounts)
    print('Root activation and creation of two ordinary members passed.', flush=True)
    a, b = configure.NativeClient(values), configure.NativeClient(values)
    for client, account in zip([a, b], accounts):
        login = client.login(account['username'], account['password'])
        checks[account['username'] + '_login'] = login['user']['status'] == 'active'
    statepath = private / 'smoke-state.json'
    state = json.loads(statepath.read_text()) if statepath.exists() else {}
    nodes, edges = workflow()
    if 'app_id' not in state:
        state['app_id'] = a.checked('POST', '/api/core/app/create', {
            'name': 'Docker team acceptance', 'type': 'advanced', 'nodes': nodes, 'edges': edges,
        })
        configure.write_private(statepath, json.dumps(state) + '\n')
    app_id = state['app_id']
    query = urllib.parse.urlencode({'appId': app_id})
    b.checked('PUT', '/api/core/app/update?' + query, {'name': 'Docker team acceptance - B published'})
    b.checked('POST', '/api/core/app/version/publish?' + query, {
        'nodes': nodes, 'edges': edges, 'isPublish': True, 'versionName': 'isolated-install-acceptance',
    })
    checks['member_b_edit_and_publish'] = True
    checks['member_a_reads_b_changes'] = a.checked('GET', '/api/core/app/detail?' + query)['name'].endswith('B published')
    status, result = a.request('POST', '/api/v1/chat/completions', {
        'appId': app_id, 'chatId': secrets.token_hex(12), 'stream': False, 'detail': True,
        'messages': [{'role': 'user', 'content': 'Run the installation acceptance.'}],
    })
    answer = result.get('choices', [{}])[0].get('message', {}).get('content', '')
    checks['shared_workflow_executes_code_and_answers_42'] = status == 200 and 'YUNSHU-TEAM-42' in answer
    if not checks['shared_workflow_executes_code_and_answers_42']:
        print(json.dumps({'workflow_failure': {'http': status, 'code': result.get('code'),
              'keys': list(result), 'answer': answer}}, ensure_ascii=False))
    tools = [{'appId': app_id, 'toolName': 'team_installation_check', 'description': 'Synthetic deployment acceptance, no model calls'}]
    if 'mcp_id' not in state:
        a.checked('POST', '/api/support/mcp/create', {'name': 'Docker acceptance MCP', 'apps': tools, 'authProxy': False})
        row = next(row for row in a.checked('GET', '/api/support/mcp/list') if row['name'] == 'Docker acceptance MCP')
        state['mcp_id'] = row['_id']
        configure.write_private(statepath, json.dumps(state) + '\n')
    b.checked('PUT', '/api/support/mcp/update', {'id': state['mcp_id'], 'name': 'Docker acceptance MCP - B maintained', 'apps': tools, 'authProxy': False})
    row = next(row for row in a.checked('GET', '/api/support/mcp/list') if row['_id'] == state['mcp_id'])
    checks['ordinary_mcp_shared_maintenance'] = row['name'].endswith('B maintained')
    result = a.checked('POST', '/api/support/mcp/server/toolCall', {
        'key': row['key'], 'toolName': 'team_installation_check', 'inputs': {'question': 'Run the code check.'},
    })
    checks['published_mcp_tool_calls_workflow'] = 'YUNSHU-TEAM-42' in result
    status, result = b.request('POST', '/api/support/mcp/create', {'name': 'Must reject proxy', 'apps': tools, 'authProxy': True})
    checks['member_identity_proxy_denied'] = status >= 400 or result.get('code') != 200
    status, result = b.request('GET', '/api/yunshu/accounts')
    checks['member_root_management_denied'] = status in [401, 403]
    status, result = root.request('POST', '/api/yunshu/collaboration', {}, origin='http://wrong-origin.invalid')
    checks['wrong_origin_denied'] = status in [401, 403]
    (configure.ROOT / 'acceptance-result.json').write_text(json.dumps({
        'checks': checks, 'passed': all(checks.values()), 'model_calls': 0,
        'production_data_used': False, 'synthetic_accounts_only': True,
    }, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(checks, ensure_ascii=False))
    return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
