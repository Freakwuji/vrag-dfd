"""通过 paramiko 连接 AutoDL 执行命令 / 上传文件。

用法（密码通过环境变量 SSH_PASS 传入，不落盘）：
  SSH_PASS=... python tools/upload/ssh_exec.py exec "nvidia-smi"
  SSH_PASS=... python tools/upload/ssh_exec.py put <本地文件> <远程路径>
  SSH_PASS=... python tools/upload/ssh_exec.py script <本地.sh>   # 上传并 nohup 后台执行

连接信息用环境变量：SSH_HOST / SSH_PORT / SSH_USER / SSH_PASS。
"""
import os
import sys
import time

import paramiko


def connect():
    host = os.environ["SSH_HOST"]
    port = int(os.environ.get("SSH_PORT", "22"))
    user = os.environ.get("SSH_USER", "root")
    pwd = os.environ["SSH_PASS"]
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(host, port=port, username=user, password=pwd, timeout=30,
              banner_timeout=30, auth_timeout=30)
    return c


def cmd_exec(client, command, timeout=None):
    timeout = timeout or int(os.environ.get("SSH_TIMEOUT", "120"))
    stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace")
    err = stderr.read().decode("utf-8", "replace")
    rc = stdout.channel.recv_exit_status()
    return rc, out, err


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    action = sys.argv[1]
    client = connect()
    try:
        if action == "bg":
            client.exec_command(sys.argv[2], timeout=10)
            print("started")
            sys.exit(0)
        elif action == "exec":
            rc, out, err = cmd_exec(client, sys.argv[2])
            print(out, end="")
            if err.strip():
                print(f"[stderr]\n{err}", file=sys.stderr, end="")
            sys.exit(rc)
        elif action == "put":
            local, remote = sys.argv[2], sys.argv[3]
            size = os.path.getsize(local)
            stdin, stdout, stderr = client.exec_command(f"cat > {remote}", timeout=1800)
            with open(local, "rb") as f:
                sent = 0
                while True:
                    chunk = f.read(1024 * 1024)
                    if not chunk:
                        break
                    stdin.write(chunk)
                    stdin.flush()
                    sent += len(chunk)
            stdin.channel.shutdown_write()
            rc = stdout.channel.recv_exit_status()
            err = stderr.read().decode("utf-8", "replace")
            if rc != 0:
                print(f"upload failed rc={rc}: {err}", file=sys.stderr)
                sys.exit(rc)
            print(f"uploaded {local} ({size/2**20:.1f}MB) -> {remote}")
        elif action == "script":
            local, remote_dir = sys.argv[2], sys.argv[3]
            name = os.path.basename(local)
            sftp = client.open_sftp()
            try:
                sftp.mkdir(remote_dir)
            except OSError:
                pass
            sftp.chdir(remote_dir)
            sftp.put(local, name)
            sftp.close()
            # 远程后台执行并写日志
            remote_path = f"{remote_dir}/{name}"
            cmd = (f"chmod +x {remote_path} && "
                   f"nohup bash {remote_path} > {remote_path}.log 2>&1 & echo STARTED")
            rc, out, err = cmd_exec(client, cmd)
            print(out, end="")
            print(err, end="", file=sys.stderr)
            sys.exit(rc)
        else:
            print(f"unknown action: {action}", file=sys.stderr)
            sys.exit(2)
    finally:
        client.close()


if __name__ == "__main__":
    main()
