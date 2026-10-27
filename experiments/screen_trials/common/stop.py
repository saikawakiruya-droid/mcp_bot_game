"""自分が起動したプロセスだけを止める道具。
- 止めるのは、渡された PID(自分が subprocess.Popen で起動して記録したもの)と、その子プロセスだけ
- PID が空・数でない・0 以下なら、何も止めずに戻る(名前やパスの一部で絞り込むことはしない)"""
import subprocess


def stop_tree(pid):
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        print(f"stop_tree: PID が正しくないので何も止めない: {pid!r}", flush=True)
        return False
    r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    return r.returncode == 0
