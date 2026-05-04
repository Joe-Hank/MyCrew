"""测试 ComfyUI MCP 工具列表"""
import subprocess, json, time, sys, os

def main():
    env = os.environ.copy()
    env['COMFYUI_URL'] = 'http://127.0.0.1:8188'
    
    proc = subprocess.Popen(
        ['npx', '-y', 'comfyui-mcp'],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        encoding='utf-8'
    )
    
    def send(data):
        msg = json.dumps(data) + '\n'
        proc.stdin.write(msg)
        proc.stdin.flush()
    
    def read():
        # 读取所有可用输出
        output = ''
        deadline = time.time() + 8
        while time.time() < deadline:
            line = proc.stdout.readline()
            if line:
                output += line
            else:
                time.sleep(0.5)
        return output
    
    # Step 1: Initialize
    send({
        'jsonrpc': '2.0',
        'id': 1,
        'method': 'initialize',
        'params': {
            'protocolVersion': '2024-11-05',
            'capabilities': {},
            'clientInfo': {'name': 'test', 'version': '0.1'}
        }
    })
    print('Sent initialize...')
    time.sleep(3)
    
    init_out = read()
    print(f'Init response: {init_out[:500]}')
    
    # Step 2: List tools
    send({
        'jsonrpc': '2.0',
        'id': 2,
        'method': 'tools/list',
        'params': {}
    })
    print('Sent tools/list...')
    time.sleep(5)
    
    tools_out = read()
    print(f'Tools response length: {len(tools_out)}')
    
    if tools_out:
        for line in tools_out.strip().split('\n'):
            try:
                resp = json.loads(line)
                if 'result' in resp:
                    tools = resp['result'].get('tools', [])
                    print(f'\n=== 共 {len(tools)} 个工具 ===\n')
                    for t in tools:
                        print(f"工具名: {t['name']}")
                        print(f"描述: {t.get('description', 'N/A')[:200]}")
                        print(f"参数: {json.dumps(t.get('inputSchema', {}), ensure_ascii=False)[:300]}")
                        print('-' * 60)
                elif 'error' in resp:
                    print(f'Error: {resp["error"]}')
            except json.JSONDecodeError:
                print(f'Non-JSON line: {line[:200]}')
    
    proc.terminate()
    proc.wait()

if __name__ == '__main__':
    main()
