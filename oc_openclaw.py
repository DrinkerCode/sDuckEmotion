import subprocess


def run_openclaw_agent(message: str) -> str:
    """
    执行 openclaw agent 命令，发送指定消息，并返回控制台输出。

    参数:
        message: 要发送的消息内容。

    返回:
        命令输出的字符串。
    """
    # 构建命令字符串，注意消息可能包含引号，需要转义或处理。
    # 简单起见，用双引号包裹，但若消息内含双引号可能出错。这里假设消息不包含双引号。
    cmd = f'openclaw agent --to +8617368489614 --message "{message}"'

    output_lines = []

    with subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            shell=True,
            encoding='utf-8',
            errors='replace'
    ) as proc:
        for line in proc.stdout:
            print(line, end='')  # 实时打印
            output_lines.append(line)

    return ''.join(output_lines)


# 使用示例
if __name__ == '__main__':
    result = run_openclaw_agent("帮我写一个很冷的冷笑话放到我的桌面上")
    # 函数内部已经打印了输出，这里不再重复打印