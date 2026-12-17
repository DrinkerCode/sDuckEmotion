import asyncio
import sys


async def start_openclaw_gateway(command: str = "openclaw gateway") -> bool:
    """
    异步启动 openclaw gateway 服务。

    参数:
        command: 启动 gateway 的命令（默认 "openclaw gateway"）。

    返回:
        启动成功返回 True，失败返回 False。
    """
    try:
        # 创建子进程，不捕获输出（输出重定向到 DEVNULL）
        process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL
        )
        # 等待命令执行完成
        await process.wait()
        # 检查返回码
        if process.returncode == 0:
            print(f"openclaw gateway 启动成功 (命令: {command})")
            return True
        else:
            print(f"openclaw gateway 启动失败，返回码: {process.returncode}", file=sys.stderr)
            return False
    except Exception as e:
        print(f"启动 openclaw gateway 时发生异常: {e}", file=sys.stderr)
        return False


# 使用示例
async def main():
    success = await start_openclaw_gateway("openclaw gateway")
    if success:
        # 如果 gateway 是后台运行的，可以继续其他操作
        print("gateway 已启动，继续执行后续任务...")
    else:
        print("gateway 启动失败，程序退出")


if __name__ == "__main__":
    asyncio.run(main())